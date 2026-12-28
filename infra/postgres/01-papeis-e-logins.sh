#!/usr/bin/env bash
# Provisionamento local dos papéis do banco (roda uma vez, quando o volume do PostgreSQL é criado).
#
# Faz no Compose o que a infraestrutura faz em homologação e produção antes da primeira
# migração (docs/06_banco_de_dados.md, seção 6.13): cria os papéis de grupo sem login e um
# login por papel usado pela aplicação (sem SUPERUSER, sem BYPASSRLS):
#   neurothay_api             membro de neurothay_app         (API e worker: dados de clínica)
#   neurothay_api_auth        membro de neurothay_auth        (login, refresh, senha, convites)
#   neurothay_api_plataforma  membro de neurothay_plataforma  (painel do operador)
# Logins separados porque um login com dois papéis somaria as políticas de RLS dos dois.
# As migrações rodam com o superusuário do contêiner (POSTGRES_USER) e encontram os papéis prontos.
# Sem "set -euo pipefail": o entrypoint da imagem carrega este arquivo com "source" e já usa -e.

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v senha_api="$NEUROTHAY_SENHA_API" \
    -v senha_auth="$NEUROTHAY_SENHA_AUTH" \
    -v senha_plataforma="$NEUROTHAY_SENHA_PLATAFORMA" <<'SQL'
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
CREATE ROLE neurothay_api_auth LOGIN PASSWORD :'senha_auth'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS IN ROLE neurothay_auth;
CREATE ROLE neurothay_api_plataforma LOGIN PASSWORD :'senha_plataforma'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS IN ROLE neurothay_plataforma;
SQL
