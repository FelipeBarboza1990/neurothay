"""Plano terapêutico versionado: rascunho, cópia, publicação, encerramento, o gatilho do plano
fechado traduzido em 409, objetivos (medida e acompanhamento), itens, ETag e auditoria; e o
catálogo de áreas e habilidades."""

import uuid
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.seeds.carga import id_seed
from tests.acesso import eventos, hoje_na_clinica, token_seed
from tests.apoio import AppECliente, verificar_problema
from tests.crianca_teste import (
    ANA,
    AREA_AUTONOMIA,
    AREA_COMUNICACAO,
    BRUNO,
    HAB_PEDIR,
    HAB_VESTIR,
    nova_crianca,
)

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]


def _ana(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "ana", "profissional")


def _objetivo(**extra: Any) -> dict[str, Any]:
    return {
        "area_id": str(AREA_COMUNICACAO),
        "horizonte": "curto",
        "descricao": "Pedir ajuda com cartão",
        "criterio_alcance": "80% em 3 sessões seguidas",
        "tipo_medida": "percentual",
        "meta_valor": 80,
        "habilidade_ids": [str(HAB_PEDIR)],
        **extra,
    }


async def _rascunho(
    cliente: httpx.AsyncClient, app: FastAPI, crianca: uuid.UUID, copiar: bool = True
) -> dict[str, Any]:
    resposta = await cliente.post(
        f"/v1/criancas/{crianca}/planos", json={"copiar_vigente": copiar}, headers=_ana(app)
    )
    assert resposta.status_code == 201, resposta.text
    assert resposta.headers["location"] == f"/v1/planos/{resposta.json()['id']}"
    corpo: dict[str, Any] = resposta.json()
    return corpo


async def _post(
    cliente: httpx.AsyncClient, app: FastAPI, caminho: str, corpo: dict[str, Any]
) -> httpx.Response:
    return await cliente.post(caminho, json=corpo, headers=_ana(app))


async def _publicar(
    cliente: httpx.AsyncClient, app: FastAPI, plano_id: str, desde: date
) -> httpx.Response:
    return await _post(
        cliente,
        app,
        f"/v1/planos/{plano_id}/publicar",
        {
            "vigente_desde": desde.isoformat(),
            "data_proxima_revisao": (desde + timedelta(days=180)).isoformat(),
        },
    )


async def _plano_vigente(
    cliente: httpx.AsyncClient, app: FastAPI, crianca: uuid.UUID, desde: date
) -> tuple[dict[str, Any], dict[str, Any]]:
    """(plano publicado, objetivo) de uma criança nova."""
    rascunho = await _rascunho(cliente, app, crianca)
    objetivo = await _post(cliente, app, f"/v1/planos/{rascunho['id']}/objetivos", _objetivo())
    assert objetivo.status_code == 201, objetivo.text
    publicado = await _publicar(cliente, app, rascunho["id"], desde)
    assert publicado.status_code == 200, publicado.text
    return publicado.json(), objetivo.json()


