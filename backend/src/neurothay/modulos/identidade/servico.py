"""Regras do módulo de identidade: login, 2FA, sessões de refresh, senha, convites e vínculos.

Papéis do banco por fluxo (``docs/06_banco_de_dados.md``, seção 6.3):

* ``neurothay_auth`` (``engines.auth``): credenciais, sessões de refresh, tokens de senha,
  leitura dos vínculos do próprio usuário (``app.usuario_id``) e localização de convites pelo
  hash do token;
* ``neurothay_app`` (``engines.app``, sempre com uma clínica na transação): convites, vínculos
  e o aceite do convite (criação do vínculo), que são dados da clínica;
* ``neurothay_plataforma``: o convite do primeiro gestor, chamado pelo módulo ``clinica``.

Interface pública para outros módulos e para o worker: :func:`convidar_primeiro_gestor`,
:func:`enviar_email_convite` e :func:`enviar_email_redefinicao_senha`.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import httpx
from fastapi import Request
from sqlalchemy import Row, and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.config import Config
from neurothay.modulos.identidade import emails
from neurothay.modulos.identidade.esquemas import (
    Ativacao2fa,
    ConsultaConvite,
    ContextoAtual,
    ContextoDisponivel,
    Convite,
    ConviteEntrada,
    PaginaVinculos,
    ResultadoLogin,
    Tokens,
    UsuarioAtual,
    Vinculo,
)
from neurothay.modulos.identidade.modelos import (
    Convite as ConviteModelo,
)
from neurothay.modulos.identidade.modelos import (
    CredencialUsuario,
    OperadorPlataforma,
    SessaoAutenticacao,
    TokenRedefinicaoSenha,
    Usuario,
)
from neurothay.modulos.identidade.modelos import (
    Vinculo as VinculoModelo,
)
from neurothay.nucleo.auditoria import Ator, Origem, auditar
from neurothay.nucleo.autorizacao import (
    OPERADOR,
    PERFIS_EQUIPE,
    PROFISSIONAL,
    RECEPCAO,
    RESPONSAVEL,
    AcessoNegado,
    Contexto,
    Token,
    nao_autenticado,
    permissoes_do_perfil,
)
from neurothay.nucleo.banco import Engines, sessao_clinica, sessao_global
from neurothay.nucleo.email import EnviadorEmail
from neurothay.nucleo.erros import ErroAplicacao, erro_campo
from neurothay.nucleo.fila import enfileirar
from neurothay.nucleo.limites import (
    CONVITE_IP_HORA,
    LOGIN_IP_EMAIL_HORA,
    LOGIN_IP_EMAIL_MINUTO,
    LOGIN_IP_HORA,
    SEGUNDO_FATOR_DESAFIO,
    SENHA_EMAIL_HORA,
    SENHA_IP_HORA,
    Limitador,
)
from neurothay.nucleo.paginacao import Cursores, Paginacao
from neurothay.nucleo.seguranca import (
    DURACAO_ACCESS_S,
    DURACAO_DESAFIO_S,
    AssinadorJwt,
    CifraTotp,
    Senhas,
    TokenInvalido,
    consumir_codigo_recuperacao,
    hash_token,
    novo_segredo_totp,
    novo_token,
    novos_codigos_recuperacao,
    passo_totp_valido,
    problemas_da_senha,
    senha_vazada,
    uri_totp,
)

NOME_COOKIE: Final = "nc_refresh"
CAMINHO_COOKIE: Final = "/v1/auth"
DURACAO_REFRESH: Final = timedelta(days=7)
DURACAO_CONVITE: Final = timedelta(hours=72)
DURACAO_REDEFINICAO: Final = timedelta(hours=1)
FALHAS_ATE_BLOQUEIO: Final = 5
BLOQUEIO_MAXIMO_MIN: Final = 60
TAREFA_EMAIL_CONVITE: Final = "enviar_email_convite"
TAREFA_EMAIL_SENHA: Final = "enviar_email_redefinicao_senha"


@dataclass(frozen=True)
class Identidade:
    """Recursos do módulo, criados uma vez em ``criar_app``."""

    config: Config
    engines: Engines
    assinador: AssinadorJwt
    senhas: Senhas
    cifra: CifraTotp
    limitador: Limitador
    http: httpx.AsyncClient


def obter_identidade(request: Request) -> Identidade:
    identidade: Identidade = request.app.state.identidade
    return identidade


def _agora() -> datetime:
    return datetime.now(UTC)


def _credenciais_invalidas() -> ErroAplicacao:
    # Mesma resposta para e-mail inexistente, senha errada, conta bloqueada ou inativa.
    return nao_autenticado(detalhe="E-mail ou senha incorretos.")


async def _definir_usuario(sessao: AsyncSession, usuario_id: uuid.UUID) -> None:
    await sessao.execute(
        text("SELECT set_config('app.usuario_id', :u, true)"), {"u": str(usuario_id)}
    )


def _bloqueio(tentativas: int, agora: datetime) -> datetime | None:
    if tentativas < FALHAS_ATE_BLOQUEIO:
        return None
    minutos = min(2 ** (tentativas - FALHAS_ATE_BLOQUEIO), BLOQUEIO_MAXIMO_MIN)
    return agora + timedelta(minutes=minutos)


async def _registrar_falha(
    sessao: AsyncSession, usuario_id: uuid.UUID, tentativas: int, agora: datetime
) -> None:
    """Bloqueio progressivo por conta: depois de 5 falhas, 1, 2, 4... até 60 minutos."""
    await sessao.execute(
        update(CredencialUsuario)
        .where(CredencialUsuario.usuario_id == usuario_id)
        .values(tentativas_falhas=tentativas + 1, bloqueado_ate=_bloqueio(tentativas + 1, agora))
    )


async def _zerar_falhas(sessao: AsyncSession, usuario_id: uuid.UUID) -> None:
    await sessao.execute(
        update(CredencialUsuario)
        .where(CredencialUsuario.usuario_id == usuario_id)
        .values(tentativas_falhas=0, bloqueado_ate=None)
    )


# ---------------------------------------------------------------------------- tokens


def _emitir_access(
    ident: Identidade,
    usuario_id: uuid.UUID,
    *,
    com_otp: bool,
    clinica_id: uuid.UUID | None = None,
    perfil: str | None = None,
    profissional_id: uuid.UUID | None = None,
    configuracao: bool = False,
) -> Tokens:
    claims: dict[str, Any] = {
        "sub": str(usuario_id),
        "amr": ["pwd", "otp"] if com_otp else ["pwd"],
    }
    if clinica_id is not None:
        claims["cid"] = str(clinica_id)
    if perfil is not None:
        claims["perfil"] = perfil
    if profissional_id is not None:
        claims["pid"] = str(profissional_id)
    if configuracao:
        claims["cfg"] = True
    return Tokens(
        access_token=ident.assinador.emitir(claims, duracao_s=DURACAO_ACCESS_S, tipo="access")
    )


_CONTEXTOS = text("""
SELECT v.clinica_id, c.nome, array_agg(v.perfil ORDER BY v.perfil) AS perfis
  FROM vinculos v JOIN clinicas c ON c.id = v.clinica_id
 WHERE v.usuario_id = app_usuario_id() AND v.status = 'ativo' AND c.status = 'ativa'
 GROUP BY v.clinica_id, c.nome
 ORDER BY c.nome, v.clinica_id
