"""Rotas de sessões, observações dos profissionais e evolução (só o profissional da equipe).

``GET``/``POST /sessoes`` não têm criança no caminho (escopo ``LISTA``): o serviço confere a
equipe e a autoria e levanta :class:`AcessoNegado` (auditado).
"""

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse

from neurothay.modulos.sessoes import servico
from neurothay.modulos.sessoes.esquemas import (
    Evolucao,
    MotivoEntrada,
    Observacao,
    ObservacaoEntrada,
    PaginaObservacoes,
    PaginaSessoes,
    Sessao,
    SessaoAtualizacao,
    SessaoEntrada,
)
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.cifra import CifraCampos, obter_cifra_campos
from neurothay.nucleo.erros import ErroAplicacao, Respostas, documentar_problema
from neurothay.nucleo.idempotencia import ChaveOpcional, Idempotencia
from neurothay.nucleo.paginacao import LIMITE_PADRAO, Cursor, Cursores, Limite, obter_cursores

router_sessoes = APIRouter()

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}
_CONFLITO: Respostas = {409: documentar_problema("Conflito de estado"), **_4XX}
_EQUIPE = EscopoCrianca.EQUIPE
Cifra = Annotated[CifraCampos, Depends(obter_cifra_campos)]
Cursores_ = Annotated[Cursores, Depends(obter_cursores)]


def _da_sessao(acao: str) -> Any:
    return exigir_permissao(acao, _EQUIPE, recurso=servico.crianca_da_sessao)


@router_sessoes.get(
    "/sessoes",
    tags=["Sessões"],
    operation_id="listarSessoes",
    summary="Histórico de sessões",
    description="Só sessões de crianças da equipe do profissional; sem o texto das observações.",
    responses=_4XX,
)
async def listar_sessoes(
    ctx: Annotated[Contexto, exigir_permissao("sessao.listar", EscopoCrianca.LISTA)],
    cursores: Cursores_,
    crianca_id: Annotated[uuid.UUID | None, Query()] = None,
    profissional_id: Annotated[uuid.UUID | None, Query()] = None,
    status: Annotated[Literal["rascunho", "finalizada", "invalidada"] | None, Query()] = None,
    de: Annotated[date | None, Query()] = None,
    ate: Annotated[date | None, Query()] = None,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaSessoes:
    return await servico.listar(
        ctx,
        cursores,
        crianca_id=crianca_id,
        profissional_id=profissional_id,
        status=status,
        de=de,
        ate=ate,
        limite=limite,
        cursor=cursor,
    )


@router_sessoes.post(
    "/sessoes",
    tags=["Sessões"],
    operation_id="registrarSessao",
    summary="Registra a sessão de um agendamento (presença, atividades, medidas e observação)",
    status_code=status.HTTP_201_CREATED,
    response_model=Sessao,
    responses=_CONFLITO,
)
async def registrar_sessao(
    entrada: SessaoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("sessao.registrar", EscopoCrianca.LISTA)],
    cifra: Cifra,
    resposta: Response,
    idempotency_key: ChaveOpcional = None,
) -> Sessao | JSONResponse:
    if idempotency_key is None:
        raise ErroAplicacao(400, detalhe="Envie o cabeçalho Idempotency-Key.")
    idempotencia = Idempotencia(ctx.sessao, idempotency_key, "POST /v1/sessoes")
    repetida = await idempotencia.iniciar(entrada)
    if repetida is not None:
        sessao_id = Sessao.model_validate_json(bytes(repetida.body)).id
        repetida.headers["Location"] = f"/v1/sessoes/{sessao_id}"
        return repetida
    criada = await servico.registrar(ctx, entrada, cifra)
    await idempotencia.concluir(status.HTTP_201_CREATED, criada)
    resposta.headers["Location"] = f"/v1/sessoes/{criada.id}"
    return criada


@router_sessoes.get(
    "/sessoes/{id}",
    tags=["Sessões"],
    operation_id="obterSessao",
    summary="Detalhe da sessão, com observações decifradas",
    responses=_4XX,
)
async def obter_sessao(
    id: uuid.UUID,
    ctx: Annotated[Contexto, _da_sessao("sessao.ler")],
    cifra: Cifra,
    resposta: Response,
) -> Sessao:
    sessao, versao = await servico.obter(ctx, id, cifra)
    resposta.headers["ETag"] = versao
    return sessao


