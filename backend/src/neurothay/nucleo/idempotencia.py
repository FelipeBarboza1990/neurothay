"""Cabeçalho ``Idempotency-Key`` (``docs/07_api.md``, seção 7.7).

A chave vale por clínica e usuário (``UNIQUE (clinica_id, usuario_id, chave)``) e é gravada
**na mesma transação** da operação, já com a resposta: ou a operação e a chave entram juntas,
ou nenhuma das duas. Uma segunda requisição com a mesma chave enquanto a primeira não terminou
espera no índice único (o ``INSERT`` dela bloqueia até o COMMIT ou ROLLBACK da primeira) e
depois repete a resposta guardada; por isso o estado "em andamento" não aparece para o
cliente neste desenho. Mesma chave com outro corpo (ou outra rota): 422
``idempotencia_divergente``. Chaves vencidas (24 horas) são apagadas e a operação roda de novo.
"""

import hashlib
import json
from typing import Annotated, Any, Final

from fastapi import Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.nucleo.erros import ErroAplicacao

ChaveOpcional = Annotated[str | None, Header(alias="Idempotency-Key", min_length=8, max_length=128)]
CABECALHO_REPETIDA: Final = "Idempotent-Replayed"

_APAGAR_VENCIDA = text(
    "DELETE FROM chaves_idempotencia"
    " WHERE usuario_id = app_usuario_id() AND chave = :chave AND expira_em <= now()"
)
_RESERVAR = text(
    "INSERT INTO chaves_idempotencia (usuario_id, chave, rota, hash_requisicao)"
    " VALUES (app_usuario_id(), :chave, :rota, :hash)"
    " ON CONFLICT (clinica_id, usuario_id, chave) DO NOTHING RETURNING id"
)
_LER = text(
    "SELECT hash_requisicao, status_resposta, corpo_resposta FROM chaves_idempotencia"
    " WHERE usuario_id = app_usuario_id() AND chave = :chave"
)
_CONCLUIR = text(
    "UPDATE chaves_idempotencia"
    " SET status_resposta = :status, corpo_resposta = CAST(:corpo AS jsonb)"
    " WHERE usuario_id = app_usuario_id() AND chave = :chave"
)


class Idempotencia:
    """Uma chave numa operação: :meth:`iniciar` antes, :meth:`concluir` com a resposta."""

    def __init__(self, sessao: AsyncSession, chave: str | None, rota: str) -> None:
        self._sessao = sessao
        self._chave = chave
        self._rota = rota

    async def iniciar(self, entrada: BaseModel) -> JSONResponse | None:
        """Reserva a chave; se ela já foi usada com o mesmo corpo, a resposta guardada."""
        if self._chave is None:
            return None
        corpo = json.dumps(
            {"rota": self._rota, "corpo": entrada.model_dump(mode="json")}, sort_keys=True
        )
        hash_requisicao = hashlib.sha256(corpo.encode()).digest()
        parametros = {"chave": self._chave}
        await self._sessao.execute(_APAGAR_VENCIDA, parametros)
        reservada = await self._sessao.scalar(
            _RESERVAR, {**parametros, "rota": self._rota, "hash": hash_requisicao}
        )
        if reservada is not None:
            return None
        anterior = (await self._sessao.execute(_LER, parametros)).one()
        if bytes(anterior.hash_requisicao) != hash_requisicao:
            raise ErroAplicacao(
                422,
                codigo="idempotencia_divergente",
                detalhe="Esta Idempotency-Key já foi usada com outra requisição.",
            )
        if anterior.status_resposta is None:  # pragma: no cover - gravada já concluída
            raise ErroAplicacao(409, codigo="idempotencia_em_andamento")
        return JSONResponse(
            anterior.corpo_resposta,
            status_code=anterior.status_resposta,
            headers={CABECALHO_REPETIDA: "true"},
        )

    async def concluir(self, status: int, resposta: BaseModel) -> None:
        if self._chave is None:
            return
        corpo: dict[str, Any] = resposta.model_dump(mode="json")
        await self._sessao.execute(
            _CONCLUIR, {"chave": self._chave, "status": status, "corpo": json.dumps(corpo)}
        )
