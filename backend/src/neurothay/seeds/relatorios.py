"""Relatórios de evolução fictícios (etapa 7), nas duas clínicas, para a primeira criança.

* O relatório **liberado** de dezembro (gravado pela carga desde a etapa 2 com o texto
  "Relatório fictício." e um documento sem arquivo) ganha seções escritas como o profissional
  escreveria, os dados do período congelados e, com armazenamento, o **PDF de verdade**,
  gerado na hora pelo mesmo código do worker e gravado na chave do documento (o documento
  passa a ter o SHA-256 e o tamanho reais).
* Um **rascunho** do último trimestre (com comparação com o trimestre anterior), do mesmo
  autor, com a estrutura sugerida e a introdução escrita.

PDF síncrono, e não pela fila: os seeds rodam uma vez, e o relatório liberado precisa do
arquivo para o download no portal funcionar logo depois. Sem armazenamento (testes) ou sem as
bibliotecas nativas do WeasyPrint, o PDF fica para a próxima execução (aviso no stderr).

Idempotente: o relatório de dezembro só é reescrito enquanto o conteúdo é o antigo, o PDF só é
gerado enquanto o documento tem o hash fictício e o rascunho só é criado se não existe.
Funciona em bancos carregados pelas versões anteriores dos seeds.
"""

import asyncio
import hashlib
import json
import sys
import uuid
from datetime import date, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.modulos.relatorios import pdf
from neurothay.modulos.relatorios import servico as relatorios
from neurothay.modulos.relatorios.esquemas import ConteudoRelatorio, Secao
from neurothay.modulos.relatorios.modelos import Documento, Relatorio
from neurothay.modulos.sessoes import servico as sessoes
from neurothay.nucleo.armazenamento import Armazenamento
from neurothay.nucleo.auditoria import Origem
from neurothay.nucleo.autorizacao import PROFISSIONAL, Contexto
from neurothay.nucleo.cifra import CifraCampos
from neurothay.seeds.carga import FUSO_CLINICAS, MARCADOR, ClinicaSeed, id_seed

_CONTEUDO: Final = {"tabela": "relatorios", "coluna": "conteudo_cifrado"}

# Textos do profissional (fictícios) por objetivo, pelo começo da descrição.
_TEXTO_OBJETIVO: Final = {
    "Pedir ajuda": (
        "Usou o cartão de ajuda na maior parte das sessões e, nas últimas semanas, começou a "
        'acompanhar o cartão com a fala "ajuda". Seguimos com a espera de 5 segundos antes '
        "da dica."
    ),
    "Iniciar interação": (
        "Aproximou-se dos colegas com mais frequência nas atividades com temas de interesse. "
        "Ainda precisa de apoio para manter a troca por mais de dois turnos."
    ),
    "Manter-se na atividade": (
        "Com o abafador disponível, permaneceu mais tempo nas atividades em grupo. Retirou o "
        "abafador sozinho quando o ambiente ficou mais calmo."
    ),
    "Vestir camiseta": (
        "Realiza a sequência com apoio verbal; a dificuldade maior continua sendo encontrar a "
        "abertura da manga."
    ),
    "Aguardar a própria vez": (
        "Aguarda a vez em jogos curtos com apoio visual; em jogos longos ainda pede para "
        "jogar antes."
    ),
}
_TEXTO_PADRAO: Final = "Evolução acompanhada nas sessões do período; ver gráfico e médias."


def _texto_objetivo(descricao: str) -> str:
    for inicio, texto in _TEXTO_OBJETIVO.items():
        if descricao.startswith(inicio):
            return texto
    return _TEXTO_PADRAO


def _contexto(
    sessao: AsyncSession, c: ClinicaSeed, hoje: date, profissional_id: uuid.UUID
) -> Contexto:
    """Contexto do autor para montar os dados como a API monta (sem auditoria)."""
    return Contexto(
        usuario_id=id_seed(c.chave, "usuario", c.profissionais[0].chave),
        perfil=PROFISSIONAL,
        clinica_id=id_seed(c.chave, "clinica"),
        sessao=sessao,
        origem=Origem(request_id=uuid.uuid4(), ip=None, user_agent=None),
        acao="seed.relatorio",
        hoje=hoje,
        profissional_id=profissional_id,
        fuso_horario=FUSO_CLINICAS,
    )


async def _dados(
    ctx: Contexto,
    crianca_id: uuid.UUID,
    inicio: date,
    fim: date,
    comparacao: tuple[date, date] | None = None,
) -> sessoes.Evolucao:
    return await sessoes.obter_evolucao(
        ctx,
        crianca_id,
        de=inicio,
        ate=fim,
        comparar_de=comparacao[0] if comparacao else None,
        comparar_ate=comparacao[1] if comparacao else None,
        area_id=None,
        auditar=False,
    )


def _cifrar(
    campos: CifraCampos,
    r: Relatorio,
    conteudo: ConteudoRelatorio,
    dados: sessoes.Evolucao | None = None,
) -> bytes:
    documento = conteudo.model_dump(mode="json", exclude_none=True)
    if dados is not None:
        documento["dados"] = dados.model_dump(mode="json")
    return campos.cifrar(
        r.clinica_id,
        json.dumps(documento, ensure_ascii=False, separators=(",", ":")),
        registro_id=r.id,
        **_CONTEUDO,
    )


