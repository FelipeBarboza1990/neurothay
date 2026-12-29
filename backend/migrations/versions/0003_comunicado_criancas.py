"""Crianças escolhidas em comunicados de alcance ``criancas_selecionadas`` (etapa 7).

O rascunho do comunicado precisa guardar as crianças escolhidas até a publicação, que
materializa os destinatários (``comunicado_destinatarios``) a partir delas. A tabela segue o
padrão das demais tabelas de clínica: RLS ativada e forçada, política de isolamento e
privilégios sem ``DELETE`` (a escolha só muda no rascunho, por inclusão).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-28
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import psycopg
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PASTA_SQL = Path(__file__).resolve().parents[1] / "sql" / "0003"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE neurothay_owner")
    op.execute("SET LOCAL search_path = neurothay")
    conexao = cast("psycopg.Connection[Any]", op.get_bind().connection.driver_connection)
    conexao.execute((PASTA_SQL / "01_comunicado_criancas.sql").read_text(encoding="utf-8"))
    op.execute("RESET ROLE")
    op.execute("RESET search_path")


def downgrade() -> None:
    op.execute("DROP TABLE neurothay.comunicado_criancas")
