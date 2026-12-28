"""Acesso ao PostgreSQL: engine assíncrona (SQLAlchemy 2 + psycopg 3) e contexto de RLS.

A API conecta com o login do serviço, membro de ``neurothay_app`` (``NEUROTHAY_BANCO_URL``),
nunca com o dono do esquema: sem ``BYPASSRLS`` e sem privilégio para trocar de papel, um bug
ou uma injeção de SQL não consegue sair da clínica da transação. O login dono
(``NEUROTHAY_BANCO_URL_MIGRACOES``) só é usado pelo Alembic e pelos seeds de desenvolvimento.

Toda leitura ou escrita de dado de clínica passa por :func:`sessao_clinica`, que abre a
transação e define ``app.clinica_id`` (e, quando houver, ``app.usuario_id`` e
``app.request_id``) com ``set_config(..., true)``: o valor vale só até o fim da transação,
então nenhuma conexão do pool "lembra" a clínica do pedido anterior
(``docs/06_banco_de_dados.md``, seção 6.3).
"""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from neurothay.config import Config

# search_path também é local à transação: as funções e gatilhos do esquema (ex.:
# registrar_alteracao) usam nomes sem schema, como em docs/banco/schema.sql.
_DEFINIR_CONTEXTO = text(
    "SELECT set_config('search_path', 'neurothay', true),"
    " set_config('app.clinica_id', :clinica_id, true),"
    " set_config('app.usuario_id', :usuario_id, true),"
    " set_config('app.request_id', :request_id, true)"
)


def criar_engine(config: Config) -> AsyncEngine:
    """Cria a engine; nenhuma conexão é aberta até o primeiro uso."""
    return create_async_engine(
        config.banco_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=config.banco_timeout,
        connect_args={
            "connect_timeout": max(1, round(config.banco_timeout)),
            "application_name": "neurothay-api",
        },
    )


def obter_engine(request: Request) -> AsyncEngine:
    """Dependência do FastAPI: a engine criada em ``criar_app``."""
    engine: AsyncEngine = request.app.state.engine
    return engine


async def verificar_conexao(engine: AsyncEngine) -> None:
    """Executa ``SELECT 1``; quem chama limita o tempo com ``asyncio.timeout``."""
    async with engine.connect() as conexao:
        await conexao.execute(text("SELECT 1"))


def _texto(valor: uuid.UUID | None) -> str:
    # As funções app_*_id() tratam '' como ausente (nullif): falha fechada.
    return "" if valor is None else str(valor)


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
    async with AsyncSession(engine, expire_on_commit=False) as sessao, sessao.begin():
        await sessao.execute(
            _DEFINIR_CONTEXTO,
            {
                "clinica_id": str(clinica_id),
                "usuario_id": _texto(usuario_id),
                "request_id": _texto(request_id),
            },
        )
        yield sessao
