"""Fila de tarefas do worker (Procrastinate 3.12.0) no schema ``procrastinate``.

Decisão (etapa 3): o schema do Procrastinate entra por esta migração Alembic, e não por
``procrastinate schema --apply``, para que um único comando (``alembic upgrade head``) monte
o banco inteiro, com dono (``neurothay_owner``) e privilégios explícitos. O SQL é a cópia
congelada do ``schema.sql`` da versão travada no ``uv.lock``; atualizar o Procrastinate exige
uma migração nova com os arquivos de ``procrastinate/sql/migrations/`` da versão nova.

O schema fica separado de ``neurothay``: ``alembic check`` e a consulta de RLS da seção 6.13
olham só ``neurothay``. As conexões da API e do worker alcançam as funções da fila pelo
``search_path`` (``nucleo/banco.py`` e ``nucleo/fila.py``).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-28
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import psycopg
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PASTA_SQL = Path(__file__).resolve().parents[1] / "sql" / "0002"


def _executar(parte: str) -> None:
    conexao = cast("psycopg.Connection[Any]", op.get_bind().connection.driver_connection)
    conexao.execute((PASTA_SQL / f"{parte}.sql").read_text(encoding="utf-8"))


def upgrade() -> None:
    op.execute("CREATE SCHEMA procrastinate AUTHORIZATION neurothay_owner")
    op.execute("SET LOCAL ROLE neurothay_owner")
    op.execute("SET LOCAL search_path = procrastinate")
    _executar("01_procrastinate")
    _executar("02_privilegios")
    op.execute("RESET ROLE")
    op.execute("RESET search_path")


def downgrade() -> None:
    op.execute("DROP SCHEMA procrastinate CASCADE")
