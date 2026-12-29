"""Rotas dos relatórios de evolução (só o profissional da equipe da criança; liberar, só o
autor). O portal dos responsáveis usa :mod:`neurothay.modulos.relatorios.servico`."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response, status

from neurothay.modulos.relatorios import servico
from neurothay.modulos.relatorios.esquemas import (
    ListaRelatorios,
    Relatorio,
    RelatorioAtualizacao,
    RelatorioEntrada,
)
from neurothay.nucleo.armazenamento import Armazenamento, UrlAssinada, obter_armazenamento
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.cifra import CifraCampos, obter_cifra_campos
from neurothay.nucleo.erros import Respostas, documentar_problema

router_relatorios = APIRouter()

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}
_CONFLITO: Respostas = {409: documentar_problema("Conflito de estado"), **_4XX}
_EQUIPE = EscopoCrianca.EQUIPE
Cifra = Annotated[CifraCampos, Depends(obter_cifra_campos)]


def _do_relatorio(acao: str) -> Any:
    return exigir_permissao(acao, _EQUIPE, recurso=servico.crianca_do_relatorio)


@router_relatorios.get(
    "/criancas/{id}/relatorios",
    tags=["Relatórios"],
    operation_id="listarRelatorios",
    summary="Relatórios da criança",
    responses=_4XX,
)
async def listar_relatorios(
    id: uuid.UUID, ctx: Annotated[Contexto, exigir_permissao("relatorio.listar", _EQUIPE)]
) -> ListaRelatorios:
    return await servico.listar(ctx, id)


@router_relatorios.post(
    "/criancas/{id}/relatorios",
    tags=["Relatórios"],
    operation_id="criarRelatorio",
    summary="Cria rascunho de relatório por período (pré-preenchido com os dados do período)",
    status_code=status.HTTP_201_CREATED,
    responses=_4XX,
)
async def criar_relatorio(
    id: uuid.UUID,
    entrada: RelatorioEntrada,
    ctx: Annotated[Contexto, exigir_permissao("relatorio.criar", _EQUIPE)],
    cifra: Cifra,
    resposta: Response,
) -> Relatorio:
    relatorio = await servico.criar(ctx, id, entrada, cifra)
    resposta.headers["Location"] = f"/v1/relatorios/{relatorio.id}"
    return relatorio


@router_relatorios.get(
    "/relatorios/{id}",
    tags=["Relatórios"],
    operation_id="obterRelatorio",
    summary="Relatório com conteúdo",
    responses=_4XX,
)
async def obter_relatorio(
    id: uuid.UUID,
    ctx: Annotated[Contexto, _do_relatorio("relatorio.ler")],
    cifra: Cifra,
    resposta: Response,
) -> Relatorio:
    relatorio, versao = await servico.obter(ctx, id, cifra)
    resposta.headers["ETag"] = versao
    return relatorio


@router_relatorios.patch(
    "/relatorios/{id}",
    tags=["Relatórios"],
    operation_id="editarRelatorio",
    summary="Edita o rascunho (seções, objetivos incluídos, textos)",
    responses={412: documentar_problema("O relatório mudou desde a leitura"), **_CONFLITO},
)
async def editar_relatorio(
    id: uuid.UUID,
    entrada: RelatorioAtualizacao,
    request: Request,
    ctx: Annotated[Contexto, _do_relatorio("relatorio.editar")],
    cifra: Cifra,
    resposta: Response,
) -> Relatorio:
    relatorio, versao = await servico.editar(ctx, id, entrada, request, cifra)
    resposta.headers["ETag"] = versao
    return relatorio


@router_relatorios.post(
    "/relatorios/{id}/finalizar",
    tags=["Relatórios"],
    operation_id="finalizarRelatorio",
    summary="Congela o conteúdo e enfileira a geração do PDF (202)",
    status_code=status.HTTP_202_ACCEPTED,
    responses=_CONFLITO,
)
async def finalizar_relatorio(
    id: uuid.UUID, ctx: Annotated[Contexto, _do_relatorio("relatorio.finalizar")], cifra: Cifra
) -> Relatorio:
    return await servico.finalizar(ctx, id, cifra)


@router_relatorios.post(
    "/relatorios/{id}/liberar",
    tags=["Relatórios"],
    operation_id="liberarRelatorio",
    summary="Libera o relatório finalizado para os responsáveis no portal",
    responses=_CONFLITO,
)
async def liberar_relatorio(
    id: uuid.UUID, ctx: Annotated[Contexto, _do_relatorio("relatorio.liberar")], cifra: Cifra
) -> Relatorio:
    return await servico.liberar(ctx, id, cifra)


@router_relatorios.get(
    "/relatorios/{id}/pdf",
    tags=["Relatórios"],
    operation_id="baixarRelatorioPdf",
    summary="URL assinada (5 minutos) para baixar o PDF",
    responses=_CONFLITO,
)
async def baixar_relatorio_pdf(
    id: uuid.UUID,
    ctx: Annotated[Contexto, _do_relatorio("relatorio.baixar")],
    armazenamento: Annotated[Armazenamento, Depends(obter_armazenamento)],
) -> UrlAssinada:
    return await servico.url_pdf(ctx, id, armazenamento)
