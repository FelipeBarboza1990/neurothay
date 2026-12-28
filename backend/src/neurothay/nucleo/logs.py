"""Logs estruturados em JSON na saída padrão (structlog sobre o ``logging`` da biblioteca padrão).

Regras (``docs/05_arquitetura.md``, seção 5.14): nunca registrar corpo de requisição, query
string, nome de criança, CPF ou texto clínico. Tracebacks saem sem variáveis locais.
"""

import logging
import sys

import structlog
from structlog.tracebacks import ExceptionDictTransformer
from structlog.typing import Processor

_NOME_HANDLER = "neurothay"


def configurar_logs(nivel: str) -> None:
    """Configura structlog e redireciona os logs do uvicorn para o mesmo formato JSON."""
    compartilhados: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    structlog.configure(
        processors=[*compartilhados, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    formatador = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=compartilhados,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.ExceptionRenderer(ExceptionDictTransformer(show_locals=False)),
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(_NOME_HANDLER)
    handler.setFormatter(formatador)

    raiz = logging.getLogger()
    for existente in [h for h in raiz.handlers if h.get_name() == _NOME_HANDLER]:
        raiz.removeHandler(existente)
    raiz.addHandler(handler)
    raiz.setLevel(nivel)

    # O uvicorn instala handlers próprios em texto; os logs dele passam a subir para a raiz.
    for nome in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(nome)
        logger.handlers.clear()
        logger.propagate = True
    # O log de acesso do uvicorn inclui a query string; o middleware da API registra só a rota.
    acesso = logging.getLogger("uvicorn.access")
    acesso.handlers.clear()
    acesso.disabled = True
    # Clientes HTTP registram a URL completa em INFO, e URLs podem carregar dados pessoais.
    for nome in ("httpx", "httpcore"):
        logging.getLogger(nome).setLevel(logging.WARNING)
