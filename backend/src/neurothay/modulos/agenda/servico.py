"""Agenda: disponibilidades, agendamentos avulsos, séries semanais, presença/falta/cancelamento
e conflitos de horário (``docs/06_banco_de_dados.md``, seção 6.9).

**Conflitos.** Dois agendamentos que ocupam a agenda (``agendado`` ou ``realizado``) não se
sobrepõem no mesmo profissional nem na mesma sala; os intervalos são ``[inicio, fim)``, então
um atendimento que começa quando o outro termina não conflita. A verificação acontece na
transação da escrita, **depois** de ``pg_advisory_xact_lock`` por profissional e por sala
(:func:`bloquear_agenda`): duas requisições simultâneas para o mesmo profissional ou sala
passam uma de cada vez, e a segunda já enxerga a linha da primeira. Escolhemos o bloqueio
consultivo, e não ``SELECT ... FOR UPDATE`` na linha do profissional/sala, porque (1) não
disputa o bloqueio de linha com edições do cadastro, (2) funciona para agendamento sem sala e
(3) é exatamente o desenho documentado. As chaves são tomadas em ordem crescente (sem
deadlock entre "profissional A + sala 1" e "profissional B + sala 1"). Onde existe
``btree_gist`` (CI, RDS), as restrições ``EXCLUDE`` do banco são a segunda barreira; uma
violação delas também vira 409 ``conflito_agenda``.

**Recorrência.** A série semanal é materializada em ``agendamentos`` até ``gerada_ate``
(12 semanas a partir do início; :func:`estender_series`, chamado pelo worker uma vez por dia,
avança o horizonte). Ocorrências em conflito não são criadas: a resposta as lista
(``SerieAgendamentoCriada.conflitos``), como no contrato.

As consultas que juntam crianças, profissionais, salas, equipe, sessões e planos são SQL
próprio deste módulo, só de leitura; nenhum modelo de outro módulo é importado
(``docs/05_arquitetura.md``, seção 5.4).
"""

import hashlib
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

from sqlalchemy import Date, Row, Uuid, bindparam, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.modulos.agenda.esquemas import (
    Agendamento,
    AgendamentoEntrada,
    Conflito,
    ConflitoSerie,
    Disponibilidade,
    DisponibilidadeEntrada,
    EncerrarSerieEntrada,
    ListaAgendamentos,
    ListaDisponibilidades,
    MudancaStatusAgendamento,
    Referencia,
    RemarcacaoEntrada,
    SerieAgendamentoCriada,
    SerieAgendamentoEntrada,
    SerieEncerrada,
)
from neurothay.modulos.agenda.modelos import Agendamento as AgendamentoModelo
from neurothay.modulos.agenda.modelos import Disponibilidade as DisponibilidadeModelo
from neurothay.modulos.agenda.modelos import SerieAgendamento
from neurothay.nucleo.autorizacao import PROFISSIONAL, AcessoNegado, Contexto
from neurothay.nucleo.banco import Engines, sessao_clinica, sessao_global
from neurothay.nucleo.erros import ErroAplicacao, erro_campo

OCUPAM_AGENDA: Final = ("agendado", "realizado")
DURACAO_MAXIMA: Final = timedelta(hours=8)
PERIODO_MAXIMO: Final = timedelta(days=31)
HORIZONTE_SERIE: Final = timedelta(weeks=12)
_EXCLUSAO = "23P01"  # exclusion_violation (restrições btree_gist)

# ---- Leitura de agendamentos (com nomes para a tela) ----

SELECT_AGENDAMENTO: Final = """
SELECT a.id, a.crianca_id, c.nome AS crianca_nome, a.profissional_id,
       p.nome AS profissional_nome, a.sala_id, s.nome AS sala_nome, a.serie_id, a.inicio,
       a.fim, a.status, a.falta_justificada, a.justificativa,
       EXISTS (SELECT 1 FROM sessoes se WHERE se.agendamento_id = a.id) AS tem_sessao
  FROM agendamentos a
  JOIN criancas c ON c.id = a.crianca_id
  JOIN profissionais p ON p.id = a.profissional_id
  LEFT JOIN salas s ON s.id = a.sala_id
"""
# Profissional: a própria agenda e a das crianças da sua equipe (vínculo ativo hoje).
VISIVEL_AO_PROFISSIONAL: Final = """(a.profissional_id = :eu OR EXISTS (
    SELECT 1 FROM equipe_crianca e
     WHERE e.crianca_id = a.crianca_id AND e.profissional_id = :eu
       AND e.inicio <= :hoje AND (e.fim IS NULL OR e.fim >= :hoje)))"""
