"""Autenticação e autorização de cada requisição (``docs/05_arquitetura.md``, seção 5.6).

Os passos 2 a 6 do ciclo de vida são *dependencies* do FastAPI, para que nenhum endpoint
"esqueça" um passo:

2. **Autenticação**: JWT Ed25519 válido; perfis da equipe precisam de ``otp`` em ``amr``.
3. **Clínica do token** (nunca da URL) vira ``app.clinica_id`` na transação (RLS).
4. **Vínculo ativo** do usuário naquela clínica e perfil, e clínica ativa: conferidos a cada
   requisição, então suspender um vínculo corta o acesso na hora.
5. **RBAC**: o perfil está na lista da ação em :data:`PERMISSOES` (o ``x-perfis`` do
   ``openapi.yaml``; ``tests/permissoes`` confere as duas listas).
6. **Equipe da criança** (``EscopoCrianca.EQUIPE``) para o profissional, e vínculo do
   responsável com ``pode_acessar_portal`` (``EscopoCrianca.PROPRIA``).

A dependency abre a transação e a entrega ao endpoint em :class:`Contexto`; o COMMIT acontece
quando o endpoint termina sem erro, **antes** de a resposta sair (``scope="function"``), e a
auditoria da ação entra nessa mesma transação. Negativas (:class:`AcessoNegado`, inclusive as
levantadas pelo serviço) desfazem a transação e são auditadas numa transação própria, com
``resultado = negado`` e o ``codigo`` do erro.
"""

import enum
import uuid
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Final
from zoneinfo import ZoneInfo

from fastapi import Depends, Request
from sqlalchemy import TextClause, text
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.nucleo.auditoria import Ator, Origem, Resultado, auditar, origem_da_requisicao
from neurothay.nucleo.banco import Engines, sessao_clinica, sessao_global
from neurothay.nucleo.erros import ErroAplicacao
from neurothay.nucleo.seguranca import AssinadorJwt, TokenInvalido

GESTOR: Final = "gestor"
RECEPCAO: Final = "recepcao"
PROFISSIONAL: Final = "profissional"
RESPONSAVEL: Final = "responsavel"
OPERADOR: Final = "operador"
PERFIS_CLINICA: Final = frozenset({GESTOR, RECEPCAO, PROFISSIONAL, RESPONSAVEL})
# 2FA obrigatório (docs/05_arquitetura.md, seção 5.8); o operador também é obrigado.
PERFIS_EQUIPE: Final = frozenset({GESTOR, RECEPCAO, PROFISSIONAL})
TODOS_OS_PERFIS: Final = PERFIS_CLINICA | {OPERADOR}

