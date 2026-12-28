-- Migração 0001 (esquema inicial), parte 09_conflitos_agenda.
-- Trecho literal de docs/banco/schema.sql (seção 21), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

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
