"""Acesso ao PostgreSQL: engines assíncronas (SQLAlchemy 2 + psycopg 3) e contexto de RLS.

Cada fluxo conecta com o login do papel que os ``GRANT`` e as políticas permitem
(``docs/06_banco_de_dados.md``, seção 6.3), nunca com o dono do esquema:

* ``engine`` (``NEUROTHAY_BANCO_URL``): login membro de ``neurothay_app``; todo dado de clínica;
* ``engine_auth`` (``NEUROTHAY_BANCO_URL_AUTH``): login membro de ``neurothay_auth``;
  credenciais, sessões de refresh, tokens de senha e o aceite de convites;
* ``engine_plataforma`` (``NEUROTHAY_BANCO_URL_PLATAFORMA``): login membro de
  ``neurothay_plataforma``; clínicas e o convite do primeiro gestor.

Sem ``BYPASSRLS`` e sem privilégio para trocar de papel, um bug ou uma injeção de SQL não sai
do papel nem da clínica da transação. Um login com dois papéis somaria as políticas dos dois
(a de ``neurothay_auth`` em ``usuarios`` é ``USING (true)``), por isso são três logins.

Toda transação passa por :func:`sessao_clinica` ou :func:`sessao_global`, que definem
``app.clinica_id``, ``app.usuario_id``, ``app.request_id`` e o ``search_path`` com
``set_config(..., true)``: o valor vale só até o fim da transação, então nenhuma conexão do
pool "lembra" o contexto do pedido anterior (``docs/06_banco_de_dados.md``, seção 6.3).
"""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import Request
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from neurothay.config import Config

# search_path também é local à transação: as funções e gatilhos do esquema (ex.:
# registrar_alteracao) usam nomes sem schema, como em docs/banco/schema.sql; as funções da
# fila (Procrastinate, schema "procrastinate") também, e a tarefa entra na mesma transação.
SEARCH_PATH = "neurothay, procrastinate"
_DEFINIR_CONTEXTO = text(
    "SELECT set_config('search_path', :search_path, true),"
    " set_config('app.clinica_id', :clinica_id, true),"
    " set_config('app.usuario_id', :usuario_id, true),"
    " set_config('app.request_id', :request_id, true)"
)


@dataclass(frozen=True)
class Engines:
    app: AsyncEngine
    auth: AsyncEngine
    plataforma: AsyncEngine

    async def dispose(self) -> None:
        for engine in (self.app, self.auth, self.plataforma):
            await engine.dispose()


def _criar(url: SecretStr, config: Config, nome: str, tamanho: int) -> AsyncEngine:
    return create_async_engine(
        url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=tamanho,
        max_overflow=tamanho,
        pool_timeout=config.banco_timeout,
        connect_args={
            "connect_timeout": max(1, round(config.banco_timeout)),
            "application_name": nome,
        },
    )


def criar_engine(config: Config) -> AsyncEngine:
    """Engine do login da API (``neurothay_app``); nenhuma conexão é aberta até o uso."""
    return _criar(config.banco_url, config, "neurothay-api", 5)


def criar_engines(config: Config, *, aplicacao: str = "neurothay-api") -> Engines:
    """As três engines, uma por papel do banco."""
    return Engines(
        app=_criar(config.banco_url, config, aplicacao, 5),
        auth=_criar(config.banco_url_auth, config, f"{aplicacao}-auth", 3),
        plataforma=_criar(config.banco_url_plataforma, config, f"{aplicacao}-plataforma", 1),
    )


def obter_engine(request: Request) -> AsyncEngine:
    """Dependência do FastAPI: a engine do papel ``neurothay_app`` criada em ``criar_app``."""
    engines: Engines = request.app.state.engines
    return engines.app


def obter_engines(request: Request) -> Engines:
    engines: Engines = request.app.state.engines
    return engines


async def verificar_conexao(engine: AsyncEngine) -> None:
    """Executa ``SELECT 1``; quem chama limita o tempo com ``asyncio.timeout``."""
    async with engine.connect() as conexao:
        await conexao.execute(text("SELECT 1"))


def _texto(valor: uuid.UUID | None) -> str:
    # As funções app_*_id() tratam '' como ausente (nullif): falha fechada.
    return "" if valor is None else str(valor)


@asynccontextmanager
async def _sessao(
    engine: AsyncEngine,
    clinica_id: uuid.UUID | None,
    usuario_id: uuid.UUID | None,
    request_id: uuid.UUID | None,
) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(engine, expire_on_commit=False) as sessao, sessao.begin():
        await sessao.execute(
            _DEFINIR_CONTEXTO,
            {
                "search_path": SEARCH_PATH,
                "clinica_id": _texto(clinica_id),
                "usuario_id": _texto(usuario_id),
                "request_id": _texto(request_id),
            },
        )
        yield sessao


@asynccontextmanager
async def sessao_clinica(
    engine: AsyncEngine,
    clinica_id: uuid.UUID,
    *,
    usuario_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> AsyncIterator[AsyncSession]:
    """Sessão em uma transação com o contexto de RLS da clínica.

    Confirma (COMMIT) ao sair normalmente e desfaz (ROLLBACK) se houver exceção; em ambos os
    casos o contexto some com a transação.
    """
    async with _sessao(engine, clinica_id, usuario_id, request_id) as sessao:
        yield sessao


@asynccontextmanager
async def sessao_global(
    engine: AsyncEngine,
    *,
    usuario_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> AsyncIterator[AsyncSession]:
    """Transação sem clínica, para as engines de identidade e da plataforma.

    ``app.usuario_id`` libera, para ``neurothay_auth``, só os vínculos daquele usuário
    (política ``vinculos_do_usuario``); sem ele, nenhum vínculo aparece.
    """
    async with _sessao(engine, None, usuario_id, request_id) as sessao:
        yield sessao
