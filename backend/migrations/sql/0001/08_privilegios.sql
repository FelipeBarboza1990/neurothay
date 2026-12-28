-- Migração 0001 (esquema inicial), parte 08_privilegios.
-- Trecho literal de docs/banco/schema.sql (seção 20), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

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
