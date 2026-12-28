"""Modelos do módulo ``ia``.

Espelham ``docs/banco/schema.sql`` (tipos, nulidade, chaves, restrições e índices); as
migrações em ``backend/migrations`` criam o banco, e ``alembic check`` garante que os dois
continuam iguais. Restrições CHECK estão no texto normalizado pelo PostgreSQL.
"""

import uuid
from datetime import datetime
from typing import Any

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


class IaSugestao(Base):
    __tablename__ = "ia_sugestoes"
    __table_args__ = (
        CheckConstraint(
            "((status = 'pendente'::text) = (decidido_em IS NULL))", name="ia_sugestoes_check"
        ),
        CheckConstraint(
            "((status = 'pendente'::text) = (decidido_por_profissional_id IS NULL))",
            name="ia_sugestoes_check1",
        ),
        CheckConstraint(
            "((status = 'editada'::text) = (conteudo_final_cifrado IS NOT NULL))",
            name="ia_sugestoes_check2",
        ),
        CheckConstraint(
            "((status = 'descartada'::text) = (motivo_descarte IS NOT NULL))",
            name="ia_sugestoes_check3",
        ),
        CheckConstraint(
            "(jsonb_typeof(referencias_entrada) = 'object'::text)",
            name="ia_sugestoes_referencias_entrada_check",
        ),
        CheckConstraint(
            (
                "(status = ANY (ARRAY['pendente'::text, 'aceita'::text, "
                "'editada'::text, 'descartada'::text]))"
            ),
            name="ia_sugestoes_status_check",
        ),
        CheckConstraint(
            (
                "(tipo = ANY (ARRAY['resumo_evolucao'::text, 'tendencia'::text, "
                "'rascunho_relatorio'::text, 'objetivo_reavaliar'::text, "
                "'consolidacao_multidisciplinar'::text]))"
            ),
            name="ia_sugestoes_tipo_check",
        ),
        ForeignKeyConstraint(
            ["clinica_id", "crianca_id"],
            ["criancas.clinica_id", "criancas.id"],
        ),
        ForeignKeyConstraint(
            ["clinica_id", "decidido_por_profissional_id"],
            ["profissionais.clinica_id", "profissionais.id"],
        ),
        UniqueConstraint("clinica_id", "id"),
        Index("ia_sugestoes_crianca_idx", "clinica_id", "crianca_id", "status"),
    )

    id: Mapped[UuidPk]
    clinica_id: Mapped[ClinicaId]
    crianca_id: Mapped[uuid.UUID]
    tipo: Mapped[str]
    solicitado_por_usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    referencias_entrada: Mapped[dict[str, Any]]
    provedor: Mapped[str]
    modelo: Mapped[str]
    versao_prompt: Mapped[str]
    conteudo_sugerido_cifrado: Mapped[bytes]
    status: Mapped[str] = mapped_column(server_default=text("'pendente'::text"))
    decidido_por_profissional_id: Mapped[uuid.UUID | None]
    decidido_em: Mapped[datetime | None]
    conteudo_final_cifrado: Mapped[bytes | None]
    motivo_descarte: Mapped[str | None]
    destino_tipo: Mapped[str | None]
    destino_id: Mapped[uuid.UUID | None]
    criado_em: Mapped[Agora]
    atualizado_em: Mapped[Agora]
