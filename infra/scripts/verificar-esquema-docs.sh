#!/usr/bin/env bash
# Aplica docs/banco/schema.sql e docs/banco/teste_rls.sql num PostgreSQL vazio e confere
# as 14 verificações de isolamento entre clínicas (RLS).
#
# Vale até a etapa 2, quando as migrações Alembic substituem o schema.sql como fonte.
#
# Conexão pelas variáveis padrão do libpq (PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE),
# com um superusuário: o schema cria papéis e o teste troca de papel com SET ROLE.
# EXIGIR_BTREE_GIST=1 faz o script falhar se as restrições de conflito de agenda não
# forem criadas (a imagem postgres:16 da CI tem a extensão btree_gist).
#
# Uso (na raiz do repositório):
#   PGHOST=localhost PGUSER=postgres PGDATABASE=neurothay_docs infra/scripts/verificar-esquema-docs.sh
set -euo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
saida_esquema="$(mktemp)"
saida_rls="$(mktemp)"
trap 'rm -f "$saida_esquema" "$saida_rls"' EXIT

echo "==> Aplicando docs/banco/schema.sql"
if ! psql -X -v ON_ERROR_STOP=1 -f "$raiz/docs/banco/schema.sql" >"$saida_esquema" 2>&1; then
    cat "$saida_esquema"
    echo "FALHOU: schema.sql não foi aplicado" >&2
    exit 1
fi
grep -E "btree_gist (presente|ausente)" "$saida_esquema" || true

if [[ "${EXIGIR_BTREE_GIST:-0}" == "1" ]] \
    && ! grep -q "btree_gist presente" "$saida_esquema"; then
    echo "FALHOU: btree_gist ausente; restrições de conflito de agenda não foram criadas" >&2
    exit 1
fi

echo "==> Executando docs/banco/teste_rls.sql"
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
echo "==> Esquema e RLS conferidos: 14 de 14 verificações OK"
