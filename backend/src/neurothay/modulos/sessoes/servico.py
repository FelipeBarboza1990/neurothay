"""Sessões, medidas, observações dos profissionais e o painel de evolução.

* **Registro** (``POST /sessoes``, com ``Idempotency-Key``): só para um atendimento do próprio
  profissional, de criança da sua equipe, já começado e com status ``agendado`` ou
  ``realizado`` (falta e cancelamento não têm sessão: a presença fica no agendamento). Uma
  sessão por agendamento (``UNIQUE`` no banco). Um atendimento ainda ``agendado`` passa a
  ``realizado``. As medidas só valem para objetivos ``em_andamento`` ou ``reavaliar`` do plano
  vigente, uma por objetivo, conferidas contra o ``tipo_medida`` (o gatilho
  ``validar_medida_sessao`` é a segunda barreira). A observação é cifrada (seção 6.10).
* **Autor:** editar, finalizar e invalidar são do profissional que registrou. Editar sessão
  finalizada exige ``motivo_alteracao`` (vai para a auditoria; o gatilho de histórico guarda o
  antes e o depois). Invalidar (só finalizada) tira a sessão da evolução sem apagar.
* **Evolução:** dados lidos aqui e calculados em :mod:`neurothay.modulos.sessoes.evolucao`.

Agendamentos, profissionais e equipe são lidos por SQL próprio deste módulo; a única escrita
em outro módulo (presença do agendamento) passa por ``agenda.servico``.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from fastapi import Request
from sqlalchemy import bindparam, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from neurothay.modulos.agenda import servico as agenda
from neurothay.modulos.plano import servico as plano
from neurothay.modulos.sessoes import evolucao
from neurothay.modulos.sessoes.esquemas import (
    AutorObservacao,
    Medida,
    MedidaEntrada,
    MotivoEntrada,
    Observacao,
    ObservacaoEntrada,
    PaginaObservacoes,
    PaginaSessoes,
    Periodo,
    Sessao,
    SessaoAtualizacao,
    SessaoEntrada,
)
from neurothay.modulos.sessoes.esquemas import (
    Evolucao as Evolucao,  # reexportado: o relatório guarda os dados no mesmo formato
)
from neurothay.modulos.sessoes.modelos import ObservacaoProfissional, SessaoObjetivo
from neurothay.modulos.sessoes.modelos import Sessao as SessaoModelo
from neurothay.nucleo.autorizacao import AcessoNegado, Contexto
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.erros import ErroAplicacao, erro_campo
from neurothay.nucleo.paginacao import Cursores, Paginacao

_OBSERVACOES_SESSAO: Final = {"tabela": "sessoes", "coluna": "observacoes_cifrado"}
_TEXTO_OBSERVACAO: Final = {"tabela": "observacoes_profissionais", "coluna": "texto_cifrado"}
PERIODO_EVOLUCAO_MAXIMO: Final = timedelta(days=3 * 366)
_CENTESIMO = Decimal("0.01")

_NA_EQUIPE = text("""
SELECT 1 FROM equipe_crianca
 WHERE crianca_id = :crianca_id AND profissional_id = :profissional_id
   AND inicio <= :hoje AND (fim IS NULL OR fim >= :hoje)
