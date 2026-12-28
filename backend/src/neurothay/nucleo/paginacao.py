"""Paginação por cursor (keyset), ``docs/07_api.md`` seção 7.4.

O cursor é ``base64url(json {o: ordem, i: id}) + "." + HMAC`` truncado: opaco para o cliente
e recusado (422) se adulterado.
"""

import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime
from typing import Annotated, Final

from fastapi import Query, Request
from pydantic import BaseModel

from neurothay.nucleo.erros import erro_campo

LIMITE_PADRAO: Final = 25
LIMITE_MAXIMO: Final = 100

Limite = Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)]
Cursor = Annotated[str | None, Query(max_length=300)]


class Paginacao(BaseModel):
    proximo_cursor: str | None


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


class Cursores:
    def __init__(self, chave: bytes) -> None:
        self._chave = chave

    def _assinatura(self, corpo: str) -> str:
        return _b64(hmac.new(self._chave, corpo.encode(), hashlib.sha256).digest()[:16])

    def codificar(self, ordem: datetime, id_: uuid.UUID) -> str:
        corpo = _b64(json.dumps({"o": ordem.isoformat(), "i": str(id_)}).encode())
        return f"{corpo}.{self._assinatura(corpo)}"

    def decodificar(self, cursor: str) -> tuple[datetime, uuid.UUID]:
        corpo, _, assinatura = cursor.partition(".")
        if not hmac.compare_digest(assinatura, self._assinatura(corpo)):
            raise erro_campo("cursor", "Cursor inválido.")
        try:
            dados = json.loads(_de_b64(corpo))
            return datetime.fromisoformat(dados["o"]), uuid.UUID(dados["i"])
        except (ValueError, KeyError, TypeError) as exc:  # assinado, mas de outra versão
            raise erro_campo("cursor", "Cursor inválido.") from exc


def obter_cursores(request: Request) -> Cursores:
    cursores: Cursores = request.app.state.cursores
    return cursores
