"""Matriz endpoint x perfil gerada do ``docs/api/openapi.yaml`` (docs/07_api.md, seção 7.11).

* Toda rota da API está no contrato, com o mesmo método, caminho, ``x-perfis`` e
  ``x-regra-equipe`` que a dependency de autorização aplica.
* Toda operação do contrato tem ``x-perfis``; as ainda não implementadas estão listadas em
  :data:`PENDENTES`. Rota nova fora do contrato, ou sem a lista removida daqui, falha a CI.
* Para cada operação implementada e cada perfil: fora do ``x-perfis`` -> 403
  ``sem_permissao`` (auditado); dentro -> a autorização passa (qualquer status que não seja
  401/403); sem token -> 401.
* Profissional fora da equipe -> 403 ``fora_da_equipe``; recurso de outra clínica -> 404.
"""

import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.main import PREFIXO_API, ROUTERS
from neurothay.seeds.carga import id_seed
from tests.acesso import eventos, hoje_na_clinica, token_operador, token_seed
from tests.apoio import AppECliente, verificar_problema

CONTRATO = Path(__file__).resolve().parents[3] / "docs" / "api" / "openapi.yaml"
METODOS = {"get", "post", "put", "patch", "delete"}
PERFIS = ("gestor", "recepcao", "profissional", "responsavel", "operador")

# Operações do contrato ainda sem implementação (etapas seguintes do plano). Ao implementar
# uma, tire-a daqui: o teste confere que as duas listas não se sobrepõem.
PENDENTES = frozenset(
    {
        "iniciarUpload",
        "confirmarUpload",
        "baixarDocumento",
        "listarDocumentosCrianca",
        "listarAuditoria",
        "obterHistoricoAlteracoes",
        "listarSolicitacoesTitular",
        "responderSolicitacaoTitular",
        "exportarDadosCrianca",
        "portalListarConsentimentos",
        "portalConsentir",
        "portalRevogarConsentimento",
        "portalListarSolicitacoes",
        "portalCriarSolicitacao",
        "portalBaixarExportacao",
    }
)


def _operacoes_do_contrato() -> dict[str, dict[str, Any]]:
    contrato = yaml.safe_load(CONTRATO.read_text(encoding="utf-8"))
    operacoes = {}
    for caminho, itens in contrato["paths"].items():
        for metodo, operacao in itens.items():
            if metodo in METODOS:
                operacoes[operacao["operationId"]] = {
                    "metodo": metodo.upper(),
                    "caminho": "/v1" + caminho,
                    "perfis": operacao.get("x-perfis"),
                    "regra_equipe": bool(operacao.get("x-regra-equipe", False)),
                    "cookie": {"cookieRefresh": []} in operacao.get("security", []),
                }
    return operacoes


OPERACOES = _operacoes_do_contrato()


def _rotas() -> dict[str, tuple[APIRoute, str]]:
    """operationId -> (rota, caminho completo) de todos os routers incluídos na app."""
    return {
        rota.operation_id: (rota, PREFIXO_API + rota.path)
        for router in ROUTERS
        for rota in router.routes
        if isinstance(rota, APIRoute) and rota.operation_id is not None
    }


def _marcadores(dependant: Dependant) -> list[Any]:
    encontrados = []
    for dependencia in dependant.dependencies:
        if hasattr(dependencia.call, "__perfis__"):
            encontrados.append(dependencia.call)
        encontrados.extend(_marcadores(dependencia))
    return encontrados


def _perfis_da_rota(rota: APIRoute) -> tuple[set[str], bool]:
    marcadores = _marcadores(rota.dependant)
    if not marcadores:
        return {"publico"}, False
    perfis: set[str] = set().union(*(m.__perfis__ for m in marcadores))
    return perfis, any(m.__regra_equipe__ for m in marcadores)


def test_toda_operacao_do_contrato_tem_x_perfis() -> None:
    sem_perfis = [nome for nome, op in OPERACOES.items() if not op["perfis"]]
    assert sem_perfis == []


