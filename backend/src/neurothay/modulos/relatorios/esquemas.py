"""Esquemas dos relatórios de evolução (``docs/api/openapi.yaml``, seção Relatórios)."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    model_serializer,
)

from neurothay.modulos.sessoes.servico import Evolucao

StatusRelatorio = Literal["rascunho", "finalizado", "liberado_responsaveis"]
TipoSecao = Literal["texto", "objetivo", "frequencia", "habilidades"]
Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RelatorioEntrada(Entrada):
    titulo: Titulo
    periodo_inicio: date
    periodo_fim: date
    comparacao_inicio: date | None = None
    comparacao_fim: date | None = None


class Secao(Entrada):
    """Seção escrita pelo profissional; o sistema só monta os dados (sem interpretação)."""

    tipo: TipoSecao
    titulo: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    texto: Annotated[str, StringConstraints(max_length=20000)] | None = None
    objetivo_base_id: uuid.UUID | None = None
    incluir_grafico: bool | None = None

    @model_serializer(mode="wrap")
    def _sem_nulos(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Campos ausentes ficam fora da resposta (o contrato não os declara anuláveis).
        dados: dict[str, Any] = handler(self)
        return {chave: valor for chave, valor in dados.items() if valor is not None}


class ConteudoRelatorio(Entrada):
    secoes: list[Secao] = Field(max_length=100)


class RelatorioAtualizacao(Entrada):
    titulo: Titulo | None = None
    conteudo: ConteudoRelatorio | None = None


class RelatorioResumo(BaseModel):
    id: uuid.UUID
    titulo: str
    periodo_inicio: date
    periodo_fim: date
    status: StatusRelatorio
    autor_nome: str
    finalizado_em: datetime | None
    liberado_em: datetime | None
    pdf_disponivel: bool


class Relatorio(RelatorioResumo):
    crianca_id: uuid.UUID
    comparacao_inicio: date | None
    comparacao_fim: date | None
    conteudo: ConteudoRelatorio
    dados: Evolucao


class ListaRelatorios(BaseModel):
    dados: list[RelatorioResumo]
