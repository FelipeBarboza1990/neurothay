"""Cadastro da criança: dados administrativos, família, consentimento e perfil clínico.

Banco compartilhado com os seeds: cada teste que altera dados cria a sua criança.
"""

import random
import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.seeds.carga import id_seed
from tests.acesso import eventos, hoje_na_clinica, token_seed
from tests.apoio import AppECliente, verificar_problema

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]

LUCAS = id_seed("alfa", "crianca", "lucas")
HELENA = id_seed("alfa", "crianca", "helena")  # equipe: só a Ana
DAVI = id_seed("beta", "crianca", "davi")
MARIANA = id_seed("alfa", "responsavel", "mariana")
PAULO = id_seed("alfa", "responsavel", "paulo")


def novo_cpf() -> str:
    base = [random.randint(0, 9) for _ in range(9)]  # noqa: S311 - dado de teste
    for tamanho in (9, 10):
        soma = sum(d * (tamanho + 1 - i) for i, d in enumerate(base))
        base.append(soma * 10 % 11 % 10)
    return "".join(map(str, base))


def gestor(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "renata", "gestor")


def recepcao(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "lia", "recepcao")


def ana(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "ana", "profissional")


def bruno(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "bruno", "profissional")


async def nova_crianca(app: FastAPI, cliente: httpx.AsyncClient, **campos: Any) -> dict[str, Any]:
    corpo = {"nome": f"Criança Teste {uuid.uuid4().hex[:6]}", "data_nascimento": "2020-03-01"}
    resposta = await cliente.post("/v1/criancas", json=corpo | campos, headers=recepcao(app))
    assert resposta.status_code == 201, resposta.text
    dados: dict[str, Any] = resposta.json()
    return dados


async def com_ana_na_equipe(app: FastAPI, cliente: httpx.AsyncClient, crianca_id: str) -> None:
    resposta = await cliente.post(
        f"/v1/criancas/{crianca_id}/equipe",
        json={"profissional_id": str(id_seed("alfa", "profissional", "ana"))},
        headers=gestor(app),
    )
    assert resposta.status_code == 201, resposta.text


async def bruto(engine_dono: AsyncEngine, sql: str, **parametros: Any) -> Any:
    async with engine_dono.connect() as conexao:
        return (await conexao.execute(text(sql), parametros)).one()


# ---- Criança ----


