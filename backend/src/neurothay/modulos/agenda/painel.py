"""Indicadores da clínica (gestor) e "Meu dia" (profissional).

Ficam na ``agenda`` porque são indicadores de agenda (``docs/05_arquitetura.md``, tabela 5.4):
tudo sai de ``agendamentos`` e ``disponibilidades``, com contagens de leitura sobre crianças,
equipe, sessões e planos (sem conteúdo clínico: só existência, status e datas).

Períodos em datas locais da clínica: ``de`` e ``ate`` entram inteiros, ou seja, os instantes
``[de 00:00, ate + 1 dia 00:00)`` no fuso da clínica, calculados em Python (não dependem da
base de fusos do servidor PostgreSQL).
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Final
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from sqlalchemy import Uuid, bindparam, text

from neurothay.modulos.agenda import servico
from neurothay.modulos.agenda.esquemas import (
    Faltas,
    Indicadores,
    IndicadorProfissional,
    MeuDia,
    Periodo,
    PlanoRevisaoVencida,
)
from neurothay.nucleo.autorizacao import Contexto, exigir_permissao
from neurothay.nucleo.erros import Respostas, documentar_problema, erro_campo

router_painel = APIRouter(tags=["Indicadores"])

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}
PERIODO_MAXIMO_DIAS: Final = 366
PENDENTES_MAXIMO: Final = 50
_UUID = Uuid()


def inicio_do_dia(dia: date, fuso: ZoneInfo) -> datetime:
    return datetime.combine(dia, time(0), tzinfo=fuso)


def _razao(parte: float, todo: float) -> float:
    return round(parte / todo, 4) if todo else 0.0


# Por profissional: contagens do período e horas agendadas x horas disponíveis. A
# disponibilidade soma, para cada dia do período, as faixas vigentes daquele dia da semana.
_POR_PROFISSIONAL = text("""
WITH dias AS (
    SELECT d::date AS dia
      FROM generate_series(CAST(:de AS date), CAST(:ate AS date), interval '1 day') AS d
),
disponivel AS (
    SELECT dp.profissional_id,
           sum(EXTRACT(EPOCH FROM (dp.hora_fim - dp.hora_inicio))) AS segundos
      FROM disponibilidades dp
      JOIN dias ON EXTRACT(DOW FROM dias.dia) = dp.dia_semana
               AND dp.vigente_de <= dias.dia
               AND (dp.vigente_ate IS NULL OR dp.vigente_ate >= dias.dia)
     GROUP BY dp.profissional_id
),
agenda AS (
    SELECT profissional_id,
           count(*) FILTER (WHERE status = 'realizado') AS realizadas,
           count(*) FILTER (WHERE status = 'falta') AS faltas,
           count(*) FILTER (WHERE status = 'falta' AND falta_justificada) AS justificadas,
           count(*) FILTER (WHERE status = 'cancelado') AS cancelamentos,
           coalesce(sum(EXTRACT(EPOCH FROM (fim - inicio)))
                    FILTER (WHERE status IN ('agendado', 'realizado')), 0) AS segundos
      FROM agendamentos
     WHERE inicio >= :de_instante AND inicio < :ate_instante
     GROUP BY profissional_id
)
SELECT p.id, p.nome,
       coalesce(a.realizadas, 0) AS realizadas,
       coalesce(a.faltas, 0) AS faltas,
       coalesce(a.justificadas, 0) AS justificadas,
       coalesce(a.cancelamentos, 0) AS cancelamentos,
       coalesce(a.segundos, 0) AS agendados,
       coalesce(d.segundos, 0) AS disponiveis
  FROM profissionais p
  LEFT JOIN agenda a ON a.profissional_id = p.id
  LEFT JOIN disponivel d ON d.profissional_id = p.id
 WHERE (p.status = 'ativo' OR a.profissional_id IS NOT NULL)
   AND (:profissional_id IS NULL OR p.id = :profissional_id)
 ORDER BY p.nome, p.id