_NA_EQUIPE = text("""
SELECT 1 FROM equipe_crianca
 WHERE crianca_id = :crianca_id AND profissional_id = :profissional_id
   AND inicio <= :hoje AND (fim IS NULL OR fim >= :hoje)
""")
_CRIANCA = text("SELECT status, arquivada_em FROM criancas WHERE id = :id")
_PROFISSIONAL = text("SELECT status FROM profissionais WHERE id = :id")
_SALA = text("SELECT ativa FROM salas WHERE id = :id")


def agendamento(linha: Row[Any], fuso: ZoneInfo) -> Agendamento:
    sala = None if linha.sala_id is None else Referencia(id=linha.sala_id, nome=linha.sala_nome)
    return Agendamento(
        id=linha.id,
        crianca=Referencia(id=linha.crianca_id, nome=linha.crianca_nome),
        profissional=Referencia(id=linha.profissional_id, nome=linha.profissional_nome),
        sala=sala,
        serie_id=linha.serie_id,
        inicio=linha.inicio.astimezone(fuso),
        fim=linha.fim.astimezone(fuso),
        status=linha.status,
        falta_justificada=linha.falta_justificada,
        justificativa=linha.justificativa,
        tem_sessao=linha.tem_sessao,
    )


async def consultar(
    sessao: AsyncSession,
    fuso: ZoneInfo,
    condicoes: Sequence[str],
    parametros: Mapping[str, Any],
    *,
    ordem: str = "a.inicio, a.id",
    limite: int | None = None,
) -> list[Agendamento]:
    """Agendamentos que atendem a ``condicoes`` (trechos fixos deste módulo, nunca texto do
    cliente; os valores vão em ``parametros``)."""
    sql = SELECT_AGENDAMENTO
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += f" ORDER BY {ordem}"
    if limite is not None:
        sql += f" LIMIT {int(limite)}"
    linhas = await sessao.execute(text(sql), dict(parametros))
    return [agendamento(linha, fuso) for linha in linhas]


async def _obter(ctx: Contexto, agendamento_id: uuid.UUID) -> Agendamento:
    [encontrado] = await consultar(ctx.sessao, ctx.fuso, ["a.id = :id"], {"id": agendamento_id})
    return encontrado


async def _na_equipe(ctx: Contexto, crianca_id: uuid.UUID, profissional_id: uuid.UUID) -> bool:
    return (
        await ctx.sessao.scalar(
            _NA_EQUIPE,
            {"crianca_id": crianca_id, "profissional_id": profissional_id, "hoje": ctx.hoje},
        )
        is not None
    )


# ---- Regras de acesso do profissional (matriz 7.11: "Própria" e "Própria + Equipe") ----


def _exigir_propria(ctx: Contexto, profissional_id: uuid.UUID, crianca_id: uuid.UUID) -> None:
    if ctx.perfil == PROFISSIONAL and profissional_id != ctx.profissional_id:
        raise AcessoNegado(
            detalhe="O profissional só altera a própria agenda.", crianca_id=crianca_id
        )


async def _exigir_visivel(ctx: Contexto, a: Agendamento) -> None:
    if ctx.perfil != PROFISSIONAL or a.profissional.id == ctx.profissional_id:
        return
    if ctx.profissional_id is None or not await _na_equipe(ctx, a.crianca.id, ctx.profissional_id):
        raise AcessoNegado("fora_da_equipe", crianca_id=a.crianca.id)


# ---- Validações dos participantes ----


async def _validar_crianca(ctx: Contexto, crianca_id: uuid.UUID) -> None:
    crianca = (await ctx.sessao.execute(_CRIANCA, {"id": crianca_id})).one_or_none()
    if crianca is None:
        raise erro_campo("crianca_id", "Criança não encontrada nesta clínica.")
    if crianca.status != "ativa" or crianca.arquivada_em is not None:
        raise erro_campo("crianca_id", "A criança não está em atendimento.")


async def _validar_profissional(ctx: Contexto, profissional_id: uuid.UUID) -> None:
    situacao = await ctx.sessao.scalar(_PROFISSIONAL, {"id": profissional_id})
    if situacao != "ativo":
        raise erro_campo("profissional_id", "Profissional ativo não encontrado nesta clínica.")


async def _validar_sala(ctx: Contexto, sala_id: uuid.UUID | None) -> None:
    if sala_id is not None and await ctx.sessao.scalar(_SALA, {"id": sala_id}) is not True:
        raise erro_campo("sala_id", "Sala ativa não encontrada nesta clínica.")


def _validar_intervalo(inicio: datetime, fim: datetime) -> None:
    if fim <= inicio:
        raise erro_campo("fim", "O fim precisa ser depois do início.")
    if fim - inicio > DURACAO_MAXIMA:
        raise erro_campo("fim", "Um agendamento dura no máximo 8 horas.")


