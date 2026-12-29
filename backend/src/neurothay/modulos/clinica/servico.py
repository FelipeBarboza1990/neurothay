"""Clínica: dados e salas da clínica do contexto, termos de consentimento e o painel do
operador da plataforma (criar clínicas, com o convite do primeiro gestor, e alterar o status
delas). O painel roda com o papel ``neurothay_plataforma``, que não tem acesso a nenhuma
tabela clínica (teste 14 de ``docs/06_banco_de_dados.md``).

Os eventos de auditoria do operador ficam sem ``clinica_id`` (a política da plataforma só lê
os eventos sem clínica); a clínica afetada vai em ``recurso_id``.
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.modulos.clinica.esquemas import (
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
from neurothay.modulos.clinica.modelos import Area as AreaModelo
from neurothay.modulos.clinica.modelos import Clinica as ClinicaModelo
from neurothay.modulos.clinica.modelos import Habilidade as HabilidadeModelo
from neurothay.modulos.clinica.modelos import Sala as SalaModelo
from neurothay.modulos.clinica.modelos import TermoConsentimento
from neurothay.modulos.identidade import servico as identidade
from neurothay.nucleo.autorizacao import RESPONSAVEL, Contexto
from neurothay.nucleo.erros import ErroAplicacao, erro_campo
from neurothay.nucleo.paginacao import Cursores, Paginacao


def _clinica(c: ClinicaModelo) -> Clinica:
    return Clinica(
        id=c.id,
        nome=c.nome,
        razao_social=c.razao_social,
        cnpj=c.cnpj,
        status=c.status,  # type: ignore[arg-type]
        fuso_horario=c.fuso_horario,
        encarregado_nome=c.encarregado_nome,
        encarregado_email=c.encarregado_email,
        configuracoes=c.configuracoes,
        criado_em=c.criado_em,
    )


async def listar(
    ctx: Contexto, cursores: Cursores, limite: int, cursor: str | None
) -> PaginaClinicas:
    consulta = (
        select(ClinicaModelo).order_by(ClinicaModelo.criado_em, ClinicaModelo.id).limit(limite + 1)
    )
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        consulta = consulta.where(
            or_(
                ClinicaModelo.criado_em > ordem,
                and_(ClinicaModelo.criado_em == ordem, ClinicaModelo.id > ultimo),
            )
        )
    clinicas = list(await ctx.sessao.scalars(consulta))
    proximo = None
    if len(clinicas) > limite:
        clinicas = clinicas[:limite]
        proximo = cursores.codificar(clinicas[-1].criado_em, clinicas[-1].id)
    return PaginaClinicas(
        dados=[_clinica(c) for c in clinicas], paginacao=Paginacao(proximo_cursor=proximo)
    )


async def criar(ctx: Contexto, entrada: CriarClinicaEntrada) -> Clinica:
    clinica = ClinicaModelo(
        id=uuid.uuid4(),
        nome=entrada.nome,
        razao_social=entrada.razao_social,
        cnpj=entrada.cnpj,
        fuso_horario=entrada.fuso_horario,
        encarregado_nome=entrada.encarregado_nome,
        encarregado_email=entrada.encarregado_email,
        configuracoes=(
            entrada.configuracoes.model_dump(exclude_none=True) if entrada.configuracoes else {}
        ),
    )
    ctx.sessao.add(clinica)
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except IntegrityError as exc:
        raise ErroAplicacao(409, detalhe="Já existe uma clínica com este CNPJ.") from exc
    await ctx.sessao.refresh(clinica)
    convite_id = await identidade.convidar_primeiro_gestor(
        ctx.sessao, clinica.id, entrada.email_gestor, ctx.usuario_id
    )
    await ctx.auditar(
        recurso_tipo="clinica", recurso_id=clinica.id, detalhes={"convite_id": str(convite_id)}
    )
    return _clinica(clinica)


async def alterar_status(ctx: Contexto, clinica_id: uuid.UUID, status: str) -> Clinica:
    clinica = await ctx.sessao.scalar(
        select(ClinicaModelo).where(ClinicaModelo.id == clinica_id).with_for_update()
    )
    if clinica is None:
        raise ErroAplicacao(404)
    if clinica.status == "encerrada" and status != "encerrada":
        raise ErroAplicacao(409, detalhe="Clínica encerrada não pode ser reativada.")
    anterior = clinica.status
    if anterior != status:
        clinica.status = status
        clinica.encerrada_em = datetime.now(UTC) if status == "encerrada" else None
        await ctx.sessao.flush()
        await ctx.sessao.refresh(clinica)
        await ctx.auditar(
            recurso_tipo="clinica", recurso_id=clinica.id, detalhes={"de": anterior, "para": status}
        )
    return _clinica(clinica)


def _termo(t: TermoConsentimento) -> Termo:
    return Termo(
        id=t.id,
        finalidade=t.finalidade,  # type: ignore[arg-type]
        versao=t.versao,
        texto=t.texto,
        texto_sha256=t.texto_sha256.hex(),
        publicado_em=t.publicado_em,
        substituido_em=t.substituido_em,
    )


async def listar_termos(ctx: Contexto) -> ListaTermos:
    termos = await ctx.sessao.scalars(
        select(TermoConsentimento).order_by(
            TermoConsentimento.finalidade, TermoConsentimento.publicado_em.desc()
        )
    )
    return ListaTermos(dados=[_termo(t) for t in termos])


async def publicar_termo(ctx: Contexto, entrada: TermoEntrada) -> Termo:
    """Nova versão vigente; a anterior da mesma finalidade fica marcada como substituída."""
    agora = datetime.now(UTC)
    vigente = await ctx.sessao.scalar(
        select(TermoConsentimento)
        .where(
            TermoConsentimento.finalidade == entrada.finalidade,
            TermoConsentimento.substituido_em.is_(None),
        )
        .with_for_update()
    )
    termo = TermoConsentimento(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        finalidade=entrada.finalidade,
        versao=entrada.versao,
        texto=entrada.texto,
        texto_sha256=hashlib.sha256(entrada.texto.encode()).digest(),
        publicado_em=agora,
    )
    ctx.sessao.add(termo)
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except IntegrityError as exc:
        raise ErroAplicacao(409, detalhe="Esta versão do termo já foi publicada.") from exc
    if vigente is not None:
        vigente.substituido_em = agora
        await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="termo_consentimento",
        recurso_id=termo.id,
        detalhes={"finalidade": entrada.finalidade, "versao": entrada.versao},
    )
    return _termo(termo)


@dataclass(frozen=True)
class TermoVigente:
    id: uuid.UUID
    finalidade: str
    versao: str


async def termo_vigente(sessao: AsyncSession, termo_id: uuid.UUID) -> TermoVigente | None:
    """Termo da clínica da sessão ainda não substituído (interface para ``pessoas``)."""
    termo = await sessao.scalar(
        select(TermoConsentimento).where(
            TermoConsentimento.id == termo_id, TermoConsentimento.substituido_em.is_(None)
        )
    )
    return None if termo is None else TermoVigente(termo.id, termo.finalidade, termo.versao)


async def termos_por_id(sessao: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, TermoVigente]:
    """Finalidade e versão dos termos pedidos (vigentes ou não), para exibir consentimentos."""
    if not ids:
        return {}
    termos = await sessao.scalars(select(TermoConsentimento).where(TermoConsentimento.id.in_(ids)))
    return {t.id: TermoVigente(t.id, t.finalidade, t.versao) for t in termos}


# ---- Dados da clínica do contexto e salas ----


async def obter_clinica(ctx: Contexto) -> Clinica:
    """A clínica do contexto. O responsável recebe só nome, fuso e contato do encarregado."""
    clinica = await ctx.sessao.get(ClinicaModelo, ctx.clinica)
    if clinica is None:  # pragma: no cover - o vínculo ativo garante a clínica
        raise ErroAplicacao(404)
    dados = _clinica(clinica)
    if ctx.perfil == RESPONSAVEL:
        dados = dados.model_copy(update={"razao_social": None, "cnpj": None, "configuracoes": {}})
    return dados


async def atualizar_clinica(ctx: Contexto, entrada: ClinicaAtualizacao) -> Clinica:
    clinica = await ctx.sessao.scalar(
        select(ClinicaModelo).where(ClinicaModelo.id == ctx.clinica).with_for_update()
    )
    if clinica is None:  # pragma: no cover - o vínculo ativo garante a clínica
        raise ErroAplicacao(404)
    enviados = entrada.model_dump(exclude_unset=True)
    # O CNPJ identifica a clínica cliente: só a plataforma altera (o papel da API nem tem
    # UPDATE nessa coluna).
    if "cnpj" in enviados and enviados.pop("cnpj") != clinica.cnpj:
        raise erro_campo("cnpj", "O CNPJ só pode ser alterado pela plataforma.")
    if "nome" in enviados and enviados["nome"] is None:
        raise erro_campo("nome", "O nome da clínica é obrigatório.")
    if "fuso_horario" in enviados and enviados["fuso_horario"] is None:
        raise erro_campo("fuso_horario", "O fuso horário é obrigatório.")
    if "configuracoes" in enviados:
        enviados["configuracoes"] = (
            entrada.configuracoes.model_dump(exclude_none=True) if entrada.configuracoes else {}
        )
    alterados = sorted(
        campo for campo, valor in enviados.items() if getattr(clinica, campo) != valor
    )
    for campo in alterados:
        setattr(clinica, campo, enviados[campo])
    if alterados:
        await ctx.sessao.flush()
        await ctx.sessao.refresh(clinica)
        await ctx.auditar(
            recurso_tipo="clinica", recurso_id=clinica.id, detalhes={"campos": alterados}
        )
    return _clinica(clinica)


def _sala(s: SalaModelo) -> Sala:
    return Sala(id=s.id, nome=s.nome, ativa=s.ativa)


async def listar_salas(ctx: Contexto) -> ListaSalas:
    salas = await ctx.sessao.scalars(
        select(SalaModelo).order_by(SalaModelo.ativa.desc(), func.lower(SalaModelo.nome))
    )
    return ListaSalas(dados=[_sala(s) for s in salas])


_SALA_DUPLICADA = "Já existe uma sala com este nome."


async def _gravar_sala(ctx: Contexto, sala: SalaModelo) -> None:
    ctx.sessao.add(sala)
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except IntegrityError as exc:
        raise ErroAplicacao(409, detalhe=_SALA_DUPLICADA) from exc


async def criar_sala(ctx: Contexto, entrada: SalaEntrada) -> Sala:
    sala = SalaModelo(
        id=uuid.uuid4(), clinica_id=ctx.clinica, nome=entrada.nome, ativa=entrada.ativa
    )
    await _gravar_sala(ctx, sala)
    await ctx.auditar(recurso_tipo="sala", recurso_id=sala.id)
    return _sala(sala)


async def atualizar_sala(ctx: Contexto, sala_id: uuid.UUID, entrada: SalaAtualizacao) -> Sala:
    sala = await ctx.sessao.scalar(
        select(SalaModelo).where(SalaModelo.id == sala_id).with_for_update()
    )
    if sala is None:
        raise ErroAplicacao(404)
    enviados = entrada.model_dump(exclude_unset=True)
    for campo in ("nome", "ativa"):
        if campo in enviados and enviados[campo] is None:
            raise erro_campo(campo, "Campo obrigatório.")
    alterados = sorted(campo for campo, valor in enviados.items() if getattr(sala, campo) != valor)
    for campo in alterados:
        setattr(sala, campo, enviados[campo])
    if alterados:
        await _gravar_sala(ctx, sala)
        await ctx.auditar(recurso_tipo="sala", recurso_id=sala.id, detalhes={"campos": alterados})
    return _sala(sala)


# ---- Áreas e habilidades (catálogo da clínica usado nos objetivos do plano) ----


def _area(a: AreaModelo) -> Area:
    return Area(id=a.id, nome=a.nome, ativa=a.ativa)


def _habilidade(h: HabilidadeModelo) -> Habilidade:
    return Habilidade(id=h.id, area_id=h.area_id, nome=h.nome, descricao=h.descricao, ativa=h.ativa)


async def _gravar_catalogo(
    ctx: Contexto, objeto: AreaModelo | HabilidadeModelo, duplicado: str
) -> None:
    ctx.sessao.add(objeto)
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except IntegrityError as exc:
        raise ErroAplicacao(409, detalhe=duplicado) from exc


def _enviados(
    entrada: AreaEntrada | HabilidadeEntrada, obrigatorios: tuple[str, ...]
) -> dict[str, Any]:
    enviados = entrada.model_dump(exclude_unset=True)
    for campo in obrigatorios:
        if campo in enviados and enviados[campo] is None:
            raise erro_campo(campo, "Campo obrigatório.")
    return enviados


async def listar_areas(ctx: Contexto) -> ListaAreas:
    areas = await ctx.sessao.scalars(
        select(AreaModelo).order_by(AreaModelo.ativa.desc(), func.lower(AreaModelo.nome))
    )
    return ListaAreas(dados=[_area(a) for a in areas])


_AREA_DUPLICADA = "Já existe uma área com este nome."


async def criar_area(ctx: Contexto, entrada: AreaEntrada) -> Area:
    if entrada.nome is None:
        raise erro_campo("nome", "Campo obrigatório.")
    area = AreaModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        nome=entrada.nome,
        ativa=True if entrada.ativa is None else entrada.ativa,
    )
    await _gravar_catalogo(ctx, area, _AREA_DUPLICADA)
    await ctx.auditar(recurso_tipo="area", recurso_id=area.id)
    return _area(area)


async def atualizar_area(ctx: Contexto, area_id: uuid.UUID, entrada: AreaEntrada) -> Area:
    area = await ctx.sessao.scalar(
        select(AreaModelo).where(AreaModelo.id == area_id).with_for_update()
    )
    if area is None:
        raise ErroAplicacao(404)
    enviados = _enviados(entrada, ("nome", "ativa"))
    alterados = sorted(c for c, v in enviados.items() if getattr(area, c) != v)
    for campo in alterados:
        setattr(area, campo, enviados[campo])
    if alterados:
        await _gravar_catalogo(ctx, area, _AREA_DUPLICADA)
        await ctx.auditar(recurso_tipo="area", recurso_id=area.id, detalhes={"campos": alterados})
    return _area(area)


async def listar_habilidades(
    ctx: Contexto, area_id: uuid.UUID | None, ativa: bool | None
) -> ListaHabilidades:
    consulta = select(HabilidadeModelo).order_by(
        HabilidadeModelo.ativa.desc(), func.lower(HabilidadeModelo.nome), HabilidadeModelo.id
    )
    if area_id is not None:
        consulta = consulta.where(HabilidadeModelo.area_id == area_id)
    if ativa is not None:
        consulta = consulta.where(HabilidadeModelo.ativa == ativa)
    return ListaHabilidades(dados=[_habilidade(h) for h in await ctx.sessao.scalars(consulta)])


_HABILIDADE_DUPLICADA = "Já existe uma habilidade com este nome nesta área."


async def _validar_area(ctx: Contexto, area_id: uuid.UUID) -> None:
    if await ctx.sessao.get(AreaModelo, area_id) is None:
        raise erro_campo("area_id", "Área não encontrada.")


async def criar_habilidade(ctx: Contexto, entrada: HabilidadeEntrada) -> Habilidade:
    if entrada.area_id is None:
        raise erro_campo("area_id", "Campo obrigatório.")
    if entrada.nome is None:
        raise erro_campo("nome", "Campo obrigatório.")
    await _validar_area(ctx, entrada.area_id)
    habilidade = HabilidadeModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        area_id=entrada.area_id,
        nome=entrada.nome,
        descricao=entrada.descricao or None,
        ativa=True if entrada.ativa is None else entrada.ativa,
    )
    await _gravar_catalogo(ctx, habilidade, _HABILIDADE_DUPLICADA)
    await ctx.auditar(recurso_tipo="habilidade", recurso_id=habilidade.id)
    return _habilidade(habilidade)


async def atualizar_habilidade(
    ctx: Contexto, habilidade_id: uuid.UUID, entrada: HabilidadeEntrada
) -> Habilidade:
    habilidade = await ctx.sessao.scalar(
        select(HabilidadeModelo).where(HabilidadeModelo.id == habilidade_id).with_for_update()
    )
    if habilidade is None:
        raise ErroAplicacao(404)
    enviados = _enviados(entrada, ("area_id", "nome", "ativa"))
    if "descricao" in enviados:
        enviados["descricao"] = enviados["descricao"] or None
    if "area_id" in enviados and enviados["area_id"] != habilidade.area_id:
        await _validar_area(ctx, enviados["area_id"])
    alterados = sorted(c for c, v in enviados.items() if getattr(habilidade, c) != v)
    for campo in alterados:
        setattr(habilidade, campo, enviados[campo])
    if alterados:
        await _gravar_catalogo(ctx, habilidade, _HABILIDADE_DUPLICADA)
        await ctx.auditar(
            recurso_tipo="habilidade", recurso_id=habilidade.id, detalhes={"campos": alterados}
        )
    return _habilidade(habilidade)