async def test_ciclo_de_versoes(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA, BRUNO)
    hoje = hoje_na_clinica()

    # Versão 1: rascunho vazio (não há vigente para copiar), conteúdo e publicação.
    v1 = await _rascunho(cliente, app, crianca)
    assert (v1["versao"], v1["status"], v1["plano_anterior_id"]) == (1, "rascunho", None)
    assert v1["objetivos"] == []
    assert v1["revisao_vencida"] is False
    sem_objetivo = await _publicar(cliente, app, v1["id"], hoje - timedelta(days=10))
    assert verificar_problema(sem_objetivo, 422, "validacao")["erros"][0]["campo"] == "objetivos"
    objetivo = (await _post(cliente, app, f"/v1/planos/{v1['id']}/objetivos", _objetivo())).json()
    assert objetivo["objetivo_base_id"] == objetivo["id"]
    assert objetivo["habilidade_ids"] == [str(HAB_PEDIR)]
    assert objetivo["ordem"] == 1
    itens = [
        {"tipo": "estrategia", "descricao": "Esperar 5 segundos antes da dica"},
        {"tipo": "estrategia", "descricao": "Cartões à vista", "objetivo_id": objetivo["id"]},
        {"tipo": "adaptacao", "descricao": "Timer visual", "contexto": "Transições"},
        {
            "tipo": "frequencia",
            "profissao": "fonoaudiologia",
            "profissional_id": str(ANA),
            "sessoes_por_semana": 2,
            "duracao_minutos": 45,
        },
    ]
    for item in itens:
        criado = await _post(cliente, app, f"/v1/planos/{v1['id']}/itens", item)
        assert criado.status_code == 201, criado.text
    futuro = await _publicar(cliente, app, v1["id"], hoje + timedelta(days=1))
    assert verificar_problema(futuro, 422, "validacao")["erros"][0]["campo"] == "vigente_desde"
    publicado = await _publicar(cliente, app, v1["id"], hoje - timedelta(days=10))
    assert publicado.status_code == 200, publicado.text
    assert publicado.json()["status"] == "vigente"
    assert publicado.json()["revisado_por"] == "Ana Souza"

    # Conteúdo do vigente não muda (gatilho do banco -> 409 plano_nao_editavel).
    mudar = await cliente.patch(
        f"/v1/objetivos/{objetivo['id']}", json={"descricao": "Outra descrição"}, headers=_ana(app)
    )
    verificar_problema(mudar, 409, "plano_nao_editavel")
    novo_item = await _post(cliente, app, f"/v1/planos/{v1['id']}/itens", itens[0])
    verificar_problema(novo_item, 409, "plano_nao_editavel")
    de_novo = await _publicar(cliente, app, v1["id"], hoje)
    verificar_problema(de_novo, 409, "conflito")

    # Versão 2: cópia do vigente com os mesmos objetivos-base; só um rascunho por vez.
    v2 = await _rascunho(cliente, app, crianca)
    assert (v2["versao"], v2["plano_anterior_id"]) == (2, v1["id"])
    [copia] = v2["objetivos"]
    assert copia["id"] != objetivo["id"]
    assert copia["objetivo_base_id"] == objetivo["id"]
    assert copia["habilidade_ids"] == [str(HAB_PEDIR)]
    assert [e["descricao"] for e in copia["estrategias"]] == ["Cartões à vista"]
    assert [e["descricao"] for e in v2["estrategias_gerais"]] == [itens[0]["descricao"]]
    assert v2["adaptacoes"][0]["contexto"] == "Transições"
    assert v2["frequencias"][0]["sessoes_por_semana"] == 2
    segundo = await cliente.post(f"/v1/criancas/{crianca}/planos", json={}, headers=_ana(app))
    verificar_problema(segundo, 409, "conflito")
    editado = await cliente.patch(
        f"/v1/objetivos/{copia['id']}",
        json={"descricao": "Pedir ajuda com fala", "habilidade_ids": [str(HAB_VESTIR)]},
        headers=_ana(app),
    )
    assert editado.status_code == 200, editado.text
    assert editado.json()["habilidade_ids"] == [str(HAB_VESTIR)]
    antes = await _publicar(cliente, app, v2["id"], hoje - timedelta(days=10))
    assert verificar_problema(antes, 422, "validacao")["erros"][0]["campo"] == "vigente_desde"
    assert (await _publicar(cliente, app, v2["id"], hoje)).status_code == 200

    # A versão 1 ficou congelada.
    planos = (await cliente.get(f"/v1/criancas/{crianca}/planos", headers=_ana(app))).json()
    assert [(p["versao"], p["status"]) for p in planos["dados"]] == [
        (2, "vigente"),
        (1, "substituido"),
    ]
    assert planos["dados"][1]["vigente_ate"] == (hoje - timedelta(days=1)).isoformat()
    congelado = await cliente.patch(
        f"/v1/objetivos/{objetivo['id']}", json={"status": "suspenso"}, headers=_ana(app)
    )
    verificar_problema(congelado, 409, "plano_nao_editavel")
    revisao = await cliente.patch(
        f"/v1/planos/{v1['id']}", json={"data_proxima_revisao": "2040-01-01"}, headers=_ana(app)
    )
    verificar_problema(revisao, 409, "plano_nao_editavel")

    # Encerramento (alta).
    encerrar = f"/v1/planos/{v2['id']}/encerrar"
    invalido = await _post(
        cliente, app, encerrar, {"vigente_ate": (hoje - timedelta(1)).isoformat()}
    )
    assert verificar_problema(invalido, 422, "validacao")["erros"][0]["campo"] == "vigente_ate"
    encerrado = await _post(cliente, app, encerrar, {"vigente_ate": hoje.isoformat()})
    assert encerrado.status_code == 200, encerrado.text
    assert (encerrado.json()["status"], encerrado.json()["vigente_ate"]) == (
        "encerrado",
        hoje.isoformat(),
    )
    verificar_problema(
        await _post(cliente, app, encerrar, {"vigente_ate": hoje.isoformat()}), 409, "conflito"
    )
    acoes = [e["acao"] for e in await eventos(engine_dono, crianca_id=crianca)]
    for acao in ("plano.criar_rascunho", "objetivo.criar", "plano.item.criar", "plano.publicar"):
        assert acao in acoes
    assert acoes.count("plano.publicar") == 2
    assert "plano.encerrar" in acoes
    assert "plano.listar" in acoes


