"""Expansão das séries semanais e horizonte, sem banco."""

import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from neurothay.modulos.agenda.servico import (
    chave_bloqueio,
    dia_da_semana,
    expandir_serie,
    horizonte,
)

SP = ZoneInfo("America/Sao_Paulo")


def _expandir(
    inicio: date,
    ate: date,
    dias: list[int],
    intervalo: int = 1,
    *,
    de: date | None = None,
    fuso: ZoneInfo = SP,
) -> list[tuple[datetime, datetime]]:
    return expandir_serie(
        data_inicio=inicio,
        de=de or inicio,
        ate=ate,
        dias_semana=dias,
        intervalo_semanas=intervalo,
        hora_inicio=time(14),
        duracao_minutos=45,
        fuso=fuso,
    )


def test_dia_da_semana_comeca_no_domingo() -> None:
    assert [dia_da_semana(date(2027, 1, 3) + timedelta(days=n)) for n in range(7)] == list(range(7))


def test_terca_e_quinta_atravessando_o_mes() -> None:
    ocorrencias = _expandir(date(2027, 1, 26), date(2027, 2, 9), [2, 4])

    assert [inicio.date() for inicio, _ in ocorrencias] == [
        date(2027, 1, 26),
        date(2027, 1, 28),
        date(2027, 2, 2),
        date(2027, 2, 4),
        date(2027, 2, 9),
    ]
    assert all(inicio.utcoffset() == timedelta(hours=-3) for inicio, _ in ocorrencias)
    assert all(fim - inicio == timedelta(minutes=45) for inicio, fim in ocorrencias)


def test_sem_horario_de_verao_o_horario_local_e_o_deslocamento_ficam_fixos() -> None:
    # Novembro a fevereiro era horário de verão até 2019; desde então, -03:00 o ano todo.
    ocorrencias = _expandir(date(2026, 10, 1), date(2027, 3, 31), [3])

    assert {inicio.time() for inicio, _ in ocorrencias} == {time(14)}
    assert {inicio.utcoffset() for inicio, _ in ocorrencias} == {timedelta(hours=-3)}
    assert {inicio.astimezone(ZoneInfo("UTC")).hour for inicio, _ in ocorrencias} == {17}


def test_horario_de_verao_antigo_mantem_a_hora_de_parede() -> None:
    # Em 2018 o verão começou em 4/11: 14h local passa a ser 16h UTC (-02:00).
    antes, depois = _expandir(date(2018, 10, 31), date(2018, 11, 7), [3])

    assert (antes[0].time(), depois[0].time()) == (time(14), time(14))
    assert antes[0].utcoffset() == timedelta(hours=-3)
    assert depois[0].utcoffset() == timedelta(hours=-2)
    assert depois[1] - depois[0] == timedelta(minutes=45)


def test_intervalo_conta_semanas_a_partir_da_semana_do_inicio() -> None:
    # Início numa quarta; a semana 0 vai de domingo 3/1 a sábado 9/1.
    ocorrencias = _expandir(date(2027, 1, 6), date(2027, 2, 6), [1, 5], intervalo=2)

    assert [inicio.date() for inicio, _ in ocorrencias] == [
        date(2027, 1, 8),  # sexta da semana 0 (a segunda 4/1 é antes do início)
        date(2027, 1, 18),
        date(2027, 1, 22),
        date(2027, 2, 1),
        date(2027, 2, 5),
    ]


def test_extensao_continua_a_mesma_cadencia() -> None:
    inicio = date(2027, 1, 6)
    completa = _expandir(inicio, date(2027, 3, 31), [1], intervalo=3)
    em_partes = _expandir(inicio, date(2027, 2, 10), [1], intervalo=3) + _expandir(
        inicio, date(2027, 3, 31), [1], intervalo=3, de=date(2027, 2, 11)
    )

    assert completa == em_partes


def test_horizonte_de_doze_semanas_limitado_pela_data_fim() -> None:
    assert horizonte(date(2027, 1, 4), None) == date(2027, 3, 28)
    assert horizonte(date(2027, 1, 4), date(2027, 2, 1)) == date(2027, 2, 1)


def test_chave_de_bloqueio_estavel_e_por_tipo() -> None:
    recurso = uuid.UUID(int=7)
    assert chave_bloqueio("sala", recurso) == chave_bloqueio("sala", recurso)
    assert chave_bloqueio("sala", recurso) != chave_bloqueio("profissional", recurso)
    assert -(2**63) <= chave_bloqueio("sala", recurso) < 2**63


def test_hora_local_em_outro_fuso() -> None:
    [(inicio, _)] = _expandir(
        date(2027, 1, 4), date(2027, 1, 4), [1], fuso=ZoneInfo("America/Manaus")
    )
    assert inicio == datetime(2027, 1, 4, 18, tzinfo=ZoneInfo("UTC"))
