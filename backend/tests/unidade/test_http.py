"""Cabeçalhos de segurança, request_id, CORS e documentação por ambiente."""

import uuid

import httpx
import pytest

from tests.apoio import ORIGEM_FRONTEND, FabricaCliente, segredos_producao, verificar_problema

pytestmark = pytest.mark.anyio


async def test_cabecalhos_de_seguranca_presentes(cliente: httpx.AsyncClient) -> None:
    resposta = await cliente.get("/v1/saude")

    cabecalhos = resposta.headers
    assert cabecalhos["x-content-type-options"] == "nosniff"
    assert cabecalhos["x-frame-options"] == "DENY"
    assert cabecalhos["referrer-policy"] == "no-referrer"
    assert cabecalhos["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in cabecalhos["content-security-policy"]
    assert cabecalhos["cross-origin-opener-policy"] == "same-origin"
    # HSTS só faz sentido atrás de HTTPS (homologação e produção).
    assert "strict-transport-security" not in cabecalhos


async def test_cada_resposta_tem_request_id_proprio(cliente: httpx.AsyncClient) -> None:
    primeira = await cliente.get("/v1/saude")
    segunda = await cliente.get("/v1/saude")

    ids = {primeira.headers["x-request-id"], segunda.headers["x-request-id"]}
    assert len(ids) == 2
    assert all(uuid.UUID(valor).version == 4 for valor in ids)


async def test_cors_aceita_a_origem_do_frontend(cliente: httpx.AsyncClient) -> None:
    resposta = await cliente.options(
        "/v1/saude",
        headers={
            "Origin": ORIGEM_FRONTEND,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization",
        },
    )

    assert resposta.status_code == 200
    assert resposta.headers["access-control-allow-origin"] == ORIGEM_FRONTEND
    assert resposta.headers["access-control-allow-credentials"] == "true"

    simples = await cliente.get("/v1/saude", headers={"Origin": ORIGEM_FRONTEND})
    assert simples.headers["access-control-allow-origin"] == ORIGEM_FRONTEND
    assert "x-request-id" in simples.headers["access-control-expose-headers"].lower()


async def test_cors_recusa_outra_origem(cliente: httpx.AsyncClient) -> None:
    origem_estranha = "https://site-malicioso.example"
    preflight = await cliente.options(
        "/v1/saude",
        headers={"Origin": origem_estranha, "Access-Control-Request-Method": "GET"},
    )
    simples = await cliente.get("/v1/saude", headers={"Origin": origem_estranha})

    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    assert "access-control-allow-origin" not in simples.headers


async def test_documentacao_disponivel_fora_de_producao(cliente: httpx.AsyncClient) -> None:
    openapi = await cliente.get("/v1/openapi.json")
    docs = await cliente.get("/v1/docs")

    assert openapi.status_code == 200
    esquema = openapi.json()
    assert {"/v1/saude", "/v1/saude/pronto"} <= esquema["paths"].keys()
    indisponivel = esquema["paths"]["/v1/saude/pronto"]["get"]["responses"]["503"]
    assert indisponivel["content"] == {
        "application/problem+json": {"schema": {"$ref": "#/components/schemas/Problema"}}
    }
    problema = esquema["components"]["schemas"]["Problema"]
    assert set(problema["required"]) >= {"type", "title", "status", "detail", "instance"}
    assert "ErroCampo" in esquema["components"]["schemas"]
    assert docs.status_code == 200
    # A Swagger UI carrega scripts externos: não recebe a CSP restrita da API.
    assert "content-security-policy" not in docs.headers


async def test_producao_esconde_documentacao_e_liga_hsts(criar_cliente: FabricaCliente) -> None:
    async with criar_cliente(ambiente="producao", **segredos_producao()) as (_app, cliente):
        openapi = await cliente.get("/v1/openapi.json")
        docs = await cliente.get("/v1/docs")
        saude = await cliente.get("/v1/saude")

    verificar_problema(openapi, 404, "nao_encontrado")
    verificar_problema(docs, 404, "nao_encontrado")
    assert "content-security-policy" in docs.headers
    assert saude.headers["strict-transport-security"].startswith("max-age=")
