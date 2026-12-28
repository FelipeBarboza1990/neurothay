"""Modelos do módulo ``agenda``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class Disponibilidade(Base):
    __tablename__ = "disponibilidades"
    __table_args__ = (
        CheckConstraint("(hora_fim > hora_inicio)", name="disponibilidades_check"),
        CheckConstraint(
            "((vigente_ate IS NULL) OR (vigente_ate >= vigente_de))", name="disponibilidades_check1"
        ),
        CheckConstraint(
            "((dia_semana >= 0) AND (dia_semana <= 6))", name="disponibilidades_dia_semana_check"
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "sala_id"],
            ["salas.clinica_id", "salas.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("disponibilidades_profissional_idx", "clinica_id", "profissional_id", "dia_semana"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    profissional_id: Mapped[uuid.UUID]
    dia_semana: Mapped[int] = mapped_column(SmallInteger)
    hora_inicio: Mapped[time]
    hora_fim: Mapped[time]
    sala_id: Mapped[uuid.UUID | None]
    vigente_de: Mapped[date] = mapped_column(server_default=text("CURRENT_DATE"))
    vigente_ate: Mapped[date | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class SerieAgendamento(Base):
    __tablename__ = "series_agendamento"
    __table_args__ = (
        CheckConstraint(
            "((data_fim IS NULL) OR (data_fim >= data_inicio))", name="series_agendamento_check"
        ),
        CheckConstraint(
            (
                "(((cardinality(dias_semana) >= 1) AND (cardinality(dias_semana) <= "
                "7)) AND (dias_semana <@ ARRAY[(0)::smallint, (1)::smallint, "
                "(2)::smallint, (3)::smallint, (4)::smallint, (5)::smallint, "
                "(6)::smallint]))"
            ),
            name="series_agendamento_dias_semana_check",
        ),
        CheckConstraint(
            "((duracao_minutos >= 15) AND (duracao_minutos <= 240))",
            name="series_agendamento_duracao_minutos_check",
        ),
        CheckConstraint(
            "((intervalo_semanas >= 1) AND (intervalo_semanas <= 4))",
            name="series_agendamento_intervalo_semanas_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "sala_id"],
            ["salas.clinica_id", "salas.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "series_agendamento_horizonte_idx",
            "gerada_ate",
            postgresql_where=text("(encerrada_em IS NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    profissional_id: Mapped[uuid.UUID]
    sala_id: Mapped[uuid.UUID | None]
    intervalo_semanas: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    dias_semana: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    hora_inicio: Mapped[time]
    duracao_minutos: Mapped[int] = mapped_column(SmallInteger)
    data_inicio: Mapped[date]
    data_fim: Mapped[date | None]
    gerada_ate: Mapped[date | None]
    encerrada_em: Mapped[datetime | None]
    criado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Agendamento(Base):
    __tablename__ = "agendamentos"
    __table_args__ = (
        CheckConstraint(
            "((fim > inicio) AND ((fim - inicio) <= '08:00:00'::interval))",
            name="agendamentos_check",
        ),
        CheckConstraint(
            "((status = 'falta'::text) = (falta_justificada IS NOT NULL))",
            name="agendamentos_check1",
        ),
        CheckConstraint(
            (
                "((NOT ((status = 'cancelado'::text) OR falta_justificada)) OR "
                "(COALESCE(length(btrim(justificativa)), 0) > 0))"
            ),
            name="agendamentos_check2",
        ),
        CheckConstraint(
            (
                "(status = ANY (ARRAY['agendado'::text, 'realizado'::text, "
                "'falta'::text, 'cancelado'::text]))"
            ),
            name="agendamentos_status_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "sala_id"],
            ["salas.clinica_id", "salas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "serie_id"],
            ["series_agendamento.clinica_id", "series_agendamento.id"],
        ),
        UniqueConstraint("clinica_id", "id", "crianca_id"),
        UniqueConstraint("clinica_id", "id"),
        Index("agendamentos_clinica_inicio_idx", "clinica_id", "inicio", "status"),
        Index("agendamentos_crianca_inicio_idx", "clinica_id", "crianca_id", "inicio"),
        Index("agendamentos_profissional_inicio_idx", "clinica_id", "profissional_id", "inicio"),
        Index(
            "agendamentos_sala_inicio_idx",
            "clinica_id",
            "sala_id",
            "inicio",
            postgresql_where=text("(sala_id IS NOT NULL)"),
        ),
        Index(
            "agendamentos_serie_ocorrencia_idx",
            "clinica_id",
            "serie_id",
            "inicio",
            unique=True,
            postgresql_where=text("(serie_id IS NOT NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    profissional_id: Mapped[uuid.UUID]
    sala_id: Mapped[uuid.UUID | None]
    serie_id: Mapped[uuid.UUID | None]
    inicio: Mapped[datetime]
    fim: Mapped[datetime]
    status: Mapped[str] = mapped_column(server_default=text("'agendado'::text"))
    falta_justificada: Mapped[bool | None]
    justificativa: Mapped[str | None]
    status_alterado_em: Mapped[datetime | None]
    status_alterado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("usuarios.id")
    )
    criado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
