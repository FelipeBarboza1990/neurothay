"""Plano terapêutico versionado (``docs/06_banco_de_dados.md``, seção 6.6).

* Revisar é criar um **rascunho** (vazio ou cópia do vigente, com os mesmos
  ``objetivo_base_id``), editar e **publicar**: o vigente anterior passa a ``substituido``
  com ``vigente_ate`` na véspera, e o rascunho vira ``vigente`` com quem revisou.
* O que pode mudar em cada estado é regra do banco (gatilho
  ``impedir_alteracao_plano_fechado``): o serviço grava e traduz a recusa do gatilho em 409
  ``plano_nao_editavel``. A única regra repetida aqui é a das habilidades do objetivo
  (``objetivo_habilidades`` não tem o gatilho).
* Toda alteração no plano ou em um item dele "toca" ``planos_terapeuticos.atualizado_em``:
  esse instante é o ``ETag`` do plano inteiro.
* :func:`objetivos_para_medida` e :func:`objetivos_da_crianca` são a interface usada pelo
  módulo ``sessoes`` (registro de sessão e evolução).

Nomes de profissionais, áreas e habilidades vêm por SQL só de leitura deste módulo; nenhum
modelo de outro módulo é importado (``docs/05_arquitetura.md``, seção 5.4).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Final

from fastapi import Request
from sqlalchemy import TextClause, bindparam, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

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
    PlanoResumo,
    PublicacaoPlano,
    TipoItem,
)
from neurothay.modulos.plano.modelos import (
    Estrategia,
    ObjetivoHabilidade,
    PlanoAdaptacao,
    PlanoFrequencia,
    PlanoTerapeutico,
)
from neurothay.modulos.plano.modelos import Objetivo as ObjetivoModelo
from neurothay.nucleo.autorizacao import Contexto
from neurothay.nucleo.erros import ErroAplicacao, erro_campo

SEM_VERSAO: Final = '"0"'
_CHECK = "23514"  # check_violation (CHECKs e RAISE dos gatilhos)
_UNICO = "23505"  # unique_violation
NAO_EDITAVEL: Final = "plano_nao_editavel"
_CAMPOS_ACOMPANHAMENTO: Final = frozenset(
    {"status", "alcancado_em", "visivel_responsaveis", "ordem"}
)

ModeloItem = type[Estrategia] | type[PlanoAdaptacao] | type[PlanoFrequencia]
ITENS: Final[dict[str, ModeloItem]] = {
    "estrategia": Estrategia,
    "adaptacao": PlanoAdaptacao,
    "frequencia": PlanoFrequencia,
}
_CAMPOS_ITEM: Final[dict[str, frozenset[str]]] = {
    "estrategia": frozenset({"descricao", "objetivo_id"}),
    "adaptacao": frozenset({"descricao", "contexto"}),
    "frequencia": frozenset(
        {"profissao", "profissional_id", "sessoes_por_semana", "duracao_minutos"}
    ),
}
_OBRIGATORIOS_ITEM: Final[dict[str, tuple[str, ...]]] = {
    "estrategia": ("descricao",),
    "adaptacao": ("descricao",),
    "frequencia": ("profissao", "sessoes_por_semana", "duracao_minutos"),
}
_TODOS_CAMPOS_ITEM: Final = frozenset().union(*_CAMPOS_ITEM.values())


def etag(atualizado_em: datetime) -> str:
    return f'"{int(atualizado_em.timestamp() * 1_000_000):x}"'


def conferir_if_match(request: Request, atual: str) -> None:
    """412 se o cliente mandou ``If-Match`` e o recurso mudou desde a leitura."""
    enviado = request.headers.get("if-match")
    if enviado is None or enviado.strip() == "*":
        return
    versoes = {v.strip().removeprefix("W/") for v in enviado.split(",")}
    if atual not in versoes:
        raise ErroAplicacao(412)


# ---- Crianças dos recursos (escopo EQUIPE das rotas) ----


def crianca_do_plano(_parametros: Mapping[str, Any]) -> TextClause:
    return text("SELECT crianca_id FROM planos_terapeuticos WHERE id = :id")


def crianca_do_objetivo(_parametros: Mapping[str, Any]) -> TextClause:
    return text("SELECT crianca_id FROM objetivos WHERE id = :id")


def crianca_do_item(parametros: Mapping[str, Any]) -> TextClause | None:
    modelo = ITENS.get(str(parametros.get("tipo")))
    try:
        plano_id = uuid.UUID(str(parametros.get("plano_id")))
    except ValueError:
        return None
    if modelo is None:
        return None
    return text(
        f"SELECT p.crianca_id FROM {modelo.__tablename__} i"  # noqa: S608 - nome fixo
        " JOIN planos_terapeuticos p ON p.id = i.plano_id"
        " WHERE i.id = :id AND i.plano_id = :plano_id"
    ).bindparams(bindparam("plano_id", plano_id))


# ---- Gravação com a tradução das regras do banco ----


def _erro_nao_editavel() -> ErroAplicacao:
    return ErroAplicacao(
        409,
        codigo=NAO_EDITAVEL,
        titulo="Plano não editável",
        detalhe="Este conteúdo só muda em um rascunho: crie uma nova versão do plano.",
    )


def _erro_banco(exc: DBAPIError) -> ErroAplicacao | None:
    orig = exc.orig
    estado = getattr(orig, "sqlstate", None)
    diag = getattr(orig, "diag", None)
    restricao = getattr(diag, "constraint_name", None)
    if estado == _CHECK and restricao is None:  # RAISE do gatilho do plano fechado
        return _erro_nao_editavel()
    if estado == _UNICO:
        return ErroAplicacao(409)
    return None


async def gravar(sessao: AsyncSession) -> None:
    """Flush num savepoint; recusa do gatilho do plano vira 409 ``plano_nao_editavel``."""
    try:
        async with sessao.begin_nested():
            await sessao.flush()
    except DBAPIError as exc:
        erro = _erro_banco(exc)
        if erro is None:
            raise
        raise erro from exc


async def _tocar(sessao: AsyncSession, plano_id: uuid.UUID) -> None:
    """Nova versão (ETag) do plano depois de mudar um objetivo ou item."""
    try:
        async with sessao.begin_nested():
            await sessao.execute(
                text("UPDATE planos_terapeuticos SET atualizado_em = now() WHERE id = :id"),
                {"id": plano_id},
            )
    except DBAPIError as exc:
        erro = _erro_banco(exc)
        if erro is None:  # pragma: no cover - só o gatilho recusa este UPDATE
            raise
        raise erro from exc


# ---- Leitura ----

_RESUMOS = text("""
SELECT p.id, p.crianca_id, p.versao, p.status, p.plano_anterior_id, p.vigente_desde,
       p.vigente_ate, p.data_proxima_revisao, pr.nome AS revisado_por, p.revisado_em,
       p.atualizado_em
  FROM planos_terapeuticos p
  LEFT JOIN profissionais pr ON pr.id = p.revisado_por_profissional_id
 WHERE p.crianca_id = :crianca_id OR p.id = :plano_id
 ORDER BY p.versao DESC
