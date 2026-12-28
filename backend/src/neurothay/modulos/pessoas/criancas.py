"""Cadastro administrativo da criança: ``/criancas`` e ``/criancas/{id}``.

Gestor e recepção cadastram e editam; o profissional só lê as crianças da sua equipe. Nada
aqui é clínico (o perfil clínico fica em ``perfil.py``). O CPF é gravado cifrado, com índice
cego para a busca exata e a unicidade por clínica; a resposta só mostra os 2 últimos dígitos.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import Exists, and_, exists, func, or_, select

from neurothay.modulos.pessoas.comum import (
    R4XX,
    conferir_if_match,
    crianca,
    etag,
    gravar,
    gravar_cpf,
)
from neurothay.modulos.pessoas.esquemas import (
    Crianca,
    CriancaAtualizacao,
    CriancaEntrada,
    PaginaCriancas,
    StatusCrianca,
)
from neurothay.modulos.pessoas.modelos import Crianca as CriancaModelo
from neurothay.modulos.pessoas.modelos import EquipeCrianca
from neurothay.nucleo.autorizacao import PROFISSIONAL, Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.cifra import CifraCampos, cpf_valido, obter_cifra_campos
from neurothay.nucleo.erros import ErroAplicacao, documentar_problema, erro_campo
from neurothay.nucleo.paginacao import LIMITE_PADRAO, Cursor, Cursores, Limite, obter_cursores

router_criancas = APIRouter(tags=["Crianças"])

Cifra = Annotated[CifraCampos, Depends(obter_cifra_campos)]
CPF_DUPLICADO = "Já existe uma criança com este CPF nesta clínica."


def _na_equipe(profissional_id: uuid.UUID | None, hoje: date) -> Exists:
    return exists().where(
        EquipeCrianca.crianca_id == CriancaModelo.id,
        EquipeCrianca.profissional_id == profissional_id,
        EquipeCrianca.inicio <= hoje,
        or_(EquipeCrianca.fim.is_(None), EquipeCrianca.fim >= hoje),
    )


@router_criancas.get(
    "/criancas",
    operation_id="listarCriancas",
    summary="Lista crianças",
    description="Para o perfil Profissional, devolve só as crianças da sua equipe.",
    responses=R4XX,
)
async def listar_criancas(
    ctx: Annotated[Contexto, exigir_permissao("crianca.listar", EscopoCrianca.LISTA)],
    cifra: Cifra,
    cursores: Annotated[Cursores, Depends(obter_cursores)],
    busca: Annotated[str | None, Query(min_length=2, max_length=200)] = None,
    status: Annotated[StatusCrianca | None, Query()] = None,
    profissional_id: Annotated[uuid.UUID | None, Query()] = None,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaCriancas:
    consulta = (
        select(CriancaModelo)
        .where(CriancaModelo.arquivada_em.is_(None))
        .order_by(CriancaModelo.criado_em, CriancaModelo.id)
        .limit(limite + 1)
    )
    if ctx.perfil == PROFISSIONAL:  # x-regra-equipe: só as crianças da sua equipe
        consulta = consulta.where(_na_equipe(ctx.profissional_id, ctx.hoje))
    if profissional_id is not None:
        consulta = consulta.where(_na_equipe(profissional_id, ctx.hoje))
    if status is not None:
        consulta = consulta.where(CriancaModelo.status == status)
    if busca is not None:
        termo = busca.strip()
        if termo.isdigit() and len(termo) == 11:
            if not cpf_valido(termo):
                raise erro_campo("busca", "CPF inválido.")
            consulta = consulta.where(
                CriancaModelo.cpf_indice == cifra.indice_cpf(ctx.clinica, termo)
            )
        else:
            escapado = termo.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            consulta = consulta.where(
                func.lower(CriancaModelo.nome).like(f"%{escapado}%", escape="\\")
            )
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        consulta = consulta.where(
            or_(
                CriancaModelo.criado_em > ordem,
                and_(CriancaModelo.criado_em == ordem, CriancaModelo.id > ultimo),
            )
        )
    criancas = list(await ctx.sessao.scalars(consulta))
    proximo = None
    if len(criancas) > limite:
        criancas = criancas[:limite]
        proximo = cursores.codificar(criancas[-1].criado_em, criancas[-1].id)
    return PaginaCriancas.model_validate(
        {
            "dados": [crianca(c, cifra, ctx.hoje) for c in criancas],
            "paginacao": {"proximo_cursor": proximo},
        }
    )


@router_criancas.post(
    "/criancas",
    operation_id="criarCrianca",
    summary="Cadastra criança (dados administrativos)",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("CPF já cadastrado"), **R4XX},
)
async def criar_crianca(
    entrada: CriancaEntrada,
    ctx: Annotated[Contexto, exigir_permissao("crianca.criar")],
    cifra: Cifra,
    resposta: Response,
) -> Crianca:
    if entrada.data_nascimento > ctx.hoje:
        raise erro_campo("data_nascimento", "A data de nascimento não pode estar no futuro.")
    nova = CriancaModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        nome=entrada.nome,
        nome_preferido=entrada.nome_preferido or None,
        data_nascimento=entrada.data_nascimento,
        sexo=entrada.sexo,
        data_inicio_atendimento=entrada.data_inicio_atendimento,
    )
    gravar_cpf(cifra, nova, "criancas", entrada.cpf)
    await gravar(ctx.sessao, CPF_DUPLICADO, nova)
    await ctx.auditar(recurso_tipo="crianca", recurso_id=nova.id, crianca_id=nova.id)
    resposta.headers["Location"] = f"/v1/criancas/{nova.id}"
    resposta.headers["ETag"] = etag(nova.atualizado_em)
    return crianca(nova, cifra, ctx.hoje)


async def _carregar(ctx: Contexto, crianca_id: uuid.UUID, *, travar: bool = False) -> CriancaModelo:
    consulta = select(CriancaModelo).where(CriancaModelo.id == crianca_id)
    if travar:
        consulta = consulta.with_for_update()
    encontrada = await ctx.sessao.scalar(consulta)
    if encontrada is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    return encontrada


@router_criancas.get(
    "/criancas/{id}",
    operation_id="obterCrianca",
    summary="Dados administrativos da criança",
    responses=R4XX,
)
async def obter_crianca(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("crianca.ler", EscopoCrianca.EQUIPE)],
    cifra: Cifra,
    resposta: Response,
) -> Crianca:
    encontrada = await _carregar(ctx, id)
    await ctx.auditar(recurso_tipo="crianca", recurso_id=id, crianca_id=id)
    resposta.headers["ETag"] = etag(encontrada.atualizado_em)
    return crianca(encontrada, cifra, ctx.hoje)


@router_criancas.patch(
    "/criancas/{id}",
    operation_id="atualizarCrianca",
    summary="Atualiza dados administrativos, encerra ou arquiva o atendimento",
    responses={
        409: documentar_problema("CPF já cadastrado"),
        412: documentar_problema("A criança mudou desde a leitura"),
        **R4XX,
    },
)
async def atualizar_crianca(
    id: uuid.UUID,
    entrada: CriancaAtualizacao,
    request: Request,
    ctx: Annotated[Contexto, exigir_permissao("crianca.atualizar", EscopoCrianca.CLINICA)],
    cifra: Cifra,
    resposta: Response,
) -> Crianca:
    alvo = await _carregar(ctx, id, travar=True)
    conferir_if_match(request, etag(alvo.atualizado_em))
    campos = entrada.model_fields_set
    for obrigatorio in ("nome", "data_nascimento", "sexo", "status", "arquivada"):
        if obrigatorio in campos and getattr(entrada, obrigatorio) is None:
            raise erro_campo(obrigatorio, "O campo não aceita nulo.")
    if entrada.nome is not None:
        alvo.nome = entrada.nome
    if "nome_preferido" in campos:
        alvo.nome_preferido = entrada.nome_preferido or None
    if entrada.data_nascimento is not None:
        if entrada.data_nascimento > ctx.hoje:
            raise erro_campo("data_nascimento", "A data de nascimento não pode estar no futuro.")
        alvo.data_nascimento = entrada.data_nascimento
    if entrada.sexo is not None:
        alvo.sexo = entrada.sexo
    if "cpf" in campos:
        gravar_cpf(cifra, alvo, "criancas", entrada.cpf)
    anterior = alvo.status
    _aplicar_status(ctx, alvo, entrada)
    if entrada.arquivada is not None:
        if entrada.arquivada and alvo.arquivada_em is None:
            if alvo.status != "inativa":
                raise erro_campo("arquivada", "Encerre o atendimento antes de arquivar.")
            alvo.arquivada_em = datetime.now(UTC)
        elif not entrada.arquivada:
            alvo.arquivada_em = None
    await gravar(ctx.sessao, CPF_DUPLICADO, alvo)
    detalhes = {"de": anterior, "para": alvo.status} if anterior != alvo.status else None
    await ctx.auditar(recurso_tipo="crianca", recurso_id=id, crianca_id=id, detalhes=detalhes)
    resposta.headers["ETag"] = etag(alvo.atualizado_em)
    return crianca(alvo, cifra, ctx.hoje)


def _aplicar_status(ctx: Contexto, alvo: CriancaModelo, entrada: CriancaAtualizacao) -> None:
    """Encerrar (inativa, com data e motivo) ou reativar (limpa o encerramento)."""
    campos = entrada.model_fields_set
    novo = entrada.status or alvo.status
    if novo == "ativa":
        if entrada.data_encerramento is not None or entrada.motivo_encerramento is not None:
            raise erro_campo("status", "Só se informa encerramento ao inativar a criança.")
        if alvo.arquivada_em is not None and "arquivada" not in campos:
            raise erro_campo("status", "Desarquive a criança antes de reativar.")
        alvo.status = "ativa"
        alvo.data_encerramento = None
        alvo.motivo_encerramento = None
        return
    alvo.status = "inativa"
    if entrada.data_encerramento is not None:
        alvo.data_encerramento = entrada.data_encerramento
    elif alvo.data_encerramento is None:
        alvo.data_encerramento = ctx.hoje
    if "motivo_encerramento" in campos:
        alvo.motivo_encerramento = entrada.motivo_encerramento or None
    inicio = alvo.data_inicio_atendimento
    if inicio is not None and alvo.data_encerramento < inicio:
        raise erro_campo("data_encerramento", "O encerramento não pode ser anterior ao início.")