def test_rotas_implementadas_seguem_o_contrato() -> None:
    rotas = _rotas()
    assert rotas.keys() <= OPERACOES.keys(), "rota fora do contrato"
    for nome, (rota, caminho) in rotas.items():
        contrato = OPERACOES[nome]
        assert rota.methods == {contrato["metodo"]}, nome
        assert caminho == contrato["caminho"], nome
        perfis, regra_equipe = _perfis_da_rota(rota)
        assert perfis == set(contrato["perfis"]), nome
        assert regra_equipe == contrato["regra_equipe"], nome


def test_operacoes_pendentes_sao_explicitas() -> None:
    implementadas = set(_rotas())
    assert PENDENTES.isdisjoint(implementadas), "implementada: tire de PENDENTES"
    assert PENDENTES | implementadas == OPERACOES.keys()


def _caso(nome: str) -> tuple[str, str]:
    op = OPERACOES[nome]
    return op["metodo"], op["caminho"].replace("{id}", str(uuid.uuid4()))


# Autenticadas por Bearer (refresh e logout usam o cookie e são testadas nos fluxos de auth).
IMPLEMENTADAS_PROTEGIDAS = sorted(
    nome
    for nome, op in OPERACOES.items()
    if nome not in PENDENTES and op["perfis"] != ["publico"] and not op["cookie"]
)


def _cabecalhos(app: FastAPI, perfil: str) -> dict[str, str]:
    if perfil == "operador":
        return token_operador(app)
    chave = {
        "gestor": "renata",
        "recepcao": "lia",
        "profissional": "ana",
        "responsavel": "mariana",
    }[perfil]
    return token_seed(app, "alfa", chave, perfil)


async def _chamar(
    cliente: httpx.AsyncClient, nome: str, cabecalhos: dict[str, str] | None = None
) -> httpx.Response:
    metodo, caminho = _caso(nome)
    corpo: dict[str, Any] | None = {} if metodo in {"POST", "PATCH", "PUT"} else None
    return await cliente.request(metodo, caminho, json=corpo, headers=cabecalhos)


pytestmark = pytest.mark.integracao


@pytest.mark.anyio
@pytest.mark.parametrize("perfil", PERFIS)
@pytest.mark.parametrize("nome", IMPLEMENTADAS_PROTEGIDAS)
async def test_matriz_perfil_x_operacao(
    api: AppECliente, engine_dono: AsyncEngine, nome: str, perfil: str
) -> None:
    app, cliente = api
    # Corpo vazio e id aleatório: quem pode passa pela autorização e cai em 404/422 (ou 200),
    # sem efeito colateral; quem não pode recebe 403 antes de qualquer validação.
    resposta = await _chamar(cliente, nome, _cabecalhos(app, perfil))
    if perfil in OPERACOES[nome]["perfis"]:
        assert resposta.status_code not in {401, 403}, resposta.text
    else:
        verificar_problema(resposta, 403, "sem_permissao")
        negados = await eventos(
            engine_dono,
            request_id=uuid.UUID(resposta.headers["x-request-id"]),
            resultado="negado",
        )
        assert len(negados) == 1
        assert negados[0]["detalhes"] == {"codigo": "sem_permissao"}


@pytest.mark.anyio
@pytest.mark.parametrize("nome", IMPLEMENTADAS_PROTEGIDAS)
async def test_sem_token_401(api: AppECliente, nome: str) -> None:
    _app, cliente = api
    verificar_problema(await _chamar(cliente, nome), 401, "nao_autenticado")


