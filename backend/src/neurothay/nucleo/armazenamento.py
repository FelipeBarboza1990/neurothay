"""Armazenamento de arquivos (``docs/05_arquitetura.md``, seção 5.10).

Dois drivers com a mesma interface (:class:`Armazenamento`):

* :class:`ArmazenamentoS3`: bucket privado (S3 na AWS, MinIO/Silo no Compose). O download é
  uma URL assinada de ``GET`` (5 minutos) direto ao bucket, com
  ``Content-Disposition: attachment``; o arquivo não passa pela API.
* :class:`ArmazenamentoLocal` (só local/teste, ``NEUROTHAY_ARMAZENAMENTO=local``): pasta em
  disco para quem roda no Windows sem Docker. O download passa pela API em
  ``GET /v1/arquivos/{token}``, com um token assinado (HMAC-SHA256) que vale o mesmo tempo da
  URL do S3 e só abre o objeto para o qual foi emitido.

Nos dois casos a URL só é gerada depois da checagem de permissão e da auditoria da rota que a
pede. Chave do objeto: ``clinicas/<clinica_id>/<uuid>`` (:func:`nova_chave`), nunca o nome
original do arquivo, que pode ter o nome da criança; os logs só levam a chave.
"""

import asyncio
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from neurothay.config import Config
from neurothay.nucleo.erros import ErroAplicacao, documentar_problema

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

_CHAVE_VALIDA: Final = re.compile(r"clinicas/[0-9a-f-]{36}/[0-9a-f-]{36}")
_NOME_SEGURO: Final = re.compile(r"[^A-Za-z0-9._-]")


class UrlAssinada(BaseModel):
    """URL temporária de download (esquema ``UrlAssinada`` do contrato)."""

    url: str
    metodo: Literal["GET", "PUT"] = "GET"
    expira_em: datetime
    cabecalhos: dict[str, str] = Field(default_factory=dict)


class ObjetoNaoEncontrado(LookupError):
    """A chave não existe no armazenamento."""


def nova_chave(clinica_id: uuid.UUID) -> str:
    """Chave de um objeto novo da clínica: ``clinicas/<clinica_id>/<uuid>``."""
    return f"clinicas/{clinica_id}/{uuid.uuid4()}"


def _validar_chave(chave: str) -> str:
    if not _CHAVE_VALIDA.fullmatch(chave):
        raise ValueError("chave de objeto fora do formato clinicas/<clinica_id>/<uuid>")
    return chave


def nome_download(nome: str) -> str:
    """Nome do arquivo baixado só com caracteres seguros num cabeçalho HTTP."""
    return _NOME_SEGURO.sub("-", nome)[:120] or "arquivo"


class Armazenamento(Protocol):
    async def gravar(self, chave: str, conteudo: bytes, *, tipo: str) -> None: ...

    async def ler(self, chave: str) -> bytes: ...

    async def remover(self, chave: str) -> None: ...

    def url_download(self, chave: str, *, nome_arquivo: str, tipo: str) -> UrlAssinada:
        """URL de ``GET`` válida por ``NEUROTHAY_URL_ASSINADA_SEGUNDOS``."""
        ...


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


@dataclass(frozen=True)
class Download:
    """O que um token válido do armazenamento local autoriza a baixar."""

    caminho: Path
    nome_arquivo: str
    tipo: str


class ArmazenamentoLocal:
    """Pasta em disco; o token de download é ``<carga em base64url>.<HMAC-SHA256>``."""

    def __init__(self, raiz: Path, chave_hmac: bytes, url_base: str, validade: int) -> None:
        self.raiz = raiz
        self._chave = hashlib.sha256(b"neurothay/armazenamento-local:" + chave_hmac).digest()
        self._url_base = url_base.rstrip("/")
        self._validade = validade

    def caminho(self, chave: str) -> Path:
        return self.raiz.joinpath(*_validar_chave(chave).split("/"))

    def _gravar(self, chave: str, conteudo: bytes) -> None:
        destino = self.caminho(chave)
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_name(f"{destino.name}.{uuid.uuid4().hex}.tmp")
        temporario.write_bytes(conteudo)
        os.replace(temporario, destino)  # gravação atômica: nunca um arquivo pela metade

    async def gravar(self, chave: str, conteudo: bytes, *, tipo: str) -> None:
        await asyncio.to_thread(self._gravar, chave, conteudo)

    def _ler(self, chave: str) -> bytes:
        try:
            return self.caminho(chave).read_bytes()
        except FileNotFoundError as exc:
            raise ObjetoNaoEncontrado(chave) from exc

    async def ler(self, chave: str) -> bytes:
        return await asyncio.to_thread(self._ler, chave)

    async def remover(self, chave: str) -> None:
        await asyncio.to_thread(self.caminho(chave).unlink, missing_ok=True)

    def _assinar(self, carga: bytes) -> str:
        return _b64(hmac.new(self._chave, carga, hashlib.sha256).digest())

    def url_download(self, chave: str, *, nome_arquivo: str, tipo: str) -> UrlAssinada:
        expira = int(time.time()) + self._validade
        carga = json.dumps(
            {"k": _validar_chave(chave), "e": expira, "n": nome_download(nome_arquivo), "t": tipo},
            separators=(",", ":"),
        ).encode()
        token = f"{_b64(carga)}.{self._assinar(carga)}"
        return UrlAssinada(
            url=f"{self._url_base}/v1/arquivos/{token}",
            expira_em=datetime.fromtimestamp(expira, UTC),
        )

    def abrir(self, token: str, *, agora: float | None = None) -> Download:
        """Confere assinatura, validade e existência; qualquer falha é 404."""
        carga_b64, _, assinatura = token.partition(".")
        try:
            carga = _de_b64(carga_b64)
        except (binascii.Error, ValueError) as exc:
            raise ErroAplicacao(404) from exc
        if not hmac.compare_digest(assinatura.encode(), self._assinar(carga).encode()):
            raise ErroAplicacao(404)
        dados: dict[str, Any] = json.loads(carga)
        if (agora if agora is not None else time.time()) >= dados["e"]:
            raise ErroAplicacao(404)
        caminho = self.caminho(dados["k"])
        if not caminho.is_file():
            raise ErroAplicacao(404)
        return Download(caminho=caminho, nome_arquivo=dados["n"], tipo=dados["t"])


