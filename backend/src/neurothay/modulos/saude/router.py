"""Checagens de saúde para o Docker, o balanceador e o monitoramento.

- ``GET /v1/saude``: o processo está vivo (não toca no banco).
- ``GET /v1/saude/pronto``: o processo consegue atender, isto é, o banco responde.
"""

import asyncio
from typing import Annotated, Literal

import structlog
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay import __version__
from neurothay.config import Config, obter_config
from neurothay.nucleo.banco import obter_engine, verificar_conexao
from neurothay.nucleo.erros import ErroAplicacao, documentar_problema

_log = structlog.stdlib.get_logger("neurothay.saude")

router = APIRouter(prefix="/saude", tags=["Saúde"])


class Saude(BaseModel):
    status: Literal["ok"]
    versao: str


class Prontidao(BaseModel):
    status: Literal["ok"]
    banco: Literal["ok"]


@router.get("", operation_id="obterSaude", summary="O processo da API está vivo")
async def obter_saude() -> Saude:
    return Saude(status="ok", versao=__version__)


@router.get(
    "/pronto",
    operation_id="obterProntidao",
    summary="A API está pronta para atender (banco de dados acessível)",
    responses={503: documentar_problema("O banco de dados não respondeu")},
)
async def obter_prontidao(
    config: Annotated[Config, Depends(obter_config)],
    engine: Annotated[AsyncEngine, Depends(obter_engine)],
) -> Prontidao:
    try:
        async with asyncio.timeout(config.banco_timeout):
            await verificar_conexao(engine)
    except (SQLAlchemyError, OSError) as exc:
        # Só o tipo do erro: a mensagem do driver pode trazer host e usuário do banco.
        _log.warning("banco_indisponivel", erro=type(exc).__name__)
        raise ErroAplicacao(503, detalhe="O banco de dados não respondeu.") from exc
    return Prontidao(status="ok", banco="ok")
