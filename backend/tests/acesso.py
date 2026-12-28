"""Apoio aos testes de autenticação e permissões: tokens, usuários novos, auditoria e worker."""

import time
import uuid
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pyotp
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.nucleo.email import Mensagem
from neurothay.nucleo.seguranca import CifraTotp, Senhas
from neurothay.seeds.carga import SENHA_DEV, id_seed, segredo_totp_seed

A = id_seed("alfa", "clinica")
B = id_seed("beta", "clinica")
SENHA_NOVA = "Outra-senha-forte-2026"


def token(
    app: FastAPI,
    usuario_id: uuid.UUID,
    *,
    clinica_id: uuid.UUID | None = None,
    perfil: str | None = None,
    profissional_id: uuid.UUID | None = None,
    otp: bool = True,
) -> dict[str, str]:
    """Cabeçalho Authorization com um access token emitido pela própria app."""
    claims: dict[str, Any] = {"sub": str(usuario_id), "amr": ["pwd", "otp"] if otp else ["pwd"]}
    if clinica_id is not None:
        claims["cid"] = str(clinica_id)
    if perfil is not None:
        claims["perfil"] = perfil
    if profissional_id is not None:
        claims["pid"] = str(profissional_id)
    assinado = app.state.assinador.emitir(claims, duracao_s=900, tipo="access")
    return {"Authorization": f"Bearer {assinado}"}


def token_seed(app: FastAPI, clinica: str, chave: str, perfil: str) -> dict[str, str]:
    """Token de um usuário dos seeds no contexto da clínica (``alfa``/``beta``)."""
    pid = id_seed(clinica, "profissional", chave) if perfil == "profissional" else None
    return token(
        app,
        id_seed(clinica, "usuario", chave),
        clinica_id=id_seed(clinica, "clinica"),
        perfil=perfil,
        profissional_id=pid,
    )


def token_operador(app: FastAPI) -> dict[str, str]:
    return token(app, id_seed("plataforma", "usuario", "operador"), perfil="operador")


def codigo_totp(segredo: str, passos: int = 0) -> str:
    """Código TOTP ``passos`` intervalos à frente (a API aceita ±1 e recusa repetição)."""
    return pyotp.TOTP(segredo).at(time.time() + 30 * passos)


def codigo_seed(email: str, passos: int = 0) -> str:
    return codigo_totp(segredo_totp_seed(email), passos)


async def entrar(
    cliente: httpx.AsyncClient, email: str, senha: str = SENHA_DEV, segredo: str | None = None
) -> dict[str, Any]:
    """Login completo (com o 2FA quando pedido); devolve o ResultadoLogin final."""
    resposta = await cliente.post("/v1/auth/login", json={"email": email, "senha": senha})
    assert resposta.status_code == 200, resposta.text
    corpo: dict[str, Any] = resposta.json()
    if corpo["etapa"] == "segundo_fator":
        assert segredo is not None
        resposta = await cliente.post(
            "/v1/auth/2fa/verificar",
            json={"desafio_2fa": corpo["desafio_2fa"], "codigo": codigo_totp(segredo)},
        )
        assert resposta.status_code == 200, resposta.text
        corpo = resposta.json()
    return corpo


def bearer(resultado: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {resultado['tokens']['access_token']}"}


async def novo_usuario(
    engine_dono: AsyncEngine,
    *,
    perfil: str,
    clinica_id: uuid.UUID = A,
    com_totp: bool = False,
    senha: str = SENHA_DEV,
) -> tuple[uuid.UUID, str, str | None]:
    """Usuário novo (e-mail único) com credencial e vínculo; devolve (id, e-mail, segredo).

    Gravado pelo superusuário de teste: isola cada teste dos usuários dos seeds.
    """
    usuario_id = uuid.uuid4()
    email = f"teste-{usuario_id.hex[:12]}@clinica-teste.example"
    segredo = pyotp.random_base32() if com_totp else None
    cifrado = CifraTotp.de_desenvolvimento().cifrar(segredo, usuario_id) if segredo else None
    hash_senha = Senhas(memoria_kib=8192, iteracoes=1).gerar_hash_sincrono(senha)
    async with engine_dono.begin() as conexao:
        # Os gatilhos do esquema usam nomes sem schema (como na API).
        await conexao.execute(text("SET LOCAL search_path = neurothay"))
        await conexao.execute(
            text("INSERT INTO neurothay.usuarios (id, email, nome) VALUES (:id, :email, :nome)"),
            {"id": usuario_id, "email": email, "nome": "Pessoa de Teste"},
        )
        await conexao.execute(
            text(
                "INSERT INTO neurothay.credenciais_usuario (usuario_id, senha_hash,"
                " totp_segredo_cifrado, totp_ativado_em) VALUES (:id, :hash, :cifrado, :ativado)"
            ),
            {
                "id": usuario_id,
                "hash": hash_senha,
                "cifrado": cifrado,
                "ativado": datetime.now(UTC) if segredo else None,
            },
        )
        if perfil == "operador":
            await conexao.execute(
                text("INSERT INTO neurothay.operadores_plataforma (usuario_id) VALUES (:id)"),
                {"id": usuario_id},
            )
        else:
            await conexao.execute(
                text(
                    "INSERT INTO neurothay.vinculos (clinica_id, usuario_id, perfil)"
                    " VALUES (:clinica, :id, :perfil)"
                ),
                {"clinica": clinica_id, "id": usuario_id, "perfil": perfil},
            )
    return usuario_id, email, segredo


async def eventos(engine_dono: AsyncEngine, **filtros: Any) -> list[dict[str, Any]]:
    """Eventos de auditoria (mais antigos primeiro) que casam com os filtros de igualdade."""
    condicoes = " AND ".join(f"{campo} = :{campo}" for campo in filtros) or "true"
    async with engine_dono.connect() as conexao:
        linhas = await conexao.execute(
            text(f"SELECT * FROM neurothay.auditoria WHERE {condicoes} ORDER BY id"),  # noqa: S608
            filtros,
        )
        return [dict(linha._mapping) for linha in linhas]


async def tarefas(engine_dono: AsyncEngine, nome: str) -> list[dict[str, Any]]:
    async with engine_dono.connect() as conexao:
        linhas = await conexao.execute(
            text(
                "SELECT id, args, status FROM procrastinate.procrastinate_jobs"
                " WHERE task_name = :nome ORDER BY id"
            ),
            {"nome": nome},
        )
        return [dict(linha._mapping) for linha in linhas]


class EnviadorFalso:
    """Guarda as mensagens em vez de enviar."""

    def __init__(self) -> None:
        self.mensagens: list[Mensagem] = []

    async def enviar(self, mensagem: Mensagem) -> None:
        self.mensagens.append(mensagem)

    def link(self) -> str:
        texto = self.mensagens[-1].texto
        return texto[texto.index("http") :].split()[0]

    def token(self) -> str:
        return self.link().split("token=", 1)[1]


def hoje_na_clinica() -> date:
    """Hoje no fuso das clínicas dos seeds (é o "hoje" que a API usa nas regras de equipe)."""
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()
