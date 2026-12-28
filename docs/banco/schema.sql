-- =============================================================================
-- NeuroThay: esquema do banco de dados do MVP (PostgreSQL 16)
-- =============================================================================
-- Documento de planejamento (Fase 0). Explicação completa em docs/06_banco_de_dados.md.
--
-- Como executar (banco vazio, usuário com permissão para criar papéis):
--   psql -v ON_ERROR_STOP=1 -d neurothay -f docs/banco/schema.sql
--
-- Princípios aplicados em todo o arquivo:
--   * Um único banco e um único schema ("neurothay"); toda tabela de clínica tem
--     clinica_id e Row-Level Security (RLS) ativada e forçada.
--   * A aplicação informa a clínica de cada transação com
--       SELECT set_config('app.clinica_id', '<uuid>', true);  -- equivale a SET LOCAL
--     Sem esse valor, as políticas devolvem zero linhas (falha fechada).
--   * Toda chave estrangeira entre tabelas de clínica inclui clinica_id
--     (FK composta), então uma linha nunca aponta para dado de outra clínica.
--   * Valores de domínio usam text + CHECK em vez de ENUM: mudar uma lista vira
--     uma migração simples, sem as restrições de ALTER TYPE.
--   * Colunas *_cifrado (bytea) guardam texto cifrado pela aplicação
--     (AES-256-GCM com chave por clínica). O banco nunca vê a chave.
--   * Só extensões do núcleo do PostgreSQL são obrigatórias (gen_random_uuid é
--     nativo desde a versão 13). btree_gist é opcional: se existir, cria as
--     restrições de conflito de agenda no fim do arquivo.
-- =============================================================================

\set ON_ERROR_STOP 1

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. Papéis do banco
-- -----------------------------------------------------------------------------
-- neurothay_owner      dono dos objetos; usado só pelas migrações (Alembic).
-- neurothay_app        API e worker em contexto de clínica. Sem BYPASSRLS.
-- neurothay_auth       módulo de identidade: login, refresh, convites, senha.
-- neurothay_plataforma operador da plataforma: cria clínicas, sem dado clínico.
-- Os usuários de login reais (um por serviço) recebem um destes papéis com
-- GRANT ... TO <login>. Nenhum deles é superusuário nem tem BYPASSRLS.
DO $$
DECLARE
    papel text;
BEGIN
    FOREACH papel IN ARRAY ARRAY['neurothay_owner', 'neurothay_app', 'neurothay_auth', 'neurothay_plataforma'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = papel) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', papel);
        END IF;
    END LOOP;
END
$$;

-- Extensão opcional (disponível no RDS/Aurora e na imagem oficial postgres:16).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'btree_gist') THEN
        CREATE EXTENSION IF NOT EXISTS btree_gist;
    END IF;
END
$$;

CREATE SCHEMA neurothay AUTHORIZATION neurothay_owner;
GRANT USAGE ON SCHEMA neurothay TO neurothay_app, neurothay_auth, neurothay_plataforma;

SET LOCAL ROLE neurothay_owner;
SET LOCAL search_path = neurothay;

-- -----------------------------------------------------------------------------
-- 2. Funções de contexto e gatilhos genéricos
-- -----------------------------------------------------------------------------

-- Clínica da transação atual. NULL quando não definida: as políticas comparam
-- clinica_id = NULL, o que nunca é verdadeiro, e o resultado é zero linhas.
CREATE FUNCTION app_clinica_id() RETURNS uuid
    LANGUAGE sql STABLE PARALLEL SAFE
AS $$ SELECT nullif(current_setting('app.clinica_id', true), '')::uuid $$;

-- Usuário autenticado da transação (usado por políticas e pelo histórico).
CREATE FUNCTION app_usuario_id() RETURNS uuid
    LANGUAGE sql STABLE PARALLEL SAFE
AS $$ SELECT nullif(current_setting('app.usuario_id', true), '')::uuid $$;

-- Identificador da requisição HTTP, para cruzar histórico, auditoria e logs.
CREATE FUNCTION app_request_id() RETURNS uuid
    LANGUAGE sql STABLE PARALLEL SAFE
AS $$ SELECT nullif(current_setting('app.request_id', true), '')::uuid $$;

CREATE FUNCTION definir_atualizado_em() RETURNS trigger
    LANGUAGE plpgsql
AS $$
BEGIN
    NEW.atualizado_em := now();
    RETURN NEW;
END
$$;

-- Histórico de alterações: guarda só os campos que mudaram ({campo: {antes, depois}}).
-- Roda com os privilégios de quem alterou (SECURITY INVOKER), então a linha de
-- histórico também passa pela política de RLS da clínica.
CREATE FUNCTION registrar_alteracao() RETURNS trigger
    LANGUAGE plpgsql
AS $$
DECLARE
    v_antes   jsonb;
    v_depois  jsonb;
    v_difs    jsonb;
    v_linha   jsonb;
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_linha := to_jsonb(NEW);
        SELECT jsonb_object_agg(chave, jsonb_build_object('antes', NULL, 'depois', valor))
          INTO v_difs
          FROM jsonb_each(v_linha) AS c(chave, valor)
         WHERE chave NOT IN ('criado_em', 'atualizado_em');
    ELSIF TG_OP = 'UPDATE' THEN
        v_antes  := to_jsonb(OLD);
        v_depois := to_jsonb(NEW);
        v_linha  := v_depois;
        SELECT jsonb_object_agg(n.chave, jsonb_build_object('antes', o.valor, 'depois', n.valor))
          INTO v_difs
          FROM jsonb_each(v_depois) AS n(chave, valor)
          JOIN jsonb_each(v_antes)  AS o(chave, valor) USING (chave)
         WHERE n.valor IS DISTINCT FROM o.valor
           AND n.chave NOT IN ('atualizado_em');
        IF v_difs IS NULL THEN
            RETURN NEW;  -- UPDATE sem mudança real não gera histórico
        END IF;
    ELSE  -- DELETE
        v_linha := to_jsonb(OLD);
        SELECT jsonb_object_agg(chave, jsonb_build_object('antes', valor, 'depois', NULL))
          INTO v_difs
          FROM jsonb_each(v_linha) AS c(chave, valor);
    END IF;

    INSERT INTO historico_alteracoes (clinica_id, tabela, registro_id, operacao,
                                      alterado_por_usuario_id, request_id, alteracoes)
    VALUES ((v_linha ->> 'clinica_id')::uuid, TG_TABLE_NAME, (v_linha ->> 'id')::uuid, TG_OP,
            app_usuario_id(), app_request_id(), v_difs);

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END
$$;

-- Tabelas só de acréscimo (auditoria e histórico): bloqueia UPDATE, DELETE e
-- TRUNCATE até para o dono, além da falta de GRANT para os demais papéis.
CREATE FUNCTION impedir_alteracao_registro() RETURNS trigger
    LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'A tabela % aceita apenas inclusão (operação % bloqueada)', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END
$$;

-- -----------------------------------------------------------------------------
-- 3. Plataforma e identidade (tabelas globais, sem clínica)
-- -----------------------------------------------------------------------------

CREATE TABLE clinicas (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    nome               text NOT NULL CHECK (length(btrim(nome)) BETWEEN 2 AND 200),
    razao_social       text,
    cnpj               text UNIQUE CHECK (cnpj ~ '^[0-9]{14}$'),
    status             text NOT NULL DEFAULT 'ativa' CHECK (status IN ('ativa', 'suspensa', 'encerrada')),
    fuso_horario       text NOT NULL DEFAULT 'America/Sao_Paulo',
    encarregado_nome   text,          -- encarregado (DPO) da clínica, que é a controladora
    encarregado_email  text CHECK (encarregado_email = lower(encarregado_email)),
    configuracoes      jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(configuracoes) = 'object'),
    encerrada_em       timestamptz,
    criado_em          timestamptz NOT NULL DEFAULT now(),
    atualizado_em      timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'encerrada') = (encerrada_em IS NOT NULL))
);

-- Identidade global: a mesma pessoa pode ter vínculo com mais de uma clínica.
CREATE TABLE usuarios (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email              text NOT NULL UNIQUE CHECK (email = lower(email) AND email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    nome               text NOT NULL CHECK (length(btrim(nome)) BETWEEN 2 AND 200),
    telefone           text CHECK (telefone ~ '^\+?[0-9]{10,15}$'),
    status             text NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo', 'bloqueado', 'desativado')),
    ultimo_acesso_em   timestamptz,
    criado_em          timestamptz NOT NULL DEFAULT now(),
    atualizado_em      timestamptz NOT NULL DEFAULT now()
);

-- Segredos de autenticação separados do perfil: só o papel neurothay_auth lê.
CREATE TABLE credenciais_usuario (
    usuario_id               uuid PRIMARY KEY REFERENCES usuarios (id),
    senha_hash               text NOT NULL CHECK (senha_hash LIKE '$argon2id$%'),
    senha_alterada_em        timestamptz NOT NULL DEFAULT now(),
    totp_segredo_cifrado     bytea,
    totp_ativado_em          timestamptz,
    codigos_recuperacao_hash text[] NOT NULL DEFAULT '{}',
    tentativas_falhas        integer NOT NULL DEFAULT 0 CHECK (tentativas_falhas >= 0),
    bloqueado_ate            timestamptz,
    atualizado_em            timestamptz NOT NULL DEFAULT now(),
    CHECK (totp_ativado_em IS NULL OR totp_segredo_cifrado IS NOT NULL)
);

CREATE TABLE operadores_plataforma (
    usuario_id    uuid PRIMARY KEY REFERENCES usuarios (id),
    criado_por    uuid REFERENCES usuarios (id),
    criado_em     timestamptz NOT NULL DEFAULT now()
);

-- Refresh tokens com rotação: cada uso gera um novo token na mesma família.
-- Reuso de um token já usado revoga a família inteira (sinal de roubo).
CREATE TABLE sessoes_autenticacao (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id         uuid NOT NULL REFERENCES usuarios (id),
    familia_id         uuid NOT NULL,
    token_hash         bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),  -- SHA-256
    clinica_id         uuid REFERENCES clinicas (id),  -- clínica escolhida para o access token
    perfil             text CHECK (perfil IN ('gestor', 'recepcao', 'profissional', 'responsavel')),
    segundo_fator_em   timestamptz,
    ip                 inet,
    user_agent         text,
    criado_em          timestamptz NOT NULL DEFAULT now(),
    expira_em          timestamptz NOT NULL,
    usado_em           timestamptz,
    revogado_em        timestamptz,
    motivo_revogacao   text CHECK (motivo_revogacao IN ('logout', 'reuso_detectado', 'senha_alterada', 'vinculo_encerrado', 'administrativo')),
    CHECK (expira_em > criado_em),
    CHECK ((revogado_em IS NULL) = (motivo_revogacao IS NULL))
);
CREATE INDEX sessoes_autenticacao_usuario_idx ON sessoes_autenticacao (usuario_id) WHERE revogado_em IS NULL;
CREATE INDEX sessoes_autenticacao_familia_idx ON sessoes_autenticacao (familia_id);