@pytest.mark.anyio
async def test_profissional_fora_da_equipe_403(api: AppECliente, engine_dono: AsyncEngine) -> None:
    app, cliente = api
    helena = id_seed("alfa", "crianca", "helena")  # equipe: só a Ana
    fora = await cliente.get(
        f"/v1/criancas/{helena}/equipe",
        headers=token_seed(app, "alfa", "bruno", "profissional"),
    )
    dentro = await cliente.get(
        f"/v1/criancas/{helena}/equipe", headers=token_seed(app, "alfa", "ana", "profissional")
    )

    verificar_problema(fora, 403, "fora_da_equipe")
    assert dentro.status_code == 200
    [negado] = await eventos(engine_dono, request_id=uuid.UUID(fora.headers["x-request-id"]))
    assert negado["acao"] == "equipe.listar"
    assert negado["resultado"] == "negado"
    assert negado["crianca_id"] == helena
    assert negado["perfil"] == "profissional"
    assert negado["detalhes"] == {"codigo": "fora_da_equipe"}


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("metodo", "caminho", "corpo"),
    [
        ("GET", f"/v1/criancas/{id_seed('beta', 'crianca', 'davi')}/equipe", None),
        (
            "POST",
            f"/v1/criancas/{id_seed('beta', 'crianca', 'davi')}/equipe",
            {"profissional_id": str(id_seed("alfa", "profissional", "bruno"))},
        ),
        (
            "POST",
            f"/v1/equipe/{id_seed('beta', 'equipe', 'davi', 'elisa')}/encerrar",
            {"fim": hoje_na_clinica().isoformat()},
        ),
        ("PATCH", f"/v1/vinculos/{id_seed('beta', 'vinculo', 'elisa')}", {"status": "suspenso"}),
        ("POST", f"/v1/convites/{id_seed('beta', 'convite', 'recepcao')}/revogar", None),
        ("GET", f"/v1/criancas/{id_seed('beta', 'crianca', 'davi')}", None),
        ("PATCH", f"/v1/criancas/{id_seed('beta', 'crianca', 'davi')}", {"nome": "Outro"}),
        ("GET", f"/v1/criancas/{id_seed('beta', 'crianca', 'davi')}/responsaveis", None),
        ("GET", f"/v1/criancas/{id_seed('beta', 'crianca', 'davi')}/consentimentos", None),
        (
            "PATCH",
            f"/v1/responsaveis/{id_seed('beta', 'responsavel', 'patricia')}",
            {"nome": "X Y"},
        ),
        (
            "PATCH",
            f"/v1/crianca-responsaveis/{id_seed('beta', 'crianca_responsavel', 'patricia')}",
            {"pode_acessar_portal": False},
        ),
        (
            "POST",
            f"/v1/consentimentos/{id_seed('beta', 'consentimento', 'patricia')}/revogar",
            {"responsavel_id": str(id_seed("beta", "responsavel", "patricia"))},
        ),
        ("PATCH", f"/v1/salas/{id_seed('beta', 'sala', '1')}", {"ativa": True}),
        (
            "PATCH",
            f"/v1/profissionais/{id_seed('beta', 'profissional', 'elisa')}",
            {"status": "ativo"},
        ),
        (
            "GET",
            f"/v1/profissionais/{id_seed('beta', 'profissional', 'elisa')}/disponibilidades",
            None,
        ),
        (
            "POST",
            f"/v1/profissionais/{id_seed('beta', 'profissional', 'elisa')}/disponibilidades",
            {"dia_semana": 0, "hora_inicio": "07:00", "hora_fim": "08:00"},
        ),
        ("DELETE", f"/v1/disponibilidades/{id_seed('beta', 'disponibilidade', 'elisa')}", None),
        ("GET", f"/v1/agendamentos/{id_seed('beta', 'agendamento', 'avulso')}", None),
        (
            "PATCH",
            f"/v1/agendamentos/{id_seed('beta', 'agendamento', 'avulso')}",
            {"inicio": "2040-01-02T10:00:00-03:00"},
        ),
        (
            "POST",
            f"/v1/agendamentos/{id_seed('beta', 'agendamento', 'avulso')}/status",
            {"status": "cancelado", "justificativa": "Outra clínica"},
        ),
        (
            "POST",
            f"/v1/series-agendamento/{id_seed('beta', 'serie', 'terca-quinta')}/encerrar",
            {"a_partir_de": "2040-01-02", "justificativa": "Outra clínica"},
        ),
    ],
)
async def test_recurso_de_outra_clinica_404(
    api: AppECliente, metodo: str, caminho: str, corpo: dict[str, Any] | None
) -> None:
    app, cliente = api
    resposta = await cliente.request(
        metodo, caminho, json=corpo, headers=token_seed(app, "alfa", "renata", "gestor")
    )
    verificar_problema(resposta, 404, "nao_encontrado")


