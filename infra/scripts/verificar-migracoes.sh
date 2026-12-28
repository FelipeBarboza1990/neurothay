#!/usr/bin/env bash
# Confere as migrações Alembic num PostgreSQL vazio (docs/06_banco_de_dados.md, seção 6.13):
#   1. alembic upgrade head; alembic check (modelos SQLAlchemy == banco migrado);
#      downgrade -1; upgrade head; alembic check de novo;
#   2. consulta de catálogo da seção 6.13: nenhuma tabela sem RLS ativada e forçada, nenhuma
#      tabela com clinica_id sem política para neurothay_app;
#   3. docs/banco/teste_rls.sql no banco migrado: as 14 verificações de isolamento passam, o que
#      prova que a migração cria o banco desenhado em docs/banco/schema.sql.
#
# Variáveis (mesmo banco, vazio, login superusuário: a migração cria os papéis de grupo e o
# teste_rls.sql cria logins de teste):
#   NEUROTHAY_BANCO_URL_MIGRACOES   URL do SQLAlchemy para o Alembic
#   PGHOST PGPORT PGUSER PGPASSWORD PGDATABASE   conexão do psql
# EXIGIR_BTREE_GIST=1 faz o script falhar se as restrições de conflito de agenda não forem
# criadas (a imagem postgres:16 da CI tem a extensão btree_gist).
#
# Uso (na raiz do repositório, com uv e psql no PATH):
#   infra/scripts/verificar-migracoes.sh
set -euo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
saida_rls="$(mktemp)"
trap 'rm -f "$saida_rls"' EXIT

alembic() {
    echo "==> alembic $*"
    (cd "$raiz/backend" && uv run --locked alembic "$@")
}

alembic upgrade head
alembic check
alembic downgrade -1
alembic upgrade head
alembic check

echo "==> Consulta de catálogo da seção 6.13 (precisa devolver zero linhas)"
sem_rls="$(psql -X -At -v ON_ERROR_STOP=1 <<'SQL'
SELECT c.relname
  FROM pg_class c
 WHERE c.relnamespace = 'neurothay'::regnamespace AND c.relkind = 'r'
   AND (NOT c.relrowsecurity OR NOT c.relforcerowsecurity
        OR (EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attname = 'clinica_id' AND a.attnotnull)
            AND NOT EXISTS (SELECT 1 FROM pg_policies p
                             WHERE p.schemaname = 'neurothay' AND p.tablename = c.relname
                               AND 'neurothay_app' = ANY (p.roles))));
SQL
)"
if [[ -n "$sem_rls" ]]; then
    echo "FALHOU: tabelas sem RLS completa: $sem_rls" >&2
    exit 1
fi
echo "nenhuma tabela sem RLS"

exclusoes="$(psql -X -At -v ON_ERROR_STOP=1 -c \
    "SELECT count(*) FROM pg_constraint WHERE conname LIKE 'agendamentos_sem_conflito_%' AND contype = 'x'")"
echo "restrições de conflito de agenda (btree_gist): $exclusoes"
if [[ "${EXIGIR_BTREE_GIST:-0}" == "1" && "$exclusoes" != "2" ]]; then
    echo "FALHOU: btree_gist ausente; restrições de conflito de agenda não foram criadas" >&2
    exit 1
fi

echo "==> Executando docs/banco/teste_rls.sql no banco migrado"
if ! psql -X -v ON_ERROR_STOP=1 -f "$raiz/docs/banco/teste_rls.sql" >"$saida_rls" 2>&1; then
    cat "$saida_rls"
    echo "FALHOU: teste_rls.sql abortou" >&2
    exit 1
fi
cat "$saida_rls"

# Cada verificação imprime "OK n:"; exigimos as 14, sem repetição nem falta.
encontradas="$(grep -oE 'NOTICE:  OK [0-9]+:' "$saida_rls" | grep -oE '[0-9]+' | sort -n | uniq | paste -sd ' ')"
esperadas="$(seq 1 14 | paste -sd ' ')"
if [[ "$encontradas" != "$esperadas" ]]; then
    echo "FALHOU: verificações encontradas [$encontradas], esperadas [$esperadas]" >&2
    exit 1
fi
if grep -q "FALHOU" "$saida_rls"; then
    echo "FALHOU: o teste de RLS relatou falha" >&2
    exit 1
fi
echo "==> Migrações e RLS conferidas: alembic check sem divergência e 14 de 14 verificações OK"
