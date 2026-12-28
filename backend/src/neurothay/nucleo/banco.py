"""Acesso ao PostgreSQL: engine assíncrona (SQLAlchemy 2 + psycopg 3).

A sessão com o contexto de RLS por transação (``app.clinica_id``) chega na etapa 2,
junto com as migrações; por enquanto só há a engine e a checagem de conexão.
"""

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from neurothay.config import Config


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
