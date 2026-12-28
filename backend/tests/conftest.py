import asyncio
import sys
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from tests.apoio import FabricaCliente, cliente_para, nova_config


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
