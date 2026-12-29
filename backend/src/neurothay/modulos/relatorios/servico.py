"""Relatórios de evolução: montagem, edição, finalização com PDF e liberação aos responsáveis.

* **Criar** (profissional da equipe): rascunho de um período, com os **dados** do período
  montados pelo sistema (o mesmo cálculo do painel de evolução: objetivos, medidas, médias,
  habilidades e frequência) e as seções pré-preenchidas (uma por objetivo, frequência,
  habilidades e textos vazios). O sistema nunca escreve conclusão: o texto é do profissional.
* **Editar** só o rascunho (409 ``conflito`` depois), com ``If-Match`` opcional (412). O
  conteúdo (seções) fica cifrado em ``conteudo_cifrado`` (seção 6.10); enquanto rascunho, os
  dados são recalculados a cada leitura.
* **Finalizar** congela seções e dados no conteúdo cifrado e enfileira a geração do PDF **na
  mesma transação** (``docs/05_arquitetura.md``, seção 5.9): sem COMMIT, nenhuma tarefa.
* **PDF** (worker, :func:`gerar_pdf`): HTML (Jinja2) com gráficos SVG (matplotlib) renderizado
  pelo WeasyPrint, gravado em ``clinicas/<clinica_id>/<uuid>`` e ligado ao relatório por um
  registro em ``documentos`` (SHA-256 e tamanho). Idempotente: relatório que já tem PDF não
  gera outro.
* **Liberar** (só o autor, docs/07_api.md, seção 7.11): relatório finalizado com PDF pronto
  passa a ``liberado_responsaveis``, aparece no portal e cada responsável com acesso ao portal
  recebe um aviso por e-mail (uma tarefa por responsável, sem conteúdo clínico).
* **Portal** (módulo ``portal``): :func:`listar_liberados`, :func:`url_pdf_liberado` e
  :func:`contar_liberados_desde` só enxergam relatórios liberados.

Crianças, profissionais e responsáveis são lidos por SQL próprio deste módulo.
"""

import asyncio
import hashlib
import json
import uuid
from datetime import UTC, date, datetime
from typing import Any, Final

from fastapi import Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.config import Config
from neurothay.modulos.plano import servico as plano
from neurothay.modulos.relatorios import emails, pdf
from neurothay.modulos.relatorios.esquemas import (
    ConteudoRelatorio,
    ListaRelatorios,
    Relatorio,
    RelatorioAtualizacao,
    RelatorioEntrada,
    Secao,
)
from neurothay.modulos.relatorios.esquemas import RelatorioResumo as RelatorioResumo
from neurothay.modulos.relatorios.modelos import Documento
from neurothay.modulos.relatorios.modelos import Relatorio as RelatorioModelo
from neurothay.modulos.sessoes import servico as sessoes
from neurothay.modulos.sessoes.servico import Evolucao
from neurothay.nucleo.armazenamento import Armazenamento, UrlAssinada, nova_chave
from neurothay.nucleo.autorizacao import AcessoNegado, Contexto
from neurothay.nucleo.banco import Engines, sessao_clinica
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.email import EnviadorEmail
from neurothay.nucleo.erros import ErroAplicacao, erro_campo
from neurothay.nucleo.fila import FILA_EMAILS, FILA_RELATORIOS, enfileirar

TAREFA_PDF: Final = "gerar_pdf_relatorio"
TAREFA_EMAIL_LIBERADO: Final = "enviar_email_relatorio_liberado"
TIPO_PDF: Final = "application/pdf"
_CONTEUDO: Final = {"tabela": "relatorios", "coluna": "conteudo_cifrado"}


def crianca_do_relatorio(_parametros: Any) -> Any:
    return text("SELECT crianca_id FROM relatorios WHERE id = :id")


def _conflito(detalhe: str) -> ErroAplicacao:
    return ErroAplicacao(409, detalhe=detalhe)


# ---- Conteúdo cifrado: {"secoes": [...], "dados": Evolucao congelada (depois de finalizar)} ----


