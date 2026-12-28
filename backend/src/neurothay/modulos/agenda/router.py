"""Rotas da agenda: disponibilidades, agendamentos, status e séries.

As rotas de um agendamento (``/agendamentos/{id}``) usam o escopo ``LISTA``: o ``id`` não é
da criança, e a regra do profissional (própria agenda + crianças da equipe para ver; só a
própria para alterar) é aplicada no serviço, que levanta :class:`AcessoNegado` (auditado).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime

from neurothay.modulos.agenda import servico
from neurothay.modulos.agenda.esquemas import (
    Agendamento,
    AgendamentoEntrada,
    Disponibilidade,
    DisponibilidadeEntrada,
    EncerrarSerieEntrada,
    ListaAgendamentos,
    ListaDisponibilidades,
    MudancaStatusAgendamento,
    RemarcacaoEntrada,
    SerieAgendamentoCriada,
    SerieAgendamentoEntrada,
    SerieEncerrada,
)
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.erros import Respostas, documentar_problema
from neurothay.nucleo.idempotencia import ChaveOpcional, Idempotencia

router_agenda = APIRouter(tags=["Agenda"])

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}
_CONFLITO: Respostas = {
    409: documentar_problema("Horário ocupado (conflito_agenda, com a lista em conflitos)"),
    **_4XX,
}


@router_agenda.get(
    "/profissionais/{id}/disponibilidades",
    operation_id="listarDisponibilidades",
    summary="Horários de atendimento do profissional",
    responses=_4XX,
)
async def listar_disponibilidades(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("disponibilidade.listar")],
) -> ListaDisponibilidades:
    return await servico.listar_disponibilidades(ctx, id)


@router_agenda.post(
    "/profissionais/{id}/disponibilidades",
    operation_id="criarDisponibilidade",
    summary="Adiciona faixa de disponibilidade semanal",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Faixa sobreposta"), **_4XX},
)
async def criar_disponibilidade(
    id: uuid.UUID,
    entrada: DisponibilidadeEntrada,
    ctx: Annotated[Contexto, exigir_permissao("disponibilidade.criar")],
) -> Disponibilidade:
    return await servico.criar_disponibilidade(ctx, id, entrada)


@router_agenda.delete(
    "/disponibilidades/{id}",
    operation_id="removerDisponibilidade",
    summary="Remove faixa de disponibilidade",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_4XX,
)
async def remover_disponibilidade(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("disponibilidade.remover")],
) -> Response:
    await servico.remover_disponibilidade(ctx, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router_agenda.get(
    "/agendamentos",
    operation_id="listarAgendamentos",
    summary="Agenda por período (dia ou semana), com filtros",
    description="Profissional vê a própria agenda e a das crianças da sua equipe.",
    responses=_4XX,
)
async def listar_agendamentos(
    ctx: Annotated[Contexto, exigir_permissao("agendamento.listar", EscopoCrianca.LISTA)],
    de: Annotated[AwareDatetime, Query()],
    ate: Annotated[AwareDatetime, Query(description="No máximo 31 dias depois de `de`")],
    profissional_id: Annotated[uuid.UUID | None, Query()] = None,
    crianca_id: Annotated[uuid.UUID | None, Query()] = None,
    sala_id: Annotated[uuid.UUID | None, Query()] = None,
    status: Annotated[
        str | None, Query(max_length=60, description="Lista separada por vírgula")
    ] = None,
) -> ListaAgendamentos:
    return await servico.listar(
        ctx,
        de,
        ate,
        profissional_id=profissional_id,
        crianca_id=crianca_id,
        sala_id=sala_id,
        status=status,
    )


@router_agenda.post(
    "/agendamentos",
    operation_id="criarAgendamento",
    summary="Agenda sessão avulsa",
    status_code=status.HTTP_201_CREATED,
    response_model=Agendamento,
    responses=_CONFLITO,
)
async def criar_agendamento(
    entrada: AgendamentoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("agendamento.criar")],
    idempotency_key: ChaveOpcional = None,
) -> Agendamento | JSONResponse:
    idempotencia = Idempotencia(ctx.sessao, idempotency_key, "POST /v1/agendamentos")
    repetida = await idempotencia.iniciar(entrada)
    if repetida is not None:
        return repetida
    criado = await servico.criar(ctx, entrada)
    await idempotencia.concluir(status.HTTP_201_CREATED, criado)
    return criado


@router_agenda.get(
    "/agendamentos/{id}",
    operation_id="obterAgendamento",
    summary="Detalhe do agendamento",
    responses=_4XX,
)
async def obter_agendamento(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("agendamento.ler", EscopoCrianca.LISTA)],
) -> Agendamento:
    return await servico.obter(ctx, id)


@router_agenda.patch(
    "/agendamentos/{id}",
    operation_id="remarcarAgendamento",
    summary="Remarca horário, sala ou profissional (só agendamentos com status agendado)",
    responses=_CONFLITO,
)
async def remarcar_agendamento(
    id: uuid.UUID,
    entrada: RemarcacaoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("agendamento.remarcar", EscopoCrianca.LISTA)],
) -> Agendamento:
    return await servico.remarcar(ctx, id, entrada)


@router_agenda.post(
    "/agendamentos/{id}/status",
    operation_id="registrarStatusAgendamento",
    summary=("Registra presença (realizado), falta (com ou sem justificativa) ou cancelamento"),
    responses={409: documentar_problema("Status já registrado"), **_4XX},
)
async def registrar_status(
    id: uuid.UUID,
    entrada: MudancaStatusAgendamento,
    ctx: Annotated[Contexto, exigir_permissao("agendamento.status", EscopoCrianca.LISTA)],
) -> Agendamento:
    return await servico.registrar_status(ctx, id, entrada)


@router_agenda.post(
    "/series-agendamento",
    operation_id="criarSerieAgendamento",
    summary="Cria agendamento recorrente semanal e gera as ocorrências das próximas semanas",
    description=(
        "Ocorrências em conflito não são criadas; a resposta lista cada conflito para a"
        " recepção resolver."
    ),
    status_code=status.HTTP_201_CREATED,
    response_model=SerieAgendamentoCriada,
    responses=_4XX,
)
async def criar_serie(
    entrada: SerieAgendamentoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("serie_agendamento.criar")],
    idempotency_key: ChaveOpcional = None,
) -> SerieAgendamentoCriada | JSONResponse:
    idempotencia = Idempotencia(ctx.sessao, idempotency_key, "POST /v1/series-agendamento")
    repetida = await idempotencia.iniciar(entrada)
    if repetida is not None:
        return repetida
    criada = await servico.criar_serie(ctx, entrada)
    await idempotencia.concluir(status.HTTP_201_CREATED, criada)
    return criada


@router_agenda.post(
    "/series-agendamento/{id}/encerrar",
    operation_id="encerrarSerieAgendamento",
    summary=(
        "Encerra a série a partir de uma data e cancela as ocorrências futuras ainda agendadas"
    ),
    responses={409: documentar_problema("Série já encerrada"), **_4XX},
)
async def encerrar_serie(
    id: uuid.UUID,
    entrada: EncerrarSerieEntrada,
    ctx: Annotated[Contexto, exigir_permissao("serie_agendamento.encerrar")],
) -> SerieEncerrada:
    return await servico.encerrar_serie(ctx, id, entrada)
