"""Executa o worker: ``python -m neurothay.worker`` (mesma imagem da API, outro comando).

A fila é lida com o login da API (membro de ``neurothay_app``); cada tarefa usa o papel do
banco de que precisa (``neurothay_app`` para convites, ``neurothay_auth`` para a senha).
Tarefas concluídas com sucesso são apagadas da fila (``delete_jobs="successful"``).
"""

import asyncio
import sys

from neurothay.config import Config
from neurothay.nucleo.banco import criar_engines
from neurothay.nucleo.email import criar_enviador
from neurothay.nucleo.fila import FILA_EMAILS, criar_app_fila
from neurothay.nucleo.logs import configurar_logs
from neurothay.worker.tarefas import CHAVE_RECURSOS, Recursos, registrar_tarefas


async def _executar(config: Config) -> None:
    engines = criar_engines(config, aplicacao="neurothay-worker")
    app = criar_app_fila(config.banco_url.get_secret_value())
    registrar_tarefas(app)
    recursos = Recursos(config=config, engines=engines, enviador=criar_enviador(config))
    try:
        async with app.open_async():
            await app.run_worker_async(
                queues=[FILA_EMAILS],
                name="neurothay-worker",
                delete_jobs="successful",
                additional_context={CHAVE_RECURSOS: recursos},
            )
    finally:
        await engines.dispose()


def main() -> int:  # pragma: no cover - processo de longa duração (Compose e CI)
    config = Config()
    configurar_logs(config.nivel_log)
    # O psycopg assíncrono não funciona no ProactorEventLoop, padrão do asyncio no Windows.
    fabrica = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(_executar(config), loop_factory=fabrica)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