def _cifrar(
    cifra: CifraCampos,
    clinica_id: uuid.UUID,
    relatorio_id: uuid.UUID,
    conteudo: ConteudoRelatorio,
    dados: Evolucao | None = None,
) -> bytes:
    documento: dict[str, Any] = conteudo.model_dump(mode="json", exclude_none=True)
    if dados is not None:
        documento["dados"] = dados.model_dump(mode="json")
    return cifra.cifrar(
        clinica_id,
        json.dumps(documento, ensure_ascii=False, separators=(",", ":")),
        registro_id=relatorio_id,
        **_CONTEUDO,
    )


def _decifrar(
    cifra: CifraCampos, clinica_id: uuid.UUID, relatorio_id: uuid.UUID, cifrado: bytes | None
) -> tuple[ConteudoRelatorio, Evolucao | None]:
    if cifrado is None:
        return ConteudoRelatorio(secoes=[]), None
    texto = cifra.decifrar(clinica_id, bytes(cifrado), registro_id=relatorio_id, **_CONTEUDO)
    try:
        documento = json.loads(texto)
    except json.JSONDecodeError:
        # Relatório gravado como texto livre (seeds das etapas anteriores): uma seção de texto.
        return ConteudoRelatorio(secoes=[Secao(tipo="texto", texto=texto)]), None
    dados = documento.pop("dados", None)
    return (
        ConteudoRelatorio.model_validate(documento),
        None if dados is None else Evolucao.model_validate(dados),
    )


# ---- Leitura ----

_RESUMO = """
SELECT r.id, r.clinica_id, r.crianca_id, r.autor_profissional_id, r.titulo, r.periodo_inicio,
       r.periodo_fim, r.comparacao_inicio, r.comparacao_fim, r.status, r.finalizado_em,
       r.liberado_em, r.conteudo_cifrado, r.atualizado_em, p.nome AS autor_nome,
       coalesce(d.status = 'disponivel', false) AS pdf_disponivel
  FROM relatorios r
  JOIN profissionais p ON p.id = r.autor_profissional_id
  LEFT JOIN documentos d ON d.id = r.documento_id
"""
_ORDEM = " ORDER BY r.periodo_fim DESC, r.criado_em DESC, r.id"


def _resumo(linha: Any) -> RelatorioResumo:
    return RelatorioResumo(
        id=linha.id,
        titulo=linha.titulo,
        periodo_inicio=linha.periodo_inicio,
        periodo_fim=linha.periodo_fim,
        status=linha.status,
        autor_nome=linha.autor_nome,
        finalizado_em=linha.finalizado_em,
        liberado_em=linha.liberado_em,
        pdf_disponivel=linha.pdf_disponivel,
    )


async def _linha(sessao: AsyncSession, relatorio_id: uuid.UUID) -> Any:
    linha = (
        await sessao.execute(text(_RESUMO + " WHERE r.id = :id"), {"id": relatorio_id})
    ).one_or_none()
    if linha is None:
        raise ErroAplicacao(404)
    return linha


async def _dados_do_periodo(
    ctx: Contexto,
    crianca_id: uuid.UUID,
    inicio: date,
    fim: date,
    comparacao_inicio: date | None,
    comparacao_fim: date | None,
) -> Evolucao:
    return await sessoes.obter_evolucao(
        ctx,
        crianca_id,
        de=inicio,
        ate=fim,
        comparar_de=comparacao_inicio,
        comparar_ate=comparacao_fim,
        area_id=None,
        auditar=False,
    )


async def _montar(ctx: Contexto, linha: Any, cifra: CifraCampos) -> tuple[Relatorio, str]:
    conteudo, congelados = _decifrar(cifra, linha.clinica_id, linha.id, linha.conteudo_cifrado)
    dados = congelados or await _dados_do_periodo(
        ctx,
        linha.crianca_id,
        linha.periodo_inicio,
        linha.periodo_fim,
        linha.comparacao_inicio,
        linha.comparacao_fim,
    )
    relatorio = Relatorio(
        **_resumo(linha).model_dump(),
        crianca_id=linha.crianca_id,
        comparacao_inicio=linha.comparacao_inicio,
        comparacao_fim=linha.comparacao_fim,
        conteudo=conteudo,
        dados=dados,
    )
    return relatorio, plano.etag(linha.atualizado_em)


