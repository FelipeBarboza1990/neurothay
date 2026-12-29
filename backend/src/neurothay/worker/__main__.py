"""Executa o worker: ``python -m neurothay.worker`` (mesma imagem da API, outro comando).

A fila é lida com o login da API (membro de ``neurothay_app``); cada tarefa usa o papel do
banco de que precisa (``neurothay_app`` para convites, ``neurothay_auth`` para a senha).
Tarefas concluídas com sucesso são apagadas da fila (``delete_jobs="successful"``).

``python -m neurothay.worker --saude`` é o healthcheck do contêiner: sai com 0 se o login do
worker alcança a tabela de tarefas da fila, e com 1 caso contrário.
"""

import asyncio
import os
import sys

import psycopg

from neurothay.config import Config
from neurothay.nucleo.armazenamento import criar_armazenamento
from neurothay.nucleo.banco import criar_engines
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.email import criar_enviador
from neurothay.nucleo.fila import (
    FILA_AGENDA,
    FILA_EMAILS,
    FILA_RELATORIOS,
    conninfo,
    criar_app_fila,
)
from neurothay.nucleo.logs import configurar_logs
from neurothay.worker.tarefas import CHAVE_RECURSOS, Recursos, registrar_tarefas


def verificar_saude(url_banco: str, *, timeout_segundos: int = 3) -> bool:
    """O login do worker conecta e lê a fila? (banco no ar, schema e privilégios corretos)."""
    try:
        with psycopg.connect(conninfo(url_banco), connect_timeout=timeout_segundos) as conexao:
            conexao.execute("SELECT 1 FROM procrastinate.procrastinate_jobs LIMIT 1")
    except psycopg.Error:
        return False
    return True


async def _executar(config: Config) -> None:
    engines = criar_engines(config, aplicacao="neurothay-worker")
    app = criar_app_fila(config.banco_url.get_secret_value())
    registrar_tarefas(app)
    recursos = Recursos(
        config=config,
        engines=engines,
        enviador=criar_enviador(config),
        # O worker só grava arquivos; quem assina as URLs de download é a API.
        armazenamento=criar_armazenamento(config, chave_hmac=os.urandom(32)),
        cifra=CifraCampos.da_config(config),
    )
    try:
        async with app.open_async():
            await app.run_worker_async(
                queues=[FILA_EMAILS, FILA_AGENDA, FILA_RELATORIOS],
                name="neurothay-worker",
                delete_jobs="successful",
                additional_context={CHAVE_RECURSOS: recursos},
            )
    finally:
        await engines.dispose()


def main(argumentos: list[str] | None = None) -> int:
    config = Config()
    if (argumentos if argumentos is not None else sys.argv[1:]) == ["--saude"]:
        return 0 if verificar_saude(config.banco_url.get_secret_value()) else 1
    configurar_logs(config.nivel_log)  # pragma: no cover - processo de longa duração
    # O psycopg assíncrono não funciona no ProactorEventLoop, padrão do asyncio no Windows.
    fabrica = asyncio.SelectorEventLoop if sys.platform == "win32" else None  # pragma: no cover
    asyncio.run(_executar(config), loop_factory=fabrica)  # pragma: no cover
    return 0  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
