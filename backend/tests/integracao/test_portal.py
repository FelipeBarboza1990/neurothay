"""Portal dos responsáveis e família (etapa 7): o responsável só vê o que foi liberado.

Cada teste que muda estado usa crianças e famílias novas (os seeds ficam intactos); as
leituras de evolução e relatórios usam o prontuário dos seeds (Lucas F. e Mariana F.).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.modulos.portal import servico
from neurothay.modulos.portal.servico import TAREFA_EMAIL_COMUNICADO
from neurothay.seeds.carga import id_seed
from tests.acesso import (
    A,
    EnviadorFalso,
    eventos,
    hoje_na_clinica,
    novo_usuario,
    tarefas,
    token,
    token_seed,
)
from tests.apoio import AppECliente, verificar_problema
from tests.clinica_teste import inserir
from tests.crianca_teste import ANA, BRUNO, nova_crianca, novo_agendamento

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]

LUCAS = id_seed("alfa", "crianca", "lucas")
DAVI = id_seed("beta", "crianca", "davi")

CHAVES_ATIVIDADE = {
    "id",
    "crianca_id",
    "titulo",
    "instrucoes",
    "frequencia_sugerida",
    "objetivo_id",
    "material_documento_id",
    "profissional_nome",
    "status",
    "publicada_em",
}


async def nova_familia(
    engine_dono: AsyncEngine, *criancas: uuid.UUID, **vinculo: Any
) -> tuple[uuid.UUID, uuid.UUID]:
    """Responsável com usuário do portal, vinculado às crianças; devolve (usuário, responsável)."""
    usuario, _, _ = await novo_usuario(engine_dono, perfil="responsavel")
    responsavel = await inserir(
        engine_dono, "responsaveis", clinica_id=A, usuario_id=usuario, nome="Família Teste"
    )
    for crianca in criancas:
        await vincular(engine_dono, crianca, responsavel, **vinculo)
    return usuario, responsavel


async def vincular(
    engine_dono: AsyncEngine, crianca: uuid.UUID, responsavel: uuid.UUID, **vinculo: Any
) -> uuid.UUID:
    valores: dict[str, Any] = {
        "parentesco": "mae",
        "representante_legal": True,
        "pode_acessar_portal": True,
        "inicio": hoje_na_clinica() - timedelta(days=400),
        **vinculo,
    }
    return await inserir(
        engine_dono,
        "crianca_responsavel",
        clinica_id=A,
        crianca_id=crianca,
        responsavel_id=responsavel,
        **valores,
    )


def _resp(app: FastAPI, usuario: uuid.UUID) -> dict[str, str]:
    return token(app, usuario, clinica_id=A, perfil="responsavel", otp=False)


def _ana(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "ana", "profissional")


def _gestor(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "renata", "gestor")


async def _sql(engine_dono: AsyncEngine, sql: str, **parametros: Any) -> None:
    async with engine_dono.begin() as conexao:
        await conexao.execute(text("SET LOCAL search_path = neurothay"))
        await conexao.execute(text(sql), parametros)


ROTAS_DA_CRIANCA = (
    "inicio",
    "agenda",
    "evolucao",
    "relatorios",
    "atividades-casa",
    "observacoes",
)


# ---- Quem é "minha criança" ----


async def test_responsavel_so_ve_criancas_com_vinculo_vigente_e_acesso(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    minha, sem_acesso, encerrada, futura, alheia = [
        await nova_crianca(engine_dono) for _ in "12345"
    ]
    usuario, responsavel = await nova_familia(engine_dono, minha)
    await vincular(engine_dono, sem_acesso, responsavel, pode_acessar_portal=False)
    ontem = hoje_na_clinica() - timedelta(days=1)
    await vincular(engine_dono, encerrada, responsavel, fim=ontem)
    await vincular(engine_dono, futura, responsavel, inicio=hoje_na_clinica() + timedelta(days=5))
    await nova_familia(engine_dono, alheia)
    cabecalhos = _resp(app, usuario)

    lista = await cliente.get("/v1/portal/criancas", headers=cabecalhos)
    assert lista.status_code == 200
    [crianca] = lista.json()["dados"]
    assert crianca["id"] == str(minha)
    assert set(crianca) == {"id", "nome", "nome_preferido", "parentesco", "representante_legal"}

    for negada in (sem_acesso, encerrada, futura, alheia):
        for rota in ROTAS_DA_CRIANCA:
            resposta = await cliente.get(f"/v1/portal/criancas/{negada}/{rota}", headers=cabecalhos)
            verificar_problema(resposta, 403, "sem_permissao")
    [negado] = await eventos(
        engine_dono,
        request_id=uuid.UUID(resposta.headers["x-request-id"]),
        resultado="negado",
    )
    assert negado["crianca_id"] == alheia
    assert negado["perfil"] == "responsavel"

    # Criança de outra clínica (ou inexistente) é indistinguível: 404.
    for rota in ROTAS_DA_CRIANCA:
        resposta = await cliente.get(f"/v1/portal/criancas/{DAVI}/{rota}", headers=cabecalhos)
        verificar_problema(resposta, 404, "nao_encontrado")


async def test_vinculo_revogado_perde_tudo(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    usuario, responsavel = await nova_familia(engine_dono, crianca)
    cabecalhos = _resp(app, usuario)
    criado = await cliente.post(
        "/v1/comunicados",
        json={
            "titulo": "Aviso à família",
            "corpo": "Texto do aviso.",
            "alcance": "criancas_selecionadas",
            "crianca_ids": [str(crianca)],
        },
        headers=_ana(app),
    )
    await cliente.post(f"/v1/comunicados/{criado.json()['id']}/publicar", headers=_ana(app))
    recebidos = (await cliente.get("/v1/portal/comunicados", headers=cabecalhos)).json()
    assert [c["id"] for c in recebidos["dados"]] == [criado.json()["id"]]

    await _sql(
        engine_dono,
        "UPDATE crianca_responsavel SET pode_acessar_portal = false"
        " WHERE crianca_id = :c AND responsavel_id = :r",
        c=crianca,
        r=responsavel,
    )
    assert (await cliente.get("/v1/portal/criancas", headers=cabecalhos)).json()["dados"] == []
    assert (await cliente.get("/v1/portal/comunicados", headers=cabecalhos)).json()["dados"] == []
    verificar_problema(
        await cliente.post(
            f"/v1/portal/comunicados/{criado.json()['id']}/lido", headers=cabecalhos
        ),
        404,
        "nao_encontrado",
    )
    verificar_problema(
        await cliente.get(f"/v1/portal/criancas/{crianca}/agenda", headers=cabecalhos),
        403,
        "sem_permissao",
    )


# ---- Agenda ----


async def test_agenda_sem_dados_internos_e_so_da_crianca(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca, outra = await nova_crianca(engine_dono, ANA), await nova_crianca(engine_dono, ANA)
    usuario, _ = await nova_familia(engine_dono, crianca)
    amanha = datetime.now(UTC).replace(microsecond=0) + timedelta(days=1)
    cancelado = await novo_agendamento(
        engine_dono, crianca, ANA, amanha + timedelta(hours=3), "cancelado"
    )
    agendado = await novo_agendamento(engine_dono, crianca, ANA, amanha)
    await novo_agendamento(engine_dono, outra, ANA, amanha + timedelta(hours=1))

    resposta = await cliente.get(
        f"/v1/portal/criancas/{crianca}/agenda", headers=_resp(app, usuario)
    )
    assert resposta.status_code == 200
    dados = resposta.json()["dados"]
    assert [a["id"] for a in dados] == [str(agendado), str(cancelado)]
    for item in dados:
        assert set(item) == {"id", "inicio", "fim", "status", "profissional_nome", "profissao"}
    assert dados[0]["profissional_nome"] == "Ana Souza"
    assert "Teste" not in resposta.text  # justificativa do cancelamento

    inicio = await cliente.get(f"/v1/portal/criancas/{crianca}/inicio", headers=_resp(app, usuario))
    assert inicio.json()["proxima_sessao"]["id"] == str(agendado)
    assert inicio.json()["crianca"]["id"] == str(crianca)
    [evento] = await eventos(
        engine_dono, request_id=uuid.UUID(inicio.headers["x-request-id"]), acao="portal.inicio"
    )
    assert evento["crianca_id"] == crianca

    invertida = await cliente.get(
        f"/v1/portal/criancas/{crianca}/agenda?de=2026-02-01&ate=2026-01-01",
        headers=_resp(app, usuario),
    )
    verificar_problema(invertida, 422, "validacao")
    longa = await cliente.get(
        f"/v1/portal/criancas/{crianca}/agenda?de=2025-01-01&ate=2026-06-01",
        headers=_resp(app, usuario),
    )
    verificar_problema(longa, 422, "validacao")


# ---- Evolução: só objetivos visíveis ----


async def test_evolucao_so_dos_objetivos_visiveis(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    periodo = "de=2026-06-01&ate=2026-12-31"
    portal = await cliente.get(
        f"/v1/portal/criancas/{LUCAS}/evolucao?{periodo}",
        headers=token_seed(app, "alfa", "mariana", "responsavel"),
    )
    equipe = await cliente.get(f"/v1/criancas/{LUCAS}/evolucao?{periodo}", headers=_ana(app))
    assert portal.status_code == 200, portal.text
    visiveis = {o["descricao"] for o in portal.json()["objetivos"]}
    todos = {o["descricao"] for o in equipe.json()["objetivos"]}
    assert visiveis == {
        "Pedir ajuda ou pausa com cartão ou fala",
        "Iniciar interação com um colega durante a brincadeira",
    }
    assert "Vestir camiseta com apoio mínimo" in todos - visiveis
    assert all(o["serie"] for o in portal.json()["objetivos"])
    habilidades_portal = {h["nome"] for h in portal.json()["habilidades"]}
    habilidades_equipe = {h["nome"] for h in equipe.json()["habilidades"]}
    assert habilidades_portal < habilidades_equipe
    contagem = portal.json()["contagem_objetivos"]
    assert sum(contagem.values()) == 2
    assert portal.json()["comparacao"] is None
    [evento] = await eventos(
        engine_dono,
        request_id=uuid.UUID(portal.headers["x-request-id"]),
        acao="portal.evolucao.ler",
    )
    assert evento["crianca_id"] == LUCAS

    padrao = await cliente.get(
        f"/v1/portal/criancas/{LUCAS}/evolucao",
        headers=token_seed(app, "alfa", "mariana", "responsavel"),
    )
    assert padrao.status_code == 200
    assert padrao.json()["periodo"]["ate"] == hoje_na_clinica().isoformat()


async def test_esconder_objetivo_tira_do_portal(api: AppECliente, engine_dono: AsyncEngine) -> None:
    """A versão mais recente decide: esconder no plano vigente tira todo o histórico."""
    app, cliente = api
    pedir_v2 = id_seed("alfa", "objetivo", "v2", "pedir")
    mariana = token_seed(app, "alfa", "mariana", "responsavel")
    url = f"/v1/portal/criancas/{LUCAS}/evolucao?de=2026-06-01&ate=2026-12-31"
    try:
        await _sql(
            engine_dono,
            "UPDATE objetivos SET visivel_responsaveis = false WHERE id = :id",
            id=pedir_v2,
        )
        descricoes = {
            o["descricao"] for o in (await cliente.get(url, headers=mariana)).json()["objetivos"]
        }
        assert descricoes == {"Iniciar interação com um colega durante a brincadeira"}
    finally:
        await _sql(
            engine_dono,
            "UPDATE objetivos SET visivel_responsaveis = true WHERE id = :id",
            id=pedir_v2,
        )


# ---- Relatórios: só liberados ----


async def test_relatorios_so_liberados(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    mariana = token_seed(app, "alfa", "mariana", "responsavel")
    lista = await cliente.get(f"/v1/portal/criancas/{LUCAS}/relatorios", headers=mariana)
    assert lista.status_code == 200, lista.text
    dados = lista.json()["dados"]
    assert dados
    assert {r["status"] for r in dados} == {"liberado_responsaveis"}
    liberado = id_seed("alfa", "relatorio", "dez")
    assert str(liberado) in {r["id"] for r in dados}

    pdf = await cliente.get(f"/v1/portal/relatorios/{liberado}/pdf", headers=mariana)
    assert pdf.status_code == 200, pdf.text
    assert pdf.json()["metodo"] == "GET"
    [evento] = await eventos(
        engine_dono,
        request_id=uuid.UUID(pdf.headers["x-request-id"]),
        acao="portal.relatorio.baixar",
    )
    assert evento["recurso_id"] == liberado
    assert evento["crianca_id"] == LUCAS

    # Rascunho da mesma criança: não aparece e o PDF é 404.
    rascunho = await inserir(
        engine_dono,
        "relatorios",
        clinica_id=A,
        crianca_id=LUCAS,
        autor_profissional_id=ANA,
        titulo="Rascunho interno",
        periodo_inicio=hoje_na_clinica() - timedelta(days=30),
        periodo_fim=hoje_na_clinica(),
        conteudo_cifrado=b"\x00",
    )
    try:
        lista = await cliente.get(f"/v1/portal/criancas/{LUCAS}/relatorios", headers=mariana)
        assert str(rascunho) not in {r["id"] for r in lista.json()["dados"]}
        verificar_problema(
            await cliente.get(f"/v1/portal/relatorios/{rascunho}/pdf", headers=mariana),
            404,
            "nao_encontrado",
        )
    finally:
        await _sql(engine_dono, "DELETE FROM relatorios WHERE id = :id", id=rascunho)

    # Relatório liberado de uma criança que não é dela: 403 auditado.
    outra = await nova_crianca(engine_dono)
    usuario, _ = await nova_familia(engine_dono, outra)
    verificar_problema(
        await cliente.get(f"/v1/portal/relatorios/{liberado}/pdf", headers=_resp(app, usuario)),
        403,
        "sem_permissao",
    )


# ---- Atividades para casa ----


async def test_atividades_rascunho_publicacao_e_encerramento(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    usuario, _ = await nova_familia(engine_dono, crianca)
    portal = f"/v1/portal/criancas/{crianca}/atividades-casa"

    criada = await cliente.post(
        f"/v1/criancas/{crianca}/atividades-casa",
        json={"titulo": "Jogo de turnos", "instrucoes": "Jogar 10 minutos.", "status": "x"},
        headers=_ana(app),
    )
    verificar_problema(criada, 422, "validacao")  # status não entra na criação
    criada = await cliente.post(
        f"/v1/criancas/{crianca}/atividades-casa",
        json={
            "titulo": "Jogo de turnos",
            "instrucoes": "Jogar 10 minutos.",
            "frequencia_sugerida": "3 vezes por semana",
        },
        headers=_ana(app),
    )
    assert criada.status_code == 201, criada.text
    atividade = criada.json()
    assert atividade["status"] == "rascunho"
    assert atividade["profissional_nome"] == "Ana Souza"
    assert set(atividade) == CHAVES_ATIVIDADE
    assert (await cliente.get(portal, headers=_resp(app, usuario))).json()["dados"] == []

    publicada = await cliente.patch(
        f"/v1/atividades-casa/{atividade['id']}",
        json={"status": "publicada", "titulo": "Jogo de turnos em casa"},
        headers=_ana(app),
    )
    assert publicada.status_code == 200, publicada.text
    assert publicada.json()["publicada_em"] is not None
    dados = (await cliente.get(portal, headers=_resp(app, usuario))).json()["dados"]
    assert [a["titulo"] for a in dados] == ["Jogo de turnos em casa"]
    assert set(dados[0]) == CHAVES_ATIVIDADE
    inicio = await cliente.get(f"/v1/portal/criancas/{crianca}/inicio", headers=_resp(app, usuario))
    assert inicio.json()["novidades"]["atividades_novas"] == 1

    verificar_problema(
        await cliente.patch(
            f"/v1/atividades-casa/{atividade['id']}",
            json={"status": "rascunho"},
            headers=_ana(app),
        ),
        409,
        "transicao_invalida",
    )
    encerrada = await cliente.patch(
        f"/v1/atividades-casa/{atividade['id']}", json={"status": "encerrada"}, headers=_ana(app)
    )
    assert encerrada.json()["status"] == "encerrada"
    assert (await cliente.get(portal, headers=_resp(app, usuario))).json()["dados"] == []
    verificar_problema(
        await cliente.patch(
            f"/v1/atividades-casa/{atividade['id']}", json={"titulo": "Outro"}, headers=_ana(app)
        ),
        409,
        "atividade_encerrada",
    )
    equipe = await cliente.get(
        f"/v1/criancas/{crianca}/atividades-casa?status=encerrada", headers=_ana(app)
    )
    assert [a["id"] for a in equipe.json()["dados"]] == [atividade["id"]]
    acoes = [
        e["acao"]
        for e in await eventos(engine_dono, recurso_id=uuid.UUID(atividade["id"]))
        if e["resultado"] == "sucesso"
    ]
    assert acoes == ["atividade_casa.criar", "atividade_casa.atualizar", "atividade_casa.atualizar"]


async def test_atividade_regras_da_equipe_e_vinculos(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    corpo = {"titulo": "Atividade", "instrucoes": "Instruções."}
    fora = await cliente.post(
        f"/v1/criancas/{crianca}/atividades-casa",
        json=corpo,
        headers=token_seed(app, "alfa", "bruno", "profissional"),
    )
    verificar_problema(fora, 403, "fora_da_equipe")
    verificar_problema(
        await cliente.post(
            f"/v1/criancas/{crianca}/atividades-casa", json=corpo, headers=_gestor(app)
        ),
        403,
        "sem_permissao",
    )
    objetivo_alheio = id_seed("alfa", "objetivo", "v2", "pedir")  # objetivo do Lucas
    verificar_problema(
        await cliente.post(
            f"/v1/criancas/{crianca}/atividades-casa",
            json={**corpo, "objetivo_id": str(objetivo_alheio)},
            headers=_ana(app),
        ),
        422,
        "validacao",
    )
    verificar_problema(
        await cliente.post(
            f"/v1/criancas/{crianca}/atividades-casa",
            json={**corpo, "material_documento_id": str(uuid.uuid4())},
            headers=_ana(app),
        ),
        422,
        "validacao",
    )
    criada = (
        await cliente.post(f"/v1/criancas/{crianca}/atividades-casa", json=corpo, headers=_ana(app))
    ).json()
    verificar_problema(
        await cliente.patch(
            f"/v1/atividades-casa/{criada['id']}",
            json={"titulo": None},
            headers=_ana(app),
        ),
        422,
        "validacao",
    )
    verificar_problema(
        await cliente.patch(
            f"/v1/atividades-casa/{criada['id']}",
            json={"status": "encerrada"},
            headers=_ana(app),
        ),
        409,
        "transicao_invalida",
    )
    verificar_problema(
        await cliente.patch(
            f"/v1/atividades-casa/{criada['id']}",
            json={"titulo": "X Y"},
            headers=token_seed(app, "alfa", "bruno", "profissional"),
        ),
        403,
        "fora_da_equipe",
    )
    alterada = await cliente.patch(
        f"/v1/atividades-casa/{criada['id']}",
        json={"frequencia_sugerida": None, "objetivo_id": None},
        headers=_ana(app),
    )
    assert alterada.status_code == 200
    beta = id_seed("beta", "atividade_casa", "cartoes")
    verificar_problema(
        await cliente.patch(f"/v1/atividades-casa/{beta}", json={}, headers=_ana(app)),
        404,
        "nao_encontrado",
    )
    verificar_problema(
        await cliente.get(f"/v1/criancas/{DAVI}/atividades-casa", headers=_ana(app)),
        404,
        "nao_encontrado",
    )


# ---- Comunicados ----


async def _comunicado(
    cliente: httpx.AsyncClient, cabecalhos: dict[str, str], *criancas: uuid.UUID
) -> dict[str, Any]:
    corpo: dict[str, Any] = {"titulo": "Comunicado", "corpo": "Texto do comunicado."}
    if criancas:
        corpo |= {"alcance": "criancas_selecionadas", "crianca_ids": [str(c) for c in criancas]}
    else:
        corpo["alcance"] = "todos_responsaveis"
    resposta = await cliente.post("/v1/comunicados", json=corpo, headers=cabecalhos)
    assert resposta.status_code == 201, resposta.text
    dados: dict[str, Any] = resposta.json()
    return dados


async def test_comunicados_so_publicados_e_enderecados(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    minha, outra = await nova_crianca(engine_dono, ANA), await nova_crianca(engine_dono, ANA)
    usuario, _ = await nova_familia(engine_dono, minha)
    vizinho, _ = await nova_familia(engine_dono, outra)
    # Responsável sem usuário do portal não vira destinatário.
    sem_portal = await inserir(engine_dono, "responsaveis", clinica_id=A, nome="Sem Portal")
    await vincular(engine_dono, minha, sem_portal)
    cabecalhos = _resp(app, usuario)

    geral = await _comunicado(cliente, _gestor(app))
    so_outra = await _comunicado(cliente, _ana(app), outra)
    so_minha = await _comunicado(cliente, _ana(app), minha, minha)
    assert so_minha["crianca_ids"] == [str(minha)]
    assert geral["publicado_em"] is None
    assert geral["crianca_ids"] == []
    assert (await cliente.get("/v1/portal/comunicados", headers=cabecalhos)).json()["dados"] == []

    for c in (geral, so_outra, so_minha):
        publicado = await cliente.post(
            f"/v1/comunicados/{c['id']}/publicar",
            headers=_gestor(app) if c is geral else _ana(app),
        )
        assert publicado.status_code == 200, publicado.text
    publicado = await cliente.post(f"/v1/comunicados/{so_minha['id']}/publicar", headers=_ana(app))
    verificar_problema(publicado, 409, "comunicado_publicado")

    recebidos = (await cliente.get("/v1/portal/comunicados", headers=cabecalhos)).json()["dados"]
    por_id = {c["id"]: c for c in recebidos}
    assert set(por_id) == {geral["id"], so_minha["id"]}
    assert por_id[geral["id"]]["crianca_id"] is None
    assert por_id[so_minha["id"]]["crianca_id"] == str(minha)
    for item in recebidos:
        assert set(item) == {"id", "titulo", "corpo", "publicado_em", "crianca_id", "lido_em"}
    do_vizinho = (await cliente.get("/v1/portal/comunicados", headers=_resp(app, vizinho))).json()
    assert {c["id"] for c in do_vizinho["dados"]} == {geral["id"], so_outra["id"]}

    # Destinatários: só responsáveis com usuário do portal; e-mail enfileirado para cada um.
    lista = (await cliente.get("/v1/comunicados?limite=100", headers=_gestor(app))).json()
    meu = next(c for c in lista["dados"] if c["id"] == so_minha["id"])
    assert (meu["destinatarios"], meu["lidos"]) == (1, 0)
    assert meu["autor_nome"]
    jobs = await tarefas(engine_dono, TAREFA_EMAIL_COMUNICADO)
    async with engine_dono.connect() as conexao:
        destinatario = await conexao.scalar(
            text("SELECT id FROM neurothay.comunicado_destinatarios WHERE comunicado_id = :c"),
            {"c": uuid.UUID(so_minha["id"])},
        )
    assert {"destinatario_id": str(destinatario), "clinica_id": str(A)} in [j["args"] for j in jobs]
    enviador = EnviadorFalso()
    assert await servico.enviar_email_comunicado(
        app.state.engines, enviador, app.state.config, destinatario, A
    )
    [mensagem] = enviador.mensagens
    assert "Texto do comunicado" not in mensagem.texto  # só o aviso, sem o conteúdo
    assert enviador.link().endswith("/portal")

    inicio = await cliente.get(f"/v1/portal/criancas/{minha}/inicio", headers=cabecalhos)
    assert inicio.json()["novidades"]["comunicados_nao_lidos"] >= 2

    # Lido: idempotente (a primeira leitura fica) e só para quem recebeu.
    url_lido = f"/v1/portal/comunicados/{so_minha['id']}/lido"
    assert (await cliente.post(url_lido, headers=cabecalhos)).status_code == 204
    primeiro = (await cliente.get("/v1/portal/comunicados", headers=cabecalhos)).json()
    lido_em = next(c for c in primeiro["dados"] if c["id"] == so_minha["id"])["lido_em"]
    assert lido_em is not None
    assert (await cliente.post(url_lido, headers=cabecalhos)).status_code == 204
    segundo = (await cliente.get("/v1/portal/comunicados", headers=cabecalhos)).json()
    assert next(c for c in segundo["dados"] if c["id"] == so_minha["id"])["lido_em"] == lido_em
    verificar_problema(
        await cliente.post(f"/v1/portal/comunicados/{so_outra['id']}/lido", headers=cabecalhos),
        404,
        "nao_encontrado",
    )
    lista = (await cliente.get("/v1/comunicados?limite=100", headers=_gestor(app))).json()
    assert next(c for c in lista["dados"] if c["id"] == so_minha["id"])["lidos"] == 1
    # Já lido: o aviso não sai mais (tarefa repetida ou atrasada).
    assert not await servico.enviar_email_comunicado(
        app.state.engines, EnviadorFalso(), app.state.config, destinatario, A
    )

    # Rascunho nunca chega ao portal.
    rascunho = await _comunicado(cliente, _ana(app), minha)
    verificar_problema(
        await cliente.post(f"/v1/portal/comunicados/{rascunho['id']}/lido", headers=cabecalhos),
        404,
        "nao_encontrado",
    )


async def test_comunicados_regras_de_perfil(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    da_ana = await nova_crianca(engine_dono, ANA)
    do_bruno = await nova_crianca(engine_dono, BRUNO)
    corpo = {"titulo": "Aviso", "corpo": "Texto do aviso."}

    todos = await cliente.post(
        "/v1/comunicados", json={**corpo, "alcance": "todos_responsaveis"}, headers=_ana(app)
    )
    verificar_problema(todos, 403, "sem_permissao")
    fora = await cliente.post(
        "/v1/comunicados",
        json={**corpo, "alcance": "criancas_selecionadas", "crianca_ids": [str(do_bruno)]},
        headers=_ana(app),
    )
    verificar_problema(fora, 403, "fora_da_equipe")
    [negado] = await eventos(engine_dono, request_id=uuid.UUID(fora.headers["x-request-id"]))
    assert negado["crianca_id"] == do_bruno
    for invalido in (
        {**corpo, "alcance": "criancas_selecionadas"},
        {**corpo, "alcance": "criancas_selecionadas", "crianca_ids": [str(uuid.uuid4())]},
        {**corpo, "alcance": "criancas_selecionadas", "crianca_ids": [str(DAVI)]},
        {**corpo, "alcance": "todos_responsaveis", "crianca_ids": [str(da_ana)]},
    ):
        resposta = await cliente.post(
            "/v1/comunicados",
            json=invalido,
            headers=token_seed(app, "alfa", "lia", "recepcao"),
        )
        verificar_problema(resposta, 422, "validacao")

    # Recepção escolhe qualquer criança; o profissional não publica o que não escreveu.
    da_recepcao = await _comunicado(cliente, token_seed(app, "alfa", "lia", "recepcao"), do_bruno)
    verificar_problema(
        await cliente.post(f"/v1/comunicados/{da_recepcao['id']}/publicar", headers=_ana(app)),
        403,
        "sem_permissao",
    )
    da_ana_c = await _comunicado(cliente, _ana(app), da_ana)
    lista_ana = (await cliente.get("/v1/comunicados?limite=100", headers=_ana(app))).json()
    ids_ana = {c["id"] for c in lista_ana["dados"]}
    assert da_ana_c["id"] in ids_ana
    assert da_recepcao["id"] not in ids_ana
    # Saiu da equipe depois de escrever: não publica mais.
    await _sql(
        engine_dono,
        "UPDATE equipe_crianca SET fim = inicio WHERE crianca_id = :c",
        c=da_ana,
    )
    verificar_problema(
        await cliente.post(f"/v1/comunicados/{da_ana_c['id']}/publicar", headers=_ana(app)),
        403,
        "fora_da_equipe",
    )
    verificar_problema(
        await cliente.post(f"/v1/comunicados/{uuid.uuid4()}/publicar", headers=_gestor(app)),
        404,
        "nao_encontrado",
    )
    beta = id_seed("beta", "comunicado", "recesso")
    verificar_problema(
        await cliente.post(f"/v1/comunicados/{beta}/publicar", headers=_gestor(app)),
        404,
        "nao_encontrado",
    )
    assert beta not in {
        c["id"]
        for c in (await cliente.get("/v1/comunicados?limite=100", headers=_gestor(app))).json()[
            "dados"
        ]
    }


async def test_paginacao_de_comunicados(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    usuario, _ = await nova_familia(engine_dono, crianca)
    criados = []
    for _ in range(3):
        c = await _comunicado(cliente, _ana(app), crianca)
        await cliente.post(f"/v1/comunicados/{c['id']}/publicar", headers=_ana(app))
        criados.append(c["id"])
    vistos: list[str] = []
    for url, cabecalhos in (
        ("/v1/portal/comunicados", _resp(app, usuario)),
        ("/v1/comunicados", _ana(app)),
    ):
        vistos = []
        cursor = None
        while True:
            parametros = {"limite": 2} | ({"cursor": cursor} if cursor else {})
            pagina = (await cliente.get(url, params=parametros, headers=cabecalhos)).json()
            vistos += [c["id"] for c in pagina["dados"]]
            cursor = pagina["paginacao"]["proximo_cursor"]
            if cursor is None:
                break
        assert set(criados) <= set(vistos)
        assert len(vistos) == len(set(vistos))


# ---- Observações dos responsáveis ----


async def test_observacoes_do_responsavel(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    mae, mae_id = await nova_familia(engine_dono, crianca)
    pai, _ = await nova_familia(engine_dono, crianca, parentesco="pai")
    url = f"/v1/portal/criancas/{crianca}/observacoes"

    futura = await cliente.post(
        url,
        json={"texto": "Amanhã", "data_referencia": str(hoje_na_clinica() + timedelta(days=1))},
        headers=_resp(app, mae),
    )
    verificar_problema(futura, 422, "validacao")
    criada = await cliente.post(
        url, json={"texto": "Dormiu melhor esta semana."}, headers=_resp(app, mae)
    )
    assert criada.status_code == 201, criada.text
    observacao = criada.json()
    assert observacao["autor"] == {
        "nome": "Família Teste",
        "tipo": "responsavel",
        "profissao": None,
        "profissional_id": None,
    }
    assert observacao["data_referencia"] == hoje_na_clinica().isoformat()
    [evento] = await eventos(
        engine_dono,
        request_id=uuid.UUID(criada.headers["x-request-id"]),
        acao="portal.observacao.criar",
    )
    assert evento["recurso_id"] == uuid.UUID(observacao["id"])
    async with engine_dono.connect() as conexao:
        cifrado = await conexao.scalar(
            text("SELECT texto_cifrado FROM neurothay.observacoes_responsaveis WHERE id = :id"),
            {"id": uuid.UUID(observacao["id"])},
        )
    assert b"Dormiu" not in bytes(cifrado)

    assert [o["id"] for o in (await cliente.get(url, headers=_resp(app, mae))).json()["dados"]] == [
        observacao["id"]
    ]
    assert (await cliente.get(url, headers=_resp(app, pai))).json()["dados"] == []
    equipe_url = f"/v1/criancas/{crianca}/observacoes-responsaveis"
    equipe = await cliente.get(equipe_url, headers=_ana(app))
    assert [o["texto"] for o in equipe.json()["dados"]] == ["Dormiu melhor esta semana."]
    [lido] = await eventos(
        engine_dono,
        request_id=uuid.UUID(equipe.headers["x-request-id"]),
        acao="observacao_responsavel.listar",
    )
    assert lido["crianca_id"] == crianca
    filtrada = await cliente.get(
        f"{equipe_url}?de=2000-01-01&ate={hoje_na_clinica() - timedelta(days=1)}", headers=_ana(app)
    )
    assert filtrada.json()["dados"] == []
    verificar_problema(
        await cliente.get(equipe_url, headers=token_seed(app, "alfa", "bruno", "profissional")),
        403,
        "fora_da_equipe",
    )
    verificar_problema(await cliente.get(equipe_url, headers=_gestor(app)), 403, "sem_permissao")

    retirar = f"/v1/portal/observacoes/{observacao['id']}"
    verificar_problema(await cliente.delete(retirar, headers=_resp(app, pai)), 403, "sem_permissao")
    assert (await cliente.delete(retirar, headers=_resp(app, mae))).status_code == 204
    verificar_problema(
        await cliente.delete(retirar, headers=_resp(app, mae)), 404, "nao_encontrado"
    )
    assert (await cliente.get(url, headers=_resp(app, mae))).json()["dados"] == []
    assert (await cliente.get(equipe_url, headers=_ana(app))).json()["dados"] == []
    async with engine_dono.connect() as conexao:
        retida = await conexao.scalar(
            text(
                "SELECT removida_em IS NOT NULL FROM neurothay.observacoes_responsaveis"
                " WHERE id = :id AND responsavel_id = :r"
            ),
            {"id": uuid.UUID(observacao["id"]), "r": mae_id},
        )
    assert retida is True

    # Observação de outra clínica: 404.
    beta = id_seed("beta", "observacao_responsavel", "1")
    verificar_problema(
        await cliente.delete(f"/v1/portal/observacoes/{beta}", headers=_resp(app, mae)),
        404,
        "nao_encontrado",
    )


async def test_paginacao_de_observacoes(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    usuario, _ = await nova_familia(engine_dono, crianca)
    url = f"/v1/portal/criancas/{crianca}/observacoes"
    for n in range(3):
        await cliente.post(url, json={"texto": f"Observação {n}"}, headers=_resp(app, usuario))
    primeira = (await cliente.get(url, params={"limite": 2}, headers=_resp(app, usuario))).json()
    assert len(primeira["dados"]) == 2
    segunda = (
        await cliente.get(
            url,
            params={"limite": 2, "cursor": primeira["paginacao"]["proximo_cursor"]},
            headers=_resp(app, usuario),
        )
    ).json()
    assert [o["texto"] for o in segunda["dados"]] == ["Observação 0"]
    assert segunda["paginacao"]["proximo_cursor"] is None


# ---- Campos internos nunca chegam ao portal ----


async def test_payloads_do_portal_sem_campos_internos(api: AppECliente) -> None:
    app, cliente = api
    mariana = token_seed(app, "alfa", "mariana", "responsavel")
    proibidas = {
        "justificativa",
        "falta_justificada",
        "sala_id",
        "observacoes",
        "texto_cifrado",
        "conteudo",
        "conteudo_cifrado",
        "cpf",
        "cpf_final",
        "data_nascimento",
        "diagnosticos",
        "status_alterado_por_usuario_id",
        "criado_por_usuario_id",
        "documento_id",
        "chave_objeto",
    }

    def chaves(valor: Any) -> set[str]:
        if isinstance(valor, dict):
            return set(valor) | set().union(*(chaves(v) for v in valor.values()))
        if isinstance(valor, list):
            return set().union(*(chaves(v) for v in valor)) if valor else set()
        return set()

    respostas = [
        await cliente.get("/v1/portal/criancas", headers=mariana),
        await cliente.get("/v1/portal/comunicados", headers=mariana),
    ]
    for rota in ROTAS_DA_CRIANCA:
        respostas.append(await cliente.get(f"/v1/portal/criancas/{LUCAS}/{rota}", headers=mariana))
    for resposta in respostas:
        assert resposta.status_code == 200, (resposta.url, resposta.text)
        assert not chaves(resposta.json()) & proibidas, resposta.url
    # A atividade em rascunho dos seeds não aparece.
    atividades = respostas[2 + ROTAS_DA_CRIANCA.index("atividades-casa")].json()["dados"]
    assert {a["status"] for a in atividades} == {"publicada"}
    assert "Rotina visual do banho" not in {a["titulo"] for a in atividades}