async def listar(ctx: Contexto, crianca_id: uuid.UUID) -> ListaRelatorios:
    linhas = await ctx.sessao.execute(
        text(_RESUMO + " WHERE r.crianca_id = :crianca_id" + _ORDEM), {"crianca_id": crianca_id}
    )
    return ListaRelatorios(dados=[_resumo(linha) for linha in linhas])


async def obter(
    ctx: Contexto, relatorio_id: uuid.UUID, cifra: CifraCampos
) -> tuple[Relatorio, str]:
    relatorio, versao = await _montar(ctx, await _linha(ctx.sessao, relatorio_id), cifra)
    await ctx.auditar(
        recurso_tipo="relatorio", recurso_id=relatorio_id, crianca_id=relatorio.crianca_id
    )
    return relatorio, versao


# ---- Criar e editar o rascunho ----


def _validar_periodos(entrada: RelatorioEntrada) -> None:
    if entrada.periodo_fim < entrada.periodo_inicio:
        raise erro_campo("periodo_fim", "O fim do período precisa ser igual ou depois do início.")
    if entrada.periodo_fim - entrada.periodo_inicio > sessoes.PERIODO_EVOLUCAO_MAXIMO:
        raise erro_campo("periodo_fim", "O período pode ter no máximo 3 anos.")
    if (entrada.comparacao_inicio is None) != (entrada.comparacao_fim is None):
        raise erro_campo("comparacao_fim", "Informe o início e o fim do período de comparação.")
    if entrada.comparacao_inicio is not None and entrada.comparacao_fim is not None:
        if entrada.comparacao_fim < entrada.comparacao_inicio:
            raise erro_campo(
                "comparacao_fim", "O fim da comparação precisa ser igual ou depois do início."
            )
        if entrada.comparacao_fim - entrada.comparacao_inicio > sessoes.PERIODO_EVOLUCAO_MAXIMO:
            raise erro_campo("comparacao_fim", "O período pode ter no máximo 3 anos.")


def secoes_iniciais(dados: Evolucao) -> ConteudoRelatorio:
    """Estrutura sugerida: os textos ficam vazios para o profissional escrever."""
    secoes = [Secao(tipo="texto", titulo="Introdução", texto="")]
    secoes += [
        Secao(
            tipo="objetivo",
            titulo=o.descricao,
            objetivo_base_id=o.objetivo_base_id,
            incluir_grafico=True,
            texto="",
        )
        for o in dados.objetivos
    ]
    secoes.append(Secao(tipo="frequencia", titulo="Frequência", texto=""))
    if dados.habilidades:
        secoes.append(
            Secao(tipo="habilidades", titulo="Habilidades", incluir_grafico=True, texto="")
        )
    secoes.append(Secao(tipo="texto", titulo="Considerações finais", texto=""))
    return ConteudoRelatorio(secoes=secoes)


def _validar_secoes(conteudo: ConteudoRelatorio, dados: Evolucao) -> None:
    objetivos = {o.objetivo_base_id for o in dados.objetivos}
    for i, secao in enumerate(conteudo.secoes):
        if secao.tipo != "objetivo":
            continue
        campo = f"conteudo.secoes[{i}].objetivo_base_id"
        if secao.objetivo_base_id is None:
            raise erro_campo(campo, "Informe o objetivo da seção.")
        if secao.objetivo_base_id not in objetivos:
            raise erro_campo(campo, "O objetivo não tem dados no período do relatório.")


