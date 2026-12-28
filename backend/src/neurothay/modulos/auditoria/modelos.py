"""Modelos do módulo ``auditoria``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import date, datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class Auditoria(Base):
    __tablename__ = "auditoria"
    __table_args__ = (
        CheckConstraint(r"(acao ~ '^[a-z_]+(\.[a-z_]+)+$'::text)", name="auditoria_acao_check"),
        CheckConstraint(
            "(jsonb_typeof(detalhes) = 'object'::text)", name="auditoria_detalhes_check"
        ),
        CheckConstraint(
            "(resultado = ANY (ARRAY['sucesso'::text, 'negado'::text, 'erro'::text]))",
            name="auditoria_resultado_check",
        ),
        Index("auditoria_clinica_data_idx", "clinica_id", text("ocorrido_em DESC")),
        Index(
            "auditoria_crianca_idx",
            "clinica_id",
            "crianca_id",
            text("ocorrido_em DESC"),
            postgresql_where=text("(crianca_id IS NOT NULL)"),
        ),
        Index("auditoria_data_brin_idx", "ocorrido_em", postgresql_using="brin"),
        Index("auditoria_usuario_idx", "usuario_id", text("ocorrido_em DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    ocorrido_em: Mapped[Agora]
    clinica_id: Mapped[uuid.UUID | None]
    usuario_id: Mapped[uuid.UUID | None]
    perfil: Mapped[str | None]
    operador_plataforma: Mapped[bool] = mapped_column(server_default=text("false"))
    acao: Mapped[str]
    recurso_tipo: Mapped[str | None]
    recurso_id: Mapped[uuid.UUID | None]
    crianca_id: Mapped[uuid.UUID | None]
    resultado: Mapped[str]
    ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    user_agent: Mapped[str | None]
    request_id: Mapped[uuid.UUID | None]
    detalhes: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))


class HistoricoAlteracao(Base):
    __tablename__ = "historico_alteracoes"
    __table_args__ = (
        CheckConstraint(
            "(operacao = ANY (ARRAY['INSERT'::text, 'UPDATE'::text, 'DELETE'::text]))",
            name="historico_alteracoes_operacao_check",
        ),
        Index("historico_data_brin_idx", "alterado_em", postgresql_using="brin"),
        Index("historico_registro_idx", "clinica_id", "tabela", "registro_id", "alterado_em"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    clinica_id: Mapped[uuid.UUID]
    tabela: Mapped[str]
    registro_id: Mapped[uuid.UUID]
    operacao: Mapped[str]
    alterado_por_usuario_id: Mapped[uuid.UUID | None]
    alterado_em: Mapped[Agora]
    request_id: Mapped[uuid.UUID | None]
    alteracoes: Mapped[dict[str, Any]]


class SolicitacaoTitular(Base):
    __tablename__ = "solicitacoes_titular"
    __table_args__ = (
        CheckConstraint(
            (
                "((status = ANY (ARRAY['atendida'::text, 'negada'::text])) = "
                "(concluida_em IS NOT NULL))"
            ),
            name="solicitacoes_titular_check",
        ),
        CheckConstraint(
            ("((status <> 'negada'::text) OR (COALESCE(length(btrim(resposta)), 0) > 0))"),
            name="solicitacoes_titular_check1",
        ),
        CheckConstraint(
            (
                "(status = ANY (ARRAY['aberta'::text, 'em_andamento'::text, "
                "'atendida'::text, 'negada'::text]))"
            ),
            name="solicitacoes_titular_status_check",
        ),
        CheckConstraint(
            (
                "(tipo = ANY (ARRAY['confirmacao_e_acesso'::text, 'correcao'::text, "
                "'portabilidade'::text, 'informacao_compartilhamento'::text, "
                "'revogacao_consentimento'::text, 'eliminacao'::text]))"
            ),
            name="solicitacoes_titular_tipo_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id", "responsavel_id"],
            [
                "crianca_responsavel.clinica_id",
                "crianca_responsavel.crianca_id",
                "crianca_responsavel.responsavel_id",
            ],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "documento_id"],
            ["documentos.clinica_id", "documentos.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("solicitacoes_titular_status_idx", "clinica_id", "status", "prazo_resposta"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    responsavel_id: Mapped[uuid.UUID]
    tipo: Mapped[str]
    descricao: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default=text("'aberta'::text"))
    prazo_resposta: Mapped[date]
    resposta: Mapped[str | None]
    documento_id: Mapped[uuid.UUID | None]
    atendida_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    concluida_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
