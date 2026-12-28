"""Respostas de erro no formato ``application/problem+json`` (RFC 9457).

Convenções em ``docs/07_api.md`` (seção 7.6): ``type``, ``title``, ``status``, ``detail`` e
``instance``, mais as extensões ``codigo`` (estável, usado pelo frontend), ``request_id`` e,
nos erros de validação, ``erros`` campo a campo. Nenhuma resposta repete o valor enviado
pelo cliente nem detalhes internos (pilha, SQL, nomes de servidor).
"""

from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any, NamedTuple

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema
from starlette.exceptions import HTTPException as StarletteHTTPException

TIPO_MIDIA_PROBLEMA = "application/problem+json"
URL_BASE_PROBLEMAS = "https://neurothay.example/problemas/"
_PREFIXO_ESQUEMAS = "#/components/schemas/"


class _Padrao(NamedTuple):
    codigo: str
    titulo: str
    detalhe: str


_PADROES: dict[int, _Padrao] = {
    400: _Padrao("requisicao_invalida", "Requisição inválida", "A requisição está malformada."),
    401: _Padrao("nao_autenticado", "Não autenticado", "É preciso entrar no sistema."),
    403: _Padrao("sem_permissao", "Sem permissão", "O perfil atual não pode executar esta ação."),
    404: _Padrao("nao_encontrado", "Recurso não encontrado", "O recurso solicitado não existe."),
    405: _Padrao(
        "metodo_nao_permitido",
        "Método não permitido",
        "O método HTTP não é aceito neste endereço.",
    ),
    409: _Padrao("conflito", "Conflito", "A operação conflita com o estado atual do recurso."),
    412: _Padrao(
        "precondicao_falhou", "Pré-condição falhou", "O recurso mudou depois da última leitura."
    ),
    422: _Padrao("validacao", "Dados inválidos", "Os dados enviados não são válidos."),
    429: _Padrao("limite_excedido", "Limite de requisições excedido", "Aguarde e tente novamente."),
    500: _Padrao(
        "erro_interno",
        "Erro interno",
        "Ocorreu um erro inesperado. Informe o request_id ao suporte.",
    ),
    503: _Padrao(
        "servico_indisponivel",
        "Serviço indisponível",
        "Uma dependência do serviço não está respondendo.",
    ),
}
_PADRAO_CLIENTE = _PADROES[400]
_PADRAO_SERVIDOR = _PADROES[500]

# Localizações do FastAPI que não fazem parte do nome do campo.
_ORIGENS_VALIDACAO = frozenset({"body", "query", "path", "header", "cookie"})


class ErroCampo(BaseModel):
    campo: str
    mensagem: str


class Problema(BaseModel):
    """Corpo das respostas de erro; espelha ``Problema`` de ``docs/api/openapi.yaml``."""

    type: str = Field(json_schema_extra={"format": "uri"})
    title: str
    status: int
    detail: str
    instance: str
    codigo: str = Field(description="Código estável para o frontend traduzir")
    request_id: str = Field(json_schema_extra={"format": "uuid"})
    erros: list[ErroCampo] | SkipJsonSchema[None] = None


Respostas = dict[int | str, dict[str, Any]]


def documentar_problema(descricao: str) -> dict[str, Any]:
    """Entrada para ``responses=`` de uma rota: erro em problem+json com o esquema Problema."""
    esquema = {"$ref": f"{_PREFIXO_ESQUEMAS}Problema"}
    return {"description": descricao, "content": {TIPO_MIDIA_PROBLEMA: {"schema": esquema}}}


def incluir_esquemas_problema(openapi: dict[str, Any]) -> None:
    """Acrescenta Problema e ErroCampo a ``components/schemas`` do OpenAPI gerado.

    O FastAPI só registra modelos usados como ``application/json``; as respostas de erro
    usam ``application/problem+json`` e por isso referenciam o esquema diretamente.
    """
    problema = Problema.model_json_schema(ref_template=_PREFIXO_ESQUEMAS + "{model}")
    esquemas = openapi.setdefault("components", {}).setdefault("schemas", {})
    esquemas.update(problema.pop("$defs"))
    esquemas["Problema"] = problema