async def criar(
    ctx: Contexto, crianca_id: uuid.UUID, entrada: RelatorioEntrada, cifra: CifraCampos
) -> Relatorio:
    _validar_periodos(entrada)
    assert ctx.profissional_id is not None  # noqa: S101 - perfil profissional (rota)
    dados = await _dados_do_periodo(
        ctx,
        crianca_id,
        entrada.periodo_inicio,
        entrada.periodo_fim,
        entrada.comparacao_inicio,
        entrada.comparacao_fim,
    )
    relatorio_id = uuid.uuid4()
    ctx.sessao.add(
        RelatorioModelo(
            id=relatorio_id,
            clinica_id=ctx.clinica,
            crianca_id=crianca_id,
            autor_profissional_id=ctx.profissional_id,
            titulo=entrada.titulo,
            periodo_inicio=entrada.periodo_inicio,
            periodo_fim=entrada.periodo_fim,
            comparacao_inicio=entrada.comparacao_inicio,
            comparacao_fim=entrada.comparacao_fim,
            conteudo_cifrado=_cifrar(cifra, ctx.clinica, relatorio_id, secoes_iniciais(dados)),
        )
    )
    await ctx.sessao.flush()
    await ctx.auditar(recurso_tipo="relatorio", recurso_id=relatorio_id, crianca_id=crianca_id)
    relatorio, _ = await _montar(ctx, await _linha(ctx.sessao, relatorio_id), cifra)
    return relatorio


async def _para_alterar(ctx: Contexto, relatorio_id: uuid.UUID) -> RelatorioModelo:
    r = await ctx.sessao.scalar(
        select(RelatorioModelo).where(RelatorioModelo.id == relatorio_id).with_for_update()
    )
    if r is None:  # pragma: no cover - o escopo da rota já conferiu
        raise ErroAplicacao(404)
    return r


async def editar(
    ctx: Contexto,
    relatorio_id: uuid.UUID,
    entrada: RelatorioAtualizacao,
    request: Request,
    cifra: CifraCampos,
) -> tuple[Relatorio, str]:
    r = await _para_alterar(ctx, relatorio_id)
    if r.status != "rascunho":
        raise _conflito("Só o rascunho pode ser editado; o relatório finalizado fica congelado.")
    plano.conferir_if_match(request, plano.etag(r.atualizado_em))
    if entrada.titulo is not None:
        r.titulo = entrada.titulo
    if entrada.conteudo is not None:
        dados = await _dados_do_periodo(
            ctx,
            r.crianca_id,
            r.periodo_inicio,
            r.periodo_fim,
            r.comparacao_inicio,
            r.comparacao_fim,
        )
        _validar_secoes(entrada.conteudo, dados)
        r.conteudo_cifrado = _cifrar(cifra, r.clinica_id, r.id, entrada.conteudo)
    await ctx.sessao.flush()
    await ctx.auditar(
        recurso_tipo="relatorio",
        recurso_id=r.id,
        crianca_id=r.crianca_id,
        detalhes={"titulo": entrada.titulo is not None, "conteudo": entrada.conteudo is not None},
    )
    return await _montar(ctx, await _linha(ctx.sessao, relatorio_id), cifra)


# ---- Finalizar, liberar e baixar ----


async def finalizar(ctx: Contexto, relatorio_id: uuid.UUID, cifra: CifraCampos) -> Relatorio:
    r = await _para_alterar(ctx, relatorio_id)
    if r.status != "rascunho":
        raise _conflito("O relatório já foi finalizado.")
    conteudo, _ = _decifrar(cifra, r.clinica_id, r.id, r.conteudo_cifrado)
    dados = await _dados_do_periodo(
        ctx, r.crianca_id, r.periodo_inicio, r.periodo_fim, r.comparacao_inicio, r.comparacao_fim
    )
    _validar_secoes(conteudo, dados)
    r.conteudo_cifrado = _cifrar(cifra, r.clinica_id, r.id, conteudo, dados)
    r.status = "finalizado"
    r.finalizado_em = datetime.now(UTC)
    await ctx.sessao.flush()
    # Na transação da mudança: se ela for desfeita, a tarefa some junto.
    await enfileirar(
        ctx.sessao,
        TAREFA_PDF,
        fila=FILA_RELATORIOS,
        relatorio_id=r.id,
        clinica_id=r.clinica_id,
    )
    await ctx.auditar(recurso_tipo="relatorio", recurso_id=r.id, crianca_id=r.crianca_id)
    relatorio, _ = await _montar(ctx, await _linha(ctx.sessao, relatorio_id), cifra)
    return relatorio


