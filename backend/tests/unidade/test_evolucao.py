"""Cálculo do painel de evolução com dados conhecidos (sem banco)."""

import uuid
from datetime import date

from neurothay.modulos.sessoes.evolucao import (
    Frequencia,
    Medida,
    VersaoObjetivo,
    calcular,
    normalizar,
)

AREA_COM = uuid.uuid4()
AREA_AUT = uuid.uuid4()
HAB_PEDIR = uuid.uuid4()
HAB_VESTIR = uuid.uuid4()


def _versao(
    base: uuid.UUID,
    *,
    versao: int = 2,
    vigente: bool = True,
    tipo: str = "percentual",
    area: uuid.UUID = AREA_COM,
    status: str = "em_andamento",
    escala: tuple[int, int] | None = None,
    meta: float | None = None,
    habilidades: tuple[tuple[uuid.UUID, str], ...] = (),
    ordem: int = 1,
    descricao: str = "Objetivo",
) -> VersaoObjetivo:
    return VersaoObjetivo(
        id=uuid.uuid4(),
        objetivo_base_id=base,
        plano_versao=versao,
        plano_vigente=vigente,
        area_id=area,
        area="Comunicação" if area == AREA_COM else "Autonomia",
        descricao=descricao,
        tipo_medida=tipo,
        escala_min=None if escala is None else escala[0],
        escala_max=None if escala is None else escala[1],
        meta_valor=meta,
        status=status,
        ordem=ordem,
        habilidades=habilidades,
    )


def _medida(v: VersaoObjetivo, dia: date, valor: float, sessao: uuid.UUID | None = None) -> Medida:
    return Medida(objetivo_id=v.id, sessao_id=sessao or uuid.uuid4(), data=dia, valor=valor)


def test_sem_dados() -> None:
    resultado = calcular([], [], None, Frequencia())
    assert resultado == {
        "objetivos": [],
        "habilidades": [],
        "frequencia": {
            "previstas": 0,
            "realizadas": 0,
            "faltas": 0,
            "canceladas": 0,
            "taxa_presenca": None,
        },
        "contagem_objetivos": {"em_andamento": 0, "alcancado": 0, "suspenso": 0, "reavaliar": 0},
    }


def test_objetivo_vigente_sem_medida_aparece_com_serie_vazia() -> None:
    v = _versao(uuid.uuid4())
    [objetivo] = calcular([v], [], [], Frequencia())["objetivos"]
    assert objetivo["serie"] == []
    assert objetivo["media_periodo"] is None
    assert objetivo["media_comparacao"] is None
    assert objetivo["delta"] is None


def test_um_ponto_e_comparacao_entre_periodos() -> None:
    v = _versao(uuid.uuid4())
    periodo = [_medida(v, date(2026, 11, 3), 70)]
    comparacao = [_medida(v, date(2026, 8, 4), 40), _medida(v, date(2026, 8, 11), 45)]
    [objetivo] = calcular([v], periodo, comparacao, Frequencia())["objetivos"]
    assert [p["valor"] for p in objetivo["serie"]] == [70]
    assert objetivo["media_periodo"] == 70
    assert objetivo["media_comparacao"] == 42.5
    assert objetivo["delta"] == 27.5


def test_serie_atravessa_versoes_pelo_objetivo_base() -> None:
    base = uuid.uuid4()
    v1 = _versao(base, versao=1, vigente=False, descricao="Versão antiga")
    v2 = _versao(base, versao=2, descricao="Versão nova")
    s1, s2 = uuid.uuid4(), uuid.uuid4()
    medidas = [_medida(v2, date(2026, 12, 3), 60, s2), _medida(v1, date(2026, 11, 3), 40, s1)]
    [objetivo] = calcular([v1, v2], medidas, None, Frequencia())["objetivos"]
    assert objetivo["descricao"] == "Versão nova"  # dados da versão mais recente
    assert objetivo["objetivo_id"] == v2.id
    assert [(p["data"], p["valor"], p["sessao_id"]) for p in objetivo["serie"]] == [
        (date(2026, 11, 3), 40, s1),
        (date(2026, 12, 3), 60, s2),
    ]
    assert objetivo["media_periodo"] == 50
    assert objetivo["media_comparacao"] is None  # sem período de comparação


