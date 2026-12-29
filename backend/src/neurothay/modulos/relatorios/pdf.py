"""PDF do relatório: HTML (Jinja2) com gráficos SVG (matplotlib), renderizado pelo WeasyPrint.

Roda só no worker (e nos seeds). WeasyPrint e matplotlib são importados dentro das funções: a
API não precisa das bibliotecas nativas do WeasyPrint (Pango, HarfBuzz, fontconfig), que no
Windows vêm de ``infra/scripts/windows/instalar-gtk.ps1`` (``WEASYPRINT_DLL_DIRECTORIES``).

O PDF só **apresenta** o que o profissional escreveu e os números das sessões (médias,
séries, frequência): nenhuma frase é gerada pelo sistema.
"""

import base64
import io
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from neurothay.modulos.relatorios.esquemas import Secao
from neurothay.modulos.sessoes.servico import Evolucao

if TYPE_CHECKING:
    from matplotlib.figure import Figure

PROFISSOES: Final = {
    "psicologia": "Psicologia",
    "fonoaudiologia": "Fonoaudiologia",
    "terapia_ocupacional": "Terapia ocupacional",
    "fisioterapia": "Fisioterapia",
    "psicopedagogia": "Psicopedagogia",
    "analise_do_comportamento": "Análise do comportamento",
}
_STATUS: Final = {
    "em_andamento": "Em andamento",
    "alcancado": "Alcançado",
    "suspenso": "Suspenso",
    "reavaliar": "Reavaliar",
}
_ACENTO: Final = "#2b6776"
_COMPARACAO: Final = "#b8860b"
_GRADE: Final = "#e2dfd8"
_TEXTO_SUAVE: Final = "#4f5b63"
_PASTA_MODELOS: Final = Path(__file__).parent / "templates"


def fuso(nome: str) -> ZoneInfo:
    return ZoneInfo(nome)


@dataclass(frozen=True)
class DadosPdf:
    titulo: str
    clinica_nome: str
    crianca_nome: str
    data_nascimento: date
    periodo_inicio: date
    periodo_fim: date
    comparacao_inicio: date | None
    comparacao_fim: date | None
    autor_nome: str
    autor_profissao: str
    autor_registro: str
    finalizado_em: datetime
    secoes: Sequence[Secao]
    dados: Evolucao | None


def numero(valor: float | None, casas: int = 1) -> str:
    """Número no formato brasileiro (vírgula decimal); travessão quando não há valor."""
    if valor is None:
        return "—"
    return f"{valor:,.{casas}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def data_br(dia: date | datetime | None) -> str:
    return "" if dia is None else dia.strftime("%d/%m/%Y")


def idade(nascimento: date, em: date) -> str:
    meses = (em.year - nascimento.year) * 12 + em.month - nascimento.month
    if em.day < nascimento.day:
        meses -= 1
    anos, resto = divmod(max(meses, 0), 12)
    partes = [f"{anos} ano{'s' if anos != 1 else ''}"] if anos else []
    if resto or not partes:
        partes.append(f"{resto} {'mês' if resto == 1 else 'meses'}")
    return " e ".join(partes)


def _medida(objetivo: Any) -> str:
    if objetivo.tipo_medida == "escala":
        return f"Escala de {objetivo.escala_min} a {objetivo.escala_max}"
    if objetivo.tipo_medida == "percentual":
        return "Percentual de acertos"
    meta = "" if objetivo.meta_valor is None else f" (meta: {numero(objetivo.meta_valor)})"
    return f"Frequência{meta}"


# ---- Gráficos (SVG em data URI: o WeasyPrint desenha vetores, nítidos em qualquer zoom) ----


def _svg(figura: "Figure") -> str:
    saida = io.BytesIO()
    figura.savefig(saida, format="svg", bbox_inches="tight", metadata={"Date": None})
    return "data:image/svg+xml;base64," + base64.b64encode(saida.getvalue()).decode()


def _eixos(figura: "Figure", titulo_y: str) -> Any:
    eixo = figura.add_subplot()
    eixo.grid(axis="y", color=_GRADE, linewidth=0.8)
    eixo.set_axisbelow(True)
    for lado in ("top", "right"):
        eixo.spines[lado].set_visible(False)
    for lado in ("left", "bottom"):
        eixo.spines[lado].set_color(_GRADE)
    eixo.tick_params(colors=_TEXTO_SUAVE, labelsize=8)
    eixo.set_ylabel(titulo_y, color=_TEXTO_SUAVE, fontsize=8)
    return eixo


def _datas(eixo: Any, periodo: tuple[date, date]) -> None:
    from matplotlib.dates import AutoDateLocator, DateFormatter

    eixo.xaxis.set_major_locator(AutoDateLocator(minticks=3, maxticks=7))  # type: ignore[no-untyped-call]
    eixo.xaxis.set_major_formatter(DateFormatter("%d/%m"))  # type: ignore[no-untyped-call]
    # O eixo cobre o período inteiro do relatório, com uma folga de meio dia de cada lado.
    inicio, fim = (datetime.combine(dia, time()) for dia in periodo)
    eixo.set_xlim(inicio - timedelta(hours=12), fim + timedelta(hours=12))


