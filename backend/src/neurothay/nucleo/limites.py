"""Limites de requisição (``docs/07_api.md``, seção 7.10): janela deslizante por chave.

Dois backends com a mesma interface: Redis (compose, CI, homologação e produção; contadores
compartilhados entre instâncias) e memória (testes e desenvolvimento sem Redis; um processo).

**Falha aberta.** Se o Redis cair, o limite deixa de ser aplicado (com aviso no log) em vez de
derrubar o login de todo mundo. O que segura a força bruta nesse intervalo não depende do
Redis: o bloqueio progressivo por conta fica no banco (``credenciais_usuario``) e conta
também os códigos TOTP errados.
"""

import math
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Final, Protocol

import structlog
from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from neurothay.nucleo.erros import ErroAplicacao

_log = structlog.stdlib.get_logger("neurothay.limites")

MINUTO: Final = 60
HORA: Final = 3600


@dataclass(frozen=True)
class Regra:
    nome: str
    limite: int
    janela_s: int


class BackendLimite(Protocol):
    async def consumir(self, chave: str, regra: Regra) -> int | None:
        """Registra uma tentativa; devolve None se cabe no limite, ou os segundos de espera."""

    async def marcar_unico(self, chave: str, ttl_s: int) -> bool:
        """True na primeira marcação da chave dentro do TTL (ex.: código TOTP já usado)."""

    async def fechar(self) -> None: ...


class LimiteMemoria:
    def __init__(self) -> None:
        self._eventos: dict[str, deque[float]] = defaultdict(deque)
        self._unicos: dict[str, float] = {}

    async def consumir(self, chave: str, regra: Regra) -> int | None:
        agora = time.monotonic()
        eventos = self._eventos[chave]
        while eventos and eventos[0] <= agora - regra.janela_s:
            eventos.popleft()
        if len(eventos) >= regra.limite:
            return max(1, math.ceil(eventos[0] + regra.janela_s - agora))
        eventos.append(agora)
        return None

    async def marcar_unico(self, chave: str, ttl_s: int) -> bool:
        agora = time.monotonic()
        expira = self._unicos.get(chave)
        if expira is not None and expira > agora:
            return False
        self._unicos[chave] = agora + ttl_s
        return True

    async def fechar(self) -> None:
        return None


# Remove as entradas fora da janela, conta e, se couber, registra a tentativa atual.
_SCRIPT_JANELA = """
local agora = tonumber(ARGV[1])
local janela = tonumber(ARGV[2])
local limite = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', agora - janela)
if redis.call('ZCARD', KEYS[1]) >= limite then
  local primeiro = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return math.ceil(tonumber(primeiro[2]) + janela - agora)
end
redis.call('ZADD', KEYS[1], agora, ARGV[4])
redis.call('EXPIRE', KEYS[1], janela)
return 0
"""


class LimiteRedis:
    def __init__(self, url: str) -> None:
        self._redis: Redis = Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
        self._script = self._redis.register_script(_SCRIPT_JANELA)
        self._sequencia = 0

    async def consumir(self, chave: str, regra: Regra) -> int | None:
        self._sequencia += 1
        agora = time.time()
        try:
            espera = int(
                await self._script(
                    keys=[f"limite:{chave}"],
                    args=[agora, regra.janela_s, regra.limite, f"{agora}:{self._sequencia}"],
                )
            )
        except RedisError as exc:
            _log.warning("limite_indisponivel", regra=regra.nome, erro=type(exc).__name__)
            return None
        return max(1, espera) if espera > 0 else None

    async def marcar_unico(self, chave: str, ttl_s: int) -> bool:
        try:
            return bool(await self._redis.set(f"unico:{chave}", b"1", nx=True, ex=ttl_s))
        except RedisError as exc:
            _log.warning("limite_indisponivel", regra="unico", erro=type(exc).__name__)
            return True

    async def fechar(self) -> None:
        await self._redis.aclose()


class Limitador:
    """Aplica as regras e devolve 429 ``limite_excedido`` com ``Retry-After``."""

    def __init__(self, backend: BackendLimite) -> None:
        self.backend = backend

    async def exigir(self, *regras_e_chaves: tuple[Regra, str]) -> None:
        espera = 0
        for regra, chave in regras_e_chaves:
            resultado = await self.backend.consumir(f"{regra.nome}:{chave}", regra)
            if resultado is not None:
                espera = max(espera, resultado)
        if espera:
            raise ErroAplicacao(
                429,
                detalhe="Muitas tentativas. Aguarde e tente novamente.",
                cabecalhos={"Retry-After": str(espera)},
            )


def obter_limitador(request: Request) -> Limitador:
    limitador: Limitador = request.app.state.limitador
    return limitador


# Regras da tabela 7.10.
LOGIN_IP_EMAIL_MINUTO = Regra("login_ip_email_min", 5, MINUTO)
LOGIN_IP_EMAIL_HORA = Regra("login_ip_email_h", 20, HORA)
LOGIN_IP_HORA = Regra("login_ip_h", 100, HORA)
SEGUNDO_FATOR_DESAFIO = Regra("2fa_desafio", 5, 5 * MINUTO)
SENHA_EMAIL_HORA = Regra("senha_email_h", 3, HORA)
SENHA_IP_HORA = Regra("senha_ip_h", 10, HORA)
CONVITE_IP_HORA = Regra("convite_ip_h", 10, HORA)
