"""Sessões (registro com Idempotency-Key, medidas conforme o objetivo, autoria, presença do
agendamento e pendências do Meu dia), observações dos profissionais e o painel de evolução."""

import asyncio
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.nucleo.cifra import CifraCampos
from neurothay.seeds.carga import id_seed
from tests.acesso import A, eventos, hoje_na_clinica, token_seed
from tests.apoio import AppECliente, verificar_problema
from tests.crianca_teste import (
    ANA,
    AREA_AUTONOMIA,
    AREA_COMUNICACAO,
    BRUNO,
    HAB_PEDIR,
    HAB_VESTIR,
    nova_crianca,
    novo_agendamento,
    passado_livre,
)

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]

LUCAS = id_seed("alfa", "crianca", "lucas")
SP = ZoneInfo("America/Sao_Paulo")


def _prof(app: FastAPI, chave: str = "ana") -> dict[str, str]:
    return token_seed(app, "alfa", chave, "profissional")


def _chave() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def _plano(
    cliente: httpx.AsyncClient, app: FastAPI, crianca: uuid.UUID
) -> dict[str, dict[str, Any]]:
    """Plano vigente com um objetivo de cada medida; devolve os objetivos por tipo."""
    rascunho = (
        await cliente.post(f"/v1/criancas/{crianca}/planos", json={}, headers=_prof(app))
    ).json()
    base = {
        "horizonte": "curto",
        "descricao": "Objetivo de teste",
        "criterio_alcance": "Meta definida",
    }
    corpos = {
        "percentual": {
            **base,
            "area_id": str(AREA_COMUNICACAO),
            "tipo_medida": "percentual",
            "meta_valor": 80,
            "habilidade_ids": [str(HAB_PEDIR)],
        },
        "escala": {
            **base,
            "area_id": str(AREA_AUTONOMIA),
            "tipo_medida": "escala",
            "escala_min": 0,
            "escala_max": 4,
            "meta_valor": 3,
            "habilidade_ids": [str(HAB_VESTIR), str(HAB_PEDIR)],
        },
        "frequencia": {
            **base,
            "area_id": str(AREA_COMUNICACAO),
            "tipo_medida": "frequencia",
            "meta_valor": 4,
        },
        "suspenso": {**base, "area_id": str(AREA_COMUNICACAO), "tipo_medida": "percentual"},
    }
    objetivos = {}
    for chave, corpo in corpos.items():
        resposta = await cliente.post(
            f"/v1/planos/{rascunho['id']}/objetivos", json=corpo, headers=_prof(app)
        )
        assert resposta.status_code == 201, resposta.text
        objetivos[chave] = resposta.json()
    hoje = hoje_na_clinica()
    publicado = await cliente.post(
        f"/v1/planos/{rascunho['id']}/publicar",
        json={
            "vigente_desde": hoje.isoformat(),
            "data_proxima_revisao": (hoje + timedelta(days=90)).isoformat(),
        },
        headers=_prof(app),
    )
    assert publicado.status_code == 200, publicado.text
    await cliente.patch(
        f"/v1/objetivos/{objetivos['suspenso']['id']}",
        json={"status": "suspenso"},
        headers=_prof(app),
    )
    return objetivos


async def _registrar(
    cliente: httpx.AsyncClient,
    app: FastAPI,
    corpo: dict[str, Any],
    chave: str = "ana",
    cabecalhos: dict[str, str] | None = None,
) -> httpx.Response:
    return await cliente.post(
        "/v1/sessoes", json=corpo, headers={**_prof(app, chave), **(cabecalhos or _chave())}
    )


