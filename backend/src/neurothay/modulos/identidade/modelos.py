"""Modelos do módulo ``identidade``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import datetime
from ipaddress import IPv4Address, IPv6Address

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint(
            (
                "((email = lower(email)) AND (email ~ "
                r"'^[^@\s]+@[^@\s]+\.[^@\s]+$'::text))"
            ),
            name="usuarios_email_check",
        ),
        CheckConstraint(
            "((length(btrim(nome)) >= 2) AND (length(btrim(nome)) <= 200))",
            name="usuarios_nome_check",
        ),
        CheckConstraint(
            ("(status = ANY (ARRAY['ativo'::text, 'bloqueado'::text, 'desativado'::text]))"),
            name="usuarios_status_check",
        ),
        CheckConstraint(r"(telefone ~ '^\+?[0-9]{10,15}$'::text)", name="usuarios_telefone_check"),
    )

    id: Mapped[UuidPk]
    email: Mapped[str] = mapped_column(unique=True)
    nome: Mapped[str]
    telefone: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default=text("'ativo'::text"))
    ultimo_acesso_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class CredencialUsuario(Base):
    __tablename__ = "credenciais_usuario"
    __table_args__ = (
        CheckConstraint(
            "((totp_ativado_em IS NULL) OR (totp_segredo_cifrado IS NOT NULL))",
            name="credenciais_usuario_check",
        ),
        CheckConstraint(
            "(senha_hash ~~ '$argon2id$%'::text)", name="credenciais_usuario_senha_hash_check"
        ),
        CheckConstraint(
            "(tentativas_falhas >= 0)", name="credenciais_usuario_tentativas_falhas_check"
        ),
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"), primary_key=True)
    senha_hash: Mapped[str]
    senha_alterada_em: Mapped[Agora]
    totp_segredo_cifrado: Mapped[bytes | None]
    totp_ativado_em: Mapped[datetime | None]
    codigos_recuperacao_hash: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'::text[]")
    )
    tentativas_falhas: Mapped[int] = mapped_column(server_default=text("0"))
    bloqueado_ate: Mapped[datetime | None]
    atualizado_em: Mapped[Agora]


class OperadorPlataforma(Base):
    __tablename__ = "operadores_plataforma"

    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"), primary_key=True)
    criado_por: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]


class SessaoAutenticacao(Base):
    __tablename__ = "sessoes_autenticacao"
    __table_args__ = (
        CheckConstraint("(expira_em > criado_em)", name="sessoes_autenticacao_check"),
        CheckConstraint(
            "((revogado_em IS NULL) = (motivo_revogacao IS NULL))",
            name="sessoes_autenticacao_check1",
        ),
        CheckConstraint(
            (
                "(motivo_revogacao = ANY (ARRAY['logout'::text, "
                "'reuso_detectado'::text, 'senha_alterada'::text, "
                "'vinculo_encerrado'::text, 'administrativo'::text]))"
            ),
            name="sessoes_autenticacao_motivo_revogacao_check",
        ),
        CheckConstraint(
            (
                "(perfil = ANY (ARRAY['gestor'::text, 'recepcao'::text, "
                "'profissional'::text, 'responsavel'::text]))"
            ),
            name="sessoes_autenticacao_perfil_check",
        ),
        CheckConstraint("(length(token_hash) = 32)", name="sessoes_autenticacao_token_hash_check"),
        Index("sessoes_autenticacao_familia_idx", "familia_id"),
        Index(
            "sessoes_autenticacao_usuario_idx",
            "usuario_id",
            postgresql_where=text("(revogado_em IS NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    familia_id: Mapped[uuid.UUID]
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    clinica_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clinicas.id"))
    perfil: Mapped[str | None]
    segundo_fator_em: Mapped[datetime | None]
    ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    user_agent: Mapped[str | None]
    criado_em: Mapped[Agora]
    expira_em: Mapped[datetime]
    usado_em: Mapped[datetime | None]
    revogado_em: Mapped[datetime | None]
    motivo_revogacao: Mapped[str | None]


class TokenRedefinicaoSenha(Base):
    __tablename__ = "tokens_redefinicao_senha"
    __table_args__ = (
        CheckConstraint("(expira_em > criado_em)", name="tokens_redefinicao_senha_check"),
        CheckConstraint(
            "(length(token_hash) = 32)", name="tokens_redefinicao_senha_token_hash_check"
        ),
        Index("tokens_redefinicao_senha_usuario_idx", "usuario_id"),
    )

    id: Mapped[UuidPk]
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    criado_em: Mapped[Agora]
    expira_em: Mapped[datetime]
    usado_em: Mapped[datetime | None]


class Vinculo(Base):
    __tablename__ = "vinculos"
    __table_args__ = (
        CheckConstraint(
            "((status = 'encerrado'::text) = (fim IS NOT NULL))", name="vinculos_check"
        ),
        CheckConstraint(
            (
                "(perfil = ANY (ARRAY['gestor'::text, 'recepcao'::text, "
                "'profissional'::text, 'responsavel'::text]))"
            ),
            name="vinculos_perfil_check",
        ),
        CheckConstraint(
            ("(status = ANY (ARRAY['ativo'::text, 'suspenso'::text, 'encerrado'::text]))"),
            name="vinculos_status_check",
        ),
        UniqueConstraint("clinica_id", "id"),
        UniqueConstraint("clinica_id", "usuario_id", "perfil"),
        Index(
            "vinculos_usuario_idx", "usuario_id", postgresql_where=text("(status = 'ativo'::text)")
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    perfil: Mapped[str]
    status: Mapped[str] = mapped_column(server_default=text("'ativo'::text"))
    inicio: Mapped[Agora]
    fim: Mapped[datetime | None]
    criado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Convite(Base):
    __tablename__ = "convites"
    __table_args__ = (
        CheckConstraint(
            "((perfil = 'profissional'::text) = (profissional_id IS NOT NULL))",
            name="convites_check",
        ),
        CheckConstraint(
            "((perfil = 'responsavel'::text) = (responsavel_id IS NOT NULL))",
            name="convites_check1",
        ),
        CheckConstraint(
            "((aceito_em IS NULL) = (aceito_por_usuario_id IS NULL))", name="convites_check2"
        ),
        CheckConstraint("(expira_em > criado_em)", name="convites_check3"),
        CheckConstraint("(email = lower(email))", name="convites_email_check"),
        CheckConstraint(
            (
                "(perfil = ANY (ARRAY['gestor'::text, 'recepcao'::text, "
                "'profissional'::text, 'responsavel'::text]))"
            ),
            name="convites_perfil_check",
        ),
        CheckConstraint("(length(token_hash) = 32)", name="convites_token_hash_check"),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "responsavel_id"],
            ["responsaveis.clinica_id", "responsaveis.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "convites_pendente_unico_idx",
            "clinica_id",
            "email",
            "perfil",
            unique=True,
            postgresql_where=text("((aceito_em IS NULL) AND (revogado_em IS NULL))"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    email: Mapped[str]
    perfil: Mapped[str]
    profissional_id: Mapped[uuid.UUID | None]
    responsavel_id: Mapped[uuid.UUID | None]
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    criado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    expira_em: Mapped[datetime]
    aceito_em: Mapped[datetime | None]
    aceito_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    revogado_em: Mapped[datetime | None]
