"""Modelos do módulo ``portal``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class ObservacaoResponsavel(Base):
    __tablename__ = "observacoes_responsaveis"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id", "responsavel_id"],
            [
                "crianca_responsavel.clinica_id",
                "crianca_responsavel.crianca_id",
                "crianca_responsavel.responsavel_id",
            ],
            name="observacoes_responsaveis_clinica_id_crianca_id_responsavel_fkey",
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "observacoes_responsaveis_crianca_idx",
            "clinica_id",
            "crianca_id",
            "data_referencia",
            postgresql_where=text("(removida_em IS NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    responsavel_id: Mapped[uuid.UUID]
    data_referencia: Mapped[date] = mapped_column(server_default=text("CURRENT_DATE"))
    texto_cifrado: Mapped[bytes]
    removida_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class AtividadeCasa(Base):
    __tablename__ = "atividades_casa"
    __table_args__ = (
        CheckConstraint(
            "((status = 'rascunho'::text) OR (publicada_em IS NOT NULL))",
            name="atividades_casa_check",
        ),
        CheckConstraint(
            "((status = 'encerrada'::text) = (encerrada_em IS NOT NULL))",
            name="atividades_casa_check1",
        ),
        CheckConstraint(
            ("((length(btrim(instrucoes)) >= 2) AND (length(btrim(instrucoes)) <= 5000))"),
            name="atividades_casa_instrucoes_check",
        ),
        CheckConstraint(
            ("(status = ANY (ARRAY['rascunho'::text, 'publicada'::text, 'encerrada'::text]))"),
            name="atividades_casa_status_check",
        ),
        CheckConstraint(
            "((length(btrim(titulo)) >= 2) AND (length(btrim(titulo)) <= 200))",
            name="atividades_casa_titulo_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "material_documento_id"],
            ["documentos.clinica_id", "documentos.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "objetivo_id", "crianca_id"],
            ["objetivos.clinica_id", "objetivos.id", "objetivos.crianca_id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("atividades_casa_crianca_idx", "clinica_id", "crianca_id", "status"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    profissional_id: Mapped[uuid.UUID]
    objetivo_id: Mapped[uuid.UUID | None]
    titulo: Mapped[str]
    instrucoes: Mapped[str]
    frequencia_sugerida: Mapped[str | None]
    material_documento_id: Mapped[uuid.UUID | None]
    status: Mapped[str] = mapped_column(server_default=text("'rascunho'::text"))
    publicada_em: Mapped[datetime | None]
    encerrada_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Comunicado(Base):
    __tablename__ = "comunicados"
    __table_args__ = (
        CheckConstraint(
            ("(alcance = ANY (ARRAY['todos_responsaveis'::text, 'criancas_selecionadas'::text]))"),
            name="comunicados_alcance_check",
        ),
        CheckConstraint(
            "((length(btrim(corpo)) >= 2) AND (length(btrim(corpo)) <= 10000))",
            name="comunicados_corpo_check",
        ),
        CheckConstraint(
            "((length(btrim(titulo)) >= 2) AND (length(btrim(titulo)) <= 200))",
            name="comunicados_titulo_check",
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("comunicados_clinica_idx", "clinica_id", text("publicado_em DESC")),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    autor_usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    titulo: Mapped[str]
    corpo: Mapped[str]
    alcance: Mapped[str]
    publicado_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class ComunicadoDestinatario(Base):
    __tablename__ = "comunicado_destinatarios"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinica_id", "comunicado_id"],
            ["comunicados.clinica_id", "comunicados.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "responsavel_id"],
            ["responsaveis.clinica_id", "responsaveis.id"],
        ),
        UniqueConstraint(
            "clinica_id",
            "comunicado_id",
            "responsavel_id",
            name="comunicado_destinatarios_clinica_id_comunicado_id_responsav_key",
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "comunicado_destinatarios_responsavel_idx", "clinica_id", "responsavel_id", "lido_em"
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    comunicado_id: Mapped[uuid.UUID]
    responsavel_id: Mapped[uuid.UUID]
    crianca_id: Mapped[uuid.UUID | None]
    lido_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]


class ComunicadoCrianca(Base):
    __tablename__ = "comunicado_criancas"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinica_id", "comunicado_id"],
            ["comunicados.clinica_id", "comunicados.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        UniqueConstraint("clinica_id", "comunicado_id", "crianca_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    comunicado_id: Mapped[uuid.UUID]
    crianca_id: Mapped[uuid.UUID]