""")
_VINCULO_DO_USUARIO = text("""
SELECT c.status FROM vinculos v JOIN clinicas c ON c.id = v.clinica_id
 WHERE v.usuario_id = app_usuario_id() AND v.clinica_id = :clinica_id AND v.perfil = :perfil
   AND v.status = 'ativo'
""")
_EXIGE_2FA = text("""
SELECT EXISTS (SELECT 1 FROM operadores_plataforma WHERE usuario_id = app_usuario_id())
    OR EXISTS (SELECT 1 FROM vinculos WHERE usuario_id = app_usuario_id() AND status = 'ativo'
                AND perfil IN ('gestor', 'recepcao', 'profissional'))
""")
_PROFISSIONAL_DO_USUARIO = text("SELECT id FROM profissionais WHERE usuario_id = app_usuario_id()")


async def _contextos(sessao: AsyncSession) -> list[ContextoDisponivel]:
    """Clínicas e perfis do usuário de ``app.usuario_id`` (vínculo e clínica ativos)."""
    return [
        ContextoDisponivel(
            clinica_id=linha.clinica_id, clinica_nome=linha.nome, perfis=linha.perfis
        )
        for linha in await sessao.execute(_CONTEXTOS)
    ]


async def _e_operador(sessao: AsyncSession, usuario_id: uuid.UUID) -> bool:
    return (
        await sessao.scalar(
            select(OperadorPlataforma.usuario_id).where(OperadorPlataforma.usuario_id == usuario_id)
        )
        is not None
    )


async def _profissional_id(
    ident: Identidade, clinica_id: uuid.UUID, usuario_id: uuid.UUID, perfil: str
) -> uuid.UUID | None:
    """``pid`` do token: ``profissionais`` é dado da clínica, lido pelo papel da API."""
    if perfil != PROFISSIONAL:
        return None
    async with sessao_clinica(ident.engines.app, clinica_id, usuario_id=usuario_id) as sessao:
        profissional_id: uuid.UUID | None = await sessao.scalar(_PROFISSIONAL_DO_USUARIO)
        return profissional_id


async def _criar_sessao(
    sessao: AsyncSession,
    usuario_id: uuid.UUID,
    origem: Origem,
    *,
    familia_id: uuid.UUID | None = None,
    clinica_id: uuid.UUID | None = None,
    perfil: str | None = None,
    segundo_fator_em: datetime | None = None,
) -> str:
    """Nova linha em ``sessoes_autenticacao`` (só o hash do refresh token)."""
    token = novo_token()
    agora = _agora()
    sessao.add(
        SessaoAutenticacao(
            usuario_id=usuario_id,
            familia_id=familia_id or uuid.uuid4(),
            token_hash=hash_token(token),
            clinica_id=clinica_id,
            perfil=perfil,
            segundo_fator_em=segundo_fator_em,
            ip=origem.ip,
            user_agent=origem.user_agent,
            criado_em=agora,
            expira_em=agora + DURACAO_REFRESH,
        )
    )
    await sessao.flush()
    return token


async def _revogar_familia(sessao: AsyncSession, familia_id: uuid.UUID, motivo: str) -> None:
    await sessao.execute(
        update(SessaoAutenticacao)
        .where(
            SessaoAutenticacao.familia_id == familia_id, SessaoAutenticacao.revogado_em.is_(None)
        )
        .values(revogado_em=func.now(), motivo_revogacao=motivo)
    )


async def _revogar_sessoes(
    sessao: AsyncSession, usuario_id: uuid.UUID, motivo: str, clinica_id: uuid.UUID | None = None
) -> None:
    condicoes = [
        SessaoAutenticacao.usuario_id == usuario_id,
        SessaoAutenticacao.revogado_em.is_(None),
    ]
    if clinica_id is not None:
        condicoes.append(SessaoAutenticacao.clinica_id == clinica_id)
    await sessao.execute(
        update(SessaoAutenticacao)
        .where(*condicoes)
        .values(revogado_em=func.now(), motivo_revogacao=motivo)
    )


async def _concluir(
    ident: Identidade, sessao: AsyncSession, usuario_id: uuid.UUID, origem: Origem, *, com_otp: bool
) -> tuple[ResultadoLogin, str]:
    """Senha (e 2FA, quando exigido) conferidos: abre a família de refresh e emite o token.

    Operador: token ``perfil=operador``. Um só contexto (clínica e perfil): token daquele
    contexto. Vários (ou nenhum): token sem contexto, só para ``/me`` e ``/auth/contexto``.
    """
    await _definir_usuario(sessao, usuario_id)
    segundo_fator_em = _agora() if com_otp else None
    if await _e_operador(sessao, usuario_id):
        refresh = await _criar_sessao(sessao, usuario_id, origem, segundo_fator_em=segundo_fator_em)
        tokens = _emitir_access(ident, usuario_id, com_otp=com_otp, perfil=OPERADOR)
        return ResultadoLogin(etapa="concluido", tokens=tokens), refresh
    contextos = await _contextos(sessao)
    if len(contextos) == 1 and len(contextos[0].perfis) == 1:
        clinica_id, perfil = contextos[0].clinica_id, contextos[0].perfis[0]
        refresh = await _criar_sessao(
            sessao,
            usuario_id,
            origem,
            clinica_id=clinica_id,
            perfil=perfil,
            segundo_fator_em=segundo_fator_em,
        )
        tokens = _emitir_access(
            ident,
            usuario_id,
            com_otp=com_otp,
            clinica_id=clinica_id,
            perfil=perfil,
            profissional_id=await _profissional_id(ident, clinica_id, usuario_id, perfil),
        )
        return ResultadoLogin(etapa="concluido", tokens=tokens, contextos=contextos), refresh
    refresh = await _criar_sessao(sessao, usuario_id, origem, segundo_fator_em=segundo_fator_em)
    tokens = _emitir_access(ident, usuario_id, com_otp=com_otp)
    return ResultadoLogin(etapa="escolher_contexto", tokens=tokens, contextos=contextos), refresh


async def _apos_senha(
    ident: Identidade,
    sessao: AsyncSession,
    usuario_id: uuid.UUID,
    totp_ativo: bool,
    origem: Origem,
) -> tuple[ResultadoLogin, str | None]:
    """Próxima etapa depois da senha conferida (login ou aceite de convite)."""
    if totp_ativo:
        desafio = ident.assinador.emitir(
            {"sub": str(usuario_id)}, duracao_s=DURACAO_DESAFIO_S, tipo="desafio"
        )
        return ResultadoLogin(etapa="segundo_fator", desafio_2fa=desafio), None
    await _definir_usuario(sessao, usuario_id)
    if await sessao.scalar(_EXIGE_2FA):
        tokens = _emitir_access(ident, usuario_id, com_otp=False, configuracao=True)
        return ResultadoLogin(etapa="configurar_segundo_fator", tokens=tokens), None
    return await _concluir(ident, sessao, usuario_id, origem, com_otp=False)


# ---------------------------------------------------------------------------- login e 2FA


def _ip(origem: Origem) -> str:
    return str(origem.ip) if origem.ip is not None else "desconhecido"


async def login(
    ident: Identidade, email: str, senha: str, origem: Origem
) -> tuple[ResultadoLogin, str | None]:
    ip = _ip(origem)
    await ident.limitador.exigir(
        (LOGIN_IP_EMAIL_MINUTO, f"{ip}:{email}"),
        (LOGIN_IP_EMAIL_HORA, f"{ip}:{email}"),
        (LOGIN_IP_HORA, ip),
    )
    agora = _agora()
    motivo: str | None = None
    resultado: tuple[ResultadoLogin, str | None] | None = None
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        linha = (
            await sessao.execute(
                select(
                    Usuario.id,
                    Usuario.status,
                    CredencialUsuario.senha_hash,
                    CredencialUsuario.tentativas_falhas,
                    CredencialUsuario.bloqueado_ate,
                    CredencialUsuario.totp_ativado_em,
                )
                .join(CredencialUsuario, CredencialUsuario.usuario_id == Usuario.id)
                .where(Usuario.email == email)
                .with_for_update(of=CredencialUsuario)
            )
        ).one_or_none()
        # O hash é verificado sempre (hash falso sem usuário): tempo de resposta equivalente.
        senha_ok = await ident.senhas.verificar(linha.senha_hash if linha else None, senha)
        if linha is None:
            motivo = "usuario_inexistente"
        elif linha.bloqueado_ate is not None and linha.bloqueado_ate > agora:
            motivo = "bloqueado"
        elif not senha_ok:
            motivo = "senha"
            await _registrar_falha(sessao, linha.id, linha.tentativas_falhas, agora)
        elif linha.status != "ativo":
            motivo = "usuario_inativo"
        ator = Ator(usuario_id=linha.id if linha else None)
        if motivo is not None or linha is None:
            await auditar(
                sessao,
                "auth.login",
                ator=ator,
                origem=origem,
                resultado="negado",
                detalhes={"codigo": "nao_autenticado", "motivo": motivo},
            )
        else:
            await _zerar_falhas(sessao, linha.id)
            if ident.senhas.precisa_refazer(linha.senha_hash):
                await sessao.execute(
                    update(CredencialUsuario)
                    .where(CredencialUsuario.usuario_id == linha.id)
                    .values(senha_hash=await ident.senhas.gerar_hash(senha))
                )
            resultado = await _apos_senha(
                ident, sessao, linha.id, linha.totp_ativado_em is not None, origem
            )
            await auditar(
                sessao,
                "auth.login",
                ator=ator,
                origem=origem,
                detalhes={"etapa": resultado[0].etapa},
            )
    if resultado is None:
        raise _credenciais_invalidas()
    return resultado


async def verificar_segundo_fator(
    ident: Identidade, desafio: str, codigo: str, origem: Origem
) -> tuple[ResultadoLogin, str]:
    try:
        claims = ident.assinador.verificar(desafio, tipo="desafio")
        usuario_id = uuid.UUID(claims["sub"])
    except (TokenInvalido, ValueError) as exc:
        raise nao_autenticado(detalhe="Desafio inválido ou expirado. Entre de novo.") from exc
    jti = str(claims["jti"])
    # 5 tentativas por desafio (docs/07_api.md, seção 7.10); depois disso, novo login.
    chave = f"{SEGUNDO_FATOR_DESAFIO.nome}:{jti}"
    if await ident.limitador.backend.consumir(chave, SEGUNDO_FATOR_DESAFIO) is not None:
        raise nao_autenticado(detalhe="Muitas tentativas. Entre de novo.")
    agora = _agora()
    motivo: str | None = None
    resultado: tuple[ResultadoLogin, str] | None = None
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        linha = (
            await sessao.execute(
                select(CredencialUsuario, Usuario.status)
                .join(Usuario, Usuario.id == CredencialUsuario.usuario_id)
                .where(CredencialUsuario.usuario_id == usuario_id)
                .with_for_update(of=CredencialUsuario)
            )
        ).one_or_none()
        metodo = "totp" if len(codigo) == 6 else "recuperacao"
        if linha is None or linha.status != "ativo" or linha[0].totp_ativado_em is None:
            motivo = "invalido"
        elif linha[0].bloqueado_ate is not None and linha[0].bloqueado_ate > agora:
            motivo = "bloqueado"
        else:
            cred: CredencialUsuario = linha[0]
            if metodo == "totp":
                assert cred.totp_segredo_cifrado is not None  # noqa: S101 - CHECK do banco
                passo = passo_totp_valido(
                    ident.cifra.decifrar(cred.totp_segredo_cifrado, usuario_id), codigo
                )
                # Cada código vale uma vez (sem repetição dentro da janela de 90 s).
                valido = passo is not None and await ident.limitador.backend.marcar_unico(
                    f"totp:{usuario_id}:{passo}", 120
                )
            else:
                restantes = consumir_codigo_recuperacao(
                    ident.cifra, codigo, cred.codigos_recuperacao_hash
                )
                valido = restantes is not None
                if restantes is not None:
                    cred.codigos_recuperacao_hash = restantes
            if not valido:
                motivo = "codigo"
                await _registrar_falha(sessao, usuario_id, cred.tentativas_falhas, agora)
            elif not await ident.limitador.backend.marcar_unico(
                f"desafio:{jti}", DURACAO_DESAFIO_S
            ):
                motivo = "desafio_usado"
        ator = Ator(usuario_id=usuario_id)
        if motivo is not None:
            await auditar(
                sessao,
                "auth.segundo_fator",
                ator=ator,
                origem=origem,
                resultado="negado",
                detalhes={"codigo": "nao_autenticado", "motivo": motivo, "metodo": metodo},
            )
        else:
            await _zerar_falhas(sessao, usuario_id)
            await auditar(
                sessao, "auth.segundo_fator", ator=ator, origem=origem, detalhes={"metodo": metodo}
            )
            resultado = await _concluir(ident, sessao, usuario_id, origem, com_otp=True)
    if resultado is None:
        raise nao_autenticado(detalhe="Código inválido.")
    return resultado


async def configurar_2fa(ident: Identidade, token: Token, origem: Origem) -> str:
    async with sessao_global(
        ident.engines.auth, usuario_id=token.usuario_id, request_id=origem.request_id
    ) as sessao:
        linha = (
            await sessao.execute(
                select(CredencialUsuario, Usuario.email)
                .join(Usuario, Usuario.id == CredencialUsuario.usuario_id)
                .where(CredencialUsuario.usuario_id == token.usuario_id)
                .with_for_update(of=CredencialUsuario)
            )
        ).one_or_none()
        if linha is None:
            raise nao_autenticado()
        cred, email = linha
        if cred.totp_ativado_em is not None:
            raise ErroAplicacao(409, detalhe="O segundo fator já está ativo.")
        segredo = novo_segredo_totp()
        cred.totp_segredo_cifrado = ident.cifra.cifrar(segredo, token.usuario_id)
        await auditar(sessao, "auth.segundo_fator.configurar", ator=token.ator, origem=origem)
    return uri_totp(segredo, email)


async def ativar_2fa(
    ident: Identidade, token: Token, codigo: str, origem: Origem
) -> tuple[Ativacao2fa, str | None]:
    agora = _agora()
    erro: ErroAplicacao | None = None
    resposta: tuple[Ativacao2fa, str | None] | None = None
    async with sessao_global(
        ident.engines.auth, usuario_id=token.usuario_id, request_id=origem.request_id
    ) as sessao:
        cred = await sessao.scalar(
            select(CredencialUsuario)
            .where(CredencialUsuario.usuario_id == token.usuario_id)
            .with_for_update()
        )
        if cred is None:
            raise nao_autenticado()
        if cred.totp_ativado_em is not None:
            raise ErroAplicacao(409, detalhe="O segundo fator já está ativo.")
        if cred.totp_segredo_cifrado is None:
            raise ErroAplicacao(409, detalhe="Configure o segundo fator antes de ativar.")
        if cred.bloqueado_ate is not None and cred.bloqueado_ate > agora:
            espera = max(1, int((cred.bloqueado_ate - agora).total_seconds()))
            raise ErroAplicacao(
                429,
                detalhe="Muitas tentativas. Aguarde e tente novamente.",
                cabecalhos={"Retry-After": str(espera)},
            )
        segredo = ident.cifra.decifrar(cred.totp_segredo_cifrado, token.usuario_id)
        if passo_totp_valido(segredo, codigo) is None:
            await _registrar_falha(sessao, token.usuario_id, cred.tentativas_falhas, agora)
            await auditar(
                sessao,
                "auth.segundo_fator.ativar",
                ator=token.ator,
                origem=origem,
                resultado="negado",
                detalhes={"codigo": "validacao"},
            )
            erro = erro_campo("codigo", "Código inválido. Confira o horário do celular.")
        else:
            codigos = novos_codigos_recuperacao()
            cred.totp_ativado_em = agora
            cred.codigos_recuperacao_hash = [ident.cifra.hash_recuperacao(c) for c in codigos]
            cred.tentativas_falhas = 0
            cred.bloqueado_ate = None
            await auditar(sessao, "auth.segundo_fator.ativar", ator=token.ator, origem=origem)
            if token.configuracao:  # primeiro acesso: o login termina aqui
                sessao_login, refresh = await _concluir(
                    ident, sessao, token.usuario_id, origem, com_otp=True
                )
                resposta = Ativacao2fa(codigos_recuperacao=codigos, sessao=sessao_login), refresh
            else:
                resposta = Ativacao2fa(codigos_recuperacao=codigos), None
    if erro is not None:
        raise erro
    assert resposta is not None  # noqa: S101
    return resposta


# ---------------------------------------------------------------------------- contexto e refresh


@dataclass(frozen=True)
class _Refresh:
    usuario_id: uuid.UUID
    familia_id: uuid.UUID
    clinica_id: uuid.UUID | None
    perfil: str | None
    segundo_fator_em: datetime | None


async def _consumir_refresh(
    sessao: AsyncSession, token: str | None
) -> tuple[_Refresh | None, str | None, uuid.UUID | None]:
    """Marca o refresh como usado. Devolve (sessão, motivo da falha, usuário da falha).

    Reuso de um token já trocado revoga a família inteira (``reuso_detectado``).
    """
    if not token:
        return None, "ausente", None
    linha = await sessao.scalar(
        select(SessaoAutenticacao)
        .where(SessaoAutenticacao.token_hash == hash_token(token))
        .with_for_update()
    )
    if linha is None:
        return None, "inexistente", None
    if linha.usado_em is not None:
        await _revogar_familia(sessao, linha.familia_id, "reuso_detectado")
        return None, "reuso_detectado", linha.usuario_id
    if linha.revogado_em is not None or linha.expira_em <= _agora():
        return None, "revogado" if linha.revogado_em else "expirado", linha.usuario_id
    linha.usado_em = _agora()
    return (
        _Refresh(
            usuario_id=linha.usuario_id,
            familia_id=linha.familia_id,
            clinica_id=linha.clinica_id,
            perfil=linha.perfil,
            segundo_fator_em=linha.segundo_fator_em,
        ),
        None,
        None,
    )


async def escolher_contexto(
    ident: Identidade,
    token: Token,
    clinica_id: uuid.UUID,
    perfil: str,
    refresh: str | None,
    origem: Origem,
) -> tuple[Tokens, str]:
    """Troca a família de refresh para o contexto escolhido e emite o access token dele."""
    erro: ErroAplicacao | None = None
    novo: str | None = None
    ator = Ator(usuario_id=token.usuario_id, clinica_id=clinica_id, perfil=perfil)
    async with sessao_global(
        ident.engines.auth, usuario_id=token.usuario_id, request_id=origem.request_id
    ) as sessao:
        status = await sessao.scalar(
            _VINCULO_DO_USUARIO, {"clinica_id": clinica_id, "perfil": perfil}
        )
        if status is None or status != "ativa":
            codigo = "sem_permissao" if status is None else "clinica_suspensa"
            await auditar(
                sessao,
                "auth.contexto",
                ator=ator,
                origem=origem,
                resultado="negado",
                detalhes={"codigo": codigo},
            )
            erro = ErroAplicacao(403, codigo=codigo)
        else:
            atual, motivo, _ = await _consumir_refresh(sessao, refresh)
            if atual is None or atual.usuario_id != token.usuario_id:
                await auditar(
                    sessao,
                    "auth.contexto",
                    ator=ator,
                    origem=origem,
                    resultado="negado",
                    detalhes={"codigo": "nao_autenticado", "motivo": motivo or "outro_usuario"},
                )
                erro = nao_autenticado(detalhe="Sessão expirada. Entre de novo.")
            else:
                novo = await _criar_sessao(
                    sessao,
                    token.usuario_id,
                    origem,
                    familia_id=atual.familia_id,
                    clinica_id=clinica_id,
                    perfil=perfil,
                    segundo_fator_em=atual.segundo_fator_em,
                )
                await auditar(sessao, "auth.contexto", ator=ator, origem=origem)
    if erro is not None:
        raise erro
    assert novo is not None  # noqa: S101
    assert atual is not None  # noqa: S101
    tokens = _emitir_access(
        ident,
        token.usuario_id,
        com_otp=atual.segundo_fator_em is not None,
        clinica_id=clinica_id,
        perfil=perfil,
        profissional_id=await _profissional_id(ident, clinica_id, token.usuario_id, perfil),
    )
    return tokens, novo


async def renovar(ident: Identidade, refresh: str | None, origem: Origem) -> tuple[Tokens, str]:
    """Rotação do refresh: o anterior deixa de valer; o contexto da sessão é mantido."""
    erro_motivo: str | None = None
    novo: str | None = None
    perfil_token: str | None = None
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        atual, motivo, usuario_falha = await _consumir_refresh(sessao, refresh)
        if atual is None:
            erro_motivo = motivo
            if motivo == "reuso_detectado":
                await auditar(
                    sessao,
                    "auth.refresh",
                    ator=Ator(usuario_id=usuario_falha),
                    origem=origem,
                    resultado="negado",
                    detalhes={"codigo": "nao_autenticado", "motivo": motivo},
                )
        else:
            await _definir_usuario(sessao, atual.usuario_id)
            ator = Ator(
                usuario_id=atual.usuario_id, clinica_id=atual.clinica_id, perfil=atual.perfil
            )
            ativo = await sessao.scalar(
                select(Usuario.status).where(Usuario.id == atual.usuario_id)
            )
            if ativo != "ativo":
                erro_motivo = "usuario_inativo"
            elif atual.clinica_id is not None:
                status = await sessao.scalar(
                    _VINCULO_DO_USUARIO, {"clinica_id": atual.clinica_id, "perfil": atual.perfil}
                )
                if status != "ativa":
                    erro_motivo = "vinculo_inativo"
                perfil_token = atual.perfil
            elif await _e_operador(sessao, atual.usuario_id):
                perfil_token = OPERADOR
            if erro_motivo is not None:
                await _revogar_familia(sessao, atual.familia_id, "vinculo_encerrado")
                await auditar(
                    sessao,
                    "auth.refresh",
                    ator=ator,
                    origem=origem,
                    resultado="negado",
                    detalhes={"codigo": "nao_autenticado", "motivo": erro_motivo},
                )
            else:
                novo = await _criar_sessao(
                    sessao,
                    atual.usuario_id,
                    origem,
                    familia_id=atual.familia_id,
                    clinica_id=atual.clinica_id,
                    perfil=atual.perfil,
                    segundo_fator_em=atual.segundo_fator_em,
                )
                await auditar(sessao, "auth.refresh", ator=ator, origem=origem)
    if erro_motivo is not None or novo is None or atual is None:
        raise nao_autenticado(detalhe="Sessão expirada. Entre de novo.")
    pid = (
        await _profissional_id(ident, atual.clinica_id, atual.usuario_id, perfil_token or "")
        if atual.clinica_id is not None
        else None
    )
    tokens = _emitir_access(
        ident,
        atual.usuario_id,
        com_otp=atual.segundo_fator_em is not None,
        clinica_id=atual.clinica_id,
        perfil=perfil_token,
        profissional_id=pid,
    )
    return tokens, novo


async def sair(ident: Identidade, refresh: str | None, origem: Origem) -> None:
    """Logout: revoga a família inteira do refresh do cookie (se houver)."""
    if not refresh:
        return
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        linha = await sessao.scalar(
            select(SessaoAutenticacao).where(SessaoAutenticacao.token_hash == hash_token(refresh))
        )
        if linha is None:
            return
        await _revogar_familia(sessao, linha.familia_id, "logout")
        await auditar(
            sessao,
            "auth.logout",
            ator=Ator(
                usuario_id=linha.usuario_id, clinica_id=linha.clinica_id, perfil=linha.perfil
            ),
            origem=origem,
        )


# ---------------------------------------------------------------------------- senha


async def validar_nova_senha(ident: Identidade, senha: str, campo: str) -> None:
    problemas = problemas_da_senha(senha)
    if problemas:
        raise erro_campo(campo, problemas[0])
    if ident.config.verificar_senhas_vazadas and await senha_vazada(senha, ident.http):
        raise erro_campo(
            campo, "Esta senha aparece em vazamentos de dados conhecidos. Escolha outra."
        )


async def solicitar_redefinicao(ident: Identidade, email: str, origem: Origem) -> None:
    """Sempre 202: a resposta não revela se o e-mail tem conta."""
    await ident.limitador.exigir((SENHA_EMAIL_HORA, email), (SENHA_IP_HORA, _ip(origem)))
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        usuario_id = await sessao.scalar(
            select(Usuario.id).where(Usuario.email == email, Usuario.status == "ativo")
        )
        if usuario_id is not None:
            agora = _agora()
            token_id = uuid.uuid4()
            # O token real é gerado pelo worker, que grava o hash e envia o link: o valor em
            # claro nunca passa pelo banco nem pelos argumentos da tarefa.
            sessao.add(
                TokenRedefinicaoSenha(
                    id=token_id,
                    usuario_id=usuario_id,
                    token_hash=hash_token(novo_token()),
                    criado_em=agora,
                    expira_em=agora + DURACAO_REDEFINICAO,
                )
            )
            await sessao.flush()
            await enfileirar(sessao, TAREFA_EMAIL_SENHA, token_id=token_id)
        await auditar(
            sessao,
            "auth.senha.solicitar",
            ator=Ator(usuario_id=usuario_id),
            origem=origem,
            resultado="sucesso" if usuario_id else "negado",
            detalhes={} if usuario_id else {"codigo": "nao_encontrado"},
        )


async def redefinir_senha(ident: Identidade, token: str, nova_senha: str, origem: Origem) -> None:
    await validar_nova_senha(ident, nova_senha, "nova_senha")
    novo_hash = await ident.senhas.gerar_hash(nova_senha)
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        linha = (
            await sessao.execute(
                select(TokenRedefinicaoSenha, Usuario.status)
                .join(Usuario, Usuario.id == TokenRedefinicaoSenha.usuario_id)
                .where(TokenRedefinicaoSenha.token_hash == hash_token(token))
                .with_for_update(of=TokenRedefinicaoSenha)
            )
        ).one_or_none()
        if (
            linha is None
            or linha[0].usado_em is not None
            or linha[0].expira_em <= _agora()
            or linha.status != "ativo"
        ):
            raise ErroAplicacao(404, detalhe="Link inválido ou expirado. Peça um novo.")
        registro: TokenRedefinicaoSenha = linha[0]
        usuario_id = registro.usuario_id
        await sessao.execute(
            update(TokenRedefinicaoSenha)
            .where(
                TokenRedefinicaoSenha.usuario_id == usuario_id,
                TokenRedefinicaoSenha.usado_em.is_(None),
            )
            .values(usado_em=func.now())
        )
        await sessao.execute(
            update(CredencialUsuario)
            .where(CredencialUsuario.usuario_id == usuario_id)
            .values(
                senha_hash=novo_hash,
                senha_alterada_em=func.now(),
                tentativas_falhas=0,
                bloqueado_ate=None,
            )
        )
        await _revogar_sessoes(sessao, usuario_id, "senha_alterada")
        await auditar(
            sessao, "auth.senha.redefinir", ator=Ator(usuario_id=usuario_id), origem=origem
        )


# ---------------------------------------------------------------------------- convites (público)


def _mascarar(email: str) -> str:
    local, _, dominio = email.partition("@")
    return f"{local[:1]}***@{dominio}"


_CONVITE_PUBLICO = text("""
SELECT cv.id, cv.clinica_id, cv.email, cv.perfil, cv.expira_em, cv.profissional_id,
       cv.responsavel_id, c.nome AS clinica_nome
  FROM convites cv JOIN clinicas c ON c.id = cv.clinica_id
 WHERE cv.token_hash = :token_hash AND cv.aceito_em IS NULL AND cv.revogado_em IS NULL
   AND cv.expira_em > now() AND c.status = 'ativa'
