"""Rotas da clínica do contexto (dados, salas, termos) e do painel do operador da plataforma
(``/plataforma/clinicas``)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from neurothay.modulos.clinica import servico
from neurothay.modulos.clinica.esquemas import (
    AlterarStatusEntrada,
    Area,
    AreaEntrada,
    Clinica,
    ClinicaAtualizacao,
    CriarClinicaEntrada,
    Habilidade,
    HabilidadeEntrada,
    ListaAreas,
    ListaHabilidades,
    ListaSalas,
    ListaTermos,
    PaginaClinicas,
    Sala,
    SalaAtualizacao,
    SalaEntrada,
    Termo,
    TermoEntrada,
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


router_termos = APIRouter(tags=["Clínica"])


@router_termos.get(
    "/termos-consentimento",
    operation_id="listarTermos",
    summary="Versões dos termos de consentimento da clínica",
    responses=_4XX,
)
async def listar_termos(
    ctx: Annotated[Contexto, exigir_permissao("termo.listar")],
) -> ListaTermos:
    return await servico.listar_termos(ctx)


@router_termos.post(
    "/termos-consentimento",
    operation_id="publicarTermo",
    summary="Publica nova versão de um termo (a anterior fica marcada como substituída)",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Versão já publicada"), **_4XX},
)
async def publicar_termo(
    entrada: TermoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("termo.publicar")],
) -> Termo:
    return await servico.publicar_termo(ctx, entrada)


router_clinica = APIRouter(tags=["Clínica"])


@router_clinica.get(
    "/clinica",
    operation_id="obterClinica",
    summary="Dados e configurações da clínica do contexto",
    responses=_4XX,
)
async def obter_clinica(
    ctx: Annotated[Contexto, exigir_permissao("clinica.ler")],
) -> Clinica:
    return await servico.obter_clinica(ctx)


@router_clinica.patch(
    "/clinica",
    operation_id="atualizarClinica",
    summary="Atualiza dados, encarregado (LGPD) e configurações",
    responses=_4XX,
)
async def atualizar_clinica(
    entrada: ClinicaAtualizacao,
    ctx: Annotated[Contexto, exigir_permissao("clinica.atualizar")],
) -> Clinica:
    return await servico.atualizar_clinica(ctx, entrada)


@router_clinica.get("/salas", operation_id="listarSalas", summary="Lista salas", responses=_4XX)
async def listar_salas(
    ctx: Annotated[Contexto, exigir_permissao("sala.listar")],
) -> ListaSalas:
    return await servico.listar_salas(ctx)


@router_clinica.post(
    "/salas",
    operation_id="criarSala",
    summary="Cria sala",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Nome de sala já usado"), **_4XX},
)
async def criar_sala(
    entrada: SalaEntrada,
    ctx: Annotated[Contexto, exigir_permissao("sala.criar")],
    resposta: Response,
) -> Sala:
    sala = await servico.criar_sala(ctx, entrada)
    resposta.headers["Location"] = f"/v1/salas/{sala.id}"
    return sala


@router_clinica.patch(
    "/salas/{id}",
    operation_id="atualizarSala",
    summary="Renomeia ou desativa sala",
    responses=_4XX,
)
async def atualizar_sala(
    id: uuid.UUID,
    entrada: SalaAtualizacao,
    ctx: Annotated[Contexto, exigir_permissao("sala.atualizar")],
) -> Sala:
    return await servico.atualizar_sala(ctx, id, entrada)


@router_clinica.get(
    "/areas",
    operation_id="listarAreas",
    summary="Áreas de desenvolvimento usadas em objetivos e habilidades",
    responses=_4XX,
)
async def listar_areas(ctx: Annotated[Contexto, exigir_permissao("area.listar")]) -> ListaAreas:
    return await servico.listar_areas(ctx)


@router_clinica.post(
    "/areas",
    operation_id="criarArea",
    summary="Cria área",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Nome de área já usado"), **_4XX},
)
async def criar_area(
    entrada: AreaEntrada,
    ctx: Annotated[Contexto, exigir_permissao("area.criar")],
) -> Area:
    return await servico.criar_area(ctx, entrada)


@router_clinica.patch(
    "/areas/{id}",
    operation_id="atualizarArea",
    summary="Renomeia ou desativa área",
    responses=_4XX,
)
async def atualizar_area(
    id: uuid.UUID,
    entrada: AreaEntrada,
    ctx: Annotated[Contexto, exigir_permissao("area.atualizar")],
) -> Area:
    return await servico.atualizar_area(ctx, id, entrada)


@router_clinica.get(
    "/habilidades",
    operation_id="listarHabilidades",
    summary="Catálogo de habilidades da clínica",
    responses=_4XX,
)
async def listar_habilidades(
    ctx: Annotated[Contexto, exigir_permissao("habilidade.listar")],
    area_id: Annotated[uuid.UUID | None, Query()] = None,
    ativa: Annotated[bool | None, Query()] = None,
) -> ListaHabilidades:
    return await servico.listar_habilidades(ctx, area_id, ativa)


@router_clinica.post(
    "/habilidades",
    operation_id="criarHabilidade",
    summary="Cria habilidade no catálogo",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Nome de habilidade já usado na área"), **_4XX},
)
async def criar_habilidade(
    entrada: HabilidadeEntrada,
    ctx: Annotated[Contexto, exigir_permissao("habilidade.criar")],
) -> Habilidade:
    return await servico.criar_habilidade(ctx, entrada)


@router_clinica.patch(
    "/habilidades/{id}",
    operation_id="atualizarHabilidade",
    summary="Atualiza ou desativa habilidade",
    responses=_4XX,
)
async def atualizar_habilidade(
    id: uuid.UUID,
    entrada: HabilidadeEntrada,
    ctx: Annotated[Contexto, exigir_permissao("habilidade.atualizar")],
) -> Habilidade:
    return await servico.atualizar_habilidade(ctx, id, entrada)
