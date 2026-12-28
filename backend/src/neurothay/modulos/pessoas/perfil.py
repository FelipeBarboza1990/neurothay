"""Perfil clínico da criança: só o profissional da equipe lê e edita (``x-regra-equipe``).

* ``GET /criancas/{id}/perfil-clinico`` reúne nível de suporte, comunicação, histórico de
  desenvolvimento (cifrado), diagnósticos e itens; a leitura é auditada.
* ``PUT`` salva os campos de ``perfil_crianca`` com ``If-Match`` (ETag do GET).
* Diagnósticos e itens (sensibilidade, interesse, necessidade de adaptação) têm rotas próprias;
  o gatilho ``registrar_alteracao`` guarda cada versão no histórico de alterações.
"""

import uuid
from collections.abc import Mapping
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import TextClause, select, text

from neurothay.modulos.pessoas.comum import R4XX, SEM_VERSAO, conferir_if_match, crianca, etag
from neurothay.modulos.pessoas.esquemas import (
    Diagnostico,
    DiagnosticoEntrada,
    HistoricoDesenvolvimento,
    ItemPerfil,
    ItemPerfilEntrada,
    PerfilClinico,
    PerfilClinicoEntrada,
    TipoItem,
)
from neurothay.modulos.pessoas.modelos import Crianca as CriancaModelo
from neurothay.modulos.pessoas.modelos import (
    CriancaResponsavel,
    Interesse,
    NecessidadeAdaptacao,
    PerfilCrianca,
    SensibilidadeSensorial,
)
from neurothay.modulos.pessoas.modelos import Diagnostico as DiagnosticoModelo
from neurothay.nucleo.autorizacao import Contexto, EscopoCrianca, exigir_permissao
from neurothay.nucleo.cifra import CifraCampos, obter_cifra_campos
from neurothay.nucleo.erros import ErroAplicacao, documentar_problema, erro_campo

router_perfil = APIRouter(tags=["Perfil clínico"])

Cifra = Annotated[CifraCampos, Depends(obter_cifra_campos)]
ModeloItem = type[SensibilidadeSensorial] | type[Interesse] | type[NecessidadeAdaptacao]
ITENS: Final[dict[str, ModeloItem]] = {
    "sensibilidade": SensibilidadeSensorial,
    "interesse": Interesse,
    "necessidade_adaptacao": NecessidadeAdaptacao,
}
# Campos próprios de cada tipo de item (os demais precisam vir vazios).
_CAMPOS_ITEM: Final[dict[str, frozenset[str]]] = {
    "sensibilidade": frozenset({"sistema", "tipo_resposta", "o_que_ajuda", "destaque"}),
    "interesse": frozenset({"observacao"}),
    "necessidade_adaptacao": frozenset({"contexto"}),
}
_TODOS_CAMPOS_ITEM: Final = frozenset().union(*_CAMPOS_ITEM.values())
_HISTORICO: Final = {
    "tabela": "perfil_crianca",
    "coluna": "historico_desenvolvimento_cifrado",
}


def _crianca_do_item(parametros: Mapping[str, Any]) -> TextClause | None:
    modelo = ITENS.get(str(parametros.get("tipo")))
    if modelo is None:
        return None
    return text(f"SELECT crianca_id FROM {modelo.__tablename__} WHERE id = :id")  # noqa: S608


def _crianca_do_diagnostico(_parametros: Mapping[str, Any]) -> TextClause:
    return text("SELECT crianca_id FROM diagnosticos WHERE id = :id")


# ---- Conversões ----


def _diagnostico(d: DiagnosticoModelo) -> Diagnostico:
    return Diagnostico(
        id=d.id,
        descricao=d.descricao,
        cid_versao=d.cid_versao,  # type: ignore[arg-type]
        cid_codigo=d.cid_codigo,
        fonte=d.fonte,  # type: ignore[arg-type]
        informado_por_responsavel_id=d.informado_por_responsavel_id,
        registrado_por_profissional_id=d.registrado_por_profissional_id,
        data_diagnostico=d.data_diagnostico,
        laudo_documento_id=d.laudo_documento_id,
        status=d.status,  # type: ignore[arg-type]
        criado_em=d.criado_em,
    )