CREATE TABLE tokens_redefinicao_senha (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id    uuid NOT NULL REFERENCES usuarios (id),
    token_hash    bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
    criado_em     timestamptz NOT NULL DEFAULT now(),
    expira_em     timestamptz NOT NULL,
    usado_em      timestamptz,
    CHECK (expira_em > criado_em)
);
CREATE INDEX tokens_redefinicao_senha_usuario_idx ON tokens_redefinicao_senha (usuario_id);

-- -----------------------------------------------------------------------------
-- 4. Acesso à clínica
-- -----------------------------------------------------------------------------

-- Uma linha por (usuário, clínica, perfil). Quem é gestor e também atende
-- crianças tem duas linhas: 'gestor' e 'profissional'.
CREATE TABLE vinculos (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id          uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    usuario_id          uuid NOT NULL REFERENCES usuarios (id),
    perfil              text NOT NULL CHECK (perfil IN ('gestor', 'recepcao', 'profissional', 'responsavel')),
    status              text NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo', 'suspenso', 'encerrado')),
    inicio              timestamptz NOT NULL DEFAULT now(),
    fim                 timestamptz,
    criado_por_usuario_id uuid REFERENCES usuarios (id),
    criado_em           timestamptz NOT NULL DEFAULT now(),
    atualizado_em       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, usuario_id, perfil),
    CHECK ((status = 'encerrado') = (fim IS NOT NULL))
);
CREATE INDEX vinculos_usuario_idx ON vinculos (usuario_id) WHERE status = 'ativo';

-- -----------------------------------------------------------------------------
-- 5. Pessoas: profissionais, crianças e responsáveis
-- -----------------------------------------------------------------------------

CREATE TABLE profissionais (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id           uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    usuario_id           uuid REFERENCES usuarios (id),  -- preenchido quando o convite é aceito
    nome                 text NOT NULL CHECK (length(btrim(nome)) BETWEEN 2 AND 200),
    email                text NOT NULL CHECK (email = lower(email)),
    profissao            text NOT NULL CHECK (profissao IN ('psicologia', 'fonoaudiologia', 'terapia_ocupacional',
                             'fisioterapia', 'psicopedagogia', 'analise_do_comportamento', 'outra')),
    profissao_descricao  text,
    conselho_sigla       text CHECK (conselho_sigla ~ '^[A-Za-z-]{2,12}$'),   -- CRP, CRFa, CREFITO...
    conselho_numero      text CHECK (conselho_numero ~ '^[0-9A-Za-z./-]{1,20}$'),
    conselho_uf          char(2) CHECK (conselho_uf ~ '^[A-Z]{2}$'),
    status               text NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo', 'inativo')),
    criado_em            timestamptz NOT NULL DEFAULT now(),
    atualizado_em        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, usuario_id),
    CHECK (profissao <> 'outra' OR profissao_descricao IS NOT NULL),
    -- conselho é opcional (psicopedagogia e análise do comportamento podem não ter),
    -- mas sigla e número andam juntos
    CHECK ((conselho_sigla IS NULL) = (conselho_numero IS NULL))
);
CREATE INDEX profissionais_clinica_status_idx ON profissionais (clinica_id, status);

-- Parte administrativa da criança (Recepção vê). O conteúdo clínico fica em
-- perfil_crianca e demais tabelas clínicas.
CREATE TABLE criancas (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id              uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    nome                    text NOT NULL CHECK (length(btrim(nome)) BETWEEN 2 AND 200),
    nome_preferido          text,           -- como a criança gosta de ser chamada
    data_nascimento         date NOT NULL,
    sexo                    text NOT NULL DEFAULT 'nao_informado' CHECK (sexo IN ('feminino', 'masculino', 'intersexo', 'nao_informado')),
    cpf_cifrado             bytea,          -- AES-256-GCM na aplicação
    cpf_indice              bytea CHECK (length(cpf_indice) = 32),  -- HMAC-SHA256 para busca exata
    status                  text NOT NULL DEFAULT 'ativa' CHECK (status IN ('ativa', 'inativa')),
    data_inicio_atendimento date,
    data_encerramento       date,
    motivo_encerramento     text,
    arquivada_em            timestamptz,    -- sai das listas; o prontuário continua retido
    criado_em               timestamptz NOT NULL DEFAULT now(),
    atualizado_em           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, cpf_indice),
    CHECK ((cpf_cifrado IS NULL) = (cpf_indice IS NULL)),
    CHECK (status = 'inativa' OR data_encerramento IS NULL),
    CHECK (data_encerramento IS NULL OR data_inicio_atendimento IS NULL OR data_encerramento >= data_inicio_atendimento)
);
CREATE INDEX criancas_clinica_status_idx ON criancas (clinica_id, status) WHERE arquivada_em IS NULL;
CREATE INDEX criancas_clinica_nome_idx ON criancas (clinica_id, lower(nome));

CREATE TABLE responsaveis (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    usuario_id     uuid REFERENCES usuarios (id),   -- só existe se tiver acesso ao portal
    nome           text NOT NULL CHECK (length(btrim(nome)) BETWEEN 2 AND 200),
    email          text CHECK (email = lower(email)),
    telefone       text CHECK (telefone ~ '^\+?[0-9]{10,15}$'),
    cpf_cifrado    bytea,
    cpf_indice     bytea CHECK (length(cpf_indice) = 32),
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, usuario_id),
    UNIQUE (clinica_id, cpf_indice),
    CHECK ((cpf_cifrado IS NULL) = (cpf_indice IS NULL))
);

CREATE TABLE crianca_responsavel (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id            uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id            uuid NOT NULL,
    responsavel_id        uuid NOT NULL,
    parentesco            text NOT NULL CHECK (parentesco IN ('mae', 'pai', 'avo', 'irmao', 'tio', 'tutor_legal', 'guardiao', 'outro')),
    parentesco_descricao  text,
    representante_legal   boolean NOT NULL DEFAULT false,
    pode_acessar_portal   boolean NOT NULL DEFAULT false,
    inicio                date NOT NULL DEFAULT current_date,
    fim                   date,
    criado_em             timestamptz NOT NULL DEFAULT now(),
    atualizado_em         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, crianca_id, responsavel_id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, responsavel_id) REFERENCES responsaveis (clinica_id, id),
    CHECK (parentesco <> 'outro' OR parentesco_descricao IS NOT NULL),
    CHECK (fim IS NULL OR fim >= inicio)
);
CREATE INDEX crianca_responsavel_responsavel_idx ON crianca_responsavel (clinica_id, responsavel_id) WHERE fim IS NULL;

-- Convites por e-mail (equipe e responsáveis). O token vai no link; aqui fica só o hash.
CREATE TABLE convites (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id              uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    email                   text NOT NULL CHECK (email = lower(email)),
    perfil                  text NOT NULL CHECK (perfil IN ('gestor', 'recepcao', 'profissional', 'responsavel')),
    profissional_id         uuid,
    responsavel_id          uuid,
    token_hash              bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
    criado_por_usuario_id   uuid REFERENCES usuarios (id),
    criado_em               timestamptz NOT NULL DEFAULT now(),
    expira_em               timestamptz NOT NULL,
    aceito_em               timestamptz,
    aceito_por_usuario_id   uuid REFERENCES usuarios (id),
    revogado_em             timestamptz,
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    FOREIGN KEY (clinica_id, responsavel_id) REFERENCES responsaveis (clinica_id, id),
    CHECK ((perfil = 'profissional') = (profissional_id IS NOT NULL)),
    CHECK ((perfil = 'responsavel') = (responsavel_id IS NOT NULL)),
    CHECK ((aceito_em IS NULL) = (aceito_por_usuario_id IS NULL)),
    CHECK (expira_em > criado_em)
);
CREATE UNIQUE INDEX convites_pendente_unico_idx ON convites (clinica_id, email, perfil)
    WHERE aceito_em IS NULL AND revogado_em IS NULL;

-- -----------------------------------------------------------------------------
-- 6. Documentos (metadados; o arquivo fica no armazenamento de objetos)
-- -----------------------------------------------------------------------------

CREATE TABLE documentos (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id             uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id             uuid,
    categoria              text NOT NULL CHECK (categoria IN ('laudo', 'termo_consentimento', 'relatorio',
                               'material_atividade', 'exportacao_dados', 'outro')),
    nome_arquivo           text NOT NULL CHECK (length(nome_arquivo) BETWEEN 1 AND 255),
    chave_objeto           text NOT NULL UNIQUE,   -- clinicas/<clinica_id>/<uuid>; nunca o nome original
    mime_tipo              text NOT NULL CHECK (mime_tipo IN ('application/pdf', 'image/jpeg', 'image/png',
                               'application/zip', 'application/json')),
    tamanho_bytes          bigint NOT NULL CHECK (tamanho_bytes > 0 AND tamanho_bytes <= 26214400),  -- 25 MiB
    sha256                 bytea CHECK (length(sha256) = 32),  -- preenchido quando o upload é confirmado
    status                 text NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'disponivel', 'removido')),
    enviado_por_usuario_id uuid REFERENCES usuarios (id),
    reter_ate              date,
    removido_em            timestamptz,
    criado_em              timestamptz NOT NULL DEFAULT now(),
    atualizado_em          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    CHECK (status <> 'disponivel' OR sha256 IS NOT NULL),
    CHECK ((status = 'removido') = (removido_em IS NOT NULL))
);
CREATE INDEX documentos_crianca_idx ON documentos (clinica_id, crianca_id, categoria) WHERE status = 'disponivel';

