"""Responsáveis, vínculo com a criança e consentimento (LGPD, art. 14).

* ``representante_legal`` marca quem pode consentir e revogar pela criança; registrar ou
  revogar consentimento exige um vínculo ativo com essa marca.
* O registro feito pela clínica é de termo assinado em papel (``assinatura_digitalizada``) e
  exige o documento digitalizado da criança (``termo_consentimento``, já disponível). O aceite
  eletrônico vem do portal (etapa 7).
* Um consentimento ativo por criança, responsável e finalidade (índice único no banco).
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import or_, select, text

from neurothay.modulos.clinica import servico as clinica
from neurothay.modulos.pessoas.comum import R4XX, gravar, gravar_cpf, responsavel
from neurothay.modulos.pessoas.esquemas import (
    Consentimento,
    ConsentimentoEntrada,
    CriancaResponsavel,
    CriancaResponsavelEntrada,
    ListaConsentimentos,
    ListaCriancaResponsaveis,
    Responsavel,
    ResponsavelEntrada,
    RevogacaoEntrada,
    TermoResumo,
    VinculoResponsavelAtualizacao,
)
from neurothay.modulos.pessoas.modelos import Consentimento as ConsentimentoModelo
from neurothay.modulos.pessoas.modelos import CriancaResponsavel as VinculoModelo
from neurothay.modulos.pessoas.modelos import Responsavel as ResponsavelModelo
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.cifra import CifraCampos, obter_cifra_campos
from neurothay.nucleo.erros import ErroAplicacao, documentar_problema, erro_campo

router_familia = APIRouter(tags=["Responsáveis e consentimento"])

Cifra = Annotated[CifraCampos, Depends(obter_cifra_campos)]
CPF_DUPLICADO = "Já existe um responsável com este CPF nesta clínica."
# Documento da criança que comprova o termo assinado (tabela do módulo de documentos).
_EVIDENCIA = text("""
SELECT 1 FROM documentos
 WHERE id = :id AND crianca_id = :crianca_id AND categoria = 'termo_consentimento'
   AND status = 'disponivel'
