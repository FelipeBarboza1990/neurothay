"""Equipe da criança: quem tem acesso clínico a ela (``equipe_crianca``).

Rotas ``/criancas/{id}/equipe`` e ``/equipe/{id}/encerrar``. A participação vale de
``inicio`` até ``fim`` (inclusive); a regra de acesso que usa esta tabela fica em
``nucleo/autorizacao.py`` (``EscopoCrianca.EQUIPE``).
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from neurothay.modulos.pessoas.modelos import EquipeCrianca, Profissional
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.erros import ErroAplicacao, Respostas, documentar_problema, erro_campo

router_equipe_crianca = APIRouter(tags=["Crianças"])

_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}


class ProfissionalResumo(BaseModel):
    id: uuid.UUID
    nome: str
    email: str
    profissao: Literal[
        "psicologia",
        "fonoaudiologia",
        "terapia_ocupacional",
        "fisioterapia",
        "psicopedagogia",
        "analise_do_comportamento",
        "outra",
    ]
    profissao_descricao: str | None
    conselho_sigla: str | None
    conselho_numero: str | None
    conselho_uf: str | None
    status: Literal["ativo", "inativo"]
    conta_ativa: bool


class MembroEquipe(BaseModel):
    id: uuid.UUID
    profissional: ProfissionalResumo
    funcao: str | None
    inicio: date
    fim: date | None


class ListaEquipe(BaseModel):
    dados: list[MembroEquipe]


class MembroEquipeEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profissional_id: uuid.UUID
    funcao: str | None = Field(default=None, max_length=200)
    inicio: date | None = None


class EncerrarMembroEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fim: date


def profissional_resumo(p: Profissional) -> ProfissionalResumo:
    return ProfissionalResumo(
        id=p.id,
        nome=p.nome,
        email=p.email,
        profissao=p.profissao,  # type: ignore[arg-type]
        profissao_descricao=p.profissao_descricao,
        conselho_sigla=p.conselho_sigla,
        conselho_numero=p.conselho_numero,
        conselho_uf=p.conselho_uf,
        status=p.status,  # type: ignore[arg-type]
        conta_ativa=p.usuario_id is not None,
    )


def _membro(membro: EquipeCrianca, p: Profissional) -> MembroEquipe:
    return MembroEquipe(
        id=membro.id,
        profissional=profissional_resumo(p),
        funcao=membro.funcao,
        inicio=membro.inicio,
        fim=membro.fim,
    )


@router_equipe_crianca.get(
    "/criancas/{id}/equipe",
    operation_id="listarEquipeCrianca",
    summary="Profissionais da equipe da criança",
    responses=_4XX,
)
async def listar_equipe(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("equipe.listar", EscopoCrianca.EQUIPE)],
    incluir_encerrados: Annotated[bool, Query()] = False,
) -> ListaEquipe:
    consulta = (
        select(EquipeCrianca, Profissional)
        .join(Profissional, Profissional.id == EquipeCrianca.profissional_id)
        .where(EquipeCrianca.crianca_id == id)
        .order_by(EquipeCrianca.inicio, Profissional.nome, EquipeCrianca.id)
    )
    if not incluir_encerrados:
        consulta = consulta.where(or_(EquipeCrianca.fim.is_(None), EquipeCrianca.fim >= ctx.hoje))
    linhas = await ctx.sessao.execute(consulta)
    return ListaEquipe(dados=[_membro(m, p) for m, p in linhas])


@router_equipe_crianca.post(
    "/criancas/{id}/equipe",
    operation_id="adicionarMembroEquipe",
    summary="Inclui profissional na equipe (libera o acesso clínico)",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Profissional já está na equipe"), **_4XX},
)
async def adicionar_membro(
    id: uuid.UUID,
    entrada: MembroEquipeEntrada,
    ctx: Annotated[Contexto, exigir_permissao("equipe.incluir", EscopoCrianca.CLINICA)],
) -> MembroEquipe:
    profissional = await ctx.sessao.get(Profissional, entrada.profissional_id)
    if profissional is None or profissional.status != "ativo":
        raise erro_campo("profissional_id", "Profissional ativo não encontrado nesta clínica.")
    inicio = entrada.inicio or ctx.hoje
    aberto = await ctx.sessao.scalar(
        select(EquipeCrianca.id).where(
            EquipeCrianca.crianca_id == id,
            EquipeCrianca.profissional_id == profissional.id,
            or_(EquipeCrianca.fim.is_(None), EquipeCrianca.fim >= inicio),
        )
    )
    if aberto is not None:
        raise ErroAplicacao(409, detalhe="O profissional já está na equipe da criança.")
    membro = EquipeCrianca(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        crianca_id=id,
        profissional_id=profissional.id,
        funcao=entrada.funcao,
        inicio=inicio,
    )
    ctx.sessao.add(membro)
    try:
        async with ctx.sessao.begin_nested():
            await ctx.sessao.flush()
    except IntegrityError as exc:
        raise ErroAplicacao(409, detalhe="O profissional já está na equipe da criança.") from exc
    await ctx.auditar(
        recurso_tipo="equipe_crianca",
        recurso_id=membro.id,
        crianca_id=id,
        detalhes={"profissional_id": str(profissional.id)},
    )
    return _membro(membro, profissional)


@router_equipe_crianca.post(
    "/equipe/{id}/encerrar",
    operation_id="encerrarMembroEquipe",
    summary="Encerra a participação do profissional (o acesso clínico termina na data informada)",
    responses=_4XX,
)
async def encerrar_membro(
    id: uuid.UUID,
    entrada: EncerrarMembroEntrada,
    ctx: Annotated[Contexto, exigir_permissao("equipe.encerrar")],
) -> MembroEquipe:
    linha = (
        await ctx.sessao.execute(
            select(EquipeCrianca, Profissional)
            .join(Profissional, Profissional.id == EquipeCrianca.profissional_id)
            .where(EquipeCrianca.id == id)
            .with_for_update(of=EquipeCrianca)
        )
    ).one_or_none()
    if linha is None:
        raise ErroAplicacao(404)
    membro, profissional = linha
    if membro.fim is not None:
        raise ErroAplicacao(409, detalhe="A participação já foi encerrada.")
    if entrada.fim < membro.inicio:
        raise erro_campo("fim", "O fim não pode ser anterior ao início.")
    membro.fim = entrada.fim
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="equipe_crianca",
        recurso_id=membro.id,
        crianca_id=membro.crianca_id,
        detalhes={"profissional_id": str(profissional.id)},
    )
    return _membro(membro, profissional)
