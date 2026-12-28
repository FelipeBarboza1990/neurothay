-- Migração 0001 (esquema inicial), parte 06_gatilhos.
-- Trecho literal de docs/banco/schema.sql (seção 18), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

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