# ---- Conflitos ----


def chave_bloqueio(tipo: str, recurso_id: uuid.UUID) -> int:
    """Chave (bigint) do ``pg_advisory_xact_lock`` da agenda de um profissional ou sala."""
    resumo = hashlib.blake2b(f"agenda:{tipo}:{recurso_id}".encode(), digest_size=8).digest()
    return int.from_bytes(resumo, "big", signed=True)


async def bloquear_agenda(
    sessao: AsyncSession, profissional_id: uuid.UUID, sala_id: uuid.UUID | None
) -> None:
    """Serializa as escritas na agenda do profissional e da sala até o fim da transação."""
    chaves = [chave_bloqueio("profissional", profissional_id)]
    if sala_id is not None:
        chaves.append(chave_bloqueio("sala", sala_id))
    for chave in sorted(chaves):
        await sessao.execute(text("SELECT pg_advisory_xact_lock(:chave)"), {"chave": chave})


_OCUPADOS = text("""
SELECT id, inicio, fim, profissional_id, sala_id
  FROM agendamentos
 WHERE status IN ('agendado', 'realizado') AND inicio < :ate AND fim > :de
   AND (profissional_id = :profissional_id OR sala_id = :sala_id)
   AND id IS DISTINCT FROM :ignorar
 ORDER BY inicio, id
""").bindparams(
    bindparam("sala_id", type_=Uuid()),
    bindparam("ignorar", type_=Uuid()),
)


@dataclass(frozen=True)
class _Ocupado:
    id: uuid.UUID
    inicio: datetime
    fim: datetime
    profissional_id: uuid.UUID
    sala_id: uuid.UUID | None


async def _ocupados(
    sessao: AsyncSession,
    profissional_id: uuid.UUID,
    sala_id: uuid.UUID | None,
    de: datetime,
    ate: datetime,
    ignorar: uuid.UUID | None = None,
) -> list[_Ocupado]:
    linhas = await sessao.execute(
        _OCUPADOS,
        {
            "profissional_id": profissional_id,
            "sala_id": sala_id,
            "de": de,
            "ate": ate,
            "ignorar": ignorar,
        },
    )
    return [_Ocupado(*linha) for linha in linhas]


def _conflitos(
    inicio: datetime,
    fim: datetime,
    profissional_id: uuid.UUID,
    sala_id: uuid.UUID | None,
    ocupados: Sequence[_Ocupado],
) -> list[Conflito]:
    encontrados = []
    for o in ocupados:
        if o.inicio >= fim or o.fim <= inicio:
            continue
        if o.profissional_id == profissional_id:
            encontrados.append(
                Conflito(
                    agendamento_id=o.id, inicio=o.inicio, fim=o.fim, motivo="profissional_ocupado"
                )
            )
        if sala_id is not None and o.sala_id == sala_id:
            encontrados.append(
                Conflito(agendamento_id=o.id, inicio=o.inicio, fim=o.fim, motivo="sala_ocupada")
            )
    return encontrados


def erro_conflito(conflitos: Sequence[Conflito], fuso: ZoneInfo) -> ErroAplicacao:
    return ErroAplicacao(
        409,
        codigo="conflito_agenda",
        detalhe="O profissional ou a sala já tem agendamento nesse horário.",
        extensoes={
            "conflitos": [
                c.model_copy(
                    update={"inicio": c.inicio.astimezone(fuso), "fim": c.fim.astimezone(fuso)}
                ).model_dump(mode="json")
                for c in conflitos
            ]
        },
    )


async def _verificar_livre(
    ctx: Contexto,
    inicio: datetime,
    fim: datetime,
    profissional_id: uuid.UUID,
    sala_id: uuid.UUID | None,
    ignorar: uuid.UUID | None = None,
) -> None:
    await bloquear_agenda(ctx.sessao, profissional_id, sala_id)
    ocupados = await _ocupados(ctx.sessao, profissional_id, sala_id, inicio, fim, ignorar)
    conflitos = _conflitos(inicio, fim, profissional_id, sala_id, ocupados)
    if conflitos:
        raise erro_conflito(conflitos, ctx.fuso)


async def _gravar(ctx: Contexto, a: AgendamentoModelo) -> None:
    """Flush num savepoint: a restrição EXCLUDE (quando existe) também vira 409."""
    ctx.sessao.add(a)
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == _EXCLUSAO:  # pragma: no cover - só com btree_gist
            ocupados = await _ocupados(
                ctx.sessao, a.profissional_id, a.sala_id, a.inicio, a.fim, a.id
            )
            raise erro_conflito(
                _conflitos(a.inicio, a.fim, a.profissional_id, a.sala_id, ocupados), ctx.fuso
            ) from exc
        raise ErroAplicacao(409, detalhe="A série já tem uma ocorrência nesse horário.") from exc


