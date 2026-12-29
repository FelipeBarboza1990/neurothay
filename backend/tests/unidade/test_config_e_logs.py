import json

import pytest
from pydantic import ValidationError

from neurothay.config import Config
from neurothay.nucleo.seguranca import gerar_chave_pem
from tests.apoio import FabricaCliente

URL = "postgresql+psycopg://u:p@banco:5432/n"


def _ambiente_minimo(monkeypatch: pytest.MonkeyPatch, ambiente: str) -> None:
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", ambiente)
    for variavel in ("BANCO_URL", "BANCO_URL_AUTH", "BANCO_URL_PLATAFORMA"):
        monkeypatch.setenv(f"NEUROTHAY_{variavel}", URL)


def test_config_le_variaveis_neurothay(monkeypatch: pytest.MonkeyPatch) -> None:
    _ambiente_minimo(monkeypatch, "producao")
    monkeypatch.setenv(
        "NEUROTHAY_CORS_ORIGENS", "https://app.neurothay.example, http://localhost:3000"
    )
    monkeypatch.setenv("NEUROTHAY_JWT_CHAVE_PRIVADA", gerar_chave_pem())
    monkeypatch.setenv("NEUROTHAY_CHAVE_TOTP", "A" * 43 + "=")
    monkeypatch.setenv("NEUROTHAY_CHAVE_CAMPOS", "B" * 43 + "=")
    monkeypatch.setenv("NEUROTHAY_REDIS_URL", "redis://redis:6379/0")
    monkeypatch.setenv("NEUROTHAY_SMTP_STARTTLS", "true")
    monkeypatch.setenv("NEUROTHAY_ARMAZENAMENTO", "s3")
    monkeypatch.setenv("NEUROTHAY_S3_BUCKET", "neurothay-documentos")

    config = Config()

    assert config.ambiente == "producao"
    assert config.cors_origens == ("https://app.neurothay.example", "http://localhost:3000")
    assert config.documentacao_publica is False
    assert config.cookie_seguro is True
    assert config.s3_bucket == "neurothay-documentos"
    # A senha do banco e as chaves não aparecem na representação da configuração.
    assert "p@banco" not in repr(config)
    assert "PRIVATE KEY" not in repr(config)


def test_producao_exige_chaves_redis_e_tls(monkeypatch: pytest.MonkeyPatch) -> None:
    _ambiente_minimo(monkeypatch, "producao")

    with pytest.raises(ValidationError) as erro:
        Config()

    mensagem = str(erro.value)
    for variavel in ("JWT_CHAVE_PRIVADA", "CHAVE_TOTP", "CHAVE_CAMPOS", "REDIS_URL"):
        assert f"NEUROTHAY_{variavel}" in mensagem


def test_email_no_log_so_em_desenvolvimento(monkeypatch: pytest.MonkeyPatch) -> None:
    _ambiente_minimo(monkeypatch, "homologacao")
    monkeypatch.setenv("NEUROTHAY_JWT_CHAVE_PRIVADA", gerar_chave_pem())
    monkeypatch.setenv("NEUROTHAY_CHAVE_TOTP", "A" * 43 + "=")
    monkeypatch.setenv("NEUROTHAY_CHAVE_CAMPOS", "B" * 43 + "=")
    monkeypatch.setenv("NEUROTHAY_REDIS_URL", "redis://redis:6379/0")
    monkeypatch.setenv("NEUROTHAY_SMTP_STARTTLS", "true")
    monkeypatch.setenv("NEUROTHAY_EMAIL_MODO", "log")

    with pytest.raises(ValidationError, match="EMAIL_MODO"):
        Config()

    _ambiente_minimo(monkeypatch, "local")
    assert Config().cookie_seguro is False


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
