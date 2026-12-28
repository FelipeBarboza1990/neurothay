"""Primitivas de segurança, limites, cursores, e-mail e CLIs de desenvolvimento (sem banco)."""

import base64
import smtplib
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import jwt
import pyotp
import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from pydantic import SecretStr

from neurothay import chaves, totp
from neurothay.modulos.identidade import emails
from neurothay.nucleo import email as modulo_email
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.erros import ErroAplicacao
from neurothay.nucleo.fila import conninfo, criar_app_fila
from neurothay.nucleo.limites import Limitador, LimiteMemoria, LimiteRedis, Regra
from neurothay.nucleo.logs import configurar_logs
from neurothay.nucleo.paginacao import Cursores
from neurothay.nucleo.seguranca import (
    AssinadorJwt,
    CifraTotp,
    Senhas,
    TokenInvalido,
    consumir_codigo_recuperacao,
    gerar_chave_pem,
    hash_token,
    novo_token,
    novos_codigos_recuperacao,
    passo_totp_valido,
    problemas_da_senha,
    senha_vazada,
)
from neurothay.seeds.carga import segredo_totp_seed
from neurothay.worker.tarefas import registrar_tarefas
from tests.apoio import nova_config, segredos_producao

pytestmark = pytest.mark.anyio


# ---------------------------------------------------------------------------- senhas


async def test_argon2id_verifica_e_resiste_a_usuario_inexistente() -> None:
    senhas = Senhas(memoria_kib=8192, iteracoes=1)
    hash_senha = await senhas.gerar_hash("uma senha bem comprida")

    assert hash_senha.startswith("$argon2id$v=19$m=8192,t=1,p=1$")
    assert await senhas.verificar(hash_senha, "uma senha bem comprida")
    assert not await senhas.verificar(hash_senha, "outra senha qualquer")
    assert not await senhas.verificar(None, "uma senha bem comprida")
    assert not await senhas.verificar("hash-invalido", "x")
    assert not senhas.precisa_refazer(hash_senha)
    assert Senhas(memoria_kib=65536, iteracoes=3).precisa_refazer(hash_senha)


def test_politica_de_senha() -> None:
    assert problemas_da_senha("curta") != []
    assert problemas_da_senha("x" * 129) != []
    assert problemas_da_senha("doze caracte") == []


def _cliente_pwned(corpo: str, status: int = 200) -> httpx.AsyncClient:
    def responder(pedido: httpx.Request) -> httpx.Response:
        assert len(pedido.url.path.rsplit("/", 1)[1]) == 5  # só o prefixo sai da API
        assert pedido.headers["add-padding"] == "true"
        return httpx.Response(status, text=corpo)

    return httpx.AsyncClient(transport=httpx.MockTransport(responder))


async def test_senha_vazada_por_k_anonimato() -> None:
    import hashlib

    sufixo = hashlib.sha1(b"senha123456789", usedforsecurity=False).hexdigest().upper()[5:]
    async with _cliente_pwned(f"0000000000000000000000000000000000A:3\r\n{sufixo}:42") as c:
        assert await senha_vazada("senha123456789", c)
    async with _cliente_pwned(f"{sufixo}:0") as c:  # linha de enchimento (padding)
        assert not await senha_vazada("senha123456789", c)
    async with _cliente_pwned("", status=503) as c:  # indisponível: não bloqueia
        assert not await senha_vazada("senha123456789", c)


# ---------------------------------------------------------------------------- tokens


def test_token_opaco_e_hash() -> None:
    token = novo_token()
    assert len(token) == 43
    assert len(hash_token(token)) == 32
    assert hash_token(token) != hash_token(novo_token())


def test_jwt_ed25519_com_kid() -> None:
    assinador = AssinadorJwt.da_config(nova_config())
    token = assinador.emitir({"sub": "abc"}, duracao_s=60, tipo="access")

    cabecalho = jwt.get_unverified_header(token)
    assert cabecalho["alg"] == "EdDSA"
    assert cabecalho["kid"] == assinador.kid
    claims = assinador.verificar(token, tipo="access")
    assert claims["iss"] == "neurothay"
    assert claims["exp"] - claims["iat"] == 60
    with pytest.raises(TokenInvalido):
        assinador.verificar(token, tipo="desafio")
    with pytest.raises(TokenInvalido):
        AssinadorJwt.da_config(nova_config()).verificar(token, tipo="access")  # outro kid
    expirado = assinador.emitir({"sub": "abc"}, duracao_s=-10, tipo="access")
    with pytest.raises(TokenInvalido):
        assinador.verificar(expirado, tipo="access")
    with pytest.raises(TokenInvalido):
        assinador.verificar("nao.e.jwt", tipo="access")