# Matriz de permissões (docs/07_api.md, seção 7.11) das operações implementadas: ação ->
# perfis. Cada valor é o x-perfis da operação no openapi.yaml.
PERMISSOES: Final[dict[str, frozenset[str]]] = {
    "plataforma.clinica.listar": frozenset({OPERADOR}),
    "plataforma.clinica.criar": frozenset({OPERADOR}),
    "plataforma.clinica.status": frozenset({OPERADOR}),
    "funcionario.listar": frozenset({GESTOR}),
    "vinculo.alterar": frozenset({GESTOR}),
    "convite.listar": frozenset({GESTOR, RECEPCAO}),
    "convite.criar": frozenset({GESTOR, RECEPCAO}),
    "convite.revogar": frozenset({GESTOR, RECEPCAO}),
    "equipe.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "equipe.incluir": frozenset({GESTOR}),
    "equipe.encerrar": frozenset({GESTOR}),
    "termo.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "termo.publicar": frozenset({GESTOR}),
    "crianca.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "crianca.criar": frozenset({GESTOR, RECEPCAO}),
    "crianca.ler": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "crianca.atualizar": frozenset({GESTOR, RECEPCAO}),
    "responsavel.criar": frozenset({GESTOR, RECEPCAO}),
    "responsavel.atualizar": frozenset({GESTOR, RECEPCAO}),
    "crianca.responsavel.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "crianca.responsavel.vincular": frozenset({GESTOR, RECEPCAO}),
    "crianca.responsavel.atualizar": frozenset({GESTOR, RECEPCAO}),
    "consentimento.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "consentimento.registrar": frozenset({GESTOR, RECEPCAO}),
    "consentimento.revogar": frozenset({GESTOR, RECEPCAO}),
    "crianca.perfil_clinico.ler": frozenset({PROFISSIONAL}),
    "crianca.perfil_clinico.salvar": frozenset({PROFISSIONAL}),
    "diagnostico.registrar": frozenset({PROFISSIONAL}),
    "diagnostico.atualizar": frozenset({PROFISSIONAL}),
    "crianca.item_perfil.criar": frozenset({PROFISSIONAL}),
    "crianca.item_perfil.atualizar": frozenset({PROFISSIONAL}),
    "crianca.item_perfil.remover": frozenset({PROFISSIONAL}),
    "profissional.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "profissional.ler": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "profissional.criar": frozenset({GESTOR}),
    "profissional.atualizar": frozenset({GESTOR}),
    "clinica.ler": frozenset({GESTOR, RECEPCAO, PROFISSIONAL, RESPONSAVEL}),
    "clinica.atualizar": frozenset({GESTOR}),
    "sala.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "sala.criar": frozenset({GESTOR}),
    "sala.atualizar": frozenset({GESTOR}),
    "disponibilidade.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "disponibilidade.criar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "disponibilidade.remover": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "agendamento.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "agendamento.ler": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "agendamento.criar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "agendamento.remarcar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "agendamento.status": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "serie_agendamento.criar": frozenset({GESTOR, RECEPCAO}),
    "serie_agendamento.encerrar": frozenset({GESTOR, RECEPCAO}),
    "indicadores.ler": frozenset({GESTOR}),
    "painel.meu_dia": frozenset({PROFISSIONAL}),
    "area.listar": frozenset({GESTOR, PROFISSIONAL}),
    "area.criar": frozenset({GESTOR, PROFISSIONAL}),
    "area.atualizar": frozenset({GESTOR, PROFISSIONAL}),
    "habilidade.listar": frozenset({GESTOR, PROFISSIONAL}),
    "habilidade.criar": frozenset({GESTOR, PROFISSIONAL}),
    "habilidade.atualizar": frozenset({GESTOR, PROFISSIONAL}),
    "plano.listar": frozenset({PROFISSIONAL}),
    "plano.ler": frozenset({PROFISSIONAL}),
    "plano.criar_rascunho": frozenset({PROFISSIONAL}),
    "plano.atualizar": frozenset({PROFISSIONAL}),
    "plano.publicar": frozenset({PROFISSIONAL}),
    "plano.encerrar": frozenset({PROFISSIONAL}),
    "objetivo.criar": frozenset({PROFISSIONAL}),
    "objetivo.atualizar": frozenset({PROFISSIONAL}),
    "objetivo.remover": frozenset({PROFISSIONAL}),
    "plano.item.criar": frozenset({PROFISSIONAL}),
    "plano.item.atualizar": frozenset({PROFISSIONAL}),
    "plano.item.remover": frozenset({PROFISSIONAL}),
    "sessao.listar": frozenset({PROFISSIONAL}),
    "sessao.registrar": frozenset({PROFISSIONAL}),
    "sessao.ler": frozenset({PROFISSIONAL}),
    "sessao.atualizar": frozenset({PROFISSIONAL}),
    "sessao.finalizar": frozenset({PROFISSIONAL}),
    "sessao.invalidar": frozenset({PROFISSIONAL}),
    "observacao_profissional.listar": frozenset({PROFISSIONAL}),
    "observacao_profissional.criar": frozenset({PROFISSIONAL}),
    "observacao_profissional.invalidar": frozenset({PROFISSIONAL}),
    "evolucao.ler": frozenset({PROFISSIONAL}),
    "relatorio.listar": frozenset({PROFISSIONAL}),
    "relatorio.criar": frozenset({PROFISSIONAL}),
    "relatorio.ler": frozenset({PROFISSIONAL}),
    "relatorio.editar": frozenset({PROFISSIONAL}),
    "relatorio.finalizar": frozenset({PROFISSIONAL}),
    "relatorio.liberar": frozenset({PROFISSIONAL}),
    "relatorio.baixar": frozenset({PROFISSIONAL}),
    "observacao_responsavel.listar": frozenset({PROFISSIONAL}),
    "atividade_casa.listar": frozenset({PROFISSIONAL}),
    "atividade_casa.criar": frozenset({PROFISSIONAL}),
    "atividade_casa.atualizar": frozenset({PROFISSIONAL}),
    "comunicado.listar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "comunicado.criar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "comunicado.publicar": frozenset({GESTOR, RECEPCAO, PROFISSIONAL}),
    "portal.crianca.listar": frozenset({RESPONSAVEL}),
    "portal.inicio": frozenset({RESPONSAVEL}),
    "portal.agenda.ler": frozenset({RESPONSAVEL}),
    "portal.evolucao.ler": frozenset({RESPONSAVEL}),
    "portal.relatorio.listar": frozenset({RESPONSAVEL}),
    "portal.relatorio.baixar": frozenset({RESPONSAVEL}),
    "portal.atividade_casa.listar": frozenset({RESPONSAVEL}),
    "portal.comunicado.listar": frozenset({RESPONSAVEL}),
    "portal.comunicado.lido": frozenset({RESPONSAVEL}),
    "portal.observacao.listar": frozenset({RESPONSAVEL}),
    "portal.observacao.criar": frozenset({RESPONSAVEL}),
    "portal.observacao.retirar": frozenset({RESPONSAVEL}),
}


