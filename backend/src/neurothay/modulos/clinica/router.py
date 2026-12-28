"""Rotas do painel do operador da plataforma (``/plataforma/clinicas``)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from neurothay.modulos.clinica import servico
from neurothay.modulos.clinica.esquemas import (
    AlterarStatusEntrada,
    Clinica,
    CriarClinicaEntrada,
    PaginaClinicas,
)
from neurothay.nucleo.autorizacao import Contexto, exigir_permissao
from neurothay.nucleo.erros import Respostas, documentar_problema
from neurothay.nucleo.paginacao import LIMITE_PADRAO, Cursor, Cursores, Limite, obter_cursores

router_plataforma = APIRouter(prefix="/plataforma", tags=["Plataforma"])

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}


@router_plataforma.get(
    "/clinicas",
    operation_id="listarClinicasPlataforma",
    summary="Lista clínicas clientes",
    responses=_4XX,
)
async def listar_clinicas(
    ctx: Annotated[Contexto, exigir_permissao("plataforma.clinica.listar")],
    cursores: Annotated[Cursores, Depends(obter_cursores)],
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaClinicas:
    return await servico.listar(ctx, cursores, limite, cursor)


@router_plataforma.post(
    "/clinicas",
    operation_id="criarClinica",
    summary="Cria uma clínica (ambiente isolado) e convida o primeiro gestor",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("CNPJ já cadastrado"), **_4XX},
)
async def criar_clinica(
    entrada: CriarClinicaEntrada,
    ctx: Annotated[Contexto, exigir_permissao("plataforma.clinica.criar")],
    resposta: Response,
) -> Clinica:
    clinica = await servico.criar(ctx, entrada)
    resposta.headers["Location"] = f"/v1/plataforma/clinicas/{clinica.id}"
    return clinica


@router_plataforma.patch(
    "/clinicas/{id}",
    operation_id="alterarStatusClinica",
    summary="Suspende, reativa ou encerra uma clínica",
    responses=_4XX,
)
async def alterar_status_clinica(
    id: uuid.UUID,
    entrada: AlterarStatusEntrada,
    ctx: Annotated[Contexto, exigir_permissao("plataforma.clinica.status")],
) -> Clinica:
    return await servico.alterar_status(ctx, id, entrada.status)