# ---- Disponibilidades ----


def _disponibilidade(d: DisponibilidadeModelo) -> Disponibilidade:
    return Disponibilidade(
        id=d.id,
        profissional_id=d.profissional_id,
        dia_semana=d.dia_semana,
        hora_inicio=d.hora_inicio.strftime("%H:%M"),
        hora_fim=d.hora_fim.strftime("%H:%M"),
        sala_id=d.sala_id,
        vigente_de=d.vigente_de,
        vigente_ate=d.vigente_ate,
    )


async def _profissional_da_disponibilidade(ctx: Contexto, profissional_id: uuid.UUID) -> None:
    """404 se o profissional não é da clínica; 403 se outro profissional tenta mexer."""
    if await ctx.sessao.scalar(_PROFISSIONAL, {"id": profissional_id}) is None:
        raise ErroAplicacao(404)
    if ctx.perfil == PROFISSIONAL and profissional_id != ctx.profissional_id:
        raise AcessoNegado(detalhe="O profissional só gerencia a própria disponibilidade.")


async def listar_disponibilidades(
    ctx: Contexto, profissional_id: uuid.UUID
) -> ListaDisponibilidades:
    """Faixas vigentes ou futuras (as já encerradas não aparecem)."""
    await _profissional_da_disponibilidade(ctx, profissional_id)
    D = DisponibilidadeModelo  # noqa: N806
    faixas = await ctx.sessao.scalars(
        select(D)
        .where(
            D.profissional_id == profissional_id,
            (D.vigente_ate.is_(None)) | (D.vigente_ate >= ctx.hoje),
        )
        .order_by(D.dia_semana, D.hora_inicio, D.vigente_de, D.id)
    )
    return ListaDisponibilidades(dados=[_disponibilidade(d) for d in faixas])


_DISPONIBILIDADE_SOBREPOSTA = text("""
SELECT 1 FROM disponibilidades
 WHERE profissional_id = :profissional_id AND dia_semana = :dia_semana
   AND hora_inicio < :hora_fim AND hora_fim > :hora_inicio
   AND vigente_de <= COALESCE(:vigente_ate, 'infinity'::date)
   AND COALESCE(vigente_ate, 'infinity'::date) >= :vigente_de
 LIMIT 1
""").bindparams(bindparam("vigente_ate", type_=Date()))


async def criar_disponibilidade(
    ctx: Contexto, profissional_id: uuid.UUID, entrada: DisponibilidadeEntrada
) -> Disponibilidade:
    await _profissional_da_disponibilidade(ctx, profissional_id)
    if entrada.hora_fim <= entrada.hora_inicio:
        raise erro_campo("hora_fim", "O fim precisa ser depois do início.")
    vigente_de = entrada.vigente_de or ctx.hoje
    if entrada.vigente_ate is not None and entrada.vigente_ate < vigente_de:
        raise erro_campo("vigente_ate", "O fim da vigência não pode ser antes do início.")
    await _validar_sala(ctx, entrada.sala_id)
    sobreposta = await ctx.sessao.scalar(
        _DISPONIBILIDADE_SOBREPOSTA,
        {
            "profissional_id": profissional_id,
            "dia_semana": entrada.dia_semana,
            "hora_inicio": entrada.hora_inicio,
            "hora_fim": entrada.hora_fim,
            "vigente_de": vigente_de,
            "vigente_ate": entrada.vigente_ate,
        },
    )
    if sobreposta is not None:
        raise ErroAplicacao(
            409, detalhe="A faixa se sobrepõe a outra disponibilidade do profissional."
        )
    faixa = DisponibilidadeModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        profissional_id=profissional_id,
        dia_semana=entrada.dia_semana,
        hora_inicio=entrada.hora_inicio,
        hora_fim=entrada.hora_fim,
        sala_id=entrada.sala_id,
        vigente_de=vigente_de,
        vigente_ate=entrada.vigente_ate,
    )
    ctx.sessao.add(faixa)
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="disponibilidade",
        recurso_id=faixa.id,
        detalhes={"profissional_id": str(profissional_id)},
    )
    return _disponibilidade(faixa)


async def remover_disponibilidade(ctx: Contexto, disponibilidade_id: uuid.UUID) -> None:
    faixa = await ctx.sessao.scalar(
        select(DisponibilidadeModelo)
        .where(DisponibilidadeModelo.id == disponibilidade_id)
        .with_for_update()
    )
    if faixa is None:
        raise ErroAplicacao(404)
    await _profissional_da_disponibilidade(ctx, faixa.profissional_id)
    await ctx.sessao.delete(faixa)
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="disponibilidade",
        recurso_id=disponibilidade_id,
        detalhes={"profissional_id": str(faixa.profissional_id)},
    )


