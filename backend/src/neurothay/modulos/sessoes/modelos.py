"""Modelos do módulo ``sessoes``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class Sessao(Base):
    __tablename__ = "sessoes"
    __table_args__ = (
        CheckConstraint(
            "((status = 'rascunho'::text) OR (finalizada_em IS NOT NULL))", name="sessoes_check"
        ),
        CheckConstraint(
            "((status = 'invalidada'::text) = (invalidada_em IS NOT NULL))", name="sessoes_check1"
        ),
        CheckConstraint(
            (
                "((status <> 'invalidada'::text) OR "
                "(COALESCE(length(btrim(motivo_invalidacao)), 0) > 0))"
            ),
            name="sessoes_check2",
        ),
        CheckConstraint(
            ("(status = ANY (ARRAY['rascunho'::text, 'finalizada'::text, 'invalidada'::text]))"),
            name="sessoes_status_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "agendamento_id", "crianca_id"],
            ["agendamentos.clinica_id", "agendamentos.id", "agendamentos.crianca_id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "agendamento_id"),
        UniqueConstraint("clinica_id", "id", "crianca_id"),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "sessoes_crianca_data_idx",
            "clinica_id",
            "crianca_id",
            "realizada_em",
            postgresql_where=text("(status = 'finalizada'::text)"),
        ),
        Index("sessoes_profissional_status_idx", "clinica_id", "profissional_id", "status"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    agendamento_id: Mapped[uuid.UUID]
    crianca_id: Mapped[uuid.UUID]
    profissional_id: Mapped[uuid.UUID]
    realizada_em: Mapped[datetime]
    atividades: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'::text[]"))
    observacoes_cifrado: Mapped[bytes | None]
    status: Mapped[str] = mapped_column(server_default=text("'rascunho'::text"))
    finalizada_em: Mapped[datetime | None]
    invalidada_em: Mapped[datetime | None]
    motivo_invalidacao: Mapped[str | None]
    criado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class SessaoObjetivo(Base):
    __tablename__ = "sessao_objetivos"
    __table_args__ = (
        CheckConstraint(
            "((acertos IS NULL) = (tentativas IS NULL))", name="sessao_objetivos_check"
        ),
        CheckConstraint(
            (
                "((tentativas IS NULL) OR ((tentativas > 0) AND ((acertos >= 0) AND "
                "(acertos <= tentativas))))"
            ),
            name="sessao_objetivos_check1",
        ),
        CheckConstraint("(length(observacao) <= 500)", name="sessao_objetivos_observacao_check"),
        ForeignKeyConstraint(
            ["clinica_id", "objetivo_id", "crianca_id"],
            ["objetivos.clinica_id", "objetivos.id", "objetivos.crianca_id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "sessao_id", "crianca_id"],
            ["sessoes.clinica_id", "sessoes.id", "sessoes.crianca_id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        UniqueConstraint("clinica_id", "sessao_id", "objetivo_id"),
        Index("sessao_objetivos_objetivo_idx", "clinica_id", "objetivo_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    sessao_id: Mapped[uuid.UUID]
    crianca_id: Mapped[uuid.UUID]
    objetivo_id: Mapped[uuid.UUID]
    valor: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    acertos: Mapped[int | None]
    tentativas: Mapped[int | None]
    observacao: Mapped[str | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class ObservacaoProfissional(Base):
    __tablename__ = "observacoes_profissionais"
    __table_args__ = (
        CheckConstraint(
            "((invalidada_em IS NULL) = (motivo_invalidacao IS NULL))",
            name="observacoes_profissionais_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "observacoes_profissionais_crianca_idx", "clinica_id", "crianca_id", "data_referencia"
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    profissional_id: Mapped[uuid.UUID]
    data_referencia: Mapped[date] = mapped_column(server_default=text("CURRENT_DATE"))
    texto_cifrado: Mapped[bytes]
    invalidada_em: Mapped[datetime | None]
    motivo_invalidacao: Mapped[str | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