def permissoes_do_perfil(perfil: str) -> list[str]:
    """Ações permitidas ao perfil (``UsuarioAtual.contexto_atual.permissoes``)."""
    return sorted(acao for acao, perfis in PERMISSOES.items() if perfil in perfis)


class EscopoCrianca(enum.Enum):
    """Regra de acesso à criança do parâmetro de caminho ``id``."""

    CLINICA = "clinica"  # só a existência na clínica do contexto (404 se não)
    EQUIPE = "equipe"  # profissional só com vínculo ativo em equipe_crianca
    PROPRIA = "propria"  # responsável só com vínculo ativo e pode_acessar_portal
    # Rota sem criança no caminho (listas): o serviço filtra pela equipe do profissional.
    LISTA = "lista"


# Rotas cujo ``id`` é de um recurso da criança (diagnóstico, item do perfil): recebe os
# parâmetros de caminho e devolve a consulta (parâmetro ``:id``) que acha a criança dona do
# recurso, ou None se o caminho não aponta para nenhum recurso (404).
CriancaDoRecurso = Callable[[Mapping[str, Any]], TextClause | None]


class AcessoNegado(Exception):
    """Negativa auditada (403). Pode vir da dependency ou de uma regra do serviço."""

    def __init__(
        self,
        codigo: str = "sem_permissao",
        *,
        detalhe: str | None = None,
        crianca_id: uuid.UUID | None = None,
        recurso_tipo: str | None = None,
        recurso_id: uuid.UUID | None = None,
    ) -> None:
        self.codigo = codigo
        self.detalhe = detalhe
        self.crianca_id = crianca_id
        self.recurso_tipo = recurso_tipo
        self.recurso_id = recurso_id
        super().__init__(codigo)


def nao_autenticado(codigo: str = "nao_autenticado", detalhe: str | None = None) -> ErroAplicacao:
    return ErroAplicacao(
        401, codigo=codigo, detalhe=detalhe, cabecalhos={"WWW-Authenticate": "Bearer"}
    )


SEGUNDO_FATOR_NECESSARIO: Final = "segundo_fator_necessario"


@dataclass(frozen=True)
class Token:
    """Claims do access token já verificado."""

    usuario_id: uuid.UUID
    amr: tuple[str, ...]
    clinica_id: uuid.UUID | None = None
    perfil: str | None = None
    profissional_id: uuid.UUID | None = None
    configuracao: bool = False  # token do primeiro acesso: só /auth/2fa/configurar e /ativar

    @property
    def com_otp(self) -> bool:
        return "otp" in self.amr

    @classmethod
    def das_claims(cls, claims: dict[str, Any]) -> "Token":
        def uuid_ou_nada(chave: str) -> uuid.UUID | None:
            valor = claims.get(chave)
            return uuid.UUID(valor) if valor else None

        perfil = claims.get("perfil")
        if perfil is not None and perfil not in TODOS_OS_PERFIS:
            raise TokenInvalido("perfil")
        return cls(
            usuario_id=uuid.UUID(claims["sub"]),
            amr=tuple(claims.get("amr", ())),
            clinica_id=uuid_ou_nada("cid"),
            perfil=perfil,
            profissional_id=uuid_ou_nada("pid"),
            configuracao=bool(claims.get("cfg", False)),
        )

    @property
    def ator(self) -> Ator:
        return Ator(
            usuario_id=self.usuario_id,
            clinica_id=self.clinica_id,
            perfil=self.perfil,
            operador=self.perfil == OPERADOR,
        )


