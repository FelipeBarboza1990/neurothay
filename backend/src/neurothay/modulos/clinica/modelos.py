"""Modelos do módulo ``clinica``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class Clinica(Base):
    __tablename__ = "clinicas"
    __table_args__ = (
        CheckConstraint(
            "((status = 'encerrada'::text) = (encerrada_em IS NOT NULL))", name="clinicas_check"
        ),
        CheckConstraint("(cnpj ~ '^[0-9]{14}$'::text)", name="clinicas_cnpj_check"),
        CheckConstraint(
            "(jsonb_typeof(configuracoes) = 'object'::text)", name="clinicas_configuracoes_check"
        ),
        CheckConstraint(
            "(encarregado_email = lower(encarregado_email))",
            name="clinicas_encarregado_email_check",
        ),
        CheckConstraint(
            "((length(btrim(nome)) >= 2) AND (length(btrim(nome)) <= 200))",
            name="clinicas_nome_check",
        ),
        CheckConstraint(
            ("(status = ANY (ARRAY['ativa'::text, 'suspensa'::text, 'encerrada'::text]))"),
            name="clinicas_status_check",
        ),
    )

    id: Mapped[UuidPk]
    nome: Mapped[str]
    razao_social: Mapped[str | None]
    cnpj: Mapped[str | None] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(server_default=text("'ativa'::text"))
    fuso_horario: Mapped[str] = mapped_column(server_default=text("'America/Sao_Paulo'::text"))
    encarregado_nome: Mapped[str | None]
    encarregado_email: Mapped[str | None]
    configuracoes: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    encerrada_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class TermoConsentimento(Base):
    __tablename__ = "termos_consentimento"
    __table_args__ = (
        CheckConstraint(
            (
                "(finalidade = ANY (ARRAY['atendimento_e_prontuario'::text, "
                "'portal_responsaveis'::text, 'ia_apoio_profissional'::text]))"
            ),
            name="termos_consentimento_finalidade_check",
        ),
        CheckConstraint(
            "(length(texto_sha256) = 32)", name="termos_consentimento_texto_sha256_check"
        ),
        CheckConstraint(
            r"(versao ~ '^[0-9]+(\.[0-9]+)*$'::text)", name="termos_consentimento_versao_check"
        ),
        UniqueConstraint("clinica_id", "finalidade", "versao"),
        UniqueConstraint("clinica_id", "id", "finalidade"),
        UniqueConstraint("clinica_id", "id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    finalidade: Mapped[str]
    versao: Mapped[str]
    texto: Mapped[str]
    texto_sha256: Mapped[bytes]
    publicado_em: Mapped[Agora]
    substituido_em: Mapped[datetime | None]


class Area(Base):
    __tablename__ = "areas"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(nome)) >= 2) AND (length(btrim(nome)) <= 100))", name="areas_nome_check"
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("areas_nome_unico_idx", "clinica_id", text("lower(nome)"), unique=True),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    nome: Mapped[str]
    ativa: Mapped[bool] = mapped_column(server_default=text("true"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Habilidade(Base):
    __tablename__ = "habilidades"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(nome)) >= 2) AND (length(btrim(nome)) <= 200))",
            name="habilidades_nome_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "area_id"],
            ["areas.clinica_id", "areas.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "habilidades_nome_unico_idx", "clinica_id", "area_id", text("lower(nome)"), unique=True
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    area_id: Mapped[uuid.UUID]
    nome: Mapped[str]
    descricao: Mapped[str | None]
    ativa: Mapped[bool] = mapped_column(server_default=text("true"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Sala(Base):
    __tablename__ = "salas"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(nome)) >= 1) AND (length(btrim(nome)) <= 100))", name="salas_nome_check"
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("salas_nome_unico_idx", "clinica_id", text("lower(nome)"), unique=True),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    nome: Mapped[str]
    ativa: Mapped[bool] = mapped_column(server_default=text("true"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
