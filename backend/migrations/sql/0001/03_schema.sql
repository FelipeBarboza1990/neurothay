-- Migração 0001 (esquema inicial), parte 03_schema.
-- Trecho literal de docs/banco/schema.sql (seção 1), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

CREATE SCHEMA neurothay AUTHORIZATION neurothay_owner;
GRANT USAGE ON SCHEMA neurothay TO neurothay_app, neurothay_auth, neurothay_plataforma;
