"""Leitura do cadastro de profissionais da clínica: ``GET /profissionais`` e
``/profissionais/{id}`` (escolher quem entra na equipe da criança). Criar e editar
profissionais ficam para a etapa 5."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import and_, or_, select

from neurothay.modulos.pessoas.comum import R4XX
from neurothay.modulos.pessoas.equipe import ProfissionalResumo, profissional_resumo
from neurothay.modulos.pessoas.modelos import Profissional
from neurothay.nucleo.autorizacao import Contexto, exigir_permissao
from neurothay.nucleo.erros import ErroAplicacao
from neurothay.nucleo.paginacao import (
    LIMITE_PADRAO,
    Cursor,
    Cursores,
    Limite,
    Paginacao,
    obter_cursores,
)

router_profissionais = APIRouter(tags=["Equipe"])

Profissao = Literal[
    "psicologia",
    "fonoaudiologia",
    "terapia_ocupacional",
    "fisioterapia",
    "psicopedagogia",
    "analise_do_comportamento",
    "outra",
]


class PaginaProfissionais(BaseModel):
    dados: list[ProfissionalResumo]
    paginacao: Paginacao


@router_profissionais.get(
    "/profissionais",
    operation_id="listarProfissionais",
    summary="Lista profissionais",
    responses=R4XX,
)
async def listar_profissionais(
    ctx: Annotated[Contexto, exigir_permissao("profissional.listar")],
    cursores: Annotated[Cursores, Depends(obter_cursores)],
    profissao: Annotated[Profissao | None, Query()] = None,
    status: Annotated[Literal["ativo", "inativo"] | None, Query()] = None,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaProfissionais:
    consulta = (
        select(Profissional).order_by(Profissional.criado_em, Profissional.id).limit(limite + 1)
    )
    if profissao is not None:
        consulta = consulta.where(Profissional.profissao == profissao)
    if status is not None:
        consulta = consulta.where(Profissional.status == status)
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        consulta = consulta.where(
            or_(
                Profissional.criado_em > ordem,
                and_(Profissional.criado_em == ordem, Profissional.id > ultimo),
            )
        )
    profissionais = list(await ctx.sessao.scalars(consulta))
    proximo = None
    if len(profissionais) > limite:
        profissionais = profissionais[:limite]
        proximo = cursores.codificar(profissionais[-1].criado_em, profissionais[-1].id)
    return PaginaProfissionais(
        dados=[profissional_resumo(p) for p in profissionais],
        paginacao=Paginacao(proximo_cursor=proximo),
    )


@router_profissionais.get(
    "/profissionais/{id}",
    operation_id="obterProfissional",
    summary="Detalhe do profissional",
    responses=R4XX,
)
async def obter_profissional(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("profissional.ler")],
) -> ProfissionalResumo:
    encontrado = await ctx.sessao.get(Profissional, id)
    if encontrado is None:
        raise ErroAplicacao(404)
    return profissional_resumo(encontrado)