""")


async def _convite_pendente(sessao: AsyncSession, token: str) -> Row[Any]:
    linha = (
        await sessao.execute(_CONVITE_PUBLICO, {"token_hash": hash_token(token)})
    ).one_or_none()
    if linha is None:
        raise ErroAplicacao(404, detalhe="Convite inválido, expirado ou já usado.")
    return linha


async def consultar_convite(ident: Identidade, token: str, origem: Origem) -> ConsultaConvite:
    await ident.limitador.exigir((CONVITE_IP_HORA, _ip(origem)))
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        convite = await _convite_pendente(sessao, token)
        existe = await sessao.scalar(select(Usuario.id).where(Usuario.email == convite.email))
    return ConsultaConvite(
        clinica_nome=convite.clinica_nome,
        perfil=convite.perfil,
        email_mascarado=_mascarar(convite.email),
        expira_em=convite.expira_em,
        conta_existente=existe is not None,
    )


_VINCULAR_PROFISSIONAL = text("""
UPDATE profissionais SET usuario_id = :usuario_id
 WHERE id = :id AND (usuario_id IS NULL OR usuario_id = :usuario_id)
""")
_VINCULAR_RESPONSAVEL = text("""
UPDATE responsaveis SET usuario_id = :usuario_id
 WHERE id = :id AND (usuario_id IS NULL OR usuario_id = :usuario_id)