def test_objetivo_criado_no_meio_do_periodo_e_retirado_do_plano() -> None:
    novo = _versao(uuid.uuid4(), ordem=2, descricao="Novo")
    antigo = _versao(uuid.uuid4(), versao=1, vigente=False, ordem=1, descricao="Retirado")
    sem_dados = _versao(uuid.uuid4(), versao=1, vigente=False, descricao="Fora")
    medidas = [_medida(novo, date(2026, 12, 15), 80), _medida(antigo, date(2026, 7, 1), 30)]
    objetivos = calcular([novo, antigo, sem_dados], medidas, None, Frequencia())["objetivos"]
    # O do plano vigente vem primeiro; o retirado entra porque tem medida; o outro, não.
    assert [o["descricao"] for o in objetivos] == ["Novo", "Retirado"]
    assert objetivos[0]["serie"][0]["data"] == date(2026, 12, 15)


def test_filtro_por_area_e_contagem_do_plano_vigente() -> None:
    com = _versao(uuid.uuid4(), status="alcancado")
    aut = _versao(uuid.uuid4(), area=AREA_AUT, status="reavaliar")
    fechado = _versao(uuid.uuid4(), vigente=False, status="suspenso")
    tudo = calcular(
        [com, aut, fechado], [_medida(fechado, date(2026, 7, 1), 10)], None, Frequencia()
    )
    assert tudo["contagem_objetivos"] == {
        "em_andamento": 0,
        "alcancado": 1,
        "suspenso": 0,  # o objetivo de versão fechada não conta
        "reavaliar": 1,
    }
    autonomia = calcular([com, aut], [], None, Frequencia(), area_id=AREA_AUT)
    assert [o["objetivo_base_id"] for o in autonomia["objetivos"]] == [aut.objetivo_base_id]
    assert autonomia["contagem_objetivos"]["alcancado"] == 0


def test_normalizacao_escala_percentual_e_frequencia() -> None:
    escala = _versao(uuid.uuid4(), tipo="escala", escala=(0, 4))
    escala_1_5 = _versao(uuid.uuid4(), tipo="escala", escala=(1, 5))
    percentual = _versao(uuid.uuid4())
    frequencia = _versao(uuid.uuid4(), tipo="frequencia", meta=4)
    sem_meta = _versao(uuid.uuid4(), tipo="frequencia")
    assert normalizar(escala, 3) == 75
    assert normalizar(escala_1_5, 1) == 0
    assert normalizar(percentual, 62.5) == 62.5
    assert normalizar(frequencia, 2) == 50
    assert normalizar(frequencia, 10) == 100  # limitado à meta
    assert normalizar(sem_meta, 3) is None


def test_habilidade_media_normalizada_por_sessao() -> None:
    pedir = (HAB_PEDIR, "Pedir ajuda")
    escala = _versao(uuid.uuid4(), tipo="escala", escala=(0, 4), habilidades=(pedir,))
    percentual = _versao(uuid.uuid4(), habilidades=(pedir, (HAB_VESTIR, "Vestir-se")))
    sem_meta = _versao(uuid.uuid4(), tipo="frequencia", habilidades=(pedir,))
    s1, s2 = uuid.uuid4(), uuid.uuid4()
    periodo = [
        _medida(escala, date(2026, 12, 1), 2, s1),  # 50
        _medida(percentual, date(2026, 12, 1), 70, s1),  # 70
        _medida(sem_meta, date(2026, 12, 1), 9, s1),  # fora (frequência sem meta)
        _medida(escala, date(2026, 12, 8), 4, s2),  # 100
    ]
    comparacao = [_medida(percentual, date(2026, 9, 1), 40)]
    habilidades = calcular([escala, percentual, sem_meta], periodo, comparacao, Frequencia())[
        "habilidades"
    ]
    assert [h["nome"] for h in habilidades] == ["Pedir ajuda", "Vestir-se"]
    pedir_h, vestir_h = habilidades
    assert [(p["data"], p["valor"]) for p in pedir_h["serie"]] == [
        (date(2026, 12, 1), 60),
        (date(2026, 12, 8), 100),
    ]
    assert pedir_h["media_periodo"] == 80
    assert pedir_h["media_comparacao"] == 40
    assert pedir_h["delta"] == 40
    assert [p["valor"] for p in vestir_h["serie"]] == [70]


def test_medias_com_duas_casas() -> None:
    v = _versao(uuid.uuid4())
    medidas = [_medida(v, date(2026, 12, d), valor) for d, valor in ((1, 10), (2, 20), (3, 30.01))]
    [objetivo] = calcular([v], medidas, [_medida(v, date(2026, 1, 1), 0)], Frequencia())[
        "objetivos"
    ]
    assert objetivo["media_periodo"] == 20
    assert objetivo["delta"] == 20


def test_frequencia() -> None:
    resumo = Frequencia(realizadas=7, faltas=2, canceladas=1, agendadas=3).resumo()
    assert resumo == {
        "previstas": 12,
        "realizadas": 7,
        "faltas": 2,
        "canceladas": 1,
        "taxa_presenca": 77.8,
    }
