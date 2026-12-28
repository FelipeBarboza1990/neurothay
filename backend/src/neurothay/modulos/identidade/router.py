"""Rotas de autenticação (``/auth/*``, ``/me``) e da equipe da clínica (vínculos e convites).

Contrato: ``docs/api/openapi.yaml``. O refresh token vai só no cookie ``nc_refresh``
(``httpOnly; SameSite=Strict; Path=/v1/auth``; ``Secure`` fora do ambiente local).
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse

from neurothay.config import Config, obter_config
from neurothay.modulos.identidade import servico
from neurothay.modulos.identidade.esquemas import (
    AceitarConviteEntrada,
    AlterarVinculoEntrada,
    Ativacao2fa,
    Ativar2faEntrada,
    AtualizarUsuarioEntrada,
    Configuracao2fa,
    ConsultaConvite,
    ContextoEntrada,
    Convite,
    ConviteEntrada,
    EsqueciSenhaEntrada,
    ListaConvites,
    LoginEntrada,
    PaginaVinculos,
    RedefinirSenhaEntrada,
    ResultadoLogin,
    Tokens,
    UsuarioAtual,
    VerificarSegundoFatorEntrada,
    Vinculo,
)
from neurothay.modulos.identidade.servico import (
    CAMINHO_COOKIE,
    DURACAO_REFRESH,
    NOME_COOKIE,
    Identidade,
    obter_identidade,
)
from neurothay.nucleo.auditoria import Origem, origem_da_requisicao
from neurothay.nucleo.autorizacao import (
    OPERADOR,
    PERFIS_CLINICA,
    SEGUNDO_FATOR_NECESSARIO,
    TODOS_OS_PERFIS,
    AcessoNegado,
    Contexto,
    Token,
    auditar_negado,
    erro_negado,
    exigir_permissao,
    ler_token,
    marcar_perfis,
    nao_autenticado,
)
from neurothay.nucleo.erros import ErroAplicacao, Respostas, documentar_problema
from neurothay.nucleo.paginacao import LIMITE_PADRAO, Cursor, Cursores, Limite, obter_cursores

router_auth = APIRouter(tags=["Autenticação"])
router_equipe = APIRouter(tags=["Equipe"])

IdentidadeDep = Annotated[Identidade, Depends(obter_identidade)]
OrigemDep = Annotated[Origem, Depends(origem_da_requisicao)]
ConfigDep = Annotated[Config, Depends(obter_config)]

_401: Respostas = {401: documentar_problema("Não autenticado")}
_429: Respostas = {429: documentar_problema("Limite de requisições excedido")}
_4XX: Respostas = {"4XX": documentar_problema("Erro do cliente")}


# ---------------------------------------------------------------------------- dependencies


@marcar_perfis(TODOS_OS_PERFIS)
def token_usuario(request: Request) -> Token:
    """Access token de qualquer perfil (com ou sem contexto), exceto o de configuração."""
    token = ler_token(request)
    if token.configuracao:
        raise nao_autenticado(SEGUNDO_FATOR_NECESSARIO, "Configure o segundo fator.")
    return token


@marcar_perfis(TODOS_OS_PERFIS)
def token_segundo_fator(request: Request) -> Token:
    """Aceita também o token de configuração do primeiro acesso."""
    return ler_token(request)


@marcar_perfis(PERFIS_CLINICA)
async def token_contexto(request: Request) -> Token:
    """Quem escolhe clínica e perfil: usuários da clínica (o operador não tem clínica)."""
    token = token_usuario(request)
    if token.perfil == OPERADOR:
        negado = AcessoNegado(detalhe="O operador da plataforma não tem clínica.")
        await auditar_negado(
            request.app.state.engines, token, origem_da_requisicao(request), "auth.contexto", negado
        )
        raise erro_negado(negado)
    return token


def cookie_refresh(
    nc_refresh: Annotated[str | None, Cookie(max_length=200)] = None,
) -> str | None:
    return nc_refresh


TokenDep = Annotated[Token, Depends(token_usuario)]
RefreshDep = Annotated[str | None, Depends(cookie_refresh)]


@marcar_perfis(TODOS_OS_PERFIS)
def sessao_do_cookie(refresh: RefreshDep) -> str | None:
    """Autenticação por cookie (refresh e logout): vale para qualquer perfil."""
    return refresh


SessaoCookieDep = Annotated[str | None, Depends(sessao_do_cookie)]


def _definir_cookie(resposta: Response, refresh: str | None, config: Config) -> None:
    if refresh is None:
        return
    resposta.set_cookie(
        NOME_COOKIE,
        refresh,
        max_age=int(DURACAO_REFRESH.total_seconds()),
        path=CAMINHO_COOKIE,
        httponly=True,
        secure=config.cookie_seguro,
        samesite="strict",
    )


def _apagar_cookie(resposta: Response, config: Config) -> None:
    resposta.delete_cookie(
        NOME_COOKIE,
        path=CAMINHO_COOKIE,
        httponly=True,
        secure=config.cookie_seguro,
        samesite="strict",
    )


def _json(modelo: Any, status_code: int = 200) -> JSONResponse:
    # Campos opcionais ausentes (ex.: desafio_2fa) não vão como null: o contrato não os
    # declara anuláveis.
    return JSONResponse(modelo.model_dump(mode="json", exclude_none=True), status_code=status_code)


# ---------------------------------------------------------------------------- /auth


@router_auth.post(
    "/auth/login",
    operation_id="login",
    summary="Valida e-mail e senha",
    response_model=ResultadoLogin,
    response_model_exclude_none=True,
    responses={**_401, **_429},
)
async def login(
    entrada: LoginEntrada, ident: IdentidadeDep, origem: OrigemDep, config: ConfigDep
) -> JSONResponse:
    resultado, refresh = await servico.login(ident, entrada.email, entrada.senha, origem)
    resposta = _json(resultado)
    _definir_cookie(resposta, refresh, config)
    return resposta


@router_auth.post(
    "/auth/2fa/verificar",
    operation_id="verificarSegundoFator",
    summary="Confirma o código TOTP (ou um código de recuperação)",
    response_model=ResultadoLogin,
    response_model_exclude_none=True,
    responses={**_401, **_429},
)
async def verificar_segundo_fator(
    entrada: VerificarSegundoFatorEntrada,
    ident: IdentidadeDep,
    origem: OrigemDep,
    config: ConfigDep,
) -> JSONResponse:
    resultado, refresh = await servico.verificar_segundo_fator(
        ident, entrada.desafio_2fa, entrada.codigo, origem
    )
    resposta = _json(resultado)
    _definir_cookie(resposta, refresh, config)
    return resposta


@router_auth.post(
    "/auth/2fa/configurar",
    operation_id="iniciarConfiguracao2fa",
    summary="Gera o segredo TOTP para o app autenticador",
    responses=_4XX,
)
async def configurar_2fa(
    token: Annotated[Token, Depends(token_segundo_fator)],
    ident: IdentidadeDep,
    origem: OrigemDep,
) -> Configuracao2fa:
    return Configuracao2fa(otpauth_uri=await servico.configurar_2fa(ident, token, origem))


@router_auth.post(
    "/auth/2fa/ativar",
    operation_id="ativar2fa",
    summary="Confirma o primeiro código e ativa o 2FA",
    response_model=Ativacao2fa,
    response_model_exclude_none=True,
    responses=_4XX,
)
async def ativar_2fa(
    entrada: Ativar2faEntrada,
    token: Annotated[Token, Depends(token_segundo_fator)],
    ident: IdentidadeDep,
    origem: OrigemDep,
    config: ConfigDep,
) -> JSONResponse:
    resultado, refresh = await servico.ativar_2fa(ident, token, entrada.codigo, origem)
    resposta = _json(resultado)
    _definir_cookie(resposta, refresh, config)
    return resposta


@router_auth.post(
    "/auth/contexto",
    operation_id="escolherContexto",
    summary="Escolhe clínica e perfil e recebe um access token daquele contexto",
    response_model=Tokens,
    responses={**_401, 403: documentar_problema("Sem vínculo ativo nesse contexto")},
)
async def escolher_contexto(
    entrada: ContextoEntrada,
    token: Annotated[Token, Depends(token_contexto)],
    refresh: RefreshDep,
    ident: IdentidadeDep,
    origem: OrigemDep,
    config: ConfigDep,
) -> JSONResponse:
    tokens, novo = await servico.escolher_contexto(
        ident, token, entrada.clinica_id, entrada.perfil, refresh, origem
    )
    resposta = _json(tokens)
    _definir_cookie(resposta, novo, config)
    return resposta


@router_auth.post(
    "/auth/refresh",
    operation_id="renovarToken",
    summary="Troca o refresh token (cookie) por um novo par; o anterior deixa de valer",
    response_model=Tokens,
    responses=_401,
)
async def renovar_token(
    refresh: SessaoCookieDep, ident: IdentidadeDep, origem: OrigemDep, config: ConfigDep
) -> JSONResponse:
    tokens, novo = await servico.renovar(ident, refresh, origem)
    resposta = _json(tokens)
    _definir_cookie(resposta, novo, config)
    return resposta


@router_auth.post(
    "/auth/logout",
    operation_id="logout",
    summary="Revoga a sessão atual e apaga o cookie",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def logout(
    refresh: SessaoCookieDep, ident: IdentidadeDep, origem: OrigemDep, config: ConfigDep
) -> Response:
    await servico.sair(ident, refresh, origem)
    resposta = Response(status_code=status.HTTP_204_NO_CONTENT)
    _apagar_cookie(resposta, config)
    return resposta


@router_auth.post(
    "/auth/senha/esqueci",
    operation_id="solicitarRedefinicaoSenha",
    summary="Envia e-mail com link de redefinição (resposta sempre 202)",
    status_code=status.HTTP_202_ACCEPTED,
    responses=_429,
)
async def solicitar_redefinicao(
    entrada: EsqueciSenhaEntrada, ident: IdentidadeDep, origem: OrigemDep
) -> Response:
    await servico.solicitar_redefinicao(ident, entrada.email, origem)
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router_auth.post(
    "/auth/senha/redefinir",
    operation_id="redefinirSenha",
    summary="Define nova senha a partir do token do e-mail; revoga todas as sessões",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_4XX,
)
async def redefinir_senha(
    entrada: RedefinirSenhaEntrada, ident: IdentidadeDep, origem: OrigemDep
) -> Response:
    await servico.redefinir_senha(ident, entrada.token, entrada.nova_senha, origem)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router_auth.get(
    "/auth/convites/{token}",
    operation_id="consultarConvite",
    summary="Mostra para quem é o convite (clínica, perfil, e-mail mascarado)",
    responses={404: documentar_problema("Convite inválido, expirado ou já usado"), **_429},
)
async def consultar_convite(token: str, ident: IdentidadeDep, origem: OrigemDep) -> ConsultaConvite:
    if not 32 <= len(token) <= 200:
        raise ErroAplicacao(404, detalhe="Convite inválido, expirado ou já usado.")
    return await servico.consultar_convite(ident, token, origem)


@router_auth.post(
    "/auth/convites/aceitar",
    operation_id="aceitarConvite",
    summary="Aceita o convite, criando a conta se ainda não existir",
    status_code=status.HTTP_201_CREATED,
    response_model=ResultadoLogin,
    response_model_exclude_none=True,
    responses=_4XX,
)
async def aceitar_convite(
    entrada: AceitarConviteEntrada, ident: IdentidadeDep, origem: OrigemDep, config: ConfigDep
) -> JSONResponse:
    resultado, refresh = await servico.aceitar_convite(
        ident, entrada.token, entrada.nome, entrada.senha, origem
    )
    resposta = _json(resultado, status.HTTP_201_CREATED)
    _definir_cookie(resposta, refresh, config)
    return resposta


@router_auth.get(
    "/me",
    operation_id="obterUsuarioAtual",
    summary="Usuário atual, contexto ativo e permissões efetivas",
    responses=_401,
)
async def obter_usuario_atual(
    token: TokenDep, ident: IdentidadeDep, origem: OrigemDep
) -> UsuarioAtual:
    return await servico.usuario_atual(ident, token, origem)


@router_auth.patch(
    "/me",
    operation_id="atualizarUsuarioAtual",
    summary="Atualiza nome e telefone do próprio usuário",
    responses=_4XX,
)
async def atualizar_usuario_atual(
    entrada: AtualizarUsuarioEntrada, token: TokenDep, ident: IdentidadeDep, origem: OrigemDep
) -> UsuarioAtual:
    campos = {
        chave: valor
        for chave, valor in entrada.model_dump(exclude_unset=True).items()
        if not (chave == "nome" and valor is None)
    }
    return await servico.atualizar_usuario(ident, token, campos, origem)


# ---------------------------------------------------------------------------- equipe


@router_equipe.get(
    "/funcionarios",
    operation_id="listarFuncionarios",
    summary="Lista vínculos de equipe (gestores, recepção e profissionais)",
    responses=_4XX,
)
async def listar_funcionarios(
    ctx: Annotated[Contexto, exigir_permissao("funcionario.listar")],
    ident: IdentidadeDep,
    cursores: Annotated[Cursores, Depends(obter_cursores)],
    perfil: Literal["gestor", "recepcao", "profissional"] | None = None,
    status_vinculo: Annotated[
        Literal["ativo", "suspenso", "encerrado"] | None, Query(alias="status")
    ] = None,
    limite: Limite = LIMITE_PADRAO,
    cursor: Cursor = None,
) -> PaginaVinculos:
    return await servico.listar_funcionarios(
        ctx,
        ident,
        cursores,
        perfil=perfil,
        status=status_vinculo,
        limite=limite,
        cursor=cursor,
    )


@router_equipe.patch(
    "/vinculos/{id}",
    operation_id="alterarVinculo",
    summary="Suspende, reativa ou encerra um vínculo (revoga as sessões do usuário naquela "
    "clínica)",
    responses={409: documentar_problema("Conflito de estado"), **_4XX},
)
async def alterar_vinculo(
    id: uuid.UUID,
    entrada: AlterarVinculoEntrada,
    ctx: Annotated[Contexto, exigir_permissao("vinculo.alterar")],
    ident: IdentidadeDep,
) -> Vinculo:
    return await servico.alterar_vinculo(ctx, ident, id, entrada.status)


@router_equipe.get(
    "/convites",
    operation_id="listarConvites",
    summary="Convites pendentes",
    responses=_4XX,
)
async def listar_convites(
    ctx: Annotated[Contexto, exigir_permissao("convite.listar")],
) -> ListaConvites:
    return ListaConvites(dados=await servico.listar_convites(ctx))


@router_equipe.post(
    "/convites",
    operation_id="criarConvite",
    summary="Convida gestor, recepção, profissional ou responsável por e-mail",
    status_code=status.HTTP_201_CREATED,
    responses={409: documentar_problema("Convite pendente ou acesso já existente"), **_4XX},
)
async def criar_convite(
    entrada: ConviteEntrada,
    ctx: Annotated[Contexto, exigir_permissao("convite.criar")],
) -> Convite:
    return await servico.criar_convite(ctx, entrada)


@router_equipe.post(
    "/convites/{id}/revogar",
    operation_id="revogarConvite",
    summary="Revoga convite pendente",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_4XX,
)
async def revogar_convite(
    id: uuid.UUID, ctx: Annotated[Contexto, exigir_permissao("convite.revogar")]
) -> Response:
    await servico.revogar_convite(ctx, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