async def test_acompanhamento_do_objetivo_no_vigente(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    hoje = hoje_na_clinica()
    _plano, objetivo = await _plano_vigente(cliente, app, crianca, hoje)
    caminho = f"/v1/objetivos/{objetivo['id']}"

    alcancado = await cliente.patch(caminho, json={"status": "alcancado"}, headers=_ana(app))
    assert alcancado.status_code == 200, alcancado.text
    assert alcancado.json()["alcancado_em"] == hoje.isoformat()
    # Reenviar o conteúdo igual não conta como edição; visibilidade e ordem mudam no vigente.
    igual = await cliente.patch(
        caminho,
        json={"descricao": objetivo["descricao"], "visivel_responsaveis": True, "ordem": 5},
        headers=_ana(app),
    )
    assert igual.status_code == 200, igual.text
    assert (igual.json()["visivel_responsaveis"], igual.json()["ordem"]) == (True, 5)
    voltou = await cliente.patch(caminho, json={"status": "reavaliar"}, headers=_ana(app))
    assert (voltou.json()["status"], voltou.json()["alcancado_em"]) == ("reavaliar", None)
    futuro = await cliente.patch(
        caminho,
        json={"status": "alcancado", "alcancado_em": (hoje + timedelta(days=2)).isoformat()},
        headers=_ana(app),
    )
    assert verificar_problema(futuro, 422, "validacao")["erros"][0]["campo"] == "alcancado_em"
    sem_status = await cliente.patch(
        caminho, json={"alcancado_em": hoje.isoformat()}, headers=_ana(app)
    )
    verificar_problema(sem_status, 422, "validacao")
    habilidades = await cliente.patch(
        caminho, json={"habilidade_ids": [str(HAB_VESTIR)]}, headers=_ana(app)
    )
    verificar_problema(habilidades, 409, "plano_nao_editavel")
    remover = await cliente.delete(caminho, headers=_ana(app))
    verificar_problema(remover, 409, "plano_nao_editavel")
    [evento] = [
        e
        for e in await eventos(engine_dono, recurso_id=uuid.UUID(objetivo["id"]))
        if e["acao"] == "objetivo.atualizar" and e["detalhes"]["status"] == "reavaliar"
    ]
    assert evento["detalhes"]["campos"] == ["alcancado_em", "status"]


@pytest.mark.parametrize(
    ("extra", "campo"),
    [
        ({"tipo_medida": "escala", "meta_valor": None}, "escala_min"),
        ({"tipo_medida": "escala", "escala_min": 3, "escala_max": 3}, "escala_max"),
        (
            {"tipo_medida": "escala", "escala_min": 0, "escala_max": 4, "meta_valor": 9},
            "meta_valor",
        ),
        (
            {
                "tipo_medida": "escala",
                "escala_min": 0,
                "escala_max": 4,
                "escala_rotulos": {"7": "x"},
                "meta_valor": None,
            },
            "escala_rotulos",
        ),
        ({"meta_valor": 150}, "meta_valor"),
        ({"escala_min": 0}, "escala_min"),
        ({"habilidade_ids": [str(uuid.uuid4())]}, "habilidade_ids"),
        ({"area_id": str(uuid.uuid4())}, "area_id"),
        ({"profissional_responsavel_id": str(uuid.uuid4())}, "profissional_responsavel_id"),
    ],
)
async def test_validacao_do_objetivo(
    api: AppECliente, engine_dono: AsyncEngine, extra: dict[str, Any], campo: str
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    rascunho = await _rascunho(cliente, app, crianca)
    resposta = await _post(
        cliente, app, f"/v1/planos/{rascunho['id']}/objetivos", _objetivo(**extra)
    )
    assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == campo


async def test_rascunho_objetivos_itens_e_etag(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    rascunho = await _rascunho(cliente, app, crianca, copiar=False)
    plano = f"/v1/planos/{rascunho['id']}"
    escala = (
        await _post(
            cliente,
            app,
            f"{plano}/objetivos",
            _objetivo(
                area_id=str(AREA_AUTONOMIA),
                tipo_medida="escala",
                escala_min=0,
                escala_max=4,
                escala_rotulos={"0": "ajuda total", "4": "independente"},
                meta_valor=3,
            ),
        )
    ).json()
    outro = (await _post(cliente, app, f"{plano}/objetivos", _objetivo())).json()
    estrategia = (
        await _post(
            cliente,
            app,
            f"{plano}/itens",
            {"tipo": "estrategia", "descricao": "Modelo", "objetivo_id": outro["id"]},
        )
    ).json()

    # Medida trocada no rascunho; campos de escala precisam sair juntos.
    errado = await cliente.patch(
        f"/v1/objetivos/{escala['id']}", json={"tipo_medida": "frequencia"}, headers=_ana(app)
    )
    assert verificar_problema(errado, 422, "validacao")["erros"][0]["campo"] == "escala_min"
    trocado = await cliente.patch(
        f"/v1/objetivos/{escala['id']}",
        json={
            "tipo_medida": "frequencia",
            "escala_min": None,
            "escala_max": None,
            "escala_rotulos": None,
            "meta_valor": 5,
        },
        headers=_ana(app),
    )
    assert trocado.status_code == 200, trocado.text
    assert (trocado.json()["tipo_medida"], trocado.json()["escala_max"]) == ("frequencia", None)

    # Itens: campos de outro tipo, objetivo de outro plano, tipo do caminho.
    for corpo, campo in (
        ({"tipo": "adaptacao", "descricao": "X1", "duracao_minutos": 30}, "duracao_minutos"),
        ({"tipo": "frequencia", "profissao": "psicologia"}, "sessoes_por_semana"),
        (
            {"tipo": "estrategia", "descricao": "X1", "objetivo_id": str(uuid.uuid4())},
            "objetivo_id",
        ),
        (
            {
                "tipo": "frequencia",
                "profissao": "psicologia",
                "sessoes_por_semana": 1,
                "duracao_minutos": 30,
                "profissional_id": str(uuid.uuid4()),
            },
            "profissional_id",
        ),
    ):
        resposta = await _post(cliente, app, f"{plano}/itens", corpo)
        assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == campo
    item = f"{plano}/itens/estrategia/{estrategia['id']}"
    outro_tipo = await cliente.patch(
        item, json={"tipo": "adaptacao", "descricao": "Nova"}, headers=_ana(app)
    )
    assert verificar_problema(outro_tipo, 422, "validacao")["erros"][0]["campo"] == "tipo"
    atualizado = await cliente.patch(
        item, json={"tipo": "estrategia", "descricao": "Modelo verbal"}, headers=_ana(app)
    )
    assert atualizado.json() == {**estrategia, "descricao": "Modelo verbal", "objetivo_id": None}
    caminho_errado = await cliente.delete(
        f"/v1/planos/{uuid.uuid4()}/itens/estrategia/{estrategia['id']}", headers=_ana(app)
    )
    verificar_problema(caminho_errado, 404, "nao_encontrado")

    # ETag: cada alteração gera uma versão nova; If-Match velho -> 412.
    lido = await cliente.get(plano, headers=_ana(app))
    versao = lido.headers["etag"]
    assert (await cliente.delete(item, headers=_ana(app))).status_code == 204
    assert (
        await cliente.delete(f"/v1/objetivos/{outro['id']}", headers=_ana(app))
    ).status_code == 204
    velho = await cliente.patch(
        plano,
        json={"data_proxima_revisao": "2040-01-01"},
        headers={**_ana(app), "If-Match": versao},
    )
    verificar_problema(velho, 412, "precondicao_falhou")
    atual = await cliente.get(plano, headers=_ana(app))
    assert atual.headers["etag"] != versao
    assert [o["id"] for o in atual.json()["objetivos"]] == [escala["id"]]
    assert atual.json()["estrategias_gerais"] == []
    revisado = await cliente.patch(
        plano,
        json={"data_proxima_revisao": "2040-01-01"},
        headers={**_ana(app), "If-Match": atual.headers["etag"]},
    )
    assert revisado.status_code == 200, revisado.text
    assert revisado.json()["data_proxima_revisao"] == "2040-01-01"
    vazio = await cliente.patch(plano, json={}, headers=_ana(app))
    verificar_problema(vazio, 422, "validacao")
    [leitura] = await eventos(engine_dono, request_id=uuid.UUID(lido.headers["x-request-id"]))
    assert (leitura["acao"], leitura["crianca_id"]) == ("plano.ler", crianca)


async def test_plano_dos_seeds_e_fora_da_equipe(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    lucas = id_seed("alfa", "crianca", "lucas")
    planos = (await cliente.get(f"/v1/criancas/{lucas}/planos", headers=_ana(app))).json()
    vigente = next(p for p in planos["dados"] if p["status"] == "vigente")
    plano = (await cliente.get(f"/v1/planos/{vigente['id']}", headers=_ana(app))).json()
    assert len(plano["objetivos"]) >= 4
    assert {o["tipo_medida"] for o in plano["objetivos"]} == {"percentual", "escala", "frequencia"}

    crianca = await nova_crianca(engine_dono, ANA)
    rascunho = await _rascunho(cliente, app, crianca)
    bruno = token_seed(app, "alfa", "bruno", "profissional")
    for metodo, caminho in (
        ("GET", f"/v1/criancas/{crianca}/planos"),
        ("GET", f"/v1/planos/{rascunho['id']}"),
        ("POST", f"/v1/planos/{rascunho['id']}/objetivos"),
    ):
        resposta = await cliente.request(metodo, caminho, json=_objetivo(), headers=bruno)
        verificar_problema(resposta, 403, "fora_da_equipe")


async def test_areas_e_habilidades(api: AppECliente) -> None:
    app, cliente = api
    gestor = token_seed(app, "alfa", "renata", "gestor")
    nome = f"Área {uuid.uuid4().hex[:6]}"
    sem_nome = await cliente.post("/v1/areas", json={}, headers=gestor)
    assert verificar_problema(sem_nome, 422, "validacao")["erros"][0]["campo"] == "nome"
    area = (await cliente.post("/v1/areas", json={"nome": nome}, headers=gestor)).json()
    assert area["ativa"] is True
    duplicada = await cliente.post("/v1/areas", json={"nome": nome.upper()}, headers=_ana(app))
    verificar_problema(duplicada, 409, "conflito")
    renomeada = await cliente.patch(
        f"/v1/areas/{area['id']}", json={"nome": nome + " B", "ativa": False}, headers=_ana(app)
    )
    assert renomeada.json() == {"id": area["id"], "nome": nome + " B", "ativa": False}
    nulo = await cliente.patch(f"/v1/areas/{area['id']}", json={"nome": None}, headers=gestor)
    verificar_problema(nulo, 422, "validacao")
    nenhuma = await cliente.patch(f"/v1/areas/{uuid.uuid4()}", json={}, headers=gestor)
    verificar_problema(nenhuma, 404, "nao_encontrado")
    areas = (await cliente.get("/v1/areas", headers=_ana(app))).json()["dados"]
    assert area["id"] in [a["id"] for a in areas]
    assert areas[-1]["ativa"] is False  # inativas no fim

    sem_area = await cliente.post("/v1/habilidades", json={"nome": "Pular"}, headers=gestor)
    assert verificar_problema(sem_area, 422, "validacao")["erros"][0]["campo"] == "area_id"
    area_inexistente = await cliente.post(
        "/v1/habilidades", json={"nome": "Pular", "area_id": str(uuid.uuid4())}, headers=gestor
    )
    verificar_problema(area_inexistente, 422, "validacao")
    sem_nome_h = await cliente.post("/v1/habilidades", json={"area_id": area["id"]}, headers=gestor)
    assert verificar_problema(sem_nome_h, 422, "validacao")["erros"][0]["campo"] == "nome"
    habilidade = (
        await cliente.post(
            "/v1/habilidades",
            json={"area_id": area["id"], "nome": "Pular corda", "descricao": "Com apoio"},
            headers=_ana(app),
        )
    ).json()
    assert habilidade["descricao"] == "Com apoio"
    repetida = await cliente.post(
        "/v1/habilidades", json={"area_id": area["id"], "nome": "pular corda"}, headers=gestor
    )
    verificar_problema(repetida, 409, "conflito")
    alterada = await cliente.patch(
        f"/v1/habilidades/{habilidade['id']}",
        json={"descricao": "", "ativa": False, "area_id": str(AREA_AUTONOMIA)},
        headers=gestor,
    )
    assert alterada.json()["descricao"] is None
    assert alterada.json()["ativa"] is False
    assert (
        await cliente.patch(f"/v1/habilidades/{uuid.uuid4()}", json={}, headers=gestor)
    ).status_code == 404
    filtradas = (
        await cliente.get(
            "/v1/habilidades",
            params={"area_id": str(AREA_AUTONOMIA), "ativa": "false"},
            headers=gestor,
        )
    ).json()["dados"]
    assert [h["id"] for h in filtradas] == [habilidade["id"]]
    recepcao = token_seed(app, "alfa", "lia", "recepcao")
    verificar_problema(await cliente.get("/v1/areas", headers=recepcao), 403, "sem_permissao")
