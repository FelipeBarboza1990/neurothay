#!/usr/bin/env bash
# Fumaça do ambiente Docker Compose depois de "up" e dos seeds (job "compose" da CI):
#   1. login com senha + TOTP de um usuário fictício (código pelo CLI de desenvolvimento);
#   2. /me com o access token e renovação pelo cookie de refresh;
#   3. pedido de redefinição de senha -> o worker envia o e-mail -> ele chega ao Mailpit.
#
# Uso (na raiz do repositório): COMPOSE_FILE=infra/docker-compose.yml infra/scripts/smoke-compose.sh
# Precisa de curl e jq.
set -euo pipefail

api="${API_URL:-http://127.0.0.1:8000/v1}"
mailpit="${MAILPIT_URL:-http://127.0.0.1:8025}"
email="renata@clinica-alfa.example"
senha="NeuroThay-dev-2026!"
cookies="$(mktemp)"
trap 'rm -f "$cookies"' EXIT

echo "==> Login de $email"
desafio="$(curl -fsS "$api/auth/login" -H 'Content-Type: application/json' \
    -d "{\"email\":\"$email\",\"senha\":\"$senha\"}" | jq -er 'select(.etapa == "segundo_fator") | .desafio_2fa')"
codigo="$(docker compose run --rm --no-deps -T -e NEUROTHAY_AMBIENTE=local api python -m neurothay.totp "$email" 2>/dev/null | tr -d '\r')"
resultado="$(curl -fsS -c "$cookies" "$api/auth/2fa/verificar" -H 'Content-Type: application/json' \
    -d "{\"desafio_2fa\":\"$desafio\",\"codigo\":\"$codigo\"}")"
token="$(jq -er 'select(.etapa == "concluido") | .tokens.access_token' <<<"$resultado")"

echo "==> /me e refresh"
curl -fsS "$api/me" -H "Authorization: Bearer $token" | jq -e '.contexto_atual.perfil == "gestor"' >/dev/null
curl -fsS -b "$cookies" -c "$cookies" -X POST "$api/auth/refresh" | jq -e '.access_token' >/dev/null

echo "==> Redefinição de senha: e-mail enviado pelo worker ao Mailpit"
antes="$(curl -fsS "$mailpit/api/v1/messages" | jq '.total')"
curl -fsS -o /dev/null -w '%{http_code}\n' "$api/auth/senha/esqueci" -H 'Content-Type: application/json' \
    -d '{"email":"mariana@clinica-alfa.example"}' | grep -qx 202
for _ in $(seq 1 30); do
    depois="$(curl -fsS "$mailpit/api/v1/messages" | jq '.total')"
    if (( depois > antes )); then
        curl -fsS "$mailpit/api/v1/messages" | jq -e \
            '.messages[0].Subject == "Redefinição de senha do NeuroThay"' >/dev/null
        echo "==> Fumaça OK: login com 2FA, refresh e e-mail do worker"
        exit 0
    fi
    sleep 2
done
echo "FALHOU: o e-mail de redefinição não chegou ao Mailpit" >&2
exit 1