-- -----------------------------------------------------------------------------
-- 7. Consentimento (LGPD art. 14 para crianças)
-- -----------------------------------------------------------------------------

-- Texto de cada versão do termo, para provar o que exatamente foi aceito.
CREATE TABLE termos_consentimento (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    finalidade     text NOT NULL CHECK (finalidade IN ('atendimento_e_prontuario', 'portal_responsaveis', 'ia_apoio_profissional')),
    versao         text NOT NULL CHECK (versao ~ '^[0-9]+(\.[0-9]+)*$'),
    texto          text NOT NULL,
    texto_sha256   bytea NOT NULL CHECK (length(texto_sha256) = 32),
    publicado_em   timestamptz NOT NULL DEFAULT now(),
    substituido_em timestamptz,
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, id, finalidade),
    UNIQUE (clinica_id, finalidade, versao)
);

CREATE TABLE consentimentos (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id                  uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id                  uuid NOT NULL,
    responsavel_id              uuid NOT NULL,   -- quem consentiu (deve ser representante legal)
    termo_id                    uuid NOT NULL,
    finalidade                  text NOT NULL,
    meio                        text NOT NULL CHECK (meio IN ('assinatura_digitalizada', 'aceite_eletronico')),
    concedido_em                timestamptz NOT NULL DEFAULT now(),
    evidencia_documento_id      uuid,            -- termo assinado digitalizado
    ip                          inet,            -- aceite eletrônico no portal
    registrado_por_usuario_id   uuid REFERENCES usuarios (id),
    revogado_em                 timestamptz,
    revogado_por_responsavel_id uuid,
    motivo_revogacao            text,
    criado_em                   timestamptz NOT NULL DEFAULT now(),
    atualizado_em               timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id, responsavel_id) REFERENCES crianca_responsavel (clinica_id, crianca_id, responsavel_id),
    FOREIGN KEY (clinica_id, termo_id, finalidade) REFERENCES termos_consentimento (clinica_id, id, finalidade),
    FOREIGN KEY (clinica_id, evidencia_documento_id) REFERENCES documentos (clinica_id, id),
    FOREIGN KEY (clinica_id, revogado_por_responsavel_id) REFERENCES responsaveis (clinica_id, id),
    CHECK (meio <> 'assinatura_digitalizada' OR evidencia_documento_id IS NOT NULL),
    CHECK ((revogado_em IS NULL) = (revogado_por_responsavel_id IS NULL)),
    CHECK (revogado_em IS NULL OR revogado_em >= concedido_em)
);
-- No máximo um consentimento ativo por criança, responsável e finalidade.
CREATE UNIQUE INDEX consentimentos_ativo_unico_idx ON consentimentos (clinica_id, crianca_id, responsavel_id, finalidade)
    WHERE revogado_em IS NULL;

-- -----------------------------------------------------------------------------
-- 8. Perfil clínico da criança
-- -----------------------------------------------------------------------------

CREATE TABLE perfil_crianca (
    id                               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id                       uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id                       uuid NOT NULL,
    nivel_suporte                    smallint CHECK (nivel_suporte BETWEEN 1 AND 3),
    nivel_suporte_fonte              text CHECK (nivel_suporte_fonte IN ('informado_por_responsavel', 'registrado_por_profissional')),
    nivel_suporte_profissional_id    uuid,
    comunicacao_tipo                 text CHECK (comunicacao_tipo IN ('verbal', 'nao_verbal')),
    comunicacao_descricao            text,
    recursos_comunicacao             text[] NOT NULL DEFAULT '{}',   -- ex.: 'CAA', 'PECS', 'gestos'
    historico_desenvolvimento_cifrado bytea,   -- documento JSON (anamnese) cifrado na aplicação
    atualizado_por_usuario_id        uuid REFERENCES usuarios (id),
    criado_em                        timestamptz NOT NULL DEFAULT now(),
    atualizado_em                    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, crianca_id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, nivel_suporte_profissional_id) REFERENCES profissionais (clinica_id, id),
    CHECK ((nivel_suporte IS NULL) = (nivel_suporte_fonte IS NULL)),
    CHECK ((nivel_suporte_fonte = 'registrado_por_profissional') = (nivel_suporte_profissional_id IS NOT NULL))
);

CREATE TABLE diagnosticos (
    id                              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id                      uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id                      uuid NOT NULL,
    descricao                       text NOT NULL CHECK (length(btrim(descricao)) BETWEEN 2 AND 500),
    cid_versao                      text CHECK (cid_versao IN ('CID-10', 'CID-11')),
    cid_codigo                      text CHECK (cid_codigo ~ '^[0-9A-Z]{3,4}(\.[0-9A-Z]{1,4})?$'),
    fonte                           text NOT NULL CHECK (fonte IN ('informado_por_responsavel', 'registrado_por_profissional')),
    informado_por_responsavel_id    uuid,
    registrado_por_profissional_id  uuid,
    data_diagnostico                date,
    laudo_documento_id              uuid,
    status                          text NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo', 'inativo')),
    criado_por_usuario_id           uuid REFERENCES usuarios (id),
    criado_em                       timestamptz NOT NULL DEFAULT now(),
    atualizado_em                   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id, informado_por_responsavel_id)
        REFERENCES crianca_responsavel (clinica_id, crianca_id, responsavel_id),
    FOREIGN KEY (clinica_id, registrado_por_profissional_id) REFERENCES profissionais (clinica_id, id),
    FOREIGN KEY (clinica_id, laudo_documento_id) REFERENCES documentos (clinica_id, id),
    CHECK ((cid_codigo IS NULL) = (cid_versao IS NULL)),
    CHECK ((fonte = 'registrado_por_profissional') = (registrado_por_profissional_id IS NOT NULL)),
    CHECK (fonte <> 'informado_por_responsavel' OR registrado_por_profissional_id IS NULL)
);
CREATE INDEX diagnosticos_crianca_idx ON diagnosticos (clinica_id, crianca_id) WHERE status = 'ativo';

CREATE TABLE sensibilidades_sensoriais (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id     uuid NOT NULL,
    sistema        text NOT NULL CHECK (sistema IN ('auditivo', 'visual', 'tatil', 'olfativo', 'gustativo',
                       'vestibular', 'proprioceptivo', 'interoceptivo')),
    tipo_resposta  text NOT NULL CHECK (tipo_resposta IN ('hiper_responsivo', 'hipo_responsivo', 'busca_sensorial')),
    descricao      text NOT NULL CHECK (length(btrim(descricao)) BETWEEN 2 AND 1000),
    o_que_ajuda    text,
    destaque       boolean NOT NULL DEFAULT false,   -- aparece no topo do perfil
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id)
);
CREATE INDEX sensibilidades_crianca_idx ON sensibilidades_sensoriais (clinica_id, crianca_id);

CREATE TABLE interesses (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id     uuid NOT NULL,
    descricao      text NOT NULL CHECK (length(btrim(descricao)) BETWEEN 2 AND 500),
    observacao     text,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id)
);
CREATE INDEX interesses_crianca_idx ON interesses (clinica_id, crianca_id);

-- Necessidades gerais de adaptação (perfil). Adaptações ligadas a uma versão do
-- plano ficam em plano_adaptacoes.
CREATE TABLE necessidades_adaptacao (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id     uuid NOT NULL,
    descricao      text NOT NULL CHECK (length(btrim(descricao)) BETWEEN 2 AND 1000),
    contexto       text,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id)
);
CREATE INDEX necessidades_adaptacao_crianca_idx ON necessidades_adaptacao (clinica_id, crianca_id);

-- Equipe da criança: o vínculo ativo aqui é o que libera o acesso clínico.
CREATE TABLE equipe_crianca (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id       uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id       uuid NOT NULL,
    profissional_id  uuid NOT NULL,
    funcao           text,       -- texto livre, ex.: "fonoaudióloga de referência"
    inicio           date NOT NULL DEFAULT current_date,
    fim              date,
    criado_em        timestamptz NOT NULL DEFAULT now(),
    atualizado_em    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    CHECK (fim IS NULL OR fim >= inicio)
);
CREATE UNIQUE INDEX equipe_crianca_ativa_unica_idx ON equipe_crianca (clinica_id, crianca_id, profissional_id) WHERE fim IS NULL;
CREATE INDEX equipe_crianca_profissional_idx ON equipe_crianca (clinica_id, profissional_id) WHERE fim IS NULL;

-- -----------------------------------------------------------------------------
-- 9. Catálogos da clínica: áreas e habilidades
-- -----------------------------------------------------------------------------

CREATE TABLE areas (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    nome           text NOT NULL CHECK (length(btrim(nome)) BETWEEN 2 AND 100),
    ativa          boolean NOT NULL DEFAULT true,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id)
);
CREATE UNIQUE INDEX areas_nome_unico_idx ON areas (clinica_id, lower(nome));

CREATE TABLE habilidades (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    area_id        uuid NOT NULL,
    nome           text NOT NULL CHECK (length(btrim(nome)) BETWEEN 2 AND 200),
    descricao      text,
    ativa          boolean NOT NULL DEFAULT true,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, area_id) REFERENCES areas (clinica_id, id)
);
CREATE UNIQUE INDEX habilidades_nome_unico_idx ON habilidades (clinica_id, area_id, lower(nome));

-- -----------------------------------------------------------------------------
-- 10. Plano terapêutico (versionado)
-- -----------------------------------------------------------------------------

