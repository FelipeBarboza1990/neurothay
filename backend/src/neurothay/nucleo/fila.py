"""Fila de tarefas no PostgreSQL com Procrastinate (``docs/05_arquitetura.md``, seção 5.9).

A tarefa entra na fila **na mesma transação** da mudança de dados: :func:`enfileirar` usa a
conexão da sessão SQLAlchemy aberta (``procrastinate_defer_jobs_v2`` no schema
``procrastinate``, alcançado pelo ``search_path`` definido em ``nucleo/banco.py``). Se a
transação for desfeita, nenhuma tarefa fantasma fica na fila.

Argumentos só com identificadores (UUID em texto), nunca conteúdo: ficam em tabela e logs.
"""

import uuid
from typing import Any, Final

import procrastinate
from sqlalchemy.ext.asyncio import AsyncSession

FILA_EMAILS: Final = "emails"
FILA_AGENDA: Final = "agenda"
FILA_RELATORIOS: Final = "relatorios"
SCHEMA_FILA: Final = "procrastinate"


def conninfo(url_sqlalchemy: str) -> str:
    """URL do SQLAlchemy (``postgresql+psycopg://``) no formato do psycopg."""
    return url_sqlalchemy.replace("postgresql+psycopg://", "postgresql://", 1)


def criar_app_fila(url_sqlalchemy: str | None = None) -> procrastinate.App:
    """App do Procrastinate. Sem URL (API), serve só para enfileirar em conexões existentes."""
    argumentos: dict[str, Any] = {}
    if url_sqlalchemy is not None:
        argumentos = {
            "conninfo": conninfo(url_sqlalchemy),
            "kwargs": {"options": f"-c search_path={SCHEMA_FILA}"},
        }
    return procrastinate.App(connector=procrastinate.PsycopgConnector(**argumentos))


# A API só enfileira (nunca abre o pool do conector); o worker cria o próprio app com URL.
_APP_ENFILEIRAR: Final = criar_app_fila()


async def enfileirar(
    sessao: AsyncSession, tarefa: str, *, fila: str = FILA_EMAILS, **argumentos: uuid.UUID
) -> None:
    """Enfileira ``tarefa`` na transação de ``sessao``."""
    conexao = await sessao.connection()
    bruta = await conexao.get_raw_connection()
    await _APP_ENFILEIRAR.configure_task(
        name=tarefa, queue=fila, connection=bruta.driver_connection
    ).defer_async(**{chave: str(valor) for chave, valor in argumentos.items()})