@router_sessoes.patch(
    "/sessoes/{id}",
    tags=["Sessões"],
    operation_id="atualizarSessao",
    summary="Edita a sessão (rascunho livre; finalizada só pelo autor, com histórico)",
    responses={412: documentar_problema("A sessão mudou desde a leitura"), **_CONFLITO},
)
async def atualizar_sessao(
    id: uuid.UUID,
    entrada: SessaoAtualizacao,
    request: Request,
    ctx: Annotated[Contexto, _da_sessao("sessao.atualizar")],
    cifra: Cifra,
    resposta: Response,
) -> Sessao:
    sessao, versao = await servico.atualizar(ctx, id, entrada, request, cifra)
    resposta.headers["ETag"] = versao
    return sessao


@router_sessoes.post(
    "/sessoes/{id}/finalizar",
    tags=["Sessões"],
    operation_id="finalizarSessao",
    summary="Finaliza a sessão (passa a contar na evolução)",
    responses=_CONFLITO,
)
async def finalizar_sessao(
    id: uuid.UUID, ctx: Annotated[Contexto, _da_sessao("sessao.finalizar")], cifra: Cifra
) -> Sessao:
    return await servico.finalizar(ctx, id, cifra)


@router_sessoes.post(
    "/sessoes/{id}/invalidar",
    tags=["Sessões"],
    operation_id="invalidarSessao",
    summary="Invalida registro feito por engano (não apaga; sai da evolução)",
    responses=_CONFLITO,
)
async def invalidar_sessao(
    id: uuid.UUID,
    entrada: MotivoEntrada,
    ctx: Annotated[Contexto, _da_sessao("sessao.invalidar")],
    cifra: Cifra,
) -> Sessao:
    return await servico.invalidar(ctx, id, entrada, cifra)


@router_sessoes.get(
    "/criancas/{id}/observacoes-profissionais",
    tags=["Sessões"],
    operation_id="listarObservacoesProfissionais",
    summary="Observações dos profissionais sobre a criança",
    responses=_4XX,
)
async def listar_observacoes(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("observacao_profissional.listar", _EQUIPE)],
    cifra: Cifra,
    cursores: Cursores_,
    de: Annotated[date | None, Query()] = None,
    ate: Annotated[date | None, Query()] = None,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaObservacoes:
    return await servico.listar_observacoes(
        ctx, id, cifra, cursores, de=de, ate=ate, limite=limite, cursor=cursor
    )


@router_sessoes.post(
    "/criancas/{id}/observacoes-profissionais",
    tags=["Sessões"],
    operation_id="criarObservacaoProfissional",
    summary="Registra observação",
    status_code=status.HTTP_201_CREATED,
    responses=_4XX,
)
async def criar_observacao(
    id: uuid.UUID,
    entrada: ObservacaoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("observacao_profissional.criar", _EQUIPE)],
    cifra: Cifra,
) -> Observacao:
    return await servico.criar_observacao(ctx, id, entrada, cifra)


@router_sessoes.post(
    "/observacoes-profissionais/{id}/invalidar",
    tags=["Sessões"],
    operation_id="invalidarObservacaoProfissional",
    summary="Invalida observação registrada por engano (só o autor)",
    responses=_CONFLITO,
)
async def invalidar_observacao(
    id: uuid.UUID,
    entrada: MotivoEntrada,
    ctx: Annotated[
        Contexto,
        exigir_permissao(
            "observacao_profissional.invalidar", _EQUIPE, recurso=servico.crianca_da_observacao
        ),
    ],
    cifra: Cifra,
) -> Observacao:
    return await servico.invalidar_observacao(ctx, id, entrada, cifra)


@router_sessoes.get(
    "/criancas/{id}/evolucao",
    tags=["Evolução"],
    operation_id="obterEvolucao",
    summary=(
        "Painel de evolução por objetivo e por habilidade, frequência e comparação entre dois"
        " períodos"
    ),
    responses=_4XX,
)
async def obter_evolucao(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("evolucao.ler", _EQUIPE)],
    de: Annotated[date, Query()],
    ate: Annotated[date, Query()],
    comparar_de: Annotated[date | None, Query()] = None,
    comparar_ate: Annotated[date | None, Query()] = None,
    area_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Evolucao:
    return await servico.obter_evolucao(
        ctx,
        id,
        de=de,
        ate=ate,
        comparar_de=comparar_de,
        comparar_ate=comparar_ate,
        area_id=area_id,
    )