CREATE TABLE planos_terapeuticos (
    id                            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id                    uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id                    uuid NOT NULL,
    versao                        integer NOT NULL CHECK (versao > 0),
    status                        text NOT NULL DEFAULT 'rascunho' CHECK (status IN ('rascunho', 'vigente', 'substituido', 'encerrado')),
    plano_anterior_id             uuid,
    vigente_desde                 date,
    vigente_ate                   date,
    data_proxima_revisao          date,
    revisado_por_profissional_id  uuid,
    revisado_em                   timestamptz,
    criado_por_usuario_id         uuid REFERENCES usuarios (id),
    criado_em                     timestamptz NOT NULL DEFAULT now(),
    atualizado_em                 timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, id, crianca_id),
    UNIQUE (clinica_id, crianca_id, versao),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, plano_anterior_id, crianca_id) REFERENCES planos_terapeuticos (clinica_id, id, crianca_id),
    FOREIGN KEY (clinica_id, revisado_por_profissional_id) REFERENCES profissionais (clinica_id, id),
    CHECK (status = 'rascunho' OR (vigente_desde IS NOT NULL AND data_proxima_revisao IS NOT NULL
                                   AND revisado_por_profissional_id IS NOT NULL AND revisado_em IS NOT NULL)),
    CHECK ((status IN ('substituido', 'encerrado')) = (vigente_ate IS NOT NULL)),
    CHECK (vigente_ate IS NULL OR vigente_ate >= vigente_desde),
    CHECK (data_proxima_revisao IS NULL OR vigente_desde IS NULL OR data_proxima_revisao > vigente_desde)
);
-- Uma criança tem no máximo um plano vigente e um rascunho por vez.
CREATE UNIQUE INDEX planos_vigente_unico_idx ON planos_terapeuticos (clinica_id, crianca_id) WHERE status = 'vigente';
CREATE UNIQUE INDEX planos_rascunho_unico_idx ON planos_terapeuticos (clinica_id, crianca_id) WHERE status = 'rascunho';
CREATE INDEX planos_revisao_idx ON planos_terapeuticos (clinica_id, data_proxima_revisao) WHERE status = 'vigente';

CREATE TABLE plano_frequencias (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id          uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    plano_id            uuid NOT NULL,
    profissao           text NOT NULL CHECK (profissao IN ('psicologia', 'fonoaudiologia', 'terapia_ocupacional',
                            'fisioterapia', 'psicopedagogia', 'analise_do_comportamento', 'outra')),
    profissional_id     uuid,
    sessoes_por_semana  numeric(3, 1) NOT NULL CHECK (sessoes_por_semana > 0 AND sessoes_por_semana <= 20),  -- 0.5 = quinzenal
    duracao_minutos     smallint NOT NULL CHECK (duracao_minutos BETWEEN 15 AND 240),
    criado_em           timestamptz NOT NULL DEFAULT now(),
    atualizado_em       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, plano_id) REFERENCES planos_terapeuticos (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id)
);
CREATE INDEX plano_frequencias_plano_idx ON plano_frequencias (clinica_id, plano_id);

CREATE TABLE objetivos (
    id                           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id                   uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    plano_id                     uuid NOT NULL,
    crianca_id                   uuid NOT NULL,
    -- Mesmo valor em todas as versões do "mesmo" objetivo: é o que liga o gráfico
    -- de evolução quando o plano ganha uma versão nova.
    objetivo_base_id             uuid NOT NULL,
    area_id                      uuid NOT NULL,
    horizonte                    text NOT NULL CHECK (horizonte IN ('curto', 'medio', 'longo')),
    descricao                    text NOT NULL CHECK (length(btrim(descricao)) BETWEEN 5 AND 2000),
    criterio_alcance             text NOT NULL CHECK (length(btrim(criterio_alcance)) BETWEEN 5 AND 2000),
    tipo_medida                  text NOT NULL CHECK (tipo_medida IN ('escala', 'percentual', 'frequencia')),
    escala_min                   smallint,
    escala_max                   smallint,
    escala_rotulos               jsonb,     -- ex.: {"0": "não realiza", "4": "independente"}
    meta_valor                   numeric(7, 2),
    status                       text NOT NULL DEFAULT 'em_andamento' CHECK (status IN ('em_andamento', 'alcancado', 'suspenso', 'reavaliar')),
    alcancado_em                 date,
    profissional_responsavel_id  uuid,
    visivel_responsaveis         boolean NOT NULL DEFAULT false,  -- gráfico liberado no portal
    ordem                        smallint NOT NULL DEFAULT 0,
    criado_em                    timestamptz NOT NULL DEFAULT now(),
    atualizado_em                timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, id, crianca_id),
    UNIQUE (clinica_id, plano_id, id),
    UNIQUE (clinica_id, plano_id, objetivo_base_id),
    FOREIGN KEY (clinica_id, plano_id, crianca_id) REFERENCES planos_terapeuticos (clinica_id, id, crianca_id),
    FOREIGN KEY (clinica_id, objetivo_base_id, crianca_id) REFERENCES objetivos (clinica_id, id, crianca_id),
    FOREIGN KEY (clinica_id, area_id) REFERENCES areas (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_responsavel_id) REFERENCES profissionais (clinica_id, id),
    CHECK (tipo_medida <> 'escala' OR (escala_min IS NOT NULL AND escala_max IS NOT NULL AND escala_min < escala_max)),
    CHECK (tipo_medida = 'escala' OR (escala_min IS NULL AND escala_max IS NULL AND escala_rotulos IS NULL)),
    CHECK (escala_rotulos IS NULL OR jsonb_typeof(escala_rotulos) = 'object'),
    CHECK (tipo_medida <> 'percentual' OR meta_valor IS NULL OR meta_valor BETWEEN 0 AND 100),
    CHECK (tipo_medida <> 'escala' OR meta_valor IS NULL OR meta_valor BETWEEN escala_min AND escala_max),
    CHECK (meta_valor IS NULL OR meta_valor >= 0),
    CHECK (status <> 'alcancado' OR alcancado_em IS NOT NULL)
);
CREATE INDEX objetivos_crianca_idx ON objetivos (clinica_id, crianca_id, status);
CREATE INDEX objetivos_base_idx ON objetivos (clinica_id, objetivo_base_id);

CREATE TABLE objetivo_habilidades (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    objetivo_id    uuid NOT NULL,
    habilidade_id  uuid NOT NULL,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, objetivo_id, habilidade_id),
    FOREIGN KEY (clinica_id, objetivo_id) REFERENCES objetivos (clinica_id, id),
    FOREIGN KEY (clinica_id, habilidade_id) REFERENCES habilidades (clinica_id, id)
);
CREATE INDEX objetivo_habilidades_habilidade_idx ON objetivo_habilidades (clinica_id, habilidade_id);

CREATE TABLE estrategias (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    plano_id       uuid NOT NULL,
    objetivo_id    uuid,          -- nula = estratégia geral do plano
    descricao      text NOT NULL CHECK (length(btrim(descricao)) BETWEEN 2 AND 2000),
    ordem          smallint NOT NULL DEFAULT 0,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, plano_id) REFERENCES planos_terapeuticos (clinica_id, id),
    FOREIGN KEY (clinica_id, plano_id, objetivo_id) REFERENCES objetivos (clinica_id, plano_id, id)
);
CREATE INDEX estrategias_plano_idx ON estrategias (clinica_id, plano_id);

CREATE TABLE plano_adaptacoes (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    plano_id       uuid NOT NULL,
    descricao      text NOT NULL CHECK (length(btrim(descricao)) BETWEEN 2 AND 2000),
    contexto       text,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, plano_id) REFERENCES planos_terapeuticos (clinica_id, id)
);
CREATE INDEX plano_adaptacoes_plano_idx ON plano_adaptacoes (clinica_id, plano_id);

-- Versões substituídas ou encerradas ficam congeladas: corrigir = criar nova versão.
CREATE FUNCTION impedir_alteracao_plano_fechado() RETURNS trigger
    LANGUAGE plpgsql
AS $$
DECLARE
    v_plano_id uuid;
    v_status   text;
BEGIN
    IF TG_TABLE_NAME = 'planos_terapeuticos' THEN
        IF OLD.status IN ('substituido', 'encerrado') THEN
            RAISE EXCEPTION 'Plano % está fechado (status %) e não pode ser alterado', OLD.id, OLD.status
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF TG_OP = 'DELETE' THEN
        v_plano_id := OLD.plano_id;
    ELSE
        v_plano_id := NEW.plano_id;
    END IF;
    SELECT status INTO v_status FROM planos_terapeuticos WHERE id = v_plano_id;
    -- Plano fechado não muda. No plano vigente, os objetivos só mudam de
    -- acompanhamento (status, data de alcance, visibilidade no portal e ordem);
    -- o conteúdo do plano (descrição, critério, medida, estratégias...) só muda
    -- em rascunho, ou seja, em uma nova versão.
    IF v_status IN ('substituido', 'encerrado')
       OR (v_status = 'vigente' AND NOT (
               TG_TABLE_NAME = 'objetivos' AND TG_OP = 'UPDATE'
               AND (to_jsonb(NEW) - ARRAY['status', 'alcancado_em', 'visivel_responsaveis', 'ordem', 'atualizado_em'])
                 = (to_jsonb(OLD) - ARRAY['status', 'alcancado_em', 'visivel_responsaveis', 'ordem', 'atualizado_em']))) THEN
        RAISE EXCEPTION 'Plano % não está em rascunho (status %): crie uma nova versão', v_plano_id, v_status
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END
$$;

-- Primeira versão de um objetivo: objetivo_base_id aponta para ele mesmo.
CREATE FUNCTION definir_objetivo_base() RETURNS trigger
    LANGUAGE plpgsql
AS $$
BEGIN
    NEW.objetivo_base_id := coalesce(NEW.objetivo_base_id, NEW.id);
    RETURN NEW;
END
$$;

-- -----------------------------------------------------------------------------
-- 11. Agenda
-- -----------------------------------------------------------------------------

CREATE TABLE salas (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    nome           text NOT NULL CHECK (length(btrim(nome)) BETWEEN 1 AND 100),
    ativa          boolean NOT NULL DEFAULT true,
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id)
);
CREATE UNIQUE INDEX salas_nome_unico_idx ON salas (clinica_id, lower(nome));

