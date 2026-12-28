"""Healthcheck do worker (``python -m neurothay.worker --saude``), usado pelo Docker Compose."""

import pytest

from neurothay.worker.__main__ import main, verificar_saude
from tests.banco import Bancos

FORA_DO_AR = "postgresql+psycopg://ninguem@127.0.0.1:1/inexistente"


def test_saude_ok_com_o_login_do_worker(bancos: Bancos) -> None:
    assert verificar_saude(bancos.app)


def test_saude_falha_com_banco_fora_do_ar() -> None:
    assert not verificar_saude(FORA_DO_AR, timeout_segundos=1)


def test_main_saude_devolve_codigo_de_saida(
    bancos: Bancos, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_AUTH", bancos.auth)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_PLATAFORMA", bancos.plataforma)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL", bancos.app)
    assert main(["--saude"]) == 0
    monkeypatch.setenv("NEUROTHAY_BANCO_URL", FORA_DO_AR)
    assert main(["--saude"]) == 1
