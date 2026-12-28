"""Esquemas do cadastro da criança (espelham ``docs/api/openapi.yaml``)."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    field_validator,
    model_serializer,
)

from neurothay.nucleo.cifra import cpf_valido
from neurothay.nucleo.paginacao import Paginacao

Sexo = Literal["feminino", "masculino", "intersexo", "nao_informado"]
StatusCrianca = Literal["ativa", "inativa"]
Parentesco = Literal["mae", "pai", "avo", "irmao", "tio", "tutor_legal", "guardiao", "outro"]
Fonte = Literal["informado_por_responsavel", "registrado_por_profissional"]
TipoItem = Literal["sensibilidade", "interesse", "necessidade_adaptacao"]
Sistema = Literal[
    "auditivo",
    "visual",
    "tatil",
    "olfativo",
    "gustativo",
    "vestibular",
    "proprioceptivo",
    "interoceptivo",
]
TipoResposta = Literal["hiper_responsivo", "hipo_responsivo", "busca_sensorial"]

Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
TextoCurto = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
TextoLongo = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


def _cpf(valor: str) -> str:
    if not cpf_valido(valor):
        raise ValueError("CPF inválido")
    return valor


Cpf = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9]{11}$"),
    AfterValidator(_cpf),
    Field(json_schema_extra={"writeOnly": True}),
]
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(str.lower),
    Field(json_schema_extra={"format": "email"}),
]
Telefone = Annotated[str, StringConstraints(pattern=r"^\+?[0-9]{10,15}$")]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- Criança ----


class CriancaEntrada(Entrada):
    nome: Nome
    nome_preferido: TextoCurto | None = None
    data_nascimento: date
    sexo: Sexo = "nao_informado"
    cpf: Cpf | None = None
    data_inicio_atendimento: date | None = None


class CriancaAtualizacao(Entrada):
    nome: Nome | None = None
    nome_preferido: TextoCurto | None = None
    data_nascimento: date | None = None
    sexo: Sexo | None = None
    cpf: Cpf | None = None
    status: StatusCrianca | None = None
    data_encerramento: date | None = None
    motivo_encerramento: Annotated[str, StringConstraints(max_length=1000)] | None = None
    arquivada: bool | None = None


class Crianca(BaseModel):
    """Dados administrativos (todo perfil que vê a criança recebe só isto)."""

    id: uuid.UUID
    nome: str
    nome_preferido: str | None
    data_nascimento: date
    idade_anos: int
    sexo: Sexo
    cpf_final: str | None = Field(description="Só os 2 últimos dígitos, ex.: ***.***.***-45")
    status: StatusCrianca
    data_inicio_atendimento: date | None
    data_encerramento: date | None
    arquivada: bool


class PaginaCriancas(BaseModel):
    dados: list[Crianca]
    paginacao: Paginacao


# ---- Responsáveis ----


class ResponsavelEntrada(Entrada):
    nome: Nome | None = None
    email: Email | None = None
    telefone: Telefone | None = None
    cpf: Cpf | None = None


class Responsavel(BaseModel):
    id: uuid.UUID
    nome: str
    email: str | None
    telefone: str | None
    cpf_final: str | None
    tem_acesso_portal: bool


class CriancaResponsavelEntrada(Entrada):
    responsavel_id: uuid.UUID
    parentesco: Parentesco
    parentesco_descricao: TextoCurto | None = None
    representante_legal: bool
    pode_acessar_portal: bool = False


class VinculoResponsavelAtualizacao(Entrada):
    parentesco: Parentesco | None = None
    parentesco_descricao: TextoCurto | None = None
    representante_legal: bool | None = None
    pode_acessar_portal: bool | None = None
    fim: date | None = None


class CriancaResponsavel(BaseModel):
    id: uuid.UUID
    responsavel: Responsavel
    parentesco: Parentesco
    parentesco_descricao: str | None
    representante_legal: bool
    pode_acessar_portal: bool
    inicio: date
    fim: date | None


class ListaCriancaResponsaveis(BaseModel):
    dados: list[CriancaResponsavel]


# ---- Consentimento ----


class ConsentimentoEntrada(Entrada):
    responsavel_id: uuid.UUID
    termo_id: uuid.UUID
    evidencia_documento_id: uuid.UUID
    concedido_em: datetime | None = None


class RevogacaoEntrada(Entrada):
    motivo: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None
    responsavel_id: uuid.UUID | None = Field(
        default=None, description="Obrigatório quando registrado pela clínica"
    )


class TermoResumo(BaseModel):
    id: uuid.UUID
    finalidade: str
    versao: str


class Consentimento(BaseModel):
    id: uuid.UUID
    crianca_id: uuid.UUID
    responsavel_id: uuid.UUID
    termo: TermoResumo
    meio: Literal["assinatura_digitalizada", "aceite_eletronico"]
    concedido_em: datetime
    revogado_em: datetime | None
    motivo_revogacao: str | None


class ListaConsentimentos(BaseModel):
    dados: list[Consentimento]


# ---- Perfil clínico ----


class SemNulos(Entrada):
    """Campos opcionais sem nulo no contrato: ausentes na resposta em vez de ``null``."""

    @model_serializer(mode="wrap")
    def _sem_nulos(self, serializar: SerializerFunctionWrapHandler) -> dict[str, Any]:
        dados: dict[str, Any] = serializar(self)
        return {chave: valor for chave, valor in dados.items() if valor is not None}


class Marco(SemNulos):
    marco: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    idade_meses: int | None = Field(default=None, ge=0, le=300)
    observacao: TextoLongo | None = None


class HistoricoDesenvolvimento(SemNulos):
    """Anamnese; guardada cifrada (``perfil_crianca.historico_desenvolvimento_cifrado``)."""

    gestacao_e_nascimento: TextoLongo | None = None
    marcos: list[Marco] | None = Field(default=None, max_length=50)
    historico_escolar: TextoLongo | None = None
    atendimentos_anteriores: TextoLongo | None = None
    observacoes: TextoLongo | None = None


class PerfilClinicoEntrada(Entrada):
    nivel_suporte: int | None = Field(default=None, ge=1, le=3)
    nivel_suporte_fonte: Fonte | None = None
    comunicacao_tipo: Literal["verbal", "nao_verbal"] | None = None
    comunicacao_descricao: TextoLongo | None = None
    recursos_comunicacao: list[TextoCurto] = Field(default_factory=list, max_length=30)
    historico_desenvolvimento: HistoricoDesenvolvimento | None = None

    @field_validator("recursos_comunicacao")
    @classmethod
    def _sem_vazios(cls, valor: list[str]) -> list[str]:
        return [r for r in valor if r]


class DiagnosticoEntrada(Entrada):
    descricao: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)
    ]
    cid_versao: Literal["CID-10", "CID-11"] | None = None
    cid_codigo: (
        Annotated[str, StringConstraints(pattern=r"^[0-9A-Z]{3,4}(\.[0-9A-Z]{1,4})?$")] | None
    ) = None
    fonte: Fonte
    informado_por_responsavel_id: uuid.UUID | None = None
    data_diagnostico: date | None = None
    laudo_documento_id: uuid.UUID | None = None
    status: Literal["ativo", "inativo"] = "ativo"


class Diagnostico(BaseModel):
    id: uuid.UUID
    descricao: str
    cid_versao: Literal["CID-10", "CID-11"] | None
    cid_codigo: str | None
    fonte: Fonte
    informado_por_responsavel_id: uuid.UUID | None
    registrado_por_profissional_id: uuid.UUID | None
    data_diagnostico: date | None
    laudo_documento_id: uuid.UUID | None
    status: Literal["ativo", "inativo"]
    criado_em: datetime


class ItemPerfilEntrada(Entrada):
    tipo: TipoItem
    descricao: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)
    ]
    sistema: Sistema | None = Field(default=None, description="Só para sensibilidade")
    tipo_resposta: TipoResposta | None = Field(default=None, description="Só para sensibilidade")
    o_que_ajuda: TextoLongo | None = Field(default=None, description="Só para sensibilidade")
    destaque: bool | None = Field(
        default=None, description="Só para sensibilidade; aparece no topo do perfil"
    )
    contexto: TextoLongo | None = Field(
        default=None, description="Só para necessidade de adaptação"
    )
    observacao: TextoLongo | None = Field(default=None, description="Só para interesse")


class ItemPerfil(BaseModel):
    id: uuid.UUID
    tipo: TipoItem
    descricao: str
    sistema: Sistema | None = None
    tipo_resposta: TipoResposta | None = None
    o_que_ajuda: str | None = None
    destaque: bool | None = None
    contexto: str | None = None
    observacao: str | None = None


class PerfilClinico(BaseModel):
    crianca: Crianca
    nivel_suporte: int | None
    nivel_suporte_fonte: Fonte | None
    comunicacao_tipo: Literal["verbal", "nao_verbal"] | None
    comunicacao_descricao: str | None
    recursos_comunicacao: list[str]
    historico_desenvolvimento: HistoricoDesenvolvimento | None
    diagnosticos: list[Diagnostico]
    sensibilidades: list[ItemPerfil]
    interesses: list[ItemPerfil]
    necessidades_adaptacao: list[ItemPerfil]
    atualizado_em: datetime | None