_DESTINATARIOS = text("""
SELECT DISTINCT cr.responsavel_id
  FROM crianca_responsavel cr
  JOIN responsaveis r ON r.id = cr.responsavel_id
  JOIN vinculos v ON v.usuario_id = r.usuario_id AND v.perfil = 'responsavel'
 WHERE cr.crianca_id = :crianca_id AND cr.pode_acessar_portal
   AND cr.inicio <= :hoje AND (cr.fim IS NULL OR cr.fim >= :hoje)
   AND v.status = 'ativo'
""")


async def liberar(ctx: Contexto, relatorio_id: uuid.UUID, cifra: CifraCampos) -> Relatorio:
    r = await _para_alterar(ctx, relatorio_id)
    if r.autor_profissional_id != ctx.profissional_id:
        raise AcessoNegado(
            detalhe="Só o autor pode liberar o relatório aos responsáveis.",
            crianca_id=r.crianca_id,
            recurso_tipo="relatorio",
            recurso_id=r.id,
        )
    if r.status == "rascunho":
        raise _conflito("Finalize o relatório antes de liberar.")
    if r.status == "liberado_responsaveis":
        raise _conflito("O relatório já foi liberado aos responsáveis.")
    linha = await _linha(ctx.sessao, relatorio_id)
    if not linha.pdf_disponivel:
        raise _conflito("O PDF ainda está sendo gerado; tente de novo em instantes.")
    r.status = "liberado_responsaveis"
    r.liberado_em = datetime.now(UTC)
    r.liberado_por_usuario_id = ctx.usuario_id
    await ctx.sessao.flush()
    destinatarios = (
        await ctx.sessao.scalars(_DESTINATARIOS, {"crianca_id": r.crianca_id, "hoje": ctx.hoje})
    ).all()
    for responsavel_id in destinatarios:
        await enfileirar(
            ctx.sessao,
            TAREFA_EMAIL_LIBERADO,
            fila=FILA_EMAILS,
            relatorio_id=r.id,
            clinica_id=r.clinica_id,
            responsavel_id=responsavel_id,
        )
    await ctx.auditar(
        recurso_tipo="relatorio",
        recurso_id=r.id,
        crianca_id=r.crianca_id,
        detalhes={"avisos": len(destinatarios)},
    )
    relatorio, _ = await _montar(ctx, await _linha(ctx.sessao, relatorio_id), cifra)
    return relatorio


_PDF = text("""
SELECT r.crianca_id, r.status, d.chave_objeto, d.nome_arquivo
  FROM relatorios r
  LEFT JOIN documentos d ON d.id = r.documento_id AND d.status = 'disponivel'
 WHERE r.id = :id
""")


def _url(armazenamento: Armazenamento, linha: Any) -> UrlAssinada:
    return armazenamento.url_download(
        linha.chave_objeto, nome_arquivo=linha.nome_arquivo, tipo=TIPO_PDF
    )


async def url_pdf(
    ctx: Contexto, relatorio_id: uuid.UUID, armazenamento: Armazenamento
) -> UrlAssinada:
    linha = (await ctx.sessao.execute(_PDF, {"id": relatorio_id})).one()
    if linha.chave_objeto is None:
        raise _conflito(
            "O relatório ainda não tem PDF: finalize-o e aguarde a geração."
            if linha.status == "rascunho"
            else "O PDF ainda está sendo gerado; tente de novo em instantes."
        )
    await ctx.auditar(
        recurso_tipo="relatorio", recurso_id=relatorio_id, crianca_id=linha.crianca_id
    )
    return _url(armazenamento, linha)


