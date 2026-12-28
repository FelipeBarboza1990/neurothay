"""Base declarativa dos modelos (SQLAlchemy 2) e tipos de coluna repetidos em quase toda tabela.

Todas as tabelas vivem no schema ``neurothay``. A convenção de nomes reproduz os nomes que o
próprio PostgreSQL daria às restrições sem nome do ``docs/banco/schema.sql`` (``<tabela>_pkey``,
``<tabela>_<colunas>_key``, ``<tabela>_<colunas>_fkey``); quando o PostgreSQL encurta um nome
longo, o modelo declara o nome explicitamente. CHECKs sempre têm nome explícito.

As colunas de cada módulo ficam em ``modulos/<modulo>/modelos.py``; ``neurothay.modelos``
importa todos para montar o ``MetaData`` completo (Alembic, testes e seeds).
"""

import uuid
from datetime import datetime
from typing import Annotated, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "neurothay"

CONVENCAO_NOMES = {
    "pk": "%(table_name)s_pkey",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
}

# Chave primária uuid gerada pelo banco (a aplicação pode enviar a sua, ex.: UUIDv7).
UuidPk = Annotated[
    uuid.UUID, mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
]
# clinica_id das tabelas de clínica: o padrão é a clínica da transação, e a RLS confere.
ClinicaId = Annotated[
    uuid.UUID,
    mapped_column(ForeignKey("clinicas.id"), server_default=text("app_clinica_id()")),
]
# criado_em / atualizado_em (este último mantido pelo gatilho definir_atualizado_em).
Agora = Annotated[datetime, mapped_column(server_default=func.now())]


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=CONVENCAO_NOMES)
    type_annotation_map = {  # noqa: RUF012 (atributo de configuração do SQLAlchemy)
        str: Text(),
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB(),
    }


class ChaveIdempotencia(Base):
    """Cabeçalho Idempotency-Key: repetir o mesmo POST devolve a mesma resposta."""

    __tablename__ = "chaves_idempotencia"
    __table_args__ = (
        CheckConstraint(
            "((length(chave) >= 8) AND (length(chave) <= 128))",
            name="chaves_idempotencia_chave_check",
        ),
        CheckConstraint(
            "(length(hash_requisicao) = 32)", name="chaves_idempotencia_hash_requisicao_check"
        ),
        UniqueConstraint("clinica_id", "usuario_id", "chave"),
        Index("chaves_idempotencia_expiracao_idx", "expira_em"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    chave: Mapped[str]
    rota: Mapped[str]
    hash_requisicao: Mapped[bytes]
    status_resposta: Mapped[int | None] = mapped_column(SmallInteger)
    corpo_resposta: Mapped[dict[str, Any] | None]
    criado_em: Mapped[Agora]
    expira_em: Mapped[datetime] = mapped_column(
        server_default=text("(now() + '24:00:00'::interval)")
    )
