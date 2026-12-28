"""Cadastro de profissionais da clínica: ``/profissionais`` e ``/profissionais/{id}``.

Criar e editar são do gestor; o acesso ao sistema vem depois, pelo convite
(``POST /convites`` com ``profissional_id``). O e-mail é único entre os profissionais da
clínica (é o endereço do convite).
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import and_, or_, select

from neurothay.modulos.pessoas.comum import R4XX
from neurothay.modulos.pessoas.equipe import ProfissionalResumo, profissional_resumo
from neurothay.modulos.pessoas.esquemas import Email, Nome
from neurothay.modulos.pessoas.modelos import Profissional
from neurothay.nucleo.autorizacao import Contexto, exigir_permissao
from neurothay.nucleo.erros import ErroAplicacao, documentar_problema, erro_campo
from neurothay.nucleo.paginacao import (
    LIMITE_PADRAO,
    Cursor,
    Cursores,
    Limite,
    Paginacao,
    obter_cursores,
)

router_profissionais = APIRouter(tags=["Equipe"])

Profissao = Literal[
    "psicologia",
    "fonoaudiologia",
    "terapia_ocupacional",
    "fisioterapia",
    "psicopedagogia",
    "analise_do_comportamento",
    "outra",
]


class PaginaProfissionais(BaseModel):
    dados: list[ProfissionalResumo]
    paginacao: Paginacao


@router_profissionais.get(
    "/profissionais",
    operation_id="listarProfissionais",
    summary="Lista profissionais",
    responses=R4XX,
)
async def listar_profissionais(
    ctx: Annotated[Contexto, exigir_permissao("profissional.listar")],
    cursores: Annotated[Cursores, Depends(obter_cursores)],
    profissao: Annotated[Profissao | None, Query()] = None,
    status: Annotated[Literal["ativo", "inativo"] | None, Query()] = None,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaProfissionais:
    consulta = (
        select(Profissional).order_by(Profissional.criado_em, Profissional.id).limit(limite + 1)
    )
    if profissao is not None:
        consulta = consulta.where(Profissional.profissao == profissao)
    if status is not None:
        consulta = consulta.where(Profissional.status == status)
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        consulta = consulta.where(
            or_(
                Profissional.criado_em > ordem,
                and_(Profissional.criado_em == ordem, Profissional.id > ultimo),
            )
        )
    profissionais = list(await ctx.sessao.scalars(consulta))
    proximo = None
    if len(profissionais) > limite:
        profissionais = profissionais[:limite]
        proximo = cursores.codificar(profissionais[-1].criado_em, profissionais[-1].id)
    return PaginaProfissionais(
        dados=[profissional_resumo(p) for p in profissionais],
        paginacao=Paginacao(proximo_cursor=proximo),
    )


@router_profissionais.get(
    "/profissionais/{id}",
    operation_id="obterProfissional",
    summary="Detalhe do profissional",
    responses=R4XX,
)
async def obter_profissional(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("profissional.ler")],
) -> ProfissionalResumo:
    encontrado = await ctx.sessao.get(Profissional, id)
    if encontrado is None:
        raise ErroAplicacao(404)
    return profissional_resumo(encontrado)


Sigla = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z-]{2,12}$")]
NumeroConselho = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9A-Za-z./-]{1,20}$")
]
Uf = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
Descricao = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ProfissionalEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Nome
    email: Email
    profissao: Profissao
    profissao_descricao: Descricao | None = None
    conselho_sigla: Sigla | None = None
    conselho_numero: NumeroConselho | None = None
    conselho_uf: Uf | None = None
    status: Literal["ativo", "inativo"] = "ativo"


class ProfissionalAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Nome | None = None
    email: Email | None = None
    profissao: Profissao | None = None
    profissao_descricao: Descricao | None = None
    conselho_sigla: Sigla | None = None
    conselho_numero: NumeroConselho | None = None
    conselho_uf: Uf | None = None
    status: Literal["ativo", "inativo"] | None = None


_OBRIGATORIOS = ("nome", "email", "profissao", "status")


def _validar(p: Profissional) -> None:
    """Regras do banco (CHECKs de ``profissionais``) com mensagem por campo."""
    if p.profissao == "outra" and not p.profissao_descricao:
        raise erro_campo("profissao_descricao", "Descreva a profissão quando ela for 'outra'.")
    if (p.conselho_sigla is None) != (p.conselho_numero is None):
        campo = "conselho_numero" if p.conselho_numero is None else "conselho_sigla"
        raise erro_campo(campo, "Sigla e número do conselho andam juntos.")


async def _email_em_uso(ctx: Contexto, email: str, exceto: uuid.UUID | None = None) -> None:
    consulta = select(Profissional.id).where(Profissional.email == email)
    if exceto is not None:
        consulta = consulta.where(Profissional.id != exceto)
    if await ctx.sessao.scalar(consulta.limit(1)) is not None:
        raise ErroAplicacao(409, detalhe="Já existe um profissional com este e-mail.")


@router_profissionais.post(
    "/profissionais",
    operation_id="criarProfissional",
    summary="Cadastra profissional (depois, convite por e-mail)",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("E-mail já cadastrado"), **R4XX},
)
async def criar_profissional(
    entrada: ProfissionalEntrada,
    ctx: Annotated[Contexto, exigir_permissao("profissional.criar")],
    resposta: Response,
) -> ProfissionalResumo:
    profissional = Profissional(id=uuid.uuid4(), clinica_id=ctx.clinica, **entrada.model_dump())
    _validar(profissional)
    await _email_em_uso(ctx, entrada.email)
    ctx.sessao.add(profissional)
    await ctx.sessao.flush()
    await ctx.auditar(recurso_tipo="profissional", recurso_id=profissional.id)
    resposta.headers["Location"] = f"/v1/profissionais/{profissional.id}"
    return profissional_resumo(profissional)


@router_profissionais.patch(
    "/profissionais/{id}",
    operation_id="atualizarProfissional",
    summary="Atualiza profissão, conselho ou status",
    responses={409: documentar_problema("E-mail já cadastrado"), **R4XX},
)
async def atualizar_profissional(
    id: uuid.UUID,
    entrada: ProfissionalAtualizacao,
    ctx: Annotated[Contexto, exigir_permissao("profissional.atualizar")],
) -> ProfissionalResumo:
    profissional = await ctx.sessao.scalar(
        select(Profissional).where(Profissional.id == id).with_for_update()
    )
    if profissional is None:
        raise ErroAplicacao(404)
    enviados = entrada.model_dump(exclude_unset=True)
    for campo in _OBRIGATORIOS:
        if campo in enviados and enviados[campo] is None:
            raise erro_campo(campo, "Campo obrigatório.")
    alterados = sorted(c for c, v in enviados.items() if getattr(profissional, c) != v)
    for campo in alterados:
        setattr(profissional, campo, enviados[campo])
    _validar(profissional)
    if "email" in alterados:
        await _email_em_uso(ctx, profissional.email, exceto=profissional.id)
    if alterados:
        await ctx.sessao.flush()
        await ctx.auditar(
            recurso_tipo="profissional", recurso_id=profissional.id, detalhes={"campos": alterados}
        )
    return profissional_resumo(profissional)