# ---- Agendamentos ----


def _status_validos(status: str | None) -> list[str] | None:
    if status is None:
        return None
    valores = [v.strip() for v in status.split(",") if v.strip()]
    if not valores or any(
        v not in {"agendado", "realizado", "falta", "cancelado"} for v in valores
    ):
        raise erro_campo(
            "status", "Use agendado, realizado, falta ou cancelado (separados por vírgula)."
        )
    return valores


async def listar(
    ctx: Contexto,
    de: datetime,
    ate: datetime,
    *,
    profissional_id: uuid.UUID | None,
    crianca_id: uuid.UUID | None,
    sala_id: uuid.UUID | None,
    status: str | None,
) -> ListaAgendamentos:
    """Agendamentos que começam em ``[de, ate)``, no máximo 31 dias."""
    if ate <= de:
        raise erro_campo("ate", "O fim do período precisa ser depois do início.")
    if ate - de > PERIODO_MAXIMO:
        raise erro_campo("ate", "O período tem no máximo 31 dias.")
    condicoes = ["a.inicio >= :de", "a.inicio < :ate"]
    parametros: dict[str, Any] = {"de": de, "ate": ate}
    filtros = {"profissional_id": profissional_id, "crianca_id": crianca_id, "sala_id": sala_id}
    for campo, valor in filtros.items():
        if valor is not None:
            condicoes.append(f"a.{campo} = :{campo}")
            parametros[campo] = valor
    estados = _status_validos(status)
    if estados is not None:
        condicoes.append("a.status = ANY(:estados)")
        parametros["estados"] = estados
    if ctx.perfil == PROFISSIONAL:
        condicoes.append(VISIVEL_AO_PROFISSIONAL)
        parametros.update(eu=ctx.profissional_id, hoje=ctx.hoje)
    return ListaAgendamentos(dados=await consultar(ctx.sessao, ctx.fuso, condicoes, parametros))


async def obter(ctx: Contexto, agendamento_id: uuid.UUID) -> Agendamento:
    encontrados = await consultar(ctx.sessao, ctx.fuso, ["a.id = :id"], {"id": agendamento_id})
    if not encontrados:
        raise ErroAplicacao(404)
    await _exigir_visivel(ctx, encontrados[0])
    return encontrados[0]


async def criar(ctx: Contexto, entrada: AgendamentoEntrada) -> Agendamento:
    _exigir_propria(ctx, entrada.profissional_id, entrada.crianca_id)
    await _validar_crianca(ctx, entrada.crianca_id)
    # Avaliação inicial de criança fora da equipe: a recepção agenda (docs/07_api.md, 7.15).
    if ctx.perfil == PROFISSIONAL and not await _na_equipe(
        ctx, entrada.crianca_id, entrada.profissional_id
    ):
        raise AcessoNegado("fora_da_equipe", crianca_id=entrada.crianca_id)
    await _validar_profissional(ctx, entrada.profissional_id)
    await _validar_sala(ctx, entrada.sala_id)
    _validar_intervalo(entrada.inicio, entrada.fim)
    await _verificar_livre(
        ctx, entrada.inicio, entrada.fim, entrada.profissional_id, entrada.sala_id
    )
    novo = AgendamentoModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        crianca_id=entrada.crianca_id,
        profissional_id=entrada.profissional_id,
        sala_id=entrada.sala_id,
        inicio=entrada.inicio,
        fim=entrada.fim,
        status="agendado",
        criado_por_usuario_id=ctx.usuario_id,
    )
    await _gravar(ctx, novo)
    await ctx.auditar(recurso_tipo="agendamento", recurso_id=novo.id, crianca_id=novo.crianca_id)
    return await _obter(ctx, novo.id)


async def _para_alterar(ctx: Contexto, agendamento_id: uuid.UUID) -> AgendamentoModelo:
    a = await ctx.sessao.scalar(
        select(AgendamentoModelo).where(AgendamentoModelo.id == agendamento_id).with_for_update()
    )
    if a is None:
        raise ErroAplicacao(404)
    _exigir_propria(ctx, a.profissional_id, a.crianca_id)
    return a