def _beta(*partes: str) -> uuid.UUID:
    return id_seed("beta", *partes)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("metodo", "caminho", "corpo", "perfil"),
    [
        ("PATCH", f"/v1/areas/{_beta('area', 'comunicacao')}", {"ativa": True}, "gestor"),
        ("PATCH", f"/v1/habilidades/{_beta('habilidade', 'pedir')}", {"ativa": True}, "gestor"),
        ("GET", f"/v1/criancas/{_beta('crianca', 'davi')}/planos", None, "profissional"),
        ("POST", f"/v1/criancas/{_beta('crianca', 'davi')}/planos", {}, "profissional"),
        ("GET", f"/v1/planos/{_beta('plano', 'v2')}", None, "profissional"),
        (
            "PATCH",
            f"/v1/planos/{_beta('plano', 'v2')}",
            {"data_proxima_revisao": "2040-01-01"},
            "profissional",
        ),
        (
            "POST",
            f"/v1/planos/{_beta('plano', 'v2')}/encerrar",
            {"vigente_ate": "2026-12-20"},
            "profissional",
        ),
        (
            "PATCH",
            f"/v1/objetivos/{_beta('objetivo', 'v2', 'pedir')}",
            {"status": "suspenso"},
            "profissional",
        ),
        ("DELETE", f"/v1/objetivos/{_beta('objetivo', 'v2', 'pedir')}", None, "profissional"),
        (
            "DELETE",
            f"/v1/planos/{_beta('plano', 'v2')}/itens/estrategia/"
            f"{_beta('estrategia', 'v2', 'geral')}",
            None,
            "profissional",
        ),
        ("GET", f"/v1/sessoes/{_beta('sessao', '0')}", None, "profissional"),
        (
            "POST",
            f"/v1/sessoes/{_beta('sessao', '0')}/invalidar",
            {"motivo": "Outra clínica"},
            "profissional",
        ),
        (
            "POST",
            "/v1/sessoes",
            {"agendamento_id": str(_beta("agendamento", "avulso")), "medidas": []},
            "profissional",
        ),
        (
            "GET",
            f"/v1/criancas/{_beta('crianca', 'davi')}/observacoes-profissionais",
            None,
            "profissional",
        ),
        (
            "POST",
            f"/v1/observacoes-profissionais/{_beta('observacao_profissional', '1')}/invalidar",
            {"motivo": "Outra clínica"},
            "profissional",
        ),
        (
            "GET",
            f"/v1/criancas/{_beta('crianca', 'davi')}/evolucao?de=2026-01-01&ate=2026-12-31",
            None,
            "profissional",
        ),
        ("GET", f"/v1/criancas/{_beta('crianca', 'davi')}/relatorios", None, "profissional"),
        (
            "POST",
            f"/v1/criancas/{_beta('crianca', 'davi')}/relatorios",
            {
                "titulo": "Outra clínica",
                "periodo_inicio": "2026-12-01",
                "periodo_fim": "2026-12-22",
            },
            "profissional",
        ),
        ("GET", f"/v1/relatorios/{_beta('relatorio', 'dez')}", None, "profissional"),
        ("PATCH", f"/v1/relatorios/{_beta('relatorio', 'dez')}", {"titulo": "X1"}, "profissional"),
        ("POST", f"/v1/relatorios/{_beta('relatorio', 'dez')}/finalizar", None, "profissional"),
        ("POST", f"/v1/relatorios/{_beta('relatorio', 'dez')}/liberar", None, "profissional"),
        ("GET", f"/v1/relatorios/{_beta('relatorio', 'dez')}/pdf", None, "profissional"),
    ],
)
async def test_plano_e_sessoes_de_outra_clinica(
    api: AppECliente, metodo: str, caminho: str, corpo: dict[str, Any] | None, perfil: str
) -> None:
    app, cliente = api
    chave = "renata" if perfil == "gestor" else "ana"
    resposta = await cliente.request(
        metodo,
        caminho,
        json=corpo,
        headers={**token_seed(app, "alfa", chave, perfil), "Idempotency-Key": str(uuid.uuid4())},
    )
    if caminho == "/v1/sessoes":  # o agendamento vem no corpo: campo inválido, não 404
        assert verificar_problema(resposta, 422, "validacao")["erros"][0]["campo"] == (
            "agendamento_id"
        )
    else:
        verificar_problema(resposta, 404, "nao_encontrado")