""").bindparams(bindparam("profissional_id", type_=_UUID))

_DA_EQUIPE = """(:profissional_id IS NULL OR EXISTS (
    SELECT 1 FROM equipe_crianca e
     WHERE e.crianca_id = c.id AND e.profissional_id = :profissional_id
       AND e.inicio <= :hoje AND (e.fim IS NULL OR e.fim >= :hoje)))"""
_PACIENTES_ATIVOS = text(
    "SELECT count(*) FROM criancas c"  # noqa: S608 - trechos fixos deste módulo
    " WHERE c.status = 'ativa' AND c.arquivada_em IS NULL AND " + _DA_EQUIPE
).bindparams(bindparam("profissional_id", type_=_UUID))
# Plano vigente com a data de revisão já passada, de criança em atendimento.
_PLANOS_VENCIDOS = (
    "SELECT pl.id AS plano_id, c.id AS crianca_id, c.nome AS crianca_nome,"  # noqa: S608
    " pl.data_proxima_revisao"
    " FROM planos_terapeuticos pl JOIN criancas c ON c.id = pl.crianca_id"
    " WHERE pl.status = 'vigente' AND pl.data_proxima_revisao < :hoje"
    " AND c.status = 'ativa' AND c.arquivada_em IS NULL AND " + _DA_EQUIPE
)
_CONTAR_PLANOS_VENCIDOS = text(
    f"SELECT count(*) FROM ({_PLANOS_VENCIDOS}) AS vencidos"  # noqa: S608
).bindparams(bindparam("profissional_id", type_=_UUID))
_LISTAR_PLANOS_VENCIDOS = text(
    _PLANOS_VENCIDOS + " ORDER BY pl.data_proxima_revisao, c.nome, pl.id"
).bindparams(bindparam("profissional_id", type_=_UUID))


@router_painel.get(
    "/indicadores",
    operation_id="obterIndicadores",
    summary=(
        "Sessões realizadas, faltas, ocupação da agenda, pacientes ativos e planos com"
        " revisão vencida"
    ),
    responses=_4XX,
)
async def obter_indicadores(
    ctx: Annotated[Contexto, exigir_permissao("indicadores.ler")],
    de: Annotated[date, Query()],
    ate: Annotated[date, Query()],
    profissional_id: Annotated[uuid.UUID | None, Query()] = None,
) -> Indicadores:
    if ate < de:
        raise erro_campo("ate", "O fim do período não pode ser antes do início.")
    if (ate - de).days >= PERIODO_MAXIMO_DIAS:
        raise erro_campo("ate", "O período tem no máximo 366 dias.")
    parametros: dict[str, Any] = {
        "de": de,
        "ate": ate,
        "de_instante": inicio_do_dia(de, ctx.fuso),
        "ate_instante": inicio_do_dia(ate + timedelta(days=1), ctx.fuso),
        "profissional_id": profissional_id,
        "hoje": ctx.hoje,
    }
    linhas = (await ctx.sessao.execute(_POR_PROFISSIONAL, parametros)).all()
    realizadas = sum(linha.realizadas for linha in linhas)
    faltas = sum(linha.faltas for linha in linhas)
    agendados = sum(float(linha.agendados) for linha in linhas)
    disponiveis = sum(float(linha.disponiveis) for linha in linhas)
    equipe = {"profissional_id": profissional_id, "hoje": ctx.hoje}
    return Indicadores(
        periodo=Periodo(de=de, ate=ate),
        sessoes_realizadas=realizadas,
        faltas=Faltas(
            total=faltas,
            justificadas=sum(linha.justificadas for linha in linhas),
            taxa=_razao(faltas, realizadas + faltas),
        ),
        cancelamentos=sum(linha.cancelamentos for linha in linhas),
        ocupacao_agenda=_razao(agendados, disponiveis),
        pacientes_ativos=await ctx.sessao.scalar(_PACIENTES_ATIVOS, equipe) or 0,
        planos_revisao_vencida=await ctx.sessao.scalar(_CONTAR_PLANOS_VENCIDOS, equipe) or 0,
        por_profissional=[
            IndicadorProfissional(
                profissional_id=linha.id,
                nome=linha.nome,
                sessoes_realizadas=linha.realizadas,
                faltas=linha.faltas,
                ocupacao=_razao(float(linha.agendados), float(linha.disponiveis)),
            )
            for linha in linhas
        ],
    )


@router_painel.get(
    "/painel/meu-dia",
    operation_id="obterMeuDia",
    summary=(
        "Atendimentos de hoje, sessões a registrar e planos com revisão vencida do profissional"
    ),
    responses=_4XX,
)
async def obter_meu_dia(
    ctx: Annotated[Contexto, exigir_permissao("painel.meu_dia")],
) -> MeuDia:
    if ctx.profissional_id is None:  # vínculo de profissional sem cadastro de profissional
        return MeuDia(atendimentos_hoje=[], sessoes_pendentes=[], planos_revisao_vencida=[])
    eu = {"eu": ctx.profissional_id}
    hoje = await servico.consultar(
        ctx.sessao,
        ctx.fuso,
        [
            "a.profissional_id = :eu",
            "a.inicio >= :de",
            "a.inicio < :ate",
            "a.status <> 'cancelado'",
        ],
        {
            **eu,
            "de": inicio_do_dia(ctx.hoje, ctx.fuso),
            "ate": inicio_do_dia(ctx.hoje + timedelta(days=1), ctx.fuso),
        },
    )
    # Atendimentos que já começaram, com presença (ou ainda sem status) e sem sessão
    # registrada, ou só com rascunho.
    pendentes = await servico.consultar(
        ctx.sessao,
        ctx.fuso,
        [
            "a.profissional_id = :eu",
            "a.status IN ('agendado', 'realizado')",
            "a.inicio < :agora",
            "NOT EXISTS (SELECT 1 FROM sessoes se"
            " WHERE se.agendamento_id = a.id AND se.status <> 'rascunho')",
        ],
        {**eu, "agora": datetime.now(UTC)},
        ordem="a.inicio DESC, a.id",
        limite=PENDENTES_MAXIMO,
    )
    planos = await ctx.sessao.execute(
        _LISTAR_PLANOS_VENCIDOS, {"profissional_id": ctx.profissional_id, "hoje": ctx.hoje}
    )
    return MeuDia(
        atendimentos_hoje=hoje,
        sessoes_pendentes=pendentes,
        planos_revisao_vencida=[
            PlanoRevisaoVencida(
                crianca_id=p.crianca_id,
                crianca_nome=p.crianca_nome,
                plano_id=p.plano_id,
                data_proxima_revisao=p.data_proxima_revisao,
            )
            for p in planos
        ],
    )