""")


# ---- Responsáveis ----


@router_familia.post(
    "/responsaveis",
    operation_id="criarResponsavel",
    summary="Cadastra responsável",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("CPF já cadastrado"), **R4XX},
)
async def criar_responsavel(
    entrada: ResponsavelEntrada,
    ctx: Annotated[Contexto, exigir_permissao("responsavel.criar")],
    cifra: Cifra,
    resposta: Response,
) -> Responsavel:
    if entrada.nome is None:
        raise erro_campo("nome", "Informe o nome do responsável.")
    novo = ResponsavelModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        nome=entrada.nome,
        email=entrada.email,
        telefone=entrada.telefone,
    )
    gravar_cpf(cifra, novo, "responsaveis", entrada.cpf)
    await gravar(ctx.sessao, CPF_DUPLICADO, novo)
    await ctx.auditar(recurso_tipo="responsavel", recurso_id=novo.id)
    resposta.headers["Location"] = f"/v1/responsaveis/{novo.id}"
    return responsavel(novo, cifra)


@router_familia.patch(
    "/responsaveis/{id}",
    operation_id="atualizarResponsavel",
    summary="Atualiza contato do responsável",
    responses={409: documentar_problema("CPF já cadastrado"), **R4XX},
)
async def atualizar_responsavel(
    id: uuid.UUID,
    entrada: ResponsavelEntrada,
    ctx: Annotated[Contexto, exigir_permissao("responsavel.atualizar")],
    cifra: Cifra,
) -> Responsavel:
    alvo = await ctx.sessao.scalar(
        select(ResponsavelModelo).where(ResponsavelModelo.id == id).with_for_update()
    )
    if alvo is None:
        raise ErroAplicacao(404)
    campos = entrada.model_fields_set
    if "nome" in campos:
        if entrada.nome is None:
            raise erro_campo("nome", "O campo não aceita nulo.")
        alvo.nome = entrada.nome
    if "email" in campos:
        alvo.email = entrada.email
    if "telefone" in campos:
        alvo.telefone = entrada.telefone
    if "cpf" in campos:
        gravar_cpf(cifra, alvo, "responsaveis", entrada.cpf)
    await gravar(ctx.sessao, CPF_DUPLICADO, alvo)
    await ctx.auditar(recurso_tipo="responsavel", recurso_id=id)
    return responsavel(alvo, cifra)


# ---- Vínculo com a criança ----


def _vinculo(v: VinculoModelo, r: ResponsavelModelo, cifra: CifraCampos) -> CriancaResponsavel:
    return CriancaResponsavel(
        id=v.id,
        responsavel=responsavel(r, cifra),
        parentesco=v.parentesco,  # type: ignore[arg-type]
        parentesco_descricao=v.parentesco_descricao,
        representante_legal=v.representante_legal,
        pode_acessar_portal=v.pode_acessar_portal,
        inicio=v.inicio,
        fim=v.fim,
    )


def _conferir_parentesco(parentesco: str, descricao: str | None) -> None:
    if parentesco == "outro" and not descricao:
        raise erro_campo("parentesco_descricao", "Descreva o parentesco.")


@router_familia.get(
    "/criancas/{id}/responsaveis",
    operation_id="listarResponsaveisCrianca",
    summary="Responsáveis da criança, parentesco e quem é representante legal",
    responses=R4XX,
)
async def listar_responsaveis(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("crianca.responsavel.listar", EscopoCrianca.EQUIPE)],
    cifra: Cifra,
) -> ListaCriancaResponsaveis:
    linhas = await ctx.sessao.execute(
        select(VinculoModelo, ResponsavelModelo)
        .join(ResponsavelModelo, ResponsavelModelo.id == VinculoModelo.responsavel_id)
        .where(VinculoModelo.crianca_id == id)
        .order_by(
            VinculoModelo.fim.is_not(None),
            VinculoModelo.representante_legal.desc(),
            ResponsavelModelo.nome,
            VinculoModelo.id,
        )
    )
    return ListaCriancaResponsaveis(dados=[_vinculo(v, r, cifra) for v, r in linhas])


@router_familia.post(
    "/criancas/{id}/responsaveis",
    operation_id="vincularResponsavel",
    summary="Vincula responsável à criança",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Responsável já vinculado"), **R4XX},
)
async def vincular_responsavel(
    id: uuid.UUID,
    entrada: CriancaResponsavelEntrada,
    ctx: Annotated[
        Contexto, exigir_permissao("crianca.responsavel.vincular", EscopoCrianca.CLINICA)
    ],
    cifra: Cifra,
) -> CriancaResponsavel:
    alvo = await ctx.sessao.get(ResponsavelModelo, entrada.responsavel_id)
    if alvo is None:
        raise erro_campo("responsavel_id", "Responsável não encontrado nesta clínica.")
    _conferir_parentesco(entrada.parentesco, entrada.parentesco_descricao)
    vinculo = VinculoModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        crianca_id=id,
        responsavel_id=alvo.id,
        parentesco=entrada.parentesco,
        parentesco_descricao=entrada.parentesco_descricao or None,
        representante_legal=entrada.representante_legal,
        pode_acessar_portal=entrada.pode_acessar_portal,
        inicio=ctx.hoje,
    )
    await gravar(ctx.sessao, "O responsável já está vinculado a esta criança.", vinculo)
    await ctx.auditar(
        recurso_tipo="crianca_responsavel",
        recurso_id=vinculo.id,
        crianca_id=id,
        detalhes={
            "responsavel_id": str(alvo.id),
            "representante_legal": vinculo.representante_legal,
            "pode_acessar_portal": vinculo.pode_acessar_portal,
        },
    )
    return _vinculo(vinculo, alvo, cifra)


@router_familia.patch(
    "/crianca-responsaveis/{id}",
    operation_id="atualizarVinculoResponsavel",
    summary="Altera parentesco, representação legal, acesso ao portal ou encerra o vínculo",
    responses=R4XX,
)
async def atualizar_vinculo(
    id: uuid.UUID,
    entrada: VinculoResponsavelAtualizacao,
    ctx: Annotated[Contexto, exigir_permissao("crianca.responsavel.atualizar")],
    cifra: Cifra,
) -> CriancaResponsavel:
    linha = (
        await ctx.sessao.execute(
            select(VinculoModelo, ResponsavelModelo)
            .join(ResponsavelModelo, ResponsavelModelo.id == VinculoModelo.responsavel_id)
            .where(VinculoModelo.id == id)
            .with_for_update(of=VinculoModelo)
        )
    ).one_or_none()
    if linha is None:
        raise ErroAplicacao(404)
    vinculo, alvo = linha
    campos = entrada.model_fields_set
    for obrigatorio in ("parentesco", "representante_legal", "pode_acessar_portal"):
        if obrigatorio in campos and getattr(entrada, obrigatorio) is None:
            raise erro_campo(obrigatorio, "O campo não aceita nulo.")
    if vinculo.fim is not None and campos - {"fim"}:
        raise ErroAplicacao(409, detalhe="O vínculo já foi encerrado.")
    antes = {
        "representante_legal": vinculo.representante_legal,
        "pode_acessar_portal": vinculo.pode_acessar_portal,
        "fim": vinculo.fim.isoformat() if vinculo.fim else None,
    }
    if entrada.parentesco is not None:
        vinculo.parentesco = entrada.parentesco
    if "parentesco_descricao" in campos:
        vinculo.parentesco_descricao = entrada.parentesco_descricao or None
    _conferir_parentesco(vinculo.parentesco, vinculo.parentesco_descricao)
    if entrada.representante_legal is not None:
        vinculo.representante_legal = entrada.representante_legal
    if entrada.pode_acessar_portal is not None:
        vinculo.pode_acessar_portal = entrada.pode_acessar_portal
    if "fim" in campos:
        if entrada.fim is not None and entrada.fim < vinculo.inicio:
            raise erro_campo("fim", "O fim não pode ser anterior ao início.")
        vinculo.fim = entrada.fim
    await gravar(ctx.sessao, "Conflito ao atualizar o vínculo.", vinculo)
    depois = {
        "representante_legal": vinculo.representante_legal,
        "pode_acessar_portal": vinculo.pode_acessar_portal,
        "fim": vinculo.fim.isoformat() if vinculo.fim else None,
    }
    await ctx.auditar(
        recurso_tipo="crianca_responsavel",
        recurso_id=vinculo.id,
        crianca_id=vinculo.crianca_id,
        detalhes={k: {"de": antes[k], "para": v} for k, v in depois.items() if antes[k] != v},
    )
    return _vinculo(vinculo, alvo, cifra)


# ---- Consentimento ----


async def _representante_legal(
    ctx: Contexto, crianca_id: uuid.UUID, responsavel_id: uuid.UUID
) -> bool:
    encontrado = await ctx.sessao.scalar(
        select(VinculoModelo.id).where(
            VinculoModelo.crianca_id == crianca_id,
            VinculoModelo.responsavel_id == responsavel_id,
            VinculoModelo.representante_legal,
            VinculoModelo.inicio <= ctx.hoje,
            or_(VinculoModelo.fim.is_(None), VinculoModelo.fim >= ctx.hoje),
        )
    )
    return encontrado is not None


def _consentimento(c: ConsentimentoModelo, termo: clinica.TermoVigente) -> Consentimento:
    return Consentimento(
        id=c.id,
        crianca_id=c.crianca_id,
        responsavel_id=c.responsavel_id,
        termo=TermoResumo(id=termo.id, finalidade=termo.finalidade, versao=termo.versao),
        meio=c.meio,  # type: ignore[arg-type]
        concedido_em=c.concedido_em,
        revogado_em=c.revogado_em,
        motivo_revogacao=c.motivo_revogacao,
    )


@router_familia.get(
    "/criancas/{id}/consentimentos",
    operation_id="listarConsentimentos",
    summary="Consentimentos (ativos e revogados) da criança",
    responses=R4XX,
)
async def listar_consentimentos(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("consentimento.listar", EscopoCrianca.EQUIPE)],
) -> ListaConsentimentos:
    consentimentos = list(
        await ctx.sessao.scalars(
            select(ConsentimentoModelo)
            .where(ConsentimentoModelo.crianca_id == id)
            .order_by(ConsentimentoModelo.concedido_em.desc(), ConsentimentoModelo.id)
        )
    )
    termos = await clinica.termos_por_id(ctx.sessao, {c.termo_id for c in consentimentos})
    return ListaConsentimentos(
        dados=[_consentimento(c, termos[c.termo_id]) for c in consentimentos]
    )


@router_familia.post(
    "/criancas/{id}/consentimentos",
    operation_id="registrarConsentimento",
    summary="Registra consentimento assinado em papel (com o termo digitalizado)",
    description=(
        "O responsável precisa ser representante legal da criança. Aceite pelo portal usa "
        "`POST /portal/criancas/{id}/consentimentos`."
    ),
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Consentimento já ativo"), **R4XX},
)
async def registrar_consentimento(
    id: uuid.UUID,
    entrada: ConsentimentoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("consentimento.registrar", EscopoCrianca.CLINICA)],
) -> Consentimento:
    if not await _representante_legal(ctx, id, entrada.responsavel_id):
        raise erro_campo("responsavel_id", "O responsável não é representante legal da criança.")
    termo = await clinica.termo_vigente(ctx.sessao, entrada.termo_id)
    if termo is None:
        raise erro_campo("termo_id", "Termo não encontrado ou substituído por versão mais nova.")
    evidencia = await ctx.sessao.scalar(
        _EVIDENCIA, {"id": entrada.evidencia_documento_id, "crianca_id": id}
    )
    if evidencia is None:
        raise erro_campo(
            "evidencia_documento_id", "Envie o termo assinado digitalizado desta criança."
        )
    agora = datetime.now(UTC)
    concedido_em = entrada.concedido_em or agora
    if concedido_em.tzinfo is None or concedido_em > agora:
        raise erro_campo("concedido_em", "Informe data e hora com fuso, até o momento atual.")
    novo = ConsentimentoModelo(
        id=uuid.uuid4(),
        clinica_id=ctx.clinica,
        crianca_id=id,
        responsavel_id=entrada.responsavel_id,
        termo_id=termo.id,
        finalidade=termo.finalidade,
        meio="assinatura_digitalizada",
        concedido_em=concedido_em,
        evidencia_documento_id=entrada.evidencia_documento_id,
        registrado_por_usuario_id=ctx.usuario_id,
    )
    await gravar(
        ctx.sessao,
        "Já existe um consentimento ativo deste responsável para esta finalidade.",
        novo,
    )
    await ctx.auditar(
        recurso_tipo="consentimento",
        recurso_id=novo.id,
        crianca_id=id,
        detalhes={"finalidade": termo.finalidade, "versao": termo.versao},
    )
    return _consentimento(novo, termo)


@router_familia.post(
    "/consentimentos/{id}/revogar",
    operation_id="registrarRevogacao",
    summary="Registra revogação comunicada à clínica fora do portal",
    responses={409: documentar_problema("Consentimento já revogado"), **R4XX},
)
async def registrar_revogacao(
    id: uuid.UUID,
    entrada: RevogacaoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("consentimento.revogar")],
) -> Consentimento:
    alvo = await ctx.sessao.scalar(
        select(ConsentimentoModelo).where(ConsentimentoModelo.id == id).with_for_update()
    )
    if alvo is None:
        raise ErroAplicacao(404)
    if alvo.revogado_em is not None:
        raise ErroAplicacao(409, detalhe="O consentimento já foi revogado.")
    if entrada.responsavel_id is None:
        raise erro_campo("responsavel_id", "Informe o representante legal que pediu a revogação.")
    if not await _representante_legal(ctx, alvo.crianca_id, entrada.responsavel_id):
        raise erro_campo("responsavel_id", "O responsável não é representante legal da criança.")
    alvo.revogado_em = max(datetime.now(UTC), alvo.concedido_em)
    alvo.revogado_por_responsavel_id = entrada.responsavel_id
    alvo.motivo_revogacao = entrada.motivo or None
    await gravar(ctx.sessao, "Conflito ao revogar o consentimento.", alvo)
    await ctx.auditar(
        recurso_tipo="consentimento",
        recurso_id=alvo.id,
        crianca_id=alvo.crianca_id,
        detalhes={"finalidade": alvo.finalidade},
    )
    termos = await clinica.termos_por_id(ctx.sessao, {alvo.termo_id})
    return _consentimento(alvo, termos[alvo.termo_id])
