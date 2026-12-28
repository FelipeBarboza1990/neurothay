-- Migração 0001 (esquema inicial), parte 04_funcoes.
-- Trecho literal de docs/banco/schema.sql (seção 2), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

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