async def test_cadastro_com_cpf_cifrado_e_busca_exata(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    cpf = novo_cpf()
    criada = await nova_crianca(app, cliente, cpf=cpf, nome_preferido="Tito", sexo="masculino")

    assert criada["cpf_final"] == f"***.***.***-{cpf[-2:]}"
    assert "cpf" not in criada
    linha = await bruto(
        engine_dono,
        "SELECT cpf_cifrado, cpf_indice FROM neurothay.criancas WHERE id = :id",
        id=criada["id"],
    )
    assert cpf.encode() not in bytes(linha.cpf_cifrado)
    assert len(linha.cpf_indice) == 32
    [evento] = await eventos(engine_dono, acao="crianca.criar", recurso_id=uuid.UUID(criada["id"]))
    assert evento["perfil"] == "recepcao"
    assert evento["detalhes"] == {}

    achadas = await cliente.get("/v1/criancas", params={"busca": cpf}, headers=gestor(app))
    assert [c["id"] for c in achadas.json()["dados"]] == [criada["id"]]
    duplicada = await cliente.post(
        "/v1/criancas",
        json={"nome": "Outra", "data_nascimento": "2020-01-01", "cpf": cpf},
        headers=gestor(app),
    )
    verificar_problema(duplicada, 409, "conflito")
    invalido = await cliente.post(
        "/v1/criancas",
        json={"nome": "Outra", "data_nascimento": "2020-01-01", "cpf": "12345678900"},
        headers=gestor(app),
    )
    assert verificar_problema(invalido, 422, "validacao")["erros"][0]["campo"] == "cpf"


async def test_leitura_auditada_e_regra_de_equipe(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    lida = await cliente.get(f"/v1/criancas/{LUCAS}", headers=gestor(app))
    assert lida.status_code == 200
    assert lida.json()["nome"] == "Lucas F."
    assert lida.headers["etag"].startswith('"')
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(lida.headers["x-request-id"]))
    assert (evento["acao"], evento["crianca_id"]) == ("crianca.ler", LUCAS)

    fora = await cliente.get(f"/v1/criancas/{HELENA}", headers=bruno(app))
    verificar_problema(fora, 403, "fora_da_equipe")
    lista = await cliente.get("/v1/criancas", params={"limite": 100}, headers=bruno(app))
    ids = {c["id"] for c in lista.json()["dados"]}
    assert str(LUCAS) in ids
    assert str(HELENA) not in ids
    do_bruno = await cliente.get(
        "/v1/criancas",
        params={"profissional_id": str(id_seed("alfa", "profissional", "bruno"))},
        headers=recepcao(app),
    )
    assert {c["id"] for c in do_bruno.json()["dados"]} == {str(LUCAS)}


async def test_lista_paginada_e_busca_por_nome(api: AppECliente) -> None:
    app, cliente = api
    primeira = await cliente.get("/v1/criancas", params={"limite": 1}, headers=gestor(app))
    cursor = primeira.json()["paginacao"]["proximo_cursor"]
    segunda = await cliente.get(
        "/v1/criancas", params={"limite": 1, "cursor": cursor}, headers=gestor(app)
    )
    assert primeira.json()["dados"][0]["id"] != segunda.json()["dados"][0]["id"]
    por_nome = await cliente.get("/v1/criancas", params={"busca": "helena m"}, headers=gestor(app))
    assert [c["nome"] for c in por_nome.json()["dados"]] == ["Helena M."]
    outra_clinica = await cliente.get("/v1/criancas", params={"busca": "davi"}, headers=gestor(app))
    assert outra_clinica.json()["dados"] == []


async def test_edicao_com_if_match_encerramento_e_arquivo(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    criada = await nova_crianca(app, cliente, data_inicio_atendimento="2026-01-05")
    url = f"/v1/criancas/{criada['id']}"
    versao = (await cliente.get(url, headers=gestor(app))).headers["etag"]

    editada = await cliente.patch(
        url, json={"nome_preferido": "Nino"}, headers=recepcao(app) | {"If-Match": versao}
    )
    assert editada.status_code == 200, editada.text
    assert editada.json()["nome_preferido"] == "Nino"
    assert editada.headers["etag"] != versao
    velha = await cliente.patch(
        url, json={"nome": "Outro nome"}, headers=recepcao(app) | {"If-Match": versao}
    )
    verificar_problema(velha, 412, "precondicao_falhou")

    arquivar_ativa = await cliente.patch(url, json={"arquivada": True}, headers=gestor(app))
    verificar_problema(arquivar_ativa, 422, "validacao")
    encerrada = await cliente.patch(
        url, json={"status": "inativa", "motivo_encerramento": "Alta"}, headers=gestor(app)
    )
    assert encerrada.json()["status"] == "inativa"
    assert encerrada.json()["data_encerramento"] == hoje_na_clinica().isoformat()
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(encerrada.headers["x-request-id"]))
    assert evento["detalhes"] == {"de": "ativa", "para": "inativa"}
    arquivada = await cliente.patch(url, json={"arquivada": True}, headers=gestor(app))
    assert arquivada.json()["arquivada"] is True
    lista = await cliente.get("/v1/criancas", params={"limite": 100}, headers=gestor(app))
    assert criada["id"] not in {c["id"] for c in lista.json()["dados"]}
    reativada = await cliente.patch(
        url, json={"status": "ativa", "arquivada": False}, headers=gestor(app)
    )
    assert reativada.json()["data_encerramento"] is None


# ---- Família e consentimento ----


async def test_vinculo_e_consentimento_exigem_representante_legal(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(app, cliente)
    cpf = novo_cpf()
    criado = await cliente.post(
        "/v1/responsaveis",
        json={"nome": "Joana T.", "email": "Joana@Exemplo.example", "cpf": cpf},
        headers=recepcao(app),
    )
    assert criado.status_code == 201, criado.text
    responsavel = criado.json()
    assert responsavel["email"] == "joana@exemplo.example"
    assert responsavel["tem_acesso_portal"] is False
    linha = await bruto(
        engine_dono,
        "SELECT cpf_cifrado FROM neurothay.responsaveis WHERE id = :id",
        id=responsavel["id"],
    )
    assert cpf.encode() not in bytes(linha.cpf_cifrado)

    url = f"/v1/criancas/{crianca['id']}"
    vinculo = await cliente.post(
        f"{url}/responsaveis",
        json={
            "responsavel_id": responsavel["id"],
            "parentesco": "tia",
            "representante_legal": False,
        },
        headers=recepcao(app),
    )
    verificar_problema(vinculo, 422, "validacao")
    vinculo = await cliente.post(
        f"{url}/responsaveis",
        json={
            "responsavel_id": responsavel["id"],
            "parentesco": "tio",
            "representante_legal": False,
        },
        headers=recepcao(app),
    )
    assert vinculo.status_code == 201, vinculo.text
    repetido = await cliente.post(
        f"{url}/responsaveis",
        json={
            "responsavel_id": responsavel["id"],
            "parentesco": "tio",
            "representante_legal": True,
        },
        headers=recepcao(app),
    )
    verificar_problema(repetido, 409, "conflito")

    documento = uuid.uuid4()
    consentir = {
        "responsavel_id": responsavel["id"],
        "termo_id": str(id_seed("alfa", "termo", "atendimento")),
        "evidencia_documento_id": str(documento),
    }
    nao_legal = await cliente.post(f"{url}/consentimentos", json=consentir, headers=gestor(app))
    assert verificar_problema(nao_legal, 422, "validacao")["erros"][0]["campo"] == "responsavel_id"

    alterado = await cliente.patch(
        f"/v1/crianca-responsaveis/{vinculo.json()['id']}",
        json={"representante_legal": True, "pode_acessar_portal": True},
        headers=recepcao(app),
    )
    assert alterado.json()["representante_legal"] is True
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(alterado.headers["x-request-id"]))
    assert evento["acao"] == "crianca.responsavel.atualizar"
    assert evento["detalhes"]["representante_legal"] == {"de": False, "para": True}

    sem_evidencia = await cliente.post(f"{url}/consentimentos", json=consentir, headers=gestor(app))
    erro = verificar_problema(sem_evidencia, 422, "validacao")
    assert erro["erros"][0]["campo"] == "evidencia_documento_id"

    async with engine_dono.begin() as conexao:
        await conexao.execute(text("SET LOCAL search_path TO neurothay"))
        await conexao.execute(
            text(
                "INSERT INTO neurothay.documentos (id, clinica_id, crianca_id, categoria,"
                " nome_arquivo, chave_objeto, mime_tipo, tamanho_bytes, sha256, status)"
                " VALUES (:id, :clinica, :crianca, 'termo_consentimento', 'termo.pdf', :chave,"
                " 'application/pdf', 10, :hash, 'disponivel')"
            ),
            {
                "id": documento,
                "clinica": id_seed("alfa", "clinica"),
                "crianca": crianca["id"],
                "chave": f"teste/{documento}",
                "hash": bytes(32),
            },
        )
    registrado = await cliente.post(f"{url}/consentimentos", json=consentir, headers=recepcao(app))
    assert registrado.status_code == 201, registrado.text
    consentimento = registrado.json()
    assert consentimento["meio"] == "assinatura_digitalizada"
    assert consentimento["termo"]["finalidade"] == "atendimento_e_prontuario"
    segundo = await cliente.post(f"{url}/consentimentos", json=consentir, headers=recepcao(app))
    verificar_problema(segundo, 409, "conflito")

    revogar = f"/v1/consentimentos/{consentimento['id']}/revogar"
    sem_responsavel = await cliente.post(revogar, json={"motivo": "Pedido"}, headers=gestor(app))
    verificar_problema(sem_responsavel, 422, "validacao")
    revogado = await cliente.post(
        revogar,
        json={"motivo": "Pedido por telefone", "responsavel_id": responsavel["id"]},
        headers=gestor(app),
    )
    assert revogado.status_code == 200, revogado.text
    assert revogado.json()["revogado_em"] is not None
    de_novo = await cliente.post(
        revogar, json={"responsavel_id": responsavel["id"]}, headers=gestor(app)
    )
    verificar_problema(de_novo, 409, "conflito")
    lista = await cliente.get(f"{url}/consentimentos", headers=recepcao(app))
    assert [c["id"] for c in lista.json()["dados"]] == [consentimento["id"]]
    acoes = [e["acao"] for e in await eventos(engine_dono, crianca_id=uuid.UUID(crianca["id"]))]
    assert {"consentimento.registrar", "consentimento.revogar"} <= set(acoes)


async def test_responsaveis_dos_seeds(api: AppECliente) -> None:
    app, cliente = api
    resposta = await cliente.get(f"/v1/criancas/{LUCAS}/responsaveis", headers=ana(app))
    dados = resposta.json()["dados"]
    assert [(v["responsavel"]["nome"], v["representante_legal"]) for v in dados] == [
        ("Mariana F.", True),
        ("Paulo F.", False),
    ]
    assert dados[0]["responsavel"]["tem_acesso_portal"] is True
    consentimentos = await cliente.get(f"/v1/criancas/{LUCAS}/consentimentos", headers=ana(app))
    [ativo] = consentimentos.json()["dados"]
    assert ativo["responsavel_id"] == str(MARIANA)
    assert ativo["revogado_em"] is None


async def test_termos_versionados(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    termos = (await cliente.get("/v1/termos-consentimento", headers=recepcao(app))).json()["dados"]
    assert {t["finalidade"] for t in termos} == {"atendimento_e_prontuario", "portal_responsaveis"}
    texto = (
        "Termo de teste para o portal dos responsáveis, versão nova com mais de cinquenta letras."
    )
    publicado = await cliente.post(
        "/v1/termos-consentimento",
        json={"finalidade": "portal_responsaveis", "versao": "2.0", "texto": texto},
        headers=gestor(app),
    )
    assert publicado.status_code == 201, publicado.text
    assert len(publicado.json()["texto_sha256"]) == 64
    repetido = await cliente.post(
        "/v1/termos-consentimento",
        json={"finalidade": "portal_responsaveis", "versao": "2.0", "texto": texto},
        headers=gestor(app),
    )
    verificar_problema(repetido, 409, "conflito")
    termos = (await cliente.get("/v1/termos-consentimento", headers=gestor(app))).json()["dados"]
    antigo = next(t for t in termos if t["id"] == str(id_seed("alfa", "termo", "portal")))
    assert antigo["substituido_em"] is not None

    crianca = await nova_crianca(app, cliente)
    vinculo = await cliente.post(
        f"/v1/criancas/{crianca['id']}/responsaveis",
        json={"responsavel_id": str(PAULO), "parentesco": "pai", "representante_legal": True},
        headers=gestor(app),
    )
    assert vinculo.status_code == 201
    substituido = await cliente.post(
        f"/v1/criancas/{crianca['id']}/consentimentos",
        json={
            "responsavel_id": str(PAULO),
            "termo_id": antigo["id"],
            "evidencia_documento_id": str(uuid.uuid4()),
        },
        headers=gestor(app),
    )
    assert verificar_problema(substituido, 422, "validacao")["erros"][0]["campo"] == "termo_id"


# ---- Perfil clínico ----


async def test_perfil_clinico_dos_seeds_e_leitura_auditada(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    resposta = await cliente.get(f"/v1/criancas/{LUCAS}/perfil-clinico", headers=ana(app))
    assert resposta.status_code == 200, resposta.text
    perfil = resposta.json()
    assert perfil["crianca"]["nome"] == "Lucas F."
    assert perfil["nivel_suporte"] == 2
    assert perfil["historico_desenvolvimento"]["marcos"][0] == {"marco": "Andou", "idade_meses": 15}
    assert [s["destaque"] for s in perfil["sensibilidades"]] == [True, True, True, False]
    assert perfil["diagnosticos"][0]["fonte"] == "informado_por_responsavel"
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(resposta.headers["x-request-id"]))
    assert (evento["acao"], evento["crianca_id"]) == ("crianca.perfil_clinico.ler", LUCAS)

    for cabecalhos in (gestor(app), recepcao(app)):
        verificar_problema(
            await cliente.get(f"/v1/criancas/{LUCAS}/perfil-clinico", headers=cabecalhos),
            403,
            "sem_permissao",
        )
    verificar_problema(
        await cliente.get(f"/v1/criancas/{HELENA}/perfil-clinico", headers=bruno(app)),
        403,
        "fora_da_equipe",
    )
    item = id_seed("alfa", "sensibilidade", "helena")
    verificar_problema(
        await cliente.delete(f"/v1/itens-perfil/sensibilidade/{item}", headers=bruno(app)),
        403,
        "fora_da_equipe",
    )


async def test_salvar_perfil_cifra_historico_e_confere_versao(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(app, cliente)
    await com_ana_na_equipe(app, cliente, crianca["id"])
    url = f"/v1/criancas/{crianca['id']}/perfil-clinico"
    vazio = await cliente.get(url, headers=ana(app))
    assert vazio.json()["atualizado_em"] is None
    assert vazio.json()["historico_desenvolvimento"] is None
    segredo = "Primeiras palavras aos 30 meses (anotação de teste)"
    corpo = {
        "nivel_suporte": 1,
        "nivel_suporte_fonte": "registrado_por_profissional",
        "comunicacao_tipo": "verbal",
        "recursos_comunicacao": ["CAA"],
        "historico_desenvolvimento": {"observacoes": segredo, "marcos": [{"marco": "Andou"}]},
    }

    so_nivel = await cliente.put(
        url, json={"nivel_suporte": 2}, headers=ana(app) | {"If-Match": vazio.headers["etag"]}
    )
    verificar_problema(so_nivel, 422, "validacao")
    salvo = await cliente.put(
        url, json=corpo, headers=ana(app) | {"If-Match": vazio.headers["etag"]}
    )
    assert salvo.status_code == 200, salvo.text
    assert salvo.json()["historico_desenvolvimento"]["observacoes"] == segredo
    linha = await bruto(
        engine_dono,
        "SELECT historico_desenvolvimento_cifrado AS h, nivel_suporte_profissional_id AS p"
        " FROM neurothay.perfil_crianca WHERE crianca_id = :id",
        id=crianca["id"],
    )
    assert segredo.encode() not in bytes(linha.h)
    assert linha.p == id_seed("alfa", "profissional", "ana")
    velho = await cliente.put(
        url, json=corpo, headers=ana(app) | {"If-Match": vazio.headers["etag"]}
    )
    verificar_problema(velho, 412, "precondicao_falhou")
    limpo = await cliente.put(url, json={}, headers=ana(app) | {"If-Match": salvo.headers["etag"]})
    assert limpo.json()["historico_desenvolvimento"] is None


async def test_diagnosticos_e_itens(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(app, cliente)
    await com_ana_na_equipe(app, cliente, crianca["id"])
    base = f"/v1/criancas/{crianca['id']}"

    informado_sem_vinculo = await cliente.post(
        f"{base}/diagnosticos",
        json={
            "descricao": "TEA",
            "fonte": "informado_por_responsavel",
            "informado_por_responsavel_id": str(MARIANA),
        },
        headers=ana(app),
    )
    verificar_problema(informado_sem_vinculo, 422, "validacao")
    criado = await cliente.post(
        f"{base}/diagnosticos",
        json={
            "descricao": "TEA",
            "fonte": "registrado_por_profissional",
            "cid_versao": "CID-11",
            "cid_codigo": "6A02",
        },
        headers=ana(app),
    )
    assert criado.status_code == 201, criado.text
    diagnostico = criado.json()
    assert diagnostico["registrado_por_profissional_id"] == str(
        id_seed("alfa", "profissional", "ana")
    )
    inativado = await cliente.patch(
        f"/v1/diagnosticos/{diagnostico['id']}",
        json={
            "descricao": "TEA (revisado)",
            "fonte": "registrado_por_profissional",
            "status": "inativo",
        },
        headers=ana(app),
    )
    assert inativado.json()["status"] == "inativo"
    verificar_problema(
        await cliente.patch(
            f"/v1/diagnosticos/{diagnostico['id']}",
            json={"descricao": "TEA", "fonte": "registrado_por_profissional"},
            headers=bruno(app),
        ),
        403,
        "fora_da_equipe",
    )

    sensibilidade_incompleta = await cliente.post(
        f"{base}/itens-perfil",
        json={"tipo": "sensibilidade", "descricao": "Barulho"},
        headers=ana(app),
    )
    verificar_problema(sensibilidade_incompleta, 422, "validacao")
    campo_alheio = await cliente.post(
        f"{base}/itens-perfil",
        json={"tipo": "interesse", "descricao": "Trens", "contexto": "sala"},
        headers=ana(app),
    )
    assert verificar_problema(campo_alheio, 422, "validacao")["erros"][0]["campo"] == "contexto"
    item = await cliente.post(
        f"{base}/itens-perfil",
        json={
            "tipo": "sensibilidade",
            "descricao": "Barulho de secador",
            "sistema": "auditivo",
            "tipo_resposta": "hiper_responsivo",
            "o_que_ajuda": "Fone abafador",
            "destaque": True,
        },
        headers=ana(app),
    )
    assert item.status_code == 201, item.text
    url_item = f"/v1/itens-perfil/sensibilidade/{item.json()['id']}"
    tipo_trocado = await cliente.patch(
        url_item.replace("sensibilidade", "interesse", 1),
        json={"tipo": "interesse", "descricao": "Trens"},
        headers=ana(app),
    )
    verificar_problema(tipo_trocado, 404, "nao_encontrado")
    atualizado = await cliente.patch(
        url_item,
        json={
            "tipo": "sensibilidade",
            "descricao": "Barulho de liquidificador",
            "sistema": "auditivo",
            "tipo_resposta": "hiper_responsivo",
        },
        headers=ana(app),
    )
    assert atualizado.json()["destaque"] is False
    assert (await cliente.delete(url_item, headers=ana(app))).status_code == 204
    perfil = (await cliente.get(f"{base}/perfil-clinico", headers=ana(app))).json()
    assert perfil["sensibilidades"] == []
    assert [d["status"] for d in perfil["diagnosticos"]] == ["inativo"]
    historico = await bruto(
        engine_dono,
        "SELECT count(*) AS n FROM neurothay.historico_alteracoes"
        " WHERE tabela = 'sensibilidades_sensoriais' AND registro_id = :id",
        id=item.json()["id"],
    )
    assert historico.n == 3  # inclusão, alteração e remoção


@pytest.mark.parametrize(
    ("metodo", "caminho", "corpo"),
    [
        ("GET", f"/v1/criancas/{DAVI}/perfil-clinico", None),
        (
            "PATCH",
            f"/v1/diagnosticos/{id_seed('beta', 'diagnostico', 'tea')}",
            {"descricao": "TEA", "fonte": "registrado_por_profissional"},
        ),
        ("DELETE", f"/v1/itens-perfil/interesse/{id_seed('beta', 'interesse', 'miguel')}", None),
    ],
)
async def test_perfil_de_outra_clinica_404(
    api: AppECliente, metodo: str, caminho: str, corpo: dict[str, Any] | None
) -> None:
    app, cliente = api
    resposta = await cliente.request(metodo, caminho, json=corpo, headers=ana(app))
    verificar_problema(resposta, 404, "nao_encontrado")


async def test_profissionais_da_clinica(api: AppECliente) -> None:
    app, cliente = api
    resposta = await cliente.get(
        "/v1/profissionais", params={"status": "ativo", "limite": 100}, headers=recepcao(app)
    )
    nomes = {p["nome"] for p in resposta.json()["dados"]}
    assert {"Ana Souza", "Bruno Lima", "Carla Mendes", "Fábio Nunes"} <= nomes
    assert "Elisa Rocha" not in nomes  # outra clínica
    fono = await cliente.get(
        "/v1/profissionais", params={"profissao": "fonoaudiologia"}, headers=ana(app)
    )
    assert [p["nome"] for p in fono.json()["dados"]] == ["Ana Souza"]
    pagina = await cliente.get("/v1/profissionais", params={"limite": 1}, headers=gestor(app))
    seguinte = await cliente.get(
        "/v1/profissionais",
        params={"limite": 1, "cursor": pagina.json()["paginacao"]["proximo_cursor"]},
        headers=gestor(app),
    )
    assert pagina.json()["dados"][0]["id"] != seguinte.json()["dados"][0]["id"]

    carla = await cliente.get(
        f"/v1/profissionais/{id_seed('alfa', 'profissional', 'carla')}", headers=gestor(app)
    )
    assert carla.json()["conta_ativa"] is True
    elisa = await cliente.get(
        f"/v1/profissionais/{id_seed('beta', 'profissional', 'elisa')}", headers=gestor(app)
    )
    verificar_problema(elisa, 404, "nao_encontrado")