""")
_EQUIPE_DA_SESSAO = """EXISTS (
    SELECT 1 FROM equipe_crianca e
     WHERE e.crianca_id = s.crianca_id AND e.profissional_id = :eu
       AND e.inicio <= :hoje AND (e.fim IS NULL OR e.fim >= :hoje))"""


def crianca_da_sessao(_parametros: Any) -> Any:
    return text("SELECT crianca_id FROM sessoes WHERE id = :id")


def crianca_da_observacao(_parametros: Any) -> Any:
    return text("SELECT crianca_id FROM observacoes_profissionais WHERE id = :id")


def inicio_do_dia(dia: date, ctx: Contexto) -> datetime:
    return datetime.combine(dia, time(0), tzinfo=ctx.fuso)


def _etag(*instantes: datetime) -> str:
    return plano.etag(max(instantes))


async def _exigir_equipe(ctx: Contexto, crianca_id: uuid.UUID) -> None:
    na_equipe = ctx.profissional_id is not None and await ctx.sessao.scalar(
        _NA_EQUIPE,
        {"crianca_id": crianca_id, "profissional_id": ctx.profissional_id, "hoje": ctx.hoje},
    )
    if not na_equipe:
        raise AcessoNegado("fora_da_equipe", crianca_id=crianca_id)


def _exigir_autor(ctx: Contexto, profissional_id: uuid.UUID, crianca_id: uuid.UUID) -> None:
    if profissional_id != ctx.profissional_id:
        raise AcessoNegado(
            detalhe="Só o profissional que fez o registro pode alterá-lo.", crianca_id=crianca_id
        )


# ---- Montagem das respostas ----

_SESSOES = """
SELECT s.id, s.agendamento_id, s.crianca_id, s.profissional_id, p.nome AS profissional_nome,
       p.profissao, s.realizada_em, s.atividades, s.observacoes_cifrado, s.status,
       s.finalizada_em, s.motivo_invalidacao, s.atualizado_em, s.clinica_id
  FROM sessoes s JOIN profissionais p ON p.id = s.profissional_id
"""
_MEDIDAS = text("""
SELECT so.sessao_id, so.objetivo_id, so.valor, so.acertos, so.tentativas, so.observacao,
       so.atualizado_em, o.descricao AS objetivo_descricao, o.tipo_medida, o.ordem
  FROM sessao_objetivos so JOIN objetivos o ON o.id = so.objetivo_id
 WHERE so.sessao_id IN :ids
 ORDER BY o.ordem, o.descricao, so.objetivo_id
