"""Tarefas do worker. Cada uma recebe só identificadores e é idempotente
(``docs/05_arquitetura.md``, seção 5.9); a regra fica no ``servico`` do módulo dono.
"""

import uuid
from dataclasses import dataclass

import procrastinate
from procrastinate import JobContext, RetryStrategy

# Registra todas as tabelas no MetaData (as FKs compostas entre módulos precisam delas).
import neurothay.modelos  # noqa: F401
from neurothay.config import Config
from neurothay.modulos.identidade import servico as identidade
from neurothay.nucleo.banco import Engines
from neurothay.nucleo.email import EnviadorEmail
from neurothay.nucleo.fila import FILA_EMAILS

# Falha de SMTP: novas tentativas em 5 s, 25 s, 2 min, 10 min e 52 min.
RETENTATIVAS_EMAIL = RetryStrategy(max_attempts=5, exponential_wait=5)
CHAVE_RECURSOS = "recursos"


@dataclass(frozen=True)
class Recursos:
    config: Config
    engines: Engines
    enviador: EnviadorEmail


def _recursos(contexto: JobContext) -> Recursos:
    recursos: Recursos = contexto.additional_context[CHAVE_RECURSOS]
    return recursos


async def enviar_email_convite(contexto: JobContext, convite_id: str, clinica_id: str) -> None:
    r = _recursos(contexto)
    await identidade.enviar_email_convite(
        r.engines, r.enviador, r.config, uuid.UUID(convite_id), uuid.UUID(clinica_id)
    )


async def enviar_email_redefinicao_senha(contexto: JobContext, token_id: str) -> None:
    r = _recursos(contexto)
    await identidade.enviar_email_redefinicao_senha(
        r.engines, r.enviador, r.config, uuid.UUID(token_id)
    )


def registrar_tarefas(app: procrastinate.App) -> None:
    for funcao, nome in (
        (enviar_email_convite, identidade.TAREFA_EMAIL_CONVITE),
        (enviar_email_redefinicao_senha, identidade.TAREFA_EMAIL_SENHA),
    ):
        app.task(name=nome, queue=FILA_EMAILS, retry=RETENTATIVAS_EMAIL, pass_context=True)(funcao)