async def remarcar(
    ctx: Contexto, agendamento_id: uuid.UUID, entrada: RemarcacaoEntrada
) -> Agendamento:
    a = await _para_alterar(ctx, agendamento_id)
    enviados = entrada.model_fields_set
    if not enviados:
        raise erro_campo("inicio", "Informe o novo horário, a sala ou o profissional.")
    for campo in ("inicio", "fim", "profissional_id"):
        if campo in enviados and getattr(entrada, campo) is None:
            raise erro_campo(campo, "Campo obrigatório.")
    if a.status != "agendado":
        raise ErroAplicacao(
            409, detalhe="Só agendamentos com status agendado podem ser remarcados."
        )
    profissional_id = entrada.profissional_id or a.profissional_id
    _exigir_propria(ctx, profissional_id, a.crianca_id)
    inicio = entrada.inicio or a.inicio
    fim = entrada.fim or (inicio + (a.fim - a.inicio))
    sala_id = entrada.sala_id if "sala_id" in enviados else a.sala_id
    _validar_intervalo(inicio, fim)
    if profissional_id != a.profissional_id:
        await _validar_profissional(ctx, profissional_id)
    if sala_id != a.sala_id:
        await _validar_sala(ctx, sala_id)
    await _verificar_livre(ctx, inicio, fim, profissional_id, sala_id, ignorar=a.id)
    novos = {"inicio": inicio, "fim": fim, "sala_id": sala_id, "profissional_id": profissional_id}
    alterados = sorted(campo for campo, valor in novos.items() if getattr(a, campo) != valor)
    for campo in alterados:
        setattr(a, campo, novos[campo])
    if alterados:
        await _gravar(ctx, a)
        await ctx.auditar(
            recurso_tipo="agendamento",
            recurso_id=a.id,
            crianca_id=a.crianca_id,
            detalhes={"campos": alterados},
        )
    return await _obter(ctx, a.id)


async def registrar_status(
    ctx: Contexto, agendamento_id: uuid.UUID, entrada: MudancaStatusAgendamento
) -> Agendamento:
    """Presença, falta (justificada ou não) ou cancelamento, só a partir de ``agendado``."""
    a = await _para_alterar(ctx, agendamento_id)
    if a.status != "agendado":
        raise ErroAplicacao(409, detalhe="O status deste agendamento já foi registrado.")
    agora = datetime.now(UTC)
    novo = entrada.status
    justificativa = entrada.justificativa or None
    if novo != "falta" and entrada.falta_justificada is not None:
        raise erro_campo("falta_justificada", "Só se aplica a faltas.")
    if novo in {"realizado", "falta"} and a.inicio > agora:
        raise erro_campo("status", "Presença e falta só podem ser registradas depois do início.")
    if novo == "realizado" and justificativa is not None:
        raise erro_campo("justificativa", "Presença não leva justificativa.")
    if novo == "falta" and entrada.falta_justificada is None:
        raise erro_campo("falta_justificada", "Informe se a falta foi justificada.")
    if (novo == "cancelado" or entrada.falta_justificada) and justificativa is None:
        raise erro_campo("justificativa", "Informe a justificativa.")
    a.status = novo
    a.falta_justificada = entrada.falta_justificada if novo == "falta" else None
    a.justificativa = justificativa
    a.status_alterado_em = agora
    a.status_alterado_por_usuario_id = ctx.usuario_id
    await ctx.sessao.flush()
    detalhes: dict[str, Any] = {"de": "agendado", "para": novo}
    if novo == "falta":
        detalhes["falta_justificada"] = a.falta_justificada
    await ctx.auditar(
        recurso_tipo="agendamento", recurso_id=a.id, crianca_id=a.crianca_id, detalhes=detalhes
    )
    return await _obter(ctx, a.id)


# ---- Séries ----


def dia_da_semana(dia: date) -> int:
    """0 = domingo ... 6 = sábado (``EXTRACT(DOW)`` do PostgreSQL)."""
    return (dia.weekday() + 1) % 7


def expandir_serie(
    *,
    data_inicio: date,
    de: date,
    ate: date,
    dias_semana: Sequence[int],
    intervalo_semanas: int,
    hora_inicio: time,
    duracao_minutos: int,
    fuso: ZoneInfo,
) -> list[tuple[datetime, datetime]]:
    """Ocorrências em ``[de, ate]`` (datas locais). As semanas contam a partir da semana
    (domingo a sábado) de ``data_inicio``; com intervalo 2, uma semana sim, outra não."""
    domingo_inicial = data_inicio - timedelta(days=dia_da_semana(data_inicio))
    duracao = timedelta(minutes=duracao_minutos)
    ocorrencias = []
    dia = max(de, data_inicio)
    while dia <= ate:
        semana = (dia - domingo_inicial).days // 7
        if semana % intervalo_semanas == 0 and dia_da_semana(dia) in dias_semana:
            # Hora local de parede; o fuso dá o deslocamento certo daquele dia.
            inicio = datetime.combine(dia, hora_inicio, tzinfo=fuso)
            ocorrencias.append((inicio, (inicio.astimezone(UTC) + duracao).astimezone(fuso)))
        dia += timedelta(days=1)
    return ocorrencias


