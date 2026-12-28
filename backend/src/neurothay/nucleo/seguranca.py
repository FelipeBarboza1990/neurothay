"""Primitivas de segurança da autenticação (``docs/05_arquitetura.md``, seção 5.8).

* senhas: Argon2id (``argon2-cffi``), política de 12 caracteres e consulta k-anônima à API
  Pwned Passwords (só os 5 primeiros caracteres do SHA-1 saem da API);
* access token: JWT Ed25519 (``EdDSA``) com ``kid``, 15 minutos;
* tokens opacos (refresh, convite, redefinição de senha): 256 bits aleatórios, e no banco só
  o SHA-256 (32 bytes);
* TOTP (RFC 6238, ``pyotp``): segredo cifrado com AES-256-GCM; códigos de recuperação de uso
  único guardados como HMAC-SHA256 com chave do servidor.
"""

import asyncio
import base64
import hashlib
import hmac
import os
import secrets
import time
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final

import httpx
import jwt
import pyotp
import structlog
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from neurothay.config import Config

_log = structlog.stdlib.get_logger("neurothay.seguranca")

EMISSOR: Final = "neurothay"
DURACAO_ACCESS_S: Final = 900
DURACAO_DESAFIO_S: Final = 300
TAMANHO_MINIMO_SENHA: Final = 12
QUANTIDADE_CODIGOS_RECUPERACAO: Final = 10
_ALFABETO_RECUPERACAO: Final = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O e 1/I
# Só em local/teste, quando NEUROTHAY_CHAVE_TOTP não foi definida (avisado no log).
_SEMENTE_CHAVE_TOTP_DEV: Final = b"neurothay-dev-somente-local:chave-totp"


# ----------------------------------------------------------------------------- senhas


class Senhas:
    """Hash e verificação Argon2id; o trabalho de CPU roda fora do loop de eventos."""

    def __init__(self, memoria_kib: int, iteracoes: int) -> None:
        self._hasher = PasswordHasher(
            time_cost=iteracoes, memory_cost=memoria_kib, parallelism=1, type=Type.ID
        )
        # Hash de uma senha aleatória: verificado quando o e-mail não existe, para que o tempo
        # de resposta seja o mesmo de uma senha errada (docs/07_api.md, seção 7.3).
        self._hash_falso = self._hasher.hash(secrets.token_urlsafe(16))

    @classmethod
    def da_config(cls, config: Config) -> "Senhas":
        return cls(config.argon2_memoria_kib, config.argon2_iteracoes)

    def gerar_hash_sincrono(self, senha: str) -> str:
        return self._hasher.hash(senha)

    async def gerar_hash(self, senha: str) -> str:
        return await asyncio.to_thread(self._hasher.hash, senha)

    def _verificar(self, hash_senha: str | None, senha: str) -> bool:
        try:
            return self._hasher.verify(hash_senha or self._hash_falso, senha) and (
                hash_senha is not None
            )
        except (VerificationError, InvalidHashError):
            return False

    async def verificar(self, hash_senha: str | None, senha: str) -> bool:
        """Confere a senha; com ``hash_senha=None`` gasta o mesmo tempo e devolve False."""
        return await asyncio.to_thread(self._verificar, hash_senha, senha)

    def precisa_refazer(self, hash_senha: str) -> bool:
        return self._hasher.check_needs_rehash(hash_senha)


def problemas_da_senha(senha: str) -> list[str]:
    """Regras locais da política de senha (a consulta de vazamento é separada)."""
    problemas = []
    if len(senha) < TAMANHO_MINIMO_SENHA:
        problemas.append(f"A senha precisa ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres.")
    if len(senha) > 128:
        problemas.append("A senha pode ter no máximo 128 caracteres.")
    return problemas


URL_PWNED: Final = "https://api.pwnedpasswords.com/range/"