def grafico_objetivo(objetivo: Any, periodo: tuple[date, date]) -> str | None:
    """Série das medidas do objetivo no período; None sem nenhuma medida."""
    if not objetivo.serie:
        return None
    from matplotlib.figure import Figure

    figura = Figure(figsize=(6.4, 1.9), dpi=96)
    titulo_y = {"escala": "Escala", "percentual": "% de acertos"}.get(
        objetivo.tipo_medida, "Frequência"
    )
    eixo = _eixos(figura, titulo_y)
    datas = [p.data for p in objetivo.serie]
    valores = [p.valor for p in objetivo.serie]
    eixo.plot(datas, valores, color=_ACENTO, marker="o", markersize=4, linewidth=1.6)
    if objetivo.tipo_medida == "escala":
        eixo.set_ylim(objetivo.escala_min - 0.2, objetivo.escala_max + 0.2)
    elif objetivo.tipo_medida == "percentual":
        eixo.set_ylim(-3, 103)
    else:
        teto = max([*valores, objetivo.meta_valor or 0]) * 1.15 or 1
        eixo.set_ylim(0, teto)
        if objetivo.meta_valor:
            eixo.axhline(objetivo.meta_valor, color=_COMPARACAO, linestyle="--", linewidth=1)
    if objetivo.media_comparacao is not None:
        eixo.axhline(
            objetivo.media_comparacao,
            color=_COMPARACAO,
            linestyle=":",
            linewidth=1.2,
            label="Média do período de comparação",
        )
        eixo.legend(fontsize=7, frameon=False, loc="lower right")
    _datas(eixo, periodo)
    return _svg(figura)


def grafico_habilidades(habilidades: Sequence[Any], periodo: tuple[date, date]) -> str | None:
    """Uma linha por habilidade (0 a 100); None sem nenhum ponto."""
    com_pontos = [h for h in habilidades if h.serie]
    if not com_pontos:
        return None
    from matplotlib.figure import Figure

    figura = Figure(figsize=(6.4, 2.3), dpi=96)
    eixo = _eixos(figura, "0 a 100")
    cores = (_ACENTO, _COMPARACAO, "#7a3e6c", "#35527c", "#2a6448", "#85460a")
    for i, h in enumerate(com_pontos):
        eixo.plot(
            [p.data for p in h.serie],
            [p.valor for p in h.serie],
            color=cores[i % len(cores)],
            marker="o",
            markersize=3,
            linewidth=1.4,
            label=h.nome,
        )
    eixo.set_ylim(-3, 103)
    eixo.legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3)
    _datas(eixo, periodo)
    return _svg(figura)


# ---- Montagem do HTML ----


@cache
def _ambiente() -> Environment:
    ambiente = Environment(
        loader=FileSystemLoader(_PASTA_MODELOS),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    ambiente.filters["numero"] = numero
    ambiente.filters["data_br"] = data_br
    return ambiente


def _secoes(dados: DadosPdf) -> list[dict[str, Any]]:
    evolucao = dados.dados
    objetivos = {} if evolucao is None else {o.objetivo_base_id: o for o in evolucao.objetivos}
    periodo = (dados.periodo_inicio, dados.periodo_fim)
    montadas: list[dict[str, Any]] = []
    for secao in dados.secoes:
        item: dict[str, Any] = {"tipo": secao.tipo, "titulo": secao.titulo, "texto": secao.texto}
        if secao.tipo == "objetivo":
            objetivo = objetivos.get(secao.objetivo_base_id or uuid.UUID(int=0))
            if objetivo is not None:
                item["titulo"] = secao.titulo or objetivo.descricao
                item["objetivo"] = objetivo
                item["medida"] = _medida(objetivo)
                item["status"] = _STATUS.get(objetivo.status, objetivo.status)
                item["grafico"] = (
                    grafico_objetivo(objetivo, periodo) if secao.incluir_grafico else None
                )
        elif secao.tipo == "frequencia" and evolucao is not None:
            item["frequencia"] = evolucao.frequencia
        elif secao.tipo == "habilidades" and evolucao is not None:
            item["habilidades"] = evolucao.habilidades
            item["grafico"] = (
                grafico_habilidades(evolucao.habilidades, periodo)
                if secao.incluir_grafico
                else None
            )
        montadas.append(item)
    return montadas


def html(dados: DadosPdf) -> str:
    return (
        _ambiente()
        .get_template("relatorio.html")
        .render(
            d=dados,
            idade=idade(dados.data_nascimento, dados.periodo_fim),
            secoes=_secoes(dados),
            comparacao=dados.comparacao_inicio is not None,
        )
    )


def renderizar(dados: DadosPdf) -> bytes:
    """PDF do relatório (bytes). Síncrono e demorado: chame numa thread."""
    from weasyprint import HTML  # bibliotecas nativas: só no worker

    conteudo: bytes = HTML(string=html(dados), base_url=str(_PASTA_MODELOS)).write_pdf()
    return conteudo