""").bindparams(bindparam("ids", expanding=True))


async def _montar(
    ctx: Contexto, linhas: Sequence[Any], cifra: CifraCampos | None
) -> tuple[list[Sessao], dict[uuid.UUID, str]]:
    """Sessões (observação decifrada só com ``cifra``) e o ETag de cada uma."""
    medidas: dict[uuid.UUID, list[Medida]] = {linha.id: [] for linha in linhas}
    versoes: dict[uuid.UUID, list[datetime]] = {linha.id: [linha.atualizado_em] for linha in linhas}
    if linhas:
        for m in await ctx.sessao.execute(_MEDIDAS, {"ids": list(medidas)}):
            medidas[m.sessao_id].append(
                Medida(
                    objetivo_id=m.objetivo_id,
                    valor=float(m.valor),
                    acertos=m.acertos,
                    tentativas=m.tentativas,
                    observacao=m.observacao,
                    objetivo_descricao=m.objetivo_descricao,
                    tipo_medida=m.tipo_medida,
                )
            )
            versoes[m.sessao_id].append(m.atualizado_em)
    sessoes = [
        Sessao(
            id=linha.id,
            agendamento_id=linha.agendamento_id,
            crianca_id=linha.crianca_id,
            profissional_id=linha.profissional_id,
            profissional_nome=linha.profissional_nome,
            profissao=linha.profissao,
            realizada_em=linha.realizada_em.astimezone(ctx.fuso),
            atividades=list(linha.atividades),
            medidas=medidas[linha.id],
            observacoes=(
                None
                if cifra is None or linha.observacoes_cifrado is None
                else cifra.decifrar(
                    linha.clinica_id,
                    linha.observacoes_cifrado,
                    registro_id=linha.id,
                    **_OBSERVACOES_SESSAO,
                )
            ),
            status=linha.status,
            finalizada_em=linha.finalizada_em,
            motivo_invalidacao=linha.motivo_invalidacao,
        )
        for linha in linhas
    ]
    return sessoes, {i: _etag(*v) for i, v in versoes.items()}


async def _uma(ctx: Contexto, sessao_id: uuid.UUID, cifra: CifraCampos) -> tuple[Sessao, str]:
    linhas = (
        await ctx.sessao.execute(text(_SESSOES + " WHERE s.id = :id"), {"id": sessao_id})
    ).all()
    if not linhas:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    [sessao], versoes = await _montar(ctx, linhas, cifra)
    return sessao, versoes[sessao_id]


# ---- Medidas ----


def _valor_medida(i: int, m: MedidaEntrada, o: plano.ObjetivoMedida) -> Decimal:
    campo = f"medidas[{i}]"
    if (m.acertos is None) != (m.tentativas is None):
        raise erro_campo(f"{campo}.tentativas", "Informe acertos e tentativas juntos.")
    if m.tentativas is not None:
        assert m.acertos is not None  # noqa: S101
        if o.tipo_medida != "percentual":
            raise erro_campo(
                f"{campo}.acertos", "Acertos e tentativas só para objetivo percentual."
            )
        if m.acertos > m.tentativas:
            raise erro_campo(f"{campo}.acertos", "Os acertos não podem passar das tentativas.")
        return (Decimal(m.acertos * 100) / m.tentativas).quantize(_CENTESIMO, ROUND_HALF_UP)
    if m.valor is None:
        raise erro_campo(f"{campo}.valor", "Informe o valor da medida.")
    valor = m.valor
    if o.tipo_medida == "escala":
        assert o.escala_min is not None  # noqa: S101 - CHECK do banco
        assert o.escala_max is not None  # noqa: S101
        if valor != valor.to_integral_value() or not o.escala_min <= valor <= o.escala_max:
            raise erro_campo(
                f"{campo}.valor",
                f"Use um nível inteiro de {o.escala_min} a {o.escala_max} da escala do objetivo.",
            )
    elif o.tipo_medida == "percentual":
        if valor > 100:
            raise erro_campo(f"{campo}.valor", "Percentual vai de 0 a 100.")
    elif valor != valor.to_integral_value():
        raise erro_campo(f"{campo}.valor", "Frequência é um número inteiro de vezes.")
    return valor


@dataclass(frozen=True)
class _MedidaValida:
    objetivo_id: uuid.UUID
    valor: Decimal
    acertos: int | None
    tentativas: int | None
    observacao: str | None


async def _validar_medidas(
    ctx: Contexto,
    crianca_id: uuid.UUID,
    medidas: Sequence[MedidaEntrada],
    manter: Sequence[uuid.UUID] = (),
) -> list[_MedidaValida]:
    objetivos = await plano.objetivos_para_medida(ctx.sessao, crianca_id, manter)
    vistos: set[uuid.UUID] = set()
    validas = []
    for i, m in enumerate(medidas):
        o = objetivos.get(m.objetivo_id)
        if o is None or not o.mensuravel:
            raise erro_campo(
                f"medidas[{i}].objetivo_id",
                "Objetivo fora do plano vigente ou que não está em andamento.",
            )
        if m.objetivo_id in vistos:
            raise erro_campo(f"medidas[{i}].objetivo_id", "Uma medida por objetivo.")
        vistos.add(m.objetivo_id)
        validas.append(
            _MedidaValida(
                objetivo_id=m.objetivo_id,
                valor=_valor_medida(i, m, o),
                acertos=m.acertos,
                tentativas=m.tentativas,
                observacao=m.observacao or None,
            )
        )
    return validas


async def _gravar_medidas(ctx: Contexto) -> None:
    """Flush; uma recusa do gatilho ``validar_medida_sessao`` vira 422."""
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != "23514":  # pragma: no cover
            raise
        raise erro_campo("medidas", "Medida incompatível com o objetivo.") from exc


async def _trocar_medidas(ctx: Contexto, s: SessaoModelo, medidas: Sequence[_MedidaValida]) -> None:
    existentes = {
        m.objetivo_id: m
        for m in await ctx.sessao.scalars(
            select(SessaoObjetivo).where(SessaoObjetivo.sessao_id == s.id)
        )
    }
    novas = {m.objetivo_id for m in medidas}
    for objetivo_id, antiga in existentes.items():
        if objetivo_id not in novas:
            await ctx.sessao.delete(antiga)
    for m in medidas:
        alvo = existentes.get(m.objetivo_id)
        if alvo is None:
            alvo = SessaoObjetivo(
                id=uuid.uuid4(),
                clinica_id=ctx.clinica,
                sessao_id=s.id,
                crianca_id=s.crianca_id,
                objetivo_id=m.objetivo_id,
            )
            ctx.sessao.add(alvo)
        alvo.valor = m.valor
        alvo.acertos = m.acertos
        alvo.tentativas = m.tentativas
        alvo.observacao = m.observacao
    await _gravar_medidas(ctx)


def _cifrar_observacoes(
    cifra: CifraCampos, ctx: Contexto, sessao_id: uuid.UUID, texto: str | None
) -> bytes | None:
    if not texto:
        return None
    return cifra.cifrar(ctx.clinica, texto, registro_id=sessao_id, **_OBSERVACOES_SESSAO)


# ---- Sessões ----

_AGENDAMENTO = text("""
SELECT id, crianca_id, profissional_id, inicio, status FROM agendamentos
 WHERE id = :id FOR UPDATE