CREATE TABLE disponibilidades (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id       uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    profissional_id  uuid NOT NULL,
    dia_semana       smallint NOT NULL CHECK (dia_semana BETWEEN 0 AND 6),  -- 0 = domingo (EXTRACT(DOW))
    hora_inicio      time NOT NULL,
    hora_fim         time NOT NULL,
    sala_id          uuid,
    vigente_de       date NOT NULL DEFAULT current_date,
    vigente_ate      date,
    criado_em        timestamptz NOT NULL DEFAULT now(),
    atualizado_em    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    FOREIGN KEY (clinica_id, sala_id) REFERENCES salas (clinica_id, id),
    CHECK (hora_fim > hora_inicio),
    CHECK (vigente_ate IS NULL OR vigente_ate >= vigente_de)
);
CREATE INDEX disponibilidades_profissional_idx ON disponibilidades (clinica_id, profissional_id, dia_semana);

-- Recorrência semanal (o caso real das clínicas: "toda terça e quinta às 14h").
-- As ocorrências são materializadas em agendamentos até gerada_ate; um job
-- diário estende o horizonte.
CREATE TABLE series_agendamento (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id             uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id             uuid NOT NULL,
    profissional_id        uuid NOT NULL,
    sala_id                uuid,
    intervalo_semanas      smallint NOT NULL DEFAULT 1 CHECK (intervalo_semanas BETWEEN 1 AND 4),
    dias_semana            smallint[] NOT NULL CHECK (cardinality(dias_semana) BETWEEN 1 AND 7
                               AND dias_semana <@ ARRAY[0, 1, 2, 3, 4, 5, 6]::smallint[]),
    hora_inicio            time NOT NULL,
    duracao_minutos        smallint NOT NULL CHECK (duracao_minutos BETWEEN 15 AND 240),
    data_inicio            date NOT NULL,
    data_fim               date,
    gerada_ate             date,
    encerrada_em           timestamptz,
    criado_por_usuario_id  uuid REFERENCES usuarios (id),
    criado_em              timestamptz NOT NULL DEFAULT now(),
    atualizado_em          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    FOREIGN KEY (clinica_id, sala_id) REFERENCES salas (clinica_id, id),
    CHECK (data_fim IS NULL OR data_fim >= data_inicio)
);
CREATE INDEX series_agendamento_horizonte_idx ON series_agendamento (gerada_ate) WHERE encerrada_em IS NULL;

CREATE TABLE agendamentos (
    id                         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id                 uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id                 uuid NOT NULL,
    profissional_id            uuid NOT NULL,
    sala_id                    uuid,
    serie_id                   uuid,
    inicio                     timestamptz NOT NULL,
    fim                        timestamptz NOT NULL,
    status                     text NOT NULL DEFAULT 'agendado' CHECK (status IN ('agendado', 'realizado', 'falta', 'cancelado')),
    falta_justificada          boolean,
    justificativa              text,
    status_alterado_em         timestamptz,
    status_alterado_por_usuario_id uuid REFERENCES usuarios (id),
    criado_por_usuario_id      uuid REFERENCES usuarios (id),
    criado_em                  timestamptz NOT NULL DEFAULT now(),
    atualizado_em              timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, id, crianca_id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    FOREIGN KEY (clinica_id, sala_id) REFERENCES salas (clinica_id, id),
    FOREIGN KEY (clinica_id, serie_id) REFERENCES series_agendamento (clinica_id, id),
    CHECK (fim > inicio AND fim - inicio <= interval '8 hours'),
    CHECK ((status = 'falta') = (falta_justificada IS NOT NULL)),
    -- falta justificada e cancelamento exigem justificativa
    CHECK (NOT (status = 'cancelado' OR falta_justificada) OR coalesce(length(btrim(justificativa)), 0) > 0)
);
CREATE INDEX agendamentos_profissional_inicio_idx ON agendamentos (clinica_id, profissional_id, inicio);
CREATE INDEX agendamentos_crianca_inicio_idx ON agendamentos (clinica_id, crianca_id, inicio);
CREATE INDEX agendamentos_sala_inicio_idx ON agendamentos (clinica_id, sala_id, inicio) WHERE sala_id IS NOT NULL;
CREATE INDEX agendamentos_clinica_inicio_idx ON agendamentos (clinica_id, inicio, status);
-- Job de materialização é idempotente: a mesma ocorrência não é criada duas vezes.
CREATE UNIQUE INDEX agendamentos_serie_ocorrencia_idx ON agendamentos (clinica_id, serie_id, inicio) WHERE serie_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- 12. Sessões e evolução
-- -----------------------------------------------------------------------------

-- Registro clínico de um atendimento realizado. A presença fica no status do
-- agendamento; a sessão só existe quando a criança foi atendida.
CREATE TABLE sessoes (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id             uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    agendamento_id         uuid NOT NULL,
    crianca_id             uuid NOT NULL,
    profissional_id        uuid NOT NULL,
    realizada_em           timestamptz NOT NULL,   -- cópia de agendamentos.inicio, para gráficos
    atividades             text[] NOT NULL DEFAULT '{}',
    observacoes_cifrado    bytea,
    status                 text NOT NULL DEFAULT 'rascunho' CHECK (status IN ('rascunho', 'finalizada', 'invalidada')),
    finalizada_em          timestamptz,
    invalidada_em          timestamptz,
    motivo_invalidacao     text,
    criado_por_usuario_id  uuid REFERENCES usuarios (id),
    criado_em              timestamptz NOT NULL DEFAULT now(),
    atualizado_em          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, id, crianca_id),
    UNIQUE (clinica_id, agendamento_id),     -- uma sessão por agendamento (idempotência natural)
    FOREIGN KEY (clinica_id, agendamento_id, crianca_id) REFERENCES agendamentos (clinica_id, id, crianca_id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    CHECK (status = 'rascunho' OR finalizada_em IS NOT NULL),
    CHECK ((status = 'invalidada') = (invalidada_em IS NOT NULL)),
    CHECK (status <> 'invalidada' OR coalesce(length(btrim(motivo_invalidacao)), 0) > 0)
);
CREATE INDEX sessoes_crianca_data_idx ON sessoes (clinica_id, crianca_id, realizada_em) WHERE status = 'finalizada';
CREATE INDEX sessoes_profissional_status_idx ON sessoes (clinica_id, profissional_id, status);

-- Uma medida por objetivo trabalhado na sessão.
CREATE TABLE sessao_objetivos (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    sessao_id      uuid NOT NULL,
    crianca_id     uuid NOT NULL,
    objetivo_id    uuid NOT NULL,
    valor          numeric(7, 2) NOT NULL,
    acertos        integer,
    tentativas     integer,
    observacao     text CHECK (length(observacao) <= 500),
    criado_em      timestamptz NOT NULL DEFAULT now(),
    atualizado_em  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, sessao_id, objetivo_id),
    -- sessão e objetivo precisam ser da MESMA criança (garantido pelas FKs compostas)
    FOREIGN KEY (clinica_id, sessao_id, crianca_id) REFERENCES sessoes (clinica_id, id, crianca_id),
    FOREIGN KEY (clinica_id, objetivo_id, crianca_id) REFERENCES objetivos (clinica_id, id, crianca_id),
    CHECK ((acertos IS NULL) = (tentativas IS NULL)),
    CHECK (tentativas IS NULL OR (tentativas > 0 AND acertos BETWEEN 0 AND tentativas))
);
CREATE INDEX sessao_objetivos_objetivo_idx ON sessao_objetivos (clinica_id, objetivo_id);

-- O valor precisa respeitar o tipo de medida definido no objetivo.
CREATE FUNCTION validar_medida_sessao() RETURNS trigger
    LANGUAGE plpgsql
AS $$
DECLARE
    o objetivos%ROWTYPE;
BEGIN
    SELECT * INTO o FROM objetivos WHERE id = NEW.objetivo_id;
    IF o.tipo_medida = 'escala' AND (NEW.valor < o.escala_min OR NEW.valor > o.escala_max) THEN
        RAISE EXCEPTION 'Valor % fora da escala %..% do objetivo', NEW.valor, o.escala_min, o.escala_max
            USING ERRCODE = 'check_violation';
    ELSIF o.tipo_medida = 'percentual' AND (NEW.valor < 0 OR NEW.valor > 100) THEN
        RAISE EXCEPTION 'Percentual % fora do intervalo 0..100', NEW.valor USING ERRCODE = 'check_violation';
    ELSIF o.tipo_medida = 'frequencia' AND (NEW.valor < 0 OR NEW.valor <> trunc(NEW.valor)) THEN
        RAISE EXCEPTION 'Frequência deve ser um inteiro não negativo (recebido %)', NEW.valor USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.tentativas IS NOT NULL AND o.tipo_medida <> 'percentual' THEN
        RAISE EXCEPTION 'Acertos/tentativas só se aplicam a objetivos percentuais' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

CREATE TABLE observacoes_profissionais (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id          uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id          uuid NOT NULL,
    profissional_id     uuid NOT NULL,
    data_referencia     date NOT NULL DEFAULT current_date,
    texto_cifrado       bytea NOT NULL,
    invalidada_em       timestamptz,
    motivo_invalidacao  text,
    criado_em           timestamptz NOT NULL DEFAULT now(),
    atualizado_em       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    CHECK ((invalidada_em IS NULL) = (motivo_invalidacao IS NULL))
);
CREATE INDEX observacoes_profissionais_crianca_idx ON observacoes_profissionais (clinica_id, crianca_id, data_referencia);

-- -----------------------------------------------------------------------------
-- 13. Família e portal
-- -----------------------------------------------------------------------------

CREATE TABLE observacoes_responsaveis (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id       uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id       uuid NOT NULL,
    responsavel_id   uuid NOT NULL,
    data_referencia  date NOT NULL DEFAULT current_date,
    texto_cifrado    bytea NOT NULL,
    removida_em      timestamptz,   -- o responsável pode retirar; a linha é retida
    criado_em        timestamptz NOT NULL DEFAULT now(),
    atualizado_em    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id, responsavel_id) REFERENCES crianca_responsavel (clinica_id, crianca_id, responsavel_id)
);
CREATE INDEX observacoes_responsaveis_crianca_idx ON observacoes_responsaveis (clinica_id, crianca_id, data_referencia)
    WHERE removida_em IS NULL;

