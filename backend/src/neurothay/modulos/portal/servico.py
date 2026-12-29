"""Família (visão da equipe) e portal dos responsáveis (``docs/00_requisitos.md``, módulo 6).

Regra central do portal: **o responsável só vê o que foi liberado**. A RLS isola a clínica;
quem é responsável de qual criança é regra deste serviço e da dependency de autorização
(escopo ``PROPRIA``: vínculo vigente em ``crianca_responsavel`` com ``pode_acessar_portal``):

* crianças: só as de vínculo vigente com acesso ao portal;
* agenda: os atendimentos da criança, sem justificativa, sala nem quem alterou;
* evolução: só os objetivos cuja versão publicada mais recente o profissional marcou como
  ``visivel_responsaveis`` (``docs/06_banco_de_dados.md``, seção 6.6, questão 4);
* relatórios: só ``liberado_responsaveis`` (módulo ``relatorios``);
* atividades para casa: só ``publicada`` (rascunho e encerrada não aparecem);
* comunicados: só publicados, endereçados ao responsável e ainda ligados a um vínculo vigente;
* observações: o responsável vê e retira só as próprias; a equipe vê as não retiradas.

Nomes de crianças, profissionais e responsáveis vêm por SQL só de leitura; nenhum modelo de
outro módulo é importado (``docs/05_arquitetura.md``, seção 5.4).
"""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import Any, Final

from sqlalchemy import TextClause, bindparam, text

from neurothay.config import Config
from neurothay.modulos.portal import emails
from neurothay.modulos.portal.esquemas import (
    AgendamentoPortal,
    AtividadeCasa,
    AtividadeCasaAtualizacao,
    AtividadeCasaEntrada,
    AutorObservacao,
    Comunicado,
    ComunicadoEntrada,
    ComunicadoRecebido,
    CriancaPortal,
    InicioPortal,
    ListaAgendamentosPortal,
    ListaAtividades,
    ListaCriancasPortal,
    Novidades,
    Observacao,
    ObservacaoEntrada,
    PaginaComunicados,
    PaginaComunicadosRecebidos,
    PaginaObservacoes,
)
from neurothay.modulos.portal.modelos import (
    AtividadeCasa as AtividadeCasaModelo,
)
from neurothay.modulos.portal.modelos import (
    Comunicado as ComunicadoModelo,
)
from neurothay.modulos.portal.modelos import (
    ComunicadoCrianca,
    ObservacaoResponsavel,
)
from neurothay.modulos.relatorios import servico as relatorios
from neurothay.modulos.sessoes import servico as sessoes
from neurothay.modulos.sessoes.esquemas import Evolucao
from neurothay.nucleo.armazenamento import Armazenamento, UrlAssinada
from neurothay.nucleo.autorizacao import GESTOR, PROFISSIONAL, RECEPCAO, AcessoNegado, Contexto
from neurothay.nucleo.banco import Engines, sessao_clinica
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.email import EnviadorEmail
from neurothay.nucleo.erros import ErroAplicacao, erro_campo
from neurothay.nucleo.fila import enfileirar
from neurothay.nucleo.paginacao import Cursores, Paginacao

TAREFA_EMAIL_COMUNICADO: Final = "enviar_email_comunicado"
# "Novidades" do início do portal: relatórios liberados e atividades publicadas nos últimos
# 30 dias (o MVP não guarda o que o responsável já abriu; comunicados têm leitura própria).
JANELA_NOVIDADES: Final = timedelta(days=30)
# Agenda do portal sem período: 30 dias para trás e 90 para a frente; no máximo 1 ano.
AGENDA_PASSADO: Final = timedelta(days=30)
AGENDA_FUTURO: Final = timedelta(days=90)
AGENDA_MAXIMO: Final = timedelta(days=366)
# Evolução do portal sem período: os últimos 90 dias.
EVOLUCAO_PADRAO: Final = timedelta(days=90)

_TEXTO_OBSERVACAO: Final = {"tabela": "observacoes_responsaveis", "coluna": "texto_cifrado"}

# Vínculo vigente com acesso ao portal (mesma regra do escopo PROPRIA da autorização).
_VIGENTE = "cr.pode_acessar_portal AND cr.inicio <= :hoje AND (cr.fim IS NULL OR cr.fim >= :hoje)"


