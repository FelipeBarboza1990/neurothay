"""Configuração da aplicação, lida de variáveis de ambiente com o prefixo ``NEUROTHAY_``."""

import os
from pathlib import Path
from typing import Annotated, Literal, Self

from fastapi import Request
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Ambiente = Literal["local", "teste", "homologacao", "producao"]
NivelLog = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

AMBIENTES_DESENVOLVIMENTO: frozenset[str] = frozenset({"local", "teste"})


class Config(BaseSettings):
    """Configuração imutável; nenhum valor sensível tem padrão no código."""

    model_config = SettingsConfigDict(env_prefix="NEUROTHAY_", frozen=True, extra="ignore")

    ambiente: Ambiente = "local"
    # URLs do SQLAlchemy, um login por papel do banco (docs/06_banco_de_dados.md, seção 6.3):
    # banco_url             login membro de neurothay_app (dados de clínica, sob RLS);
    # banco_url_auth        login membro de neurothay_auth (login, refresh, senha, convites);
    # banco_url_plataforma  login membro de neurothay_plataforma (painel do operador).
    banco_url: SecretStr
    banco_url_auth: SecretStr
    banco_url_plataforma: SecretStr
    # Limite, em segundos, para conectar e responder à checagem de prontidão.
    banco_timeout: float = Field(default=3.0, gt=0, le=30)
    # Origens aceitas pelo CORS, separadas por vírgula.
    cors_origens: Annotated[tuple[str, ...], NoDecode] = ("http://localhost:3000",)
    nivel_log: NivelLog = "INFO"
    # Endereço do frontend, usado nos links dos e-mails (convite, redefinição de senha).
    frontend_url: str = "http://localhost:3000"

    # Chave Ed25519 (PEM PKCS#8) que assina os access tokens. Sem ela, só em local/teste a
    # API gera uma chave efêmera (tokens deixam de valer a cada reinício).
    jwt_chave_privada: SecretStr | None = None
    # Chave AES-256 (32 bytes em base64) que cifra os segredos TOTP e protege os códigos de
    # recuperação. Sem ela, só em local/teste vale uma chave fixa de desenvolvimento.
    chave_totp: SecretStr | None = None
    # Chave mestra (32 bytes em base64) da cifra de campos por clínica (nucleo/cifra.py): CPF e
    # texto clínico livre. Sem ela, só em local/teste vale uma chave fixa de desenvolvimento.
    chave_campos: SecretStr | None = None

    # Argon2id (docs/05_arquitetura.md, seção 5.8): m=64 MiB, t=3, p=1.
    argon2_memoria_kib: int = Field(default=65536, ge=8192)
    argon2_iteracoes: int = Field(default=3, ge=1)
    # Consulta k-anônima à API Pwned Passwords ao definir senha (falha de rede não bloqueia).
    verificar_senhas_vazadas: bool = True

    # Redis dos limites de requisição; sem ele (só local/teste), contadores em memória.
    redis_url: SecretStr | None = None

    # SMTP (Mailpit no ambiente local; SES por SMTP em homologação e produção).
    smtp_host: str = "localhost"
    smtp_porta: int = 1025
    smtp_usuario: str | None = None
    smtp_senha: SecretStr | None = None
    smtp_starttls: bool = False
    # "log" (só local/teste): o worker escreve o e-mail (com o link) no log em vez de enviar.
    email_modo: Literal["smtp", "log"] = "smtp"
    email_remetente: str = "NeuroThay <nao-responda@neurothay.example>"

    # Armazenamento de arquivos (PDFs dos relatórios; docs/05_arquitetura.md, seção 5.10).
    # "s3": bucket privado (S3 na AWS; MinIO/Silo no Compose), download por URL assinada.
    # "local" (só local/teste): pasta em disco, download pela própria API (/v1/arquivos/...).
    armazenamento: Literal["s3", "local"] = "local"
    # Pasta do armazenamento local (padrão: propriedade pasta_arquivos).
    armazenamento_dir: Path | None = None
    # Endereço público da API, base das URLs de download do armazenamento local.
    api_url_publica: str = "http://localhost:8000"
    # Validade das URLs de download (5 minutos, docs/05_arquitetura.md, seção 5.10).
    url_assinada_segundos: int = Field(default=300, ge=30, le=3600)
    s3_bucket: str | None = None
    # Endpoint da API S3 usado pela API e pelo worker (vazio na AWS; http://minio:9000 no
    # Compose) e o endereço que vai nas URLs assinadas, alcançável pelo navegador
    # (http://localhost:9000 no Compose). Sem o público, vale o mesmo endpoint.
    s3_endpoint: str | None = None
    s3_endpoint_publico: str | None = None
    s3_regiao: str = "sa-east-1"
    # Sem chaves, o boto3 usa a credencial do ambiente (papel da tarefa no ECS).
    s3_chave_acesso: SecretStr | None = None
    s3_chave_secreta: SecretStr | None = None

    @field_validator("cors_origens", mode="before")
    @classmethod
    def _separar_origens(cls, valor: object) -> object:
        if isinstance(valor, str):
            return tuple(origem.strip() for origem in valor.split(",") if origem.strip())
        return valor

    @model_validator(mode="after")
    def _exigir_segredos_fora_do_desenvolvimento(self) -> Self:
        if self.armazenamento == "s3" and not self.s3_bucket:
            raise ValueError("NEUROTHAY_S3_BUCKET é obrigatório com NEUROTHAY_ARMAZENAMENTO=s3")
        if self.desenvolvimento:
            return self
        faltando = [
            nome
            for nome, valor in (
                ("NEUROTHAY_JWT_CHAVE_PRIVADA", self.jwt_chave_privada),
                ("NEUROTHAY_CHAVE_TOTP", self.chave_totp),
                ("NEUROTHAY_CHAVE_CAMPOS", self.chave_campos),
                ("NEUROTHAY_REDIS_URL", self.redis_url),
            )
            if valor is None
        ]
        if faltando:
            raise ValueError(f"obrigatório em {self.ambiente}: {', '.join(faltando)}")
        if self.email_modo != "smtp":
            raise ValueError(f"NEUROTHAY_EMAIL_MODO=log não é permitido em {self.ambiente}")
        if not self.smtp_starttls:
            raise ValueError(f"NEUROTHAY_SMTP_STARTTLS precisa ser verdadeiro em {self.ambiente}")
        if self.armazenamento != "s3":
            raise ValueError(f"NEUROTHAY_ARMAZENAMENTO precisa ser s3 em {self.ambiente}")
        return self

    @property
    def desenvolvimento(self) -> bool:
        return self.ambiente in AMBIENTES_DESENVOLVIMENTO

    @property
    def pasta_arquivos(self) -> Path:
        """Pasta do armazenamento local: ``NEUROTHAY_ARMAZENAMENTO_DIR`` ou, no Windows,
        ``%LOCALAPPDATA%\\NeuroThay\\arquivos`` (fora dele, ``~/.local/share/neurothay/...``)."""
        if self.armazenamento_dir is not None:
            return self.armazenamento_dir
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / "NeuroThay" / "arquivos"
        return Path.home() / ".local" / "share" / "neurothay" / "arquivos"

    @property
    def documentacao_publica(self) -> bool:
        """OpenAPI e Swagger UI ficam fora do ar em produção."""
        return self.ambiente != "producao"

    @property
    def cookie_seguro(self) -> bool:
        """``Secure`` no cookie de refresh, exceto no HTTP local (localhost:3000 -> :8000)."""
        return not self.desenvolvimento


def obter_config(request: Request) -> Config:
    """Dependência do FastAPI: a configuração recebida por ``criar_app``."""
    config: Config = request.app.state.config
    return config
