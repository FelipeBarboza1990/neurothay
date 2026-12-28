"""Fluxos de autenticação (docs/07_api.md, seção 7.3; docs/05_arquitetura.md, seção 5.8)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import pyotp
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.modulos.identidade import servico
from neurothay.nucleo.banco import Engines
from neurothay.seeds.carga import SENHA_DEV, id_seed
from tests.acesso import (
    SENHA_NOVA,
    A,
    B,
    EnviadorFalso,
    bearer,
    codigo_seed,
    codigo_totp,
    entrar,
    eventos,
    novo_usuario,
    tarefas,
)
from tests.apoio import (
    AppECliente,
    cliente_para,
    nova_config,
    segredos_producao,
    verificar_problema,
)
from tests.banco import Bancos

pytestmark = [pytest.mark.anyio, pytest.mark.integracao]


def _claims(resultado: dict[str, Any]) -> dict[str, Any]:
    token = (
        resultado["tokens"]["access_token"] if "tokens" in resultado else resultado["access_token"]
    )
    claims: dict[str, Any] = jwt.decode(token, options={"verify_signature": False})
    return claims


def _rid(resposta: httpx.Response) -> uuid.UUID:
    return uuid.UUID(resposta.headers["x-request-id"])


# ---------------------------------------------------------------------------- login


async def test_login_sem_2fa_conclui_com_cookie_e_auditoria(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    resposta = await cliente.post(
        "/v1/auth/login", json={"email": "Mariana@Clinica-Alfa.example ", "senha": SENHA_DEV}
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["etapa"] == "concluido"
    assert "desafio_2fa" not in corpo
    assert corpo["tokens"]["token_type"] == "Bearer"  # noqa: S105
    assert corpo["tokens"]["expires_in"] == 900
    claims = _claims(corpo)
    assert claims["cid"] == str(A)
    assert claims["perfil"] == "responsavel"
    assert claims["amr"] == ["pwd"]
    cookie = resposta.headers["set-cookie"]
    assert cookie.startswith("nc_refresh=")
    for atributo in ("HttpOnly", "Path=/v1/auth", "SameSite=strict", "Max-Age=604800"):
        assert atributo.lower() in cookie.lower()
    assert "secure" not in cookie.lower()  # ambiente de teste (HTTP local)
    [evento] = await eventos(engine_dono, request_id=_rid(resposta))
    assert evento["acao"] == "auth.login"
    assert evento["resultado"] == "sucesso"
    assert evento["usuario_id"] == id_seed("alfa", "usuario", "mariana")
    assert evento["detalhes"] == {"etapa": "concluido"}


async def test_cookie_secure_fora_do_ambiente_local(bancos: Bancos) -> None:
    config = nova_config(
        banco_url=bancos.app,
        banco_url_auth=bancos.auth,
        banco_url_plataforma=bancos.plataforma,
        ambiente="homologacao",
        **segredos_producao(),
    )
    assert config.cookie_seguro is True
    async with cliente_para(config) as par:
        _app, cliente = par
        resposta = await cliente.post(
            "/v1/auth/login", json={"email": "mariana@clinica-alfa.example", "senha": SENHA_DEV}
        )
    assert "secure" in resposta.headers["set-cookie"].lower()


async def test_login_com_2fa_e_desafio_de_uso_unico(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    _id, email, segredo = await novo_usuario(engine_dono, perfil="gestor", com_totp=True)
    assert segredo is not None

    primeira = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    assert primeira.json()["etapa"] == "segundo_fator"
    assert "set-cookie" not in primeira.headers
    desafio = primeira.json()["desafio_2fa"]

    errado = await cliente.post(
        "/v1/auth/2fa/verificar", json={"desafio_2fa": desafio, "codigo": "000000"}
    )
    verificar_problema(errado, 401, "nao_autenticado")
    [negado] = await eventos(engine_dono, request_id=_rid(errado))
    assert (negado["acao"], negado["resultado"]) == ("auth.segundo_fator", "negado")

    certo = await cliente.post(
        "/v1/auth/2fa/verificar", json={"desafio_2fa": desafio, "codigo": codigo_totp(segredo)}
    )
    assert certo.status_code == 200, certo.text
    assert certo.json()["etapa"] == "concluido"
    assert _claims(certo.json())["amr"] == ["pwd", "otp"]
    assert "nc_refresh=" in certo.headers["set-cookie"]

    # O mesmo desafio (e o mesmo código) não servem de novo.
    repetido = await cliente.post(
        "/v1/auth/2fa/verificar",
        json={"desafio_2fa": desafio, "codigo": codigo_totp(segredo, 1)},
    )
    verificar_problema(repetido, 401, "nao_autenticado")


async def test_desafio_aceita_no_maximo_5_tentativas(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    _id, email, segredo = await novo_usuario(engine_dono, perfil="recepcao", com_totp=True)
    assert segredo is not None
    login = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    desafio = login.json()["desafio_2fa"]
    for _ in range(5):
        await cliente.post(
            "/v1/auth/2fa/verificar", json={"desafio_2fa": desafio, "codigo": "111111"}
        )
    sexta = await cliente.post(
        "/v1/auth/2fa/verificar", json={"desafio_2fa": desafio, "codigo": codigo_totp(segredo)}
    )
    corpo = verificar_problema(sexta, 401, "nao_autenticado")
    assert "Entre de novo" in corpo["detail"]


async def test_erro_identico_para_email_inexistente_e_senha_errada(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    _id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    inexistente = await cliente.post(
        "/v1/auth/login", json={"email": "ninguem@clinica-alfa.example", "senha": SENHA_DEV}
    )
    errada = await cliente.post("/v1/auth/login", json={"email": email, "senha": "senha-errada!!"})

    a = verificar_problema(inexistente, 401, "nao_autenticado")
    b = verificar_problema(errada, 401, "nao_autenticado")
    for corpo in (a, b):
        del corpo["request_id"]
    assert a == b
    [evento] = await eventos(engine_dono, request_id=_rid(inexistente))
    assert evento["usuario_id"] is None
    assert evento["detalhes"]["motivo"] == "usuario_inexistente"


async def test_bloqueio_progressivo_depois_de_5_falhas(
    bancos: Bancos, api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    usuario_id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    for _ in range(5):
        resposta = await cliente.post(
            "/v1/auth/login", json={"email": email, "senha": "senha-errada!!"}
        )
        verificar_problema(resposta, 401, "nao_autenticado")
    # Sexta tentativa do mesmo IP e e-mail no minuto: limite de requisições (429).
    limite = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    verificar_problema(limite, 429, "limite_excedido")
    assert int(limite.headers["retry-after"]) >= 1

    # Outra instância (contadores zerados): a conta continua bloqueada, com a mesma resposta.
    config = nova_config(
        banco_url=bancos.app, banco_url_auth=bancos.auth, banco_url_plataforma=bancos.plataforma
    )
    async with cliente_para(config) as (_outra, outro_cliente):
        bloqueada = await outro_cliente.post(
            "/v1/auth/login", json={"email": email, "senha": SENHA_DEV}
        )
    corpo = verificar_problema(bloqueada, 401, "nao_autenticado")
    assert corpo["detail"] == "E-mail ou senha incorretos."
    async with engine_dono.connect() as conexao:
        tentativas, ate = (
            await conexao.execute(
                text(
                    "SELECT tentativas_falhas, bloqueado_ate FROM neurothay.credenciais_usuario"
                    " WHERE usuario_id = :id"
                ),
                {"id": usuario_id},
            )
        ).one()
    assert tentativas == 5
    assert ate > datetime.now(UTC)
    [evento] = await eventos(engine_dono, request_id=_rid(bloqueada))
    assert evento["detalhes"]["motivo"] == "bloqueado"


# ---------------------------------------------------------------------------- 2FA


async def test_primeiro_acesso_configura_e_ativa_2fa_e_usa_codigo_de_recuperacao(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    usuario_id, email, _ = await novo_usuario(engine_dono, perfil="profissional")

    login = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    corpo = login.json()
    assert corpo["etapa"] == "configurar_segundo_fator"
    assert "set-cookie" not in login.headers
    configuracao = bearer(corpo)
    assert _claims(corpo)["cfg"] is True

    # O token de configuração não abre nenhuma outra rota.
    verificar_problema(
        await cliente.get("/v1/me", headers=configuracao), 401, "segundo_fator_necessario"
    )
    verificar_problema(
        await cliente.get("/v1/convites", headers=configuracao), 401, "segundo_fator_necessario"
    )

    uri = (await cliente.post("/v1/auth/2fa/configurar", headers=configuracao)).json()[
        "otpauth_uri"
    ]
    segredo = pyotp.parse_uri(uri).secret
    assert uri.startswith("otpauth://totp/NeuroThay:")

    errado = await cliente.post(
        "/v1/auth/2fa/ativar", headers=configuracao, json={"codigo": "000000"}
    )
    corpo_erro = verificar_problema(errado, 422, "validacao")
    assert corpo_erro["erros"][0]["campo"] == "codigo"

    ativado = await cliente.post(
        "/v1/auth/2fa/ativar", headers=configuracao, json={"codigo": codigo_totp(segredo)}
    )
    assert ativado.status_code == 200, ativado.text
    codigos = ativado.json()["codigos_recuperacao"]
    assert len(set(codigos)) == 10
    assert ativado.json()["sessao"]["etapa"] == "concluido"
    assert _claims(ativado.json()["sessao"])["amr"] == ["pwd", "otp"]
    assert "nc_refresh=" in ativado.headers["set-cookie"]
    acoes = [e["acao"] for e in await eventos(engine_dono, usuario_id=usuario_id)]
    assert "auth.segundo_fator.configurar" in acoes
    assert "auth.segundo_fator.ativar" in acoes

    verificar_problema(
        await cliente.post("/v1/auth/2fa/configurar", headers=bearer(ativado.json()["sessao"])),
        409,
        "conflito",
    )

    # Código de recuperação: vale uma vez.
    for esperado in (200, 401):
        desafio = (
            await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
        ).json()["desafio_2fa"]
        resposta = await cliente.post(
            "/v1/auth/2fa/verificar", json={"desafio_2fa": desafio, "codigo": codigos[0]}
        )
        assert resposta.status_code == esperado, resposta.text


async def test_responsavel_ativa_2fa_opcional_sem_nova_sessao(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    _id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    sessao = await entrar(cliente, email)
    uri = (await cliente.post("/v1/auth/2fa/configurar", headers=bearer(sessao))).json()[
        "otpauth_uri"
    ]
    ativado = await cliente.post(
        "/v1/auth/2fa/ativar",
        headers=bearer(sessao),
        json={"codigo": codigo_totp(pyotp.parse_uri(uri).secret)},
    )
    assert ativado.status_code == 200
    assert "sessao" not in ativado.json()
    assert "set-cookie" not in ativado.headers
    # Daqui em diante o login pede o segundo fator.
    login = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    assert login.json()["etapa"] == "segundo_fator"


# ---------------------------------------------------------------------------- contexto e refresh


async def test_escolha_de_contexto_e_refresh_que_mantem_o_contexto(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    email = "fabio@clinica-alfa.example"
    login = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    verificado = await cliente.post(
        "/v1/auth/2fa/verificar",
        json={"desafio_2fa": login.json()["desafio_2fa"], "codigo": codigo_seed(email)},
    )
    corpo = verificado.json()
    assert corpo["etapa"] == "escolher_contexto"
    assert {c["clinica_id"] for c in corpo["contextos"]} == {str(A), str(B)}
    sem_contexto = bearer(corpo)
    assert "cid" not in _claims(corpo)

    me = (await cliente.get("/v1/me", headers=sem_contexto)).json()
    assert me["contexto_atual"] is None
    assert len(me["contextos"]) == 2
    verificar_problema(
        await cliente.get(f"/v1/criancas/{uuid.uuid4()}/equipe", headers=sem_contexto),
        403,
        "sem_permissao",
    )
    verificar_problema(
        await cliente.post(
            "/v1/auth/contexto",
            headers=sem_contexto,
            json={"clinica_id": str(B), "perfil": "gestor"},
        ),
        403,
        "sem_permissao",
    )

    cookie_antes = cliente.cookies["nc_refresh"]
    escolhido = await cliente.post(
        "/v1/auth/contexto",
        headers=sem_contexto,
        json={"clinica_id": str(B), "perfil": "profissional"},
    )
    assert escolhido.status_code == 200, escolhido.text
    claims = _claims(escolhido.json())
    assert claims["cid"] == str(B)
    assert claims["perfil"] == "profissional"
    assert claims["pid"] == str(id_seed("beta", "profissional", "alfa-fabio"))
    assert claims["amr"] == ["pwd", "otp"]
    assert cliente.cookies["nc_refresh"] != cookie_antes
    [evento] = await eventos(engine_dono, request_id=_rid(escolhido))
    assert (evento["acao"], evento["clinica_id"], evento["perfil"]) == (
        "auth.contexto",
        B,
        "profissional",
    )

    renovado = await cliente.post("/v1/auth/refresh")
    assert renovado.status_code == 200
    assert _claims(renovado.json())["cid"] == str(B)
    me = (await cliente.get("/v1/me", headers=bearer({"tokens": renovado.json()}))).json()
    assert me["contexto_atual"]["clinica_id"] == str(B)
    assert "equipe.listar" in me["contexto_atual"]["permissoes"]


async def test_reuso_de_refresh_revoga_a_familia(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    usuario_id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    await entrar(cliente, email)
    primeiro = cliente.cookies["nc_refresh"]

    rotacao = await cliente.post("/v1/auth/refresh")
    assert rotacao.status_code == 200
    segundo = cliente.cookies["nc_refresh"]
    assert segundo != primeiro

    cliente.cookies.set("nc_refresh", primeiro, path="/v1/auth")
    reuso = await cliente.post("/v1/auth/refresh")
    verificar_problema(reuso, 401, "nao_autenticado")
    [evento] = await eventos(engine_dono, request_id=_rid(reuso))
    assert evento["resultado"] == "negado"
    assert evento["detalhes"]["motivo"] == "reuso_detectado"

    # O token mais novo da família também morreu.
    cliente.cookies.set("nc_refresh", segundo, path="/v1/auth")
    verificar_problema(await cliente.post("/v1/auth/refresh"), 401, "nao_autenticado")
    async with engine_dono.connect() as conexao:
        motivos = set(
            await conexao.scalars(
                text(
                    "SELECT motivo_revogacao FROM neurothay.sessoes_autenticacao"
                    " WHERE usuario_id = :id"
                ),
                {"id": usuario_id},
            )
        )
    assert motivos == {"reuso_detectado"}


async def test_logout_revoga_e_apaga_o_cookie(api: AppECliente, engine_dono: AsyncEngine) -> None:
    _app, cliente = api
    _id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    await entrar(cliente, email)
    refresh = cliente.cookies["nc_refresh"]

    saida = await cliente.post("/v1/auth/logout")
    assert saida.status_code == 204
    assert (
        'nc_refresh=""' in saida.headers["set-cookie"] or "Max-Age=0" in saida.headers["set-cookie"]
    )
    [evento] = await eventos(engine_dono, request_id=_rid(saida))
    assert evento["acao"] == "auth.logout"

    cliente.cookies.set("nc_refresh", refresh, path="/v1/auth")
    verificar_problema(await cliente.post("/v1/auth/refresh"), 401, "nao_autenticado")
    # Logout sem cookie (ou repetido) continua 204.
    cliente.cookies.clear()
    assert (await cliente.post("/v1/auth/logout")).status_code == 204


async def test_operador_entra_sem_clinica(api: AppECliente) -> None:
    _app, cliente = api
    email = "operador@neurothay.example"
    login = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    sessao = (
        await cliente.post(
            "/v1/auth/2fa/verificar",
            json={"desafio_2fa": login.json()["desafio_2fa"], "codigo": codigo_seed(email)},
        )
    ).json()
    assert sessao["etapa"] == "concluido"
    assert _claims(sessao)["perfil"] == "operador"
    assert "cid" not in _claims(sessao)
    me = (await cliente.get("/v1/me", headers=bearer(sessao))).json()
    assert me["contexto_atual"]["perfil"] == "operador"
    assert me["contexto_atual"]["clinica_id"] is None
    assert me["contextos"] == []
    renovado = await cliente.post("/v1/auth/refresh")
    assert _claims(renovado.json())["perfil"] == "operador"


# ---------------------------------------------------------------------------- /me


async def test_atualiza_nome_e_telefone(api: AppECliente, engine_dono: AsyncEngine) -> None:
    _app, cliente = api
    usuario_id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    sessao = await entrar(cliente, email)

    resposta = await cliente.patch(
        "/v1/me", headers=bearer(sessao), json={"nome": "Nome Novo", "telefone": "+5511999990000"}
    )

    assert resposta.status_code == 200
    assert resposta.json()["nome"] == "Nome Novo"
    assert resposta.json()["telefone"] == "+5511999990000"
    [evento] = await eventos(engine_dono, request_id=_rid(resposta))
    assert evento["acao"] == "usuario.atualizar"
    assert evento["recurso_id"] == usuario_id
    assert evento["detalhes"] == {"campos": ["nome", "telefone"]}
    assert "Nome Novo" not in str(evento)
    invalido = await cliente.patch("/v1/me", headers=bearer(sessao), json={"email": "x@y.z"})
    verificar_problema(invalido, 422, "validacao")


# ---------------------------------------------------------------------------- senha


async def test_redefinicao_de_senha_pelo_link_do_worker(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    usuario_id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    await entrar(cliente, email)
    antigo = cliente.cookies["nc_refresh"]

    pedido = await cliente.post("/v1/auth/senha/esqueci", json={"email": email})
    assert pedido.status_code == 202
    [token_id] = await _tokens_de_senha(engine_dono, usuario_id)
    # A tarefa entrou na fila na mesma transação, só com o identificador.
    [tarefa] = [
        t
        for t in await tarefas(engine_dono, servico.TAREFA_EMAIL_SENHA)
        if t["args"] == {"token_id": str(token_id)}
    ]

    enviador = EnviadorFalso()
    engines: Engines = app.state.engines
    enviado = await servico.enviar_email_redefinicao_senha(
        engines, enviador, app.state.config, uuid.UUID(tarefa["args"]["token_id"])
    )
    assert enviado is True
    mensagem = enviador.mensagens[0]
    assert mensagem.para == email
    assert enviador.link().startswith("http://localhost:3000/redefinir-senha?token=")
    assert enviador.link() in mensagem.html

    fraca = await cliente.post(
        "/v1/auth/senha/redefinir", json={"token": enviador.token(), "nova_senha": "curta"}
    )
    verificar_problema(fraca, 422, "validacao")
    trocada = await cliente.post(
        "/v1/auth/senha/redefinir", json={"token": enviador.token(), "nova_senha": SENHA_NOVA}
    )
    assert trocada.status_code == 204
    [evento] = await eventos(engine_dono, request_id=_rid(trocada))
    assert evento["acao"] == "auth.senha.redefinir"

    # Link de uso único; sessões revogadas; a senha antiga deixou de valer.
    de_novo = await cliente.post(
        "/v1/auth/senha/redefinir", json={"token": enviador.token(), "nova_senha": SENHA_NOVA}
    )
    verificar_problema(de_novo, 404, "nao_encontrado")
    cliente.cookies.set("nc_refresh", antigo, path="/v1/auth")
    verificar_problema(await cliente.post("/v1/auth/refresh"), 401, "nao_autenticado")
    velha = await cliente.post("/v1/auth/login", json={"email": email, "senha": SENHA_DEV})
    verificar_problema(velha, 401, "nao_autenticado")
    assert (await entrar(cliente, email, SENHA_NOVA))["etapa"] == "concluido"
    # A tarefa repetida (token já usado) não envia outro e-mail: é idempotente.
    assert (
        await servico.enviar_email_redefinicao_senha(
            engines, enviador, app.state.config, uuid.UUID(tarefa["args"]["token_id"])
        )
        is False
    )


async def _tokens_de_senha(engine_dono: AsyncEngine, usuario_id: uuid.UUID) -> list[uuid.UUID]:
    async with engine_dono.connect() as conexao:
        return list(
            await conexao.scalars(
                text("SELECT id FROM neurothay.tokens_redefinicao_senha WHERE usuario_id = :id"),
                {"id": usuario_id},
            )
        )


async def test_esqueci_com_email_desconhecido_responde_202_sem_tarefa(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    _app, cliente = api
    antes = len(await tarefas(engine_dono, servico.TAREFA_EMAIL_SENHA))
    resposta = await cliente.post(
        "/v1/auth/senha/esqueci", json={"email": "ninguem@clinica-alfa.example"}
    )
    assert resposta.status_code == 202
    assert len(await tarefas(engine_dono, servico.TAREFA_EMAIL_SENHA)) == antes
    for _ in range(2):
        await cliente.post("/v1/auth/senha/esqueci", json={"email": "ninguem@clinica-alfa.example"})
    excedido = await cliente.post(
        "/v1/auth/senha/esqueci", json={"email": "ninguem@clinica-alfa.example"}
    )
    verificar_problema(excedido, 429, "limite_excedido")


async def test_token_de_redefinicao_expirado(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    usuario_id, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    await cliente.post("/v1/auth/senha/esqueci", json={"email": email})
    [token_id] = await _tokens_de_senha(engine_dono, usuario_id)
    enviador = EnviadorFalso()
    await servico.enviar_email_redefinicao_senha(
        app.state.engines, enviador, app.state.config, token_id
    )
    async with engine_dono.begin() as conexao:
        await conexao.execute(
            text(
                "UPDATE neurothay.tokens_redefinicao_senha SET criado_em = :antes,"
                " expira_em = :expira WHERE id = :id"
            ),
            {
                "antes": datetime.now(UTC) - timedelta(hours=3),
                "expira": datetime.now(UTC) - timedelta(hours=2),
                "id": token_id,
            },
        )
    resposta = await cliente.post(
        "/v1/auth/senha/redefinir", json={"token": enviador.token(), "nova_senha": SENHA_NOVA}
    )
    verificar_problema(resposta, 404, "nao_encontrado")