def _inicio_do_dia(dia: date, ctx: Contexto) -> datetime:
    return datetime.combine(dia, time(0), tzinfo=ctx.fuso)


def _pagina(
    linhas: Sequence[Any], limite: int, cursores: Cursores, campo: str
) -> tuple[Sequence[Any], Paginacao]:
    if len(linhas) <= limite:
        return linhas, Paginacao(proximo_cursor=None)
    linhas = linhas[:limite]
    ultima = linhas[-1]
    return linhas, Paginacao(proximo_cursor=cursores.codificar(getattr(ultima, campo), ultima.id))


# ---- Recursos do caminho (a dependency acha a criança dona; None = 404) ----


def crianca_da_atividade(_parametros: Any) -> TextClause:
    return text("SELECT crianca_id FROM atividades_casa WHERE id = :id")


def crianca_do_relatorio_liberado(_parametros: Any) -> TextClause:
    return text(
        "SELECT crianca_id FROM relatorios WHERE id = :id AND status = 'liberado_responsaveis'"
    )


def crianca_da_observacao(_parametros: Any) -> TextClause:
    return text(
        "SELECT crianca_id FROM observacoes_responsaveis WHERE id = :id AND removida_em IS NULL"
    )


# ---- Atividades para casa ----

_ATIVIDADES = """
SELECT a.id, a.crianca_id, a.titulo, a.instrucoes, a.frequencia_sugerida, a.objetivo_id,
       a.material_documento_id, p.nome AS profissional_nome, a.status, a.publicada_em
  FROM atividades_casa a JOIN profissionais p ON p.id = a.profissional_id
"""


def _atividade(linha: Any) -> AtividadeCasa:
    return AtividadeCasa.model_validate(linha, from_attributes=True)


async def _uma_atividade(ctx: Contexto, atividade_id: uuid.UUID) -> AtividadeCasa:
    linha = (
        await ctx.sessao.execute(text(_ATIVIDADES + " WHERE a.id = :id"), {"id": atividade_id})
    ).one()
    return _atividade(linha)


async def _validar_vinculos_atividade(
    ctx: Contexto,
    crianca_id: uuid.UUID,
    objetivo_id: uuid.UUID | None,
    material_documento_id: uuid.UUID | None,
) -> None:
    if objetivo_id is not None and not await ctx.sessao.scalar(
        text("SELECT 1 FROM objetivos WHERE id = :id AND crianca_id = :crianca_id"),
        {"id": objetivo_id, "crianca_id": crianca_id},
    ):
        raise erro_campo("objetivo_id", "Objetivo não encontrado no plano desta criança.")
    if material_documento_id is not None and not await ctx.sessao.scalar(
        text(
            "SELECT 1 FROM documentos WHERE id = :id AND crianca_id = :crianca_id"
            " AND status = 'disponivel'"
        ),
        {"id": material_documento_id, "crianca_id": crianca_id},
    ):
        raise erro_campo("material_documento_id", "Documento não encontrado para esta criança.")


async def listar_atividades(
    ctx: Contexto, crianca_id: uuid.UUID, status: str | None
) -> ListaAtividades:
    condicoes = ["a.crianca_id = :crianca_id"]
    parametros: dict[str, Any] = {"crianca_id": crianca_id}
    if status is not None:
        condicoes.append("a.status = :status")
        parametros["status"] = status
    sql = _ATIVIDADES + " WHERE " + " AND ".join(condicoes) + " ORDER BY a.criado_em DESC, a.id"
    linhas = (await ctx.sessao.execute(text(sql), parametros)).all()
    return ListaAtividades(dados=[_atividade(linha) for linha in linhas])


async def criar_atividade(
    ctx: Contexto, crianca_id: uuid.UUID, entrada: AtividadeCasaEntrada
) -> AtividadeCasa:
    assert ctx.profissional_id is not None  # noqa: S101 - escopo EQUIPE garante
    await _validar_vinculos_atividade(
        ctx, crianca_id, entrada.objetivo_id, entrada.material_documento_id
    )
    nova_id = uuid.uuid4()
    ctx.sessao.add(
        AtividadeCasaModelo(
            id=nova_id,
            clinica_id=ctx.clinica,
            crianca_id=crianca_id,
            profissional_id=ctx.profissional_id,
            objetivo_id=entrada.objetivo_id,
            titulo=entrada.titulo,
            instrucoes=entrada.instrucoes,
            frequencia_sugerida=entrada.frequencia_sugerida,
            material_documento_id=entrada.material_documento_id,
            status="rascunho",
        )
    )
    await ctx.sessao.flush()
    await ctx.auditar(recurso_tipo="atividade_casa", recurso_id=nova_id, crianca_id=crianca_id)
    return await _uma_atividade(ctx, nova_id)