CREATE TABLE atividades_casa (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id           uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id           uuid NOT NULL,
    profissional_id      uuid NOT NULL,
    objetivo_id          uuid,
    titulo               text NOT NULL CHECK (length(btrim(titulo)) BETWEEN 2 AND 200),
    instrucoes           text NOT NULL CHECK (length(btrim(instrucoes)) BETWEEN 2 AND 5000),
    frequencia_sugerida  text,
    material_documento_id uuid,
    status               text NOT NULL DEFAULT 'rascunho' CHECK (status IN ('rascunho', 'publicada', 'encerrada')),
    publicada_em         timestamptz,
    encerrada_em         timestamptz,
    criado_em            timestamptz NOT NULL DEFAULT now(),
    atualizado_em        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, profissional_id) REFERENCES profissionais (clinica_id, id),
    FOREIGN KEY (clinica_id, objetivo_id, crianca_id) REFERENCES objetivos (clinica_id, id, crianca_id),
    FOREIGN KEY (clinica_id, material_documento_id) REFERENCES documentos (clinica_id, id),
    CHECK (status = 'rascunho' OR publicada_em IS NOT NULL),
    CHECK ((status = 'encerrada') = (encerrada_em IS NOT NULL))
);
CREATE INDEX atividades_casa_crianca_idx ON atividades_casa (clinica_id, crianca_id, status);

CREATE TABLE comunicados (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id          uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    autor_usuario_id    uuid NOT NULL REFERENCES usuarios (id),
    titulo              text NOT NULL CHECK (length(btrim(titulo)) BETWEEN 2 AND 200),
    corpo               text NOT NULL CHECK (length(btrim(corpo)) BETWEEN 2 AND 10000),
    alcance             text NOT NULL CHECK (alcance IN ('todos_responsaveis', 'criancas_selecionadas')),
    publicado_em        timestamptz,
    criado_em           timestamptz NOT NULL DEFAULT now(),
    atualizado_em       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id)
);
CREATE INDEX comunicados_clinica_idx ON comunicados (clinica_id, publicado_em DESC);

-- Destinatários materializados na publicação: guarda quem recebeu e quando leu.
CREATE TABLE comunicado_destinatarios (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id      uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    comunicado_id   uuid NOT NULL,
    responsavel_id  uuid NOT NULL,
    crianca_id      uuid,
    lido_em         timestamptz,
    criado_em       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    UNIQUE (clinica_id, comunicado_id, responsavel_id),
    FOREIGN KEY (clinica_id, comunicado_id) REFERENCES comunicados (clinica_id, id),
    FOREIGN KEY (clinica_id, responsavel_id) REFERENCES responsaveis (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id)
);
CREATE INDEX comunicado_destinatarios_responsavel_idx ON comunicado_destinatarios (clinica_id, responsavel_id, lido_em);

-- -----------------------------------------------------------------------------
-- 14. Relatórios de evolução
-- -----------------------------------------------------------------------------

CREATE TABLE relatorios (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id              uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id              uuid NOT NULL,
    autor_profissional_id   uuid NOT NULL,
    titulo                  text NOT NULL CHECK (length(btrim(titulo)) BETWEEN 2 AND 200),
    periodo_inicio          date NOT NULL,
    periodo_fim             date NOT NULL,
    comparacao_inicio       date,
    comparacao_fim          date,
    -- Documento montado pelo profissional (seções, objetivos escolhidos, textos),
    -- serializado em JSON e cifrado na aplicação. Congelado ao finalizar.
    conteudo_cifrado        bytea,
    status                  text NOT NULL DEFAULT 'rascunho' CHECK (status IN ('rascunho', 'finalizado', 'liberado_responsaveis')),
    finalizado_em           timestamptz,
    liberado_em             timestamptz,
    liberado_por_usuario_id uuid REFERENCES usuarios (id),
    documento_id            uuid,    -- PDF gerado pelo worker
    criado_em               timestamptz NOT NULL DEFAULT now(),
    atualizado_em           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, autor_profissional_id) REFERENCES profissionais (clinica_id, id),
    FOREIGN KEY (clinica_id, documento_id) REFERENCES documentos (clinica_id, id),
    CHECK (periodo_fim >= periodo_inicio),
    CHECK ((comparacao_inicio IS NULL) = (comparacao_fim IS NULL)),
    CHECK (comparacao_fim IS NULL OR comparacao_fim >= comparacao_inicio),
    CHECK (status = 'rascunho' OR (finalizado_em IS NOT NULL AND conteudo_cifrado IS NOT NULL)),
    CHECK ((status = 'liberado_responsaveis') = (liberado_em IS NOT NULL)),
    CHECK (status <> 'liberado_responsaveis' OR (documento_id IS NOT NULL AND liberado_por_usuario_id IS NOT NULL))
);
CREATE INDEX relatorios_crianca_idx ON relatorios (clinica_id, crianca_id, status, periodo_fim DESC);

-- -----------------------------------------------------------------------------
-- 15. Direitos do titular, idempotência
-- -----------------------------------------------------------------------------

CREATE TABLE solicitacoes_titular (
    id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id               uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id               uuid NOT NULL,
    responsavel_id           uuid NOT NULL,
    tipo                     text NOT NULL CHECK (tipo IN ('confirmacao_e_acesso', 'correcao', 'portabilidade',
                                 'informacao_compartilhamento', 'revogacao_consentimento', 'eliminacao')),
    descricao                text,
    status                   text NOT NULL DEFAULT 'aberta' CHECK (status IN ('aberta', 'em_andamento', 'atendida', 'negada')),
    prazo_resposta           date NOT NULL,
    resposta                 text,
    documento_id             uuid,    -- pacote de exportação, quando houver
    atendida_por_usuario_id  uuid REFERENCES usuarios (id),
    concluida_em             timestamptz,
    criado_em                timestamptz NOT NULL DEFAULT now(),
    atualizado_em            timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id, responsavel_id) REFERENCES crianca_responsavel (clinica_id, crianca_id, responsavel_id),
    FOREIGN KEY (clinica_id, documento_id) REFERENCES documentos (clinica_id, id),
    CHECK ((status IN ('atendida', 'negada')) = (concluida_em IS NOT NULL)),
    CHECK (status <> 'negada' OR coalesce(length(btrim(resposta)), 0) > 0)
);
CREATE INDEX solicitacoes_titular_status_idx ON solicitacoes_titular (clinica_id, status, prazo_resposta);

-- Cabeçalho Idempotency-Key: repetir o mesmo POST devolve a mesma resposta.
CREATE TABLE chaves_idempotencia (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id        uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    usuario_id        uuid NOT NULL REFERENCES usuarios (id),
    chave             text NOT NULL CHECK (length(chave) BETWEEN 8 AND 128),
    rota              text NOT NULL,             -- ex.: 'POST /v1/sessoes'
    hash_requisicao   bytea NOT NULL CHECK (length(hash_requisicao) = 32),
    status_resposta   smallint,
    corpo_resposta    jsonb,
    criado_em         timestamptz NOT NULL DEFAULT now(),
    expira_em         timestamptz NOT NULL DEFAULT now() + interval '24 hours',
    UNIQUE (clinica_id, usuario_id, chave)
);
CREATE INDEX chaves_idempotencia_expiracao_idx ON chaves_idempotencia (expira_em);

-- -----------------------------------------------------------------------------
-- 16. Auditoria e histórico (somente inclusão)
-- -----------------------------------------------------------------------------

-- Quem fez o quê, quando, de onde, em qual clínica. Inclui LEITURA de dado clínico.
-- Sem FK para usuarios/clinicas: o registro sobrevive à anonimização dos titulares.
CREATE TABLE auditoria (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ocorrido_em           timestamptz NOT NULL DEFAULT now(),
    clinica_id            uuid,          -- nula em eventos da plataforma e de login sem clínica
    usuario_id            uuid,
    perfil                text,
    operador_plataforma   boolean NOT NULL DEFAULT false,
    acao                  text NOT NULL CHECK (acao ~ '^[a-z_]+(\.[a-z_]+)+$'),   -- ex.: crianca.perfil.ler
    recurso_tipo          text,
    recurso_id            uuid,
    crianca_id            uuid,          -- responde "quem acessou os dados desta criança?"
    resultado             text NOT NULL CHECK (resultado IN ('sucesso', 'negado', 'erro')),
    ip                    inet,
    user_agent            text,
    request_id            uuid,
    detalhes              jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(detalhes) = 'object')
);
CREATE INDEX auditoria_clinica_data_idx ON auditoria (clinica_id, ocorrido_em DESC);
CREATE INDEX auditoria_crianca_idx ON auditoria (clinica_id, crianca_id, ocorrido_em DESC) WHERE crianca_id IS NOT NULL;
CREATE INDEX auditoria_usuario_idx ON auditoria (usuario_id, ocorrido_em DESC);
CREATE INDEX auditoria_data_brin_idx ON auditoria USING brin (ocorrido_em);

-- Alterações campo a campo, gravadas por gatilho (a aplicação não consegue "esquecer").
CREATE TABLE historico_alteracoes (
    id                       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    clinica_id               uuid NOT NULL,
    tabela                   text NOT NULL,
    registro_id              uuid NOT NULL,
    operacao                 text NOT NULL CHECK (operacao IN ('INSERT', 'UPDATE', 'DELETE')),
    alterado_por_usuario_id  uuid,
    alterado_em              timestamptz NOT NULL DEFAULT now(),
    request_id               uuid,
    alteracoes               jsonb NOT NULL
);
CREATE INDEX historico_registro_idx ON historico_alteracoes (clinica_id, tabela, registro_id, alterado_em);
CREATE INDEX historico_data_brin_idx ON historico_alteracoes USING brin (alterado_em);

