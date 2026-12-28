"""Gravação de eventos na trilha de auditoria (``docs/07_api.md``, seção 7.12).

O evento leva quem (usuário, perfil, clínica, operador), o quê (ação, recurso, criança),
de onde (IP, ``user_agent``, ``request_id``) e o resultado; **nunca** o conteúdo lido ou
escrito. ``detalhes`` aceita só metadados (códigos de erro, status antes/depois, perfil
convidado). Ações permitidas gravam na mesma transação da operação; negadas, numa transação
própria (a principal foi desfeita), por quem chama.

A tabela é só de inclusão e cada papel do banco tem a sua política de ``INSERT``:
``neurothay_app`` só com a clínica da transação, ``neurothay_auth`` qualquer linha e
``neurothay_plataforma`` só com ``operador_plataforma = true``.
"""

import uuid
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Any, Literal

from fastapi import Request
from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.ext.asyncio import AsyncSession

Resultado = Literal["sucesso", "negado", "erro"]

_INSERIR = text(
    "INSERT INTO neurothay.auditoria (clinica_id, usuario_id, perfil, operador_plataforma,"
    " acao, recurso_tipo, recurso_id, crianca_id, resultado, ip, user_agent, request_id,"
    " detalhes) VALUES (:clinica_id, :usuario_id, :perfil, :operador_plataforma, :acao,"
    " :recurso_tipo, :recurso_id, :crianca_id, :resultado, :ip, :user_agent, :request_id,"
    " :detalhes)"
).bindparams(bindparam("detalhes", type_=JSONB), bindparam("ip", type_=INET))


@dataclass(frozen=True)
class Origem:
    """De onde veio a requisição (sem query string nem corpo)."""

    request_id: uuid.UUID
    ip: IPv4Address | IPv6Address | None
    user_agent: str | None


def origem_da_requisicao(request: Request) -> Origem:
    ip: IPv4Address | IPv6Address | None = None
    if request.client is not None:
        try:
            ip = ip_address(request.client.host)
        except ValueError:
            ip = None
    agente = request.headers.get("user-agent")
    return Origem(
        request_id=uuid.UUID(request.state.request_id),
        ip=ip,
        user_agent=agente[:400] if agente else None,
    )


@dataclass(frozen=True)
class Ator:
    """Quem fez: usuário e contexto (clínica e perfil, ou operador da plataforma)."""

    usuario_id: uuid.UUID | None = None
    clinica_id: uuid.UUID | None = None
    perfil: str | None = None
    operador: bool = False


async def auditar(
    sessao: AsyncSession,
    acao: str,
    *,
    ator: Ator,
    origem: Origem,
    resultado: Resultado = "sucesso",
    recurso_tipo: str | None = None,
    recurso_id: uuid.UUID | None = None,
    crianca_id: uuid.UUID | None = None,
    clinica_id: uuid.UUID | None = None,
    detalhes: dict[str, Any] | None = None,
) -> None:
    """Insere o evento na transação de ``sessao``. ``clinica_id`` sobrepõe a do ator."""
    await sessao.execute(
        _INSERIR,
        {
            "clinica_id": clinica_id or ator.clinica_id,
            "usuario_id": ator.usuario_id,
            "perfil": None if ator.operador else ator.perfil,
            "operador_plataforma": ator.operador,
            "acao": acao,
            "recurso_tipo": recurso_tipo,
            "recurso_id": recurso_id,
            "crianca_id": crianca_id,
            "resultado": resultado,
            "ip": origem.ip,
            "user_agent": origem.user_agent,
            "request_id": origem.request_id,
            "detalhes": detalhes or {},
        },
    )
