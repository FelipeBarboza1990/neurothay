"""Proteções da linha de comando dos seeds (sem banco)."""

import pytest

from neurothay.seeds.__main__ import main
from tests.apoio import URL_BANCO_INACESSIVEL


def test_recusa_producao(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for variavel in ("BANCO_URL", "BANCO_URL_AUTH", "BANCO_URL_PLATAFORMA"):
        monkeypatch.setenv(f"NEUROTHAY_{variavel}", URL_BANCO_INACESSIVEL)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_MIGRACOES", URL_BANCO_INACESSIVEL)
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", "producao")

    assert main() == 2
    assert "produção" in capsys.readouterr().err


def test_exige_url_administrativa(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for variavel in ("BANCO_URL", "BANCO_URL_AUTH", "BANCO_URL_PLATAFORMA"):
        monkeypatch.setenv(f"NEUROTHAY_{variavel}", URL_BANCO_INACESSIVEL)
    monkeypatch.delenv("NEUROTHAY_BANCO_URL_MIGRACOES", raising=False)
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", "local")

    assert main() == 2
    assert "NEUROTHAY_BANCO_URL_MIGRACOES" in capsys.readouterr().err
