"""Esquemas da família (visão da equipe) e do portal dos responsáveis (``docs/api/openapi.yaml``).

O portal tem esquemas próprios, só com o que pode ser mostrado ao responsável
(``docs/07_api.md``, seção 7.1): ``AgendamentoPortal`` não tem justificativa, sala nem quem
alterou o status; ``CriancaPortal`` não tem dados de cadastro.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from neurothay.nucleo.paginacao import Paginacao

StatusAtividade = Literal["rascunho", "publicada", "encerrada"]
Alcance = Literal["todos_responsaveis", "criancas_selecionadas"]
StatusAgendamento = Literal["agendado", "realizado", "falta", "cancelado"]
Parentesco = Literal["mae", "pai", "avo", "irmao", "tio", "tutor_legal", "guardiao", "outro"]
Profissao = Literal[
    "psicologia",
    "fonoaudiologia",
    "terapia_ocupacional",
    "fisioterapia",
    "psicopedagogia",
    "analise_do_comportamento",
    "outra",
]

Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
Instrucoes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=5000)]
Frequencia = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Corpo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=10000)]
TextoObservacao = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=5000)
]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- Atividades para casa ----


class AtividadeCasaEntrada(Entrada):
    titulo: Titulo
    instrucoes: Instrucoes
    frequencia_sugerida: Frequencia | None = None
    objetivo_id: uuid.UUID | None = None
    material_documento_id: uuid.UUID | None = None


class AtividadeCasaAtualizacao(Entrada):
    """Só os campos enviados mudam; ``status`` publica (fica visível no portal) ou encerra."""

    titulo: Titulo | None = None
    instrucoes: Instrucoes | None = None
    frequencia_sugerida: Frequencia | None = None
    objetivo_id: uuid.UUID | None = None
    material_documento_id: uuid.UUID | None = None
    status: StatusAtividade | None = None


class AtividadeCasa(BaseModel):
    id: uuid.UUID
    crianca_id: uuid.UUID
    titulo: str
    instrucoes: str
    frequencia_sugerida: str | None
    objetivo_id: uuid.UUID | None
    material_documento_id: uuid.UUID | None
    profissional_nome: str
    status: StatusAtividade
    publicada_em: datetime | None


class ListaAtividades(BaseModel):
    dados: list[AtividadeCasa]


# ---- Comunicados ----


class ComunicadoEntrada(Entrada):
    titulo: Titulo
    corpo: Corpo
    alcance: Alcance
    crianca_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)


class Comunicado(BaseModel):
    id: uuid.UUID
    titulo: str
    corpo: str
    alcance: Alcance
    crianca_ids: list[uuid.UUID]
    autor_nome: str
    publicado_em: datetime | None
    destinatarios: int
    lidos: int


class PaginaComunicados(BaseModel):
    dados: list[Comunicado]
    paginacao: Paginacao


class ComunicadoRecebido(BaseModel):
    id: uuid.UUID
    titulo: str
    corpo: str
    publicado_em: datetime
    crianca_id: uuid.UUID | None
    lido_em: datetime | None


class PaginaComunicadosRecebidos(BaseModel):
    dados: list[ComunicadoRecebido]
    paginacao: Paginacao


# ---- Observações dos responsáveis ----


class ObservacaoEntrada(Entrada):
    texto: TextoObservacao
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


# ---- Portal ----


class CriancaPortal(BaseModel):
    id: uuid.UUID
    nome: str
    nome_preferido: str | None
    parentesco: Parentesco
    representante_legal: bool


class ListaCriancasPortal(BaseModel):
    dados: list[CriancaPortal]


class AgendamentoPortal(BaseModel):
    id: uuid.UUID
    inicio: datetime
    fim: datetime
    status: StatusAgendamento
    profissional_nome: str
    profissao: Profissao


class ListaAgendamentosPortal(BaseModel):
    dados: list[AgendamentoPortal]


class Novidades(BaseModel):
    relatorios_novos: int
    atividades_novas: int
    comunicados_nao_lidos: int


class InicioPortal(BaseModel):
    crianca: CriancaPortal
    proxima_sessao: AgendamentoPortal | None
    novidades: Novidades
