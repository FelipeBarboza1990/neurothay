"""Envio de e-mail por SMTP (Mailpit no ambiente local; SES por SMTP na AWS).

Só o worker envia: a API enfileira a tarefa (``nucleo/fila.py``) na transação da mudança.
"""

import asyncio
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Protocol

import structlog

from neurothay.config import Config


@dataclass(frozen=True)
class Mensagem:
    para: str
    assunto: str
    texto: str
    html: str


class EnviadorEmail(Protocol):
    async def enviar(self, mensagem: Mensagem) -> None: ...


class EnviadorSmtp:
    def __init__(self, config: Config) -> None:
        self._config = config

    def _enviar(self, mensagem: Mensagem) -> None:
        config = self._config
        email = EmailMessage()
        email["From"] = config.email_remetente
        email["To"] = mensagem.para
        email["Subject"] = mensagem.assunto
        email["Message-ID"] = make_msgid(domain="neurothay.example")
        email.set_content(mensagem.texto)
        email.add_alternative(mensagem.html, subtype="html")
        with smtplib.SMTP(config.smtp_host, config.smtp_porta, timeout=10) as smtp:
            if config.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if config.smtp_usuario and config.smtp_senha is not None:
                smtp.login(config.smtp_usuario, config.smtp_senha.get_secret_value())
            smtp.send_message(email)

    async def enviar(self, mensagem: Mensagem) -> None:
        await asyncio.to_thread(self._enviar, mensagem)


class EnviadorLog:
    """Só local/teste (``NEUROTHAY_EMAIL_MODO=log``): registra o e-mail no log, com o link,
    para quem desenvolve sem Mailpit. A Config recusa esse modo fora do desenvolvimento."""

    def __init__(self) -> None:
        self._log = structlog.stdlib.get_logger("neurothay.email")

    async def enviar(self, mensagem: Mensagem) -> None:
        self._log.warning(
            "email_registrado_no_log",
            para=mensagem.para,
            assunto=mensagem.assunto,
            texto=mensagem.texto,
        )


def criar_enviador(config: Config) -> EnviadorEmail:
    return EnviadorLog() if config.email_modo == "log" else EnviadorSmtp(config)