class ErroAplicacao(Exception):
    """Erro de negócio ou de infraestrutura que vira uma resposta problem+json."""

    def __init__(
        self,
        status: int,
        *,
        codigo: str | None = None,
        titulo: str | None = None,
        detalhe: str | None = None,
        erros: list[ErroCampo] | None = None,
        cabecalhos: Mapping[str, str] | None = None,
        extensoes: Mapping[str, Any] | None = None,
    ) -> None:
        padrao = _padrao(status)
        self.status = status
        self.codigo = codigo or padrao.codigo
        self.titulo = titulo or padrao.titulo
        self.detalhe = detalhe or padrao.detalhe
        self.erros = erros
        self.cabecalhos = cabecalhos
        # Membros extras documentados no contrato para um código (ex.: ``conflitos`` do
        # ``conflito_agenda``); já serializáveis em JSON.
        self.extensoes = extensoes
        super().__init__(self.detalhe)


def erro_campo(campo: str, mensagem: str) -> ErroAplicacao:
    """422 ``validacao`` com um único campo em ``erros`` (regras que o Pydantic não cobre)."""
    return ErroAplicacao(
        422, detalhe="1 campo com problema", erros=[ErroCampo(campo=campo, mensagem=mensagem)]
    )


def _padrao(status: int) -> _Padrao:
    return _PADROES.get(status) or (_PADRAO_SERVIDOR if status >= 500 else _PADRAO_CLIENTE)


def resposta_problema(
    *,
    status: int,
    instance: str,
    request_id: str,
    codigo: str | None = None,
    titulo: str | None = None,
    detalhe: str | None = None,
    erros: list[ErroCampo] | None = None,
    cabecalhos: Mapping[str, str] | None = None,
    extensoes: Mapping[str, Any] | None = None,
) -> JSONResponse:
    padrao = _padrao(status)
    codigo = codigo or padrao.codigo
    problema = Problema(
        type=URL_BASE_PROBLEMAS + codigo,
        title=titulo or padrao.titulo,
        status=status,
        detail=detalhe or padrao.detalhe,
        instance=instance,
        codigo=codigo,
        request_id=request_id,
        erros=erros,
    )
    return JSONResponse(
        {**(extensoes or {}), **problema.model_dump(exclude_none=True)},
        status_code=status,
        headers=cabecalhos,
        media_type=TIPO_MIDIA_PROBLEMA,
    )


def _request_id(request: Request) -> str:
    request_id: str = request.state.request_id
    return request_id


def _nome_campo(localizacao: Sequence[int | str]) -> str:
    partes = list(localizacao)
    if partes and partes[0] in _ORIGENS_VALIDACAO:
        partes = partes[1:]
    nome = ""
    for parte in partes:
        if isinstance(parte, int):
            nome += f"[{parte}]"
        else:
            nome += f".{parte}" if nome else parte
    return nome


async def _tratar_erro_aplicacao(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErroAplicacao)  # noqa: S101 - garantido pelo registro do tratador
    return resposta_problema(
        status=exc.status,
        instance=request.url.path,
        request_id=_request_id(request),
        codigo=exc.codigo,
        titulo=exc.titulo,
        erros=exc.erros,
        cabecalhos=exc.cabecalhos,
        detalhe=exc.detalhe,
        extensoes=exc.extensoes,
    )


async def _tratar_http(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101 - garantido pelo registro
    # Mensagens padrão do Starlette (em inglês) dão lugar às do catálogo em português.
    detalhe = exc.detail if exc.detail != HTTPStatus(exc.status_code).phrase else None
    return resposta_problema(
        status=exc.status_code,
        instance=request.url.path,
        request_id=_request_id(request),
        detalhe=detalhe,
        cabecalhos=exc.headers,
    )


async def _tratar_validacao(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101 - garantido pelo registro
    # O valor recebido ("input") nunca volta na resposta: pode conter dado pessoal.
    erros = [
        ErroCampo(campo=_nome_campo(erro.get("loc", ())), mensagem=str(erro.get("msg", "")))
        for erro in exc.errors()
    ]
    quantidade = len(erros)
    detalhe = f"{quantidade} {'campo' if quantidade == 1 else 'campos'} com problema"
    return resposta_problema(
        status=422,
        instance=request.url.path,
        request_id=_request_id(request),
        detalhe=detalhe,
        erros=erros,
    )


def registrar_tratadores(app: FastAPI) -> None:
    """Troca os tratadores padrão do FastAPI pelos de problem+json.

    Exceções não tratadas (500) são convertidas no middleware de requisição, que fica por
    fora de toda a pilha e também acrescenta o ``request_id`` e os cabeçalhos de segurança.
    """
    app.add_exception_handler(ErroAplicacao, _tratar_erro_aplicacao)
    app.add_exception_handler(StarletteHTTPException, _tratar_http)
    app.add_exception_handler(RequestValidationError, _tratar_validacao)
