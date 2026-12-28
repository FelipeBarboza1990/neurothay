"""Indicadores da clínica e "Meu dia", com números conferidos à mão numa clínica isolada."""

import uuid
from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.acesso import token
from tests.apoio import AppECliente, verificar_problema
from tests.clinica_teste import ClinicaTeste, inserir, nova_clinica, novo_profissional

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]

SP = ZoneInfo("America/Sao_Paulo")


def _local(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime.combine(dia, time(hora, minuto), tzinfo=SP)


class Cenario:
    """Semana de 3 a 9 de março de 2031 (segunda a domingo), em São Paulo."""

    clinica: ClinicaTeste
    p1: uuid.UUID
    p2: uuid.UUID
    usuario_p1: uuid.UUID
    c1: uuid.UUID
    c2: uuid.UUID
    plano_vencido: uuid.UUID


async def _agendar(
    engine: AsyncEngine,
    cenario: Cenario,
    profissional: uuid.UUID,
    crianca: uuid.UUID,
    inicio: datetime,
    fim: datetime,
    status: str = "agendado",
    **extras: Any,
) -> uuid.UUID:
    return await inserir(
        engine,
        "agendamentos",
        clinica_id=cenario.clinica.id,
        crianca_id=crianca,
        profissional_id=profissional,
        inicio=inicio,
        fim=fim,
        status=status,
        **extras,
    )


@pytest.fixture
async def cenario(engine_dono: AsyncEngine) -> Cenario:
    c = Cenario()
    c.clinica = await nova_clinica(engine_dono)
    cid = c.clinica.id
    c.p1, usuario = await novo_profissional(engine_dono, cid, "Ana Teste", com_usuario=True)
    assert usuario is not None
    c.usuario_p1 = usuario
    c.p2, _ = await novo_profissional(engine_dono, cid, "Bia Teste")
    await novo_profissional(engine_dono, cid, "Caio Inativo", status="inativo")
    c.c1 = await inserir(
        engine_dono, "criancas", clinica_id=cid, nome="Criança Um", data_nascimento=date(2020, 1, 1)
    )
    c.c2 = await inserir(
        engine_dono,
        "criancas",
        clinica_id=cid,
        nome="Criança Dois",
        data_nascimento=date(2020, 1, 1),
    )
    await inserir(
        engine_dono,
        "criancas",
        clinica_id=cid,
        nome="Criança Inativa",
        data_nascimento=date(2020, 1, 1),
        status="inativa",
    )
    for crianca, profissional in ((c.c1, c.p1), (c.c2, c.p2)):
        await inserir(
            engine_dono,
            "equipe_crianca",
            clinica_id=cid,
            crianca_id=crianca,
            profissional_id=profissional,
            inicio=date(2020, 1, 1),
        )
    # Disponibilidade na semana: P1 segunda 8h-12h + quarta 13h-17h = 8 h (a de sexta venceu
    # antes); P2 quinta 8h-10h = 2 h (a vigência começa na quarta, então a terça não conta).
    for profissional, dia, inicio, fim, de, ate in (
        (c.p1, 1, 8, 12, date(2031, 1, 1), None),
        (c.p1, 3, 13, 17, date(2031, 1, 1), None),
        (c.p1, 5, 8, 12, date(2031, 1, 1), date(2031, 2, 28)),
        (c.p2, 2, 8, 10, date(2031, 3, 5), None),
        (c.p2, 4, 8, 10, date(2031, 3, 5), None),
    ):
        await inserir(
            engine_dono,
            "disponibilidades",
            clinica_id=cid,
            profissional_id=profissional,
            dia_semana=dia,
            hora_inicio=time(inicio),
            hora_fim=time(fim),
            vigente_de=de,
            vigente_ate=ate,
        )
    segunda, quarta, quinta, domingo = (date(2031, 3, d) for d in (3, 5, 6, 9))
    await _agendar(engine_dono, c, c.p1, c.c1, _local(segunda, 8), _local(segunda, 9), "realizado")
    await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c1,
        _local(segunda, 9),
        _local(segunda, 10),
        "falta",
        falta_justificada=True,
        justificativa="Atestado",
    )
    await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c1,
        _local(segunda, 10),
        _local(segunda, 11),
        "falta",
        falta_justificada=False,
    )
    await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c1,
        _local(quarta, 13),
        _local(quarta, 14),
        "cancelado",
        justificativa="Feriado local",
    )
    await _agendar(engine_dono, c, c.p1, c.c1, _local(quarta, 14), _local(quarta, 16))
    # Domingo 23h em São Paulo é segunda 2h em UTC: ainda é do período.
    await _agendar(
        engine_dono, c, c.p1, c.c1, _local(domingo, 23), _local(domingo, 23, 30), "realizado"
    )
    # Fora do período (um minuto antes e depois, no horário local).
    await _agendar(
        engine_dono, c, c.p1, c.c1, _local(date(2031, 3, 2), 23, 30), _local(segunda, 0, 30)
    )
    await _agendar(
        engine_dono, c, c.p1, c.c1, _local(date(2031, 3, 10), 0), _local(date(2031, 3, 10), 1)
    )
    await _agendar(engine_dono, c, c.p2, c.c2, _local(quinta, 8), _local(quinta, 9), "realizado")
    for crianca, revisao in ((c.c1, date(2020, 1, 1)), (c.c2, date(2099, 1, 1))):
        plano = await inserir(
            engine_dono,
            "planos_terapeuticos",
            clinica_id=cid,
            crianca_id=crianca,
            versao=1,
            status="vigente",
            vigente_desde=date(2019, 6, 1),
            data_proxima_revisao=revisao,
            revisado_por_profissional_id=c.p1,
            revisado_em=datetime(2019, 6, 1, tzinfo=UTC),
        )
        if crianca == c.c1:
            c.plano_vencido = plano
    return c