def _conteudo_antigo(campos: CifraCampos, r: Relatorio) -> bool:
    """Texto livre das versões anteriores (cifrado ou ainda com o marcador legível)."""
    if r.conteudo_cifrado is None or bytes(r.conteudo_cifrado).startswith(MARCADOR):
        return True
    texto = campos.decifrar(r.clinica_id, bytes(r.conteudo_cifrado), registro_id=r.id, **_CONTEUDO)
    return not texto.startswith("{")


def _escrever(dados: sessoes.Evolucao, introducao: str, conclusao: str) -> ConteudoRelatorio:
    """As seções sugeridas, preenchidas com o texto (fictício) do profissional."""
    secoes: list[Secao] = []
    for secao in relatorios.secoes_iniciais(dados).secoes:
        if secao.tipo == "objetivo":
            texto = _texto_objetivo(secao.titulo or "")
        elif secao.tipo == "frequencia":
            texto = "Frequência regular no período; as faltas foram avisadas com antecedência."
        elif secao.tipo == "habilidades":
            texto = "Habilidades com a média das medidas normalizadas (0 a 100) por sessão."
        else:
            texto = introducao if secao.titulo == "Introdução" else conclusao
        secoes.append(secao.model_copy(update={"texto": texto}))
    return ConteudoRelatorio(secoes=secoes)


async def _gerar_pdf(
    sessao: AsyncSession,
    campos: CifraCampos,
    armazenamento: Armazenamento,
    r: Relatorio,
) -> None:
    documento = await sessao.get(Documento, r.documento_id)
    if (
        documento is None
        or documento.sha256 != hashlib.sha256(f"seed {documento.id}".encode()).digest()
    ):
        return  # já tem o PDF de verdade
    dados = await relatorios.dados_pdf(sessao, campos, r.id)
    assert dados is not None  # noqa: S101 - relatório liberado
    try:
        conteudo = await asyncio.to_thread(pdf.renderizar, dados)
    except OSError as exc:  # bibliotecas nativas do WeasyPrint ausentes
        sys.stderr.write(
            "Aviso: PDF do relatório de demonstração não gerado (bibliotecas do WeasyPrint "
            f"indisponíveis: {exc}). Rode os seeds de novo depois de instalá-las.\n"
        )
        return
    await armazenamento.gravar(documento.chave_objeto, conteudo, tipo=relatorios.TIPO_PDF)
    documento.sha256 = hashlib.sha256(conteudo).digest()
    documento.tamanho_bytes = len(conteudo)
    documento.nome_arquivo = relatorios.nome_arquivo_pdf(r.periodo_inicio, r.periodo_fim)


async def carregar_relatorios(
    sessao: AsyncSession,
    c: ClinicaSeed,
    hoje: date,
    campos: CifraCampos,
    armazenamento: Armazenamento | None,
) -> None:
    crianca = id_seed(c.chave, "crianca", c.criancas[0].chave)
    autor = id_seed(c.chave, "profissional", c.profissionais[0].chave)
    ctx = _contexto(sessao, c, hoje, autor)
    nome = c.criancas[0].nome

    dezembro = await sessao.get(Relatorio, id_seed(c.chave, "relatorio", "dez"))
    if dezembro is not None and _conteudo_antigo(campos, dezembro):
        dados = await _dados(ctx, crianca, dezembro.periodo_inicio, dezembro.periodo_fim)
        conteudo = _escrever(
            dados,
            f"Relatório das sessões de dezembro de 2026 de {nome}, com os objetivos do plano "
            "terapêutico vigente. Dados fictícios de demonstração.",
            "Os objetivos seguem em andamento. Para janeiro, manter os cartões de ajuda à vista "
            "em casa e na escola e combinar com a família a rotina de pausas.",
        )
        dezembro.conteudo_cifrado = _cifrar(campos, dezembro, conteudo, dados)
        await sessao.flush()
    if dezembro is not None and armazenamento is not None:
        await _gerar_pdf(sessao, campos, armazenamento, dezembro)

    rascunho_id = id_seed(c.chave, "relatorio", "rascunho-trimestre")
    if await sessao.scalar(select(Relatorio.id).where(Relatorio.id == rascunho_id)) is None:
        fim = hoje - timedelta(days=1)
        inicio = fim - timedelta(days=89)
        comparacao = (inicio - timedelta(days=90), inicio - timedelta(days=1))
        dados = await _dados(ctx, crianca, inicio, fim, comparacao)
        rascunho = Relatorio(
            id=rascunho_id,
            clinica_id=id_seed(c.chave, "clinica"),
            crianca_id=crianca,
            autor_profissional_id=autor,
            titulo="Relatório de evolução: último trimestre",
            periodo_inicio=inicio,
            periodo_fim=fim,
            comparacao_inicio=comparacao[0],
            comparacao_fim=comparacao[1],
        )
        conteudo = relatorios.secoes_iniciais(dados)
        conteudo.secoes[0] = conteudo.secoes[0].model_copy(
            update={
                "texto": f"Relatório trimestral de {nome}, comparado ao trimestre anterior "
                "(em elaboração)."
            }
        )
        rascunho.conteudo_cifrado = _cifrar(campos, rascunho, conteudo)
        sessao.add(rascunho)
        await sessao.flush()
