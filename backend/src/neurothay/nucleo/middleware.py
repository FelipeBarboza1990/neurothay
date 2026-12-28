"""Middleware ASGI mais externo da API.

Para cada requisição HTTP: gera o ``request_id``, devolve-o em ``X-Request-ID``, acrescenta
os cabeçalhos de segurança, converte exceções não tratadas em 500 problem+json e registra
uma linha de log com método, rota, status e duração (sem query string e sem corpo).
"""

import time
import uuid

import structlog
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from neurothay.nucleo.erros import resposta_problema

_log = structlog.stdlib.get_logger("neurothay.requisicao")

# A API só devolve JSON: nada de conteúdo ativo, quadros ou cache de dados pessoais.
_CABECALHOS_SEGURANCA: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-site"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
)
_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
_HSTS = "max-age=63072000; includeSubDomains"


class MiddlewareRequisicao:
    def __init__(
        self, app: ASGIApp, *, prefixo_rotas: str, hsts: bool, prefixo_docs: str | None
    ) -> None:
        self.app = app
        # Os routers dos módulos são incluídos sob este prefixo; o caminho da rota registrado
        # no scope é relativo a ele.
        self.prefixo_rotas = prefixo_rotas
        self.hsts = hsts
        # A Swagger UI (fora de produção) carrega scripts e estilos: não recebe a CSP restrita.
        self.prefixo_docs = prefixo_docs

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        caminho: str = scope["path"]
        inicio = time.perf_counter()
        status = 500
        resposta_iniciada = False

        async def enviar(mensagem: Message) -> None:
            nonlocal status, resposta_iniciada
            if mensagem["type"] == "http.response.start":
                resposta_iniciada = True
                status = mensagem["status"]
                self._acrescentar_cabecalhos(MutableHeaders(scope=mensagem), caminho, request_id)
            await send(mensagem)

        try:
            await self.app(scope, receive, enviar)
        except Exception:
            _log.exception("erro_nao_tratado")
            if resposta_iniciada:
                raise
            resposta = resposta_problema(status=500, instance=caminho, request_id=request_id)
            await resposta(scope, receive, enviar)
        finally:
            # O modelo da rota (/v1/convites/{id}) em vez do caminho real, que pode trazer
            # tokens; sem rota correspondente (404), vai o caminho recebido.
            rota = scope.get("route")
            _log.info(
                "requisicao",
                metodo=scope["method"],
                rota=self.prefixo_rotas + rota.path if rota is not None else caminho,
                status=status,
                duracao_ms=round((time.perf_counter() - inicio) * 1000, 1),
            )

    def _acrescentar_cabecalhos(
        self, cabecalhos: MutableHeaders, caminho: str, request_id: str
    ) -> None:
        cabecalhos["X-Request-ID"] = request_id
        for nome, valor in _CABECALHOS_SEGURANCA:
            cabecalhos.setdefault(nome, valor)
        cabecalhos.setdefault("Cache-Control", "no-store")
        if self.prefixo_docs is None or not caminho.startswith(self.prefixo_docs):
            cabecalhos.setdefault("Content-Security-Policy", _CSP)
        if self.hsts:
            cabecalhos.setdefault("Strict-Transport-Security", _HSTS)