async def test_indicadores_da_semana(api: AppECliente, cenario: Cenario) -> None:
    app, cliente = api
    resposta = await cliente.get(
        "/v1/indicadores",
        params={"de": "2031-03-03", "ate": "2031-03-09"},
        headers=cenario.clinica.token_gestor(app),
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["periodo"] == {"de": "2031-03-03", "ate": "2031-03-09"}
    assert corpo["sessoes_realizadas"] == 3
    assert corpo["faltas"] == {"total": 2, "justificadas": 1, "taxa": 0.4}
    assert corpo["cancelamentos"] == 1
    # (1 h + 2 h + 0,5 h de P1 + 1 h de P2) / (8 h + 2 h)
    assert corpo["ocupacao_agenda"] == 0.45
    assert corpo["pacientes_ativos"] == 2
    assert corpo["planos_revisao_vencida"] == 1
    assert corpo["por_profissional"] == [
        {
            "profissional_id": str(cenario.p1),
            "nome": "Ana Teste",
            "sessoes_realizadas": 2,
            "faltas": 2,
            "ocupacao": 0.4375,
        },
        {
            "profissional_id": str(cenario.p2),
            "nome": "Bia Teste",
            "sessoes_realizadas": 1,
            "faltas": 0,
            "ocupacao": 0.5,
        },
    ]


async def test_indicadores_por_profissional(api: AppECliente, cenario: Cenario) -> None:
    app, cliente = api
    resposta = await cliente.get(
        "/v1/indicadores",
        params={"de": "2031-03-03", "ate": "2031-03-09", "profissional_id": str(cenario.p2)},
        headers=cenario.clinica.token_gestor(app),
    )

    corpo = resposta.json()
    assert corpo["sessoes_realizadas"] == 1
    assert corpo["faltas"] == {"total": 0, "justificadas": 0, "taxa": 0.0}
    assert corpo["ocupacao_agenda"] == 0.5
    assert corpo["pacientes_ativos"] == 1
    assert corpo["planos_revisao_vencida"] == 0
    assert [p["nome"] for p in corpo["por_profissional"]] == ["Bia Teste"]


async def test_indicadores_periodo_sem_dados_e_validacao(
    api: AppECliente, cenario: Cenario
) -> None:
    app, cliente = api
    cabecalhos = cenario.clinica.token_gestor(app)
    vazio = await cliente.get(
        "/v1/indicadores", params={"de": "2030-01-01", "ate": "2030-01-01"}, headers=cabecalhos
    )
    invertido = await cliente.get(
        "/v1/indicadores", params={"de": "2031-03-09", "ate": "2031-03-03"}, headers=cabecalhos
    )
    longo = await cliente.get(
        "/v1/indicadores", params={"de": "2030-01-01", "ate": "2031-01-02"}, headers=cabecalhos
    )

    assert vazio.json()["faltas"]["taxa"] == 0.0
    assert vazio.json()["ocupacao_agenda"] == 0.0
    assert verificar_problema(invertido, 422, "validacao")["erros"][0]["campo"] == "ate"
    verificar_problema(longo, 422, "validacao")


async def test_meu_dia(api: AppECliente, engine_dono: AsyncEngine, cenario: Cenario) -> None:
    app, cliente = api
    hoje = datetime.now(SP).date()
    c = cenario
    hoje_ag = await _agendar(engine_dono, c, c.p1, c.c1, _local(hoje, 0, 1), _local(hoje, 0, 30))
    await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c2,
        _local(hoje, 1),
        _local(hoje, 1, 30),
        "cancelado",
        justificativa="Chuva",
    )
    sem_sessao = await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c1,
        _local(date(2020, 1, 6), 8),
        _local(date(2020, 1, 6), 9),
        "realizado",
    )
    finalizada = await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c1,
        _local(date(2020, 1, 7), 8),
        _local(date(2020, 1, 7), 9),
        "realizado",
    )
    rascunho = await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c1,
        _local(date(2020, 1, 8), 8),
        _local(date(2020, 1, 8), 9),
        "realizado",
    )
    await _agendar(
        engine_dono,
        c,
        c.p1,
        c.c1,
        _local(date(2020, 1, 9), 8),
        _local(date(2020, 1, 9), 9),
        "falta",
        falta_justificada=False,
    )
    for agendamento_id, dia, status in (
        (finalizada, date(2020, 1, 7), "finalizada"),
        (rascunho, date(2020, 1, 8), "rascunho"),
    ):
        await inserir(
            engine_dono,
            "sessoes",
            clinica_id=c.clinica.id,
            agendamento_id=agendamento_id,
            crianca_id=c.c1,
            profissional_id=c.p1,
            realizada_em=_local(dia, 8),
            status=status,
            finalizada_em=_local(dia, 9) if status == "finalizada" else None,
        )
    cabecalhos = token(
        app, c.usuario_p1, clinica_id=c.clinica.id, perfil="profissional", profissional_id=c.p1
    )

    resposta = await cliente.get("/v1/painel/meu-dia", headers=cabecalhos)

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert [a["id"] for a in corpo["atendimentos_hoje"]] == [str(hoje_ag)]
    assert corpo["atendimentos_hoje"][0]["inicio"] == _local(hoje, 0, 1).isoformat()
    pendentes = [a["id"] for a in corpo["sessoes_pendentes"]]
    assert str(sem_sessao) in pendentes
    assert str(rascunho) in pendentes
    assert str(finalizada) not in pendentes
    assert corpo["planos_revisao_vencida"] == [
        {
            "crianca_id": str(c.c1),
            "crianca_nome": "Criança Um",
            "plano_id": str(c.plano_vencido),
            "data_proxima_revisao": "2020-01-01",
        }
    ]
    # Só agendamentos do próprio profissional (os da P2 ficam de fora).
    assert {a["profissional"]["id"] for a in corpo["sessoes_pendentes"]} == {str(c.p1)}
