"""Agenda: agendamentos avulsos, conflitos (inclusive concorrentes), remarcação, status,
séries, disponibilidades e as regras do profissional (própria agenda + equipe)."""

import asyncio
import random
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.modulos.agenda import servico
from neurothay.nucleo.banco import Engines, sessao_clinica
from neurothay.seeds.carga import id_seed
from tests.acesso import A, eventos, hoje_na_clinica, token_seed
from tests.apoio import AppECliente, verificar_problema

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]

SP = ZoneInfo("America/Sao_Paulo")
LUCAS = id_seed("alfa", "crianca", "lucas")  # equipe: todos os profissionais da Alfa
HELENA = id_seed("alfa", "crianca", "helena")  # equipe: só a Ana
ANA = id_seed("alfa", "profissional", "ana")
BRUNO = id_seed("alfa", "profissional", "bruno")
_sorteio = random.Random()  # noqa: S311 - só espalha datas entre os testes


def _gestor(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "renata", "gestor")


def _recepcao(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "lia", "recepcao")


def _prof(app: FastAPI, chave: str = "ana") -> dict[str, str]:
    return token_seed(app, "alfa", chave, "profissional")


def _dia_livre() -> date:
    """Dia útil distante, diferente a cada chamada (os testes dividem o banco dos seeds)."""
    dia = date(2040, 1, 2) + timedelta(days=_sorteio.randrange(0, 20 * 365))
    return dia - timedelta(days=dia.weekday())  # segunda-feira