""")


async def aceitar_convite(
    ident: Identidade, token: str, nome: str | None, senha: str | None, origem: Origem
) -> tuple[ResultadoLogin, str | None]:
    """Aceite em três passos, cada um com o papel que o banco permite:

    1. ``neurothay_auth`` localiza o convite e confere a conta (senha da conta existente);
    2. ``neurothay_auth`` cria usuário e credencial, se a conta é nova;
    3. ``neurothay_app``, na clínica do convite, trava o convite pendente, cria (ou reativa) o
       vínculo, liga o cadastro de profissional/responsável e marca o aceite: tudo numa
       transação. Se o passo 3 falhar, o convite continua pendente e o aceite pode ser
       repetido (a conta criada no passo 2 entra com a mesma senha).
    """
    await ident.limitador.exigir((CONVITE_IP_HORA, _ip(origem)))
    if senha is None:
        raise erro_campo("senha", "Informe a senha.")
    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        convite = await _convite_pendente(sessao, token)
        conta = (
            await sessao.execute(
                select(
                    Usuario.id,
                    Usuario.status,
                    CredencialUsuario.senha_hash,
                    CredencialUsuario.tentativas_falhas,
                    CredencialUsuario.bloqueado_ate,
                )
                .join(CredencialUsuario, CredencialUsuario.usuario_id == Usuario.id)
                .where(Usuario.email == convite.email)
            )
        ).one_or_none()
    if conta is not None:
        # A senha da conta existente vale como login: mesmo bloqueio progressivo.
        agora = _agora()
        senha_ok = await ident.senhas.verificar(conta.senha_hash, senha)
        bloqueada = conta.bloqueado_ate is not None and conta.bloqueado_ate > agora
        if bloqueada or not senha_ok or conta.status != "ativo":
            if not bloqueada and not senha_ok:
                async with sessao_global(ident.engines.auth) as sessao:
                    await _registrar_falha(sessao, conta.id, conta.tentativas_falhas, agora)
            raise _credenciais_invalidas()
        usuario_id = conta.id
    else:
        if nome is None:
            raise erro_campo("nome", "Informe o nome.")
        await validar_nova_senha(ident, senha, "senha")
        senha_hash = await ident.senhas.gerar_hash(senha)
        usuario_id = uuid.uuid4()
        try:
            async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
                sessao.add(Usuario(id=usuario_id, email=convite.email, nome=nome))
                await sessao.flush()
                sessao.add(CredencialUsuario(usuario_id=usuario_id, senha_hash=senha_hash))
        except IntegrityError as exc:  # conta criada ao mesmo tempo por outro aceite
            raise ErroAplicacao(409, detalhe="A conta já existe. Aceite de novo.") from exc

    async with sessao_clinica(
        ident.engines.app, convite.clinica_id, usuario_id=usuario_id, request_id=origem.request_id
    ) as sessao:
        pendente = await sessao.scalar(
            select(ConviteModelo)
            .where(
                ConviteModelo.id == convite.id,
                ConviteModelo.aceito_em.is_(None),
                ConviteModelo.revogado_em.is_(None),
                ConviteModelo.expira_em > func.now(),
            )
            .with_for_update()
        )
        if pendente is None:
            raise ErroAplicacao(404, detalhe="Convite inválido, expirado ou já usado.")
        await sessao.execute(
            insert(VinculoModelo)
            .values(
                clinica_id=convite.clinica_id,
                usuario_id=usuario_id,
                perfil=convite.perfil,
                criado_por_usuario_id=pendente.criado_por_usuario_id,
            )
            .on_conflict_do_update(
                index_elements=["clinica_id", "usuario_id", "perfil"],
                set_={"status": "ativo", "fim": None, "inicio": func.now()},
            )
        )
        ligacao = (
            (_VINCULAR_PROFISSIONAL, convite.profissional_id)
            if convite.perfil == PROFISSIONAL
            else (_VINCULAR_RESPONSAVEL, convite.responsavel_id)
            if convite.perfil == RESPONSAVEL
            else None
        )
        if ligacao is not None:
            alteradas = await sessao.execute(
                ligacao[0], {"usuario_id": usuario_id, "id": ligacao[1]}
            )
            if getattr(alteradas, "rowcount", 0) != 1:
                raise ErroAplicacao(409, detalhe="O cadastro já está ligado a outra conta.")
        pendente.aceito_em = _agora()
        pendente.aceito_por_usuario_id = usuario_id
        await auditar(
            sessao,
            "auth.convite.aceitar",
            ator=Ator(usuario_id=usuario_id, clinica_id=convite.clinica_id, perfil=convite.perfil),
            origem=origem,
            recurso_tipo="convite",
            recurso_id=convite.id,
            detalhes={"conta_nova": conta is None},
        )

    async with sessao_global(ident.engines.auth, request_id=origem.request_id) as sessao:
        totp_ativo = await sessao.scalar(
            select(CredencialUsuario.totp_ativado_em.is_not(None)).where(
                CredencialUsuario.usuario_id == usuario_id
            )
        )
        return await _apos_senha(ident, sessao, usuario_id, bool(totp_ativo), origem)


# ---------------------------------------------------------------------------- /me


async def usuario_atual(ident: Identidade, token: Token, origem: Origem) -> UsuarioAtual:
    async with sessao_global(
        ident.engines.auth, usuario_id=token.usuario_id, request_id=origem.request_id
    ) as sessao:
        return await _usuario_atual(sessao, token)


async def _usuario_atual(sessao: AsyncSession, token: Token) -> UsuarioAtual:
    linha = (
        await sessao.execute(
            select(Usuario, CredencialUsuario.totp_ativado_em)
            .outerjoin(CredencialUsuario, CredencialUsuario.usuario_id == Usuario.id)
            .where(Usuario.id == token.usuario_id, Usuario.status == "ativo")
        )
    ).one_or_none()
    if linha is None:
        raise nao_autenticado()
    usuario: Usuario = linha[0]
    contexto = (
        ContextoAtual(
            clinica_id=token.clinica_id,
            perfil=token.perfil,  # type: ignore[arg-type]  # validado em Token.das_claims
            profissional_id=token.profissional_id,
            permissoes=permissoes_do_perfil(token.perfil),
        )
        if token.perfil is not None
        else None
    )
    return UsuarioAtual(
        id=usuario.id,
        nome=usuario.nome,
        email=usuario.email,
        telefone=usuario.telefone,
        dois_fatores_ativo=linha.totp_ativado_em is not None,
        contexto_atual=contexto,
        contextos=await _contextos(sessao),
    )


async def atualizar_usuario(
    ident: Identidade, token: Token, campos: dict[str, Any], origem: Origem
) -> UsuarioAtual:
    async with sessao_global(
        ident.engines.auth, usuario_id=token.usuario_id, request_id=origem.request_id
    ) as sessao:
        if campos:
            await sessao.execute(
                update(Usuario).where(Usuario.id == token.usuario_id).values(**campos)
            )
        await auditar(
            sessao,
            "usuario.atualizar",
            ator=token.ator,
            origem=origem,
            recurso_tipo="usuario",
            recurso_id=token.usuario_id,
            detalhes={"campos": sorted(campos)},
        )
        return await _usuario_atual(sessao, token)


# ---------------------------------------------------------------------------- equipe (clínica)


async def _dois_fatores(ident: Identidade, usuarios: list[uuid.UUID]) -> set[uuid.UUID]:
    """Quem tem 2FA ativo: ``credenciais_usuario`` só é legível pelo papel de identidade."""
    if not usuarios:
        return set()
    async with sessao_global(ident.engines.auth) as sessao:
        return set(
            await sessao.scalars(
                select(CredencialUsuario.usuario_id).where(
                    CredencialUsuario.usuario_id.in_(usuarios),
                    CredencialUsuario.totp_ativado_em.is_not(None),
                )
            )
        )


def _vinculo(linha: Row[VinculoModelo, str, str], com_2fa: set[uuid.UUID]) -> Vinculo:
    v: VinculoModelo = linha[0]
    return Vinculo(
        id=v.id,
        usuario_id=v.usuario_id,
        nome=linha.nome,
        email=linha.email,
        perfil=v.perfil,  # type: ignore[arg-type]
        status=v.status,  # type: ignore[arg-type]
        dois_fatores_ativo=v.usuario_id in com_2fa,
        inicio=v.inicio,
        fim=v.fim,
    )


async def listar_funcionarios(
    ctx: Contexto,
    ident: Identidade,
    cursores: Cursores,
    *,
    perfil: str | None,
    status: str | None,
    limite: int,
    cursor: str | None,
) -> PaginaVinculos:
    consulta = (
        select(VinculoModelo, Usuario.nome, Usuario.email)
        .join(Usuario, Usuario.id == VinculoModelo.usuario_id)
        .where(VinculoModelo.perfil.in_(sorted(PERFIS_EQUIPE)))
        .order_by(VinculoModelo.criado_em, VinculoModelo.id)
        .limit(limite + 1)
    )
    if perfil is not None:
        consulta = consulta.where(VinculoModelo.perfil == perfil)
    if status is not None:
        consulta = consulta.where(VinculoModelo.status == status)
    if cursor is not None:
        ordem, ultimo = cursores.decodificar(cursor)
        consulta = consulta.where(
            or_(
                VinculoModelo.criado_em > ordem,
                and_(VinculoModelo.criado_em == ordem, VinculoModelo.id > ultimo),
            )
        )
    linhas = list(await ctx.sessao.execute(consulta))
    proximo = None
    if len(linhas) > limite:
        linhas = linhas[:limite]
        ultimo_v: VinculoModelo = linhas[-1][0]
        proximo = cursores.codificar(ultimo_v.criado_em, ultimo_v.id)
    com_2fa = await _dois_fatores(ident, [linha[0].usuario_id for linha in linhas])
    return PaginaVinculos(
        dados=[_vinculo(linha, com_2fa) for linha in linhas],
        paginacao=Paginacao(proximo_cursor=proximo),
    )


async def alterar_vinculo(
    ctx: Contexto, ident: Identidade, vinculo_id: uuid.UUID, status: str
) -> Vinculo:
    linha = (
        await ctx.sessao.execute(
            select(VinculoModelo, Usuario.nome, Usuario.email)
            .join(Usuario, Usuario.id == VinculoModelo.usuario_id)
            .where(VinculoModelo.id == vinculo_id)
            .with_for_update(of=VinculoModelo)
        )
    ).one_or_none()
    if linha is None:
        raise ErroAplicacao(404)
    vinculo: VinculoModelo = linha[0]
    if vinculo.usuario_id == ctx.usuario_id:
        raise ErroAplicacao(409, detalhe="Não é possível alterar o próprio vínculo.")
    if vinculo.status == "encerrado" and status != "encerrado":
        raise ErroAplicacao(409, detalhe="Vínculo encerrado não pode ser reativado.")
    anterior = vinculo.status
    if anterior != status:
        vinculo.status = status
        vinculo.fim = _agora() if status == "encerrado" else None
        await ctx.sessao.flush()
        await ctx.auditar(
            recurso_tipo="vinculo",
            recurso_id=vinculo.id,
            detalhes={"de": anterior, "para": status, "perfil": vinculo.perfil},
        )
        if status != "ativo":
            # O acesso já cai na próxima requisição (vínculo conferido a cada uma); aqui as
            # sessões de refresh daquela clínica também deixam de valer.
            async with sessao_global(
                ident.engines.auth, request_id=ctx.origem.request_id
            ) as sessao:
                await _revogar_sessoes(
                    sessao, vinculo.usuario_id, "vinculo_encerrado", clinica_id=vinculo.clinica_id
                )
    com_2fa = await _dois_fatores(ident, [vinculo.usuario_id])
    return _vinculo(linha, com_2fa)


def _convite(c: ConviteModelo) -> Convite:
    return Convite(
        id=c.id,
        email=c.email,
        perfil=c.perfil,  # type: ignore[arg-type]
        expira_em=c.expira_em,
        aceito_em=c.aceito_em,
        revogado_em=c.revogado_em,
    )


async def listar_convites(ctx: Contexto) -> list[Convite]:
    consulta = (
        select(ConviteModelo)
        .where(ConviteModelo.aceito_em.is_(None), ConviteModelo.revogado_em.is_(None))
        .order_by(ConviteModelo.criado_em.desc(), ConviteModelo.id)
    )
    if ctx.perfil == RECEPCAO:
        consulta = consulta.where(ConviteModelo.perfil == RESPONSAVEL)
    return [_convite(c) for c in await ctx.sessao.scalars(consulta)]


_PROFISSIONAL_LIVRE = text("SELECT usuario_id FROM profissionais WHERE id = :id")
_RESPONSAVEL_LIVRE = text("SELECT usuario_id FROM responsaveis WHERE id = :id")
_JA_TEM_VINCULO = text("""
SELECT 1 FROM vinculos v JOIN usuarios u ON u.id = v.usuario_id
 WHERE u.email = :email AND v.perfil = :perfil AND v.status = 'ativo'
