"""Painel do operador da plataforma: criar clínicas (com o convite do primeiro gestor) e
alterar o status delas. Roda com o papel ``neurothay_plataforma``, que não tem acesso a
nenhuma tabela clínica (teste 14 de ``docs/06_banco_de_dados.md``).

Os eventos de auditoria do operador ficam sem ``clinica_id`` (a política da plataforma só lê
os eventos sem clínica); a clínica afetada vai em ``recurso_id``.
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.modulos.clinica.esquemas import (
    Clinica,
    CriarClinicaEntrada,
    ListaTermos,
    PaginaClinicas,
    Termo,
    TermoEntrada,
)
from neurothay.modulos.clinica.modelos import Clinica as ClinicaModelo
from neurothay.modulos.clinica.modelos import TermoConsentimento
from neurothay.modulos.identidade import servico as identidade
from neurothay.nucleo.autorizacao import Contexto
from neurothay.nucleo.erros import ErroAplicacao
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
