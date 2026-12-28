import json

import pytest

from neurothay.config import Config
from tests.apoio import FabricaCliente


def test_config_le_variaveis_neurothay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEUROTHAY_BANCO_URL", "postgresql+psycopg://u:p@banco:5432/n")
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", "producao")
    monkeypatch.setenv(
        "NEUROTHAY_CORS_ORIGENS", "https://app.neurothay.example, http://localhost:3000"
    )

    config = Config()

    assert config.ambiente == "producao"
    assert config.cors_origens == ("https://app.neurothay.example", "http://localhost:3000")
    assert config.documentacao_publica is False
    # A senha do banco não aparece na representação da configuração.
    assert "p@banco" not in repr(config)


@pytest.mark.anyio
async def test_logs_em_json_sem_query_string_nem_corpo(
    criar_cliente: FabricaCliente, capsys: pytest.CaptureFixture[str]
) -> None:
    async with criar_cliente() as (_app, cliente):
        resposta = await cliente.post(
            "/v1/saude?busca=Criança Fictícia", json={"nome": "Responsável Fictício"}
        )

    linhas = [json.loads(linha) for linha in capsys.readouterr().out.splitlines() if linha]
    acesso = [linha for linha in linhas if linha["event"] == "requisicao"]
    assert acesso == [
        {
            "event": "requisicao",
            "level": "info",
            "logger": "neurothay.requisicao",
            "timestamp": acesso[0]["timestamp"],
            "request_id": resposta.headers["x-request-id"],
            "metodo": "POST",
            "rota": "/v1/saude",
            "status": 405,
            "duracao_ms": acesso[0]["duracao_ms"],
        }
    ]
    saida = json.dumps(linhas, ensure_ascii=False)
    assert "Fictícia" not in saida
    assert "Fictício" not in saida