async def test_registro_idempotente_medidas_e_presenca(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA, BRUNO)
    objetivos = await _plano(cliente, app, crianca)
    agendamento = await novo_agendamento(engine_dono, crianca, ANA, passado_livre())
    corpo = {
        "agendamento_id": str(agendamento),
        "atividades": ["Jogo de turnos"],
        "medidas": [
            {"objetivo_id": objetivos["percentual"]["id"], "acertos": 7, "tentativas": 9},
            {"objetivo_id": objetivos["escala"]["id"], "valor": 3, "observacao": "Com apoio"},
            {"objetivo_id": objetivos["frequencia"]["id"], "valor": 2},
        ],
        "observacoes": "Texto fictício da sessão.",
    }
    chave = _chave()
    primeira = await _registrar(cliente, app, corpo, cabecalhos=chave)
    assert primeira.status_code == 201, primeira.text
    sessao = primeira.json()
    assert primeira.headers["location"] == f"/v1/sessoes/{sessao['id']}"
    assert (sessao["status"], sessao["profissional_nome"], sessao["profissao"]) == (
        "finalizada",
        "Ana Souza",
        "fonoaudiologia",
    )
    assert sessao["observacoes"] == "Texto fictício da sessão."
    valores = {m["tipo_medida"]: m["valor"] for m in sessao["medidas"]}
    assert valores == {"percentual": 77.78, "escala": 3, "frequencia": 2}

    # Mesma chave e corpo: a mesma resposta, sem duplicar; corpo diferente: 422.
    repetida = await _registrar(cliente, app, corpo, cabecalhos=chave)
    assert repetida.status_code == 201
    assert repetida.headers["idempotent-replayed"] == "true"
    assert repetida.json() == sessao
    assert repetida.headers["location"] == f"/v1/sessoes/{sessao['id']}"
    divergente = await _registrar(cliente, app, {**corpo, "atividades": []}, cabecalhos=chave)
    verificar_problema(divergente, 422, "idempotencia_divergente")
    # Outra chave para o mesmo atendimento: o banco garante uma sessão por agendamento.
    verificar_problema(await _registrar(cliente, app, corpo), 409, "conflito")
    sem_chave = await cliente.post("/v1/sessoes", json=corpo, headers=_prof(app))
    verificar_problema(sem_chave, 400, "requisicao_invalida")

    async with engine_dono.connect() as conexao:
        total = await conexao.scalar(
            text("SELECT count(*) FROM neurothay.sessoes WHERE agendamento_id = :a"),
            {"a": agendamento},
        )
        status = await conexao.scalar(
            text("SELECT status FROM neurothay.agendamentos WHERE id = :a"), {"a": agendamento}
        )
        cifrado = await conexao.scalar(
            text("SELECT observacoes_cifrado FROM neurothay.sessoes WHERE id = :s"),
            {"s": uuid.UUID(sessao["id"])},
        )
    assert (total, status) == (1, "realizado")
    assert b"fict" not in bytes(cifrado)
    assert (
        CifraCampos.de_desenvolvimento().decifrar(
            A,
            bytes(cifrado),
            tabela="sessoes",
            coluna="observacoes_cifrado",
            registro_id=uuid.UUID(sessao["id"]),
        )
        == "Texto fictício da sessão."
    )
    acoes = [
        e["acao"]
        for e in await eventos(engine_dono, request_id=uuid.UUID(primeira.headers["x-request-id"]))
    ]
    assert acoes == ["agendamento.status", "sessao.registrar"]


