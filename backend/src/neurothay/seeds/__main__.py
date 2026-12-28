"""Carrega os dados fictícios: ``uv run python -m neurothay.seeds``.

Precisa de duas URLs:

* ``NEUROTHAY_BANCO_URL``: o login da API (membro de ``neurothay_app``), por onde passam
  todos os dados de clínica, sob RLS;
* ``NEUROTHAY_BANCO_URL_MIGRACOES``: um login que possa assumir ``neurothay_plataforma`` e
  ``neurothay_auth`` (em desenvolvimento, o mesmo das migrações), para clínicas e usuários.

Recusa rodar com ``NEUROTHAY_AMBIENTE=producao``.
"""

import asyncio
import os
import sys

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from neurothay.config import Config
from neurothay.nucleo.banco import criar_engine
from neurothay.seeds.carga import CLINICAS, carregar, contar, id_seed


async def _executar(config: Config, url_admin: str) -> None:
    engine_app = criar_engine(config)
    engine_admin = create_async_engine(url_admin, poolclass=pool.NullPool)
    try:
        gravadas = await carregar(engine_app, engine_admin)
        for c in CLINICAS:
            situacao = "carregada" if gravadas[c.nome] else "já existia (pulada)"
            sys.stdout.write(f"{c.nome}: {situacao}\n")
            contagem = await contar(engine_app, id_seed(c.chave, "clinica"))
            for tabela, linhas in sorted(contagem.items()):
                sys.stdout.write(f"  {tabela:<28} {linhas:>4}\n")
    finally:
        await engine_app.dispose()
        await engine_admin.dispose()


def main() -> int:
    config = Config()
    if config.ambiente == "producao":
        sys.stderr.write("Seeds fictícios não rodam em produção.\n")
        return 2
    url_admin = os.environ.get("NEUROTHAY_BANCO_URL_MIGRACOES")
    if not url_admin:
        sys.stderr.write("Defina NEUROTHAY_BANCO_URL_MIGRACOES.\n")
        return 2
    # O psycopg assíncrono não funciona no ProactorEventLoop, padrão do asyncio no Windows.
    fabrica = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(_executar(config, url_admin), loop_factory=fabrica)
    return 0


if __name__ == "__main__":
    sys.exit(main())