""")


async def _inserir_convite(
    sessao: AsyncSession,
    *,
    clinica_id: uuid.UUID,
    email: str,
    perfil: str,
    criado_por: uuid.UUID,
    profissional_id: uuid.UUID | None = None,
    responsavel_id: uuid.UUID | None = None,
) -> ConviteModelo:
    """Grava o convite e enfileira o e-mail na mesma transação.

    O token do link é gerado pelo worker (que grava o hash dele): aqui vai um hash de um
    valor aleatório descartado, que ninguém conhece.
    """
    agora = _agora()
    convite = ConviteModelo(
        id=uuid.uuid4(),
        clinica_id=clinica_id,
        email=email,
        perfil=perfil,
        profissional_id=profissional_id,
        responsavel_id=responsavel_id,
        token_hash=hash_token(novo_token()),
        criado_por_usuario_id=criado_por,
        criado_em=agora,
        expira_em=agora + DURACAO_CONVITE,
    )
    sessao.add(convite)
    try:
        async with sessao.begin_nested():
            await sessao.flush()
    except IntegrityError as exc:
        raise ErroAplicacao(409, detalhe="Já existe um convite pendente para este e-mail.") from exc
    await enfileirar(sessao, TAREFA_EMAIL_CONVITE, convite_id=convite.id, clinica_id=clinica_id)
    return convite


async def criar_convite(ctx: Contexto, entrada: ConviteEntrada) -> Convite:
    if ctx.perfil == RECEPCAO and entrada.perfil != RESPONSAVEL:
        raise AcessoNegado(detalhe="A recepção só convida responsáveis.")
    profissional_id = entrada.profissional_id if entrada.perfil == PROFISSIONAL else None
    responsavel_id = entrada.responsavel_id if entrada.perfil == RESPONSAVEL else None
    for perfil_exigido, campo, valor, consulta in (
        (PROFISSIONAL, "profissional_id", profissional_id, _PROFISSIONAL_LIVRE),
        (RESPONSAVEL, "responsavel_id", responsavel_id, _RESPONSAVEL_LIVRE),
    ):
        if entrada.perfil != perfil_exigido:
            continue
        if valor is None:
            raise erro_campo(campo, "Obrigatório para este perfil: o cadastro precisa existir.")
        cadastro = (await ctx.sessao.execute(consulta, {"id": valor})).one_or_none()
        if cadastro is None:
            raise erro_campo(campo, "Cadastro não encontrado nesta clínica.")
        if cadastro.usuario_id is not None:
            raise ErroAplicacao(409, detalhe="O cadastro já está ligado a uma conta.")
    if await ctx.sessao.scalar(_JA_TEM_VINCULO, {"email": entrada.email, "perfil": entrada.perfil}):
        raise ErroAplicacao(409, detalhe="Este e-mail já tem acesso ativo com esse perfil.")
    # Convite vencido e não aceito deixa de bloquear um novo (índice único dos pendentes).
    await ctx.sessao.execute(
        update(ConviteModelo)
        .where(
            ConviteModelo.email == entrada.email,
            ConviteModelo.perfil == entrada.perfil,
            ConviteModelo.aceito_em.is_(None),
            ConviteModelo.revogado_em.is_(None),
            ConviteModelo.expira_em <= func.now(),
        )
        .values(revogado_em=func.now())
    )
    convite = await _inserir_convite(
        ctx.sessao,
        clinica_id=ctx.clinica,
        email=entrada.email,
        perfil=entrada.perfil,
        criado_por=ctx.usuario_id,
        profissional_id=profissional_id,
        responsavel_id=responsavel_id,
    )
    await ctx.auditar(
        recurso_tipo="convite", recurso_id=convite.id, detalhes={"perfil": entrada.perfil}
    )
    return _convite(convite)


async def revogar_convite(ctx: Contexto, convite_id: uuid.UUID) -> None:
    convite = await ctx.sessao.scalar(
        select(ConviteModelo).where(ConviteModelo.id == convite_id).with_for_update()
    )
    if convite is None:
        raise ErroAplicacao(404)
    if ctx.perfil == RECEPCAO and convite.perfil != RESPONSAVEL:
        raise AcessoNegado(
            detalhe="A recepção só revoga convites de responsáveis.",
            recurso_tipo="convite",
            recurso_id=convite.id,
        )
    if convite.aceito_em is not None or convite.revogado_em is not None:
        raise ErroAplicacao(409, detalhe="O convite não está mais pendente.")
    convite.revogado_em = _agora()
    await ctx.auditar(
        recurso_tipo="convite", recurso_id=convite.id, detalhes={"perfil": convite.perfil}
    )


# ---------------------------------------------------------------------------- interface pública


async def convidar_primeiro_gestor(
    sessao: AsyncSession, clinica_id: uuid.UUID, email: str, criado_por: uuid.UUID
) -> uuid.UUID:
    """Convite do primeiro gestor, na transação da plataforma que criou a clínica."""
    convite = await _inserir_convite(
        sessao, clinica_id=clinica_id, email=email, perfil="gestor", criado_por=criado_por
    )
    return convite.id


async def enviar_email_convite(
    engines: Engines,
    enviador: EnviadorEmail,
    config: Config,
    convite_id: uuid.UUID,
    clinica_id: uuid.UUID,
) -> bool:
    """Tarefa do worker: gera o token, grava o hash e envia o link. Idempotente: convite já
    aceito, revogado ou vencido não gera e-mail. Se o envio falhar, a transação é desfeita e
    o Procrastinate tenta de novo. Devolve se enviou."""
    async with sessao_clinica(engines.app, clinica_id) as sessao:
        convite = await sessao.scalar(
            select(ConviteModelo)
            .where(
                ConviteModelo.id == convite_id,
                ConviteModelo.aceito_em.is_(None),
                ConviteModelo.revogado_em.is_(None),
                ConviteModelo.expira_em > func.now(),
            )
            .with_for_update()
        )
        if convite is None:
            return False
        clinica_nome = await sessao.scalar(text("SELECT nome FROM clinicas"))
        token = novo_token()
        convite.token_hash = hash_token(token)
        await sessao.flush()
        horas = int(DURACAO_CONVITE.total_seconds() // 3600)
        link = f"{config.frontend_url.rstrip('/')}/convite?token={token}"
        await enviador.enviar(
            emails.email_convite(convite.email, str(clinica_nome), convite.perfil, link, horas)
        )
    return True


async def enviar_email_redefinicao_senha(
    engines: Engines, enviador: EnviadorEmail, config: Config, token_id: uuid.UUID
) -> bool:
    """Tarefa do worker: mesmo desenho do convite, com o papel de identidade."""
    async with sessao_global(engines.auth) as sessao:
        linha = (
            await sessao.execute(
                select(TokenRedefinicaoSenha, Usuario.email)
                .join(Usuario, Usuario.id == TokenRedefinicaoSenha.usuario_id)
                .where(
                    TokenRedefinicaoSenha.id == token_id,
                    TokenRedefinicaoSenha.usado_em.is_(None),
                    TokenRedefinicaoSenha.expira_em > func.now(),
                )
                .with_for_update(of=TokenRedefinicaoSenha)
            )
        ).one_or_none()
        if linha is None:
            return False
        registro, email = linha
        token = novo_token()
        registro.token_hash = hash_token(token)
        await sessao.flush()
        minutos = int(DURACAO_REDEFINICAO.total_seconds() // 60)
        link = f"{config.frontend_url.rstrip('/')}/redefinir-senha?token={token}"
        await enviador.enviar(emails.email_redefinicao_senha(email, link, minutos))
    return True