def ler_token(request: Request) -> Token:
    """Passo 2: ``Authorization: Bearer`` com JWT válido (401 ``nao_autenticado``)."""
    esquema, _, credencial = request.headers.get("authorization", "").partition(" ")
    if esquema.lower() != "bearer" or not credencial:
        raise nao_autenticado()
    assinador: AssinadorJwt = request.app.state.assinador
    try:
        return Token.das_claims(assinador.verificar(credencial.strip(), tipo="access"))
    except (TokenInvalido, ValueError, KeyError) as exc:
        raise nao_autenticado() from exc


@dataclass
class Contexto:
    """Quem chama, em qual clínica e perfil, com a transação aberta pela dependency."""

    usuario_id: uuid.UUID
    perfil: str
    clinica_id: uuid.UUID | None
    sessao: AsyncSession
    origem: Origem
    acao: str
    hoje: date
    profissional_id: uuid.UUID | None = None
    responsavel_id: uuid.UUID | None = None
    # Fuso da clínica (IANA): datas "de hoje" e horários locais da agenda.
    fuso_horario: str = "America/Sao_Paulo"
    # Criança verificada pelo escopo da rota (ou None sem escopo de criança).
    crianca_id: uuid.UUID | None = None

    @property
    def fuso(self) -> ZoneInfo:
        return ZoneInfo(self.fuso_horario)

    @property
    def ator(self) -> Ator:
        return Ator(
            usuario_id=self.usuario_id,
            clinica_id=self.clinica_id,
            perfil=self.perfil,
            operador=self.perfil == OPERADOR,
        )

    @property
    def clinica(self) -> uuid.UUID:
        """A clínica do contexto (só rotas de clínica; o operador não tem clínica)."""
        if self.clinica_id is None:  # pragma: no cover - garantido pela dependency
            raise RuntimeError("rota de clínica sem clínica no contexto")
        return self.clinica_id

    async def auditar(
        self,
        acao: str | None = None,
        *,
        resultado: Resultado = "sucesso",
        recurso_tipo: str | None = None,
        recurso_id: uuid.UUID | None = None,
        crianca_id: uuid.UUID | None = None,
        detalhes: dict[str, Any] | None = None,
    ) -> None:
        """Evento na transação da operação (sem conteúdo, só metadados)."""
        await auditar(
            self.sessao,
            acao or self.acao,
            ator=self.ator,
            origem=self.origem,
            resultado=resultado,
            recurso_tipo=recurso_tipo,
            recurso_id=recurso_id,
            crianca_id=crianca_id,
            detalhes=detalhes,
        )


_VINCULO = text("""
SELECT v.status AS vinculo, c.status AS clinica, u.status AS usuario,
       c.fuso_horario,
       p.id AS profissional_id, r.id AS responsavel_id
  FROM vinculos v
  JOIN clinicas c ON c.id = v.clinica_id
  JOIN usuarios u ON u.id = v.usuario_id
  LEFT JOIN profissionais p ON p.clinica_id = v.clinica_id AND p.usuario_id = v.usuario_id
  LEFT JOIN responsaveis r ON r.clinica_id = v.clinica_id AND r.usuario_id = v.usuario_id
 WHERE v.usuario_id = app_usuario_id() AND v.clinica_id = app_clinica_id() AND v.perfil = :perfil
""")
_OPERADOR = text("SELECT 1 FROM operadores_plataforma WHERE usuario_id = app_usuario_id()")
_CRIANCA = text("SELECT 1 FROM criancas WHERE id = :crianca_id")
_NA_EQUIPE = text("""
SELECT 1 FROM equipe_crianca
 WHERE crianca_id = :crianca_id AND profissional_id = :profissional_id
   AND inicio <= :hoje AND (fim IS NULL OR fim >= :hoje)
""")
_DO_RESPONSAVEL = text("""
SELECT 1 FROM crianca_responsavel
 WHERE crianca_id = :crianca_id AND responsavel_id = :responsavel_id AND pode_acessar_portal
   AND inicio <= :hoje AND (fim IS NULL OR fim >= :hoje)
""")


