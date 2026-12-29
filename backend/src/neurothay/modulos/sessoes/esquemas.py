"""Esquemas de sessões, observações dos profissionais e evolução (``docs/api/openapi.yaml``)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from neurothay.nucleo.paginacao import Paginacao

StatusSessao = Literal["rascunho", "finalizada", "invalidada"]
TipoMedida = Literal["escala", "percentual", "frequencia"]
StatusObjetivo = Literal["em_andamento", "alcancado", "suspenso", "reavaliar"]
Profissao = Literal[
    "psicologia",
    "fonoaudiologia",
    "terapia_ocupacional",
    "fisioterapia",
    "psicopedagogia",
    "analise_do_comportamento",
    "outra",
]

Atividade = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
TextoSessao = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)]
TextoMotivo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1000)
]
ObservacaoMedida = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MedidaEntrada(Entrada):
    objetivo_id: uuid.UUID
    valor: Annotated[Decimal, Field(ge=0, le=99999, max_digits=7, decimal_places=2)] | None = None
    acertos: Annotated[int, Field(ge=0, le=100000)] | None = None
    tentativas: Annotated[int, Field(ge=1, le=100000)] | None = None
    observacao: ObservacaoMedida | None = None


class SessaoEntrada(Entrada):
    agendamento_id: uuid.UUID
    atividades: list[Atividade] = Field(default_factory=list, max_length=30)
    medidas: list[MedidaEntrada] = Field(max_length=50)
    observacoes: TextoSessao | None = None
    finalizar: bool = True


class SessaoAtualizacao(Entrada):
    atividades: list[Atividade] | None = Field(default=None, max_length=30)
    medidas: list[MedidaEntrada] | None = Field(default=None, max_length=50)
    observacoes: TextoSessao | None = None
    motivo_alteracao: TextoMotivo | None = None


class MotivoEntrada(Entrada):
    motivo: TextoMotivo


class Medida(BaseModel):
    objetivo_id: uuid.UUID
    valor: float
    acertos: int | None
    tentativas: int | None
    observacao: str | None
    objetivo_descricao: str
    tipo_medida: TipoMedida


class Sessao(BaseModel):
    id: uuid.UUID
    agendamento_id: uuid.UUID
    crianca_id: uuid.UUID
    profissional_id: uuid.UUID
    profissional_nome: str
    profissao: Profissao
    realizada_em: AwareDatetime
    atividades: list[str]
    medidas: list[Medida]
    observacoes: str | None
    status: StatusSessao
    finalizada_em: datetime | None
    motivo_invalidacao: str | None


class PaginaSessoes(BaseModel):
    dados: list[Sessao]
    paginacao: Paginacao


# ---- Observações dos profissionais ----


class ObservacaoEntrada(Entrada):
    texto: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=5000)]
    data_referencia: date | None = None


class AutorObservacao(BaseModel):
    nome: str
    tipo: Literal["profissional", "responsavel"]
    profissao: Profissao | None
    profissional_id: uuid.UUID | None


class Observacao(BaseModel):
    id: uuid.UUID
    crianca_id: uuid.UUID
    autor: AutorObservacao
    texto: str
    data_referencia: date
    criado_em: datetime
    invalidada_em: datetime | None


class PaginaObservacoes(BaseModel):
    dados: list[Observacao]
    paginacao: Paginacao


# ---- Evolução ----


class Periodo(BaseModel):
    de: date
    ate: date


class PontoSerie(BaseModel):
    data: date
    valor: float
    sessao_id: uuid.UUID


class ObjetivoEvolucao(BaseModel):
    objetivo_base_id: uuid.UUID
    objetivo_id: uuid.UUID
    descricao: str
    area_id: uuid.UUID
    area: str
    tipo_medida: TipoMedida
    escala_min: int | None
    escala_max: int | None
    meta_valor: float | None
    status: StatusObjetivo
    serie: list[PontoSerie]
    media_periodo: float | None
    media_comparacao: float | None
    delta: float | None


class HabilidadeEvolucao(BaseModel):
    habilidade_id: uuid.UUID
    nome: str
    serie: list[PontoSerie]
    media_periodo: float | None
    media_comparacao: float | None
    delta: float | None


class FrequenciaEvolucao(BaseModel):
    previstas: int
    realizadas: int
    faltas: int
    canceladas: int
    taxa_presenca: float | None


class ContagemObjetivos(BaseModel):
    em_andamento: int
    alcancado: int
    suspenso: int
    reavaliar: int


class Evolucao(BaseModel):
    periodo: Periodo
    comparacao: Periodo | None
    objetivos: list[ObjetivoEvolucao]
    habilidades: list[HabilidadeEvolucao]
    frequencia: FrequenciaEvolucao
    contagem_objetivos: ContagemObjetivos