""")


async def registrar(ctx: Contexto, entrada: SessaoEntrada, cifra: CifraCampos) -> Sessao:
    a = (await ctx.sessao.execute(_AGENDAMENTO, {"id": entrada.agendamento_id})).one_or_none()
    if a is None:
        raise erro_campo("agendamento_id", "Agendamento não encontrado.")
    await _exigir_equipe(ctx, a.crianca_id)
    if a.profissional_id != ctx.profissional_id:
        raise AcessoNegado(
            detalhe="Só o profissional do atendimento registra a sessão.", crianca_id=a.crianca_id
        )
    existente = await ctx.sessao.scalar(
        select(SessaoModelo.id).where(SessaoModelo.agendamento_id == a.id)
    )
    if existente is not None:
        raise ErroAplicacao(409, detalhe="Este atendimento já tem sessão registrada.")
    if a.status not in {"agendado", "realizado"}:
        raise ErroAplicacao(
            409, detalhe="Atendimento com falta ou cancelado não tem registro de sessão."
        )
    agora = datetime.now(UTC)
    if a.inicio > agora:
        raise ErroAplicacao(409, detalhe="A sessão só pode ser registrada depois do início.")
    medidas = await _validar_medidas(ctx, a.crianca_id, entrada.medidas)
    sessao_id = uuid.uuid4()
    nova = SessaoModelo(
        id=sessao_id,
        clinica_id=ctx.clinica,
        agendamento_id=a.id,
        crianca_id=a.crianca_id,
        profissional_id=a.profissional_id,
        realizada_em=a.inicio,
        atividades=list(entrada.atividades),
        observacoes_cifrado=_cifrar_observacoes(cifra, ctx, sessao_id, entrada.observacoes),
        status="finalizada" if entrada.finalizar else "rascunho",
        finalizada_em=agora if entrada.finalizar else None,
        criado_por_usuario_id=ctx.usuario_id,
    )
    ctx.sessao.add(nova)
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except IntegrityError as exc:  # corrida: outra requisição registrou o mesmo atendimento
        raise ErroAplicacao(409, detalhe="Este atendimento já tem sessão registrada.") from exc
    await _trocar_medidas(ctx, nova, medidas)
    if a.status == "agendado":
        await agenda.marcar_realizado_pela_sessao(ctx, a.id)
    await ctx.auditar(
        recurso_tipo="sessao",
        recurso_id=sessao_id,
        crianca_id=a.crianca_id,
        detalhes={"status": nova.status, "medidas": len(medidas)},
    )
    sessao, _ = await _uma(ctx, sessao_id, cifra)
    return sessao


async def listar(
    ctx: Contexto,
    cursores: Cursores,
    *,
    crianca_id: uuid.UUID | None,
    profissional_id: uuid.UUID | None,
    status: str | None,
    de: date | None,
    ate: date | None,
    limite: int,
    cursor: str | None,
) -> PaginaSessoes:
    if ctx.profissional_id is None:
        raise AcessoNegado()
    if crianca_id is not None:
        await _exigir_equipe(ctx, crianca_id)
    condicoes = [_EQUIPE_DA_SESSAO]
    parametros: dict[str, Any] = {"eu": ctx.profissional_id, "hoje": ctx.hoje, "limite": limite + 1}
    filtros = {"crianca_id": crianca_id, "profissional_id": profissional_id, "status": status}
    for campo, valor in filtros.items():
        if valor is not None:
            condicoes.append(f"s.{campo} = :{campo}")
            parametros[campo] = valor
    if de is not None:
        condicoes.append("s.realizada_em >= :de")
        parametros["de"] = inicio_do_dia(de, ctx)
    if ate is not None:
        condicoes.append("s.realizada_em < :ate")
        parametros["ate"] = inicio_do_dia(ate + timedelta(days=1), ctx)
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        condicoes.append("(s.realizada_em, s.id) < (:ordem, :ultimo)")
        parametros.update(ordem=ordem, ultimo=ultimo)
    sql = (
        _SESSOES
        + " WHERE "
        + " AND ".join(condicoes)
        + " ORDER BY s.realizada_em DESC, s.id DESC LIMIT :limite"
    )
    linhas = (await ctx.sessao.execute(text(sql), parametros)).all()
    proximo = None
    if len(linhas) > limite:
        linhas = linhas[:limite]
        proximo = cursores.codificar(linhas[-1].realizada_em, linhas[-1].id)
    sessoes, _ = await _montar(ctx, linhas, None)
    await ctx.auditar(recurso_tipo="sessao", crianca_id=crianca_id)
    return PaginaSessoes(dados=sessoes, paginacao=Paginacao(proximo_cursor=proximo))


async def obter(ctx: Contexto, sessao_id: uuid.UUID, cifra: CifraCampos) -> tuple[Sessao, str]:
    sessao, versao = await _uma(ctx, sessao_id, cifra)
    await ctx.auditar(recurso_tipo="sessao", recurso_id=sessao_id, crianca_id=sessao.crianca_id)
    return sessao, versao


async def _para_alterar(ctx: Contexto, sessao_id: uuid.UUID) -> SessaoModelo:
    s = await ctx.sessao.scalar(
        select(SessaoModelo).where(SessaoModelo.id == sessao_id).with_for_update()
    )
    if s is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    _exigir_autor(ctx, s.profissional_id, s.crianca_id)
    if s.status == "invalidada":
        raise ErroAplicacao(409, detalhe="Sessão invalidada não muda.")
    return s


async def atualizar(
    ctx: Contexto,
    sessao_id: uuid.UUID,
    entrada: SessaoAtualizacao,
    request: Request,
    cifra: CifraCampos,
) -> tuple[Sessao, str]:
    s = await _para_alterar(ctx, sessao_id)
    _, versao = await _uma(ctx, sessao_id, cifra)
    plano.conferir_if_match(request, versao)
    enviados = entrada.model_fields_set - {"motivo_alteracao"}
    for campo in ("atividades", "medidas"):
        if campo in enviados and getattr(entrada, campo) is None:
            raise erro_campo(campo, "Campo obrigatório.")
    if s.status == "finalizada" and enviados and entrada.motivo_alteracao is None:
        raise erro_campo("motivo_alteracao", "Informe o motivo para alterar sessão finalizada.")
    if "medidas" in enviados:
        assert entrada.medidas is not None  # noqa: S101
        manter = list(
            await ctx.sessao.scalars(
                select(SessaoObjetivo.objetivo_id).where(SessaoObjetivo.sessao_id == s.id)
            )
        )
        medidas = await _validar_medidas(ctx, s.crianca_id, entrada.medidas, manter)
        await _trocar_medidas(ctx, s, medidas)
    if "atividades" in enviados:
        assert entrada.atividades is not None  # noqa: S101
        s.atividades = list(entrada.atividades)
    if "observacoes" in enviados:
        s.observacoes_cifrado = _cifrar_observacoes(cifra, ctx, s.id, entrada.observacoes)
    if enviados:
        await ctx.sessao.execute(
            text("UPDATE sessoes SET atualizado_em = now() WHERE id = :id"), {"id": s.id}
        )
        await ctx.sessao.flush()
        detalhes: dict[str, Any] = {"campos": sorted(enviados), "status": s.status}
        if entrada.motivo_alteracao is not None:
            detalhes["motivo_alteracao"] = entrada.motivo_alteracao
        await ctx.auditar(
            recurso_tipo="sessao", recurso_id=s.id, crianca_id=s.crianca_id, detalhes=detalhes
        )
    ctx.sessao.expire(s)
    return await _uma(ctx, sessao_id, cifra)


async def finalizar(ctx: Contexto, sessao_id: uuid.UUID, cifra: CifraCampos) -> Sessao:
    s = await _para_alterar(ctx, sessao_id)
    if s.status != "rascunho":
        raise ErroAplicacao(409, detalhe="A sessão já está finalizada.")
    s.status = "finalizada"
    s.finalizada_em = datetime.now(UTC)
    await ctx.sessao.flush()
    await ctx.auditar(recurso_tipo="sessao", recurso_id=s.id, crianca_id=s.crianca_id)
    sessao, _ = await _uma(ctx, sessao_id, cifra)
    return sessao


async def invalidar(
    ctx: Contexto, sessao_id: uuid.UUID, entrada: MotivoEntrada, cifra: CifraCampos
) -> Sessao:
    s = await _para_alterar(ctx, sessao_id)
    if s.status != "finalizada":
        raise ErroAplicacao(
            409, detalhe="Só sessão finalizada é invalidada; corrija o rascunho pela edição."
        )
    s.status = "invalidada"
    s.invalidada_em = datetime.now(UTC)
    s.motivo_invalidacao = entrada.motivo
    await ctx.sessao.flush()
    await ctx.auditar(recurso_tipo="sessao", recurso_id=s.id, crianca_id=s.crianca_id)
    sessao, _ = await _uma(ctx, sessao_id, cifra)
    return sessao


# ---- Observações dos profissionais ----

_OBSERVACOES = """
SELECT o.id, o.clinica_id, o.crianca_id, o.profissional_id, p.nome, p.profissao,
       o.texto_cifrado, o.data_referencia, o.criado_em, o.invalidada_em
  FROM observacoes_profissionais o JOIN profissionais p ON p.id = o.profissional_id
