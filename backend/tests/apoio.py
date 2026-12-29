"""Funções de apoio compartilhadas pelos testes."""

import base64
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from pydantic import SecretStr

from neurothay.config import Ambiente, Config
from neurothay.main import criar_app
from neurothay.nucleo.limites import BackendLimite, LimiteMemoria
from neurothay.nucleo.seguranca import Senhas, gerar_chave_pem

# Porta 9 (discard) em 127.0.0.1: a conexão é recusada sem depender de rede externa.
URL_BANCO_INACESSIVEL = "postgresql+psycopg://neurothay:inexistente@127.0.0.1:9/neurothay"
ORIGEM_FRONTEND = "http://localhost:3000"
# Argon2id barato nos testes (o hash guarda os parâmetros; a verificação usa os do hash).
ARGON2_TESTE = {"argon2_memoria_kib": 8192, "argon2_iteracoes": 1}
SENHAS_TESTE = Senhas(memoria_kib=8192, iteracoes=1)

AppECliente = tuple[FastAPI, httpx.AsyncClient]
FabricaCliente = Callable[..., AbstractAsyncContextManager[AppECliente]]


def nova_config(
    *,
    banco_url: str = URL_BANCO_INACESSIVEL,
    banco_url_auth: str = URL_BANCO_INACESSIVEL,
    banco_url_plataforma: str = URL_BANCO_INACESSIVEL,
    ambiente: Ambiente = "teste",
    banco_timeout: float = 1.0,
    **extras: Any,
) -> Config:
    return Config(
        banco_url=SecretStr(banco_url),
        banco_url_auth=SecretStr(banco_url_auth),
        banco_url_plataforma=SecretStr(banco_url_plataforma),
        ambiente=ambiente,
        banco_timeout=banco_timeout,
        cors_origens=(ORIGEM_FRONTEND,),
        verificar_senhas_vazadas=False,
        **{**ARGON2_TESTE, **extras},
    )


@asynccontextmanager
async def cliente_para(
    config: Config, limite: BackendLimite | None = None
) -> AsyncIterator[AppECliente]:
    """App criada por ``criar_app`` e um cliente HTTP em processo (sem rede)."""
    app = criar_app(config, limite=limite or LimiteMemoria())
    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with httpx.AsyncClient(transport=transporte, base_url="http://api.teste") as cliente:
            yield app, cliente
    finally:
        await app.state.engines.dispose()
        await app.state.identidade.http.aclose()


def verificar_problema(resposta: httpx.Response, status: int, codigo: str) -> dict[str, Any]:
    """Confere o formato RFC 9457 e devolve o corpo para verificações adicionais."""
    assert resposta.status_code == status, resposta.text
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


def segredos_producao() -> dict[str, Any]:
    """O que a Config exige fora de local/teste (valores gerados na hora, só para o teste)."""
    return {
        "jwt_chave_privada": SecretStr(gerar_chave_pem()),
        "chave_totp": SecretStr(base64.b64encode(secrets.token_bytes(32)).decode()),
        "chave_campos": SecretStr(base64.b64encode(secrets.token_bytes(32)).decode()),
        "redis_url": SecretStr("redis://127.0.0.1:9/0"),
        "smtp_starttls": True,
        "armazenamento": "s3",
        "s3_bucket": "neurothay-teste",
    }
