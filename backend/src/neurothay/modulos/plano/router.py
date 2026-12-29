"""Rotas do plano terapêutico: só o profissional da equipe da criança (``x-regra-equipe``)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Request, Response, status

from neurothay.modulos.plano import servico
from neurothay.modulos.plano.esquemas import (
    AtualizacaoPlano,
    EncerramentoPlano,
    ItemPlano,
    ItemPlanoEntrada,
    ListaPlanos,
    NovoRascunho,
    Objetivo,
    ObjetivoAtualizacao,
    ObjetivoEntrada,
    Plano,
    PublicacaoPlano,
    TipoItem,
)
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.erros import Respostas, documentar_problema

router_plano = APIRouter(tags=["Plano terapêutico"])

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}
_CONFLITO: Respostas = {
    409: documentar_problema("Plano não editável (plano_nao_editavel) ou outro conflito"),
    **_4XX,
}
_EQUIPE = EscopoCrianca.EQUIPE


def _do_plano(acao: str) -> Any:
    return exigir_permissao(acao, _EQUIPE, recurso=servico.crianca_do_plano)


@router_plano.get(
    "/criancas/{id}/planos",
    operation_id="listarPlanos",
    summary="Versões do plano (vigente, rascunho e anteriores)",
    responses=_4XX,
)
async def listar_planos(
    id: uuid.UUID, ctx: Annotated[Contexto, exigir_permissao("plano.listar", _EQUIPE)]
) -> ListaPlanos:
    return await servico.listar(ctx, id)


@router_plano.post(
    "/criancas/{id}/planos",
    operation_id="criarRascunhoPlano",
    summary="Cria rascunho de nova versão (vazio ou copiando o vigente)",
    status_code=status.HTTP_201_CREATED,
    responses=_CONFLITO,
)
async def criar_rascunho(
    id: uuid.UUID,
    entrada: NovoRascunho,
    ctx: Annotated[Contexto, exigir_permissao("plano.criar_rascunho", _EQUIPE)],
    resposta: Response,
) -> Plano:
    plano = await servico.criar_rascunho(ctx, id, entrada)
    resposta.headers["Location"] = f"/v1/planos/{plano.id}"
    return plano


@router_plano.get(
    "/planos/{id}",
    operation_id="obterPlano",
    summary="Plano completo com objetivos, estratégias, adaptações e frequências",
    responses=_4XX,
)
async def obter_plano(
    id: uuid.UUID,
    ctx: Annotated[Contexto, _do_plano("plano.ler")],
    resposta: Response,
) -> Plano:
    plano, versao = await servico.obter(ctx, id)
    resposta.headers["ETag"] = versao
    return plano


@router_plano.patch(
    "/planos/{id}",
    operation_id="atualizarPlano",
    summary="Altera data da próxima revisão (rascunho ou vigente)",
    responses={412: documentar_problema("O plano mudou desde a leitura"), **_CONFLITO},
)
async def atualizar_plano(
    id: uuid.UUID,
    entrada: AtualizacaoPlano,
    request: Request,
    ctx: Annotated[Contexto, _do_plano("plano.atualizar")],
    resposta: Response,
) -> Plano:
    plano, versao = await servico.atualizar(ctx, id, entrada, request)
    resposta.headers["ETag"] = versao
    return plano


@router_plano.post(
    "/planos/{id}/publicar",
    operation_id="publicarPlano",
    summary="Revisão concluída; o rascunho vira vigente e a versão anterior fica congelada",
    responses=_CONFLITO,
)
async def publicar_plano(
    id: uuid.UUID,
    entrada: PublicacaoPlano,
    ctx: Annotated[Contexto, _do_plano("plano.publicar")],
) -> Plano:
    return await servico.publicar(ctx, id, entrada)


@router_plano.post(
    "/planos/{id}/encerrar",
    operation_id="encerrarPlano",
    summary="Encerra o plano vigente (ex.: alta)",
    responses=_CONFLITO,
)
async def encerrar_plano(
    id: uuid.UUID,
    entrada: EncerramentoPlano,
    ctx: Annotated[Contexto, _do_plano("plano.encerrar")],
) -> Plano:
    return await servico.encerrar(ctx, id, entrada)


@router_plano.post(
    "/planos/{id}/objetivos",
    operation_id="criarObjetivo",
    summary="Adiciona objetivo ao rascunho",
    status_code=status.HTTP_201_CREATED,
    responses=_CONFLITO,
)
async def criar_objetivo(
    id: uuid.UUID,
    entrada: ObjetivoEntrada,
    ctx: Annotated[Contexto, _do_plano("objetivo.criar")],
) -> Objetivo:
    return await servico.criar_objetivo(ctx, id, entrada)


def _do_objetivo(acao: str) -> Any:
    return exigir_permissao(acao, _EQUIPE, recurso=servico.crianca_do_objetivo)


@router_plano.patch(
    "/objetivos/{id}",
    operation_id="atualizarObjetivo",
    summary="Edita objetivo (rascunho) ou muda o status de acompanhamento (vigente)",
    responses=_CONFLITO,
)
async def atualizar_objetivo(
    id: uuid.UUID,
    entrada: ObjetivoAtualizacao,
    ctx: Annotated[Contexto, _do_objetivo("objetivo.atualizar")],
) -> Objetivo:
    return await servico.atualizar_objetivo(ctx, id, entrada)


@router_plano.delete(
    "/objetivos/{id}",
    operation_id="removerObjetivo",
    summary="Remove objetivo de um rascunho",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_CONFLITO,
)
async def remover_objetivo(
    id: uuid.UUID, ctx: Annotated[Contexto, _do_objetivo("objetivo.remover")]
) -> Response:
    await servico.remover_objetivo(ctx, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router_plano.post(
    "/planos/{id}/itens",
    operation_id="criarItemPlano",
    summary="Adiciona estratégia, adaptação ou frequência prevista ao rascunho",
    status_code=status.HTTP_201_CREATED,
    responses=_CONFLITO,
)
async def criar_item(
    id: uuid.UUID,
    entrada: ItemPlanoEntrada,
    ctx: Annotated[Contexto, _do_plano("plano.item.criar")],
) -> ItemPlano:
    return await servico.criar_item(ctx, id, entrada)


def _do_item(acao: str) -> Any:
    return exigir_permissao(acao, _EQUIPE, recurso=servico.crianca_do_item)


@router_plano.patch(
    "/planos/{plano_id}/itens/{tipo}/{id}",
    operation_id="atualizarItemPlano",
    summary="Atualiza item do rascunho",
    responses=_CONFLITO,
)
async def atualizar_item(
    plano_id: uuid.UUID,
    tipo: TipoItem,
    id: uuid.UUID,
    entrada: ItemPlanoEntrada,
    ctx: Annotated[Contexto, _do_item("plano.item.atualizar")],
) -> ItemPlano:
    return await servico.atualizar_item(ctx, plano_id, tipo, id, entrada)


@router_plano.delete(
    "/planos/{plano_id}/itens/{tipo}/{id}",
    operation_id="removerItemPlano",
    summary="Remove item do rascunho",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_CONFLITO,
)
async def remover_item(
    plano_id: uuid.UUID,
    tipo: TipoItem,
    id: uuid.UUID,
    ctx: Annotated[Contexto, _do_item("plano.item.remover")],
) -> Response:
    await servico.remover_item(ctx, plano_id, tipo, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
