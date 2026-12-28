#!/usr/bin/env bash
# Provisionamento local dos papéis do banco (roda uma vez, quando o volume do PostgreSQL é criado).
#
# Faz no Compose o que a infraestrutura faz em homologação e produção antes da primeira
# migração (docs/06_banco_de_dados.md, seção 6.13): cria os papéis de grupo sem login e o login
# da API, membro só de neurothay_app (sem SUPERUSER, sem BYPASSRLS). As migrações rodam com o
# superusuário do contêiner (POSTGRES_USER) e encontram os papéis prontos.
# Sem "set -euo pipefail": o entrypoint da imagem carrega este arquivo com "source" e já usa -e.

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v senha_api="$NEUROTHAY_SENHA_API" <<'SQL'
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

CREATE ROLE neurothay_api LOGIN PASSWORD :'senha_api'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS IN ROLE neurothay_app;
SQL