async def senha_vazada(senha: str, cliente: httpx.AsyncClient) -> bool:
    """k-anonimato: envia só o prefixo de 5 caracteres do SHA-1 e compara o sufixo localmente.

    Falha de rede ou resposta inesperada não bloqueia o cadastro (registra aviso): a
    verificação é uma camada extra, e a API externa não pode derrubar o login de ninguém.
    """
    resumo = hashlib.sha1(senha.encode(), usedforsecurity=False).hexdigest().upper()
    prefixo, sufixo = resumo[:5], resumo[5:]
    try:
        resposta = await cliente.get(
            URL_PWNED + prefixo, headers={"Add-Padding": "true"}, timeout=3.0
        )
        resposta.raise_for_status()
    except httpx.HTTPError as exc:
        _log.warning("pwned_passwords_indisponivel", erro=type(exc).__name__)
        return False
    for linha in resposta.text.splitlines():
        candidato, _, contagem = linha.strip().partition(":")
        if candidato == sufixo and contagem.strip() not in ("", "0"):
            return True
    return False


# ----------------------------------------------------------------------------- tokens opacos


def novo_token() -> str:
    """256 bits aleatórios em base64url (43 caracteres)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    """SHA-256 do token: é o que o banco guarda (``length(token_hash) = 32``)."""
    return hashlib.sha256(token.encode()).digest()


# ----------------------------------------------------------------------------- JWT


class TokenInvalido(Exception):
    """Assinatura, validade, emissor ou tipo do token não conferem."""


def _kid(publica: Ed25519PublicKey) -> str:
    bruto = publica.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.urlsafe_b64encode(hashlib.sha256(bruto).digest()[:12]).decode().rstrip("=")


class AssinadorJwt:
    """Assina e verifica JWTs Ed25519. O ``kid`` é derivado da chave pública."""

    def __init__(self, privada: Ed25519PrivateKey) -> None:
        self._privada = privada
        publica = privada.public_key()
        self.kid = _kid(publica)
        self._publicas: dict[str, Ed25519PublicKey] = {self.kid: publica}
        bruta = privada.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        # Chave derivada para HMAC (cursores de paginação); nunca a chave de assinatura.
        self.chave_hmac = hmac.new(bruta, b"neurothay/hmac-cursor", hashlib.sha256).digest()

    @classmethod
    def da_config(cls, config: Config) -> "AssinadorJwt":
        if config.jwt_chave_privada is not None:
            chave = serialization.load_pem_private_key(
                # Aceita o PEM numa linha só, com as quebras escritas como \n (arquivos .env).
                config.jwt_chave_privada.get_secret_value().replace("\\n", "\n").encode(),
                password=None,
            )
            if not isinstance(chave, Ed25519PrivateKey):
                raise ValueError("NEUROTHAY_JWT_CHAVE_PRIVADA precisa ser uma chave Ed25519")
            return cls(chave)
        if not config.desenvolvimento:  # o validador da Config já impede; defesa em código
            raise ValueError("NEUROTHAY_JWT_CHAVE_PRIVADA é obrigatória")
        _log.warning(
            "jwt_chave_efemera",
            aviso="NEUROTHAY_JWT_CHAVE_PRIVADA ausente: chave Ed25519 gerada só para este "
            "processo (local/teste). Tokens deixam de valer ao reiniciar. Gere uma com "
            "'uv run python -m neurothay.chaves'.",
        )
        return cls(Ed25519PrivateKey.generate())

    def emitir(self, claims: Mapping[str, Any], *, duracao_s: int, tipo: str) -> str:
        agora = int(time.time())
        corpo = {
            **claims,
            "iss": EMISSOR,
            "typ": tipo,
            "iat": agora,
            "exp": agora + duracao_s,
            "jti": str(uuid.uuid4()),
        }
        return jwt.encode(corpo, self._privada, algorithm="EdDSA", headers={"kid": self.kid})

    def verificar(self, token: str, *, tipo: str) -> dict[str, Any]:
        try:
            cabecalho = jwt.get_unverified_header(token)
            publica = self._publicas.get(str(cabecalho.get("kid")))
            if publica is None:
                raise TokenInvalido("kid desconhecido")
            claims: dict[str, Any] = jwt.decode(
                token,
                publica,
                algorithms=["EdDSA"],
                issuer=EMISSOR,
                options={"require": ["exp", "iat", "iss", "sub", "jti", "typ"]},
            )
        except jwt.PyJWTError as exc:
            raise TokenInvalido(type(exc).__name__) from exc
        if claims.get("typ") != tipo:
            raise TokenInvalido("tipo de token")
        return claims


def gerar_chave_pem() -> str:
    """Nova chave Ed25519 em PEM PKCS#8 (``python -m neurothay.chaves``)."""
    return (
        Ed25519PrivateKey.generate()
        .private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        .decode()
    )