"""


def _observacao(linha: Any, cifra: CifraCampos) -> Observacao:
    return Observacao(
        id=linha.id,
        crianca_id=linha.crianca_id,
        autor=AutorObservacao(
            nome=linha.nome,
            tipo="profissional",
            profissao=linha.profissao,
            profissional_id=linha.profissional_id,
        ),
        texto=cifra.decifrar(
            linha.clinica_id, linha.texto_cifrado, registro_id=linha.id, **_TEXTO_OBSERVACAO
        ),
        data_referencia=linha.data_referencia,
        criado_em=linha.criado_em,
        invalidada_em=linha.invalidada_em,
    )


async def _uma_observacao(
    ctx: Contexto, observacao_id: uuid.UUID, cifra: CifraCampos
) -> Observacao:
    linha = (
        await ctx.sessao.execute(text(_OBSERVACOES + " WHERE o.id = :id"), {"id": observacao_id})
    ).one()
    return _observacao(linha, cifra)


async def listar_observacoes(
    ctx: Contexto,
    crianca_id: uuid.UUID,
    cifra: CifraCampos,
    cursores: Cursores,
    *,
    de: date | None,
    ate: date | None,
    limite: int,
    cursor: str | None,
) -> PaginaObservacoes:
    condicoes = ["o.crianca_id = :crianca_id"]
    parametros: dict[str, Any] = {"crianca_id": crianca_id, "limite": limite + 1}
    if de is not None:
        condicoes.append("o.data_referencia >= :de")
        parametros["de"] = de
    if ate is not None:
        condicoes.append("o.data_referencia <= :ate")
        parametros["ate"] = ate
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        condicoes.append("(o.criado_em, o.id) < (:ordem, :ultimo)")
        parametros.update(ordem=ordem, ultimo=ultimo)
    sql = (
        _OBSERVACOES
        + " WHERE "
        + " AND ".join(condicoes)
        + " ORDER BY o.criado_em DESC, o.id DESC LIMIT :limite"
    )
    linhas = (await ctx.sessao.execute(text(sql), parametros)).all()
    proximo = None
    if len(linhas) > limite:
        linhas = linhas[:limite]
        proximo = cursores.codificar(linhas[-1].criado_em, linhas[-1].id)
    await ctx.auditar(recurso_tipo="observacao_profissional", crianca_id=crianca_id)
    return PaginaObservacoes(
        dados=[_observacao(linha, cifra) for linha in linhas],
        paginacao=Paginacao(proximo_cursor=proximo),
    )


async def criar_observacao(
    ctx: Contexto, crianca_id: uuid.UUID, entrada: ObservacaoEntrada, cifra: CifraCampos
) -> Observacao:
    assert ctx.profissional_id is not None  # noqa: S101 - escopo EQUIPE garante
    data_referencia = entrada.data_referencia or ctx.hoje
    if data_referencia > ctx.hoje:
        raise erro_campo("data_referencia", "A data não pode estar no futuro.")
    nova_id = uuid.uuid4()
    ctx.sessao.add(
        ObservacaoProfissional(
            id=nova_id,
            clinica_id=ctx.clinica,
            crianca_id=crianca_id,
            profissional_id=ctx.profissional_id,
            data_referencia=data_referencia,
            texto_cifrado=cifra.cifrar(
                ctx.clinica, entrada.texto, registro_id=nova_id, **_TEXTO_OBSERVACAO
            ),
        )
    )
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="observacao_profissional", recurso_id=nova_id, crianca_id=crianca_id
    )
    return await _uma_observacao(ctx, nova_id, cifra)


async def invalidar_observacao(
    ctx: Contexto, observacao_id: uuid.UUID, entrada: MotivoEntrada, cifra: CifraCampos
) -> Observacao:
    alvo = await ctx.sessao.scalar(
        select(ObservacaoProfissional)
        .where(ObservacaoProfissional.id == observacao_id)
        .with_for_update()
    )
    if alvo is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    _exigir_autor(ctx, alvo.profissional_id, alvo.crianca_id)
    if alvo.invalidada_em is not None:
        raise ErroAplicacao(409, detalhe="A observação já foi invalidada.")
    alvo.invalidada_em = datetime.now(UTC)
    alvo.motivo_invalidacao = entrada.motivo
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="observacao_profissional", recurso_id=alvo.id, crianca_id=alvo.crianca_id
    )
    return await _uma_observacao(ctx, observacao_id, cifra)


# ---- Evolução ----

_MEDIDAS_PERIODO = text("""
SELECT so.objetivo_id, so.sessao_id, s.realizada_em, so.valor
  FROM sessao_objetivos so JOIN sessoes s ON s.id = so.sessao_id
 WHERE s.crianca_id = :crianca_id AND s.status = 'finalizada'
   AND s.realizada_em >= :de AND s.realizada_em < :ate