async def _verificar_escopo(
    ctx: Contexto, escopo: EscopoCrianca, request: Request, recurso: CriancaDoRecurso | None
) -> None:
    """Passo 6. Criança de outra clínica (ou inexistente) é 404: a RLS a esconde."""
    if escopo is EscopoCrianca.LISTA:
        return
    try:
        id_caminho = uuid.UUID(str(request.path_params["id"]))
    except ValueError as exc:
        raise ErroAplicacao(404) from exc
    if recurso is None:
        crianca_id: uuid.UUID | None = id_caminho
        if await ctx.sessao.scalar(_CRIANCA, {"crianca_id": crianca_id}) is None:
            raise ErroAplicacao(404)
    else:
        consulta = recurso(request.path_params)
        crianca_id = (
            None if consulta is None else await ctx.sessao.scalar(consulta, {"id": id_caminho})
        )
        if crianca_id is None:
            raise ErroAplicacao(404)
    ctx.crianca_id = crianca_id
    if escopo is EscopoCrianca.EQUIPE and ctx.perfil == PROFISSIONAL:
        na_equipe = ctx.profissional_id is not None and await ctx.sessao.scalar(
            _NA_EQUIPE,
            {"crianca_id": crianca_id, "profissional_id": ctx.profissional_id, "hoje": ctx.hoje},
        )
        if not na_equipe:
            raise AcessoNegado(
                "fora_da_equipe",
                detalhe="A criança não está na sua equipe.",
                crianca_id=crianca_id,
            )
    if escopo is EscopoCrianca.PROPRIA and ctx.perfil == RESPONSAVEL:
        propria = ctx.responsavel_id is not None and await ctx.sessao.scalar(
            _DO_RESPONSAVEL,
            {"crianca_id": crianca_id, "responsavel_id": ctx.responsavel_id, "hoje": ctx.hoje},
        )
        if not propria:
            raise AcessoNegado(crianca_id=crianca_id)


async def auditar_negado(
    engines: Engines, token: Token, origem: Origem, acao: str, negado: AcessoNegado
) -> None:
    """Negativa numa transação própria, com o papel que pode gravar aquele ator."""
    ator = token.ator

    async def gravar(sessao: AsyncSession) -> None:
        await auditar(
            sessao,
            acao,
            ator=ator,
            origem=origem,
            resultado="negado",
            recurso_tipo=negado.recurso_tipo,
            recurso_id=negado.recurso_id,
            crianca_id=negado.crianca_id,
            detalhes={"codigo": negado.codigo},
        )

    if token.clinica_id is not None:
        async with sessao_clinica(
            engines.app, token.clinica_id, usuario_id=token.usuario_id, request_id=origem.request_id
        ) as sessao:
            await gravar(sessao)
    elif ator.operador:
        async with sessao_global(engines.plataforma, request_id=origem.request_id) as sessao:
            await gravar(sessao)
    else:
        async with sessao_global(engines.auth, request_id=origem.request_id) as sessao:
            await gravar(sessao)


def erro_negado(negado: AcessoNegado) -> ErroAplicacao:
    detalhes = {
        "fora_da_equipe": "A criança não está na sua equipe.",
        "clinica_suspensa": "A clínica está suspensa.",
    }
    return ErroAplicacao(
        403, codigo=negado.codigo, detalhe=negado.detalhe or detalhes.get(negado.codigo)
    )


@asynccontextmanager
async def _contexto_operador(
    engines: Engines, token: Token, origem: Origem, acao: str
) -> AsyncIterator[Contexto]:
    async with sessao_global(
        engines.plataforma, usuario_id=token.usuario_id, request_id=origem.request_id
    ) as sessao:
        if (
            await sessao.scalar(_OPERADOR) is None
        ):  # deixou de ser operador depois de receber o token
            raise nao_autenticado()
        yield Contexto(
            usuario_id=token.usuario_id,
            perfil=OPERADOR,
            clinica_id=None,
            sessao=sessao,
            origem=origem,
            acao=acao,
            hoje=datetime.now(UTC).date(),
        )


