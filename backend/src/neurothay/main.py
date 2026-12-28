"""Cria a aplicação FastAPI e registra middlewares, tratadores de erro e routers.

Execução: ``uvicorn neurothay.main:criar_app --factory`` (a configuração vem do ambiente).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from neurothay import __version__
from neurothay.config import Config
from neurothay.modulos.saude.router import router as router_saude
from neurothay.nucleo.banco import criar_engine
from neurothay.nucleo.erros import incluir_esquemas_problema, registrar_tratadores
from neurothay.nucleo.logs import configurar_logs
from neurothay.nucleo.middleware import MiddlewareRequisicao

PREFIXO_API = "/v1"


class _AppNeuroThay(FastAPI):
    def openapi(self) -> dict[str, Any]:
        if self.openapi_schema is None:
            # A classe base gera e guarda o esquema; os de erro entram uma única vez.
            incluir_esquemas_problema(super().openapi())
        return super().openapi()


def criar_app(config: Config | None = None) -> FastAPI:
    config = config or Config()  # banco_url vem do ambiente (NEUROTHAY_BANCO_URL)
    configurar_logs(config.nivel_log)
    engine = criar_engine(config)

    @asynccontextmanager
    async def ciclo_de_vida(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    documentacao = config.documentacao_publica
    prefixo_docs = f"{PREFIXO_API}/docs"
    app = _AppNeuroThay(
        title="NeuroThay API",
        version=__version__,
        openapi_url=f"{PREFIXO_API}/openapi.json" if documentacao else None,
        docs_url=prefixo_docs if documentacao else None,
        swagger_ui_oauth2_redirect_url=f"{prefixo_docs}/oauth2-redirect",
        redoc_url=None,
        lifespan=ciclo_de_vida,
    )
    app.state.config = config
    app.state.engine = engine

    registrar_tratadores(app)
    app.include_router(router_saude, prefix=PREFIXO_API)

    # O último middleware adicionado é o mais externo.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origens),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "If-Match"],
        expose_headers=["ETag", "Location", "Retry-After", "X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(
        MiddlewareRequisicao,
        prefixo_rotas=PREFIXO_API,
        hsts=config.ambiente in {"homologacao", "producao"},
        prefixo_docs=prefixo_docs if documentacao else None,
    )
    return app