-- -----------------------------------------------------------------------------
-- 17. Fase 2: sugestões da IA (tabela pronta, sem uso no MVP)
-- -----------------------------------------------------------------------------
-- Toda sugestão nasce 'pendente' e só vira conteúdo clínico quando um
-- profissional aceita ou edita. Descartar exige motivo. Tudo fica registrado.
CREATE TABLE ia_sugestoes (
    id                             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id                     uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    crianca_id                     uuid NOT NULL,
    tipo                           text NOT NULL CHECK (tipo IN ('resumo_evolucao', 'tendencia', 'rascunho_relatorio',
                                       'objetivo_reavaliar', 'consolidacao_multidisciplinar')),
    solicitado_por_usuario_id      uuid NOT NULL REFERENCES usuarios (id),
    -- ids dos registros usados como entrada (não o conteúdo), para rastrear a origem
    referencias_entrada            jsonb NOT NULL CHECK (jsonb_typeof(referencias_entrada) = 'object'),
    provedor                       text NOT NULL,
    modelo                         text NOT NULL,
    versao_prompt                  text NOT NULL,
    conteudo_sugerido_cifrado      bytea NOT NULL,
    status                         text NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'aceita', 'editada', 'descartada')),
    decidido_por_profissional_id   uuid,
    decidido_em                    timestamptz,
    conteudo_final_cifrado         bytea,
    motivo_descarte                text,
    destino_tipo                   text,      -- onde o conteúdo aceito foi usado, ex.: 'relatorio'
    destino_id                     uuid,
    criado_em                      timestamptz NOT NULL DEFAULT now(),
    atualizado_em                  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id),
    FOREIGN KEY (clinica_id, decidido_por_profissional_id) REFERENCES profissionais (clinica_id, id),
    CHECK ((status = 'pendente') = (decidido_em IS NULL)),
    CHECK ((status = 'pendente') = (decidido_por_profissional_id IS NULL)),
    CHECK ((status = 'editada') = (conteudo_final_cifrado IS NOT NULL)),
    CHECK ((status = 'descartada') = (motivo_descarte IS NOT NULL))
);
CREATE INDEX ia_sugestoes_crianca_idx ON ia_sugestoes (clinica_id, crianca_id, status);

-- -----------------------------------------------------------------------------
-- 18. Gatilhos
-- -----------------------------------------------------------------------------

-- atualizado_em automático
DO $$
DECLARE
    t text;
