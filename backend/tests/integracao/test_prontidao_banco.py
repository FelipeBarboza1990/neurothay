"""Prontidão contra um PostgreSQL real, indicado por ``NEUROTHAY_BANCO_URL``."""

import os

import pytest

from tests.apoio import FabricaCliente

URL_BANCO = os.environ.get("NEUROTHAY_BANCO_URL")

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integracao,
    pytest.mark.skipif(
        not URL_BANCO,
        reason="defina NEUROTHAY_BANCO_URL com um PostgreSQL acessível para rodar a integração",
    ),
]


async def test_pronto_com_banco_acessivel(criar_cliente: FabricaCliente) -> None:
    assert URL_BANCO is not None
    async with criar_cliente(banco_url=URL_BANCO, banco_timeout=5.0) as (_app, cliente):
        resposta = await cliente.get("/v1/saude/pronto")
        # Segunda chamada reaproveita a conexão do pool (pool_pre_ping).
        repetida = await cliente.get("/v1/saude/pronto")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok", "banco": "ok"}
    assert repetida.status_code == 200