def _item(
    tipo: TipoItem, item: SensibilidadeSensorial | Interesse | NecessidadeAdaptacao
) -> ItemPerfil:
    if isinstance(item, SensibilidadeSensorial):
        return ItemPerfil(
            id=item.id,
            tipo=tipo,
            descricao=item.descricao,
            sistema=item.sistema,  # type: ignore[arg-type]
            tipo_resposta=item.tipo_resposta,  # type: ignore[arg-type]
            o_que_ajuda=item.o_que_ajuda,
            destaque=item.destaque,
        )
    if isinstance(item, Interesse):
        return ItemPerfil(
            id=item.id, tipo=tipo, descricao=item.descricao, observacao=item.observacao
        )
    return ItemPerfil(id=item.id, tipo=tipo, descricao=item.descricao, contexto=item.contexto)


def _decifrar_historico(
    cifra: CifraCampos, perfil: PerfilCrianca | None
) -> HistoricoDesenvolvimento | None:
    if perfil is None or perfil.historico_desenvolvimento_cifrado is None:
        return None
    json = cifra.decifrar(
        perfil.clinica_id,
        perfil.historico_desenvolvimento_cifrado,
        registro_id=perfil.id,
        **_HISTORICO,
    )
    return HistoricoDesenvolvimento.model_validate_json(json)


async def _montar(
    ctx: Contexto, cifra: CifraCampos, crianca_id: uuid.UUID
) -> tuple[PerfilClinico, str]:
    sessao = ctx.sessao
    alvo = await sessao.get(CriancaModelo, crianca_id)
    if alvo is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    perfil = await sessao.scalar(
        select(PerfilCrianca).where(PerfilCrianca.crianca_id == crianca_id)
    )
    diagnosticos = await sessao.scalars(
        select(DiagnosticoModelo)
        .where(DiagnosticoModelo.crianca_id == crianca_id)
        .order_by(DiagnosticoModelo.status, DiagnosticoModelo.criado_em, DiagnosticoModelo.id)
    )
    sensibilidades = await sessao.scalars(
        select(SensibilidadeSensorial)
        .where(SensibilidadeSensorial.crianca_id == crianca_id)
        .order_by(
            SensibilidadeSensorial.destaque.desc(),
            SensibilidadeSensorial.criado_em,
            SensibilidadeSensorial.id,
        )
    )
    interesses = await sessao.scalars(
        select(Interesse)
        .where(Interesse.crianca_id == crianca_id)
        .order_by(Interesse.criado_em, Interesse.id)
    )
    adaptacoes = await sessao.scalars(
        select(NecessidadeAdaptacao)
        .where(NecessidadeAdaptacao.crianca_id == crianca_id)
        .order_by(NecessidadeAdaptacao.criado_em, NecessidadeAdaptacao.id)
    )
    resultado = PerfilClinico(
        crianca=crianca(alvo, cifra, ctx.hoje),
        nivel_suporte=perfil.nivel_suporte if perfil else None,
        nivel_suporte_fonte=perfil.nivel_suporte_fonte if perfil else None,  # type: ignore[arg-type]
        comunicacao_tipo=perfil.comunicacao_tipo if perfil else None,  # type: ignore[arg-type]
        comunicacao_descricao=perfil.comunicacao_descricao if perfil else None,
        recursos_comunicacao=list(perfil.recursos_comunicacao) if perfil else [],
        historico_desenvolvimento=_decifrar_historico(cifra, perfil),
        diagnosticos=[_diagnostico(d) for d in diagnosticos],
        sensibilidades=[_item("sensibilidade", s) for s in sensibilidades],
        interesses=[_item("interesse", i) for i in interesses],
        necessidades_adaptacao=[_item("necessidade_adaptacao", n) for n in adaptacoes],
        atualizado_em=perfil.atualizado_em if perfil else None,
    )
    return resultado, etag(perfil.atualizado_em) if perfil else SEM_VERSAO


# ---- Perfil ----