async def test_registro_concorrente_com_a_mesma_chave(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    await _plano(cliente, app, crianca)
    agendamento = await novo_agendamento(engine_dono, crianca, ANA, passado_livre())
    corpo = {"agendamento_id": str(agendamento), "medidas": []}
    chave = _chave()
    respostas = await asyncio.gather(
        *(_registrar(cliente, app, corpo, cabecalhos=chave) for _ in range(3))
    )
    assert [r.status_code for r in respostas] == [201, 201, 201]
    assert len({r.json()["id"] for r in respostas}) == 1


@pytest.mark.parametrize(
    ("medida", "campo"),
    [
        ({"tipo": "escala", "valor": 5}, "medidas[0].valor"),
        ({"tipo": "escala", "valor": 2.5}, "medidas[0].valor"),
        ({"tipo": "percentual", "valor": 101}, "medidas[0].valor"),
        ({"tipo": "frequencia", "valor": 1.5}, "medidas[0].valor"),
        ({"tipo": "frequencia", "acertos": 1, "tentativas": 2}, "medidas[0].acertos"),
        ({"tipo": "percentual", "acertos": 5, "tentativas": 4}, "medidas[0].acertos"),
        ({"tipo": "percentual", "acertos": 5}, "medidas[0].tentativas"),
        ({"tipo": "percentual"}, "medidas[0].valor"),
        ({"tipo": "suspenso", "valor": 50}, "medidas[0].objetivo_id"),
    ],
)
async def test_medida_conforme_o_objetivo(
    api: AppECliente, engine_dono: AsyncEngine, medida: dict[str, Any], campo: str
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    objetivos = await _plano(cliente, app, crianca)
    agendamento = await novo_agendamento(engine_dono, crianca, ANA, passado_livre())
    tipo = medida.pop("tipo")
    corpo = {
        "agendamento_id": str(agendamento),
        "medidas": [{"objetivo_id": objetivos[tipo]["id"], **medida}],
    }
    resposta = await _registrar(cliente, app, corpo)
    assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == campo


async def test_regras_do_atendimento(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA, BRUNO)
    objetivos = await _plano(cliente, app, crianca)
    do_bruno = await novo_agendamento(engine_dono, crianca, BRUNO, passado_livre())
    falta = await novo_agendamento(engine_dono, crianca, ANA, passado_livre(), "falta")
    cancelado = await novo_agendamento(engine_dono, crianca, ANA, passado_livre(), "cancelado")
    futuro = await novo_agendamento(
        engine_dono, crianca, ANA, passado_livre() + timedelta(days=365 * 40)
    )
    livre = await novo_agendamento(engine_dono, crianca, ANA, passado_livre())

    def corpo(
        agendamento: uuid.UUID, medidas: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        return {"agendamento_id": str(agendamento), "medidas": medidas or []}

    verificar_problema(await _registrar(cliente, app, corpo(do_bruno)), 403, "sem_permissao")
    for agendamento in (falta, cancelado, futuro):
        verificar_problema(await _registrar(cliente, app, corpo(agendamento)), 409, "conflito")
    inexistente = await _registrar(cliente, app, corpo(uuid.uuid4()))
    assert (
        verificar_problema(inexistente, 422, "validacao")["erros"][0]["campo"] == "agendamento_id"
    )
    # Carla não está na equipe da criança.
    fora = await _registrar(cliente, app, corpo(livre), chave="carla")
    verificar_problema(fora, 403, "fora_da_equipe")
    repetido = corpo(
        livre,
        [
            {"objetivo_id": objetivos["frequencia"]["id"], "valor": 1},
            {"objetivo_id": objetivos["frequencia"]["id"], "valor": 2},
        ],
    )
    resposta = await _registrar(cliente, app, repetido)
    assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == (
        "medidas[1].objetivo_id"
    )
    # Objetivo de outra criança (a do plano dos seeds).
    lucas_objetivo = id_seed("alfa", "objetivo", "v2", "pedir")
    resposta = await _registrar(
        cliente, app, corpo(livre, [{"objetivo_id": str(lucas_objetivo), "valor": 50}])
    )
    verificar_problema(resposta, 422, "validacao")


async def test_rascunho_edicao_autoria_e_invalidacao(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA, BRUNO)
    objetivos = await _plano(cliente, app, crianca)
    agendamento = await novo_agendamento(
        engine_dono, crianca, ANA, passado_livre(), status="realizado"
    )
    rascunho = await _registrar(
        cliente,
        app,
        {
            "agendamento_id": str(agendamento),
            "medidas": [{"objetivo_id": objetivos["escala"]["id"], "valor": 1}],
            "finalizar": False,
        },
    )
    assert rascunho.status_code == 201, rascunho.text
    sessao = f"/v1/sessoes/{rascunho.json()['id']}"
    assert rascunho.json()["status"] == "rascunho"
    assert rascunho.json()["finalizada_em"] is None

    # O agendamento já estava realizado: nenhum evento de presença.
    acoes = [
        e["acao"]
        for e in await eventos(engine_dono, request_id=uuid.UUID(rascunho.headers["x-request-id"]))
    ]
    assert acoes == ["sessao.registrar"]
    # Só o autor altera; o colega da equipe só lê.
    bruno = _prof(app, "bruno")
    lido = await cliente.get(sessao, headers=bruno)
    assert lido.status_code == 200
    verificar_problema(
        await cliente.patch(sessao, json={"atividades": ["x"]}, headers=bruno), 403, "sem_permissao"
    )
    verificar_problema(
        await cliente.post(f"{sessao}/finalizar", headers=bruno), 403, "sem_permissao"
    )
    invalidar_rascunho = await cliente.post(
        f"{sessao}/invalidar", json={"motivo": "Registro errado"}, headers=_prof(app)
    )
    verificar_problema(invalidar_rascunho, 409, "conflito")

    editado = await cliente.patch(
        sessao,
        json={
            "medidas": [{"objetivo_id": objetivos["percentual"]["id"], "valor": 40}],
            "observacoes": "Rascunho fictício",
        },
        headers={**_prof(app), "If-Match": lido.headers["etag"]},
    )
    assert editado.status_code == 200, editado.text
    assert [m["tipo_medida"] for m in editado.json()["medidas"]] == ["percentual"]
    velho = await cliente.patch(
        sessao, json={"atividades": []}, headers={**_prof(app), "If-Match": lido.headers["etag"]}
    )
    verificar_problema(velho, 412, "precondicao_falhou")

    finalizada = await cliente.post(f"{sessao}/finalizar", headers=_prof(app))
    assert finalizada.json()["status"] == "finalizada"
    verificar_problema(
        await cliente.post(f"{sessao}/finalizar", headers=_prof(app)), 409, "conflito"
    )
    sem_motivo = await cliente.patch(sessao, json={"atividades": ["Jogo"]}, headers=_prof(app))
    assert verificar_problema(sem_motivo, 422, "validacao")["erros"][0]["campo"] == (
        "motivo_alteracao"
    )
    # O objetivo medido continua aceito mesmo suspenso depois (medidas já gravadas).
    await cliente.patch(
        f"/v1/objetivos/{objetivos['percentual']['id']}",
        json={"status": "suspenso"},
        headers=_prof(app),
    )
    corrigida = await cliente.patch(
        sessao,
        json={
            "medidas": [{"objetivo_id": objetivos["percentual"]["id"], "valor": 45}],
            "observacoes": "",
            "motivo_alteracao": "Valor digitado errado",
        },
        headers=_prof(app),
    )
    assert corrigida.status_code == 200, corrigida.text
    assert corrigida.json()["medidas"][0]["valor"] == 45
    assert corrigida.json()["observacoes"] is None
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(corrigida.headers["x-request-id"]))
    assert evento["acao"] == "sessao.atualizar"
    assert evento["detalhes"]["motivo_alteracao"] == "Valor digitado errado"
    async with engine_dono.connect() as conexao:
        historico = await conexao.scalar(
            text(
                "SELECT count(*) FROM neurothay.historico_alteracoes"
                " WHERE tabela = 'sessao_objetivos' AND operacao = 'UPDATE'"
                " AND registro_id IN (SELECT id FROM neurothay.sessao_objetivos"
                "  WHERE sessao_id = :s)"
            ),
            {"s": uuid.UUID(rascunho.json()["id"])},
        )
    assert historico == 1

    invalidada = await cliente.post(
        f"{sessao}/invalidar", json={"motivo": "Sessão de outra criança"}, headers=_prof(app)
    )
    assert (invalidada.json()["status"], invalidada.json()["motivo_invalidacao"]) == (
        "invalidada",
        "Sessão de outra criança",
    )
    verificar_problema(
        await cliente.patch(sessao, json={"atividades": []}, headers=_prof(app)),
        409,
        "conflito",
    )


async def test_lista_de_sessoes(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    await _plano(cliente, app, crianca)
    inicios = sorted(passado_livre() for _ in range(3))
    for inicio in inicios:
        agendamento = await novo_agendamento(engine_dono, crianca, ANA, inicio)
        resposta = await _registrar(
            cliente, app, {"agendamento_id": str(agendamento), "medidas": [], "observacoes": "x"}
        )
        assert resposta.status_code == 201
    pagina = await cliente.get(
        "/v1/sessoes", params={"crianca_id": str(crianca), "limite": 2}, headers=_prof(app)
    )
    assert pagina.status_code == 200, pagina.text
    dados = pagina.json()["dados"]
    assert len(dados) == 2
    assert dados[0]["observacoes"] is None
    resto = await cliente.get(
        "/v1/sessoes",
        params={
            "crianca_id": str(crianca),
            "limite": 2,
            "cursor": pagina.json()["paginacao"]["proximo_cursor"],
        },
        headers=_prof(app),
    )
    assert len(resto.json()["dados"]) == 1
    assert resto.json()["paginacao"]["proximo_cursor"] is None
    datas = [s["realizada_em"] for s in [*dados, *resto.json()["dados"]]]
    assert datas == sorted(datas, reverse=True)
    dia = inicios[0].astimezone(SP).date()
    filtrado = await cliente.get(
        "/v1/sessoes",
        params={
            "crianca_id": str(crianca),
            "status": "finalizada",
            "profissional_id": str(ANA),
            "de": dia.isoformat(),
            "ate": dia.isoformat(),
        },
        headers=_prof(app),
    )
    assert [s["realizada_em"][:10] for s in filtrado.json()["dados"]] == [dia.isoformat()]
    fora = await cliente.get(
        "/v1/sessoes", params={"crianca_id": str(crianca)}, headers=_prof(app, "carla")
    )
    verificar_problema(fora, 403, "fora_da_equipe")
    # Sem filtro, só sessões de crianças da equipe de quem pede.
    todas = await cliente.get("/v1/sessoes", params={"limite": 100}, headers=_prof(app, "carla"))
    assert str(crianca) not in {s["crianca_id"] for s in todas.json()["dados"]}
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(pagina.headers["x-request-id"]))
    assert (evento["acao"], evento["crianca_id"]) == ("sessao.listar", crianca)


async def test_meu_dia_sem_a_pendencia_depois_do_registro(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    await _plano(cliente, app, crianca)
    # Fora da grade dos seeds (que usa horas cheias): 5h10 de ontem.
    ontem = datetime.combine(hoje_na_clinica() - timedelta(days=1), time(5, 10), tzinfo=SP)
    agendamento = await novo_agendamento(engine_dono, crianca, ANA, ontem)

    async def pendentes() -> set[str]:
        meu_dia = await cliente.get("/v1/painel/meu-dia", headers=_prof(app))
        return {a["id"] for a in meu_dia.json()["sessoes_pendentes"]}

    assert str(agendamento) in await pendentes()
    resposta = await _registrar(cliente, app, {"agendamento_id": str(agendamento), "medidas": []})
    assert resposta.status_code == 201, resposta.text
    assert str(agendamento) not in await pendentes()


async def test_observacoes_profissionais(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA, BRUNO)
    caminho = f"/v1/criancas/{crianca}/observacoes-profissionais"
    hoje = hoje_na_clinica()
    futura = await cliente.post(
        caminho,
        json={"texto": "Texto", "data_referencia": (hoje + timedelta(days=1)).isoformat()},
        headers=_prof(app),
    )
    assert verificar_problema(futura, 422, "validacao")["erros"][0]["campo"] == "data_referencia"
    criada = await cliente.post(caminho, json={"texto": "Observação fictícia"}, headers=_prof(app))
    assert criada.status_code == 201, criada.text
    observacao = criada.json()
    assert observacao["autor"] == {
        "nome": "Ana Souza",
        "tipo": "profissional",
        "profissao": "fonoaudiologia",
        "profissional_id": str(ANA),
    }
    assert observacao["data_referencia"] == hoje.isoformat()
    antiga = await cliente.post(
        caminho,
        json={"texto": "Mais antiga", "data_referencia": "2026-01-10"},
        headers=_prof(app, "bruno"),
    )
    invalidar = f"/v1/observacoes-profissionais/{observacao['id']}/invalidar"
    outro = await cliente.post(
        invalidar, json={"motivo": "Engano meu"}, headers=_prof(app, "bruno")
    )
    verificar_problema(outro, 403, "sem_permissao")
    invalidada = await cliente.post(
        invalidar, json={"motivo": "Criança errada"}, headers=_prof(app)
    )
    assert invalidada.json()["invalidada_em"] is not None
    verificar_problema(
        await cliente.post(invalidar, json={"motivo": "De novo"}, headers=_prof(app)),
        409,
        "conflito",
    )
    pagina = (await cliente.get(caminho, params={"limite": 1}, headers=_prof(app))).json()
    assert [o["id"] for o in pagina["dados"]] == [antiga.json()["id"]]  # a mais recente
    resto = await cliente.get(
        caminho,
        params={"cursor": pagina["paginacao"]["proximo_cursor"]},
        headers=_prof(app),
    )
    assert [o["texto"] for o in resto.json()["dados"]] == ["Observação fictícia"]
    janeiro = await cliente.get(
        caminho, params={"de": "2026-01-01", "ate": "2026-01-31"}, headers=_prof(app)
    )
    assert [o["texto"] for o in janeiro.json()["dados"]] == ["Mais antiga"]
    fora = await cliente.get(caminho, headers=_prof(app, "carla"))
    verificar_problema(fora, 403, "fora_da_equipe")


async def test_evolucao_com_comparacao(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    objetivos = await _plano(cliente, app, crianca)
    datas = [date(2015, 3, 2), date(2015, 3, 9), date(2016, 3, 7)]
    sessoes = []
    for dia, (percentual, escala) in zip(datas, ((40, 1), (60, 2), (90, 4)), strict=True):
        inicio = datetime.combine(dia, time(6, 5), tzinfo=SP)
        agendamento = await novo_agendamento(engine_dono, crianca, ANA, inicio)
        resposta = await _registrar(
            cliente,
            app,
            {
                "agendamento_id": str(agendamento),
                "medidas": [
                    {"objetivo_id": objetivos["percentual"]["id"], "valor": percentual},
                    {"objetivo_id": objetivos["escala"]["id"], "valor": escala},
                ],
            },
        )
        sessoes.append(resposta.json()["id"])
    await novo_agendamento(
        engine_dono, crianca, ANA, datetime.combine(date(2016, 3, 8), time(7), tzinfo=SP), "falta"
    )
    # Sessão invalidada não entra.
    await cliente.post(
        f"/v1/sessoes/{sessoes[2]}/invalidar",
        json={"motivo": "Registro errado"},
        headers=_prof(app),
    )
    resposta = await cliente.get(
        f"/v1/criancas/{crianca}/evolucao",
        params={
            "de": "2015-03-01",
            "ate": "2015-03-31",
            "comparar_de": "2016-01-01",
            "comparar_ate": "2016-12-31",
        },
        headers=_prof(app),
    )
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["periodo"] == {"de": "2015-03-01", "ate": "2015-03-31"}
    assert corpo["comparacao"] == {"de": "2016-01-01", "ate": "2016-12-31"}
    por_tipo = {o["tipo_medida"]: o for o in corpo["objetivos"] if o["status"] != "suspenso"}
    percentual = por_tipo["percentual"]
    assert [(p["data"], p["valor"]) for p in percentual["serie"]] == [
        ("2015-03-02", 40),
        ("2015-03-09", 60),
    ]
    assert (percentual["media_periodo"], percentual["media_comparacao"], percentual["delta"]) == (
        50,
        None,
        None,
    )
    assert por_tipo["frequencia"]["serie"] == []
    pedir = next(h for h in corpo["habilidades"] if h["habilidade_id"] == str(HAB_PEDIR))
    # Sessão 1: (40 + 25) / 2; sessão 2: (60 + 50) / 2.
    assert [p["valor"] for p in pedir["serie"]] == [32.5, 55]
    assert corpo["contagem_objetivos"] == {
        "em_andamento": 3,
        "alcancado": 0,
        "suspenso": 1,
        "reavaliar": 0,
    }
    assert corpo["frequencia"]["realizadas"] == 2
    assert corpo["frequencia"]["faltas"] == 0
    so_autonomia = await cliente.get(
        f"/v1/criancas/{crianca}/evolucao",
        params={"de": "2016-01-01", "ate": "2016-12-31", "area_id": str(AREA_AUTONOMIA)},
        headers=_prof(app),
    )
    [escala] = so_autonomia.json()["objetivos"]
    assert escala["serie"] == []  # a única sessão de 2016 foi invalidada
    assert so_autonomia.json()["frequencia"] == {
        "previstas": 2,
        "realizadas": 1,
        "faltas": 1,
        "canceladas": 0,
        "taxa_presenca": 50.0,
    }
    for params, campo in (
        ({"de": "2016-02-01", "ate": "2016-01-01"}, "ate"),
        ({"de": "2010-01-01", "ate": "2016-01-01"}, "ate"),
        ({"de": "2016-01-01", "ate": "2016-02-01", "comparar_de": "2015-01-01"}, "comparar_ate"),
        (
            {
                "de": "2016-01-01",
                "ate": "2016-02-01",
                "comparar_de": "2015-02-01",
                "comparar_ate": "2015-01-01",
            },
            "comparar_ate",
        ),
    ):
        invalido = await cliente.get(
            f"/v1/criancas/{crianca}/evolucao", params=params, headers=_prof(app)
        )
        assert verificar_problema(invalido, 422, "validacao")["erros"][0]["campo"] == campo
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(resposta.headers["x-request-id"]))
    assert (evento["acao"], evento["crianca_id"]) == ("evolucao.ler", crianca)


async def test_evolucao_dos_seeds(api: AppECliente) -> None:
    app, cliente = api
    hoje = hoje_na_clinica()
    resposta = await cliente.get(
        f"/v1/criancas/{LUCAS}/evolucao",
        params={
            "de": (hoje - timedelta(days=90)).isoformat(),
            "ate": hoje.isoformat(),
            "comparar_de": (hoje - timedelta(days=180)).isoformat(),
            "comparar_ate": (hoje - timedelta(days=91)).isoformat(),
        },
        headers=_prof(app),
    )
    assert resposta.status_code == 200, resposta.text
    objetivos = {o["descricao"]: o for o in resposta.json()["objetivos"]}
    pedir = objetivos["Pedir ajuda ou pausa com cartão ou fala"]
    assert len(pedir["serie"]) >= 8
    assert pedir["delta"] is not None
    assert pedir["delta"] > 0
    assert resposta.json()["frequencia"]["realizadas"] > 0
    assert {h["nome"] for h in resposta.json()["habilidades"]} >= {
        "Pedir ajuda ou pausa",
        "Vestir-se",
    }
    gestor = token_seed(app, "alfa", "renata", "gestor")
    negado = await cliente.get(
        f"/v1/criancas/{LUCAS}/evolucao",
        params={"de": hoje.isoformat(), "ate": hoje.isoformat()},
        headers=gestor,
    )
    verificar_problema(negado, 403, "sem_permissao")
