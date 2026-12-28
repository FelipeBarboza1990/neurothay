"""Esquemas do painel do operador da plataforma (espelham ``docs/api/openapi.yaml``)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from neurothay.nucleo.paginacao import Paginacao

StatusClinica = Literal["ativa", "suspensa", "encerrada"]
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(str.lower),
    Field(json_schema_extra={"format": "email"}),
]
_HORA = r"^[0-2][0-9]:[0-5][0-9]$"


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HorarioFuncionamento(Entrada):
    dia_semana: int = Field(ge=0, le=6)
    inicio: str = Field(pattern=_HORA)
    fim: str = Field(pattern=_HORA)


class ConfiguracoesClinica(Entrada):
    duracao_sessao_padrao_min: int | None = Field(default=None, ge=15, le=240)
    horario_funcionamento: list[HorarioFuncionamento] | None = None


class CriarClinicaEntrada(Entrada):
    nome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    razao_social: str | None = Field(default=None, max_length=200)
    cnpj: str | None = Field(default=None, pattern=r"^[0-9]{14}$")
    fuso_horario: str = Field(default="America/Sao_Paulo", max_length=64)
    encarregado_nome: str | None = Field(default=None, max_length=200)
    encarregado_email: Email | None = None
    configuracoes: ConfiguracoesClinica | None = None
    email_gestor: Email

    @field_validator("fuso_horario")
    @classmethod
    def _fuso_valido(cls, valor: str) -> str:
        try:
            ZoneInfo(valor)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Fuso horário desconhecido") from exc
        return valor


class AlterarStatusEntrada(Entrada):
    status: StatusClinica
    motivo: str = Field(min_length=5, max_length=500)


class Clinica(BaseModel):
    id: uuid.UUID
    nome: str
    razao_social: str | None
    cnpj: str | None
    status: StatusClinica
    fuso_horario: str
    encarregado_nome: str | None
    encarregado_email: str | None
    configuracoes: dict[str, Any]
    criado_em: datetime


class PaginaClinicas(BaseModel):
    dados: list[Clinica]
    paginacao: Paginacao


FinalidadeTermo = Literal[
    "atendimento_e_prontuario", "portal_responsaveis", "ia_apoio_profissional"
]


class TermoEntrada(Entrada):
    # ia_apoio_profissional é da fase 2: o contrato não deixa publicar esse termo agora.
    finalidade: Literal["atendimento_e_prontuario", "portal_responsaveis"]
    versao: str = Field(pattern=r"^[0-9]+(\.[0-9]+)*$", max_length=20)
    texto: str = Field(min_length=50, max_length=100_000)


class Termo(BaseModel):
    id: uuid.UUID
    finalidade: FinalidadeTermo
    versao: str
    texto: str
    texto_sha256: str = Field(description="SHA-256 do texto, em hexadecimal")
    publicado_em: datetime
    substituido_em: datetime | None


class ListaTermos(BaseModel):
    dados: list[Termo]
