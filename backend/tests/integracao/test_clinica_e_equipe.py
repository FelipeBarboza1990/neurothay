"""Dados da clínica do contexto, salas e cadastro de profissionais (etapa 5)."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.seeds.carga import id_seed
from tests.acesso import eventos, token_seed
from tests.apoio import AppECliente, verificar_problema
from tests.clinica_teste import nova_clinica

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]


async def test_obter_clinica_por_perfil(api: AppECliente) -> None:
    app, cliente = api
    gestor = await cliente.get("/v1/clinica", headers=token_seed(app, "alfa", "renata", "gestor"))
    responsavel = await cliente.get(
        "/v1/clinica", headers=token_seed(app, "alfa", "mariana", "responsavel")
    )

    assert gestor.status_code == 200
    assert gestor.json()["id"] == str(id_seed("alfa", "clinica"))
    assert gestor.json()["nome"] == "Clínica Exemplo Alfa"
    assert responsavel.json()["nome"] == "Clínica Exemplo Alfa"
    assert responsavel.json()["configuracoes"] == {}
    assert responsavel.json()["cnpj"] is None


async def test_atualizar_clinica(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    clinica = await nova_clinica(engine_dono)
    cabecalhos = clinica.token_gestor(app)
    corpo = {
        "nome": "Clínica Renomeada",
        "encarregado_nome": "Encarregada Fictícia",
        "encarregado_email": "DPO@Clinica-Teste.example",
        "fuso_horario": "America/Manaus",
        "configuracoes": {
            "duracao_sessao_padrao_min": 50,
            "horario_funcionamento": [{"dia_semana": 1, "inicio": "08:00", "fim": "18:00"}],
        },
    }

    atualizada = await cliente.patch("/v1/clinica", json=corpo, headers=cabecalhos)
    sem_mudanca = await cliente.patch(
        "/v1/clinica", json={"nome": "Clínica Renomeada"}, headers=cabecalhos
    )
    cnpj = await cliente.patch("/v1/clinica", json={"cnpj": "12345678000199"}, headers=cabecalhos)
    cnpj_igual = await cliente.patch("/v1/clinica", json={"cnpj": None}, headers=cabecalhos)
    sem_nome = await cliente.patch("/v1/clinica", json={"nome": None}, headers=cabecalhos)
    sem_fuso = await cliente.patch("/v1/clinica", json={"fuso_horario": None}, headers=cabecalhos)
    fuso_invalido = await cliente.patch(
        "/v1/clinica", json={"fuso_horario": "Lua/Base"}, headers=cabecalhos
    )
    limpar = await cliente.patch(
        "/v1/clinica", json={"configuracoes": None, "encarregado_nome": None}, headers=cabecalhos
    )

    assert atualizada.status_code == 200, atualizada.text
    dados = atualizada.json()
    assert dados["nome"] == "Clínica Renomeada"
    assert dados["encarregado_email"] == "dpo@clinica-teste.example"
    assert dados["fuso_horario"] == "America/Manaus"
    assert dados["configuracoes"]["duracao_sessao_padrao_min"] == 50
    assert sem_mudanca.status_code == 200
    assert verificar_problema(cnpj, 422, "validacao")["erros"][0]["campo"] == "cnpj"
    assert cnpj_igual.status_code == 200
    verificar_problema(sem_nome, 422, "validacao")
    verificar_problema(sem_fuso, 422, "validacao")
    verificar_problema(fuso_invalido, 422, "validacao")
    assert limpar.json()["configuracoes"] == {}
    assert limpar.json()["encarregado_nome"] is None
    auditados = await eventos(engine_dono, acao="clinica.atualizar", clinica_id=clinica.id)
    # Só as alterações efetivas geram evento (o PATCH sem mudança não).
    assert [e["detalhes"]["campos"] for e in auditados] == [
        ["configuracoes", "encarregado_email", "encarregado_nome", "fuso_horario", "nome"],
        ["configuracoes", "encarregado_nome"],
    ]


async def test_salas(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    clinica = await nova_clinica(engine_dono)
    cabecalhos = clinica.token_gestor(app)

    criada = await cliente.post("/v1/salas", json={"nome": "Sala Azul"}, headers=cabecalhos)
    outra = await cliente.post("/v1/salas", json={"nome": "Sala Verde"}, headers=cabecalhos)
    repetida = await cliente.post("/v1/salas", json={"nome": "sala azul"}, headers=cabecalhos)
    caminho = f"/v1/salas/{criada.json()['id']}"
    desativada = await cliente.patch(caminho, json={"ativa": False}, headers=cabecalhos)
    renomear_repetido = await cliente.patch(
        caminho, json={"nome": "SALA VERDE"}, headers=cabecalhos
    )
    nome_nulo = await cliente.patch(caminho, json={"nome": None}, headers=cabecalhos)
    inexistente = await cliente.patch(
        f"/v1/salas/{uuid.uuid4()}", json={"ativa": True}, headers=cabecalhos
    )
    lista = await cliente.get("/v1/salas", headers=cabecalhos)

    assert criada.status_code == 201
    assert criada.headers["location"] == caminho
    assert criada.json() == {"id": criada.json()["id"], "nome": "Sala Azul", "ativa": True}
    verificar_problema(repetida, 409, "conflito")
    assert desativada.json()["ativa"] is False
    verificar_problema(renomear_repetido, 409, "conflito")
    verificar_problema(nome_nulo, 422, "validacao")
    verificar_problema(inexistente, 404, "nao_encontrado")
    # Ativas primeiro, depois por nome.
    assert [s["nome"] for s in lista.json()["dados"]] == ["Sala Verde", "Sala Azul"]
    assert outra.status_code == 201
    acoes = [
        e["acao"] for e in await eventos(engine_dono, clinica_id=clinica.id, resultado="sucesso")
    ]
    assert acoes == ["sala.criar", "sala.criar", "sala.atualizar"]


async def test_cadastro_de_profissionais(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    clinica = await nova_clinica(engine_dono)
    cabecalhos = clinica.token_gestor(app)
    base = {
        "nome": "Rita Fictícia",
        "email": "Rita@Clinica-Teste.example",
        "profissao": "psicologia",
    }

    criada = await cliente.post(
        "/v1/profissionais",
        json={**base, "conselho_sigla": "CRP", "conselho_numero": "06/12345", "conselho_uf": "SP"},
        headers=cabecalhos,
    )
    repetida = await cliente.post("/v1/profissionais", json=base, headers=cabecalhos)
    outra_sem_descricao = await cliente.post(
        "/v1/profissionais",
        json={**base, "email": "x@clinica-teste.example", "profissao": "outra"},
        headers=cabecalhos,
    )
    sigla_sem_numero = await cliente.post(
        "/v1/profissionais",
        json={**base, "email": "y@clinica-teste.example", "conselho_sigla": "CRP"},
        headers=cabecalhos,
    )
    segunda = await cliente.post(
        "/v1/profissionais",
        json={**base, "nome": "Teo Fictício", "email": "teo@clinica-teste.example"},
        headers=cabecalhos,
    )
    caminho = f"/v1/profissionais/{criada.json()['id']}"
    inativada = await cliente.patch(
        caminho, json={"status": "inativo", "conselho_uf": "RJ"}, headers=cabecalhos
    )
    email_de_outro = await cliente.patch(
        caminho, json={"email": "teo@clinica-teste.example"}, headers=cabecalhos
    )
    sem_numero = await cliente.patch(caminho, json={"conselho_numero": None}, headers=cabecalhos)
    nome_nulo = await cliente.patch(caminho, json={"nome": None}, headers=cabecalhos)
    inexistente = await cliente.patch(
        f"/v1/profissionais/{uuid.uuid4()}", json={"status": "ativo"}, headers=cabecalhos
    )
    pela_recepcao = await cliente.post(
        "/v1/profissionais", json=base, headers=token_seed(app, "alfa", "lia", "recepcao")
    )

    assert criada.status_code == 201, criada.text
    assert criada.headers["location"] == caminho
    assert criada.json()["email"] == "rita@clinica-teste.example"
    assert criada.json()["conta_ativa"] is False
    verificar_problema(repetida, 409, "conflito")
    campo = verificar_problema(outra_sem_descricao, 422, "validacao")["erros"][0]["campo"]
    assert campo == "profissao_descricao"
    campo = verificar_problema(sigla_sem_numero, 422, "validacao")["erros"][0]["campo"]
    assert campo == "conselho_numero"
    assert segunda.status_code == 201
    assert (inativada.json()["status"], inativada.json()["conselho_uf"]) == ("inativo", "RJ")
    verificar_problema(email_de_outro, 409, "conflito")
    verificar_problema(sem_numero, 422, "validacao")
    verificar_problema(nome_nulo, 422, "validacao")
    verificar_problema(inexistente, 404, "nao_encontrado")
    verificar_problema(pela_recepcao, 403, "sem_permissao")
    [evento] = await eventos(engine_dono, acao="profissional.atualizar", clinica_id=clinica.id)
    assert evento["detalhes"] == {"campos": ["conselho_uf", "status"]}
