"""Modelos do módulo ``pessoas``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import date, datetime
from ipaddress import IPv4Address, IPv6Address

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class Profissional(Base):
    __tablename__ = "profissionais"
    __table_args__ = (
        CheckConstraint(
            "((profissao <> 'outra'::text) OR (profissao_descricao IS NOT NULL))",
            name="profissionais_check",
        ),
        CheckConstraint(
            "((conselho_sigla IS NULL) = (conselho_numero IS NULL))", name="profissionais_check1"
        ),
        CheckConstraint(
            "(conselho_numero ~ '^[0-9A-Za-z./-]{1,20}$'::text)",
            name="profissionais_conselho_numero_check",
        ),
        CheckConstraint(
            "(conselho_sigla ~ '^[A-Za-z-]{2,12}$'::text)",
            name="profissionais_conselho_sigla_check",
        ),
        CheckConstraint(
            "(conselho_uf ~ '^[A-Z]{2}$'::text)", name="profissionais_conselho_uf_check"
        ),
        CheckConstraint("(email = lower(email))", name="profissionais_email_check"),
        CheckConstraint(
            "((length(btrim(nome)) >= 2) AND (length(btrim(nome)) <= 200))",
            name="profissionais_nome_check",
        ),
        CheckConstraint(
            (
                "(profissao = ANY (ARRAY['psicologia'::text, 'fonoaudiologia'::text, "
                "'terapia_ocupacional'::text, 'fisioterapia'::text, "
                "'psicopedagogia'::text, 'analise_do_comportamento'::text, "
                "'outra'::text]))"
            ),
            name="profissionais_profissao_check",
        ),
        CheckConstraint(
            "(status = ANY (ARRAY['ativo'::text, 'inativo'::text]))",
            name="profissionais_status_check",
        ),
        UniqueConstraint("clinica_id", "id"),
        UniqueConstraint("clinica_id", "usuario_id"),
        Index("profissionais_clinica_status_idx", "clinica_id", "status"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    nome: Mapped[str]
    email: Mapped[str]
    profissao: Mapped[str]
    profissao_descricao: Mapped[str | None]
    conselho_sigla: Mapped[str | None]
    conselho_numero: Mapped[str | None]
    conselho_uf: Mapped[str | None] = mapped_column(CHAR(2))
    status: Mapped[str] = mapped_column(server_default=text("'ativo'::text"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Crianca(Base):
    __tablename__ = "criancas"
    __table_args__ = (
        CheckConstraint("((cpf_cifrado IS NULL) = (cpf_indice IS NULL))", name="criancas_check"),
        CheckConstraint(
            "((status = 'inativa'::text) OR (data_encerramento IS NULL))", name="criancas_check1"
        ),
        CheckConstraint(
            (
                "((data_encerramento IS NULL) OR (data_inicio_atendimento IS NULL) "
                "OR (data_encerramento >= data_inicio_atendimento))"
            ),
            name="criancas_check2",
        ),
        CheckConstraint("(length(cpf_indice) = 32)", name="criancas_cpf_indice_check"),
        CheckConstraint(
            "((length(btrim(nome)) >= 2) AND (length(btrim(nome)) <= 200))",
            name="criancas_nome_check",
        ),
        CheckConstraint(
            (
                "(sexo = ANY (ARRAY['feminino'::text, 'masculino'::text, "
                "'intersexo'::text, 'nao_informado'::text]))"
            ),
            name="criancas_sexo_check",
        ),
        CheckConstraint(
            "(status = ANY (ARRAY['ativa'::text, 'inativa'::text]))", name="criancas_status_check"
        ),
        UniqueConstraint("clinica_id", "cpf_indice"),
        UniqueConstraint("clinica_id", "id"),
        Index("criancas_clinica_nome_idx", "clinica_id", text("lower(nome)")),
        Index(
            "criancas_clinica_status_idx",
            "clinica_id",
            "status",
            postgresql_where=text("(arquivada_em IS NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    nome: Mapped[str]
    nome_preferido: Mapped[str | None]
    data_nascimento: Mapped[date]
    sexo: Mapped[str] = mapped_column(server_default=text("'nao_informado'::text"))
    cpf_cifrado: Mapped[bytes | None]
    cpf_indice: Mapped[bytes | None]
    status: Mapped[str] = mapped_column(server_default=text("'ativa'::text"))
    data_inicio_atendimento: Mapped[date | None]
    data_encerramento: Mapped[date | None]
    motivo_encerramento: Mapped[str | None]
    arquivada_em: Mapped[datetime | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Responsavel(Base):
    __tablename__ = "responsaveis"
    __table_args__ = (
        CheckConstraint(
            "((cpf_cifrado IS NULL) = (cpf_indice IS NULL))", name="responsaveis_check"
        ),
        CheckConstraint("(length(cpf_indice) = 32)", name="responsaveis_cpf_indice_check"),
        CheckConstraint("(email = lower(email))", name="responsaveis_email_check"),
        CheckConstraint(
            "((length(btrim(nome)) >= 2) AND (length(btrim(nome)) <= 200))",
            name="responsaveis_nome_check",
        ),
        CheckConstraint(
            r"(telefone ~ '^\+?[0-9]{10,15}$'::text)", name="responsaveis_telefone_check"
        ),
        UniqueConstraint("clinica_id", "cpf_indice"),
        UniqueConstraint("clinica_id", "id"),
        UniqueConstraint("clinica_id", "usuario_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    nome: Mapped[str]
    email: Mapped[str | None]
    telefone: Mapped[str | None]
    cpf_cifrado: Mapped[bytes | None]
    cpf_indice: Mapped[bytes | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class CriancaResponsavel(Base):
    __tablename__ = "crianca_responsavel"
    __table_args__ = (
        CheckConstraint(
            "((parentesco <> 'outro'::text) OR (parentesco_descricao IS NOT NULL))",
            name="crianca_responsavel_check",
        ),
        CheckConstraint("((fim IS NULL) OR (fim >= inicio))", name="crianca_responsavel_check1"),
        CheckConstraint(
            (
                "(parentesco = ANY (ARRAY['mae'::text, 'pai'::text, 'avo'::text, "
                "'irmao'::text, 'tio'::text, 'tutor_legal'::text, 'guardiao'::text, "
                "'outro'::text]))"
            ),
            name="crianca_responsavel_parentesco_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "responsavel_id"],
            ["responsaveis.clinica_id", "responsaveis.id"],
        ),
        UniqueConstraint("clinica_id", "crianca_id", "responsavel_id"),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "crianca_responsavel_responsavel_idx",
            "clinica_id",
            "responsavel_id",
            postgresql_where=text("(fim IS NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    responsavel_id: Mapped[uuid.UUID]
    parentesco: Mapped[str]
    parentesco_descricao: Mapped[str | None]
    representante_legal: Mapped[bool] = mapped_column(server_default=text("false"))
    pode_acessar_portal: Mapped[bool] = mapped_column(server_default=text("false"))
    inicio: Mapped[date] = mapped_column(server_default=text("CURRENT_DATE"))
    fim: Mapped[date | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Consentimento(Base):
    __tablename__ = "consentimentos"
    __table_args__ = (
        CheckConstraint(
            ("((meio <> 'assinatura_digitalizada'::text) OR (evidencia_documento_id IS NOT NULL))"),
            name="consentimentos_check",
        ),
        CheckConstraint(
            "((revogado_em IS NULL) = (revogado_por_responsavel_id IS NULL))",
            name="consentimentos_check1",
        ),
        CheckConstraint(
            "((revogado_em IS NULL) OR (revogado_em >= concedido_em))", name="consentimentos_check2"
        ),
        CheckConstraint(
            ("(meio = ANY (ARRAY['assinatura_digitalizada'::text, 'aceite_eletronico'::text]))"),
            name="consentimentos_meio_check",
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
            ["clinica_id", "evidencia_documento_id"],
            ["documentos.clinica_id", "documentos.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "revogado_por_responsavel_id"],
            ["responsaveis.clinica_id", "responsaveis.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "termo_id", "finalidade"],
            [
                "termos_consentimento.clinica_id",
                "termos_consentimento.id",
                "termos_consentimento.finalidade",
            ],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "consentimentos_ativo_unico_idx",
            "clinica_id",
            "crianca_id",
            "responsavel_id",
            "finalidade",
            unique=True,
            postgresql_where=text("(revogado_em IS NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    responsavel_id: Mapped[uuid.UUID]
    termo_id: Mapped[uuid.UUID]
    finalidade: Mapped[str]
    meio: Mapped[str]
    concedido_em: Mapped[Agora]
    evidencia_documento_id: Mapped[uuid.UUID | None]
    ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    registrado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    revogado_em: Mapped[datetime | None]
    revogado_por_responsavel_id: Mapped[uuid.UUID | None]
    motivo_revogacao: Mapped[str | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class PerfilCrianca(Base):
    __tablename__ = "perfil_crianca"
    __table_args__ = (
        CheckConstraint(
            "((nivel_suporte IS NULL) = (nivel_suporte_fonte IS NULL))", name="perfil_crianca_check"
        ),
        CheckConstraint(
            (
                "((nivel_suporte_fonte = 'registrado_por_profissional'::text) = "
                "(nivel_suporte_profissional_id IS NOT NULL))"
            ),
            name="perfil_crianca_check1",
        ),
        CheckConstraint(
            "(comunicacao_tipo = ANY (ARRAY['verbal'::text, 'nao_verbal'::text]))",
            name="perfil_crianca_comunicacao_tipo_check",
        ),
        CheckConstraint(
            "((nivel_suporte >= 1) AND (nivel_suporte <= 3))",
            name="perfil_crianca_nivel_suporte_check",
        ),
        CheckConstraint(
            (
                "(nivel_suporte_fonte = ANY "
                "(ARRAY['informado_por_responsavel'::text, "
                "'registrado_por_profissional'::text]))"
            ),
            name="perfil_crianca_nivel_suporte_fonte_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "nivel_suporte_profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "crianca_id"),
        UniqueConstraint("clinica_id", "id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    nivel_suporte: Mapped[int | None] = mapped_column(SmallInteger)
    nivel_suporte_fonte: Mapped[str | None]
    nivel_suporte_profissional_id: Mapped[uuid.UUID | None]
    comunicacao_tipo: Mapped[str | None]
    comunicacao_descricao: Mapped[str | None]
    recursos_comunicacao: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'::text[]")
    )
    historico_desenvolvimento_cifrado: Mapped[bytes | None]
    atualizado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Diagnostico(Base):
    __tablename__ = "diagnosticos"
    __table_args__ = (
        CheckConstraint("((cid_codigo IS NULL) = (cid_versao IS NULL))", name="diagnosticos_check"),
        CheckConstraint(
            (
                "((fonte = 'registrado_por_profissional'::text) = "
                "(registrado_por_profissional_id IS NOT NULL))"
            ),
            name="diagnosticos_check1",
        ),
        CheckConstraint(
            (
                "((fonte <> 'informado_por_responsavel'::text) OR "
                "(registrado_por_profissional_id IS NULL))"
            ),
            name="diagnosticos_check2",
        ),
        CheckConstraint(
            r"(cid_codigo ~ '^[0-9A-Z]{3,4}(\.[0-9A-Z]{1,4})?$'::text)",
            name="diagnosticos_cid_codigo_check",
        ),
        CheckConstraint(
            "(cid_versao = ANY (ARRAY['CID-10'::text, 'CID-11'::text]))",
            name="diagnosticos_cid_versao_check",
        ),
        CheckConstraint(
            "((length(btrim(descricao)) >= 2) AND (length(btrim(descricao)) <= 500))",
            name="diagnosticos_descricao_check",
        ),
        CheckConstraint(
            (
                "(fonte = ANY (ARRAY['informado_por_responsavel'::text, "
                "'registrado_por_profissional'::text]))"
            ),
            name="diagnosticos_fonte_check",
        ),
        CheckConstraint(
            "(status = ANY (ARRAY['ativo'::text, 'inativo'::text]))",
            name="diagnosticos_status_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id", "informado_por_responsavel_id"],
            [
                "crianca_responsavel.clinica_id",
                "crianca_responsavel.crianca_id",
                "crianca_responsavel.responsavel_id",
            ],
            name="diagnosticos_clinica_id_crianca_id_informado_por_responsav_fkey",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "laudo_documento_id"],
            ["documentos.clinica_id", "documentos.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "registrado_por_profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "diagnosticos_crianca_idx",
            "clinica_id",
            "crianca_id",
            postgresql_where=text("(status = 'ativo'::text)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    descricao: Mapped[str]
    cid_versao: Mapped[str | None]
    cid_codigo: Mapped[str | None]
    fonte: Mapped[str]
    informado_por_responsavel_id: Mapped[uuid.UUID | None]
    registrado_por_profissional_id: Mapped[uuid.UUID | None]
    data_diagnostico: Mapped[date | None]
    laudo_documento_id: Mapped[uuid.UUID | None]
    status: Mapped[str] = mapped_column(server_default=text("'ativo'::text"))
    criado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class SensibilidadeSensorial(Base):
    __tablename__ = "sensibilidades_sensoriais"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(descricao)) >= 2) AND (length(btrim(descricao)) <= 1000))",
            name="sensibilidades_sensoriais_descricao_check",
        ),
        CheckConstraint(
            (
                "(sistema = ANY (ARRAY['auditivo'::text, 'visual'::text, "
                "'tatil'::text, 'olfativo'::text, 'gustativo'::text, "
                "'vestibular'::text, 'proprioceptivo'::text, 'interoceptivo'::text]))"
            ),
            name="sensibilidades_sensoriais_sistema_check",
        ),
        CheckConstraint(
            (
                "(tipo_resposta = ANY (ARRAY['hiper_responsivo'::text, "
                "'hipo_responsivo'::text, 'busca_sensorial'::text]))"
            ),
            name="sensibilidades_sensoriais_tipo_resposta_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("sensibilidades_crianca_idx", "clinica_id", "crianca_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    sistema: Mapped[str]
    tipo_resposta: Mapped[str]
    descricao: Mapped[str]
    o_que_ajuda: Mapped[str | None]
    destaque: Mapped[bool] = mapped_column(server_default=text("false"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Interesse(Base):
    __tablename__ = "interesses"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(descricao)) >= 2) AND (length(btrim(descricao)) <= 500))",
            name="interesses_descricao_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("interesses_crianca_idx", "clinica_id", "crianca_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    descricao: Mapped[str]
    observacao: Mapped[str | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class NecessidadeAdaptacao(Base):
    __tablename__ = "necessidades_adaptacao"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(descricao)) >= 2) AND (length(btrim(descricao)) <= 1000))",
            name="necessidades_adaptacao_descricao_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("necessidades_adaptacao_crianca_idx", "clinica_id", "crianca_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    descricao: Mapped[str]
    contexto: Mapped[str | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class EquipeCrianca(Base):
    __tablename__ = "equipe_crianca"
    __table_args__ = (
        CheckConstraint("((fim IS NULL) OR (fim >= inicio))", name="equipe_crianca_check"),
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
            "equipe_crianca_ativa_unica_idx",
            "clinica_id",
            "crianca_id",
            "profissional_id",
            unique=True,
            postgresql_where=text("(fim IS NULL)"),
        ),
        Index(
            "equipe_crianca_profissional_idx",
            "clinica_id",
            "profissional_id",
            postgresql_where=text("(fim IS NULL)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    profissional_id: Mapped[uuid.UUID]
    funcao: Mapped[str | None]
    inicio: Mapped[date] = mapped_column(server_default=text("CURRENT_DATE"))
    fim: Mapped[date | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
