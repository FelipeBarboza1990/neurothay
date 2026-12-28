"""Funções de apoio compartilhadas pelos testes."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from pydantic import SecretStr

from neurothay.config import Ambiente, Config
from neurothay.main import criar_app

# Porta 9 (discard) em 127.0.0.1: a conexão é recusada sem depender de rede externa.
URL_BANCO_INACESSIVEL = "postgresql+psycopg://neurothay:inexistente@127.0.0.1:9/neurothay"
ORIGEM_FRONTEND = "http://localhost:3000"

AppECliente = tuple[FastAPI, httpx.AsyncClient]
FabricaCliente = Callable[..., AbstractAsyncContextManager[AppECliente]]


def nova_config(
    *,
    banco_url: str = URL_BANCO_INACESSIVEL,
    ambiente: Ambiente = "teste",
    banco_timeout: float = 1.0,
) -> Config:
    return Config(
        banco_url=SecretStr(banco_url),
        ambiente=ambiente,
        banco_timeout=banco_timeout,
        cors_origens=(ORIGEM_FRONTEND,),
    )


@asynccontextmanager
async def cliente_para(config: Config) -> AsyncIterator[AppECliente]:
    """App criada por ``criar_app`` e um cliente HTTP em processo (sem rede)."""
    app = criar_app(config)
    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with httpx.AsyncClient(transport=transporte, base_url="http://api.teste") as cliente:
            yield app, cliente
    finally:
        await app.state.engine.dispose()


def verificar_problema(resposta: httpx.Response, status: int, codigo: str) -> dict[str, Any]:
    """Confere o formato RFC 9457 e devolve o corpo para verificações adicionais."""
    assert resposta.status_code == status
    assert resposta.headers["content-type"] == "application/problem+json"
    corpo: dict[str, Any] = resposta.json()
    assert corpo["type"] == f"https://neurothay.example/problemas/{codigo}"
    assert corpo["status"] == status
    assert corpo["codigo"] == codigo
    assert corpo["title"]
    assert corpo["detail"]
    assert corpo["instance"] == resposta.request.url.path
    assert corpo["request_id"] == resposta.headers["x-request-id"]
    return corpo
