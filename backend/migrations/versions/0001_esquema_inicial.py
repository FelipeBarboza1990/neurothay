"""Esquema inicial do MVP: o banco descrito em docs/banco/schema.sql.

Tabelas, índices, funções, gatilhos, RLS (ativada e forçada), políticas e privilégios vêm de
arquivos SQL versionados em ``migrations/sql/0001/``, trechos literais do ``schema.sql``: o
banco criado aqui é exatamente o desenho documentado, e ``alembic check`` confere que os
modelos SQLAlchemy continuam iguais a ele.

Papéis: os quatro papéis de grupo (``neurothay_owner``, ``neurothay_app``, ``neurothay_auth``,
``neurothay_plataforma``) são criados só se ainda não existirem (desenvolvimento e CI, onde a
migração roda com superusuário). Em homologação e produção a infraestrutura cria os papéis e os
logins antes; a migração apenas os encontra. O ``downgrade`` não remove papéis nem a extensão
``btree_gist``: são objetos do cluster/banco, compartilhados com outros bancos e logins.

Revision ID: 0001
Revises:
Create Date: 2026-12-28
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import psycopg
from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PASTA_SQL = Path(__file__).resolve().parents[1] / "sql" / "0001"

# Executadas pelo login da migração (precisa poder criar papéis ausentes e o schema).
PARTES_LOGIN = ("01_papeis", "02_extensoes", "03_schema")
# Executadas como neurothay_owner, dono de todos os objetos do schema.
PARTES_DONO = (
    "04_funcoes",
    "05_tabelas",
    "06_gatilhos",
    "07_rls",
    "08_privilegios",
    "09_conflitos_agenda",
)


def _executar(parte: str) -> None:
    # Direto no psycopg e sem parâmetros: o arquivo inteiro vai pelo protocolo simples
    # (vários comandos e blocos DO; "%I" e "%" literais não viram placeholders).
    conexao = cast("psycopg.Connection[Any]", op.get_bind().connection.driver_connection)
    conexao.execute((PASTA_SQL / f"{parte}.sql").read_text(encoding="utf-8"))


def upgrade() -> None:
    for parte in PARTES_LOGIN:
        _executar(parte)
    op.execute("SET LOCAL ROLE neurothay_owner")
    op.execute("SET LOCAL search_path = neurothay")
    for parte in PARTES_DONO:
        _executar(parte)
    # Volta ao login da migração para o Alembic gravar public.alembic_version.
    op.execute("RESET ROLE")
    op.execute("RESET search_path")


def downgrade() -> None:
    op.execute("DROP SCHEMA neurothay CASCADE")