@router_perfil.get(
    "/criancas/{id}/perfil-clinico",
    operation_id="obterPerfilClinico",
    summary=(
        "Visão geral clínica (nível de suporte, comunicação, sensorial, interesses, adaptações, "
        "diagnósticos, histórico)"
    ),
    responses=R4XX,
)
async def obter_perfil(
    id: uuid.UUID,
    ctx: Annotated[Contexto, exigir_permissao("crianca.perfil_clinico.ler", EscopoCrianca.EQUIPE)],
    cifra: Cifra,
    resposta: Response,
) -> PerfilClinico:
    perfil, versao = await _montar(ctx, cifra, id)
    await ctx.auditar(recurso_tipo="perfil_crianca", crianca_id=id)
    resposta.headers["ETag"] = versao
    return perfil


@router_perfil.put(
    "/criancas/{id}/perfil-clinico",
    operation_id="salvarPerfilClinico",
    summary="Salva nível de suporte, comunicação e histórico de desenvolvimento",
    responses={412: documentar_problema("O perfil mudou desde a leitura"), **R4XX},
)
async def salvar_perfil(
    id: uuid.UUID,
    entrada: PerfilClinicoEntrada,
    request: Request,
    ctx: Annotated[
        Contexto, exigir_permissao("crianca.perfil_clinico.salvar", EscopoCrianca.EQUIPE)
    ],
    cifra: Cifra,
    resposta: Response,
) -> PerfilClinico:
    if (entrada.nivel_suporte is None) != (entrada.nivel_suporte_fonte is None):
        campo = "nivel_suporte_fonte" if entrada.nivel_suporte is not None else "nivel_suporte"
        raise erro_campo(campo, "Nível de suporte e fonte vão juntos.")
    perfil = await ctx.sessao.scalar(
        select(PerfilCrianca).where(PerfilCrianca.crianca_id == id).with_for_update()
    )
    conferir_if_match(request, etag(perfil.atualizado_em) if perfil else SEM_VERSAO)
    if perfil is None:
        perfil = PerfilCrianca(id=uuid.uuid4(), clinica_id=ctx.clinica, crianca_id=id)
        ctx.sessao.add(perfil)
    perfil.nivel_suporte = entrada.nivel_suporte
    perfil.nivel_suporte_fonte = entrada.nivel_suporte_fonte
    perfil.nivel_suporte_profissional_id = (
        ctx.profissional_id
        if entrada.nivel_suporte_fonte == "registrado_por_profissional"
        else None
    )
    perfil.comunicacao_tipo = entrada.comunicacao_tipo
    perfil.comunicacao_descricao = entrada.comunicacao_descricao or None
    perfil.recursos_comunicacao = entrada.recursos_comunicacao
    historico = entrada.historico_desenvolvimento
    perfil.historico_desenvolvimento_cifrado = (
        None
        if historico is None
        else cifra.cifrar(
            ctx.clinica,
            historico.model_dump_json(exclude_none=True),
            registro_id=perfil.id,
            **_HISTORICO,
        )
    )
    perfil.atualizado_por_usuario_id = ctx.usuario_id
    await ctx.sessao.flush()
    await ctx.sessao.refresh(perfil)
    await ctx.auditar(recurso_tipo="perfil_crianca", recurso_id=perfil.id, crianca_id=id)
    resultado, versao = await _montar(ctx, cifra, id)
    resposta.headers["ETag"] = versao
    return resultado


# ---- Diagnósticos ----


async def _validar_diagnostico(
    ctx: Contexto, crianca_id: uuid.UUID, entrada: DiagnosticoEntrada
) -> None:
    if (entrada.cid_codigo is None) != (entrada.cid_versao is None):
        raise erro_campo("cid_codigo", "Informe o código e a versão da CID juntos.")
    if entrada.fonte == "registrado_por_profissional":
        if entrada.informado_por_responsavel_id is not None:
            raise erro_campo(
                "informado_por_responsavel_id", "Só para diagnóstico informado pelo responsável."
            )
    elif entrada.informado_por_responsavel_id is not None:
        vinculado = await ctx.sessao.scalar(
            select(CriancaResponsavel.id).where(
                CriancaResponsavel.crianca_id == crianca_id,
                CriancaResponsavel.responsavel_id == entrada.informado_por_responsavel_id,
            )
        )
        if vinculado is None:
            raise erro_campo("informado_por_responsavel_id", "Responsável não vinculado à criança.")
    if entrada.data_diagnostico is not None and entrada.data_diagnostico > ctx.hoje:
        raise erro_campo("data_diagnostico", "A data não pode estar no futuro.")
    if entrada.laudo_documento_id is not None:
        laudo = await ctx.sessao.scalar(
            text(
                "SELECT 1 FROM documentos WHERE id = :id AND crianca_id = :crianca_id"
                " AND status = 'disponivel'"
            ),
            {"id": entrada.laudo_documento_id, "crianca_id": crianca_id},
        )
        if laudo is None:
            raise erro_campo("laudo_documento_id", "Documento não encontrado para esta criança.")


