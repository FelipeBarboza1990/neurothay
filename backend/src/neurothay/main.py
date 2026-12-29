"""Cria a aplicação FastAPI e registra middlewares, tratadores de erro e routers.

Execução: ``uvicorn neurothay.main:criar_app --factory`` (a configuração vem do ambiente).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Registra todas as tabelas no MetaData (as FKs compostas entre módulos precisam delas).
import neurothay.modelos  # noqa: F401
from neurothay import __version__
from neurothay.config import Config
from neurothay.modulos.agenda.painel import router_painel
from neurothay.modulos.agenda.router import router_agenda
from neurothay.modulos.clinica.router import router_clinica, router_plataforma, router_termos
from neurothay.modulos.identidade.router import router_auth, router_equipe
from neurothay.modulos.identidade.servico import Identidade
from neurothay.modulos.pessoas.criancas import router_criancas
from neurothay.modulos.pessoas.equipe import router_equipe_crianca
from neurothay.modulos.pessoas.familia import router_familia
from neurothay.modulos.pessoas.perfil import router_perfil
from neurothay.modulos.pessoas.profissionais import router_profissionais
from neurothay.modulos.plano.router import router_plano
from neurothay.modulos.portal.router import router_comunicacao, router_portal
from neurothay.modulos.relatorios.router import router_relatorios
from neurothay.modulos.saude.router import router as router_saude
from neurothay.modulos.sessoes.router import router_sessoes
from neurothay.nucleo.armazenamento import criar_armazenamento, router_arquivos
from neurothay.nucleo.banco import criar_engines
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.erros import incluir_esquemas_problema, registrar_tratadores
from neurothay.nucleo.limites import BackendLimite, Limitador, LimiteMemoria, LimiteRedis
from neurothay.nucleo.logs import configurar_logs
from neurothay.nucleo.middleware import MiddlewareRequisicao
from neurothay.nucleo.paginacao import Cursores
from neurothay.nucleo.seguranca import AssinadorJwt, CifraTotp, Senhas

PREFIXO_API = "/v1"
# Routers da API, todos sob PREFIXO_API (os testes da matriz de permissões leem esta lista).
ROUTERS = (
    router_saude,
    router_auth,
    router_plataforma,
    router_equipe,
    router_clinica,
    router_termos,
    router_profissionais,
    router_criancas,
    router_equipe_crianca,
    router_familia,
    router_perfil,
    router_agenda,
    router_painel,
    router_plano,
    router_sessoes,
    router_comunicacao,
    router_portal,
    router_relatorios,
    router_arquivos,
)


class _AppNeuroThay(FastAPI):
    def openapi(self) -> dict[str, Any]:
        if self.openapi_schema is None:
            # A classe base gera e guarda o esquema; os de erro entram uma única vez.
            incluir_esquemas_problema(super().openapi())
        return super().openapi()


def _backend_limite(config: Config) -> BackendLimite:
    if config.redis_url is None:  # só local/teste (validado na Config)
        return LimiteMemoria()
    return LimiteRedis(config.redis_url.get_secret_value())


def criar_app(config: Config | None = None, *, limite: BackendLimite | None = None) -> FastAPI:
    config = config or Config()  # URLs e segredos vêm do ambiente (NEUROTHAY_*)
    configurar_logs(config.nivel_log)
    engines = criar_engines(config)
    assinador = AssinadorJwt.da_config(config)
    limitador = Limitador(limite or _backend_limite(config))
    http = httpx.AsyncClient(headers={"User-Agent": f"neurothay/{__version__}"})

    @asynccontextmanager
    async def ciclo_de_vida(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await engines.dispose()
        await limitador.backend.fechar()
        await http.aclose()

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
    app.state.engines = engines
    app.state.assinador = assinador
    app.state.limitador = limitador
    app.state.cursores = Cursores(assinador.chave_hmac)
    app.state.cifra_campos = CifraCampos.da_config(config)
    app.state.armazenamento = criar_armazenamento(config, assinador.chave_hmac)
    app.state.identidade = Identidade(
        config=config,
        engines=engines,
        assinador=assinador,
        senhas=Senhas.da_config(config),
        cifra=CifraTotp.da_config(config),
        limitador=limitador,
        http=http,
    )

    registrar_tratadores(app)
    for router in ROUTERS:
        app.include_router(router, prefix=PREFIXO_API)

    # O último middleware adicionado é o mais externo. Credenciais (cookie de refresh) só
    # para a origem do frontend; o cookie tem Path=/v1/auth, então só vai às rotas de auth.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origens),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "If-Match"],
        expose_headers=["ETag", "Idempotent-Replayed", "Location", "Retry-After", "X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(
        MiddlewareRequisicao,
        prefixo_rotas=PREFIXO_API,
        hsts=config.ambiente in {"homologacao", "producao"},
        prefixo_docs=prefixo_docs if documentacao else None,
    )
    return app