# Mudanças de status permitidas: publicar o rascunho e encerrar a publicada.
_TRANSICOES: Final = {("rascunho", "publicada"), ("publicada", "encerrada")}


async def atualizar_atividade(
    ctx: Contexto, atividade_id: uuid.UUID, entrada: AtividadeCasaAtualizacao
) -> AtividadeCasa:
    atividade = await ctx.sessao.get(AtividadeCasaModelo, atividade_id, with_for_update=True)
    assert atividade is not None  # noqa: S101 - a dependency achou a atividade
    if atividade.status == "encerrada":
        raise ErroAplicacao(
            409, codigo="atividade_encerrada", detalhe="Atividade encerrada não pode mudar."
        )
    enviados = entrada.model_fields_set
    for campo in ("titulo", "instrucoes"):
        if campo in enviados and getattr(entrada, campo) is None:
            raise erro_campo(campo, "Campo obrigatório.")
    await _validar_vinculos_atividade(
        ctx,
        atividade.crianca_id,
        entrada.objetivo_id if "objetivo_id" in enviados else None,
        entrada.material_documento_id if "material_documento_id" in enviados else None,
    )
    for campo in (
        "titulo",
        "instrucoes",
        "frequencia_sugerida",
        "objetivo_id",
        "material_documento_id",
    ):
        if campo in enviados:
            setattr(atividade, campo, getattr(entrada, campo))
    novo = entrada.status
    detalhes: dict[str, Any] = {"campos": sorted(enviados - {"status"})}
    if novo is not None and novo != atividade.status:
        if (atividade.status, novo) not in _TRANSICOES:
            raise ErroAplicacao(
                409,
                codigo="transicao_invalida",
                detalhe="Só é possível publicar um rascunho ou encerrar uma atividade publicada.",
            )
        agora = await ctx.sessao.scalar(text("SELECT now()"))
        if novo == "publicada":
            atividade.publicada_em = agora
        else:
            atividade.encerrada_em = agora
        detalhes["status"] = novo
        atividade.status = novo
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="atividade_casa",
        recurso_id=atividade_id,
        crianca_id=atividade.crianca_id,
        detalhes=detalhes,
    )
    return await _uma_atividade(ctx, atividade_id)


# ---- Comunicados (equipe) ----

_COMUNICADOS = """
SELECT c.id, c.titulo, c.corpo, c.alcance, c.publicado_em, c.criado_em, u.nome AS autor_nome,
       c.autor_usuario_id,
       coalesce((SELECT array_agg(cc.crianca_id ORDER BY cc.crianca_id)
                   FROM comunicado_criancas cc WHERE cc.comunicado_id = c.id), '{}')
           AS crianca_ids,
       (SELECT count(*) FROM comunicado_destinatarios d WHERE d.comunicado_id = c.id)
           AS destinatarios,
       (SELECT count(*) FROM comunicado_destinatarios d
         WHERE d.comunicado_id = c.id AND d.lido_em IS NOT NULL) AS lidos
  FROM comunicados c JOIN usuarios u ON u.id = c.autor_usuario_id
"""


def _comunicado(linha: Any) -> Comunicado:
    return Comunicado(
        id=linha.id,
        titulo=linha.titulo,
        corpo=linha.corpo,
        alcance=linha.alcance,
        crianca_ids=list(linha.crianca_ids),
        autor_nome=linha.autor_nome,
        publicado_em=linha.publicado_em,
        destinatarios=linha.destinatarios,
        lidos=linha.lidos,
    )


async def _um_comunicado(ctx: Contexto, comunicado_id: uuid.UUID) -> Comunicado:
    linha = (
        await ctx.sessao.execute(text(_COMUNICADOS + " WHERE c.id = :id"), {"id": comunicado_id})
    ).one()
    return _comunicado(linha)