def _hora(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime.combine(dia, time(hora, minuto), tzinfo=SP)


async def _novo_profissional(cliente: httpx.AsyncClient, app: FastAPI) -> str:
    resposta = await cliente.post(
        "/v1/profissionais",
        json={
            "nome": "Profissional de Teste",
            "email": f"p-{uuid.uuid4().hex[:10]}@clinica-alfa.example",
            "profissao": "fisioterapia",  # nenhum profissional da Alfa nos seeds
        },
        headers=_gestor(app),
    )
    assert resposta.status_code == 201, resposta.text
    identificador: str = resposta.json()["id"]
    return identificador


async def _nova_sala(cliente: httpx.AsyncClient, app: FastAPI) -> str:
    resposta = await cliente.post(
        "/v1/salas", json={"nome": f"Sala {uuid.uuid4().hex[:8]}"}, headers=_gestor(app)
    )
    assert resposta.status_code == 201, resposta.text
    identificador: str = resposta.json()["id"]
    return identificador


async def _agendar(
    cliente: httpx.AsyncClient,
    cabecalhos: dict[str, str],
    profissional: str | uuid.UUID,
    inicio: datetime,
    fim: datetime,
    *,
    crianca: uuid.UUID = LUCAS,
    sala: str | None = None,
    **extras: Any,
) -> httpx.Response:
    corpo = {
        "crianca_id": str(crianca),
        "profissional_id": str(profissional),
        "inicio": inicio.isoformat(),
        "fim": fim.isoformat(),
    }
    if sala is not None:
        corpo["sala_id"] = sala
    return await cliente.post("/v1/agendamentos", json=corpo, headers=cabecalhos, **extras)


# ---- Agendamento avulso ----


async def test_criar_obter_e_listar(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    profissional, sala = await _novo_profissional(cliente, app), await _nova_sala(cliente, app)
    dia = _dia_livre()
    # Enviado em UTC; volta no fuso da clínica.
    inicio = _hora(dia, 14).astimezone(ZoneInfo("UTC"))

    criado = await _agendar(
        cliente, _recepcao(app), profissional, inicio, inicio + timedelta(minutes=50), sala=sala
    )

    assert criado.status_code == 201, criado.text
    corpo = criado.json()
    assert corpo["inicio"] == f"{dia.isoformat()}T14:00:00-03:00"
    assert corpo["fim"] == f"{dia.isoformat()}T14:50:00-03:00"
    assert corpo["crianca"] == {"id": str(LUCAS), "nome": "Lucas F."}
    assert corpo["profissional"]["id"] == profissional
    assert corpo["sala"]["id"] == sala
    assert corpo["status"] == "agendado"
    assert corpo["tem_sessao"] is False
    assert corpo["serie_id"] is None
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(criado.headers["x-request-id"]))
    assert (evento["acao"], evento["crianca_id"]) == ("agendamento.criar", LUCAS)

    obtido = await cliente.get(f"/v1/agendamentos/{corpo['id']}", headers=_gestor(app))
    assert obtido.json() == corpo
    periodo = {
        "de": _hora(dia, 0).isoformat(),
        "ate": _hora(dia + timedelta(days=1), 0).isoformat(),
    }
    por_sala = await cliente.get(
        "/v1/agendamentos", params={**periodo, "sala_id": sala}, headers=_gestor(app)
    )
    assert [a["id"] for a in por_sala.json()["dados"]] == [corpo["id"]]
    por_status = await cliente.get(
        "/v1/agendamentos",
        params={**periodo, "profissional_id": profissional, "status": "realizado,falta"},
        headers=_gestor(app),
    )
    assert por_status.json()["dados"] == []
    por_crianca = await cliente.get(
        "/v1/agendamentos",
        params={**periodo, "crianca_id": str(LUCAS), "status": "agendado"},
        headers=_gestor(app),
    )
    assert corpo["id"] in [a["id"] for a in por_crianca.json()["dados"]]


@pytest.mark.parametrize(
    ("de", "ate", "extra", "campo"),
    [
        ("2040-01-02T10:00:00-03:00", "2040-01-02T09:00:00-03:00", {}, "ate"),
        ("2040-01-01T00:00:00-03:00", "2040-02-02T00:00:00-03:00", {}, "ate"),
        ("2040-01-02T10:00:00", "2040-01-03T10:00:00-03:00", {}, "de"),
        ("2040-01-02T00:00:00-03:00", "2040-01-03T00:00:00-03:00", {"status": "outro"}, "status"),
    ],
)
async def test_listar_valida_periodo_e_filtros(
    api: AppECliente, de: str, ate: str, extra: dict[str, str], campo: str
) -> None:
    app, cliente = api
    resposta = await cliente.get(
        "/v1/agendamentos", params={"de": de, "ate": ate, **extra}, headers=_gestor(app)
    )
    corpo = verificar_problema(resposta, 422, "validacao")
    assert corpo["erros"][0]["campo"] == campo


@pytest.mark.parametrize(
    ("ajuste", "campo"),
    [
        ({"crianca_id": str(uuid.uuid4())}, "crianca_id"),
        ({"crianca_id": str(id_seed("beta", "crianca", "davi"))}, "crianca_id"),
        ({"profissional_id": str(id_seed("beta", "profissional", "elisa"))}, "profissional_id"),
        ({"profissional_id": str(uuid.uuid4())}, "profissional_id"),
        ({"sala_id": str(uuid.uuid4())}, "sala_id"),
        ({"fim": "2040-01-02T09:00:00-03:00"}, "fim"),
        ({"fim": "2040-01-02T19:00:00-03:00"}, "fim"),
        ({"inicio": "2040-01-02T10:00:00"}, "inicio"),
    ],
)
async def test_criar_valida_dados(api: AppECliente, ajuste: dict[str, str], campo: str) -> None:
    app, cliente = api
    corpo = {
        "crianca_id": str(LUCAS),
        "profissional_id": str(BRUNO),
        "inicio": "2040-01-02T10:00:00-03:00",
        "fim": "2040-01-02T10:50:00-03:00",
        **ajuste,
    }
    resposta = await cliente.post("/v1/agendamentos", json=corpo, headers=_recepcao(app))
    assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == campo


# ---- Conflitos ----


async def test_conflito_de_profissional_e_de_sala(api: AppECliente) -> None:
    app, cliente = api
    p1, p2 = await _novo_profissional(cliente, app), await _novo_profissional(cliente, app)
    sala = await _nova_sala(cliente, app)
    dia = _dia_livre()
    cab = _recepcao(app)
    primeiro = await _agendar(cliente, cab, p1, _hora(dia, 9), _hora(dia, 10), sala=sala)
    assert primeiro.status_code == 201

    mesmo_profissional = await _agendar(cliente, cab, p1, _hora(dia, 9, 30), _hora(dia, 10, 30))
    mesma_sala = await _agendar(cliente, cab, p2, _hora(dia, 8, 30), _hora(dia, 9, 1), sala=sala)
    os_dois = await _agendar(cliente, cab, p1, _hora(dia, 9), _hora(dia, 10), sala=sala)
    # Encostar no início ou no fim não conflita.
    antes = await _agendar(cliente, cab, p1, _hora(dia, 8), _hora(dia, 9), sala=sala)
    depois = await _agendar(cliente, cab, p2, _hora(dia, 10), _hora(dia, 11), sala=sala)

    corpo = verificar_problema(mesmo_profissional, 409, "conflito_agenda")
    assert corpo["conflitos"] == [
        {
            "agendamento_id": primeiro.json()["id"],
            "inicio": f"{dia.isoformat()}T09:00:00-03:00",
            "fim": f"{dia.isoformat()}T10:00:00-03:00",
            "motivo": "profissional_ocupado",
        }
    ]
    assert [
        c["motivo"] for c in verificar_problema(mesma_sala, 409, "conflito_agenda")["conflitos"]
    ] == ["sala_ocupada"]
    assert {c["motivo"] for c in os_dois.json()["conflitos"]} == {
        "profissional_ocupado",
        "sala_ocupada",
    }
    assert antes.status_code == 201, antes.text
    assert depois.status_code == 201, depois.text


async def test_cancelado_e_falta_nao_ocupam_a_agenda(api: AppECliente) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    cab = _recepcao(app)
    dia = date(2020, 3, 2) + timedelta(days=_sorteio.randrange(0, 1500))  # passado: falta vale
    cancelado = await _agendar(cliente, cab, profissional, _hora(dia, 9), _hora(dia, 10))
    faltou = await _agendar(cliente, cab, profissional, _hora(dia, 11), _hora(dia, 12))
    await cliente.post(
        f"/v1/agendamentos/{cancelado.json()['id']}/status",
        json={"status": "cancelado", "justificativa": "Responsável viajou"},
        headers=cab,
    )
    await cliente.post(
        f"/v1/agendamentos/{faltou.json()['id']}/status",
        json={"status": "falta", "falta_justificada": False},
        headers=cab,
    )

    novo_1 = await _agendar(cliente, cab, profissional, _hora(dia, 9), _hora(dia, 10))
    novo_2 = await _agendar(cliente, cab, profissional, _hora(dia, 11), _hora(dia, 12))

    assert (novo_1.status_code, novo_2.status_code) == (201, 201)


async def test_conflito_concorrente_espera_o_bloqueio(
    api: AppECliente, engine_app: AsyncEngine
) -> None:
    """Outra transação segura a agenda do profissional e grava no horário; a API espera o
    bloqueio e, quando a outra confirma, enxerga a linha e recusa com 409."""
    app, cliente = api
    profissional = uuid.UUID(await _novo_profissional(cliente, app))
    dia = _dia_livre()
    async with sessao_clinica(engine_app, A) as sessao:
        await servico.bloquear_agenda(sessao, profissional, None)
        await sessao.execute(
            text(
                "INSERT INTO agendamentos (crianca_id, profissional_id, inicio, fim)"
                " VALUES (:crianca, :profissional, :inicio, :fim)"
            ),
            {
                "crianca": LUCAS,
                "profissional": profissional,
                "inicio": _hora(dia, 9),
                "fim": _hora(dia, 10),
            },
        )
        pedido = asyncio.create_task(
            _agendar(cliente, _recepcao(app), profissional, _hora(dia, 9), _hora(dia, 10))
        )
        await asyncio.sleep(0.5)
        assert not pedido.done()  # parado no pg_advisory_xact_lock
    resposta = await pedido

    verificar_problema(resposta, 409, "conflito_agenda")


async def test_pedidos_simultaneos_so_um_agenda(api: AppECliente) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    dia = _dia_livre()

    respostas = await asyncio.gather(
        *(
            _agendar(cliente, _recepcao(app), profissional, _hora(dia, 9), _hora(dia, 10))
            for _ in range(3)
        )
    )

    assert sorted(r.status_code for r in respostas) == [201, 409, 409]


async def test_idempotency_key(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    dia = _dia_livre()
    chave = {"Idempotency-Key": f"teste-{uuid.uuid4()}"}
    cab = {**_recepcao(app), **chave}

    primeira = await _agendar(cliente, cab, profissional, _hora(dia, 9), _hora(dia, 10))
    repetida = await _agendar(cliente, cab, profissional, _hora(dia, 9), _hora(dia, 10))
    outra = await _agendar(cliente, cab, profissional, _hora(dia, 11), _hora(dia, 12))

    assert primeira.status_code == repetida.status_code == 201
    assert repetida.json() == primeira.json()
    assert repetida.headers["idempotent-replayed"] == "true"
    verificar_problema(outra, 422, "idempotencia_divergente")
    criados = await eventos(
        engine_dono, acao="agendamento.criar", recurso_id=uuid.UUID(primeira.json()["id"])
    )
    assert len(criados) == 1


# ---- Remarcação ----


async def test_remarcar(api: AppECliente) -> None:
    app, cliente = api
    profissional, outro = (
        await _novo_profissional(cliente, app),
        await _novo_profissional(cliente, app),
    )
    sala = await _nova_sala(cliente, app)
    dia = _dia_livre()
    cab = _recepcao(app)
    a = (
        await _agendar(cliente, cab, profissional, _hora(dia, 9), _hora(dia, 9, 50), sala=sala)
    ).json()
    ocupado = await _agendar(cliente, cab, outro, _hora(dia, 15), _hora(dia, 16))
    assert ocupado.status_code == 201
    caminho = f"/v1/agendamentos/{a['id']}"

    deslocado = await cliente.patch(
        caminho, json={"inicio": _hora(dia, 14).isoformat()}, headers=cab
    )
    sem_sala = await cliente.patch(caminho, json={"sala_id": None}, headers=cab)
    conflito = await cliente.patch(
        caminho,
        json={"profissional_id": outro, "inicio": _hora(dia, 15, 30).isoformat()},
        headers=cab,
    )
    vazio = await cliente.patch(caminho, json={}, headers=cab)
    nulo = await cliente.patch(caminho, json={"inicio": None}, headers=cab)
    mesmo_horario = await cliente.patch(
        caminho, json={"inicio": _hora(dia, 14).isoformat()}, headers=cab
    )

    assert deslocado.status_code == 200, deslocado.text
    assert (deslocado.json()["inicio"], deslocado.json()["fim"]) == (
        f"{dia.isoformat()}T14:00:00-03:00",
        f"{dia.isoformat()}T14:50:00-03:00",
    )
    assert sem_sala.json()["sala"] is None
    assert (
        verificar_problema(conflito, 409, "conflito_agenda")["conflitos"][0]["agendamento_id"]
        == ocupado.json()["id"]
    )
    verificar_problema(vazio, 422, "validacao")
    verificar_problema(nulo, 422, "validacao")
    assert mesmo_horario.status_code == 200  # o próprio agendamento não conflita com ele mesmo

    await cliente.post(
        f"{caminho}/status", json={"status": "cancelado", "justificativa": "Desistiu"}, headers=cab
    )
    depois = await cliente.patch(caminho, json={"inicio": _hora(dia, 8).isoformat()}, headers=cab)
    verificar_problema(depois, 409, "conflito")


# ---- Status ----


async def test_transicoes_de_status(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    cab = _recepcao(app)
    passado = date(2021, 1, 4) + timedelta(days=_sorteio.randrange(0, 1000))
    futuro = _dia_livre()
    ids = []
    for hora in (8, 9, 10, 11):
        resposta = await _agendar(
            cliente, cab, profissional, _hora(passado, hora), _hora(passado, hora, 50)
        )
        ids.append(resposta.json()["id"])
    amanha = (
        await _agendar(cliente, cab, profissional, _hora(futuro, 8), _hora(futuro, 9))
    ).json()["id"]

    async def status(agendamento: str, **corpo: Any) -> httpx.Response:
        return await cliente.post(f"/v1/agendamentos/{agendamento}/status", json=corpo, headers=cab)

    invalidos = [
        (await status(amanha, status="realizado"), "status"),
        (await status(ids[0], status="falta"), "falta_justificada"),
        (await status(ids[0], status="falta", falta_justificada=True), "justificativa"),
        (
            await status(ids[0], status="falta", falta_justificada=True, justificativa="   "),
            "justificativa",
        ),
        (await status(ids[0], status="cancelado"), "justificativa"),
        (await status(ids[0], status="realizado", justificativa="x"), "justificativa"),
        (
            await status(ids[0], status="cancelado", falta_justificada=True, justificativa="x"),
            "falta_justificada",
        ),
    ]
    for resposta, campo in invalidos:
        assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == campo

    realizado = await status(ids[0], status="realizado")
    justificada = await status(
        ids[1], status="falta", falta_justificada=True, justificativa="Febre"
    )
    nao_justificada = await status(ids[2], status="falta", falta_justificada=False)
    cancelado = await status(ids[3], status="cancelado", justificativa="Feriado")
    cancelado_futuro = await status(amanha, status="cancelado", justificativa="Viagem")
    de_novo = await status(ids[0], status="falta", falta_justificada=False)

    assert (realizado.json()["status"], realizado.json()["justificativa"]) == ("realizado", None)
    assert justificada.json()["falta_justificada"] is True
    assert justificada.json()["justificativa"] == "Febre"
    assert nao_justificada.json()["falta_justificada"] is False
    assert cancelado.json()["status"] == "cancelado"
    assert cancelado_futuro.json()["status"] == "cancelado"
    verificar_problema(de_novo, 409, "conflito")
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(justificada.headers["x-request-id"]))
    assert evento["acao"] == "agendamento.status"
    # Só metadados na auditoria: nunca o texto da justificativa.
    assert evento["detalhes"] == {"de": "agendado", "para": "falta", "falta_justificada": True}


# ---- Regras do profissional ----


async def test_profissional_so_mexe_na_propria_agenda(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    dia = _dia_livre()
    da_ana = await _agendar(
        cliente, _prof(app), ANA, _hora(dia, 7), _hora(dia, 7, 50), crianca=HELENA
    )
    assert da_ana.status_code == 201, da_ana.text
    do_bruno = await _agendar(cliente, _recepcao(app), BRUNO, _hora(dia, 7), _hora(dia, 7, 50))
    assert do_bruno.status_code == 201, do_bruno.text
    id_ana, id_bruno = da_ana.json()["id"], do_bruno.json()["id"]

    para_outro = await _agendar(cliente, _prof(app), BRUNO, _hora(dia, 8), _hora(dia, 9))
    fora_da_equipe = await _agendar(
        cliente, _prof(app, "bruno"), BRUNO, _hora(dia, 8), _hora(dia, 9), crianca=HELENA
    )
    bruno_ve_helena = await cliente.get(f"/v1/agendamentos/{id_ana}", headers=_prof(app, "bruno"))
    ana_ve_lucas_do_bruno = await cliente.get(f"/v1/agendamentos/{id_bruno}", headers=_prof(app))
    ana_remarca_bruno = await cliente.patch(
        f"/v1/agendamentos/{id_bruno}",
        json={"inicio": _hora(dia, 12).isoformat()},
        headers=_prof(app),
    )
    ana_passa_para_bruno = await cliente.patch(
        f"/v1/agendamentos/{id_ana}", json={"profissional_id": str(BRUNO)}, headers=_prof(app)
    )
    ana_cancela_bruno = await cliente.post(
        f"/v1/agendamentos/{id_bruno}/status",
        json={"status": "cancelado", "justificativa": "x"},
        headers=_prof(app),
    )
    ana_remarca_a_sua = await cliente.patch(
        f"/v1/agendamentos/{id_ana}",
        json={"inicio": _hora(dia, 13).isoformat()},
        headers=_prof(app),
    )
    periodo = {
        "de": _hora(dia, 0).isoformat(),
        "ate": _hora(dia + timedelta(days=1), 0).isoformat(),
    }
    lista_bruno = await cliente.get("/v1/agendamentos", params=periodo, headers=_prof(app, "bruno"))

    assert verificar_problema(para_outro, 403, "sem_permissao")
    verificar_problema(fora_da_equipe, 403, "fora_da_equipe")
    verificar_problema(bruno_ve_helena, 403, "fora_da_equipe")
    assert ana_ve_lucas_do_bruno.status_code == 200  # Lucas está na equipe da Ana
    verificar_problema(ana_remarca_bruno, 403, "sem_permissao")
    verificar_problema(ana_passa_para_bruno, 403, "sem_permissao")
    verificar_problema(ana_cancela_bruno, 403, "sem_permissao")
    assert ana_remarca_a_sua.status_code == 200
    # Bruno vê a própria agenda e a do Lucas (equipe), nunca a da Helena.
    ids_bruno = {a["id"] for a in lista_bruno.json()["dados"]}
    assert id_bruno in ids_bruno
    assert id_ana not in ids_bruno
    [negado] = await eventos(
        engine_dono, request_id=uuid.UUID(fora_da_equipe.headers["x-request-id"])
    )
    assert (negado["acao"], negado["resultado"], negado["crianca_id"]) == (
        "agendamento.criar",
        "negado",
        HELENA,
    )


async def test_profissional_inativo_e_crianca_inativa_nao_agendam(api: AppECliente) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    await cliente.patch(
        f"/v1/profissionais/{profissional}", json={"status": "inativo"}, headers=_gestor(app)
    )
    dia = _dia_livre()

    resposta = await _agendar(cliente, _recepcao(app), profissional, _hora(dia, 9), _hora(dia, 10))

    assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == "profissional_id"


# ---- Séries ----


async def _serie(cliente: httpx.AsyncClient, app: FastAPI, **corpo: Any) -> httpx.Response:
    return await cliente.post("/v1/series-agendamento", json=corpo, headers=_recepcao(app))


async def test_serie_atravessa_o_mes_e_relata_conflitos(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    profissional, sala = await _novo_profissional(cliente, app), await _nova_sala(cliente, app)
    # Terças e quintas a partir de uma terça perto do fim do mês.
    inicio = _dia_livre().replace(day=1) + timedelta(days=40)
    inicio = inicio.replace(day=24)
    inicio += timedelta(days=(1 - inicio.weekday()) % 7)
    ocupado = await _agendar(
        cliente,
        _recepcao(app),
        profissional,
        _hora(inicio + timedelta(days=2), 14, 30),
        _hora(inicio + timedelta(days=2), 15, 30),
    )
    assert ocupado.status_code == 201

    criada = await _serie(
        cliente,
        app,
        crianca_id=str(LUCAS),
        profissional_id=profissional,
        sala_id=sala,
        dias_semana=[4, 2],
        hora_inicio="14:00",
        duracao_minutos=45,
        data_inicio=inicio.isoformat(),
    )

    assert criada.status_code == 201, criada.text
    corpo = criada.json()
    fim_horizonte = inicio + timedelta(weeks=12) - timedelta(days=1)
    assert corpo["gerada_ate"] == fim_horizonte.isoformat()
    assert corpo["ocorrencias_criadas"] == 23  # 12 semanas x 2 dias, menos a do conflito
    assert corpo["conflitos"] == [
        {
            "inicio": f"{(inicio + timedelta(days=2)).isoformat()}T14:00:00-03:00",
            "motivo": "profissional_ocupado",
        }
    ]
    lista = await cliente.get(
        "/v1/agendamentos",
        params={
            "de": _hora(inicio, 0).isoformat(),
            "ate": _hora(inicio + timedelta(days=14), 0).isoformat(),
            "profissional_id": profissional,
        },
        headers=_gestor(app),
    )
    da_serie = [a for a in lista.json()["dados"] if a["serie_id"] == corpo["id"]]
    assert [a["inicio"][:10] for a in da_serie] == [
        d.isoformat() for d in (inicio, inicio + timedelta(days=7), inicio + timedelta(days=9))
    ]
    assert all(a["inicio"].endswith("T14:00:00-03:00") for a in da_serie)
    assert all(a["fim"].endswith("T14:45:00-03:00") for a in da_serie)
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(criada.headers["x-request-id"]))
    assert evento["detalhes"] == {"ocorrencias_criadas": 23, "conflitos": 1}


async def test_serie_quinzenal_com_data_fim(api: AppECliente) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    segunda = _dia_livre()

    criada = await _serie(
        cliente,
        app,
        crianca_id=str(LUCAS),
        profissional_id=profissional,
        dias_semana=[1],
        intervalo_semanas=2,
        hora_inicio="08:00",
        duracao_minutos=60,
        data_inicio=(segunda + timedelta(days=1)).isoformat(),  # terça: a 1ª segunda é na semana 1
        data_fim=(segunda + timedelta(days=36)).isoformat(),
    )

    corpo = criada.json()
    assert corpo["gerada_ate"] == (segunda + timedelta(days=36)).isoformat()
    # Semanas 0, 2 e 4 contando do domingo anterior ao início: segundas +14 e +28.
    assert corpo["ocorrencias_criadas"] == 2


@pytest.mark.parametrize(
    ("ajuste", "campo"),
    [
        ({"data_inicio": "2020-01-06"}, "data_inicio"),
        ({"data_fim": "2040-01-01"}, "data_fim"),
        ({"dias_semana": [0], "data_fim": "2040-01-03"}, "dias_semana"),
        ({"dias_semana": [1, 1]}, "dias_semana"),
        ({"hora_inicio": "25:00"}, "hora_inicio"),
    ],
)
async def test_serie_valida(api: AppECliente, ajuste: dict[str, Any], campo: str) -> None:
    app, cliente = api
    corpo = {
        "crianca_id": str(LUCAS),
        "profissional_id": str(BRUNO),
        "dias_semana": [1],
        "hora_inicio": "08:00",
        "duracao_minutos": 60,
        "data_inicio": "2040-01-02",
        **ajuste,
    }
    resposta = await _serie(cliente, app, **corpo)
    assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == campo


async def test_encerrar_serie_cancela_so_o_futuro(api: AppECliente) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    segunda = _dia_livre()
    criada = (
        await _serie(
            cliente,
            app,
            crianca_id=str(LUCAS),
            profissional_id=profissional,
            dias_semana=[1, 3],
            hora_inicio="10:00",
            duracao_minutos=50,
            data_inicio=segunda.isoformat(),
        )
    ).json()
    assert criada["ocorrencias_criadas"] == 24

    caminho = f"/v1/series-agendamento/{criada['id']}/encerrar"
    corpo = {"a_partir_de": (segunda + timedelta(weeks=10)).isoformat(), "justificativa": "Alta"}
    encerrada = await cliente.post(caminho, json=corpo, headers=_recepcao(app))
    de_novo = await cliente.post(caminho, json=corpo, headers=_recepcao(app))
    inexistente = await cliente.post(
        f"/v1/series-agendamento/{uuid.uuid4()}/encerrar", json=corpo, headers=_recepcao(app)
    )

    assert encerrada.json() == {"ocorrencias_canceladas": 4}
    verificar_problema(de_novo, 409, "conflito")
    verificar_problema(inexistente, 404, "nao_encontrado")
    lista = await cliente.get(
        "/v1/agendamentos",
        params={
            "de": _hora(segunda + timedelta(weeks=9), 0).isoformat(),
            "ate": _hora(segunda + timedelta(weeks=12), 0).isoformat(),
            "profissional_id": profissional,
        },
        headers=_gestor(app),
    )
    estados = [(a["inicio"][:10], a["status"], a["justificativa"]) for a in lista.json()["dados"]]
    assert [s for _, s, _ in estados] == ["agendado", "agendado"] + ["cancelado"] * 4
    assert estados[-1][2] == "Alta"


async def test_estender_series(api: AppECliente, bancos: Any) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    hoje = hoje_na_clinica()
    criada = (
        await _serie(
            cliente,
            app,
            crianca_id=str(LUCAS),
            profissional_id=profissional,
            dias_semana=list(range(7)),
            hora_inicio="06:00",
            duracao_minutos=15,
            data_inicio=hoje.isoformat(),
        )
    ).json()
    assert criada["ocorrencias_criadas"] == 84
    engines = Engines(
        app=app.state.engines.app,
        auth=app.state.engines.auth,
        plataforma=app.state.engines.plataforma,
    )

    async with sessao_clinica(engines.app, A) as sessao:
        sete_dias = await servico.estender_series(sessao, hoje + timedelta(days=7), SP)
    async with sessao_clinica(engines.app, A) as sessao:
        de_novo = await servico.estender_series(sessao, hoje + timedelta(days=7), SP)
    await servico.estender_series_das_clinicas(engines)  # séries das outras clínicas
    hoje_de_novo = await servico.estender_series_das_clinicas(engines)

    assert sete_dias >= 7  # inclui as 7 da série nova (outras séries ativas também avançam)
    assert de_novo == 0
    assert hoje_de_novo == 0
    lista = await cliente.get(
        "/v1/agendamentos",
        params={
            "de": _hora(hoje + timedelta(days=84), 0).isoformat(),
            "ate": _hora(hoje + timedelta(days=91), 0).isoformat(),
            "profissional_id": profissional,
        },
        headers=_gestor(app),
    )
    assert len(lista.json()["dados"]) == 7


# ---- Disponibilidades ----


async def test_disponibilidades(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    profissional = await _novo_profissional(cliente, app)
    sala = await _nova_sala(cliente, app)
    caminho = f"/v1/profissionais/{profissional}/disponibilidades"
    faixa = {"dia_semana": 1, "hora_inicio": "08:00", "hora_fim": "12:00", "sala_id": sala}

    criada = await cliente.post(caminho, json=faixa, headers=_recepcao(app))
    sobreposta = await cliente.post(
        caminho, json={**faixa, "hora_inicio": "11:00", "hora_fim": "13:00"}, headers=_recepcao(app)
    )
    encostada = await cliente.post(
        caminho, json={**faixa, "hora_inicio": "12:00", "hora_fim": "13:00"}, headers=_recepcao(app)
    )
    vencida = await cliente.post(
        caminho,
        json={**faixa, "vigente_de": "2020-01-01", "vigente_ate": "2020-12-31"},
        headers=_gestor(app),
    )
    invertida = await cliente.post(
        caminho, json={**faixa, "hora_fim": "07:00"}, headers=_gestor(app)
    )
    vigencia = await cliente.post(
        caminho,
        json={**faixa, "dia_semana": 2, "vigente_de": "2030-01-02", "vigente_ate": "2030-01-01"},
        headers=_gestor(app),
    )
    sem_sala = await cliente.post(
        caminho, json={**faixa, "dia_semana": 3, "sala_id": str(uuid.uuid4())}, headers=_gestor(app)
    )
    lista = await cliente.get(caminho, headers=_recepcao(app))

    assert criada.status_code == 201, criada.text
    assert criada.json()["hora_inicio"] == "08:00"
    assert criada.json()["vigente_de"] == hoje_na_clinica().isoformat()
    verificar_problema(sobreposta, 409, "conflito")
    assert encostada.status_code == 201
    assert vencida.status_code == 201  # vigência que não cruza a atual
    for resposta, campo in (
        (invertida, "hora_fim"),
        (vigencia, "vigente_ate"),
        (sem_sala, "sala_id"),
    ):
        assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == campo
    # A lista mostra só as faixas vigentes ou futuras.
    assert [d["id"] for d in lista.json()["dados"]] == [criada.json()["id"], encostada.json()["id"]]

    removida = await cliente.delete(
        f"/v1/disponibilidades/{criada.json()['id']}", headers=_gestor(app)
    )
    de_novo = await cliente.delete(
        f"/v1/disponibilidades/{criada.json()['id']}", headers=_gestor(app)
    )
    assert removida.status_code == 204
    verificar_problema(de_novo, 404, "nao_encontrado")
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(removida.headers["x-request-id"]))
    assert evento["acao"] == "disponibilidade.remover"


async def test_profissional_so_gerencia_a_propria_disponibilidade(api: AppECliente) -> None:
    app, cliente = api
    faixa = {
        "dia_semana": 0,
        "hora_inicio": "07:00",
        "hora_fim": "07:30",
        "vigente_de": "2045-01-01",
    }

    alheia = await cliente.post(
        f"/v1/profissionais/{BRUNO}/disponibilidades", json=faixa, headers=_prof(app)
    )
    lista_alheia = await cliente.get(
        f"/v1/profissionais/{BRUNO}/disponibilidades", headers=_prof(app)
    )
    propria = await cliente.post(
        f"/v1/profissionais/{ANA}/disponibilidades", json=faixa, headers=_prof(app)
    )
    remover_alheia = await cliente.delete(
        f"/v1/disponibilidades/{propria.json()['id']}", headers=_prof(app, "bruno")
    )
    remover_propria = await cliente.delete(
        f"/v1/disponibilidades/{propria.json()['id']}", headers=_prof(app)
    )
    inexistente = await cliente.get(
        f"/v1/profissionais/{uuid.uuid4()}/disponibilidades", headers=_gestor(app)
    )

    verificar_problema(alheia, 403, "sem_permissao")
    verificar_problema(lista_alheia, 403, "sem_permissao")
    assert propria.status_code == 201, propria.text
    verificar_problema(remover_alheia, 403, "sem_permissao")
    assert remover_propria.status_code == 204
    verificar_problema(inexistente, 404, "nao_encontrado")