# ---- Interface do portal (só relatórios liberados aos responsáveis) ----


async def listar_liberados(sessao: AsyncSession, crianca_id: uuid.UUID) -> list[RelatorioResumo]:
    """Relatórios liberados da criança, do mais recente para o mais antigo."""
    linhas = await sessao.execute(
        text(
            _RESUMO
            + " WHERE r.crianca_id = :crianca_id AND r.status = 'liberado_responsaveis'"
            + " ORDER BY r.liberado_em DESC, r.id"
        ),
        {"crianca_id": crianca_id},
    )
    return [_resumo(linha) for linha in linhas]


async def url_pdf_liberado(
    sessao: AsyncSession, armazenamento: Armazenamento, relatorio_id: uuid.UUID
) -> tuple[uuid.UUID, UrlAssinada]:
    """(criança, URL do PDF) de um relatório liberado; 404 se não existe ou não foi liberado."""
    linha = (await sessao.execute(_PDF, {"id": relatorio_id})).one_or_none()
    if linha is None or linha.status != "liberado_responsaveis" or linha.chave_objeto is None:
        raise ErroAplicacao(404)
    return linha.crianca_id, _url(armazenamento, linha)


async def contar_liberados_desde(
    sessao: AsyncSession, crianca_id: uuid.UUID, desde: datetime
) -> int:
    total = await sessao.scalar(
        text(
            "SELECT count(*) FROM relatorios WHERE crianca_id = :crianca_id"
            " AND status = 'liberado_responsaveis' AND liberado_em >= :desde"
        ),
        {"crianca_id": crianca_id, "desde": desde},
    )
    return int(total or 0)


# ---- Worker: PDF e aviso por e-mail ----

_DADOS_PDF = text("""
SELECT r.id, r.clinica_id, r.titulo, r.periodo_inicio, r.periodo_fim, r.comparacao_inicio,
       r.comparacao_fim, r.status, r.finalizado_em, r.conteudo_cifrado, r.documento_id,
       c.nome AS crianca_nome, c.data_nascimento, cl.nome AS clinica_nome, cl.fuso_horario,
       p.nome AS autor_nome, p.profissao, p.profissao_descricao, p.conselho_sigla,
       p.conselho_numero, p.conselho_uf
  FROM relatorios r
  JOIN criancas c ON c.id = r.crianca_id
  JOIN clinicas cl ON cl.id = r.clinica_id
  JOIN profissionais p ON p.id = r.autor_profissional_id
 WHERE r.id = :id
""")


async def dados_pdf(
    sessao: AsyncSession, cifra: CifraCampos, relatorio_id: uuid.UUID
) -> pdf.DadosPdf | None:
    """O que vai no PDF de um relatório finalizado (ou None se ainda é rascunho)."""
    linha = (await sessao.execute(_DADOS_PDF, {"id": relatorio_id})).one_or_none()
    if linha is None or linha.status == "rascunho":
        return None
    conteudo, dados = _decifrar(cifra, linha.clinica_id, linha.id, linha.conteudo_cifrado)
    return pdf.DadosPdf(
        titulo=linha.titulo,
        clinica_nome=linha.clinica_nome,
        crianca_nome=linha.crianca_nome,
        data_nascimento=linha.data_nascimento,
        periodo_inicio=linha.periodo_inicio,
        periodo_fim=linha.periodo_fim,
        comparacao_inicio=linha.comparacao_inicio,
        comparacao_fim=linha.comparacao_fim,
        autor_nome=linha.autor_nome,
        autor_profissao=linha.profissao_descricao or pdf.PROFISSOES.get(linha.profissao, ""),
        autor_registro=" ".join(
            parte
            for parte in (
                linha.conselho_sigla,
                linha.conselho_numero,
                linha.conselho_uf and f"({linha.conselho_uf})",
            )
            if parte
        ),
        finalizado_em=linha.finalizado_em.astimezone(pdf.fuso(linha.fuso_horario)),
        secoes=conteudo.secoes,
        dados=dados,
    )