async def listar_comunicados(
    ctx: Contexto, cursores: Cursores, *, limite: int, cursor: str | None
) -> PaginaComunicados:
    """Gestão e recepção veem todos; o profissional, os que ele escreveu."""
    condicoes = ["TRUE"]
    parametros: dict[str, Any] = {"limite": limite + 1}
    if ctx.perfil == PROFISSIONAL:
        condicoes.append("c.autor_usuario_id = :eu")
        parametros["eu"] = ctx.usuario_id
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        condicoes.append("(c.criado_em, c.id) < (:ordem, :ultimo)")
        parametros.update(ordem=ordem, ultimo=ultimo)
    sql = (
        _COMUNICADOS
        + " WHERE "
        + " AND ".join(condicoes)
        + " ORDER BY c.criado_em DESC, c.id DESC LIMIT :limite"
    )
    linhas, paginacao = _pagina(
        (await ctx.sessao.execute(text(sql), parametros)).all(), limite, cursores, "criado_em"
    )
    return PaginaComunicados(dados=[_comunicado(linha) for linha in linhas], paginacao=paginacao)


_NA_EQUIPE = text("""
SELECT crianca_id FROM equipe_crianca
 WHERE crianca_id IN :ids AND profissional_id = :profissional_id
   AND inicio <= :hoje AND (fim IS NULL OR fim >= :hoje)
""").bindparams(bindparam("ids", expanding=True))
_EXISTENTES = text("SELECT id FROM criancas WHERE id IN :ids").bindparams(
    bindparam("ids", expanding=True)
)


async def _exigir_equipe(ctx: Contexto, crianca_ids: Sequence[uuid.UUID]) -> None:
    """Profissional só endereça crianças da própria equipe (403 ``fora_da_equipe``)."""
    if ctx.perfil != PROFISSIONAL:
        return
    na_equipe = set(
        (
            await ctx.sessao.scalars(
                _NA_EQUIPE,
                {
                    "ids": list(crianca_ids),
                    "profissional_id": ctx.profissional_id,
                    "hoje": ctx.hoje,
                },
            )
        ).all()
    )
    for crianca_id in crianca_ids:
        if crianca_id not in na_equipe:
            raise AcessoNegado(
                "fora_da_equipe",
                detalhe="A criança não está na sua equipe.",
                crianca_id=crianca_id,
            )


async def criar_comunicado(ctx: Contexto, entrada: ComunicadoEntrada) -> Comunicado:
    crianca_ids = list(dict.fromkeys(entrada.crianca_ids))
    if entrada.alcance == "todos_responsaveis":
        if ctx.perfil not in {GESTOR, RECEPCAO}:
            raise AcessoNegado(
                detalhe="Só gestão e recepção enviam comunicados a todos os responsáveis."
            )
        if crianca_ids:
            raise erro_campo("crianca_ids", "Não informe crianças para todos os responsáveis.")
    else:
        if not crianca_ids:
            raise erro_campo("crianca_ids", "Escolha ao menos uma criança.")
        existentes = set((await ctx.sessao.scalars(_EXISTENTES, {"ids": crianca_ids})).all())
        if len(existentes) != len(crianca_ids):
            raise erro_campo("crianca_ids", "Criança não encontrada.")
        await _exigir_equipe(ctx, crianca_ids)
    nova_id = uuid.uuid4()
    ctx.sessao.add(
        ComunicadoModelo(
            id=nova_id,
            clinica_id=ctx.clinica,
            autor_usuario_id=ctx.usuario_id,
            titulo=entrada.titulo,
            corpo=entrada.corpo,
            alcance=entrada.alcance,
        )
    )
    await ctx.sessao.flush()
    ctx.sessao.add_all(
        ComunicadoCrianca(clinica_id=ctx.clinica, comunicado_id=nova_id, crianca_id=crianca_id)
        for crianca_id in crianca_ids
    )
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="comunicado",
        recurso_id=nova_id,
        detalhes={"alcance": entrada.alcance, "criancas": len(crianca_ids)},
    )
    return await _um_comunicado(ctx, nova_id)