def test_chave_jwt_da_configuracao_em_uma_linha() -> None:
    pem = gerar_chave_pem()
    config = nova_config(jwt_chave_privada=SecretStr(pem.replace("\n", "\\n")))
    um, dois = AssinadorJwt.da_config(config), AssinadorJwt.da_config(config)
    assert um.kid == dois.kid
    assert um.chave_hmac == dois.chave_hmac


def test_producao_exige_chaves_configuradas() -> None:
    config = nova_config(ambiente="producao", **segredos_producao())
    sem_chaves = config.model_copy(update={"jwt_chave_privada": None, "chave_totp": None})
    with pytest.raises(ValueError, match="JWT"):
        AssinadorJwt.da_config(sem_chaves)
    with pytest.raises(ValueError, match="TOTP"):
        CifraTotp.da_config(sem_chaves)
    with pytest.raises(ValueError, match="32 bytes"):
        CifraTotp.da_config(nova_config(chave_totp=SecretStr(base64.b64encode(b"x").decode())))
    outra = X25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    with pytest.raises(ValueError, match="Ed25519"):
        AssinadorJwt.da_config(nova_config(jwt_chave_privada=SecretStr(outra.decode())))


# ---------------------------------------------------------------------------- TOTP


def test_segredo_totp_cifrado_preso_ao_usuario() -> None:
    cifra = CifraTotp.da_config(
        nova_config(chave_totp=SecretStr(base64.b64encode(b"k" * 32).decode()))
    )
    usuario = uuid.uuid4()
    cifrado = cifra.cifrar("SEGREDOBASE32", usuario)

    assert b"SEGREDO" not in cifrado
    assert cifra.decifrar(cifrado, usuario) == "SEGREDOBASE32"
    with pytest.raises(InvalidTag):
        cifra.decifrar(cifrado, uuid.uuid4())