BEGIN
    FOR t IN
        SELECT c.table_name
          FROM information_schema.columns c
         WHERE c.table_schema = 'neurothay' AND c.column_name = 'atualizado_em'
    LOOP
        EXECUTE format('CREATE TRIGGER definir_atualizado_em BEFORE UPDATE ON %I
                        FOR EACH ROW EXECUTE FUNCTION definir_atualizado_em()', t);
    END LOOP;
END
$$;

-- Histórico de alterações nas tabelas de cadastro, clínicas e de agenda.
DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'vinculos', 'profissionais', 'criancas', 'responsaveis', 'crianca_responsavel',
        'consentimentos', 'documentos', 'perfil_crianca', 'diagnosticos', 'sensibilidades_sensoriais',
        'interesses', 'necessidades_adaptacao', 'equipe_crianca', 'planos_terapeuticos',
        'plano_frequencias', 'objetivos', 'objetivo_habilidades', 'estrategias', 'plano_adaptacoes',
        'agendamentos', 'sessoes', 'sessao_objetivos', 'observacoes_profissionais',
        'observacoes_responsaveis', 'atividades_casa', 'relatorios', 'solicitacoes_titular', 'ia_sugestoes'
    ] LOOP
        EXECUTE format('CREATE TRIGGER registrar_alteracao AFTER INSERT OR UPDATE OR DELETE ON %I
                        FOR EACH ROW EXECUTE FUNCTION registrar_alteracao()', t);
    END LOOP;
END
$$;

CREATE TRIGGER impedir_alteracao_plano_fechado BEFORE UPDATE ON planos_terapeuticos
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_plano_fechado();
CREATE TRIGGER impedir_alteracao_plano_fechado BEFORE INSERT OR UPDATE OR DELETE ON objetivos
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_plano_fechado();
CREATE TRIGGER impedir_alteracao_plano_fechado BEFORE INSERT OR UPDATE OR DELETE ON estrategias
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_plano_fechado();
CREATE TRIGGER impedir_alteracao_plano_fechado BEFORE INSERT OR UPDATE OR DELETE ON plano_adaptacoes
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_plano_fechado();
CREATE TRIGGER impedir_alteracao_plano_fechado BEFORE INSERT OR UPDATE OR DELETE ON plano_frequencias
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_plano_fechado();

CREATE TRIGGER definir_objetivo_base BEFORE INSERT ON objetivos
    FOR EACH ROW EXECUTE FUNCTION definir_objetivo_base();

CREATE TRIGGER validar_medida_sessao BEFORE INSERT OR UPDATE ON sessao_objetivos
    FOR EACH ROW EXECUTE FUNCTION validar_medida_sessao();

CREATE TRIGGER somente_inclusao BEFORE UPDATE OR DELETE ON auditoria
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_registro();
CREATE TRIGGER somente_inclusao_truncate BEFORE TRUNCATE ON auditoria
    FOR EACH STATEMENT EXECUTE FUNCTION impedir_alteracao_registro();
CREATE TRIGGER somente_inclusao BEFORE UPDATE OR DELETE ON historico_alteracoes
    FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_registro();
CREATE TRIGGER somente_inclusao_truncate BEFORE TRUNCATE ON historico_alteracoes
    FOR EACH STATEMENT EXECUTE FUNCTION impedir_alteracao_registro();

-- -----------------------------------------------------------------------------
-- 19. Row-Level Security
-- -----------------------------------------------------------------------------
-- ENABLE liga a RLS; FORCE faz valer também para o dono das tabelas.
-- Um papel sem política em uma tabela não enxerga nenhuma linha dela.

-- 19.1 Tabelas de clínica: uma política de isolamento para neurothay_app.
ALTER TABLE vinculos ENABLE ROW LEVEL SECURITY;
ALTER TABLE vinculos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON vinculos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE profissionais ENABLE ROW LEVEL SECURITY;
ALTER TABLE profissionais FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON profissionais TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE criancas ENABLE ROW LEVEL SECURITY;
ALTER TABLE criancas FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON criancas TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE responsaveis ENABLE ROW LEVEL SECURITY;
ALTER TABLE responsaveis FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON responsaveis TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE crianca_responsavel ENABLE ROW LEVEL SECURITY;
ALTER TABLE crianca_responsavel FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON crianca_responsavel TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE convites ENABLE ROW LEVEL SECURITY;
ALTER TABLE convites FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON convites TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE documentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE documentos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON documentos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE termos_consentimento ENABLE ROW LEVEL SECURITY;
ALTER TABLE termos_consentimento FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON termos_consentimento TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE consentimentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE consentimentos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON consentimentos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE perfil_crianca ENABLE ROW LEVEL SECURITY;
ALTER TABLE perfil_crianca FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON perfil_crianca TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE diagnosticos ENABLE ROW LEVEL SECURITY;
ALTER TABLE diagnosticos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON diagnosticos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE sensibilidades_sensoriais ENABLE ROW LEVEL SECURITY;
ALTER TABLE sensibilidades_sensoriais FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON sensibilidades_sensoriais TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE interesses ENABLE ROW LEVEL SECURITY;
ALTER TABLE interesses FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON interesses TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE necessidades_adaptacao ENABLE ROW LEVEL SECURITY;
ALTER TABLE necessidades_adaptacao FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON necessidades_adaptacao TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE equipe_crianca ENABLE ROW LEVEL SECURITY;
ALTER TABLE equipe_crianca FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON equipe_crianca TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE areas ENABLE ROW LEVEL SECURITY;
ALTER TABLE areas FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON areas TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE habilidades ENABLE ROW LEVEL SECURITY;
ALTER TABLE habilidades FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON habilidades TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE planos_terapeuticos ENABLE ROW LEVEL SECURITY;
ALTER TABLE planos_terapeuticos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON planos_terapeuticos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE plano_frequencias ENABLE ROW LEVEL SECURITY;
ALTER TABLE plano_frequencias FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON plano_frequencias TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE objetivos ENABLE ROW LEVEL SECURITY;
ALTER TABLE objetivos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON objetivos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE objetivo_habilidades ENABLE ROW LEVEL SECURITY;
ALTER TABLE objetivo_habilidades FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON objetivo_habilidades TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE estrategias ENABLE ROW LEVEL SECURITY;
ALTER TABLE estrategias FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON estrategias TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE plano_adaptacoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE plano_adaptacoes FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON plano_adaptacoes TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE salas ENABLE ROW LEVEL SECURITY;
ALTER TABLE salas FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON salas TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE disponibilidades ENABLE ROW LEVEL SECURITY;
ALTER TABLE disponibilidades FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON disponibilidades TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE series_agendamento ENABLE ROW LEVEL SECURITY;
ALTER TABLE series_agendamento FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON series_agendamento TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE agendamentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE agendamentos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON agendamentos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE sessoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessoes FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON sessoes TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE sessao_objetivos ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessao_objetivos FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON sessao_objetivos TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE observacoes_profissionais ENABLE ROW LEVEL SECURITY;
ALTER TABLE observacoes_profissionais FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON observacoes_profissionais TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE observacoes_responsaveis ENABLE ROW LEVEL SECURITY;
ALTER TABLE observacoes_responsaveis FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON observacoes_responsaveis TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE atividades_casa ENABLE ROW LEVEL SECURITY;
ALTER TABLE atividades_casa FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON atividades_casa TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE comunicados ENABLE ROW LEVEL SECURITY;
ALTER TABLE comunicados FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON comunicados TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE comunicado_destinatarios ENABLE ROW LEVEL SECURITY;
ALTER TABLE comunicado_destinatarios FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON comunicado_destinatarios TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE relatorios ENABLE ROW LEVEL SECURITY;
ALTER TABLE relatorios FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON relatorios TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE solicitacoes_titular ENABLE ROW LEVEL SECURITY;
ALTER TABLE solicitacoes_titular FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON solicitacoes_titular TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE chaves_idempotencia ENABLE ROW LEVEL SECURITY;
ALTER TABLE chaves_idempotencia FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON chaves_idempotencia TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE historico_alteracoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE historico_alteracoes FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON historico_alteracoes TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

ALTER TABLE ia_sugestoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE ia_sugestoes FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON ia_sugestoes TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

-- 19.2 clinicas: a API só enxerga a própria clínica; a plataforma vê todas.
ALTER TABLE clinicas ENABLE ROW LEVEL SECURITY;
ALTER TABLE clinicas FORCE ROW LEVEL SECURITY;
CREATE POLICY propria_clinica ON clinicas TO neurothay_app
    USING (id = app_clinica_id());
CREATE POLICY leitura_auth ON clinicas FOR SELECT TO neurothay_auth
    USING (true);   -- nome das clínicas na tela de escolha após o login
CREATE POLICY gestao_plataforma ON clinicas TO neurothay_plataforma
    USING (true) WITH CHECK (true);

-- 19.3 Identidade global.
ALTER TABLE usuarios ENABLE ROW LEVEL SECURITY;
ALTER TABLE usuarios FORCE ROW LEVEL SECURITY;
-- Na API: o próprio usuário e quem tem vínculo com a clínica atual.
CREATE POLICY usuarios_da_clinica ON usuarios FOR SELECT TO neurothay_app
    USING (id = app_usuario_id()
           OR EXISTS (SELECT 1 FROM vinculos v WHERE v.usuario_id = usuarios.id AND v.clinica_id = app_clinica_id()));
CREATE POLICY proprio_usuario ON usuarios FOR UPDATE TO neurothay_app
    USING (id = app_usuario_id()) WITH CHECK (id = app_usuario_id());
CREATE POLICY identidade_auth ON usuarios TO neurothay_auth
    USING (true) WITH CHECK (true);

ALTER TABLE credenciais_usuario ENABLE ROW LEVEL SECURITY;
ALTER TABLE credenciais_usuario FORCE ROW LEVEL SECURITY;
CREATE POLICY identidade_auth ON credenciais_usuario TO neurothay_auth USING (true) WITH CHECK (true);

ALTER TABLE sessoes_autenticacao ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessoes_autenticacao FORCE ROW LEVEL SECURITY;
CREATE POLICY identidade_auth ON sessoes_autenticacao TO neurothay_auth USING (true) WITH CHECK (true);

ALTER TABLE tokens_redefinicao_senha ENABLE ROW LEVEL SECURITY;
ALTER TABLE tokens_redefinicao_senha FORCE ROW LEVEL SECURITY;
CREATE POLICY identidade_auth ON tokens_redefinicao_senha TO neurothay_auth USING (true) WITH CHECK (true);

ALTER TABLE operadores_plataforma ENABLE ROW LEVEL SECURITY;
ALTER TABLE operadores_plataforma FORCE ROW LEVEL SECURITY;
CREATE POLICY leitura_auth ON operadores_plataforma FOR SELECT TO neurothay_auth USING (true);
CREATE POLICY leitura_plataforma ON operadores_plataforma FOR SELECT TO neurothay_plataforma USING (true);

-- 19.4 Exceções controladas para o módulo de identidade e a plataforma.
-- Login: depois de validar a senha, o auth define app.usuario_id e lista os
-- vínculos só daquele usuário.
CREATE POLICY vinculos_do_usuario ON vinculos FOR SELECT TO neurothay_auth
    USING (usuario_id = app_usuario_id());
-- Aceite de convite: o auth localiza o convite pelo hash do token (sem clínica ainda).
CREATE POLICY convites_auth_leitura ON convites FOR SELECT TO neurothay_auth USING (true);
CREATE POLICY convites_auth_aceite ON convites FOR UPDATE TO neurothay_auth USING (true) WITH CHECK (true);
-- A plataforma só pode convidar o primeiro gestor de uma clínica.
CREATE POLICY convite_gestor_plataforma ON convites FOR INSERT TO neurothay_plataforma
    WITH CHECK (perfil = 'gestor');
CREATE POLICY convites_plataforma_leitura ON convites FOR SELECT TO neurothay_plataforma
    USING (perfil = 'gestor');

-- 19.5 Auditoria: a clínica lê e grava a própria trilha; auth e plataforma só gravam
-- (a plataforma lê apenas os eventos sem clínica, que são dela).
ALTER TABLE auditoria ENABLE ROW LEVEL SECURITY;
ALTER TABLE auditoria FORCE ROW LEVEL SECURITY;
CREATE POLICY auditoria_clinica_leitura ON auditoria FOR SELECT TO neurothay_app
    USING (clinica_id = app_clinica_id());
CREATE POLICY auditoria_clinica_inclusao ON auditoria FOR INSERT TO neurothay_app
    WITH CHECK (clinica_id = app_clinica_id());
CREATE POLICY auditoria_auth_inclusao ON auditoria FOR INSERT TO neurothay_auth
    WITH CHECK (true);
CREATE POLICY auditoria_plataforma_inclusao ON auditoria FOR INSERT TO neurothay_plataforma
    WITH CHECK (operador_plataforma);
CREATE POLICY auditoria_plataforma_leitura ON auditoria FOR SELECT TO neurothay_plataforma
    USING (clinica_id IS NULL);

-- -----------------------------------------------------------------------------
-- 20. Privilégios (GRANT): a segunda barreira, independente das políticas
-- -----------------------------------------------------------------------------

-- API em contexto de clínica: lê e escreve, mas sem DELETE físico em dado clínico.
GRANT SELECT, INSERT, UPDATE ON
    vinculos, profissionais, criancas, responsaveis, crianca_responsavel, convites, documentos,
    termos_consentimento, consentimentos, perfil_crianca, diagnosticos, sensibilidades_sensoriais,
    interesses, necessidades_adaptacao, equipe_crianca, areas, habilidades, planos_terapeuticos,
    plano_frequencias, objetivos, objetivo_habilidades, estrategias, plano_adaptacoes, salas,
    disponibilidades, series_agendamento, agendamentos, sessoes, sessao_objetivos,
    observacoes_profissionais, observacoes_responsaveis, atividades_casa, comunicados,
    comunicado_destinatarios, relatorios, solicitacoes_titular, chaves_idempotencia, ia_sugestoes
TO neurothay_app;
-- DELETE só em itens de lista editáveis (o gatilho de histórico guarda a linha
-- apagada), em objetivos de plano em rascunho (o gatilho do plano barra os
-- demais) e em chaves de idempotência expiradas.
GRANT DELETE ON
    sensibilidades_sensoriais, interesses, necessidades_adaptacao, plano_frequencias, objetivos,
    objetivo_habilidades, estrategias, plano_adaptacoes, disponibilidades, sessao_objetivos,
    chaves_idempotencia
TO neurothay_app;
GRANT SELECT ON clinicas TO neurothay_app;
GRANT UPDATE (nome, razao_social, fuso_horario, encarregado_nome, encarregado_email, configuracoes) ON clinicas TO neurothay_app;
GRANT SELECT ON usuarios TO neurothay_app;
GRANT UPDATE (nome, telefone) ON usuarios TO neurothay_app;
GRANT SELECT, INSERT ON auditoria, historico_alteracoes TO neurothay_app;

-- Identidade.
GRANT SELECT, INSERT, UPDATE ON usuarios, credenciais_usuario, sessoes_autenticacao, tokens_redefinicao_senha TO neurothay_auth;
GRANT SELECT ON operadores_plataforma, clinicas, vinculos TO neurothay_auth;
GRANT SELECT, UPDATE (aceito_em, aceito_por_usuario_id) ON convites TO neurothay_auth;
GRANT INSERT ON auditoria TO neurothay_auth;

-- Plataforma: clínicas, convite do primeiro gestor e a própria auditoria. Nada clínico.
GRANT SELECT, INSERT, UPDATE ON clinicas TO neurothay_plataforma;
GRANT SELECT, INSERT ON convites TO neurothay_plataforma;
GRANT SELECT ON operadores_plataforma TO neurothay_plataforma;
GRANT SELECT, INSERT ON auditoria TO neurothay_plataforma;

-- Funções de contexto usadas nas políticas.
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA neurothay FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_clinica_id(), app_usuario_id(), app_request_id()
    TO neurothay_app, neurothay_auth, neurothay_plataforma;
GRANT EXECUTE ON FUNCTION definir_atualizado_em(), registrar_alteracao(), impedir_alteracao_registro(),
    impedir_alteracao_plano_fechado(), validar_medida_sessao(), definir_objetivo_base()
    TO neurothay_app, neurothay_auth, neurothay_plataforma;

-- -----------------------------------------------------------------------------
-- 21. Conflitos de agenda no banco (quando btree_gist existir)
-- -----------------------------------------------------------------------------
-- Impede dois agendamentos ativos sobrepostos para o mesmo profissional ou a
-- mesma sala. Sem a extensão, a API faz a mesma verificação dentro da
-- transação, com bloqueio por profissional (pg_advisory_xact_lock).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'btree_gist') THEN
        ALTER TABLE agendamentos ADD CONSTRAINT agendamentos_sem_conflito_profissional
            EXCLUDE USING gist (clinica_id WITH =, profissional_id WITH =, tstzrange(inicio, fim) WITH &&)
            WHERE (status IN ('agendado', 'realizado'));
        ALTER TABLE agendamentos ADD CONSTRAINT agendamentos_sem_conflito_sala
            EXCLUDE USING gist (clinica_id WITH =, sala_id WITH =, tstzrange(inicio, fim) WITH &&)
            WHERE (status IN ('agendado', 'realizado') AND sala_id IS NOT NULL);
        RAISE NOTICE 'btree_gist presente: restrições de conflito de agenda criadas';
    ELSE
        RAISE NOTICE 'btree_gist ausente: conflito de agenda verificado na aplicação';
    END IF;
END
$$;

COMMIT;
