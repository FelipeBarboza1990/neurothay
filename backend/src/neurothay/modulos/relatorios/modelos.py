"""Modelos do módulo ``relatorios``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class Documento(Base):
    __tablename__ = "documentos"
    __table_args__ = (
        CheckConstraint(
            (
                "(categoria = ANY (ARRAY['laudo'::text, 'termo_consentimento'::text, "
                "'relatorio'::text, 'material_atividade'::text, "
                "'exportacao_dados'::text, 'outro'::text]))"
            ),
            name="documentos_categoria_check",
        ),
        CheckConstraint(
            "((status <> 'disponivel'::text) OR (sha256 IS NOT NULL))", name="documentos_check"
        ),
        CheckConstraint(
            "((status = 'removido'::text) = (removido_em IS NOT NULL))", name="documentos_check1"
        ),
        CheckConstraint(
            (
                "(mime_tipo = ANY (ARRAY['application/pdf'::text, "
                "'image/jpeg'::text, 'image/png'::text, 'application/zip'::text, "
                "'application/json'::text]))"
            ),
            name="documentos_mime_tipo_check",
        ),
        CheckConstraint(
            "((length(nome_arquivo) >= 1) AND (length(nome_arquivo) <= 255))",
            name="documentos_nome_arquivo_check",
        ),
        CheckConstraint("(length(sha256) = 32)", name="documentos_sha256_check"),
        CheckConstraint(
            ("(status = ANY (ARRAY['pendente'::text, 'disponivel'::text, 'removido'::text]))"),
            name="documentos_status_check",
        ),
        CheckConstraint(
            "((tamanho_bytes > 0) AND (tamanho_bytes <= 26214400))",
            name="documentos_tamanho_bytes_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "documentos_crianca_idx",
            "clinica_id",
            "crianca_id",
            "categoria",
            postgresql_where=text("(status = 'disponivel'::text)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID | None]
    categoria: Mapped[str]
    nome_arquivo: Mapped[str]
    chave_objeto: Mapped[str] = mapped_column(unique=True)
    mime_tipo: Mapped[str]
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[bytes | None]
    status: Mapped[str] = mapped_column(server_default=text("'pendente'::text"))
    enviado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    reter_ate: Mapped[date | None]
    removido_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Relatorio(Base):
    __tablename__ = "relatorios"
    __table_args__ = (
        CheckConstraint("(periodo_fim >= periodo_inicio)", name="relatorios_check"),
        CheckConstraint(
            "((comparacao_inicio IS NULL) = (comparacao_fim IS NULL))", name="relatorios_check1"
        ),
        CheckConstraint(
            "((comparacao_fim IS NULL) OR (comparacao_fim >= comparacao_inicio))",
            name="relatorios_check2",
        ),
        CheckConstraint(
            (
                "((status = 'rascunho'::text) OR ((finalizado_em IS NOT NULL) AND "
                "(conteudo_cifrado IS NOT NULL)))"
            ),
            name="relatorios_check3",
        ),
        CheckConstraint(
            "((status = 'liberado_responsaveis'::text) = (liberado_em IS NOT NULL))",
            name="relatorios_check4",
        ),
        CheckConstraint(
            (
                "((status <> 'liberado_responsaveis'::text) OR ((documento_id IS NOT "
                "NULL) AND (liberado_por_usuario_id IS NOT NULL)))"
            ),
            name="relatorios_check5",
        ),
        CheckConstraint(
            (
                "(status = ANY (ARRAY['rascunho'::text, 'finalizado'::text, "
                "'liberado_responsaveis'::text]))"
            ),
            name="relatorios_status_check",
        ),
        CheckConstraint(
            "((length(btrim(titulo)) >= 2) AND (length(btrim(titulo)) <= 200))",
            name="relatorios_titulo_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "autor_profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "documento_id"],
            ["documentos.clinica_id", "documentos.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "relatorios_crianca_idx", "clinica_id", "crianca_id", "status", text("periodo_fim DESC")
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    autor_profissional_id: Mapped[uuid.UUID]
    titulo: Mapped[str]
    periodo_inicio: Mapped[date]
    periodo_fim: Mapped[date]
    comparacao_inicio: Mapped[date | None]
    comparacao_fim: Mapped[date | None]
    conteudo_cifrado: Mapped[bytes | None]
    status: Mapped[str] = mapped_column(server_default=text("'rascunho'::text"))
    finalizado_em: Mapped[datetime | None]
    liberado_em: Mapped[datetime | None]
    liberado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    documento_id: Mapped[uuid.UUID | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
