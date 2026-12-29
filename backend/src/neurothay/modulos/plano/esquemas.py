"""Esquemas do plano terapêutico (espelham ``docs/api/openapi.yaml``)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

StatusPlano = Literal["rascunho", "vigente", "substituido", "encerrado"]
Horizonte = Literal["curto", "medio", "longo"]
TipoMedida = Literal["escala", "percentual", "frequencia"]
StatusObjetivo = Literal["em_andamento", "alcancado", "suspenso", "reavaliar"]
TipoItem = Literal["estrategia", "adaptacao", "frequencia"]
Profissao = Literal[
    "psicologia",
    "fonoaudiologia",
    "terapia_ocupacional",
    "fisioterapia",
    "psicopedagogia",
    "analise_do_comportamento",
    "outra",
]

TextoObjetivo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)
]
TextoItem = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=2000)]
ContextoItem = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Rotulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PontoEscala = Annotated[int, Field(ge=0, le=100)]
Meta = Annotated[Decimal, Field(ge=0, le=99999, max_digits=7, decimal_places=2)]
Ordem = Annotated[int, Field(ge=0, le=32767)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- Entradas ----


class NovoRascunho(Entrada):
    copiar_vigente: bool = True


class AtualizacaoPlano(Entrada):
    data_proxima_revisao: date | None = None


class PublicacaoPlano(Entrada):
    vigente_desde: date
    data_proxima_revisao: date


class EncerramentoPlano(Entrada):
    vigente_ate: date


class ObjetivoEntrada(Entrada):
    area_id: uuid.UUID
    horizonte: Horizonte
    descricao: TextoObjetivo
    criterio_alcance: TextoObjetivo
    tipo_medida: TipoMedida
    escala_min: PontoEscala | None = None
    escala_max: PontoEscala | None = None
    escala_rotulos: dict[str, Rotulo] | None = Field(default=None, max_length=101)
    meta_valor: Meta | None = None
    profissional_responsavel_id: uuid.UUID | None = None
    habilidade_ids: list[uuid.UUID] = Field(default_factory=list, max_length=30)
    visivel_responsaveis: bool = False
    ordem: Ordem | None = None


class ObjetivoAtualizacao(Entrada):
    """Só os campos enviados mudam. Em plano vigente, só o acompanhamento (``status``,
    ``alcancado_em``, ``visivel_responsaveis``, ``ordem``); o resto é ``plano_nao_editavel``."""

    area_id: uuid.UUID | None = None
    horizonte: Horizonte | None = None
    descricao: TextoObjetivo | None = None
    criterio_alcance: TextoObjetivo | None = None
    tipo_medida: TipoMedida | None = None
    escala_min: PontoEscala | None = None
    escala_max: PontoEscala | None = None
    escala_rotulos: dict[str, Rotulo] | None = Field(default=None, max_length=101)
    meta_valor: Meta | None = None
    profissional_responsavel_id: uuid.UUID | None = None
    habilidade_ids: list[uuid.UUID] | None = Field(default=None, max_length=30)
    visivel_responsaveis: bool | None = None
    ordem: Ordem | None = None
    status: StatusObjetivo | None = None
    alcancado_em: date | None = None


class ItemPlanoEntrada(Entrada):
    tipo: TipoItem
    descricao: TextoItem | None = None
    objetivo_id: uuid.UUID | None = None
    contexto: ContextoItem | None = None
    profissao: Profissao | None = None
    profissional_id: uuid.UUID | None = None
    sessoes_por_semana: (
        Annotated[Decimal, Field(gt=0, le=20, max_digits=3, decimal_places=1)] | None
    ) = None
    duracao_minutos: Annotated[int, Field(ge=15, le=240)] | None = None


# ---- Saídas ----


class ItemPlano(BaseModel):
    id: uuid.UUID
    tipo: TipoItem
    descricao: str | None = None
    objetivo_id: uuid.UUID | None = None
    contexto: str | None = None
    profissao: Profissao | None = None
    profissional_id: uuid.UUID | None = None
    sessoes_por_semana: float | None = None
    duracao_minutos: int | None = None


class Objetivo(BaseModel):
    id: uuid.UUID
    objetivo_base_id: uuid.UUID
    area_id: uuid.UUID
    horizonte: Horizonte
    descricao: str
    criterio_alcance: str
    tipo_medida: TipoMedida
    escala_min: int | None
    escala_max: int | None
    escala_rotulos: dict[str, str] | None
    meta_valor: float | None
    profissional_responsavel_id: uuid.UUID | None
    habilidade_ids: list[uuid.UUID]
    visivel_responsaveis: bool
    ordem: int
    status: StatusObjetivo
    alcancado_em: date | None
    estrategias: list[ItemPlano]


class PlanoResumo(BaseModel):
    id: uuid.UUID
    versao: int
    status: StatusPlano
    plano_anterior_id: uuid.UUID | None
    vigente_desde: date | None
    vigente_ate: date | None
    data_proxima_revisao: date | None
    revisao_vencida: bool
    revisado_por: str | None
    revisado_em: datetime | None


class ListaPlanos(BaseModel):
    dados: list[PlanoResumo]


class Plano(PlanoResumo):
    crianca_id: uuid.UUID
    objetivos: list[Objetivo]
    estrategias_gerais: list[ItemPlano]
    adaptacoes: list[ItemPlano]
    frequencias: list[ItemPlano]
