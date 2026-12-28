"""Cifra de campos por clínica e índice cego de CPF (``nucleo/cifra.py``)."""

import base64
import secrets
import uuid

import pytest
from pydantic import SecretStr

from neurothay.nucleo.cifra import CifraCampos, CifradoInvalido, cpf_final, cpf_valido
from tests.apoio import nova_config, segredos_producao

A = uuid.uuid4()
B = uuid.uuid4()
REGISTRO = uuid.uuid4()
CAMPO = {"tabela": "perfil_crianca", "coluna": "historico_desenvolvimento_cifrado"}


def test_cifra_e_decifra_no_mesmo_registro() -> None:
    cifra = CifraCampos.de_desenvolvimento()
    cifrado = cifra.cifrar(A, "Andou aos 15 meses.", registro_id=REGISTRO, **CAMPO)

    assert b"Andou" not in cifrado
    assert cifrado[0] == 1  # versão da chave
    assert cifra.decifrar(A, cifrado, registro_id=REGISTRO, **CAMPO) == "Andou aos 15 meses."
    # Nonce aleatório: o mesmo texto não gera o mesmo valor.
    assert cifrado != cifra.cifrar(A, "Andou aos 15 meses.", registro_id=REGISTRO, **CAMPO)


@pytest.mark.parametrize(
    ("clinica", "registro", "campo"),
    [
        (B, REGISTRO, CAMPO),  # chave de outra clínica
        (A, uuid.uuid4(), CAMPO),  # valor copiado para outra linha
        (A, REGISTRO, {"tabela": "relatorios", "coluna": "conteudo_cifrado"}),  # outra coluna
    ],
)
def test_valor_fora_do_lugar_nao_decifra(
    clinica: uuid.UUID, registro: uuid.UUID, campo: dict[str, str]
) -> None:
    cifra = CifraCampos.de_desenvolvimento()
    cifrado = cifra.cifrar(A, "texto", registro_id=REGISTRO, **CAMPO)

    with pytest.raises(CifradoInvalido):
        cifra.decifrar(clinica, cifrado, registro_id=registro, **campo)


def test_valor_adulterado_ou_de_versao_desconhecida_nao_decifra() -> None:
    cifra = CifraCampos.de_desenvolvimento()
    cifrado = bytearray(cifra.cifrar(A, "texto", registro_id=REGISTRO, **CAMPO))
    adulterado = bytes(cifrado[:-1] + bytes([cifrado[-1] ^ 1]))
    outra_versao = bytes([2]) + bytes(cifrado[1:])

    for valor in (adulterado, outra_versao, b"SEED_FICTICIO: texto"):
        with pytest.raises(CifradoInvalido):
            cifra.decifrar(A, valor, registro_id=REGISTRO, **CAMPO)


def test_outra_chave_mestra_nao_decifra() -> None:
    cifrado = CifraCampos.de_desenvolvimento().cifrar(A, "texto", registro_id=REGISTRO, **CAMPO)

    with pytest.raises(CifradoInvalido):
        CifraCampos(secrets.token_bytes(32)).decifrar(A, cifrado, registro_id=REGISTRO, **CAMPO)


def test_indice_cego_e_estavel_por_clinica() -> None:
    cifra = CifraCampos.de_desenvolvimento()

    indice = cifra.indice_cpf(A, "52998224725")
    assert len(indice) == 32
    assert indice == CifraCampos.de_desenvolvimento().indice_cpf(A, "52998224725")
    assert indice != cifra.indice_cpf(B, "52998224725")
    assert indice != cifra.indice_cpf(A, "11144477735")


def test_cpf() -> None:
    assert cpf_valido("52998224725")
    assert not cpf_valido("52998224724")
    assert not cpf_valido("11111111111")
    assert not cpf_valido("5299822472")
    assert cpf_final("52998224725") == "***.***.***-25"


def test_chave_da_config() -> None:
    chave = secrets.token_bytes(32)
    config = nova_config(chave_campos=SecretStr(base64.b64encode(chave).decode()))
    assert CifraCampos.da_config(config).mestra == chave
    # Sem a variável, só local/teste usam a chave de desenvolvimento.
    assert CifraCampos.da_config(nova_config()) == CifraCampos.de_desenvolvimento()

    with pytest.raises(ValueError, match="32 bytes"):
        CifraCampos.da_config(nova_config(chave_campos=SecretStr(base64.b64encode(b"x").decode())))
    producao = nova_config(ambiente="producao", **segredos_producao())
    with pytest.raises(ValueError, match="obrigatória"):
        CifraCampos.da_config(producao.model_copy(update={"chave_campos": None}))
