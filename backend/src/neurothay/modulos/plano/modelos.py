"""Modelos do módulo ``plano``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    SmallInteger,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from neurothay.nucleo.modelos import Agora, Base, ClinicaId, UuidPk


class PlanoTerapeutico(Base):
    __tablename__ = "planos_terapeuticos"
    __table_args__ = (
        CheckConstraint(
            (
                "((status = 'rascunho'::text) OR ((vigente_desde IS NOT NULL) AND "
                "(data_proxima_revisao IS NOT NULL) AND "
                "(revisado_por_profissional_id IS NOT NULL) AND (revisado_em IS NOT "
                "NULL)))"
            ),
            name="planos_terapeuticos_check",
        ),
        CheckConstraint(
            (
                "((status = ANY (ARRAY['substituido'::text, 'encerrado'::text])) = "
                "(vigente_ate IS NOT NULL))"
            ),
            name="planos_terapeuticos_check1",
        ),
        CheckConstraint(
            "((vigente_ate IS NULL) OR (vigente_ate >= vigente_desde))",
            name="planos_terapeuticos_check2",
        ),
        CheckConstraint(
            (
                "((data_proxima_revisao IS NULL) OR (vigente_desde IS NULL) OR "
                "(data_proxima_revisao > vigente_desde))"
            ),
            name="planos_terapeuticos_check3",
        ),
        CheckConstraint(
            (
                "(status = ANY (ARRAY['rascunho'::text, 'vigente'::text, "
                "'substituido'::text, 'encerrado'::text]))"
            ),
            name="planos_terapeuticos_status_check",
        ),
        CheckConstraint("(versao > 0)", name="planos_terapeuticos_versao_check"),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "plano_anterior_id", "crianca_id"],
            [
                "planos_terapeuticos.clinica_id",
                "planos_terapeuticos.id",
                "planos_terapeuticos.crianca_id",
            ],
            name="planos_terapeuticos_clinica_id_plano_anterior_id_crianca_i_fkey",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "revisado_por_profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
            name="planos_terapeuticos_clinica_id_revisado_por_profissional_i_fkey",
        ),
        UniqueConstraint("clinica_id", "crianca_id", "versao"),
        UniqueConstraint("clinica_id", "id", "crianca_id"),
        UniqueConstraint("clinica_id", "id"),
        Index(
            "planos_rascunho_unico_idx",
            "clinica_id",
            "crianca_id",
            unique=True,
            postgresql_where=text("(status = 'rascunho'::text)"),
        ),
        Index(
            "planos_revisao_idx",
            "clinica_id",
            "data_proxima_revisao",
            postgresql_where=text("(status = 'vigente'::text)"),
        ),
        Index(
            "planos_vigente_unico_idx",
            "clinica_id",
            "crianca_id",
            unique=True,
            postgresql_where=text("(status = 'vigente'::text)"),
        ),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    versao: Mapped[int]
    status: Mapped[str] = mapped_column(server_default=text("'rascunho'::text"))
    plano_anterior_id: Mapped[uuid.UUID | None]
    vigente_desde: Mapped[date | None]
    vigente_ate: Mapped[date | None]
    data_proxima_revisao: Mapped[date | None]
    revisado_por_profissional_id: Mapped[uuid.UUID | None]
    revisado_em: Mapped[datetime | None]
    criado_por_usuario_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class PlanoFrequencia(Base):
    __tablename__ = "plano_frequencias"
    __table_args__ = (
        CheckConstraint(
            "((duracao_minutos >= 15) AND (duracao_minutos <= 240))",
            name="plano_frequencias_duracao_minutos_check",
        ),
        CheckConstraint(
            (
                "(profissao = ANY (ARRAY['psicologia'::text, 'fonoaudiologia'::text, "
                "'terapia_ocupacional'::text, 'fisioterapia'::text, "
                "'psicopedagogia'::text, 'analise_do_comportamento'::text, "
                "'outra'::text]))"
            ),
            name="plano_frequencias_profissao_check",
        ),
        CheckConstraint(
            ("((sessoes_por_semana > (0)::numeric) AND (sessoes_por_semana <= (20)::numeric))"),
            name="plano_frequencias_sessoes_por_semana_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "plano_id"],
            ["planos_terapeuticos.clinica_id", "planos_terapeuticos.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("plano_frequencias_plano_idx", "clinica_id", "plano_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    plano_id: Mapped[uuid.UUID]
    profissao: Mapped[str]
    profissional_id: Mapped[uuid.UUID | None]
    sessoes_por_semana: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    duracao_minutos: Mapped[int] = mapped_column(SmallInteger)
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class Objetivo(Base):
    __tablename__ = "objetivos"
    __table_args__ = (
        CheckConstraint(
            (
                "((tipo_medida <> 'escala'::text) OR ((escala_min IS NOT NULL) AND "
                "(escala_max IS NOT NULL) AND (escala_min < escala_max)))"
            ),
            name="objetivos_check",
        ),
        CheckConstraint(
            (
                "((tipo_medida = 'escala'::text) OR ((escala_min IS NULL) AND "
                "(escala_max IS NULL) AND (escala_rotulos IS NULL)))"
            ),
            name="objetivos_check1",
        ),
        CheckConstraint(
            (
                "((tipo_medida <> 'percentual'::text) OR (meta_valor IS NULL) OR "
                "((meta_valor >= (0)::numeric) AND (meta_valor <= (100)::numeric)))"
            ),
            name="objetivos_check2",
        ),
        CheckConstraint(
            (
                "((tipo_medida <> 'escala'::text) OR (meta_valor IS NULL) OR "
                "((meta_valor >= (escala_min)::numeric) AND (meta_valor <= "
                "(escala_max)::numeric)))"
            ),
            name="objetivos_check3",
        ),
        CheckConstraint(
            "((status <> 'alcancado'::text) OR (alcancado_em IS NOT NULL))", name="objetivos_check4"
        ),
        CheckConstraint(
            (
                "((length(btrim(criterio_alcance)) >= 5) AND "
                "(length(btrim(criterio_alcance)) <= 2000))"
            ),
            name="objetivos_criterio_alcance_check",
        ),
        CheckConstraint(
            "((length(btrim(descricao)) >= 5) AND (length(btrim(descricao)) <= 2000))",
            name="objetivos_descricao_check",
        ),
        CheckConstraint(
            ("((escala_rotulos IS NULL) OR (jsonb_typeof(escala_rotulos) = 'object'::text))"),
            name="objetivos_escala_rotulos_check",
        ),
        CheckConstraint(
            "(horizonte = ANY (ARRAY['curto'::text, 'medio'::text, 'longo'::text]))",
            name="objetivos_horizonte_check",
        ),
        CheckConstraint(
            "((meta_valor IS NULL) OR (meta_valor >= (0)::numeric))",
            name="objetivos_meta_valor_check",
        ),
        CheckConstraint(
            (
                "(status = ANY (ARRAY['em_andamento'::text, 'alcancado'::text, "
                "'suspenso'::text, 'reavaliar'::text]))"
            ),
            name="objetivos_status_check",
        ),
        CheckConstraint(
            ("(tipo_medida = ANY (ARRAY['escala'::text, 'percentual'::text, 'frequencia'::text]))"),
            name="objetivos_tipo_medida_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "area_id"],
            ["areas.clinica_id", "areas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "objetivo_base_id", "crianca_id"],
            ["objetivos.clinica_id", "objetivos.id", "objetivos.crianca_id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "plano_id", "crianca_id"],
            [
                "planos_terapeuticos.clinica_id",
                "planos_terapeuticos.id",
                "planos_terapeuticos.crianca_id",
            ],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "profissional_responsavel_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "id", "crianca_id"),
        UniqueConstraint("clinica_id", "id"),
        UniqueConstraint("clinica_id", "plano_id", "id"),
        UniqueConstraint("clinica_id", "plano_id", "objetivo_base_id"),
        Index("objetivos_base_idx", "clinica_id", "objetivo_base_id"),
        Index("objetivos_crianca_idx", "clinica_id", "crianca_id", "status"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    plano_id: Mapped[uuid.UUID]
    crianca_id: Mapped[uuid.UUID]
    objetivo_base_id: Mapped[uuid.UUID]
    area_id: Mapped[uuid.UUID]
    horizonte: Mapped[str]
    descricao: Mapped[str]
    criterio_alcance: Mapped[str]
    tipo_medida: Mapped[str]
    escala_min: Mapped[int | None] = mapped_column(SmallInteger)
    escala_max: Mapped[int | None] = mapped_column(SmallInteger)
    # Sem rótulos é NULL do SQL (não o JSON null), como pedem os CHECKs da medida.
    escala_rotulos: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    meta_valor: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    status: Mapped[str] = mapped_column(server_default=text("'em_andamento'::text"))
    alcancado_em: Mapped[date | None]
    profissional_responsavel_id: Mapped[uuid.UUID | None]
    visivel_responsaveis: Mapped[bool] = mapped_column(server_default=text("false"))
    ordem: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class ObjetivoHabilidade(Base):
    __tablename__ = "objetivo_habilidades"
    __table_args__ = (
        ForeignKeyConstraint(
            ["clinica_id", "habilidade_id"],
            ["habilidades.clinica_id", "habilidades.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "objetivo_id"],
            ["objetivos.clinica_id", "objetivos.id"],
        ),
        UniqueConstraint("clinica_id", "objetivo_id", "habilidade_id"),
        Index("objetivo_habilidades_habilidade_idx", "clinica_id", "habilidade_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    objetivo_id: Mapped[uuid.UUID]
    habilidade_id: Mapped[uuid.UUID]
    criado_em: Mapped[Agora]


class Estrategia(Base):
    __tablename__ = "estrategias"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(descricao)) >= 2) AND (length(btrim(descricao)) <= 2000))",
            name="estrategias_descricao_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "plano_id"],
            ["planos_terapeuticos.clinica_id", "planos_terapeuticos.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "plano_id", "objetivo_id"],
            ["objetivos.clinica_id", "objetivos.plano_id", "objetivos.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("estrategias_plano_idx", "clinica_id", "plano_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    plano_id: Mapped[uuid.UUID]
    objetivo_id: Mapped[uuid.UUID | None]
    descricao: Mapped[str]
    ordem: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]


class PlanoAdaptacao(Base):
    __tablename__ = "plano_adaptacoes"
    __table_args__ = (
        CheckConstraint(
            "((length(btrim(descricao)) >= 2) AND (length(btrim(descricao)) <= 2000))",
            name="plano_adaptacoes_descricao_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "plano_id"],
            ["planos_terapeuticos.clinica_id", "planos_terapeuticos.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("plano_adaptacoes_plano_idx", "clinica_id", "plano_id"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    plano_id: Mapped[uuid.UUID]
    descricao: Mapped[str]
    contexto: Mapped[str | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
