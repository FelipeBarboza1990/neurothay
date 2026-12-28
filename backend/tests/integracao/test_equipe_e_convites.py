"""Convites, vínculos, equipe da criança e painel do operador (com auditoria)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.modulos.identidade import servico
from neurothay.seeds.carga import SENHA_DEV, id_seed
from tests.acesso import (
    SENHA_NOVA,
    A,
    EnviadorFalso,
    bearer,
    codigo_totp,
    entrar,
    eventos,
    hoje_na_clinica,
    novo_usuario,
    tarefas,
    token,
    token_operador,
    token_seed,
)
from tests.apoio import AppECliente, verificar_problema

pytestmark = [pytest.mark.anyio, pytest.mark.integracao]


def _rid(resposta: httpx.Response) -> uuid.UUID:
    return uuid.UUID(resposta.headers["x-request-id"])


def _email() -> str:
    return f"convidado-{uuid.uuid4().hex[:10]}@clinica-alfa.example"


async def _link_do_convite(api: AppECliente, convite_id: str, clinica_id: uuid.UUID = A) -> str:
    """Executa a tarefa do worker e devolve o token do link enviado."""
    app, _ = api
    enviador = EnviadorFalso()
    assert await servico.enviar_email_convite(
        app.state.engines, enviador, app.state.config, uuid.UUID(convite_id), clinica_id
    )
    return enviador.token()


# ---------------------------------------------------------------------------- convites


async def test_convite_criado_aceito_por_conta_nova_e_de_uso_unico(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    gestor = token_seed(app, "alfa", "renata", "gestor")
    email = _email()

    criado = await cliente.post(
        "/v1/convites", headers=gestor, json={"email": email.upper(), "perfil": "recepcao"}
    )
    assert criado.status_code == 201, criado.text
    convite = criado.json()
    assert convite["email"] == email
    expira = datetime.fromisoformat(convite["expira_em"])
    assert timedelta(hours=71) < expira - datetime.now(UTC) <= timedelta(hours=72)
    [evento] = await eventos(engine_dono, request_id=_rid(criado))
    assert (evento["acao"], evento["detalhes"]) == ("convite.criar", {"perfil": "recepcao"})
    assert email not in str(evento["detalhes"])
    filas = await tarefas(engine_dono, servico.TAREFA_EMAIL_CONVITE)
    assert {"convite_id": convite["id"], "clinica_id": str(A)} in [t["args"] for t in filas]

    listados = (await cliente.get("/v1/convites", headers=gestor)).json()["dados"]
    assert convite["id"] in [c["id"] for c in listados]

    duplicado = await cliente.post(
        "/v1/convites", headers=gestor, json={"email": email, "perfil": "recepcao"}
    )
    verificar_problema(duplicado, 409, "conflito")

    segredo_link = await _link_do_convite(api, convite["id"])
    consulta = await cliente.get(f"/v1/auth/convites/{segredo_link}")
    assert consulta.status_code == 200
    assert consulta.json() == {
        "clinica_nome": "Clínica Exemplo Alfa",
        "perfil": "recepcao",
        "email_mascarado": email[0] + "***@clinica-alfa.example",
        "expira_em": consulta.json()["expira_em"],
        "conta_existente": False,
    }

    sem_nome = await cliente.post(
        "/v1/auth/convites/aceitar", json={"token": segredo_link, "senha": SENHA_NOVA}
    )
    assert verificar_problema(sem_nome, 422, "validacao")["erros"][0]["campo"] == "nome"
    aceito = await cliente.post(
        "/v1/auth/convites/aceitar",
        json={"token": segredo_link, "nome": "Recepção Nova", "senha": SENHA_NOVA},
    )
    assert aceito.status_code == 201, aceito.text
    assert aceito.json()["etapa"] == "configurar_segundo_fator"
    [aceite] = await eventos(engine_dono, request_id=_rid(aceito))
    assert (aceite["acao"], aceite["clinica_id"], aceite["perfil"]) == (
        "auth.convite.aceitar",
        A,
        "recepcao",
    )

    async with engine_dono.connect() as conexao:
        vinculo = (
            await conexao.execute(
                text(
                    "SELECT v.status, c.aceito_em IS NOT NULL AS aceito"
                    " FROM neurothay.vinculos v JOIN neurothay.usuarios u ON u.id = v.usuario_id"
                    " JOIN neurothay.convites c ON c.aceito_por_usuario_id = u.id"
                    " WHERE u.email = :email AND v.perfil = 'recepcao'"
                ),
                {"email": email},
            )
        ).one()
    assert tuple(vinculo) == ("ativo", True)

    verificar_problema(
        await cliente.get(f"/v1/auth/convites/{segredo_link}"), 404, "nao_encontrado"
    )
    de_novo = await cliente.post(
        "/v1/auth/convites/aceitar",
        json={"token": segredo_link, "nome": "Outra", "senha": SENHA_NOVA},
    )
    verificar_problema(de_novo, 404, "nao_encontrado")


async def test_conta_existente_aceita_com_a_propria_senha(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    usuario_id, email, segredo = await novo_usuario(
        engine_dono, perfil="responsavel", clinica_id=id_seed("beta", "clinica"), com_totp=True
    )
    assert segredo is not None
    recepcao = token_seed(app, "alfa", "lia", "recepcao")
    responsavel_id = id_seed("alfa", "responsavel", "paulo")  # cadastro sem conta
    criado = await cliente.post(
        "/v1/convites",
        headers=recepcao,
        json={"email": email, "perfil": "responsavel", "responsavel_id": str(responsavel_id)},
    )
    assert criado.status_code == 201, criado.text
    segredo_link = await _link_do_convite(api, criado.json()["id"])
    assert (await cliente.get(f"/v1/auth/convites/{segredo_link}")).json()["conta_existente"]

    errada = await cliente.post(
        "/v1/auth/convites/aceitar", json={"token": segredo_link, "senha": "senha-errada-123"}
    )
    verificar_problema(errada, 401, "nao_autenticado")
    aceito = await cliente.post(
        "/v1/auth/convites/aceitar", json={"token": segredo_link, "senha": SENHA_DEV}
    )
    assert aceito.status_code == 201, aceito.text
    assert aceito.json()["etapa"] == "segundo_fator"  # a conta já tinha 2FA
    concluido = await cliente.post(
        "/v1/auth/2fa/verificar",
        json={"desafio_2fa": aceito.json()["desafio_2fa"], "codigo": codigo_totp(segredo)},
    )
    assert concluido.json()["etapa"] == "escolher_contexto"  # Beta e Alfa
    async with engine_dono.connect() as conexao:
        ligado = await conexao.scalar(
            text("SELECT usuario_id FROM neurothay.responsaveis WHERE id = :id"),
            {"id": responsavel_id},
        )
    assert ligado == usuario_id


async def test_regras_de_quem_convida(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    recepcao = token_seed(app, "alfa", "lia", "recepcao")
    gestor = token_seed(app, "alfa", "renata", "gestor")

    negado = await cliente.post(
        "/v1/convites", headers=recepcao, json={"email": _email(), "perfil": "gestor"}
    )
    verificar_problema(negado, 403, "sem_permissao")
    [evento] = await eventos(engine_dono, request_id=_rid(negado))
    assert (evento["acao"], evento["resultado"], evento["perfil"]) == (
        "convite.criar",
        "negado",
        "recepcao",
    )

    sem_cadastro = await cliente.post(
        "/v1/convites", headers=gestor, json={"email": _email(), "perfil": "profissional"}
    )
    assert verificar_problema(sem_cadastro, 422, "validacao")["erros"][0]["campo"] == (
        "profissional_id"
    )
    de_outra_clinica = await cliente.post(
        "/v1/convites",
        headers=gestor,
        json={
            "email": _email(),
            "perfil": "profissional",
            "profissional_id": str(id_seed("beta", "profissional", "elisa")),
        },
    )
    verificar_problema(de_outra_clinica, 422, "validacao")
    ja_ligado = await cliente.post(
        "/v1/convites",
        headers=gestor,
        json={
            "email": _email(),
            "perfil": "profissional",
            "profissional_id": str(id_seed("alfa", "profissional", "ana")),
        },
    )
    verificar_problema(ja_ligado, 409, "conflito")
    ja_tem_acesso = await cliente.post(
        "/v1/convites",
        headers=gestor,
        json={"email": "lia@clinica-alfa.example", "perfil": "recepcao"},
    )
    verificar_problema(ja_tem_acesso, 409, "conflito")

    # A recepção só vê e revoga convites de responsáveis.
    so_responsaveis = (await cliente.get("/v1/convites", headers=recepcao)).json()["dados"]
    assert {c["perfil"] for c in so_responsaveis} <= {"responsavel"}
    convite_gestor = id_seed("alfa", "convite", "recepcao")
    verificar_problema(
        await cliente.post(f"/v1/convites/{convite_gestor}/revogar", headers=recepcao),
        403,
        "sem_permissao",
    )


async def test_convite_revogado_e_expirado_deixam_de_valer(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    gestor = token_seed(app, "alfa", "renata", "gestor")
    revogar = (
        await cliente.post(
            "/v1/convites", headers=gestor, json={"email": _email(), "perfil": "gestor"}
        )
    ).json()
    link_revogado = await _link_do_convite(api, revogar["id"])
    resposta = await cliente.post(f"/v1/convites/{revogar['id']}/revogar", headers=gestor)
    assert resposta.status_code == 204
    [evento] = await eventos(engine_dono, request_id=_rid(resposta))
    assert evento["acao"] == "convite.revogar"
    verificar_problema(
        await cliente.post(f"/v1/convites/{revogar['id']}/revogar", headers=gestor),
        409,
        "conflito",
    )
    verificar_problema(
        await cliente.get(f"/v1/auth/convites/{link_revogado}"), 404, "nao_encontrado"
    )
    # Convite revogado não gera e-mail (tarefa idempotente).
    assert not await servico.enviar_email_convite(
        app.state.engines, EnviadorFalso(), app.state.config, uuid.UUID(revogar["id"]), A
    )

    email = _email()
    expirar = (
        await cliente.post(
            "/v1/convites", headers=gestor, json={"email": email, "perfil": "gestor"}
        )
    ).json()
    link_expirado = await _link_do_convite(api, expirar["id"])
    async with engine_dono.begin() as conexao:
        await conexao.execute(
            text(
                "UPDATE neurothay.convites SET criado_em = :criado, expira_em = :expira"
                " WHERE id = :id"
            ),
            {
                "criado": datetime.now(UTC) - timedelta(hours=80),
                "expira": datetime.now(UTC) - timedelta(hours=8),
                "id": expirar["id"],
            },
        )
    verificar_problema(
        await cliente.get(f"/v1/auth/convites/{link_expirado}"), 404, "nao_encontrado"
    )
    aceite = await cliente.post(
        "/v1/auth/convites/aceitar",
        json={"token": link_expirado, "nome": "Pessoa", "senha": SENHA_NOVA},
    )
    verificar_problema(aceite, 404, "nao_encontrado")
    # O vencido não bloqueia um convite novo para o mesmo e-mail e perfil.
    novo = await cliente.post(
        "/v1/convites", headers=gestor, json={"email": email, "perfil": "gestor"}
    )
    assert novo.status_code == 201


# ---------------------------------------------------------------------------- vínculos


async def test_suspender_vinculo_corta_o_acesso_na_hora(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    usuario_id, email, segredo = await novo_usuario(engine_dono, perfil="recepcao", com_totp=True)
    sessao = await entrar(cliente, email, segredo=segredo)
    acesso = bearer(sessao)
    assert (await cliente.get("/v1/convites", headers=acesso)).status_code == 200
    gestor = token_seed(app, "alfa", "renata", "gestor")
    async with engine_dono.connect() as conexao:
        vinculo_id = await conexao.scalar(
            text("SELECT id FROM neurothay.vinculos WHERE usuario_id = :id"), {"id": usuario_id}
        )

    suspenso = await cliente.patch(
        f"/v1/vinculos/{vinculo_id}", headers=gestor, json={"status": "suspenso"}
    )
    assert suspenso.status_code == 200, suspenso.text
    assert suspenso.json()["status"] == "suspenso"
    assert suspenso.json()["dois_fatores_ativo"] is True
    [evento] = await eventos(engine_dono, request_id=_rid(suspenso))
    assert evento["detalhes"] == {"de": "ativo", "para": "suspenso", "perfil": "recepcao"}

    # O mesmo access token (ainda dentro dos 15 minutos) deixa de valer; o refresh também.
    verificar_problema(await cliente.get("/v1/convites", headers=acesso), 401, "nao_autenticado")
    verificar_problema(await cliente.post("/v1/auth/refresh"), 401, "nao_autenticado")

    reativado = await cliente.patch(
        f"/v1/vinculos/{vinculo_id}", headers=gestor, json={"status": "ativo"}
    )
    assert reativado.json()["status"] == "ativo"
    assert (await cliente.get("/v1/convites", headers=acesso)).status_code == 200

    encerrado = await cliente.patch(
        f"/v1/vinculos/{vinculo_id}", headers=gestor, json={"status": "encerrado"}
    )
    assert encerrado.json()["fim"] is not None
    verificar_problema(
        await cliente.patch(f"/v1/vinculos/{vinculo_id}", headers=gestor, json={"status": "ativo"}),
        409,
        "conflito",
    )
    proprio = id_seed("alfa", "vinculo", "gestor")
    verificar_problema(
        await cliente.patch(f"/v1/vinculos/{proprio}", headers=gestor, json={"status": "suspenso"}),
        409,
        "conflito",
    )


async def test_lista_de_funcionarios_paginada(api: AppECliente) -> None:
    app, cliente = api
    gestor = token_seed(app, "alfa", "renata", "gestor")
    primeira = (await cliente.get("/v1/funcionarios?limite=2", headers=gestor)).json()
    assert len(primeira["dados"]) == 2
    cursor = primeira["paginacao"]["proximo_cursor"]
    assert cursor
    segunda = (
        await cliente.get(f"/v1/funcionarios?limite=2&cursor={cursor}", headers=gestor)
    ).json()
    assert {v["id"] for v in primeira["dados"]}.isdisjoint({v["id"] for v in segunda["dados"]})
    so_profissionais = (
        await cliente.get("/v1/funcionarios?perfil=profissional&status=ativo", headers=gestor)
    ).json()["dados"]
    assert {v["perfil"] for v in so_profissionais} == {"profissional"}
    assert all(v["perfil"] != "responsavel" for v in primeira["dados"] + segunda["dados"])
    adulterado = await cliente.get(f"/v1/funcionarios?cursor={cursor}x", headers=gestor)
    verificar_problema(adulterado, 422, "validacao")


# ---------------------------------------------------------------------------- equipe da criança


async def test_incluir_e_encerrar_na_equipe_libera_e_corta_o_acesso(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    sofia = id_seed("alfa", "crianca", "sofia")  # equipe dos seeds: só a Ana
    carla = token_seed(app, "alfa", "carla", "profissional")
    gestor = token_seed(app, "alfa", "renata", "gestor")
    ontem = (hoje_na_clinica() - timedelta(days=1)).isoformat()

    verificar_problema(
        await cliente.get(f"/v1/criancas/{sofia}/equipe", headers=carla), 403, "fora_da_equipe"
    )
    incluido = await cliente.post(
        f"/v1/criancas/{sofia}/equipe",
        headers=gestor,
        json={
            "profissional_id": str(id_seed("alfa", "profissional", "carla")),
            "funcao": "Psicóloga",
            "inicio": ontem,
        },
    )
    assert incluido.status_code == 201, incluido.text
    membro = incluido.json()
    assert membro["profissional"]["conta_ativa"] is True
    [evento] = await eventos(engine_dono, request_id=_rid(incluido))
    assert (evento["acao"], evento["crianca_id"]) == ("equipe.incluir", sofia)
    duplicado = await cliente.post(
        f"/v1/criancas/{sofia}/equipe",
        headers=gestor,
        json={"profissional_id": str(id_seed("alfa", "profissional", "carla"))},
    )
    verificar_problema(duplicado, 409, "conflito")

    equipe = await cliente.get(f"/v1/criancas/{sofia}/equipe", headers=carla)
    assert equipe.status_code == 200
    assert membro["id"] in [m["id"] for m in equipe.json()["dados"]]

    antes_do_inicio = await cliente.post(
        f"/v1/equipe/{membro['id']}/encerrar",
        headers=gestor,
        json={"fim": (hoje_na_clinica() - timedelta(days=5)).isoformat()},
    )
    verificar_problema(antes_do_inicio, 422, "validacao")
    encerrado = await cliente.post(
        f"/v1/equipe/{membro['id']}/encerrar", headers=gestor, json={"fim": ontem}
    )
    assert encerrado.status_code == 200
    assert encerrado.json()["fim"] == ontem
    [evento] = await eventos(engine_dono, request_id=_rid(encerrado))
    assert (evento["acao"], evento["crianca_id"]) == ("equipe.encerrar", sofia)

    verificar_problema(
        await cliente.get(f"/v1/criancas/{sofia}/equipe", headers=carla), 403, "fora_da_equipe"
    )
    ativos = await cliente.get(f"/v1/criancas/{sofia}/equipe", headers=gestor)
    todos = await cliente.get(
        f"/v1/criancas/{sofia}/equipe?incluir_encerrados=true", headers=gestor
    )
    assert membro["id"] not in [m["id"] for m in ativos.json()["dados"]]
    assert membro["id"] in [m["id"] for m in todos.json()["dados"]]
    verificar_problema(
        await cliente.post(
            f"/v1/equipe/{membro['id']}/encerrar", headers=gestor, json={"fim": ontem}
        ),
        409,
        "conflito",
    )


# ---------------------------------------------------------------------------- plataforma


async def test_operador_cria_e_suspende_clinica(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    operador = token_operador(app)
    cnpj = f"{uuid.uuid4().int % 10**14:014d}"
    corpo: dict[str, Any] = {
        "nome": "Clínica Teste Gama",
        "cnpj": cnpj,
        "email_gestor": "gestora@clinica-gama.example",
        "configuracoes": {"duracao_sessao_padrao_min": 45},
    }

    criada = await cliente.post("/v1/plataforma/clinicas", headers=operador, json=corpo)
    assert criada.status_code == 201, criada.text
    clinica = criada.json()
    assert criada.headers["location"] == f"/v1/plataforma/clinicas/{clinica['id']}"
    assert clinica["status"] == "ativa"
    assert clinica["configuracoes"] == {"duracao_sessao_padrao_min": 45}
    [evento] = await eventos(engine_dono, request_id=_rid(criada))
    assert evento["operador_plataforma"] is True
    assert evento["clinica_id"] is None
    assert evento["recurso_id"] == uuid.UUID(clinica["id"])
    filas = await tarefas(engine_dono, servico.TAREFA_EMAIL_CONVITE)
    assert clinica["id"] in [t["args"]["clinica_id"] for t in filas]
    verificar_problema(
        await cliente.post("/v1/plataforma/clinicas", headers=operador, json=corpo),
        409,
        "conflito",
    )
    fuso_invalido = await cliente.post(
        "/v1/plataforma/clinicas",
        headers=operador,
        json={**corpo, "cnpj": None, "fuso_horario": "Lua/Base"},
    )
    verificar_problema(fuso_invalido, 422, "validacao")

    # O convite do primeiro gestor sai pela tarefa (papel da API, na clínica nova).
    enviador = EnviadorFalso()
    [convite_id] = [
        t["args"]["convite_id"] for t in filas if t["args"]["clinica_id"] == clinica["id"]
    ]
    assert await servico.enviar_email_convite(
        app.state.engines,
        enviador,
        app.state.config,
        uuid.UUID(convite_id),
        uuid.UUID(clinica["id"]),
    )
    assert enviador.mensagens[0].para == "gestora@clinica-gama.example"
    assert "Clínica Teste Gama" in enviador.mensagens[0].assunto

    usuario_id, _email_gestor, _ = await novo_usuario(
        engine_dono, perfil="gestor", clinica_id=uuid.UUID(clinica["id"])
    )
    gestor = token(app, usuario_id, clinica_id=uuid.UUID(clinica["id"]), perfil="gestor")
    assert (await cliente.get("/v1/convites", headers=gestor)).status_code == 200

    suspensa = await cliente.patch(
        f"/v1/plataforma/clinicas/{clinica['id']}",
        headers=operador,
        json={"status": "suspensa", "motivo": "Inadimplência (teste)"},
    )
    assert suspensa.json()["status"] == "suspensa"
    [evento] = await eventos(engine_dono, request_id=_rid(suspensa))
    assert evento["detalhes"] == {"de": "ativa", "para": "suspensa"}
    verificar_problema(await cliente.get("/v1/convites", headers=gestor), 403, "clinica_suspensa")

    lista = (await cliente.get("/v1/plataforma/clinicas?limite=100", headers=operador)).json()
    assert clinica["id"] in [c["id"] for c in lista["dados"]]

    encerrada = await cliente.patch(
        f"/v1/plataforma/clinicas/{clinica['id']}",
        headers=operador,
        json={"status": "encerrada", "motivo": "Fim do contrato (teste)"},
    )
    assert encerrada.json()["status"] == "encerrada"
    verificar_problema(
        await cliente.patch(
            f"/v1/plataforma/clinicas/{clinica['id']}",
            headers=operador,
            json={"status": "ativa", "motivo": "Reabrir (teste)"},
        ),
        409,
        "conflito",
    )
    verificar_problema(
        await cliente.patch(
            f"/v1/plataforma/clinicas/{uuid.uuid4()}",
            headers=operador,
            json={"status": "ativa", "motivo": "Inexistente"},
        ),
        404,
        "nao_encontrado",
    )
