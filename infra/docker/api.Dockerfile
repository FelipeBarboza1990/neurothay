# syntax=docker/dockerfile:1
# Imagem da API (FastAPI). Contexto de build: backend/ (ver infra/docker-compose.yml).

ARG PYTHON_IMAGEM=python:3.12.16-slim-trixie

# --- uv: só o binário, copiado para a etapa de construção -----------------------------
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

# --- Construção: ambiente virtual com as dependências travadas no uv.lock -------------
FROM ${PYTHON_IMAGEM} AS construcao
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app

# Dependências primeiro: a camada só é refeita quando pyproject.toml ou uv.lock mudam.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# --- Execução: sem uv, sem código-fonte solto, usuário sem privilégios ----------------
FROM ${PYTHON_IMAGEM} AS execucao
# Caches do matplotlib e do fontconfig no /tmp (tmpfs): o sistema de arquivos é só leitura.
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    XDG_CACHE_HOME=/tmp/cache
# Bibliotecas nativas do WeasyPrint (PDF dos relatórios no worker) e fontes; versões da imagem
# base fixada (Debian trixie), com as correções de segurança do dia do build. Usuário sem
# privilégios.
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 neurothay \
    && useradd --system --uid 10001 --gid neurothay --no-create-home --shell /usr/sbin/nologin neurothay
WORKDIR /app
COPY --from=construcao --chown=root:root /app/.venv /app/.venv
# Migrações (serviço "migracoes" do Compose e job de deploy): alembic upgrade head em /app.
COPY --chown=root:root alembic.ini ./
COPY --chown=root:root migrations ./migrations

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/v1/saude', timeout=2)"]

# --proxy-headers só confia em X-Forwarded-* vindos de FORWARDED_ALLOW_IPS (padrão: 127.0.0.1).
CMD ["uvicorn", "neurothay.main:criar_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--proxy-headers"]