def test_codigo_totp_aceita_um_passo_de_folga() -> None:
    segredo = pyotp.random_base32()
    agora = time.time()
    totp_ = pyotp.TOTP(segredo)
    assert passo_totp_valido(segredo, totp_.at(agora), agora=agora) == int(agora // 30)
    assert passo_totp_valido(segredo, totp_.at(agora - 30), agora=agora) is not None
    assert passo_totp_valido(segredo, totp_.at(agora - 90), agora=agora) is None


def test_codigos_de_recuperacao_de_uso_unico() -> None:
    cifra = CifraTotp.de_desenvolvimento()
    codigos = novos_codigos_recuperacao()
    hashes = [cifra.hash_recuperacao(c) for c in codigos]

    assert len(set(codigos)) == 10
    assert all(len(c) == 9 and c[4] == "-" for c in codigos)
    restantes = consumir_codigo_recuperacao(cifra, codigos[3].lower(), hashes)
    assert restantes is not None
    assert len(restantes) == 9
    assert consumir_codigo_recuperacao(cifra, codigos[3], restantes) is None


# ---------------------------------------------------------------------------- limites


async def test_janela_deslizante_em_memoria() -> None:
    backend = LimiteMemoria()
    regra = Regra("teste", 2, 60)
    assert await backend.consumir("k", regra) is None
    assert await backend.consumir("k", regra) is None
    espera = await backend.consumir("k", regra)
    assert espera is not None
    assert 1 <= espera <= 60
    assert await backend.consumir("outra", regra) is None
    assert await backend.marcar_unico("u", 60)
    assert not await backend.marcar_unico("u", 60)


async def test_limitador_responde_429_com_retry_after() -> None:
    limitador = Limitador(LimiteMemoria())
    regra = Regra("teste", 1, 60)
    await limitador.exigir((regra, "x"))
    with pytest.raises(ErroAplicacao) as erro:
        await limitador.exigir((regra, "x"))
    assert erro.value.status == 429
    assert erro.value.codigo == "limite_excedido"
    assert erro.value.cabecalhos is not None
    assert int(erro.value.cabecalhos["Retry-After"]) >= 1


async def test_redis_fora_do_ar_falha_aberto() -> None:
    backend = LimiteRedis("redis://127.0.0.1:9/0")
    try:
        assert await backend.consumir("k", Regra("teste", 1, 60)) is None
        assert await backend.marcar_unico("u", 60)
    finally:
        await backend.fechar()


# ---------------------------------------------------------------------------- cursores


def test_cursor_assinado() -> None:
    from datetime import UTC, datetime

    cursores = Cursores(b"c" * 32)
    instante, id_ = datetime(2027, 1, 2, 3, 4, 5, tzinfo=UTC), uuid.uuid4()
    cursor = cursores.codificar(instante, id_)
    assert cursores.decodificar(cursor) == (instante, id_)
    for adulterado in (cursor + "x", "abc", Cursores(b"d" * 32).codificar(instante, id_)):
        with pytest.raises(ErroAplicacao) as erro:
            cursores.decodificar(adulterado)
        assert erro.value.status == 422


# ---------------------------------------------------------------------------- e-mail e fila


def test_emails_em_portugues_sem_dados_alem_do_link() -> None:
    link = "http://localhost:3000/convite?token=abc<>"
    convite = emails.email_convite("a@b.example", "Clínica X", "recepcao", link, 72)
    assert "recepção" in convite.texto
    assert "72 horas" in convite.texto
    assert link in convite.texto
    assert "abc&lt;&gt;" in convite.html
    senha = emails.email_redefinicao_senha("a@b.example", "http://x/redefinir?token=t", 60)
    assert "60 minutos" in senha.texto
    assert senha.assunto == "Redefinição de senha do NeuroThay"


async def test_envio_smtp_e_modo_log(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    enviados: list[Any] = []

    class SmtpFalso:
        def __init__(self, host: str, porta: int, timeout: int) -> None:
            enviados.append(("conectar", host, porta))

        def __enter__(self) -> "SmtpFalso":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def starttls(self, context: object) -> None:
            enviados.append("starttls")

        def login(self, usuario: str, senha: str) -> None:
            enviados.append(("login", usuario))

        def send_message(self, mensagem: Any) -> None:
            enviados.append(mensagem)

    monkeypatch.setattr(smtplib, "SMTP", SmtpFalso)
    config = nova_config(
        smtp_host="smtp.exemplo",
        smtp_porta=587,
        smtp_starttls=True,
        smtp_usuario="u",
        smtp_senha=SecretStr("s"),
    )
    mensagem = emails.email_redefinicao_senha("a@b.example", "http://x/?token=t", 60)
    await modulo_email.criar_enviador(config).enviar(mensagem)

    assert enviados[:3] == [("conectar", "smtp.exemplo", 587), "starttls", ("login", "u")]
    email = enviados[3]
    assert email["To"] == "a@b.example"
    assert email.get_body(("html",)) is not None

    configurar_logs("INFO")  # handler novo, apontando para a saída capturada pelo capsys
    await modulo_email.criar_enviador(nova_config(email_modo="log")).enviar(mensagem)
    saida = capsys.readouterr().out
    assert "email_registrado_no_log" in saida
    assert "token=t" in saida


def test_worker_registra_as_tarefas_de_email() -> None:
    app = criar_app_fila("postgresql+psycopg://u:p@h:5432/n")
    registrar_tarefas(app)
    assert {"enviar_email_convite", "enviar_email_redefinicao_senha"} <= set(app.tasks)
    assert conninfo("postgresql+psycopg://u:p@h/n") == "postgresql://u:p@h/n"


# ---------------------------------------------------------------------------- CLIs de dev


def test_cli_totp_mostra_o_codigo_dos_seeds(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", "local")
    assert totp.main(["renata@clinica-alfa.example"]) == 0
    codigo = capsys.readouterr().out.strip()
    assert pyotp.TOTP(segredo_totp_seed("renata@clinica-alfa.example")).verify(codigo)

    assert totp.main(["mariana@clinica-alfa.example"]) == 2  # sem 2FA
    assert totp.main(["alguem@fora.example"]) == 2
    assert totp.main([]) == 2
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", "producao")
    assert totp.main(["renata@clinica-alfa.example"]) == 2


def test_cli_chaves_gera_pem_e_chave_totp(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert chaves.main([str(tmp_path)]) == 0
    saida = capsys.readouterr().out
    pem = (tmp_path / "jwt-ed25519.pem").read_text(encoding="ascii")
    assert pem.startswith("-----BEGIN PRIVATE KEY-----")
    linha_jwt, linha_totp, linha_campos = saida.strip().splitlines()
    valor_jwt = linha_jwt.split("=", 1)[1].strip('"')
    valor_totp = linha_totp.split("=", 1)[1]
    config = nova_config(
        jwt_chave_privada=SecretStr(valor_jwt),
        chave_totp=SecretStr(valor_totp),
        chave_campos=SecretStr(linha_campos.split("=", 1)[1]),
    )
    AssinadorJwt.da_config(config)
    CifraTotp.da_config(config)
    CifraCampos.da_config(config)
    assert chaves.main([str(tmp_path)]) == 2  # não sobrescreve
