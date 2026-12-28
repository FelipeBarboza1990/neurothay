import httpx
import pytest

from tests.apoio import verificar_problema

pytestmark = pytest.mark.anyio


async def test_vivo_responde_sem_tocar_no_banco(cliente: httpx.AsyncClient) -> None:
    # A configuração padrão dos testes aponta para um banco inacessível.
    resposta = await cliente.get("/v1/saude")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"status": "ok", "versao": "0.1.0"}


async def test_pronto_responde_503_problem_json_sem_banco(cliente: httpx.AsyncClient) -> None:
    resposta = await cliente.get("/v1/saude/pronto")

    corpo = verificar_problema(resposta, 503, "servico_indisponivel")
    assert corpo["detail"] == "O banco de dados não respondeu."
    # Nenhum detalhe interno do driver (host, porta, usuário) vaza na resposta.
    assert "127.0.0.1" not in resposta.text
    assert "neurothay:" not in resposta.text