# ----------------------------------------------------------------------------- TOTP


@dataclass(frozen=True)
class CifraTotp:
    """AES-256-GCM para o segredo TOTP (o ``usuario_id`` entra como dado associado) e HMAC
    dos códigos de recuperação. A cifra por clínica com KMS (``nucleo/cifra.py``) é outra
    etapa; credenciais são globais, então usam esta chave do serviço de identidade."""

    chave: bytes

    @classmethod
    def de_desenvolvimento(cls) -> "CifraTotp":
        """Chave fixa, conhecida: só local/teste (seeds e API sem NEUROTHAY_CHAVE_TOTP)."""
        return cls(hashlib.sha256(_SEMENTE_CHAVE_TOTP_DEV).digest())

    @classmethod
    def da_config(cls, config: Config) -> "CifraTotp":
        if config.chave_totp is not None:
            chave = base64.b64decode(config.chave_totp.get_secret_value(), validate=True)
            if len(chave) != 32:
                raise ValueError("NEUROTHAY_CHAVE_TOTP precisa ter 32 bytes em base64")
            return cls(chave)
        if not config.desenvolvimento:
            raise ValueError("NEUROTHAY_CHAVE_TOTP é obrigatória")
        _log.warning(
            "chave_totp_de_desenvolvimento",
            aviso="NEUROTHAY_CHAVE_TOTP ausente: usando a chave fixa de desenvolvimento.",
        )
        return cls.de_desenvolvimento()

    def cifrar(self, segredo: str, usuario_id: uuid.UUID) -> bytes:
        nonce = os.urandom(12)
        return nonce + AESGCM(self.chave).encrypt(nonce, segredo.encode(), usuario_id.bytes)

    def decifrar(self, cifrado: bytes, usuario_id: uuid.UUID) -> str:
        nonce, corpo = cifrado[:12], cifrado[12:]
        return AESGCM(self.chave).decrypt(nonce, corpo, usuario_id.bytes).decode()

    def hash_recuperacao(self, codigo: str) -> str:
        normalizado = codigo.strip().upper().encode()
        return hmac.new(self.chave, b"recuperacao:" + normalizado, hashlib.sha256).hexdigest()


def novo_segredo_totp() -> str:
    return pyotp.random_base32()


def uri_totp(segredo: str, email: str) -> str:
    return pyotp.TOTP(segredo).provisioning_uri(name=email, issuer_name="NeuroThay")


def passo_totp_valido(segredo: str, codigo: str, *, agora: float | None = None) -> int | None:
    """Devolve o passo de tempo (contador) do código, aceitando ±1 passo; None se inválido."""
    totp = pyotp.TOTP(segredo)
    instante = time.time() if agora is None else agora
    passo_atual = int(instante // totp.interval)
    for passo in (passo_atual, passo_atual - 1, passo_atual + 1):
        if hmac.compare_digest(totp.generate_otp(passo), codigo):
            return passo
    return None


def novos_codigos_recuperacao() -> list[str]:
    def um() -> str:
        letras = "".join(secrets.choice(_ALFABETO_RECUPERACAO) for _ in range(8))
        return f"{letras[:4]}-{letras[4:]}"

    return [um() for _ in range(QUANTIDADE_CODIGOS_RECUPERACAO)]


def consumir_codigo_recuperacao(
    cifra: CifraTotp, codigo: str, hashes: Iterable[str]
) -> list[str] | None:
    """Remove o código usado; devolve a lista restante, ou None se o código não confere."""
    alvo = cifra.hash_recuperacao(codigo)
    restantes = list(hashes)
    for indice, existente in enumerate(restantes):
        if hmac.compare_digest(existente, alvo):
            del restantes[indice]
            return restantes
    return None