# Destinatários: um por responsável com usuário do portal e vínculo vigente (com as crianças
# escolhidas, quando o alcance é "criancas_selecionadas"; a primeira delas vai em crianca_id).
_MATERIALIZAR = text(f"""
INSERT INTO comunicado_destinatarios (comunicado_id, responsavel_id, crianca_id)
SELECT DISTINCT ON (cr.responsavel_id) :comunicado_id, cr.responsavel_id,
       CASE WHEN :todos THEN NULL ELSE cr.crianca_id END
  FROM crianca_responsavel cr JOIN responsaveis r ON r.id = cr.responsavel_id
 WHERE r.usuario_id IS NOT NULL AND {_VIGENTE}
   AND (:todos OR cr.crianca_id IN (
        SELECT crianca_id FROM comunicado_criancas WHERE comunicado_id = :comunicado_id))
 ORDER BY cr.responsavel_id, cr.crianca_id
RETURNING id
""")  # noqa: S608 - só fragmentos constantes


async def publicar_comunicado(ctx: Contexto, comunicado_id: uuid.UUID) -> Comunicado:
    comunicado = await ctx.sessao.get(ComunicadoModelo, comunicado_id, with_for_update=True)
    if comunicado is None:
        raise ErroAplicacao(404)
    crianca_ids = list(
        (
            await ctx.sessao.scalars(
                text("SELECT crianca_id FROM comunicado_criancas WHERE comunicado_id = :id"),
                {"id": comunicado_id},
            )
        ).all()
    )
    if ctx.perfil == PROFISSIONAL:
        if comunicado.autor_usuario_id != ctx.usuario_id:
            raise AcessoNegado(
                detalhe="Só quem escreveu o comunicado pode publicá-lo.",
                recurso_tipo="comunicado",
                recurso_id=comunicado_id,
            )
        await _exigir_equipe(ctx, crianca_ids)
    if comunicado.publicado_em is not None:
        raise ErroAplicacao(
            409, codigo="comunicado_publicado", detalhe="O comunicado já foi publicado."
        )
    comunicado.publicado_em = await ctx.sessao.scalar(text("SELECT now()"))
    await ctx.sessao.flush()
    destinatarios = (
        await ctx.sessao.scalars(
            _MATERIALIZAR,
            {
                "comunicado_id": comunicado_id,
                "todos": comunicado.alcance == "todos_responsaveis",
                "hoje": ctx.hoje,
            },
        )
    ).all()
    # Aviso por e-mail na mesma transação (docs/05_arquitetura.md, seção 5.9).
    for destinatario_id in destinatarios:
        await enfileirar(
            ctx.sessao,
            TAREFA_EMAIL_COMUNICADO,
            destinatario_id=destinatario_id,
            clinica_id=ctx.clinica,
        )
    await ctx.auditar(
        recurso_tipo="comunicado",
        recurso_id=comunicado_id,
        detalhes={"destinatarios": len(destinatarios)},
    )
    return await _um_comunicado(ctx, comunicado_id)


_EMAIL_DESTINATARIO = text("""
SELECT u.email, u.status, cl.nome AS clinica
  FROM comunicado_destinatarios d
  JOIN comunicados c ON c.id = d.comunicado_id
  JOIN responsaveis r ON r.id = d.responsavel_id
  JOIN usuarios u ON u.id = r.usuario_id
  JOIN clinicas cl ON cl.id = d.clinica_id
 WHERE d.id = :id AND c.publicado_em IS NOT NULL AND d.lido_em IS NULL
""")


async def enviar_email_comunicado(
    engines: Engines,
    enviador: EnviadorEmail,
    config: Config,
    destinatario_id: uuid.UUID,
    clinica_id: uuid.UUID,
) -> bool:
    """Tarefa do worker: avisa o responsável de um novo comunicado (sem o conteúdo). Já lido
    ou usuário inativo não recebe. Devolve se enviou."""
    async with sessao_clinica(engines.app, clinica_id) as sessao:
        linha = (await sessao.execute(_EMAIL_DESTINATARIO, {"id": destinatario_id})).one_or_none()
        if linha is None or linha.status != "ativo":
            return False
        link = f"{config.frontend_url.rstrip('/')}/portal"
        await enviador.enviar(emails.email_comunicado(linha.email, linha.clinica, link))
    return True


# ---- Observações dos responsáveis ----