@asynccontextmanager
async def _contexto_clinica(
    engines: Engines,
    token: Token,
    origem: Origem,
    acao: str,
    perfis: frozenset[str],
    escopo: EscopoCrianca | None,
    recurso: CriancaDoRecurso | None,
    request: Request,
) -> AsyncIterator[Contexto]:
    assert token.clinica_id is not None  # noqa: S101 - garantido por quem chama
    assert token.perfil is not None  # noqa: S101
    async with sessao_clinica(
        engines.app, token.clinica_id, usuario_id=token.usuario_id, request_id=origem.request_id
    ) as sessao:
        linha = (await sessao.execute(_VINCULO, {"perfil": token.perfil})).one_or_none()
        if linha is None or linha.vinculo != "ativo" or linha.usuario != "ativo":
            raise nao_autenticado(detalhe="O acesso a esta clínica não está mais ativo.")
        if linha.clinica != "ativa":
            raise AcessoNegado("clinica_suspensa")
        if token.perfil not in perfis:
            raise AcessoNegado()
        ctx = Contexto(
            usuario_id=token.usuario_id,
            perfil=token.perfil,
            clinica_id=token.clinica_id,
            sessao=sessao,
            origem=origem,
            acao=acao,
            # Data de hoje no fuso da clínica (calculada aqui: não depende da base de fusos
            # do servidor PostgreSQL).
            hoje=datetime.now(ZoneInfo(linha.fuso_horario)).date(),
            fuso_horario=linha.fuso_horario,
            profissional_id=linha.profissional_id,
            responsavel_id=linha.responsavel_id,
        )
        if escopo is not None:
            await _verificar_escopo(ctx, escopo, request, recurso)
        yield ctx


def _dependencia(
    acao: str, escopo: EscopoCrianca | None, recurso: CriancaDoRecurso | None
) -> Callable[[Request], AsyncIterator[Contexto]]:
    perfis = PERMISSOES[acao]

    async def exigir(request: Request) -> AsyncIterator[Contexto]:
        token = ler_token(request)
        if token.configuracao:
            raise nao_autenticado(SEGUNDO_FATOR_NECESSARIO, "Configure o segundo fator.")
        origem = origem_da_requisicao(request)
        engines: Engines = request.app.state.engines
        try:
            if token.perfil == OPERADOR:
                if OPERADOR not in perfis:
                    raise AcessoNegado()
                if not token.com_otp:
                    raise nao_autenticado(SEGUNDO_FATOR_NECESSARIO)
                async with _contexto_operador(engines, token, origem, acao) as ctx:
                    yield ctx
                return
            if token.clinica_id is None or token.perfil is None:
                raise AcessoNegado(detalhe="Escolha uma clínica e um perfil.")
            if token.perfil in PERFIS_EQUIPE and not token.com_otp:
                raise nao_autenticado(SEGUNDO_FATOR_NECESSARIO)
            async with _contexto_clinica(
                engines, token, origem, acao, perfis, escopo, recurso, request
            ) as ctx:
                yield ctx
        except AcessoNegado as negado:
            await auditar_negado(engines, token, origem, acao, negado)
            raise erro_negado(negado) from None

    exigir.__perfis__ = perfis  # type: ignore[attr-defined]
    regra_equipe = escopo in {EscopoCrianca.EQUIPE, EscopoCrianca.LISTA}
    exigir.__regra_equipe__ = regra_equipe  # type: ignore[attr-defined]
    return exigir


def exigir_permissao(
    acao: str, escopo: EscopoCrianca | None = None, *, recurso: CriancaDoRecurso | None = None
) -> Any:
    """``Depends`` que entrega o :class:`Contexto` autorizado para ``acao``.

    Uso: ``ctx: Annotated[Contexto, exigir_permissao("convite.criar")]``. Com ``escopo`` (e
    ``recurso``, quando o ``id`` do caminho não é a criança), ``ctx.crianca_id`` é a criança
    verificada.
    """
    return Depends(_dependencia(acao, escopo, recurso), scope="function")


def marcar_perfis[F: Callable[..., Any]](perfis: frozenset[str]) -> Callable[[F], F]:
    """Marca uma dependency de autenticação própria (token sem clínica, cookie) com os perfis
    que ela aceita, para o teste que compara as rotas com o ``x-perfis`` do contrato."""

    def marcar(funcao: F) -> F:
        funcao.__perfis__ = perfis  # type: ignore[attr-defined]
        funcao.__regra_equipe__ = False  # type: ignore[attr-defined]
        return funcao

    return marcar
