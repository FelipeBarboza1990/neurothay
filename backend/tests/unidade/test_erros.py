import httpx
import pytest
from pydantic import BaseModel

from tests.apoio import FabricaCliente, verificar_problema

pytestmark = pytest.mark.anyio


class _Item(BaseModel):
    quantidade: int


async def test_rota_inexistente_vira_404_problem_json(cliente: httpx.AsyncClient) -> None:
    resposta = await cliente.get("/v1/nao-existe")

    corpo = verificar_problema(resposta, 404, "nao_encontrado")
    assert corpo["title"] == "Recurso não encontrado"
    assert corpo["detail"] == "O recurso solicitado não existe."
    assert "erros" not in corpo


async def test_metodo_nao_permitido_vira_405_com_allow(cliente: httpx.AsyncClient) -> None:
    resposta = await cliente.delete("/v1/saude")

    verificar_problema(resposta, 405, "metodo_nao_permitido")
    assert resposta.headers["allow"] == "GET, HEAD"


async def test_validacao_vira_422_campo_a_campo_sem_ecoar_o_valor(
    criar_cliente: FabricaCliente,
) -> None:
    async with criar_cliente() as (app, cliente):

        @app.post("/v1/teste/itens/{numero}")
        async def criar_itens(numero: int, itens: list[_Item]) -> None:
            raise AssertionError  # pragma: no cover - a validação falha antes

        resposta = await cliente.post(
            "/v1/teste/itens/abc", json=[{"quantidade": 1}, {"quantidade": "Criança Fictícia"}]
        )

    corpo = verificar_problema(resposta, 422, "validacao")
    assert corpo["title"] == "Dados inválidos"
    assert corpo["detail"] == "2 campos com problema"
    assert {erro["campo"] for erro in corpo["erros"]} == {"numero", "[1].quantidade"}
    assert all(erro["mensagem"] for erro in corpo["erros"])
    assert "Criança Fictícia" not in resposta.text


async def test_excecao_nao_tratada_vira_500_sem_detalhes_internos(
    criar_cliente: FabricaCliente,
) -> None:
    async with criar_cliente() as (app, cliente):

        @app.get("/v1/teste/falha")
        async def falhar() -> None:
            raise RuntimeError("segredo interno: SELECT * FROM criancas")

        resposta = await cliente.get("/v1/teste/falha")

    corpo = verificar_problema(resposta, 500, "erro_interno")
    assert "segredo interno" not in resposta.text
    assert "RuntimeError" not in resposta.text
    assert corpo["detail"] == "Ocorreu um erro inesperado. Informe o request_id ao suporte."
    # A resposta de erro também passa pelos cabeçalhos de segurança.
    assert resposta.headers["x-content-type-options"] == "nosniff"
