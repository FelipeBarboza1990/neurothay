"""Clínica isolada para testes que precisam de números exatos (indicadores, Meu dia, edição dos
dados da clínica): gravada pelo superusuário de teste, sem nada dos seeds."""

import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.acesso import novo_usuario, token


async def inserir(engine_dono: AsyncEngine, tabela: str, **valores: Any) -> uuid.UUID:
    """INSERT direto (ignora a RLS); devolve o ``id`` (gerado se não vier)."""
    valores.setdefault("id", uuid.uuid4())
    colunas = ", ".join(valores)
    parametros = ", ".join(f":{c}" for c in valores)
    async with engine_dono.begin() as conexao:
        # Os gatilhos do esquema usam nomes sem schema (como na API).
        await conexao.execute(text("SET LOCAL search_path = neurothay"))
        await conexao.execute(
            text(f"INSERT INTO {tabela} ({colunas}) VALUES ({parametros})"),  # noqa: S608
            valores,
        )
    identificador: uuid.UUID = valores["id"]
    return identificador


@dataclass(frozen=True)
class ClinicaTeste:
    id: uuid.UUID
    gestor: uuid.UUID

    def token_gestor(self, app: FastAPI) -> dict[str, str]:
        return token(app, self.gestor, clinica_id=self.id, perfil="gestor")


async def nova_clinica(engine_dono: AsyncEngine) -> ClinicaTeste:
    clinica_id = await inserir(
        engine_dono, "clinicas", nome=f"Clínica Teste {uuid.uuid4().hex[:6]}"
    )
    gestor, _email, _segredo = await novo_usuario(
        engine_dono, perfil="gestor", clinica_id=clinica_id
    )
    return ClinicaTeste(id=clinica_id, gestor=gestor)


async def novo_profissional(
    engine_dono: AsyncEngine,
    clinica_id: uuid.UUID,
    nome: str,
    *,
    status: str = "ativo",
    com_usuario: bool = False,
) -> tuple[uuid.UUID, uuid.UUID | None]:
    """(profissional_id, usuario_id); com usuário, já com vínculo de profissional."""
    usuario_id = None
    if com_usuario:
        usuario_id, _email, _segredo = await novo_usuario(
            engine_dono, perfil="profissional", clinica_id=clinica_id
        )
    profissional_id = await inserir(
        engine_dono,
        "profissionais",
        clinica_id=clinica_id,
        usuario_id=usuario_id,
        nome=nome,
        email=f"{uuid.uuid4().hex[:10]}@clinica-teste.example",
        profissao="psicologia",
        status=status,
    )
    return profissional_id, usuario_id
