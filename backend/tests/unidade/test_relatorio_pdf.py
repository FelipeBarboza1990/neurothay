"""HTML do PDF do relatório (sem as bibliotecas nativas: o WeasyPrint só entra no worker)."""

import uuid
from datetime import UTC, date, datetime

from neurothay.modulos.relatorios import pdf
from neurothay.modulos.relatorios.esquemas import Secao
from neurothay.modulos.sessoes.servico import Evolucao

OBJETIVO = uuid.uuid4()


def _evolucao() -> Evolucao:
    serie = [
        {"data": date(2026, 12, d), "valor": v, "sessao_id": uuid.uuid4()}
        for d, v in ((2, 40.0), (9, 55.5), (16, 70.0))
    ]
    return Evolucao.model_validate(
        {
            "periodo": {"de": date(2026, 12, 1), "ate": date(2026, 12, 22)},
            "comparacao": {"de": date(2026, 11, 1), "ate": date(2026, 11, 30)},
            "objetivos": [
                {
                    "objetivo_base_id": OBJETIVO,
                    "objetivo_id": uuid.uuid4(),
                    "descricao": "Pedir ajuda com cartão",
                    "area_id": uuid.uuid4(),
                    "area": "Comunicação",
                    "tipo_medida": "percentual",
                    "escala_min": None,
                    "escala_max": None,
                    "meta_valor": None,
                    "status": "em_andamento",
                    "serie": serie,
                    "media_periodo": 55.17,
                    "media_comparacao": 30.0,
                    "delta": 25.17,
                }
            ],
            "habilidades": [
                {
                    "habilidade_id": uuid.uuid4(),
                    "nome": "Pedir ajuda",
                    "serie": serie,
                    "media_periodo": 55.17,
                    "media_comparacao": None,
                    "delta": None,
                }
            ],
            "frequencia": {
                "previstas": 4,
                "realizadas": 3,
                "faltas": 1,
                "canceladas": 0,
                "taxa_presenca": 75.0,
            },
            "contagem_objetivos": {
                "em_andamento": 1,
                "alcancado": 0,
                "suspenso": 0,
                "reavaliar": 0,
            },
        }
    )


def _dados(secoes: list[Secao], evolucao: Evolucao | None) -> pdf.DadosPdf:
    return pdf.DadosPdf(
        titulo="Relatório & evolução",
        clinica_nome="Clínica <Exemplo>",
        crianca_nome="Lucas F.",
        data_nascimento=date(2019, 8, 14),
        periodo_inicio=date(2026, 12, 1),
        periodo_fim=date(2026, 12, 22),
        comparacao_inicio=date(2026, 11, 1),
        comparacao_fim=date(2026, 11, 30),
        autor_nome="Ana Souza",
        autor_profissao="Fonoaudiologia",
        autor_registro="CRFa 2-00000 (SP)",
        finalizado_em=datetime(2026, 12, 22, 17, tzinfo=UTC),
        secoes=secoes,
        dados=evolucao,
    )


def test_formatos_brasileiros() -> None:
    assert pdf.numero(1234.5) == "1.234,5"
    assert pdf.numero(-2.25, 2) == "-2,25"
    assert pdf.numero(None) == "—"
    assert pdf.data_br(date(2026, 1, 5)) == "05/01/2026"
    assert pdf.idade(date(2019, 8, 14), date(2026, 12, 22)) == "7 anos e 4 meses"
    assert pdf.idade(date(2025, 12, 23), date(2026, 12, 22)) == "11 meses"
    assert pdf.idade(date(2025, 12, 22), date(2026, 12, 22)) == "1 ano"


def test_html_mostra_dados_e_textos_escapados_com_graficos_svg() -> None:
    secoes = [
        Secao(tipo="texto", titulo="Introdução", texto="Linha 1\n<script>x</script>"),
        Secao(tipo="objetivo", objetivo_base_id=OBJETIVO, incluir_grafico=True, texto="Ok."),
        Secao(tipo="objetivo", objetivo_base_id=uuid.uuid4(), titulo="Sem dados"),
        Secao(tipo="frequencia", titulo="Frequência"),
        Secao(tipo="habilidades", titulo="Habilidades", incluir_grafico=True),
    ]
    html = pdf.html(_dados(secoes, _evolucao()))
    assert "Relatório &amp; evolução" in html
    assert "Clínica &lt;Exemplo&gt;" in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html
    assert "<script>" not in html
    assert "Pedir ajuda com cartão" in html  # título da seção vem do objetivo
    assert "Percentual de acertos" in html
    assert "55,2" in html  # média do período
    assert "25,2" in html  # diferença
    assert "75,0%" in html  # presença
    assert html.count("data:image/svg+xml;base64,") == 2  # objetivo e habilidades
    assert "Sem dados" in html
    assert "7 anos e 4 meses" in html


def test_html_sem_dados_congelados_mostra_so_os_textos() -> None:
    secoes = [
        Secao(tipo="texto", texto="Relatório antigo."),
        Secao(tipo="frequencia", titulo="Frequência"),
    ]
    html = pdf.html(_dados(secoes, None))
    assert "Relatório antigo." in html
    assert "data:image" not in html
    assert "<th>Previstas</th>" not in html


def test_graficos_por_tipo_de_medida() -> None:
    objetivo = _evolucao().objetivos[0]
    periodo = (date(2026, 12, 1), date(2026, 12, 22))
    escala = objetivo.model_copy(update={"tipo_medida": "escala", "escala_min": 0, "escala_max": 4})
    frequencia = objetivo.model_copy(update={"tipo_medida": "frequencia", "meta_valor": 3.0})
    for variante in (escala, frequencia):
        assert (pdf.grafico_objetivo(variante, periodo) or "").startswith("data:image/svg+xml")
    assert pdf.grafico_objetivo(objetivo.model_copy(update={"serie": []}), periodo) is None
    assert pdf.grafico_habilidades([], periodo) is None
