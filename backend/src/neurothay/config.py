"""Configuração da aplicação, lida de variáveis de ambiente com o prefixo ``NEUROTHAY_``."""

from typing import Annotated, Literal

from fastapi import Request
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Ambiente = Literal["local", "teste", "homologacao", "producao"]
NivelLog = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Config(BaseSettings):
    """Configuração imutável; nenhum valor sensível tem padrão no código."""

    model_config = SettingsConfigDict(env_prefix="NEUROTHAY_", frozen=True, extra="ignore")

    ambiente: Ambiente = "local"
    # URL do SQLAlchemy do login da API (membro de neurothay_app, nunca o dono do esquema), ex.:
    # postgresql+psycopg://neurothay_api:senha@host:5432/neurothay.
    banco_url: SecretStr
    # Limite, em segundos, para conectar e responder à checagem de prontidão.
    banco_timeout: float = Field(default=3.0, gt=0, le=30)
    # Origens aceitas pelo CORS, separadas por vírgula.
    cors_origens: Annotated[tuple[str, ...], NoDecode] = ("http://localhost:3000",)
    nivel_log: NivelLog = "INFO"

    @field_validator("cors_origens", mode="before")
    @classmethod
    def _separar_origens(cls, valor: object) -> object:
        if isinstance(valor, str):
            return tuple(origem.strip() for origem in valor.split(",") if origem.strip())
        return valor

    @property
    def documentacao_publica(self) -> bool:
        """OpenAPI e Swagger UI ficam fora do ar em produção."""
        return self.ambiente != "producao"


def obter_config(request: Request) -> Config:
    """Dependência do FastAPI: a configuração recebida por ``criar_app``."""
    config: Config = request.app.state.config
    return config
