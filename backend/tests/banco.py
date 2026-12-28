"""Apoio aos testes com PostgreSQL real: banco temporário migrado, login da API e seeds.

``NEUROTHAY_BANCO_URL`` aponta para um login que pode criar bancos e papéis (o superusuário do
contêiner na CI). Cada execução cria bancos ``neurothay_teste_<hex>`` e um login
``neurothay_teste_api_<hex>`` membro de ``neurothay_app``, e apaga tudo no fim. Os papéis de
grupo ``neurothay_*`` criados pela migração ficam no cluster, como em qualquer ambiente.
"""

import asyncio
import os
import secrets
import sys
from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from alembic.config import Config as ConfigAlembic
from sqlalchemy import create_engine, make_url, pool, text

URL_ADMIN = os.environ.get("NEUROTHAY_BANCO_URL")
MOTIVO_SEM_BANCO = (
    "defina NEUROTHAY_BANCO_URL com um PostgreSQL acessível (login que cria bancos e papéis)"
)
RAIZ_BACKEND = Path(__file__).resolve().parents[1]

# Consulta da seção 6.13 de docs/06_banco_de_dados.md: deve devolver zero linhas.
CONSULTA_RLS_CATALOGO = text("""
SELECT c.relname
  FROM pg_class c
 WHERE c.relnamespace = 'neurothay'::regnamespace AND c.relkind = 'r'
   AND (NOT c.relrowsecurity OR NOT c.relforcerowsecurity
        OR (EXISTS (SELECT 1 FROM pg_attribute a
                     WHERE a.attrelid = c.oid AND a.attname = 'clinica_id' AND a.attnotnull)
            AND NOT EXISTS (SELECT 1 FROM pg_policies p
                             WHERE p.schemaname = 'neurothay' AND p.tablename = c.relname
                               AND 'neurothay_app' = ANY (p.roles))))
""")


@dataclass(frozen=True)
class Bancos:
    dono: str  # superusuário no banco temporário (migrações, seeds, contraprova)
    app: str  # login comum, membro de neurothay_app, sem BYPASSRLS
    auth: str  # login comum, membro de neurothay_auth
    plataforma: str  # login comum, membro de neurothay_plataforma


def config_alembic(url: str) -> ConfigAlembic:
    config = ConfigAlembic(str(RAIZ_BACKEND / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def executar[T](fabrica: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Roda uma corrotina fora do loop do anyio (fixtures de sessão, comandos)."""
    # O psycopg assíncrono não funciona no ProactorEventLoop, padrão do asyncio no Windows.
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    return asyncio.run(fabrica(), loop_factory=loop)


@contextmanager
def _admin() -> Iterator[Any]:
    assert URL_ADMIN is not None
    engine = create_engine(URL_ADMIN, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
    try:
        with engine.connect() as conexao:
            yield conexao
    finally:
        engine.dispose()


@contextmanager
def banco_temporario() -> Iterator[str]:
    """Banco vazio, apagado (com as conexões abertas) no fim."""
    assert URL_ADMIN is not None
    nome = f"neurothay_teste_{secrets.token_hex(4)}"
    with _admin() as conexao:
        conexao.execute(text(f'CREATE DATABASE "{nome}"'))
    try:
        yield make_url(URL_ADMIN).set(database=nome).render_as_string(hide_password=False)
    finally:
        with _admin() as conexao:
            conexao.execute(text(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)'))


@contextmanager
def login_app(url_banco: str, papel: str = "neurothay_app") -> Iterator[str]:
    """Login de teste membro de ``papel`` (exige o banco já migrado)."""
    sufixo = papel.removeprefix("neurothay_")
    nome = f"neurothay_teste_{sufixo}_{secrets.token_hex(4)}"
    senha = secrets.token_hex(16)
    with _admin() as conexao:
        conexao.execute(
            text(
                f"CREATE ROLE {nome} LOGIN PASSWORD '{senha}' "
                "NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE IN ROLE " + papel
            )
        )
    try:
        yield (
            make_url(url_banco)
            .set(username=nome, password=senha)
            .render_as_string(hide_password=False)
        )
    finally:
        with _admin() as conexao:
            conexao.execute(text(f"DROP ROLE IF EXISTS {nome}"))