""")
_FREQUENCIA = text("""
SELECT status, count(*) AS total FROM agendamentos
 WHERE crianca_id = :crianca_id AND inicio >= :de AND inicio < :ate
 GROUP BY status
""")


def _validar_periodo(de: date, ate: date, campo_ate: str) -> None:
    if ate < de:
        raise erro_campo(campo_ate, "O fim do período precisa ser igual ou depois do início.")
    if ate - de > PERIODO_EVOLUCAO_MAXIMO:
        raise erro_campo(campo_ate, "O período pode ter no máximo 3 anos.")


async def _medidas(
    ctx: Contexto, crianca_id: uuid.UUID, de: date, ate: date
) -> list[evolucao.Medida]:
    linhas = await ctx.sessao.execute(
        _MEDIDAS_PERIODO,
        {
            "crianca_id": crianca_id,
            "de": inicio_do_dia(de, ctx),
            "ate": inicio_do_dia(ate + timedelta(days=1), ctx),
        },
    )
    return [
        evolucao.Medida(
            objetivo_id=linha.objetivo_id,
            sessao_id=linha.sessao_id,
            data=linha.realizada_em.astimezone(ctx.fuso).date(),
            valor=float(linha.valor),
        )
        for linha in linhas
    ]


async def obter_evolucao(
    ctx: Contexto,
    crianca_id: uuid.UUID,
    *,
    de: date,
    ate: date,
    comparar_de: date | None,
    comparar_ate: date | None,
    area_id: uuid.UUID | None,
    somente_visiveis: bool = False,
    auditar: bool = True,
) -> Evolucao:
    """Painel de evolução. ``somente_visiveis`` (portal dos responsáveis): só os objetivos cuja
    versão publicada mais recente está com ``visivel_responsaveis``, com todas as versões
    deles; os demais não entram em nenhuma série, média, habilidade nem contagem.
    ``auditar=False``: quem chama audita a própria ação (montagem do relatório)."""
    _validar_periodo(de, ate, "ate")
    if (comparar_de is None) != (comparar_ate is None):
        raise erro_campo("comparar_ate", "Informe o início e o fim do período de comparação.")
    comparacao = None
    if comparar_de is not None and comparar_ate is not None:
        _validar_periodo(comparar_de, comparar_ate, "comparar_ate")
        comparacao = Periodo(de=comparar_de, ate=comparar_ate)
    publicadas = await plano.objetivos_da_crianca(ctx.sessao, crianca_id)
    if somente_visiveis:
        mais_recente: dict[uuid.UUID, plano.ObjetivoVersao] = {}
        for v in publicadas:  # em ordem de versão do plano: a última fica
            mais_recente[v.objetivo_base_id] = v
        liberados = {b for b, v in mais_recente.items() if v.visivel_responsaveis}
        publicadas = [v for v in publicadas if v.objetivo_base_id in liberados]
    versoes = [
        evolucao.VersaoObjetivo(
            id=v.id,
            objetivo_base_id=v.objetivo_base_id,
            plano_versao=v.plano_versao,
            plano_vigente=v.plano_status == "vigente",
            area_id=v.area_id,
            area=v.area,
            descricao=v.descricao,
            tipo_medida=v.tipo_medida,
            escala_min=v.escala_min,
            escala_max=v.escala_max,
            meta_valor=v.meta_valor,
            status=v.status,
            ordem=v.ordem,
            habilidades=v.habilidades,
        )
        for v in publicadas
    ]
    contagem = {
        linha.status: linha.total
        for linha in await ctx.sessao.execute(
            _FREQUENCIA,
            {
                "crianca_id": crianca_id,
                "de": inicio_do_dia(de, ctx),
                "ate": inicio_do_dia(ate + timedelta(days=1), ctx),
            },
        )
    }
    calculado = evolucao.calcular(
        versoes,
        await _medidas(ctx, crianca_id, de, ate),
        None
        if comparacao is None
        else await _medidas(ctx, crianca_id, comparacao.de, comparacao.ate),
        evolucao.Frequencia(
            realizadas=contagem.get("realizado", 0),
            faltas=contagem.get("falta", 0),
            canceladas=contagem.get("cancelado", 0),
            agendadas=contagem.get("agendado", 0),
        ),
        area_id,
    )
    if auditar:
        await ctx.auditar(
            recurso_tipo="crianca",
            recurso_id=crianca_id,
            crianca_id=crianca_id,
            detalhes={"comparacao": comparacao is not None},
        )
    return Evolucao.model_validate(
        {"periodo": Periodo(de=de, ate=ate), "comparacao": comparacao, **calculado}
    )
