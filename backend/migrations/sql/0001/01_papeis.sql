-- Migração 0001 (esquema inicial), parte 01_papeis.
-- Trecho literal de docs/banco/schema.sql (seção 1), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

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
