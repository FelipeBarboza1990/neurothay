-- Migração 0001 (esquema inicial), parte 02_extensoes.
-- Trecho literal de docs/banco/schema.sql (seção 1), que segue como referência do desenho.
-- Arquivo congelado: mudanças no esquema entram em uma migração nova, nunca aqui.

-- Extensão opcional (disponível no RDS/Aurora e na imagem oficial postgres:16).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'btree_gist') THEN
        CREATE EXTENSION IF NOT EXISTS btree_gist;
    END IF;
END
$$;