class ArmazenamentoS3:
    """Bucket S3 (ou compatível). O boto3 é síncrono: as chamadas de rede vão para uma thread;
    assinar a URL é só cálculo local."""

    def __init__(self, config: Config) -> None:
        import boto3  # só quem usa S3 paga a importação
        from botocore.config import Config as ConfigBoto

        assert config.s3_bucket is not None  # noqa: S101 - validado na Config
        self.bucket = config.s3_bucket
        self._validade = config.url_assinada_segundos
        credenciais: dict[str, Any] = {"region_name": config.s3_regiao}
        if config.s3_chave_acesso is not None and config.s3_chave_secreta is not None:
            credenciais["aws_access_key_id"] = config.s3_chave_acesso.get_secret_value()
            credenciais["aws_secret_access_key"] = config.s3_chave_secreta.get_secret_value()
        # Endereço por caminho (http://host/bucket/chave): o MinIO local não tem DNS por bucket.
        estilo = ConfigBoto(signature_version="s3v4", s3={"addressing_style": "path"})
        self._cliente: S3Client = boto3.client(
            "s3", endpoint_url=config.s3_endpoint, config=estilo, **credenciais
        )
        self._assinador: S3Client = boto3.client(
            "s3",
            endpoint_url=config.s3_endpoint_publico or config.s3_endpoint,
            config=estilo,
            **credenciais,
        )

    async def gravar(self, chave: str, conteudo: bytes, *, tipo: str) -> None:
        await asyncio.to_thread(
            self._cliente.put_object,
            Bucket=self.bucket,
            Key=_validar_chave(chave),
            Body=conteudo,
            ContentType=tipo,
        )

    async def ler(self, chave: str) -> bytes:
        def ler() -> bytes:
            try:
                resposta = self._cliente.get_object(Bucket=self.bucket, Key=_validar_chave(chave))
            except self._cliente.exceptions.NoSuchKey as exc:
                raise ObjetoNaoEncontrado(chave) from exc
            return resposta["Body"].read()

        return await asyncio.to_thread(ler)

    async def remover(self, chave: str) -> None:
        await asyncio.to_thread(
            self._cliente.delete_object, Bucket=self.bucket, Key=_validar_chave(chave)
        )

    def url_download(self, chave: str, *, nome_arquivo: str, tipo: str) -> UrlAssinada:
        expira = int(time.time()) + self._validade
        url = self._assinador.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": _validar_chave(chave),
                "ResponseContentDisposition": (
                    f'attachment; filename="{nome_download(nome_arquivo)}"'
                ),
                "ResponseContentType": tipo,
            },
            ExpiresIn=self._validade,
        )
        return UrlAssinada(url=url, expira_em=datetime.fromtimestamp(expira, UTC))


def criar_armazenamento(config: Config, chave_hmac: bytes) -> Armazenamento:
    """Driver da configuração. ``chave_hmac`` assina os tokens do armazenamento local."""
    if config.armazenamento == "s3":
        return ArmazenamentoS3(config)
    return ArmazenamentoLocal(
        config.pasta_arquivos, chave_hmac, config.api_url_publica, config.url_assinada_segundos
    )


def obter_armazenamento(request: Request) -> Armazenamento:
    """Dependência do FastAPI: o armazenamento criado por ``criar_app``."""
    armazenamento: Armazenamento = request.app.state.armazenamento
    return armazenamento


# ---- Download do armazenamento local ----

router_arquivos = APIRouter()


@router_arquivos.get(
    "/arquivos/{token}",
    tags=["Documentos"],
    operation_id="baixarArquivo",
    summary="Download pelo armazenamento em disco (ambiente local sem S3)",
    response_class=FileResponse,
    responses={
        200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}},
        "4XX": documentar_problema("Token inválido, adulterado ou expirado"),
    },
)
async def baixar_arquivo(token: str, request: Request) -> FileResponse:
    armazenamento = obter_armazenamento(request)
    if not isinstance(armazenamento, ArmazenamentoLocal):
        raise ErroAplicacao(404)
    download = armazenamento.abrir(token)
    return FileResponse(
        download.caminho,
        media_type=download.tipo,
        filename=download.nome_arquivo,
        headers={"Cache-Control": "private, no-store"},
    )