def _aplicar_diagnostico(
    ctx: Contexto, alvo: DiagnosticoModelo, entrada: DiagnosticoEntrada
) -> None:
    alvo.descricao = entrada.descricao
    alvo.cid_versao = entrada.cid_versao
    alvo.cid_codigo = entrada.cid_codigo
    alvo.fonte = entrada.fonte
    alvo.informado_por_responsavel_id = entrada.informado_por_responsavel_id
    alvo.registrado_por_profissional_id = (
        ctx.profissional_id if entrada.fonte == "registrado_por_profissional" else None
    )
    alvo.data_diagnostico = entrada.data_diagnostico
    alvo.laudo_documento_id = entrada.laudo_documento_id
    alvo.status = entrada.status


@router_perfil.post(
    "/criancas/{id}/diagnosticos",
    operation_id="registrarDiagnostico",
    summary="Registra diagnóstico informado pelo responsável ou registrado pelo profissional",
    status_code=status.HTTP_201_CREATED,
    responses=R4XX,
)
async def registrar_diagnostico(
    id: uuid.UUID,
    entrada: DiagnosticoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("diagnostico.registrar", EscopoCrianca.EQUIPE)],
) -> Diagnostico:
    await _validar_diagnostico(ctx, id, entrada)
    novo = DiagnosticoModelo(
        id=uuid.uuid4(), clinica_id=ctx.clinica, crianca_id=id, criado_por_usuario_id=ctx.usuario_id
    )
    _aplicar_diagnostico(ctx, novo, entrada)
    ctx.sessao.add(novo)
    await ctx.sessao.flush()
    await ctx.sessao.refresh(novo)
    await ctx.auditar(
        recurso_tipo="diagnostico",
        recurso_id=novo.id,
        crianca_id=id,
        detalhes={"fonte": novo.fonte},
    )
    return _diagnostico(novo)


@router_perfil.patch(
    "/diagnosticos/{id}",
    operation_id="atualizarDiagnostico",
    summary="Corrige ou inativa diagnóstico (alteração fica no histórico)",
    responses=R4XX,
)
async def atualizar_diagnostico(
    id: uuid.UUID,
    entrada: DiagnosticoEntrada,
    ctx: Annotated[
        Contexto,
        exigir_permissao(
            "diagnostico.atualizar", EscopoCrianca.EQUIPE, recurso=_crianca_do_diagnostico
        ),
    ],
) -> Diagnostico:
    alvo = await ctx.sessao.scalar(
        select(DiagnosticoModelo).where(DiagnosticoModelo.id == id).with_for_update()
    )
    if alvo is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    await _validar_diagnostico(ctx, alvo.crianca_id, entrada)
    _aplicar_diagnostico(ctx, alvo, entrada)
    await ctx.sessao.flush()
    await ctx.sessao.refresh(alvo)
    await ctx.auditar(
        recurso_tipo="diagnostico",
        recurso_id=alvo.id,
        crianca_id=alvo.crianca_id,
        detalhes={"status": alvo.status},
    )
    return _diagnostico(alvo)


# ---- Itens do perfil ----


def _validar_item(entrada: ItemPerfilEntrada) -> None:
    proprios = _CAMPOS_ITEM[entrada.tipo]
    for campo in sorted(_TODOS_CAMPOS_ITEM - proprios):
        if getattr(entrada, campo) is not None:
            raise erro_campo(campo, "Campo não se aplica a este tipo de item.")
    if entrada.tipo == "sensibilidade":
        for campo in ("sistema", "tipo_resposta"):
            if getattr(entrada, campo) is None:
                raise erro_campo(campo, "Obrigatório para sensibilidade.")


