import asyncio
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from alembic import command
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from neurothay.seeds.carga import carregar
from tests.apoio import SENHAS_TESTE, AppECliente, FabricaCliente, cliente_para, nova_config
from tests.banco import (
    MOTIVO_SEM_BANCO,
    URL_ADMIN,
    Bancos,
    banco_temporario,
    config_alembic,
    executar,
    login_app,
)


@pytest.fixture
def anyio_backend() -> tuple[str, dict[str, Any]]:
    # O psycopg assíncrono não funciona no ProactorEventLoop, padrão do asyncio no Windows.
    if sys.platform == "win32":
        return "asyncio", {"loop_factory": asyncio.SelectorEventLoop}
    else:
        return "asyncio", {}


@pytest.fixture
def criar_cliente() -> FabricaCliente:
    """Fábrica de (app, cliente HTTP) com a configuração pedida pelo teste."""
    return lambda **opcoes: cliente_para(nova_config(**opcoes))


@pytest.fixture
async def cliente(criar_cliente: FabricaCliente) -> AsyncIterator[httpx.AsyncClient]:
    async with criar_cliente() as (_app, cliente_http):
        yield cliente_http


@pytest.fixture(scope="session")
def bancos() -> Iterator[Bancos]:
    """Banco migrado (alembic upgrade head) com os seeds fictícios das duas clínicas."""
    if not URL_ADMIN:
        pytest.skip(MOTIVO_SEM_BANCO)
    with banco_temporario() as url_dono:
        command.upgrade(config_alembic(url_dono), "head")
        with (
            login_app(url_dono) as url_app,
            login_app(url_dono, "neurothay_auth") as url_auth,
            login_app(url_dono, "neurothay_plataforma") as url_plataforma,
        ):

            async def carregar_seeds() -> dict[str, bool]:
                engine_app = create_async_engine(url_app, poolclass=pool.NullPool)
                engine_dono = create_async_engine(url_dono, poolclass=pool.NullPool)
                try:
                    return await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                finally:
                    await engine_app.dispose()
                    await engine_dono.dispose()

            assert all(executar(carregar_seeds).values())
            yield Bancos(dono=url_dono, app=url_app, auth=url_auth, plataforma=url_plataforma)


@pytest.fixture
async def engine_app(bancos: Bancos) -> AsyncIterator[AsyncEngine]:
    """Engine da API (login membro de neurothay_app) no banco com seeds."""
    engine = create_async_engine(bancos.app, poolclass=pool.NullPool)
    yield engine
    await engine.dispose()


@pytest.fixture
async def engine_dono(bancos: Bancos) -> AsyncIterator[AsyncEngine]:
    """Superusuário (ignora a RLS): só para preparar e conferir, nunca como a API."""
    engine = create_async_engine(bancos.dono, poolclass=pool.NullPool)
    yield engine
    await engine.dispose()


@pytest.fixture
async def api(bancos: Bancos, tmp_path: Path) -> AsyncIterator[AppECliente]:
    """App ligada ao banco com seeds (três logins, um por papel) e cliente HTTP em processo.

    Limites de requisição em memória e armazenamento local numa pasta temporária, novos a
    cada teste.
    """
    config = nova_config(
        banco_url=bancos.app,
        banco_url_auth=bancos.auth,
        banco_url_plataforma=bancos.plataforma,
        banco_timeout=5.0,
        armazenamento_dir=tmp_path / "arquivos",
    )
    async with cliente_para(config) as par:
        yield par
