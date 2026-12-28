-- Migração 0001 (esquema inicial), parte 07_rls.
-- Trecho literal de docs/banco/schema.sql (seção 19), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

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