_OBSERVACOES = """
SELECT o.id, o.clinica_id, o.crianca_id, o.responsavel_id, r.nome, o.texto_cifrado,
       o.data_referencia, o.criado_em
  FROM observacoes_responsaveis o JOIN responsaveis r ON r.id = o.responsavel_id
"""


def _observacao(linha: Any, cifra: CifraCampos) -> Observacao:
    return Observacao(
        id=linha.id,
        crianca_id=linha.crianca_id,
        autor=AutorObservacao(
            nome=linha.nome, tipo="responsavel", profissao=None, profissional_id=None
        ),
        texto=cifra.decifrar(
            linha.clinica_id, linha.texto_cifrado, registro_id=linha.id, **_TEXTO_OBSERVACAO
        ),
        data_referencia=linha.data_referencia,
        criado_em=linha.criado_em,
        invalidada_em=None,
    )


async def _listar_observacoes(
    ctx: Contexto,
    cifra: CifraCampos,
    cursores: Cursores,
    condicoes: list[str],
    parametros: dict[str, Any],
    *,
    limite: int,
    cursor: str | None,
) -> PaginaObservacoes:
    condicoes = [*condicoes, "o.removida_em IS NULL"]
    parametros = {**parametros, "limite": limite + 1}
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
    linhas, paginacao = _pagina(
        (await ctx.sessao.execute(text(sql), parametros)).all(), limite, cursores, "criado_em"
    )
    return PaginaObservacoes(
        dados=[_observacao(linha, cifra) for linha in linhas], paginacao=paginacao
    )


async def listar_observacoes_equipe(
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
    parametros: dict[str, Any] = {"crianca_id": crianca_id}
    if de is not None:
        condicoes.append("o.data_referencia >= :de")
        parametros["de"] = de
    if ate is not None:
        condicoes.append("o.data_referencia <= :ate")
        parametros["ate"] = ate
    pagina = await _listar_observacoes(
        ctx, cifra, cursores, condicoes, parametros, limite=limite, cursor=cursor
    )
    await ctx.auditar(recurso_tipo="observacao_responsavel", crianca_id=crianca_id)
    return pagina


async def portal_listar_observacoes(
    ctx: Contexto,
    crianca_id: uuid.UUID,
    cifra: CifraCampos,
    cursores: Cursores,
    *,
    limite: int,
    cursor: str | None,
) -> PaginaObservacoes:
    return await _listar_observacoes(
        ctx,
        cifra,
        cursores,
        ["o.crianca_id = :crianca_id", "o.responsavel_id = :eu"],
        {"crianca_id": crianca_id, "eu": ctx.responsavel_id},
        limite=limite,
        cursor=cursor,
    )


async def portal_criar_observacao(
    ctx: Contexto, crianca_id: uuid.UUID, entrada: ObservacaoEntrada, cifra: CifraCampos
) -> Observacao:
    assert ctx.responsavel_id is not None  # noqa: S101 - escopo PROPRIA garante
    data_referencia = entrada.data_referencia or ctx.hoje
    if data_referencia > ctx.hoje:
        raise erro_campo("data_referencia", "A data não pode estar no futuro.")
    nova_id = uuid.uuid4()
    ctx.sessao.add(
        ObservacaoResponsavel(
            id=nova_id,
            clinica_id=ctx.clinica,
            crianca_id=crianca_id,
            responsavel_id=ctx.responsavel_id,
            data_referencia=data_referencia,
            texto_cifrado=cifra.cifrar(
                ctx.clinica, entrada.texto, registro_id=nova_id, **_TEXTO_OBSERVACAO
            ),
        )
    )
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="observacao_responsavel", recurso_id=nova_id, crianca_id=crianca_id
    )
    linha = (
        await ctx.sessao.execute(text(_OBSERVACOES + " WHERE o.id = :id"), {"id": nova_id})
    ).one()
    return _observacao(linha, cifra)


async def portal_retirar_observacao(ctx: Contexto, observacao_id: uuid.UUID) -> None:
    observacao = await ctx.sessao.get(ObservacaoResponsavel, observacao_id, with_for_update=True)
    assert observacao is not None  # noqa: S101 - a dependency achou a observação
    if observacao.responsavel_id != ctx.responsavel_id:
        raise AcessoNegado(
            detalhe="Só quem registrou a observação pode retirá-la.",
            crianca_id=observacao.crianca_id,
            recurso_tipo="observacao_responsavel",
            recurso_id=observacao_id,
        )
    observacao.removida_em = await ctx.sessao.scalar(text("SELECT now()"))
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="observacao_responsavel",
        recurso_id=observacao_id,
        crianca_id=observacao.crianca_id,
    )