""")


def _resumo(linha: Any, hoje: date) -> dict[str, Any]:
    return {
        "id": linha.id,
        "versao": linha.versao,
        "status": linha.status,
        "plano_anterior_id": linha.plano_anterior_id,
        "vigente_desde": linha.vigente_desde,
        "vigente_ate": linha.vigente_ate,
        "data_proxima_revisao": linha.data_proxima_revisao,
        "revisao_vencida": linha.status == "vigente"
        and linha.data_proxima_revisao is not None
        and linha.data_proxima_revisao < hoje,
        "revisado_por": linha.revisado_por,
        "revisado_em": linha.revisado_em,
    }


async def listar(ctx: Contexto, crianca_id: uuid.UUID) -> ListaPlanos:
    linhas = await ctx.sessao.execute(_RESUMOS, {"crianca_id": crianca_id, "plano_id": None})
    planos = [PlanoResumo(**_resumo(linha, ctx.hoje)) for linha in linhas]
    await ctx.auditar(recurso_tipo="plano", crianca_id=crianca_id)
    return ListaPlanos(dados=planos)


def _item(tipo: TipoItem, item: Estrategia | PlanoAdaptacao | PlanoFrequencia) -> ItemPlano:
    if isinstance(item, Estrategia):
        return ItemPlano(
            id=item.id, tipo=tipo, descricao=item.descricao, objetivo_id=item.objetivo_id
        )
    if isinstance(item, PlanoAdaptacao):
        return ItemPlano(id=item.id, tipo=tipo, descricao=item.descricao, contexto=item.contexto)
    return ItemPlano(
        id=item.id,
        tipo=tipo,
        profissao=item.profissao,  # type: ignore[arg-type]
        profissional_id=item.profissional_id,
        sessoes_por_semana=float(item.sessoes_por_semana),
        duracao_minutos=item.duracao_minutos,
    )


def _numero(valor: Decimal | None) -> float | None:
    return None if valor is None else float(valor)


def _objetivo(
    o: ObjetivoModelo, habilidades: Sequence[uuid.UUID], estrategias: Sequence[ItemPlano]
) -> Objetivo:
    return Objetivo(
        id=o.id,
        objetivo_base_id=o.objetivo_base_id,
        area_id=o.area_id,
        horizonte=o.horizonte,  # type: ignore[arg-type]
        descricao=o.descricao,
        criterio_alcance=o.criterio_alcance,
        tipo_medida=o.tipo_medida,  # type: ignore[arg-type]
        escala_min=o.escala_min,
        escala_max=o.escala_max,
        escala_rotulos=o.escala_rotulos,
        meta_valor=_numero(o.meta_valor),
        profissional_responsavel_id=o.profissional_responsavel_id,
        habilidade_ids=list(habilidades),
        visivel_responsaveis=o.visivel_responsaveis,
        ordem=o.ordem,
        status=o.status,  # type: ignore[arg-type]
        alcancado_em=o.alcancado_em,
        estrategias=list(estrategias),
    )


async def _habilidades_por_objetivo(
    sessao: AsyncSession, objetivo_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    por_objetivo: dict[uuid.UUID, list[uuid.UUID]] = {o: [] for o in objetivo_ids}
    if objetivo_ids:
        linhas = await sessao.execute(
            select(ObjetivoHabilidade.objetivo_id, ObjetivoHabilidade.habilidade_id)
            .where(ObjetivoHabilidade.objetivo_id.in_(objetivo_ids))
            .order_by(ObjetivoHabilidade.criado_em, ObjetivoHabilidade.habilidade_id)
        )
        for objetivo_id, habilidade_id in linhas:
            por_objetivo[objetivo_id].append(habilidade_id)
    return por_objetivo


async def montar(ctx: Contexto, plano_id: uuid.UUID) -> tuple[Plano, str]:
    """Plano completo e o seu ``ETag``."""
    sessao = ctx.sessao
    linha = (
        await sessao.execute(_RESUMOS, {"crianca_id": None, "plano_id": plano_id})
    ).one_or_none()
    if linha is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    objetivos = list(
        await sessao.scalars(
            select(ObjetivoModelo)
            .where(ObjetivoModelo.plano_id == plano_id)
            .order_by(ObjetivoModelo.ordem, ObjetivoModelo.criado_em, ObjetivoModelo.id)
        )
    )
    estrategias = list(
        await sessao.scalars(
            select(Estrategia)
            .where(Estrategia.plano_id == plano_id)
            .order_by(Estrategia.ordem, Estrategia.criado_em, Estrategia.id)
        )
    )
    adaptacoes = await sessao.scalars(
        select(PlanoAdaptacao)
        .where(PlanoAdaptacao.plano_id == plano_id)
        .order_by(PlanoAdaptacao.criado_em, PlanoAdaptacao.id)
    )
    frequencias = await sessao.scalars(
        select(PlanoFrequencia)
        .where(PlanoFrequencia.plano_id == plano_id)
        .order_by(PlanoFrequencia.criado_em, PlanoFrequencia.id)
    )
    habilidades = await _habilidades_por_objetivo(sessao, [o.id for o in objetivos])
    plano = Plano(
        **_resumo(linha, ctx.hoje),
        crianca_id=linha.crianca_id,
        objetivos=[
            _objetivo(
                o,
                habilidades[o.id],
                [_item("estrategia", e) for e in estrategias if e.objetivo_id == o.id],
            )
            for o in objetivos
        ],
        estrategias_gerais=[_item("estrategia", e) for e in estrategias if e.objetivo_id is None],
        adaptacoes=[_item("adaptacao", a) for a in adaptacoes],
        frequencias=[_item("frequencia", f) for f in frequencias],
    )
    return plano, etag(linha.atualizado_em)


async def obter(ctx: Contexto, plano_id: uuid.UUID) -> tuple[Plano, str]:
    plano, versao = await montar(ctx, plano_id)
    await ctx.auditar(recurso_tipo="plano", recurso_id=plano_id, crianca_id=plano.crianca_id)
    return plano, versao


# ---- Versões ----


async def _plano(ctx: Contexto, plano_id: uuid.UUID) -> PlanoTerapeutico:
    plano = await ctx.sessao.scalar(
        select(PlanoTerapeutico).where(PlanoTerapeutico.id == plano_id).with_for_update()
    )
    if plano is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    return plano


async def _vigente(ctx: Contexto, crianca_id: uuid.UUID) -> PlanoTerapeutico | None:
    return await ctx.sessao.scalar(
        select(PlanoTerapeutico)
        .where(PlanoTerapeutico.crianca_id == crianca_id, PlanoTerapeutico.status == "vigente")
        .with_for_update()
    )


async def _copiar(
    ctx: Contexto, origem: uuid.UUID, destino: uuid.UUID, crianca_id: uuid.UUID
) -> None:
    """Objetivos (mesmo ``objetivo_base_id``), habilidades, estratégias, adaptações e
    frequências do plano ``origem`` para o rascunho ``destino``."""
    sessao, cid = ctx.sessao, ctx.clinica
    objetivos = list(
        await sessao.scalars(select(ObjetivoModelo).where(ObjetivoModelo.plano_id == origem))
    )
    novos: dict[uuid.UUID, uuid.UUID] = {}
    for o in objetivos:
        novos[o.id] = uuid.uuid4()
        sessao.add(
            ObjetivoModelo(
                id=novos[o.id],
                clinica_id=cid,
                plano_id=destino,
                crianca_id=crianca_id,
                objetivo_base_id=o.objetivo_base_id,
                area_id=o.area_id,
                horizonte=o.horizonte,
                descricao=o.descricao,
                criterio_alcance=o.criterio_alcance,
                tipo_medida=o.tipo_medida,
                escala_min=o.escala_min,
                escala_max=o.escala_max,
                escala_rotulos=o.escala_rotulos,
                meta_valor=o.meta_valor,
                status=o.status,
                alcancado_em=o.alcancado_em,
                profissional_responsavel_id=o.profissional_responsavel_id,
                visivel_responsaveis=o.visivel_responsaveis,
                ordem=o.ordem,
            )
        )
    await gravar(sessao)
    habilidades = await _habilidades_por_objetivo(sessao, list(novos))
    for antigo, novo in novos.items():
        for habilidade_id in habilidades[antigo]:
            sessao.add(
                ObjetivoHabilidade(
                    id=uuid.uuid4(), clinica_id=cid, objetivo_id=novo, habilidade_id=habilidade_id
                )
            )
    for e in await sessao.scalars(select(Estrategia).where(Estrategia.plano_id == origem)):
        sessao.add(
            Estrategia(
                id=uuid.uuid4(),
                clinica_id=cid,
                plano_id=destino,
                objetivo_id=None if e.objetivo_id is None else novos[e.objetivo_id],
                descricao=e.descricao,
                ordem=e.ordem,
            )
        )
    for a in await sessao.scalars(select(PlanoAdaptacao).where(PlanoAdaptacao.plano_id == origem)):
        sessao.add(
            PlanoAdaptacao(
                id=uuid.uuid4(),
                clinica_id=cid,
                plano_id=destino,
                descricao=a.descricao,
                contexto=a.contexto,
            )
        )
    for f in await sessao.scalars(
        select(PlanoFrequencia).where(PlanoFrequencia.plano_id == origem)
    ):
        sessao.add(
            PlanoFrequencia(
                id=uuid.uuid4(),
                clinica_id=cid,
                plano_id=destino,
                profissao=f.profissao,
                profissional_id=f.profissional_id,
                sessoes_por_semana=f.sessoes_por_semana,
                duracao_minutos=f.duracao_minutos,
            )
        )
    await gravar(sessao)


_JA_TEM_RASCUNHO = "A criança já tem um rascunho de plano: edite ou publique o existente."


async def criar_rascunho(ctx: Contexto, crianca_id: uuid.UUID, entrada: NovoRascunho) -> Plano:
    sessao = ctx.sessao
    # Serializa as criações de versão da criança (a próxima versão é max + 1).
    await sessao.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended('plano:' || :crianca, 0))"),
        {"crianca": str(crianca_id)},
    )
    rascunho = await sessao.scalar(
        select(PlanoTerapeutico.id).where(
            PlanoTerapeutico.crianca_id == crianca_id, PlanoTerapeutico.status == "rascunho"
        )
    )
    if rascunho is not None:
        raise ErroAplicacao(409, detalhe=_JA_TEM_RASCUNHO)
    ultimo = (
        await sessao.execute(
            select(PlanoTerapeutico.id, PlanoTerapeutico.versao)
            .where(PlanoTerapeutico.crianca_id == crianca_id)
            .order_by(PlanoTerapeutico.versao.desc())
            .limit(1)
        )
    ).one_or_none()
    vigente = await _vigente(ctx, crianca_id)
    anterior = vigente.id if vigente else (ultimo.id if ultimo else None)
    novo = PlanoTerapeutico(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        crianca_id=crianca_id,
        versao=(ultimo.versao if ultimo else 0) + 1,
        plano_anterior_id=anterior,
        criado_por_usuario_id=ctx.usuario_id,
    )
    sessao.add(novo)
    await gravar(sessao)
    copiado = entrada.copiar_vigente and vigente is not None
    if copiado:
        assert vigente is not None  # noqa: S101
        await _copiar(ctx, vigente.id, novo.id, crianca_id)
    await ctx.auditar(
        recurso_tipo="plano",
        recurso_id=novo.id,
        crianca_id=crianca_id,
        detalhes={"versao": novo.versao, "copiou_vigente": copiado},
    )
    plano, _ = await montar(ctx, novo.id)
    return plano


async def atualizar(
    ctx: Contexto, plano_id: uuid.UUID, entrada: AtualizacaoPlano, request: Request
) -> tuple[Plano, str]:
    plano = await _plano(ctx, plano_id)
    conferir_if_match(request, etag(plano.atualizado_em))
    nova = entrada.data_proxima_revisao
    if nova is None:
        raise erro_campo("data_proxima_revisao", "Campo obrigatório.")
    if plano.vigente_desde is not None and nova <= plano.vigente_desde:
        raise erro_campo(
            "data_proxima_revisao", "A revisão precisa ser depois do início da vigência."
        )
    if nova != plano.data_proxima_revisao:
        plano.data_proxima_revisao = nova
        await gravar(ctx.sessao)
        await ctx.sessao.refresh(plano)
        await ctx.auditar(
            recurso_tipo="plano",
            recurso_id=plano.id,
            crianca_id=plano.crianca_id,
            detalhes={"campos": ["data_proxima_revisao"]},
        )
    return await montar(ctx, plano_id)


async def publicar(ctx: Contexto, plano_id: uuid.UUID, entrada: PublicacaoPlano) -> Plano:
    plano = await _plano(ctx, plano_id)
    if plano.status != "rascunho":
        raise ErroAplicacao(409, detalhe="Só um rascunho pode ser publicado.")
    if entrada.vigente_desde > ctx.hoje:
        raise erro_campo("vigente_desde", "A vigência não pode começar no futuro.")
    if entrada.data_proxima_revisao <= entrada.vigente_desde:
        raise erro_campo(
            "data_proxima_revisao", "A revisão precisa ser depois do início da vigência."
        )
    objetivos = await ctx.sessao.scalar(
        select(func.count()).select_from(ObjetivoModelo).where(ObjetivoModelo.plano_id == plano.id)
    )
    if not objetivos:
        raise erro_campo("objetivos", "O plano precisa de pelo menos um objetivo.")
    vigente = await _vigente(ctx, plano.crianca_id)
    if vigente is not None:
        assert vigente.vigente_desde is not None  # noqa: S101 - CHECK do banco
        if entrada.vigente_desde <= vigente.vigente_desde:
            raise erro_campo(
                "vigente_desde",
                f"A nova versão precisa começar depois de {vigente.vigente_desde:%d/%m/%Y},"
                " início da versão vigente.",
            )
        # Um vigente por criança (índice único parcial): o anterior sai antes.
        vigente.status = "substituido"
        vigente.vigente_ate = entrada.vigente_desde - timedelta(days=1)
        await gravar(ctx.sessao)
    plano.status = "vigente"
    plano.vigente_desde = entrada.vigente_desde
    plano.data_proxima_revisao = entrada.data_proxima_revisao
    plano.revisado_por_profissional_id = ctx.profissional_id
    plano.revisado_em = datetime.now(UTC)
    await gravar(ctx.sessao)
    await ctx.auditar(
        recurso_tipo="plano",
        recurso_id=plano.id,
        crianca_id=plano.crianca_id,
        detalhes={
            "versao": plano.versao,
            "substituido_id": None if vigente is None else str(vigente.id),
        },
    )
    resultado, _ = await montar(ctx, plano.id)
    return resultado


async def encerrar(ctx: Contexto, plano_id: uuid.UUID, entrada: EncerramentoPlano) -> Plano:
    plano = await _plano(ctx, plano_id)
    if plano.status != "vigente":
        raise ErroAplicacao(409, detalhe="Só o plano vigente pode ser encerrado.")
    assert plano.vigente_desde is not None  # noqa: S101 - CHECK do banco
    if entrada.vigente_ate < plano.vigente_desde:
        raise erro_campo("vigente_ate", "O encerramento não pode ser antes do início da vigência.")
    if entrada.vigente_ate > ctx.hoje:
        raise erro_campo("vigente_ate", "O encerramento não pode estar no futuro.")
    plano.status = "encerrado"
    plano.vigente_ate = entrada.vigente_ate
    await gravar(ctx.sessao)
    await ctx.auditar(
        recurso_tipo="plano",
        recurso_id=plano.id,
        crianca_id=plano.crianca_id,
        detalhes={"versao": plano.versao},
    )
    resultado, _ = await montar(ctx, plano.id)
    return resultado


# ---- Objetivos ----


def _validar_medida(campos: Mapping[str, Any]) -> None:
    """Coerência entre ``tipo_medida``, escala e meta (os CHECKs do banco, campo a campo)."""
    tipo = campos["tipo_medida"]
    minimo, maximo = campos["escala_min"], campos["escala_max"]
    meta: Decimal | None = campos["meta_valor"]
    rotulos: dict[str, str] | None = campos["escala_rotulos"]
    if tipo == "escala":
        if minimo is None:
            raise erro_campo("escala_min", "Obrigatório para medida em escala.")
        if maximo is None:
            raise erro_campo("escala_max", "Obrigatório para medida em escala.")
        if minimo >= maximo:
            raise erro_campo("escala_max", "O máximo precisa ser maior que o mínimo.")
        if meta is not None and not minimo <= meta <= maximo:
            raise erro_campo("meta_valor", f"A meta precisa estar entre {minimo} e {maximo}.")
        for chave in rotulos or {}:
            if not chave.lstrip("-").isdigit() or not minimo <= int(chave) <= maximo:
                raise erro_campo("escala_rotulos", f"Rótulo fora da escala: {chave}.")
        return
    for campo in ("escala_min", "escala_max", "escala_rotulos"):
        if campos[campo] is not None:
            raise erro_campo(campo, "Só se aplica a medida em escala.")
    if tipo == "percentual" and meta is not None and meta > 100:
        raise erro_campo("meta_valor", "A meta percentual vai de 0 a 100.")


_AREA_ATIVA = text("SELECT ativa FROM areas WHERE id = :id")
_HABILIDADES_ATIVAS = text("SELECT id FROM habilidades WHERE id IN :ids AND ativa").bindparams(
    bindparam("ids", expanding=True)
)
_PROFISSIONAL = text("SELECT 1 FROM profissionais WHERE id = :id")


async def _validar_referencias(ctx: Contexto, campos: Mapping[str, Any], novos: set[str]) -> None:
    """Área e habilidades ativas (só as que mudam) e profissional da clínica."""
    if "area_id" in novos and not await ctx.sessao.scalar(_AREA_ATIVA, {"id": campos["area_id"]}):
        raise erro_campo("area_id", "Área não encontrada ou inativa.")
    if "habilidade_ids" in novos and campos["habilidade_ids"]:
        ids = set(campos["habilidade_ids"])
        ativas = set(await ctx.sessao.scalars(_HABILIDADES_ATIVAS, {"ids": list(ids)}))
        if ativas != ids:
            raise erro_campo("habilidade_ids", "Habilidade não encontrada ou inativa.")
    responsavel = campos["profissional_responsavel_id"]
    if (
        "profissional_responsavel_id" in novos
        and responsavel is not None
        and not await ctx.sessao.scalar(_PROFISSIONAL, {"id": responsavel})
    ):
        raise erro_campo("profissional_responsavel_id", "Profissional não encontrado.")


async def _trocar_habilidades(
    ctx: Contexto, objetivo_id: uuid.UUID, atuais: Sequence[uuid.UUID], novas: Sequence[uuid.UUID]
) -> None:
    sessao = ctx.sessao
    remover = set(atuais) - set(novas)
    if remover:
        for ligacao in await sessao.scalars(
            select(ObjetivoHabilidade).where(
                ObjetivoHabilidade.objetivo_id == objetivo_id,
                ObjetivoHabilidade.habilidade_id.in_(remover),
            )
        ):
            await sessao.delete(ligacao)
    for habilidade_id in dict.fromkeys(novas):
        if habilidade_id not in atuais:
            sessao.add(
                ObjetivoHabilidade(
                    id=uuid.uuid4(),
                    clinica_id=ctx.clinica,
                    objetivo_id=objetivo_id,
                    habilidade_id=habilidade_id,
                )
            )


async def _objetivo_montado(ctx: Contexto, o: ObjetivoModelo) -> Objetivo:
    habilidades = await _habilidades_por_objetivo(ctx.sessao, [o.id])
    estrategias = await ctx.sessao.scalars(
        select(Estrategia)
        .where(Estrategia.objetivo_id == o.id)
        .order_by(Estrategia.ordem, Estrategia.criado_em, Estrategia.id)
    )
    return _objetivo(o, habilidades[o.id], [_item("estrategia", e) for e in estrategias])


async def criar_objetivo(ctx: Contexto, plano_id: uuid.UUID, entrada: ObjetivoEntrada) -> Objetivo:
    plano = await _plano(ctx, plano_id)
    campos = entrada.model_dump()
    _validar_medida(campos)
    await _validar_referencias(ctx, campos, set(campos))
    ordem = entrada.ordem
    if ordem is None:
        maior = await ctx.sessao.scalar(
            select(func.max(ObjetivoModelo.ordem)).where(ObjetivoModelo.plano_id == plano_id)
        )
        ordem = min((maior or 0) + 1, 32767)
    novo = ObjetivoModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        plano_id=plano_id,
        crianca_id=plano.crianca_id,
        area_id=entrada.area_id,
        horizonte=entrada.horizonte,
        descricao=entrada.descricao,
        criterio_alcance=entrada.criterio_alcance,
        tipo_medida=entrada.tipo_medida,
        escala_min=entrada.escala_min,
        escala_max=entrada.escala_max,
        escala_rotulos=entrada.escala_rotulos,
        meta_valor=entrada.meta_valor,
        profissional_responsavel_id=entrada.profissional_responsavel_id,
        visivel_responsaveis=entrada.visivel_responsaveis,
        ordem=ordem,
    )
    ctx.sessao.add(novo)
    await gravar(ctx.sessao)
    await _trocar_habilidades(ctx, novo.id, [], entrada.habilidade_ids)
    await gravar(ctx.sessao)
    await _tocar(ctx.sessao, plano_id)
    await ctx.sessao.refresh(novo)
    await ctx.auditar(recurso_tipo="objetivo", recurso_id=novo.id, crianca_id=plano.crianca_id)
    return await _objetivo_montado(ctx, novo)


async def _objetivo_para_alterar(ctx: Contexto, objetivo_id: uuid.UUID) -> ObjetivoModelo:
    alvo = await ctx.sessao.scalar(
        select(ObjetivoModelo).where(ObjetivoModelo.id == objetivo_id).with_for_update()
    )
    if alvo is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    return alvo


async def _status_do_plano(ctx: Contexto, plano_id: uuid.UUID) -> str:
    status = await ctx.sessao.scalar(
        select(PlanoTerapeutico.status).where(PlanoTerapeutico.id == plano_id)
    )
    return status or ""


async def atualizar_objetivo(
    ctx: Contexto, objetivo_id: uuid.UUID, entrada: ObjetivoAtualizacao
) -> Objetivo:
    alvo = await _objetivo_para_alterar(ctx, objetivo_id)
    enviados = entrada.model_dump(exclude_unset=True)
    for campo in (
        "area_id",
        "horizonte",
        "descricao",
        "criterio_alcance",
        "tipo_medida",
        "habilidade_ids",
        "visivel_responsaveis",
        "ordem",
        "status",
    ):
        if campo in enviados and enviados[campo] is None:
            raise erro_campo(campo, "Campo obrigatório.")
    habilidades_atuais = (await _habilidades_por_objetivo(ctx.sessao, [alvo.id]))[alvo.id]
    atuais: dict[str, Any] = {
        campo: getattr(alvo, campo)
        for campo in ObjetivoAtualizacao.model_fields
        if campo != "habilidade_ids"
    }
    atuais["habilidade_ids"] = habilidades_atuais
    mudou = {
        campo
        for campo, valor in enviados.items()
        if (
            set(valor) != set(atuais[campo])
            if campo == "habilidade_ids"
            else valor != atuais[campo]
        )
    }
    # Acompanhamento: alcançado leva a data (hoje se não veio); fora dele, a data some.
    status = enviados.get("status", alvo.status)
    alcancado_em = enviados.get("alcancado_em", alvo.alcancado_em)
    if status == "alcancado":
        alcancado_em = alcancado_em or ctx.hoje
        if alcancado_em > ctx.hoje:
            raise erro_campo("alcancado_em", "A data de alcance não pode estar no futuro.")
    elif "alcancado_em" in enviados and enviados["alcancado_em"] is not None:
        raise erro_campo("alcancado_em", "Só para objetivo alcançado.")
    else:
        alcancado_em = None
    if alcancado_em != alvo.alcancado_em:
        mudou.add("alcancado_em")
    finais = {**atuais, **enviados, "alcancado_em": alcancado_em}
    conteudo = mudou - _CAMPOS_ACOMPANHAMENTO
    if conteudo:
        _validar_medida(finais)
        await _validar_referencias(ctx, finais, conteudo)
        # objetivo_habilidades não tem o gatilho do plano: a regra é repetida aqui.
        if (
            "habilidade_ids" in conteudo
            and await _status_do_plano(ctx, alvo.plano_id) != "rascunho"
        ):
            raise _erro_nao_editavel()
    for campo in sorted(mudou - {"habilidade_ids"}):
        setattr(alvo, campo, finais[campo])
    if mudou:
        await gravar(ctx.sessao)
        if "habilidade_ids" in mudou:
            await _trocar_habilidades(ctx, alvo.id, habilidades_atuais, finais["habilidade_ids"])
            await gravar(ctx.sessao)
        await _tocar(ctx.sessao, alvo.plano_id)
        await ctx.sessao.refresh(alvo)
        await ctx.auditar(
            recurso_tipo="objetivo",
            recurso_id=alvo.id,
            crianca_id=alvo.crianca_id,
            detalhes={"campos": sorted(mudou), "status": alvo.status},
        )
    return await _objetivo_montado(ctx, alvo)


async def remover_objetivo(ctx: Contexto, objetivo_id: uuid.UUID) -> None:
    alvo = await _objetivo_para_alterar(ctx, objetivo_id)
    if await _status_do_plano(ctx, alvo.plano_id) != "rascunho":
        raise _erro_nao_editavel()
    sessao = ctx.sessao
    for estrategia in await sessao.scalars(
        select(Estrategia).where(Estrategia.objetivo_id == alvo.id)
    ):
        await sessao.delete(estrategia)
    for ligacao in await sessao.scalars(
        select(ObjetivoHabilidade).where(ObjetivoHabilidade.objetivo_id == alvo.id)
    ):
        await sessao.delete(ligacao)
    await gravar(sessao)
    await sessao.delete(alvo)
    await gravar(sessao)
    await _tocar(sessao, alvo.plano_id)
    await ctx.auditar(recurso_tipo="objetivo", recurso_id=objetivo_id, crianca_id=alvo.crianca_id)


# ---- Estratégias, adaptações e frequências ----


async def _validar_item(ctx: Contexto, plano_id: uuid.UUID, entrada: ItemPlanoEntrada) -> None:
    proprios = _CAMPOS_ITEM[entrada.tipo]
    for campo in sorted(_TODOS_CAMPOS_ITEM - proprios):
        if getattr(entrada, campo) is not None:
            raise erro_campo(campo, "Campo não se aplica a este tipo de item.")
    for campo in _OBRIGATORIOS_ITEM[entrada.tipo]:
        if getattr(entrada, campo) is None:
            raise erro_campo(campo, "Obrigatório para este tipo de item.")
    if entrada.objetivo_id is not None:
        do_plano = await ctx.sessao.scalar(
            select(ObjetivoModelo.id).where(
                ObjetivoModelo.id == entrada.objetivo_id, ObjetivoModelo.plano_id == plano_id
            )
        )
        if do_plano is None:
            raise erro_campo("objetivo_id", "Objetivo não encontrado neste plano.")
    if entrada.profissional_id is not None and not await ctx.sessao.scalar(
        _PROFISSIONAL, {"id": entrada.profissional_id}
    ):
        raise erro_campo("profissional_id", "Profissional não encontrado.")


def _aplicar_item(
    alvo: Estrategia | PlanoAdaptacao | PlanoFrequencia, entrada: ItemPlanoEntrada
) -> None:
    if isinstance(alvo, Estrategia):
        assert entrada.descricao is not None  # noqa: S101 - _validar_item garante
        alvo.descricao = entrada.descricao
        alvo.objetivo_id = entrada.objetivo_id
    elif isinstance(alvo, PlanoAdaptacao):
        assert entrada.descricao is not None  # noqa: S101
        alvo.descricao = entrada.descricao
        alvo.contexto = entrada.contexto or None
    else:
        assert entrada.profissao is not None  # noqa: S101
        assert entrada.sessoes_por_semana is not None  # noqa: S101
        assert entrada.duracao_minutos is not None  # noqa: S101
        alvo.profissao = entrada.profissao
        alvo.profissional_id = entrada.profissional_id
        alvo.sessoes_por_semana = entrada.sessoes_por_semana
        alvo.duracao_minutos = entrada.duracao_minutos


async def criar_item(ctx: Contexto, plano_id: uuid.UUID, entrada: ItemPlanoEntrada) -> ItemPlano:
    plano = await _plano(ctx, plano_id)
    await _validar_item(ctx, plano_id, entrada)
    novo = ITENS[entrada.tipo](id=uuid.uuid4(), clinica_id=ctx.clinica, plano_id=plano_id)
    _aplicar_item(novo, entrada)
    ctx.sessao.add(novo)
    await gravar(ctx.sessao)
    await _tocar(ctx.sessao, plano_id)
    await ctx.auditar(
        recurso_tipo=novo.__tablename__,
        recurso_id=novo.id,
        crianca_id=plano.crianca_id,
        detalhes={"tipo": entrada.tipo},
    )
    return _item(entrada.tipo, novo)


async def _carregar_item(
    ctx: Contexto, tipo: TipoItem, item_id: uuid.UUID
) -> Estrategia | PlanoAdaptacao | PlanoFrequencia:
    alvo = await ctx.sessao.get(ITENS[tipo], item_id, with_for_update=True)
    if not isinstance(alvo, Estrategia | PlanoAdaptacao | PlanoFrequencia):
        raise ErroAplicacao(404)  # pragma: no cover - o escopo da rota já conferiu
    return alvo


async def atualizar_item(
    ctx: Contexto,
    plano_id: uuid.UUID,
    tipo: TipoItem,
    item_id: uuid.UUID,
    entrada: ItemPlanoEntrada,
) -> ItemPlano:
    if entrada.tipo != tipo:
        raise erro_campo("tipo", "O tipo do corpo precisa ser o mesmo do caminho.")
    await _validar_item(ctx, plano_id, entrada)
    alvo = await _carregar_item(ctx, tipo, item_id)
    _aplicar_item(alvo, entrada)
    await gravar(ctx.sessao)
    await _tocar(ctx.sessao, plano_id)
    await ctx.auditar(
        recurso_tipo=alvo.__tablename__,
        recurso_id=alvo.id,
        crianca_id=ctx.crianca_id,
        detalhes={"tipo": tipo},
    )
    return _item(tipo, alvo)


async def remover_item(
    ctx: Contexto, plano_id: uuid.UUID, tipo: TipoItem, item_id: uuid.UUID
) -> None:
    alvo = await _carregar_item(ctx, tipo, item_id)
    await ctx.sessao.delete(alvo)
    await gravar(ctx.sessao)
    await _tocar(ctx.sessao, plano_id)
    await ctx.auditar(
        recurso_tipo=alvo.__tablename__,
        recurso_id=item_id,
        crianca_id=ctx.crianca_id,
        detalhes={"tipo": tipo},
    )


# ---- Interface para o módulo sessoes ----


@dataclass(frozen=True)
class ObjetivoMedida:
    """Objetivo que pode receber medida numa sessão e a regra da medida."""

    id: uuid.UUID
    descricao: str
    tipo_medida: str
    escala_min: int | None
    escala_max: int | None
    mensuravel: bool


MEDIVEIS: Final = ("em_andamento", "reavaliar")


async def objetivos_para_medida(
    sessao: AsyncSession, crianca_id: uuid.UUID, manter: Sequence[uuid.UUID] = ()
) -> dict[uuid.UUID, ObjetivoMedida]:
    """Objetivos do plano vigente da criança; recebem medida os ``em_andamento`` e
    ``reavaliar``, além dos de ``manter`` (já medidos na sessão, de qualquer versão)."""
    vigente = (PlanoTerapeutico.crianca_id == crianca_id) & (PlanoTerapeutico.status == "vigente")
    linhas = await sessao.execute(
        select(
            ObjetivoModelo.id,
            ObjetivoModelo.descricao,
            ObjetivoModelo.tipo_medida,
            ObjetivoModelo.escala_min,
            ObjetivoModelo.escala_max,
            ObjetivoModelo.status,
        )
        .join(PlanoTerapeutico, PlanoTerapeutico.id == ObjetivoModelo.plano_id)
        .where(vigente | ObjetivoModelo.id.in_(manter))
    )
    return {
        linha.id: ObjetivoMedida(
            id=linha.id,
            descricao=linha.descricao,
            tipo_medida=linha.tipo_medida,
            escala_min=linha.escala_min,
            escala_max=linha.escala_max,
            mensuravel=linha.status in MEDIVEIS or linha.id in manter,
        )
        for linha in linhas
    }


@dataclass(frozen=True)
class ObjetivoVersao:
    """Uma versão de objetivo da criança, com o plano, a área e as habilidades."""

    id: uuid.UUID
    objetivo_base_id: uuid.UUID
    plano_versao: int
    plano_status: str
    area_id: uuid.UUID
    area: str
    descricao: str
    tipo_medida: str
    escala_min: int | None
    escala_max: int | None
    meta_valor: float | None
    status: str
    ordem: int
    habilidades: tuple[tuple[uuid.UUID, str], ...]
    visivel_responsaveis: bool = False


_OBJETIVOS_DA_CRIANCA = text("""
SELECT o.id, o.objetivo_base_id, p.versao AS plano_versao, p.status AS plano_status,
       o.area_id, a.nome AS area, o.descricao, o.tipo_medida, o.escala_min, o.escala_max,
       o.meta_valor, o.status, o.ordem, o.visivel_responsaveis,
       coalesce(array_agg(h.id ORDER BY h.nome) FILTER (WHERE h.id IS NOT NULL), '{}')
           AS habilidade_ids,
       coalesce(array_agg(h.nome ORDER BY h.nome) FILTER (WHERE h.id IS NOT NULL), '{}')
           AS habilidade_nomes
  FROM objetivos o
  JOIN planos_terapeuticos p ON p.id = o.plano_id
  JOIN areas a ON a.id = o.area_id
  LEFT JOIN objetivo_habilidades oh ON oh.objetivo_id = o.id
  LEFT JOIN habilidades h ON h.id = oh.habilidade_id
 WHERE o.crianca_id = :crianca_id AND p.status <> 'rascunho'
 GROUP BY o.id, p.versao, p.status, a.nome
 ORDER BY p.versao, o.ordem, o.id
""")


async def objetivos_da_crianca(sessao: AsyncSession, crianca_id: uuid.UUID) -> list[ObjetivoVersao]:
    """Versões publicadas (vigentes, substituídas ou encerradas) dos objetivos da criança."""
    linhas = await sessao.execute(_OBJETIVOS_DA_CRIANCA, {"crianca_id": crianca_id})
    return [
        ObjetivoVersao(
            id=linha.id,
            objetivo_base_id=linha.objetivo_base_id,
            plano_versao=linha.plano_versao,
            plano_status=linha.plano_status,
            area_id=linha.area_id,
            area=linha.area,
            descricao=linha.descricao,
            tipo_medida=linha.tipo_medida,
            escala_min=linha.escala_min,
            escala_max=linha.escala_max,
            meta_valor=_numero(linha.meta_valor),
            status=linha.status,
            ordem=linha.ordem,
            habilidades=tuple(zip(linha.habilidade_ids, linha.habilidade_nomes, strict=True)),
            visivel_responsaveis=linha.visivel_responsaveis,
        )
        for linha in linhas
    ]