def horizonte(referencia: date, data_fim: date | None) -> date:
    """Último dia materializado: 12 semanas a partir de ``referencia``, sem passar do fim."""
    ate = referencia + HORIZONTE_SERIE - timedelta(days=1)
    return ate if data_fim is None else min(ate, data_fim)


async def _materializar(
    sessao: AsyncSession,
    serie: SerieAgendamento,
    ocorrencias: Sequence[tuple[datetime, datetime]],
) -> tuple[int, list[ConflitoSerie]]:
    """Cria as ocorrências livres (sob o bloqueio da agenda) e devolve as em conflito."""
    if not ocorrencias:
        return 0, []
    await bloquear_agenda(sessao, serie.profissional_id, serie.sala_id)
    ocupados = await _ocupados(
        sessao, serie.profissional_id, serie.sala_id, ocorrencias[0][0], ocorrencias[-1][1]
    )
    conflitos: list[ConflitoSerie] = []
    novas = []
    for inicio, fim in ocorrencias:
        encontrados = _conflitos(inicio, fim, serie.profissional_id, serie.sala_id, ocupados)
        if encontrados:
            motivos = dict.fromkeys(c.motivo for c in encontrados)
            conflitos.extend(ConflitoSerie(inicio=inicio, motivo=m) for m in motivos)
            continue
        novas.append(
            AgendamentoModelo(
                id=uuid.uuid4(),
                clinica_id=serie.clinica_id,
                crianca_id=serie.crianca_id,
                profissional_id=serie.profissional_id,
                sala_id=serie.sala_id,
                serie_id=serie.id,
                inicio=inicio,
                fim=fim,
                status="agendado",
                criado_por_usuario_id=serie.criado_por_usuario_id,
            )
        )
    sessao.add_all(novas)
    await sessao.flush()
    return len(novas), conflitos


async def criar_serie(ctx: Contexto, entrada: SerieAgendamentoEntrada) -> SerieAgendamentoCriada:
    await _validar_crianca(ctx, entrada.crianca_id)
    await _validar_profissional(ctx, entrada.profissional_id)
    await _validar_sala(ctx, entrada.sala_id)
    if entrada.data_inicio < ctx.hoje:
        raise erro_campo("data_inicio", "A série começa hoje ou numa data futura.")
    if entrada.data_fim is not None and entrada.data_fim < entrada.data_inicio:
        raise erro_campo("data_fim", "O fim da série não pode ser antes do início.")
    gerada_ate = horizonte(entrada.data_inicio, entrada.data_fim)
    dias = sorted(entrada.dias_semana)
    ocorrencias = expandir_serie(
        data_inicio=entrada.data_inicio,
        de=entrada.data_inicio,
        ate=gerada_ate,
        dias_semana=dias,
        intervalo_semanas=entrada.intervalo_semanas,
        hora_inicio=entrada.hora_inicio,
        duracao_minutos=entrada.duracao_minutos,
        fuso=ctx.fuso,
    )
    if not ocorrencias:
        raise erro_campo("dias_semana", "Nenhum desses dias cai dentro do período da série.")
    serie = SerieAgendamento(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        crianca_id=entrada.crianca_id,
        profissional_id=entrada.profissional_id,
        sala_id=entrada.sala_id,
        intervalo_semanas=entrada.intervalo_semanas,
        dias_semana=dias,
        hora_inicio=entrada.hora_inicio,
        duracao_minutos=entrada.duracao_minutos,
        data_inicio=entrada.data_inicio,
        data_fim=entrada.data_fim,
        gerada_ate=gerada_ate,
        criado_por_usuario_id=ctx.usuario_id,
    )
    ctx.sessao.add(serie)
    await ctx.sessao.flush()
    criadas, conflitos = await _materializar(ctx.sessao, serie, ocorrencias)
    await ctx.auditar(
        recurso_tipo="serie_agendamento",
        recurso_id=serie.id,
        crianca_id=serie.crianca_id,
        detalhes={"ocorrencias_criadas": criadas, "conflitos": len(conflitos)},
    )
    return SerieAgendamentoCriada(
        id=serie.id,
        gerada_ate=gerada_ate,
        ocorrencias_criadas=criadas,
        conflitos=[
            c.model_copy(update={"inicio": c.inicio.astimezone(ctx.fuso)}) for c in conflitos
        ],
    )