# ---- Portal: crianças, início, agenda, evolução, relatórios, atividades, comunicados ----

_CRIANCAS = f"""
SELECT c.id, c.nome, c.nome_preferido, cr.parentesco, cr.representante_legal
  FROM crianca_responsavel cr JOIN criancas c ON c.id = cr.crianca_id
 WHERE cr.responsavel_id = :eu AND {_VIGENTE}
"""  # noqa: S608 - só fragmentos constantes


async def portal_listar_criancas(ctx: Contexto) -> ListaCriancasPortal:
    linhas = await ctx.sessao.execute(
        text(_CRIANCAS + " ORDER BY c.nome, c.id"), {"eu": ctx.responsavel_id, "hoje": ctx.hoje}
    )
    return ListaCriancasPortal(
        dados=[CriancaPortal.model_validate(linha, from_attributes=True) for linha in linhas]
    )


_AGENDA = """
SELECT a.id, a.inicio, a.fim, a.status, p.nome AS profissional_nome, p.profissao
  FROM agendamentos a JOIN profissionais p ON p.id = a.profissional_id
 WHERE a.crianca_id = :crianca_id
"""


async def portal_agenda(
    ctx: Contexto, crianca_id: uuid.UUID, de: date | None, ate: date | None
) -> ListaAgendamentosPortal:
    de = de or ctx.hoje - AGENDA_PASSADO
    ate = ate or ctx.hoje + AGENDA_FUTURO
    if ate < de:
        raise erro_campo("ate", "O fim do período precisa ser igual ou depois do início.")
    if ate - de > AGENDA_MAXIMO:
        raise erro_campo("ate", "O período pode ter no máximo 1 ano.")
    linhas = await ctx.sessao.execute(
        text(_AGENDA + " AND a.inicio >= :de AND a.inicio < :ate ORDER BY a.inicio, a.id"),
        {
            "crianca_id": crianca_id,
            "de": _inicio_do_dia(de, ctx),
            "ate": _inicio_do_dia(ate + timedelta(days=1), ctx),
        },
    )
    return ListaAgendamentosPortal(
        dados=[AgendamentoPortal.model_validate(linha, from_attributes=True) for linha in linhas]
    )


# Comunicados que o responsável enxerga: publicados, endereçados a ele e ainda ligados a um
# vínculo vigente (qualquer criança, para "todos_responsaveis"; uma das escolhidas, senão).
_RECEBIDOS = f"""
SELECT c.id, c.titulo, c.corpo, c.publicado_em, d.crianca_id, d.lido_em, d.id AS destinatario_id
  FROM comunicado_destinatarios d JOIN comunicados c ON c.id = d.comunicado_id
 WHERE d.responsavel_id = :eu AND c.publicado_em IS NOT NULL
   AND EXISTS (
       SELECT 1 FROM crianca_responsavel cr
        WHERE cr.responsavel_id = :eu AND {_VIGENTE}
          AND (c.alcance = 'todos_responsaveis' OR cr.crianca_id IN (
               SELECT cc.crianca_id FROM comunicado_criancas cc WHERE cc.comunicado_id = c.id)))
"""  # noqa: S608 - só fragmentos constantes