def nome_arquivo_pdf(periodo_inicio: date, periodo_fim: date) -> str:
    """Nome do arquivo baixado: só o período, nunca o nome da criança."""
    return f"relatorio-evolucao-{periodo_inicio.isoformat()}-a-{periodo_fim.isoformat()}.pdf"


async def gerar_pdf(
    engines: Engines,
    armazenamento: Armazenamento,
    cifra: CifraCampos,
    clinica_id: uuid.UUID,
    relatorio_id: uuid.UUID,
) -> bool:
    """Tarefa do worker. Devolve se gerou um PDF novo (False: já tinha, ou não está pronto).

    Renderiza fora da transação (pode levar segundos), grava o objeto e só então liga o
    documento ao relatório; se outra execução ligou um PDF nesse meio-tempo, apaga o objeto
    recém-gravado em vez de criar um segundo documento.
    """
    async with sessao_clinica(engines.app, clinica_id) as sessao:
        documento_id = await sessao.scalar(
            text("SELECT documento_id FROM relatorios WHERE id = :id"), {"id": relatorio_id}
        )
        dados = None if documento_id is not None else await dados_pdf(sessao, cifra, relatorio_id)
    if dados is None:
        return False
    conteudo = await asyncio.to_thread(pdf.renderizar, dados)
    chave = nova_chave(clinica_id)
    await armazenamento.gravar(chave, conteudo, tipo=TIPO_PDF)
    async with sessao_clinica(engines.app, clinica_id) as sessao:
        r = await sessao.scalar(
            select(RelatorioModelo).where(RelatorioModelo.id == relatorio_id).with_for_update()
        )
        if r is None or r.documento_id is not None:
            await armazenamento.remover(chave)
            return False
        documento = Documento(
            id=uuid.uuid4(),
            clinica_id=clinica_id,
            crianca_id=r.crianca_id,
            categoria="relatorio",
            nome_arquivo=nome_arquivo_pdf(r.periodo_inicio, r.periodo_fim),
            chave_objeto=chave,
            mime_tipo=TIPO_PDF,
            tamanho_bytes=len(conteudo),
            sha256=hashlib.sha256(conteudo).digest(),
            status="disponivel",
        )
        sessao.add(documento)
        await sessao.flush()
        r.documento_id = documento.id
    return True


_AVISO = text("""
SELECT u.email, cl.nome AS clinica_nome
  FROM relatorios rel
  JOIN crianca_responsavel cr ON cr.crianca_id = rel.crianca_id
  JOIN responsaveis r ON r.id = cr.responsavel_id
  JOIN usuarios u ON u.id = r.usuario_id
  JOIN clinicas cl ON cl.id = rel.clinica_id
 WHERE rel.id = :relatorio_id AND rel.status = 'liberado_responsaveis'
   AND cr.responsavel_id = :responsavel_id AND cr.pode_acessar_portal
   AND cr.inicio <= CURRENT_DATE AND (cr.fim IS NULL OR cr.fim >= CURRENT_DATE)
""")


async def enviar_email_liberado(
    engines: Engines,
    enviador: EnviadorEmail,
    config: Config,
    clinica_id: uuid.UUID,
    relatorio_id: uuid.UUID,
    responsavel_id: uuid.UUID,
) -> bool:
    """Tarefa do worker: avisa um responsável (sem conteúdo clínico, só o link do portal).
    Não envia se o vínculo ou o acesso ao portal acabou depois da liberação."""
    async with sessao_clinica(engines.app, clinica_id) as sessao:
        linha = (
            await sessao.execute(
                _AVISO, {"relatorio_id": relatorio_id, "responsavel_id": responsavel_id}
            )
        ).one_or_none()
    if linha is None:
        return False
    link = f"{config.frontend_url.rstrip('/')}/portal/relatorios"
    await enviador.enviar(emails.email_relatorio_liberado(linha.email, linha.clinica_nome, link))
    return True