async def encerrar_serie(
    ctx: Contexto, serie_id: uuid.UUID, entrada: EncerrarSerieEntrada
) -> SerieEncerrada:
    """Cancela as ocorrências ainda ``agendado`` a partir de ``a_partir_de`` (e nunca as que
    já começaram); as realizadas, faltas e passadas ficam como estão."""
    serie = await ctx.sessao.scalar(
        select(SerieAgendamento).where(SerieAgendamento.id == serie_id).with_for_update()
    )
    if serie is None:
        raise ErroAplicacao(404)
    if serie.encerrada_em is not None:
        raise ErroAplicacao(409, detalhe="A série já foi encerrada.")
    agora = datetime.now(UTC)
    corte = max(datetime.combine(entrada.a_partir_de, time(0), tzinfo=ctx.fuso), agora)
    canceladas = await ctx.sessao.scalars(
        update(AgendamentoModelo)
        .where(
            AgendamentoModelo.serie_id == serie.id,
            AgendamentoModelo.status == "agendado",
            AgendamentoModelo.inicio >= corte,
        )
        .values(
            status="cancelado",
            justificativa=entrada.justificativa,
            status_alterado_em=agora,
            status_alterado_por_usuario_id=ctx.usuario_id,
        )
        .returning(AgendamentoModelo.id)
        .execution_options(synchronize_session=False)
    )
    quantidade = len(list(canceladas))
    ultimo_dia = entrada.a_partir_de - timedelta(days=1)
    if serie.data_fim is not None:
        ultimo_dia = min(ultimo_dia, serie.data_fim)
    serie.data_fim = max(serie.data_inicio, ultimo_dia)
    serie.encerrada_em = agora
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="serie_agendamento",
        recurso_id=serie.id,
        crianca_id=serie.crianca_id,
        detalhes={"ocorrencias_canceladas": quantidade},
    )
    return SerieEncerrada(ocorrencias_canceladas=quantidade)


async def estender_series(sessao: AsyncSession, hoje: date, fuso: ZoneInfo) -> int:
    """Avança o horizonte das séries ativas da clínica da sessão até ``hoje`` + 12 semanas.

    Idempotente (o índice único ``(clinica_id, serie_id, inicio)`` e ``gerada_ate`` evitam
    duplicar); ocorrências em conflito são puladas. Devolve quantas ocorrências criou.
    """
    series = await sessao.scalars(
        select(SerieAgendamento)
        .where(SerieAgendamento.encerrada_em.is_(None))
        .order_by(SerieAgendamento.id)
        .with_for_update(skip_locked=True)
    )
    criadas = 0
    for serie in list(series):
        ate = horizonte(hoje, serie.data_fim)
        de = (serie.gerada_ate or serie.data_inicio - timedelta(days=1)) + timedelta(days=1)
        if de > ate:
            continue
        ocorrencias = expandir_serie(
            data_inicio=serie.data_inicio,
            de=de,
            ate=ate,
            dias_semana=serie.dias_semana,
            intervalo_semanas=serie.intervalo_semanas,
            hora_inicio=serie.hora_inicio,
            duracao_minutos=serie.duracao_minutos,
            fuso=fuso,
        )
        novas, _conflitos_pulados = await _materializar(sessao, serie, ocorrencias)
        criadas += novas
        serie.gerada_ate = ate
    await sessao.flush()
    return criadas


TAREFA_ESTENDER_SERIES: Final = "agenda.estender_series"
_CLINICAS_ATIVAS = text("SELECT id, fuso_horario FROM clinicas WHERE status = 'ativa' ORDER BY id")


async def estender_series_das_clinicas(engines: Engines) -> int:
    """Tarefa diária do worker: :func:`estender_series` em cada clínica ativa, uma transação
    por clínica (a lista vem do papel da plataforma; os dados, do papel da API sob RLS)."""
    async with sessao_global(engines.plataforma) as sessao:
        clinicas = (await sessao.execute(_CLINICAS_ATIVAS)).all()
    criadas = 0
    for clinica_id, fuso_horario in clinicas:
        fuso = ZoneInfo(fuso_horario)
        async with sessao_clinica(engines.app, clinica_id) as sessao:
            criadas += await estender_series(sessao, datetime.now(fuso).date(), fuso)
    return criadas


# ---- Interface para o módulo sessoes ----


async def marcar_realizado_pela_sessao(ctx: Contexto, agendamento_id: uuid.UUID) -> None:
    """Sessão registrada para um atendimento já começado e ainda ``agendado``: a presença é
    registrada junto (``docs/07_api.md``, seção 7.8), com o próprio evento de auditoria."""
    a = await ctx.sessao.get(AgendamentoModelo, agendamento_id, with_for_update=True)
    if a is None or a.status != "agendado":  # pragma: no cover - o chamador já conferiu
        return
    a.status = "realizado"
    a.status_alterado_em = datetime.now(UTC)
    a.status_alterado_por_usuario_id = ctx.usuario_id
    await ctx.sessao.flush()
    await ctx.auditar(
        "agendamento.status",
        recurso_tipo="agendamento",
        recurso_id=a.id,
        crianca_id=a.crianca_id,
        detalhes={"de": "agendado", "para": "realizado", "origem": "sessao"},
    )
