"""Rotas da família (visão da equipe) e do portal dos responsáveis.

Rotas do portal com criança no caminho usam o escopo ``PROPRIA`` (vínculo vigente com
``pode_acessar_portal``; sem ele, 403 auditado). Recursos do portal sem criança no caminho
(relatório, observação) acham a criança dona pela consulta ``recurso`` e passam pela mesma
regra; comunicados são filtrados pelo serviço.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel

from neurothay.modulos.portal import servico
from neurothay.modulos.portal.esquemas import (
    AtividadeCasa,
    AtividadeCasaAtualizacao,
    AtividadeCasaEntrada,
    Comunicado,
    ComunicadoEntrada,
    InicioPortal,
    ListaAgendamentosPortal,
    ListaAtividades,
    ListaCriancasPortal,
    Observacao,
    ObservacaoEntrada,
    PaginaComunicados,
    PaginaComunicadosRecebidos,
    PaginaObservacoes,
)
from neurothay.modulos.relatorios import servico as relatorios
from neurothay.modulos.sessoes.esquemas import Evolucao
from neurothay.nucleo.armazenamento import Armazenamento, UrlAssinada, obter_armazenamento
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.cifra import CifraCampos, obter_cifra_campos
from neurothay.nucleo.erros import Respostas, documentar_problema
from neurothay.nucleo.paginacao import LIMITE_PADRAO, Cursor, Cursores, Limite, obter_cursores

router_comunicacao = APIRouter()
router_portal = APIRouter()

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}
_CONFLITO: Respostas = {409: documentar_problema("Conflito de estado"), **_4XX}
_EQUIPE = EscopoCrianca.EQUIPE
_PROPRIA = EscopoCrianca.PROPRIA
Cifra = Annotated[CifraCampos, Depends(obter_cifra_campos)]
Cursores_ = Annotated[Cursores, Depends(obter_cursores)]
Armazenamento_ = Annotated[Armazenamento, Depends(obter_armazenamento)]


class ListaRelatoriosPortal(BaseModel):
    dados: list[relatorios.RelatorioResumo]


# ---- Família (equipe) ----


@router_comunicacao.get(
    "/criancas/{id}/observacoes-responsaveis",
    tags=["Família"],
    operation_id="listarObservacoesResponsaveis",
    summary="Observações registradas pelos pais no portal",
    responses=_4XX,
)
async def listar_observacoes_responsaveis(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("observacao_responsavel.listar", _EQUIPE)],
    cifra: Cifra,
    cursores: Cursores_,
    de: Annotated[date | None, Query()] = None,
    ate: Annotated[date | None, Query()] = None,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaObservacoes:
    return await servico.listar_observacoes_equipe(
        ctx, id, cifra, cursores, de=de, ate=ate, limite=limite, cursor=cursor
    )


@router_comunicacao.get(
    "/criancas/{id}/atividades-casa",
    tags=["Família"],
    operation_id="listarAtividadesCasa",
    summary="Atividades para casa",
    responses=_4XX,
)
async def listar_atividades_casa(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("atividade_casa.listar", _EQUIPE)],
    status: Annotated[Literal["rascunho", "publicada", "encerrada"] | None, Query()] = None,
) -> ListaAtividades:
    return await servico.listar_atividades(ctx, id, status)


@router_comunicacao.post(
    "/criancas/{id}/atividades-casa",
    tags=["Família"],
    operation_id="criarAtividadeCasa",
    summary="Cria atividade (rascunho)",
    status_code=status.HTTP_201_CREATED,
    responses=_4XX,
)
async def criar_atividade_casa(
    id: uuid.UUID,
    entrada: AtividadeCasaEntrada,
    ctx: Annotated[Contexto, exigir_permissao("atividade_casa.criar", _EQUIPE)],
) -> AtividadeCasa:
    return await servico.criar_atividade(ctx, id, entrada)


@router_comunicacao.patch(
    "/atividades-casa/{id}",
    tags=["Família"],
    operation_id="atualizarAtividadeCasa",
    summary="Edita, publica (fica visível no portal) ou encerra atividade",
    responses=_CONFLITO,
)
async def atualizar_atividade_casa(
    id: uuid.UUID,
    entrada: AtividadeCasaAtualizacao,
    ctx: Annotated[
        Contexto,
        exigir_permissao("atividade_casa.atualizar", _EQUIPE, recurso=servico.crianca_da_atividade),
    ],
) -> AtividadeCasa:
    return await servico.atualizar_atividade(ctx, id, entrada)


@router_comunicacao.get(
    "/comunicados",
    tags=["Família"],
    operation_id="listarComunicados",
    summary="Comunicados da clínica, com contagem de leitura",
    description="Gestão e recepção veem todos; o profissional, os que escreveu.",
    responses=_4XX,
)
async def listar_comunicados(
    ctx: Annotated[Contexto, exigir_permissao("comunicado.listar")],
    cursores: Cursores_,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaComunicados:
    return await servico.listar_comunicados(ctx, cursores, limite=limite, cursor=cursor)


@router_comunicacao.post(
    "/comunicados",
    tags=["Família"],
    operation_id="criarComunicado",
    summary="Cria comunicado (rascunho)",
    description=(
        'Profissional só pode escolher crianças da própria equipe; "todos_responsaveis" é '
        "exclusivo de gestor e recepção."
    ),
    status_code=status.HTTP_201_CREATED,
    responses=_4XX,
)
async def criar_comunicado(
    entrada: ComunicadoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("comunicado.criar", EscopoCrianca.LISTA)],
) -> Comunicado:
    return await servico.criar_comunicado(ctx, entrada)


@router_comunicacao.post(
    "/comunicados/{id}/publicar",
    tags=["Família"],
    operation_id="publicarComunicado",
    summary="Publica e materializa os destinatários (responsáveis com acesso ao portal)",
    responses=_CONFLITO,
)
async def publicar_comunicado(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("comunicado.publicar", EscopoCrianca.LISTA)],
) -> Comunicado:
    return await servico.publicar_comunicado(ctx, id)


# ---- Portal dos responsáveis ----


@router_portal.get(
    "/portal/criancas",
    tags=["Portal"],
    operation_id="portalListarCriancas",
    summary="Crianças do responsável nesta clínica",
    responses=_4XX,
)
async def portal_listar_criancas(
    ctx: Annotated[Contexto, exigir_permissao("portal.crianca.listar")],
) -> ListaCriancasPortal:
    return await servico.portal_listar_criancas(ctx)


@router_portal.get(
    "/portal/criancas/{id}/inicio",
    tags=["Portal"],
    operation_id="portalInicio",
    summary="Próxima sessão e novidades (relatórios, atividades e comunicados não vistos)",
    responses=_4XX,
)
async def portal_inicio(
    id: uuid.UUID, ctx: Annotated[Contexto, exigir_permissao("portal.inicio", _PROPRIA)]
) -> InicioPortal:
    return await servico.portal_inicio(ctx, id)


@router_portal.get(
    "/portal/criancas/{id}/agenda",
    tags=["Portal"],
    operation_id="portalAgenda",
    summary="Agenda da criança",
    responses=_4XX,
)
async def portal_agenda(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("portal.agenda.ler", _PROPRIA)],
    de: Annotated[date | None, Query()] = None,
    ate: Annotated[date | None, Query()] = None,
) -> ListaAgendamentosPortal:
    return await servico.portal_agenda(ctx, id, de, ate)


@router_portal.get(
    "/portal/criancas/{id}/evolucao",
    tags=["Portal"],
    operation_id="portalEvolucao",
    summary="Evolução resumida dos objetivos que o profissional marcou como visíveis",
    responses=_4XX,
)
async def portal_evolucao(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("portal.evolucao.ler", _PROPRIA)],
    de: Annotated[date | None, Query()] = None,
    ate: Annotated[date | None, Query()] = None,
) -> Evolucao:
    return await servico.portal_evolucao(ctx, id, de, ate)


@router_portal.get(
    "/portal/criancas/{id}/relatorios",
    tags=["Portal"],
    operation_id="portalRelatorios",
    summary="Relatórios liberados",
    responses=_4XX,
)
async def portal_relatorios(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("portal.relatorio.listar", _PROPRIA)],
) -> ListaRelatoriosPortal:
    return ListaRelatoriosPortal(dados=await servico.portal_relatorios(ctx, id))


@router_portal.get(
    "/portal/relatorios/{id}/pdf",
    tags=["Portal"],
    operation_id="portalBaixarRelatorio",
    summary="URL assinada do PDF de um relatório liberado",
    responses=_4XX,
)
async def portal_baixar_relatorio(
    id: uuid.UUID,
    ctx: Annotated[
        Contexto,
        exigir_permissao(
            "portal.relatorio.baixar", _PROPRIA, recurso=servico.crianca_do_relatorio_liberado
        ),
    ],
    armazenamento: Armazenamento_,
) -> UrlAssinada:
    return await servico.portal_baixar_relatorio(ctx, id, armazenamento)


@router_portal.get(
    "/portal/criancas/{id}/atividades-casa",
    tags=["Portal"],
    operation_id="portalAtividadesCasa",
    summary="Atividades publicadas",
    responses=_4XX,
)
async def portal_atividades_casa(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("portal.atividade_casa.listar", _PROPRIA)],
) -> ListaAtividades:
    return await servico.portal_atividades(ctx, id)


@router_portal.get(
    "/portal/comunicados",
    tags=["Portal"],
    operation_id="portalComunicados",
    summary="Comunicados recebidos",
    responses=_4XX,
)
async def portal_comunicados(
    ctx: Annotated[Contexto, exigir_permissao("portal.comunicado.listar")],
    cursores: Cursores_,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaComunicadosRecebidos:
    return await servico.portal_comunicados(ctx, cursores, limite=limite, cursor=cursor)


@router_portal.post(
    "/portal/comunicados/{id}/lido",
    tags=["Portal"],
    operation_id="portalMarcarComunicadoLido",
    summary="Marca comunicado como lido (idempotente)",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_4XX,
)
async def portal_marcar_comunicado_lido(
    id: uuid.UUID, ctx: Annotated[Contexto, exigir_permissao("portal.comunicado.lido")]
) -> Response:
    await servico.portal_marcar_lido(ctx, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router_portal.get(
    "/portal/criancas/{id}/observacoes",
    tags=["Portal"],
    operation_id="portalListarObservacoes",
    summary="Observações que o próprio responsável registrou",
    responses=_4XX,
)
async def portal_listar_observacoes(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("portal.observacao.listar", _PROPRIA)],
    cifra: Cifra,
    cursores: Cursores_,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaObservacoes:
    return await servico.portal_listar_observacoes(
        ctx, id, cifra, cursores, limite=limite, cursor=cursor
    )


@router_portal.post(
    "/portal/criancas/{id}/observacoes",
    tags=["Portal"],
    operation_id="portalCriarObservacao",
    summary="Registra observação sobre o desenvolvimento da criança",
    status_code=status.HTTP_201_CREATED,
    responses=_4XX,
)
async def portal_criar_observacao(
    id: uuid.UUID,
    entrada: ObservacaoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("portal.observacao.criar", _PROPRIA)],
    cifra: Cifra,
) -> Observacao:
    return await servico.portal_criar_observacao(ctx, id, entrada, cifra)


@router_portal.delete(
    "/portal/observacoes/{id}",
    tags=["Portal"],
    operation_id="portalRetirarObservacao",
    summary="Retira a própria observação (sai da visão da equipe; a linha é retida)",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_4XX,
)
async def portal_retirar_observacao(
    id: uuid.UUID,
    ctx: Annotated[
        Contexto,
        exigir_permissao(
            "portal.observacao.retirar", _PROPRIA, recurso=servico.crianca_da_observacao
        ),
    ],
) -> Response:
    await servico.portal_retirar_observacao(ctx, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
