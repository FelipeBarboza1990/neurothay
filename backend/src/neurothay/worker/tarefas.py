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
from neurothay.modulos.agenda import servico as agenda
from neurothay.modulos.identidade import servico as identidade
from neurothay.modulos.portal import servico as portal
from neurothay.modulos.relatorios import servico as relatorios
from neurothay.nucleo.armazenamento import Armazenamento
from neurothay.nucleo.banco import Engines
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.email import EnviadorEmail
from neurothay.nucleo.fila import FILA_AGENDA, FILA_EMAILS, FILA_RELATORIOS

# Falha de SMTP: novas tentativas em 5 s, 25 s, 2 min, 10 min e 52 min.
RETENTATIVAS_EMAIL = RetryStrategy(max_attempts=5, exponential_wait=5)
# PDF (armazenamento fora do ar, falha passageira): 10 s, 1 min 40 s, 16 min e 2 h 46 min.
RETENTATIVAS_PDF = RetryStrategy(max_attempts=4, exponential_wait=10)
CHAVE_RECURSOS = "recursos"


@dataclass(frozen=True)
class Recursos:
    config: Config
    engines: Engines
    enviador: EnviadorEmail
    armazenamento: Armazenamento
    cifra: CifraCampos


def _recursos(contexto: JobContext) -> Recursos:
    recursos: Recursos = contexto.additional_context[CHAVE_RECURSOS]
    return recursos


async def gerar_pdf_relatorio(contexto: JobContext, relatorio_id: str, clinica_id: str) -> None:
    r = _recursos(contexto)
    await relatorios.gerar_pdf(
        r.engines, r.armazenamento, r.cifra, uuid.UUID(clinica_id), uuid.UUID(relatorio_id)
    )


async def enviar_email_relatorio_liberado(
    contexto: JobContext, relatorio_id: str, clinica_id: str, responsavel_id: str
) -> None:
    r = _recursos(contexto)
    await relatorios.enviar_email_liberado(
        r.engines,
        r.enviador,
        r.config,
        uuid.UUID(clinica_id),
        uuid.UUID(relatorio_id),
        uuid.UUID(responsavel_id),
    )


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


async def enviar_email_comunicado(
    contexto: JobContext, destinatario_id: str, clinica_id: str
) -> None:
    r = _recursos(contexto)
    await portal.enviar_email_comunicado(
        r.engines, r.enviador, r.config, uuid.UUID(destinatario_id), uuid.UUID(clinica_id)
    )


def registrar_tarefas(app: procrastinate.App) -> None:
    for funcao, nome in (
        (enviar_email_convite, identidade.TAREFA_EMAIL_CONVITE),
        (enviar_email_redefinicao_senha, identidade.TAREFA_EMAIL_SENHA),
    ):
        app.task(name=nome, queue=FILA_EMAILS, retry=RETENTATIVAS_EMAIL, pass_context=True)(funcao)
    app.task(
        name=portal.TAREFA_EMAIL_COMUNICADO,
        queue=FILA_EMAILS,
        retry=RETENTATIVAS_EMAIL,
        pass_context=True,
    )(enviar_email_comunicado)
    app.task(
        name=relatorios.TAREFA_EMAIL_LIBERADO,
        queue=FILA_EMAILS,
        retry=RETENTATIVAS_EMAIL,
        pass_context=True,
    )(enviar_email_relatorio_liberado)
    app.task(
        name=relatorios.TAREFA_PDF,
        queue=FILA_RELATORIOS,
        retry=RETENTATIVAS_PDF,
        pass_context=True,
    )(gerar_pdf_relatorio)
    # Uma vez por dia (3h30 no fuso das clínicas): materializa as próximas ocorrências das
    # séries de agendamento (horizonte de 12 semanas, docs/06_banco_de_dados.md, seção 6.9).
    tarefa_series = app.task(
        name=agenda.TAREFA_ESTENDER_SERIES, queue=FILA_AGENDA, pass_context=True
    )(estender_series)
    app.periodic(cron="30 3 * * *", periodic_id="diaria", tzinfo="America/Sao_Paulo")(tarefa_series)


async def estender_series(contexto: JobContext, timestamp: int) -> None:
    await agenda.estender_series_das_clinicas(_recursos(contexto).engines)
