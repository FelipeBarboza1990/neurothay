"""Esquemas de entrada e saída do módulo de identidade (espelham ``docs/api/openapi.yaml``).

Entradas proíbem campos extras (sem *mass assignment*, ``docs/07_api.md`` seção 7.13).
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from neurothay.nucleo.paginacao import Paginacao

Perfil = Literal["gestor", "recepcao", "profissional", "responsavel"]
PerfilEquipe = Literal["gestor", "recepcao", "profissional"]
StatusVinculo = Literal["ativo", "suspenso", "encerrado"]
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(str.lower),
    Field(json_schema_extra={"format": "email"}),
]
Telefone = Annotated[str, StringConstraints(pattern=r"^\+?[0-9]{10,15}$")]
Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------- autenticação


class LoginEntrada(Entrada):
    email: Email
    senha: str = Field(max_length=128)


class Tokens(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"  # noqa: S105 - tipo do token, não segredo
    expires_in: Literal[900] = 900


class ContextoDisponivel(BaseModel):
    clinica_id: uuid.UUID
    clinica_nome: str
    perfis: list[Perfil]


class ResultadoLogin(BaseModel):
    etapa: Literal["concluido", "segundo_fator", "configurar_segundo_fator", "escolher_contexto"]
    desafio_2fa: str | None = None
    tokens: Tokens | None = None
    contextos: list[ContextoDisponivel] | None = None


class VerificarSegundoFatorEntrada(Entrada):
    desafio_2fa: str = Field(max_length=2000)
    codigo: str = Field(pattern=r"^([0-9]{6}|[A-Z0-9]{4}-[A-Z0-9]{4})$")


class Configuracao2fa(BaseModel):
    otpauth_uri: str


class Ativar2faEntrada(Entrada):
    codigo: str = Field(pattern=r"^[0-9]{6}$")


class Ativacao2fa(BaseModel):
    codigos_recuperacao: list[str]
    sessao: ResultadoLogin | None = None


class ContextoEntrada(Entrada):
    clinica_id: uuid.UUID
    perfil: Perfil


class EsqueciSenhaEntrada(Entrada):
    email: Email


class RedefinirSenhaEntrada(Entrada):
    token: str = Field(max_length=200)
    nova_senha: str = Field(min_length=12, max_length=128)


class ConsultaConvite(BaseModel):
    clinica_nome: str
    perfil: Perfil
    email_mascarado: str
    expira_em: datetime
    conta_existente: bool


class AceitarConviteEntrada(Entrada):
    token: str = Field(max_length=200)
    nome: Nome | None = None
    senha: str | None = Field(default=None, min_length=12, max_length=128)


class ContextoAtual(BaseModel):
    clinica_id: uuid.UUID | None
    perfil: Literal["gestor", "recepcao", "profissional", "responsavel", "operador"]
    profissional_id: uuid.UUID | None
    permissoes: list[str]


class UsuarioAtual(BaseModel):
    id: uuid.UUID
    nome: str
    email: str
    telefone: str | None
    dois_fatores_ativo: bool
    contexto_atual: ContextoAtual | None
    contextos: list[ContextoDisponivel]


class AtualizarUsuarioEntrada(Entrada):
    nome: Nome | None = None
    telefone: Telefone | None = None


# ---------------------------------------------------------------------------- equipe


class Vinculo(BaseModel):
    id: uuid.UUID
    usuario_id: uuid.UUID
    nome: str
    email: str
    perfil: Perfil
    status: StatusVinculo
    dois_fatores_ativo: bool
    inicio: datetime
    fim: datetime | None


class PaginaVinculos(BaseModel):
    dados: list[Vinculo]
    paginacao: Paginacao


class AlterarVinculoEntrada(Entrada):
    status: StatusVinculo


class ConviteEntrada(Entrada):
    email: Email
    perfil: Perfil
    profissional_id: uuid.UUID | None = None
    responsavel_id: uuid.UUID | None = None


class Convite(BaseModel):
    id: uuid.UUID
    email: str
    perfil: Perfil
    expira_em: datetime
    aceito_em: datetime | None
    revogado_em: datetime | None


class ListaConvites(BaseModel):
    dados: list[Convite]
