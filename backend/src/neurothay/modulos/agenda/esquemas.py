"""Esquemas da agenda (espelham ``docs/api/openapi.yaml``).

Instantes (``DataHora``) entram com fuso explícito (sem fuso: 422) e saem no fuso da clínica;
horas de disponibilidade e de séries (``HH:MM``) e datas são do horário local da clínica.
"""

import re
import uuid
from datetime import date, datetime, time
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

StatusAgendamento = Literal["agendado", "realizado", "falta", "cancelado"]
MotivoConflito = Literal["profissional_ocupado", "sala_ocupada"]
_PADRAO_HORA = r"^[0-2][0-9]:[0-5][0-9]$"


def _hora(valor: Any) -> time:
    if not isinstance(valor, str) or not re.fullmatch(_PADRAO_HORA, valor):
        raise ValueError("Use o formato HH:MM")
    try:
        return time.fromisoformat(valor)
    except ValueError as exc:
        raise ValueError("Hora inválida") from exc


# "HH:MM" (padrão do contrato), convertido em time.
HoraEntrada = Annotated[
    time,
    BeforeValidator(_hora),
    Field(json_schema_extra={"type": "string", "pattern": _PADRAO_HORA}),
]
Justificativa = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- Disponibilidade ----


class DisponibilidadeEntrada(Entrada):
    dia_semana: int = Field(ge=0, le=6, description="0 = domingo")
    hora_inicio: HoraEntrada
    hora_fim: HoraEntrada
    sala_id: uuid.UUID | None = None
    vigente_de: date | None = None
    vigente_ate: date | None = None


class Disponibilidade(BaseModel):
    id: uuid.UUID
    profissional_id: uuid.UUID
    dia_semana: int
    hora_inicio: str
    hora_fim: str
    sala_id: uuid.UUID | None
    vigente_de: date
    vigente_ate: date | None


class ListaDisponibilidades(BaseModel):
    dados: list[Disponibilidade]


# ---- Agendamento ----


class AgendamentoEntrada(Entrada):
    crianca_id: uuid.UUID
    profissional_id: uuid.UUID
    sala_id: uuid.UUID | None = None
    inicio: AwareDatetime
    fim: AwareDatetime


class RemarcacaoEntrada(Entrada):
    """Campos omitidos ficam como estão; só ``inicio`` desloca o ``fim`` (mesma duração)."""

    inicio: AwareDatetime | None = None
    fim: AwareDatetime | None = None
    sala_id: uuid.UUID | None = None
    profissional_id: uuid.UUID | None = None


class MudancaStatusAgendamento(Entrada):
    status: Literal["realizado", "falta", "cancelado"]
    falta_justificada: bool | None = Field(
        default=None, description="Obrigatório quando status = falta"
    )
    justificativa: Justificativa | None = Field(
        default=None, description="Obrigatória para cancelamento e falta justificada"
    )


class Referencia(BaseModel):
    id: uuid.UUID
    nome: str


class Agendamento(BaseModel):
    id: uuid.UUID
    crianca: Referencia
    profissional: Referencia
    sala: Referencia | None
    serie_id: uuid.UUID | None
    inicio: datetime
    fim: datetime
    status: StatusAgendamento
    falta_justificada: bool | None
    justificativa: str | None
    tem_sessao: bool


class ListaAgendamentos(BaseModel):
    dados: list[Agendamento]


class Conflito(BaseModel):
    """Item da extensão ``conflitos`` do problema ``conflito_agenda``."""

    agendamento_id: uuid.UUID
    inicio: datetime
    fim: datetime
    motivo: MotivoConflito


# ---- Séries ----


class SerieAgendamentoEntrada(Entrada):
    crianca_id: uuid.UUID
    profissional_id: uuid.UUID
    sala_id: uuid.UUID | None = None
    intervalo_semanas: int = Field(default=1, ge=1, le=4)
    dias_semana: list[Annotated[int, Field(ge=0, le=6)]] = Field(min_length=1, max_length=7)
    hora_inicio: HoraEntrada
    duracao_minutos: int = Field(ge=15, le=240)
    data_inicio: date
    data_fim: date | None = None

    @field_validator("dias_semana")
    @classmethod
    def _dias_unicos(cls, dias: list[int]) -> list[int]:
        if len(set(dias)) != len(dias):
            raise ValueError("Dia da semana repetido")
        return dias


class ConflitoSerie(BaseModel):
    inicio: datetime
    motivo: MotivoConflito


class SerieAgendamentoCriada(BaseModel):
    id: uuid.UUID
    gerada_ate: date | None
    ocorrencias_criadas: int
    conflitos: list[ConflitoSerie]


class EncerrarSerieEntrada(Entrada):
    a_partir_de: date
    justificativa: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)
    ]


class SerieEncerrada(BaseModel):
    ocorrencias_canceladas: int


# ---- Indicadores e Meu dia ----


class Periodo(BaseModel):
    de: date
    ate: date


class Faltas(BaseModel):
    total: int
    justificadas: int
    taxa: float = Field(description="faltas / (realizadas + faltas), de 0 a 1")


class IndicadorProfissional(BaseModel):
    profissional_id: uuid.UUID
    nome: str
    sessoes_realizadas: int
    faltas: int
    ocupacao: float


class Indicadores(BaseModel):
    periodo: Periodo
    sessoes_realizadas: int
    faltas: Faltas
    cancelamentos: int
    ocupacao_agenda: float = Field(
        description=(
            "Horas agendadas (agendado + realizado) dividido pelas horas disponíveis dos"
            " profissionais"
        )
    )
    pacientes_ativos: int
    planos_revisao_vencida: int
    por_profissional: list[IndicadorProfissional]


class PlanoRevisaoVencida(BaseModel):
    crianca_id: uuid.UUID
    crianca_nome: str
    plano_id: uuid.UUID
    data_proxima_revisao: date


class MeuDia(BaseModel):
    atendimentos_hoje: list[Agendamento]
    sessoes_pendentes: list[Agendamento]
    planos_revisao_vencida: list[PlanoRevisaoVencida]
