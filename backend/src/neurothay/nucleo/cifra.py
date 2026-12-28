"""Cifra de campos na aplicação (``docs/06_banco_de_dados.md``, seção 6.10).

* Cada clínica tem a sua chave de dados (DEK, 256 bits). Aqui a DEK é derivada, por HKDF-SHA256,
  da chave mestra (KEK) e do ``clinica_id``: nada de chave por clínica guardado no banco, e a
  KEK (``NEUROTHAY_CHAVE_CAMPOS``) vem do Secrets Manager fora de local/teste. Só em
  local/teste, sem a variável, vale uma chave fixa de desenvolvimento.
* Cada valor: AES-256-GCM, nonce aleatório de 96 bits e, como dado autenticado (AAD), a tabela,
  a coluna e o id do registro: um valor copiado para outra linha ou coluna não se decifra.
* Formato gravado: ``versão (1 byte) || nonce (12) || texto cifrado + tag (16)``. A versão
  identifica a chave e permite rotação gradual (hoje só existe a versão 1).
* CPF: além do valor cifrado, um índice cego ``HMAC-SHA256`` com outra chave derivada (32
  bytes, ``cpf_indice``), para a busca exata e o ``UNIQUE (clinica_id, cpf_indice)``.
"""

import base64
import hashlib
import hmac
import os
import uuid
from dataclasses import dataclass, field
from typing import Final

import structlog
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import Request

from neurothay.config import Config

_log = structlog.stdlib.get_logger("neurothay.cifra")

VERSAO_CHAVE: Final = 1
_TAMANHO_NONCE: Final = 12
_SEMENTE_DEV: Final = b"neurothay-dev-somente-local:chave-campos"


class CifradoInvalido(ValueError):
    """Valor que não se decifra (versão desconhecida, adulterado ou de outro registro)."""


def _derivar(mestra: bytes, rotulo: bytes, clinica_id: uuid.UUID) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"neurothay-campos",
        info=rotulo + clinica_id.bytes,
    ).derive(mestra)


def _aad(tabela: str, coluna: str, registro_id: uuid.UUID) -> bytes:
    return f"{tabela}.{coluna}:{registro_id}".encode()


@dataclass
class CifraCampos:
    """Cifra e índice cego por clínica. As chaves derivadas ficam em memória."""

    mestra: bytes
    _deks: dict[uuid.UUID, AESGCM] = field(default_factory=dict, repr=False)
    _indices: dict[uuid.UUID, bytes] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if len(self.mestra) != 32:
            raise ValueError("a chave mestra de campos precisa ter 32 bytes")

    @classmethod
    def de_desenvolvimento(cls) -> "CifraCampos":
        """Chave fixa, conhecida: só local/teste (seeds e API sem NEUROTHAY_CHAVE_CAMPOS)."""
        return cls(hashlib.sha256(_SEMENTE_DEV).digest())

    @classmethod
    def da_config(cls, config: Config) -> "CifraCampos":
        if config.chave_campos is not None:
            chave = base64.b64decode(config.chave_campos.get_secret_value(), validate=True)
            if len(chave) != 32:
                raise ValueError("NEUROTHAY_CHAVE_CAMPOS precisa ter 32 bytes em base64")
            return cls(chave)
        if not config.desenvolvimento:
            raise ValueError("NEUROTHAY_CHAVE_CAMPOS é obrigatória")
        _log.warning(
            "chave_campos_de_desenvolvimento",
            aviso="NEUROTHAY_CHAVE_CAMPOS ausente: usando a chave fixa de desenvolvimento.",
        )
        return cls.de_desenvolvimento()

    def _dek(self, clinica_id: uuid.UUID) -> AESGCM:
        dek = self._deks.get(clinica_id)
        if dek is None:
            dek = AESGCM(_derivar(self.mestra, b"dek:v1:", clinica_id))
            self._deks[clinica_id] = dek
        return dek

    def cifrar(
        self, clinica_id: uuid.UUID, texto: str, *, tabela: str, coluna: str, registro_id: uuid.UUID
    ) -> bytes:
        nonce = os.urandom(_TAMANHO_NONCE)
        corpo = self._dek(clinica_id).encrypt(
            nonce, texto.encode(), _aad(tabela, coluna, registro_id)
        )
        return bytes([VERSAO_CHAVE]) + nonce + corpo

    def decifrar(
        self,
        clinica_id: uuid.UUID,
        cifrado: bytes,
        *,
        tabela: str,
        coluna: str,
        registro_id: uuid.UUID,
    ) -> str:
        if len(cifrado) < 1 + _TAMANHO_NONCE + 16 or cifrado[0] != VERSAO_CHAVE:
            raise CifradoInvalido("versão de chave desconhecida")
        nonce, corpo = cifrado[1 : 1 + _TAMANHO_NONCE], cifrado[1 + _TAMANHO_NONCE :]
        try:
            texto = self._dek(clinica_id).decrypt(nonce, corpo, _aad(tabela, coluna, registro_id))
        except Exception as exc:  # InvalidTag: adulterado, outra clínica ou outro registro
            raise CifradoInvalido("valor cifrado inválido") from exc
        return texto.decode()

    def indice_cpf(self, clinica_id: uuid.UUID, cpf: str) -> bytes:
        """Índice cego (32 bytes) do CPF só com dígitos."""
        chave = self._indices.get(clinica_id)
        if chave is None:
            chave = _derivar(self.mestra, b"indice-cpf:v1:", clinica_id)
            self._indices[clinica_id] = chave
        return hmac.new(chave, cpf.encode(), hashlib.sha256).digest()


def cpf_valido(cpf: str) -> bool:
    """Dígitos verificadores do CPF (11 dígitos, não todos iguais)."""
    if len(cpf) != 11 or not cpf.isdigit() or cpf == cpf[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(int(cpf[i]) * (tamanho + 1 - i) for i in range(tamanho))
        digito = (soma * 10) % 11 % 10
        if digito != int(cpf[tamanho]):
            return False
    return True


def cpf_final(cpf: str) -> str:
    """Máscara exibida (``***.***.***-45``): só os 2 últimos dígitos."""
    return f"***.***.***-{cpf[-2:]}"


def obter_cifra_campos(request: Request) -> CifraCampos:
    """Dependência do FastAPI: a cifra de campos criada por ``criar_app``."""
    cifra: CifraCampos = request.app.state.cifra_campos
    return cifra