async def portal_inicio(ctx: Contexto, crianca_id: uuid.UUID) -> InicioPortal:
    parametros = {"eu": ctx.responsavel_id, "hoje": ctx.hoje, "crianca_id": crianca_id}
    crianca = (
        await ctx.sessao.execute(text(_CRIANCAS + " AND c.id = :crianca_id"), parametros)
    ).one()
    proxima = (
        await ctx.sessao.execute(
            text(
                _AGENDA + " AND a.status = 'agendado' AND a.inicio >= now()"
                " ORDER BY a.inicio, a.id LIMIT 1"
            ),
            {"crianca_id": crianca_id},
        )
    ).one_or_none()
    desde = await ctx.sessao.scalar(text("SELECT now() - :janela"), {"janela": JANELA_NOVIDADES})
    atividades = await ctx.sessao.scalar(
        text(
            "SELECT count(*) FROM atividades_casa WHERE crianca_id = :crianca_id"
            " AND status = 'publicada' AND publicada_em >= :desde"
        ),
        {"crianca_id": crianca_id, "desde": desde},
    )
    nao_lidos = await ctx.sessao.scalar(
        text(f"SELECT count(*) FROM ({_RECEBIDOS}) r WHERE r.lido_em IS NULL"),  # noqa: S608
        parametros,
    )
    await ctx.auditar(recurso_tipo="crianca", recurso_id=crianca_id, crianca_id=crianca_id)
    return InicioPortal(
        crianca=CriancaPortal.model_validate(crianca, from_attributes=True),
        proxima_sessao=None
        if proxima is None
        else AgendamentoPortal.model_validate(proxima, from_attributes=True),
        novidades=Novidades(
            relatorios_novos=await relatorios.contar_liberados_desde(ctx.sessao, crianca_id, desde),
            atividades_novas=atividades or 0,
            comunicados_nao_lidos=nao_lidos or 0,
        ),
    )


async def portal_evolucao(
    ctx: Contexto, crianca_id: uuid.UUID, de: date | None, ate: date | None
) -> Evolucao:
    ate = ate or ctx.hoje
    de = de or ate - EVOLUCAO_PADRAO
    return await sessoes.obter_evolucao(
        ctx,
        crianca_id,
        de=de,
        ate=ate,
        comparar_de=None,
        comparar_ate=None,
        area_id=None,
        somente_visiveis=True,
    )


async def portal_relatorios(
    ctx: Contexto, crianca_id: uuid.UUID
) -> list[relatorios.RelatorioResumo]:
    return await relatorios.listar_liberados(ctx.sessao, crianca_id)


async def portal_baixar_relatorio(
    ctx: Contexto, relatorio_id: uuid.UUID, armazenamento: Armazenamento
) -> UrlAssinada:
    crianca_id, url = await relatorios.url_pdf_liberado(ctx.sessao, armazenamento, relatorio_id)
    await ctx.auditar(recurso_tipo="relatorio", recurso_id=relatorio_id, crianca_id=crianca_id)
    return url


async def portal_atividades(ctx: Contexto, crianca_id: uuid.UUID) -> ListaAtividades:
    linhas = await ctx.sessao.execute(
        text(
            _ATIVIDADES + " WHERE a.crianca_id = :crianca_id AND a.status = 'publicada'"
            " ORDER BY a.publicada_em DESC, a.id"
        ),
        {"crianca_id": crianca_id},
    )
    return ListaAtividades(dados=[_atividade(linha) for linha in linhas])


async def portal_comunicados(
    ctx: Contexto, cursores: Cursores, *, limite: int, cursor: str | None
) -> PaginaComunicadosRecebidos:
    condicoes = ""
    parametros: dict[str, Any] = {"eu": ctx.responsavel_id, "hoje": ctx.hoje, "limite": limite + 1}
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        condicoes = " AND (c.publicado_em, c.id) < (:ordem, :ultimo)"
        parametros.update(ordem=ordem, ultimo=ultimo)
    sql = _RECEBIDOS + condicoes + " ORDER BY c.publicado_em DESC, c.id DESC LIMIT :limite"
    linhas, paginacao = _pagina(
        (await ctx.sessao.execute(text(sql), parametros)).all(), limite, cursores, "publicado_em"
    )
    return PaginaComunicadosRecebidos(
        dados=[ComunicadoRecebido.model_validate(linha, from_attributes=True) for linha in linhas],
        paginacao=paginacao,
    )


async def portal_marcar_lido(ctx: Contexto, comunicado_id: uuid.UUID) -> None:
    """Idempotente: a primeira leitura fica; comunicado que o responsável não enxerga é 404."""
    linha = (
        await ctx.sessao.execute(
            text(_RECEBIDOS + " AND c.id = :id"),
            {"eu": ctx.responsavel_id, "hoje": ctx.hoje, "id": comunicado_id},
        )
    ).one_or_none()
    if linha is None:
        raise ErroAplicacao(404)
    if linha.lido_em is None:
        await ctx.sessao.execute(
            text("UPDATE comunicado_destinatarios SET lido_em = now() WHERE id = :id"),
            {"id": linha.destinatario_id},
        )
