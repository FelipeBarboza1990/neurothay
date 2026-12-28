"""Ambiente do Alembic: conexão síncrona (psycopg 3) e comparação com os modelos.

A URL é a do login dono dos objetos (membro de ``neurothay_owner``):
``NEUROTHAY_BANCO_URL_MIGRACOES``, ou ``sqlalchemy.url`` definida por quem chama a API do
Alembic (testes). A API nunca usa essa URL.

O ``alembic_version`` fica no schema ``public``: o ``downgrade`` até ``base`` apaga o schema
``neurothay`` inteiro, e a tabela de versão precisa sobreviver a isso. A comparação de
``alembic check`` olha só o schema ``neurothay``.
"""

import os
from collections.abc import MutableMapping
from typing import Literal

from alembic import context
from sqlalchemy import create_engine, pool

from neurothay.modelos import Base
from neurothay.nucleo.modelos import SCHEMA


def _url() -> str:
    url = context.config.get_main_option("sqlalchemy.url") or os.environ.get(
        "NEUROTHAY_BANCO_URL_MIGRACOES"
    )
    if not url:
        raise RuntimeError("Defina NEUROTHAY_BANCO_URL_MIGRACOES (login dono do esquema).")
    return url


TipoNome = Literal[
    "schema", "table", "column", "index", "unique_constraint", "foreign_key_constraint"
]
ChavePai = Literal["schema_name", "table_name", "schema_qualified_table_name"]


def _incluir_nome(
    nome: str | None, tipo: TipoNome, _pais: MutableMapping[ChavePai, str | None]
) -> bool:
    if tipo == "schema":
        return nome == SCHEMA
    return True


def executar() -> None:
    if context.is_offline_mode():
        raise RuntimeError("Modo offline (--sql) não é suportado: a migração lê arquivos SQL.")
    # search_path fixo em public: com o padrão "$user", public, um login chamado "neurothay"
    # (dono no Compose e superusuário na CI) tornaria o schema neurothay o padrão da conexão.
    # O SQLAlchemy então refletiria as tabelas sem schema e o "alembic check" as daria como
    # ausentes. Os arquivos SQL da migração qualificam os nomes, então não dependem disso.
    engine = create_engine(
        _url(), poolclass=pool.NullPool, connect_args={"options": "-c search_path=public"}
    )
    with engine.connect() as conexao:
        context.configure(
            connection=conexao,
            target_metadata=Base.metadata,
            include_schemas=True,
            include_name=_incluir_nome,
            version_table_schema="public",
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


executar()