def _aplicar_item(
    alvo: SensibilidadeSensorial | Interesse | NecessidadeAdaptacao, entrada: ItemPerfilEntrada
) -> None:
    alvo.descricao = entrada.descricao
    if isinstance(alvo, SensibilidadeSensorial):
        assert entrada.sistema is not None  # noqa: S101 - _validar_item garante
        assert entrada.tipo_resposta is not None  # noqa: S101
        alvo.sistema = entrada.sistema
        alvo.tipo_resposta = entrada.tipo_resposta
        alvo.o_que_ajuda = entrada.o_que_ajuda or None
        alvo.destaque = bool(entrada.destaque)
    elif isinstance(alvo, Interesse):
        alvo.observacao = entrada.observacao or None
    else:
        alvo.contexto = entrada.contexto or None


@router_perfil.post(
    "/criancas/{id}/itens-perfil",
    operation_id="criarItemPerfil",
    summary="Adiciona sensibilidade sensorial, interesse ou necessidade de adaptação",
    status_code=status.HTTP_201_CREATED,
    responses=R4XX,
)
async def criar_item(
    id: uuid.UUID,
    entrada: ItemPerfilEntrada,
    ctx: Annotated[Contexto, exigir_permissao("crianca.item_perfil.criar", EscopoCrianca.EQUIPE)],
) -> ItemPerfil:
    _validar_item(entrada)
    novo = ITENS[entrada.tipo](id=uuid.uuid4(), clinica_id=ctx.clinica, crianca_id=id)
    _aplicar_item(novo, entrada)
    ctx.sessao.add(novo)
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo=novo.__tablename__,
        recurso_id=novo.id,
        crianca_id=id,
        detalhes={"tipo": entrada.tipo},
    )
    return _item(entrada.tipo, novo)


async def _carregar_item(
    ctx: Contexto, tipo: TipoItem, item_id: uuid.UUID
) -> SensibilidadeSensorial | Interesse | NecessidadeAdaptacao:
    modelo = ITENS[tipo]
    alvo = await ctx.sessao.get(modelo, item_id, with_for_update=True)
    if not isinstance(alvo, SensibilidadeSensorial | Interesse | NecessidadeAdaptacao):
        raise ErroAplicacao(404)  # pragma: no cover - o escopo da rota já conferiu
    return alvo


@router_perfil.patch(
    "/itens-perfil/{tipo}/{id}",
    operation_id="atualizarItemPerfil",
    summary="Atualiza item do perfil",
    responses=R4XX,
)
async def atualizar_item(
    tipo: TipoItem,
    id: uuid.UUID,
    entrada: ItemPerfilEntrada,
    ctx: Annotated[
        Contexto,
        exigir_permissao(
            "crianca.item_perfil.atualizar", EscopoCrianca.EQUIPE, recurso=_crianca_do_item
        ),
    ],
) -> ItemPerfil:
    if entrada.tipo != tipo:
        raise erro_campo("tipo", "O tipo do corpo precisa ser o mesmo do caminho.")
    _validar_item(entrada)
    alvo = await _carregar_item(ctx, tipo, id)
    _aplicar_item(alvo, entrada)
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo=alvo.__tablename__,
        recurso_id=alvo.id,
        crianca_id=alvo.crianca_id,
        detalhes={"tipo": tipo},
    )
    return _item(tipo, alvo)


@router_perfil.delete(
    "/itens-perfil/{tipo}/{id}",
    operation_id="removerItemPerfil",
    summary="Remove item do perfil (a versão anterior fica no histórico de alterações)",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=R4XX,
)
async def remover_item(
    tipo: TipoItem,
    id: uuid.UUID,
    ctx: Annotated[
        Contexto,
        exigir_permissao(
            "crianca.item_perfil.remover", EscopoCrianca.EQUIPE, recurso=_crianca_do_item
        ),
    ],
) -> Response:
    alvo = await _carregar_item(ctx, tipo, id)
    await ctx.sessao.delete(alvo)
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo=alvo.__tablename__,
        recurso_id=id,
        crianca_id=alvo.crianca_id,
        detalhes={"tipo": tipo},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
