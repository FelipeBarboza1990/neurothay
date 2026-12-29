#!/usr/bin/env bash
# Fumaça do ambiente Docker Compose depois de "up" e dos seeds (job "compose" da CI):
#   1. login com senha + TOTP de um usuário fictício (código pelo CLI de desenvolvimento);
#   2. /me com o access token e renovação pelo cookie de refresh;
#   3. pedido de redefinição de senha -> o worker envia o e-mail -> ele chega ao Mailpit;
#   4. relatório: o PDF dos seeds está no MinIO; um relatório novo é finalizado, o worker gera
#      o PDF (WeasyPrint) e grava no MinIO, e a URL assinada baixa um PDF de verdade.
#
# Uso (na raiz do repositório): COMPOSE_FILE=infra/docker-compose.yml infra/scripts/smoke-compose.sh
# Precisa de curl e jq.
set -euo pipefail

api="${API_URL:-http://127.0.0.1:8000/v1}"
mailpit="${MAILPIT_URL:-http://127.0.0.1:8025}"
email="renata@clinica-alfa.example"
senha="NeuroThay-dev-2026!"
cookies="$(mktemp)"
pdf="$(mktemp)"
trap 'rm -f "$cookies" "$cookies.ana" "$pdf"' EXIT

# Login com senha + TOTP; imprime a resposta de /auth/2fa/verificar (cookie de refresh em $2).
entrar() {
    local quem="$1" jarra="$2" desafio codigo
    desafio="$(curl -fsS "$api/auth/login" -H 'Content-Type: application/json' \
        -d "{\"email\":\"$quem\",\"senha\":\"$senha\"}" | jq -er 'select(.etapa == "segundo_fator") | .desafio_2fa')"
    codigo="$(docker compose run --rm --no-deps -T -e NEUROTHAY_AMBIENTE=local api python -m neurothay.totp "$quem" 2>/dev/null | tr -d '\r')"
    curl -fsS -c "$jarra" "$api/auth/2fa/verificar" -H 'Content-Type: application/json' \
        -d "{\"desafio_2fa\":\"$desafio\",\"codigo\":\"$codigo\"}"
}

# Baixa a URL assinada do PDF do relatório $1 (token em $2) e confere que é um PDF.
baixar_pdf() {
    local url
    url="$(curl -fsS "$api/relatorios/$1/pdf" -H "Authorization: Bearer $2" | jq -er '.url')"
    curl -fsS -o "$pdf" "$url"
    test "$(head -c 5 "$pdf")" = "%PDF-"
}

echo "==> Login de $email"
resultado="$(entrar "$email" "$cookies")"
token="$(jq -er 'select(.etapa == "concluido") | .tokens.access_token' <<<"$resultado")"

echo "==> /me e refresh"
curl -fsS "$api/me" -H "Authorization: Bearer $token" | jq -e '.contexto_atual.perfil == "gestor"' >/dev/null
curl -fsS -b "$cookies" -c "$cookies" -X POST "$api/auth/refresh" | jq -e '.access_token' >/dev/null

echo "==> Relatório: PDF dos seeds no MinIO e PDF novo gerado pelo worker"
ana="$(entrar ana@clinica-alfa.example "$cookies.ana" | jq -er '.tokens.access_token')"
lucas="$(curl -fsS "$api/criancas?busca=Lucas" -H "Authorization: Bearer $ana" |
    jq -er '.dados[] | select(.nome == "Lucas F.") | .id')"
liberado="$(curl -fsS "$api/criancas/$lucas/relatorios" -H "Authorization: Bearer $ana" |
    jq -er '[.dados[] | select(.status == "liberado_responsaveis")][0].id')"
baixar_pdf "$liberado" "$ana"
novo="$(curl -fsS "$api/criancas/$lucas/relatorios" -H "Authorization: Bearer $ana" -H 'Content-Type: application/json' \
    -d '{"titulo":"Fumaça da CI","periodo_inicio":"2026-12-01","periodo_fim":"2026-12-22"}' | jq -er '.id')"
curl -fsS -o /dev/null -w '%{http_code}\n' -X POST "$api/relatorios/$novo/finalizar" \
    -H "Authorization: Bearer $ana" | grep -qx 202
: >"$pdf"  # o PDF dos seeds não pode passar pelo PDF novo
for _ in $(seq 1 60); do
    if curl -fsS "$api/relatorios/$novo" -H "Authorization: Bearer $ana" | jq -e '.pdf_disponivel' >/dev/null; then
        baixar_pdf "$novo" "$ana"
        echo "==> PDF gerado pelo worker e baixado pela URL assinada"
        break
    fi
    sleep 2
done
test "$(head -c 5 "$pdf")" = "%PDF-" || { echo "FALHOU: o worker não gerou o PDF" >&2; exit 1; }

echo "==> Redefinição de senha: e-mail enviado pelo worker ao Mailpit"
antes="$(curl -fsS "$mailpit/api/v1/messages" | jq '.total')"
curl -fsS -o /dev/null -w '%{http_code}\n' "$api/auth/senha/esqueci" -H 'Content-Type: application/json' \
    -d '{"email":"mariana@clinica-alfa.example"}' | grep -qx 202
for _ in $(seq 1 30); do
    depois="$(curl -fsS "$mailpit/api/v1/messages" | jq '.total')"
    if (( depois > antes )); then
        curl -fsS "$mailpit/api/v1/messages" | jq -e \
            '.messages[0].Subject == "Redefinição de senha do NeuroThay"' >/dev/null
        echo "==> Fumaça OK: login com 2FA, refresh, PDF dos relatórios e e-mail do worker"
        exit 0
    fi
    sleep 2
done
echo "FALHOU: o e-mail de redefinição não chegou ao Mailpit" >&2
exit 1
