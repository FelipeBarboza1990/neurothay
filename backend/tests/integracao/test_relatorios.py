"""Relatórios de evolução (etapa 7): ciclo de vida, travas, PDF pelo worker e liberação.

Os testes que liberam usam crianças e famílias novas (os relatórios dos seeds ficam intactos
para os testes do portal); os que só leem dados usam o prontuário do Lucas F.
"""

import hashlib
import os
import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.modulos.relatorios import pdf, servico
from neurothay.nucleo.armazenamento import ArmazenamentoLocal
from neurothay.nucleo.auditoria import Origem
from neurothay.nucleo.autorizacao import PROFISSIONAL, Contexto
from neurothay.nucleo.banco import sessao_clinica
from neurothay.seeds.carga import id_seed
from tests.acesso import (
    A,
    EnviadorFalso,
    eventos,
    hoje_na_clinica,
    novo_usuario,
    tarefas,
    token,
    token_seed,
)
from tests.apoio import AppECliente, verificar_problema
from tests.clinica_teste import inserir
from tests.crianca_teste import ANA, BRUNO, nova_crianca

pytestmark = [pytest.mark.integracao, pytest.mark.anyio]

LUCAS = id_seed("alfa", "crianca", "lucas")
PDF_FALSO = b"%PDF-1.7\n% relatorio de teste\n%%EOF\n"
ENTRADA_DEZEMBRO = {
    "titulo": "Relatório de evolução: dezembro",
    "periodo_inicio": "2026-12-01",
    "periodo_fim": "2026-12-22",
    "comparacao_inicio": "2026-11-01",
    "comparacao_fim": "2026-11-30",
}


def _ana(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "ana", "profissional")


def _bruno(app: FastAPI) -> dict[str, str]:
    return token_seed(app, "alfa", "bruno", "profissional")


async def _familia(engine_dono: AsyncEngine, crianca: uuid.UUID) -> tuple[uuid.UUID, str]:
    """Responsável com acesso ao portal vinculado à criança; devolve (responsável, e-mail)."""
    usuario, email, _ = await novo_usuario(engine_dono, perfil="responsavel")
    responsavel = await inserir(
        engine_dono, "responsaveis", clinica_id=A, usuario_id=usuario, nome="Família"
    )
    await inserir(
        engine_dono,
        "crianca_responsavel",
        clinica_id=A,
        crianca_id=crianca,
        responsavel_id=responsavel,
        parentesco="mae",
        representante_legal=True,
        pode_acessar_portal=True,
        inicio=hoje_na_clinica() - timedelta(days=30),
    )
    return responsavel, email


def _da_tarefa(lista: list[dict[str, Any]], relatorio_id: object) -> list[dict[str, Any]]:
    return [t for t in lista if t["args"]["relatorio_id"] == str(relatorio_id)]


async def _gerar_pdf(app: FastAPI, relatorio_id: uuid.UUID) -> bool:
    """O que o worker faz com a tarefa ``gerar_pdf_relatorio``."""
    return await servico.gerar_pdf(
        app.state.engines, app.state.armazenamento, app.state.cifra_campos, A, relatorio_id
    )


async def test_rascunho_vem_com_os_dados_do_periodo(api: AppECliente) -> None:
    app, cliente = api
    criado = await cliente.post(
        f"/v1/criancas/{LUCAS}/relatorios", json=ENTRADA_DEZEMBRO, headers=_ana(app)
    )
    assert criado.status_code == 201, criado.text
    relatorio = criado.json()
    assert criado.headers["location"] == f"/v1/relatorios/{relatorio['id']}"
    assert relatorio["status"] == "rascunho"
    assert relatorio["autor_nome"] == "Ana Souza"
    assert relatorio["pdf_disponivel"] is False
    dados = relatorio["dados"]
    assert dados["periodo"] == {"de": "2026-12-01", "ate": "2026-12-22"}
    assert dados["comparacao"] == {"de": "2026-11-01", "ate": "2026-11-30"}
    assert dados["objetivos"]
    secoes = relatorio["conteudo"]["secoes"]
    # Estrutura sugerida: introdução, um por objetivo (com gráfico), frequência, ..., final.
    assert secoes[0] == {"tipo": "texto", "titulo": "Introdução", "texto": ""}
    assert [s["objetivo_base_id"] for s in secoes if s["tipo"] == "objetivo"] == [
        o["objetivo_base_id"] for o in dados["objetivos"]
    ]
    assert all(s["texto"] == "" for s in secoes)  # nenhum texto gerado pelo sistema
    assert secoes[-1]["titulo"] == "Considerações finais"

    lista = await cliente.get(f"/v1/criancas/{LUCAS}/relatorios", headers=_ana(app))
    assert relatorio["id"] in {r["id"] for r in lista.json()["dados"]}
    assert "conteudo" not in lista.json()["dados"][0]


async def test_validacoes_de_periodo_e_secoes(api: AppECliente) -> None:
    app, cliente = api
    caminho = f"/v1/criancas/{LUCAS}/relatorios"
    invertido = {**ENTRADA_DEZEMBRO, "periodo_fim": "2026-11-01"}
    sem_fim = {**ENTRADA_DEZEMBRO, "comparacao_fim": None}
    longo = {**ENTRADA_DEZEMBRO, "periodo_inicio": "2020-01-01"}
    for corpo, campo in (
        (invertido, "periodo_fim"),
        (sem_fim, "comparacao_fim"),
        (longo, "periodo_fim"),
    ):
        erro = verificar_problema(
            await cliente.post(caminho, json=corpo, headers=_ana(app)), 422, "validacao"
        )
        assert erro["erros"][0]["campo"] == campo

    relatorio = (await cliente.post(caminho, json=ENTRADA_DEZEMBRO, headers=_ana(app))).json()
    estranho = {"secoes": [{"tipo": "objetivo", "objetivo_base_id": str(uuid.uuid4())}]}
    erro = verificar_problema(
        await cliente.patch(
            f"/v1/relatorios/{relatorio['id']}", json={"conteudo": estranho}, headers=_ana(app)
        ),
        422,
        "validacao",
    )
    assert erro["erros"][0]["campo"] == "conteudo.secoes[0].objetivo_base_id"


async def test_ciclo_de_vida_travas_pdf_e_liberacao(
    api: AppECliente, engine_dono: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, cliente = api
    monkeypatch.setattr(pdf, "renderizar", lambda _dados: PDF_FALSO)
    crianca = await nova_crianca(engine_dono, ANA, BRUNO)
    responsavel, email = await _familia(engine_dono, crianca)
    criado = await cliente.post(
        f"/v1/criancas/{crianca}/relatorios", json=ENTRADA_DEZEMBRO, headers=_ana(app)
    )
    rid = criado.json()["id"]
    caminho = f"/v1/relatorios/{rid}"

    # Edição com If-Match: versão velha -> 412; a atual -> 200 com ETag novo.
    lido = await cliente.get(caminho, headers=_ana(app))
    versao = lido.headers["etag"]
    secoes = lido.json()["conteudo"]["secoes"]
    secoes[0]["texto"] = "Texto escrito pela profissional."
    editado = await cliente.patch(
        caminho,
        json={"titulo": "Relatório de dezembro", "conteudo": {"secoes": secoes}},
        headers={**_ana(app), "If-Match": versao},
    )
    assert editado.status_code == 200, editado.text
    assert editado.headers["etag"] != versao
    assert editado.json()["conteudo"]["secoes"][0]["texto"] == "Texto escrito pela profissional."
    verificar_problema(
        await cliente.patch(
            caminho, json={"titulo": "Outro"}, headers={**_ana(app), "If-Match": versao}
        ),
        412,
        "precondicao_falhou",
    )
    # Bruno (da equipe) também edita; liberar e baixar antes de finalizar: 409.
    assert (await cliente.patch(caminho, json={}, headers=_bruno(app))).status_code == 200
    verificar_problema(await cliente.post(f"{caminho}/liberar", headers=_ana(app)), 409, "conflito")
    verificar_problema(await cliente.get(f"{caminho}/pdf", headers=_ana(app)), 409, "conflito")

    finalizado = await cliente.post(f"{caminho}/finalizar", headers=_ana(app))
    assert finalizado.status_code == 202, finalizado.text
    assert finalizado.json()["status"] == "finalizado"
    assert finalizado.json()["pdf_disponivel"] is False
    [tarefa] = _da_tarefa(await tarefas(engine_dono, servico.TAREFA_PDF), rid)
    assert tarefa["args"] == {"relatorio_id": rid, "clinica_id": str(A)}  # só identificadores

    # Congelado: não edita nem finaliza de novo; liberar sem PDF: 409.
    verificar_problema(await cliente.patch(caminho, json={}, headers=_ana(app)), 409, "conflito")
    verificar_problema(
        await cliente.post(f"{caminho}/finalizar", headers=_ana(app)), 409, "conflito"
    )
    verificar_problema(await cliente.post(f"{caminho}/liberar", headers=_ana(app)), 409, "conflito")

    # Worker: gera uma vez (idempotente) e liga o documento com hash e tamanho.
    assert await _gerar_pdf(app, uuid.UUID(rid)) is True
    assert await _gerar_pdf(app, uuid.UUID(rid)) is False
    async with engine_dono.connect() as conexao:
        documento = (
            await conexao.execute(
                text(
                    "SELECT d.* FROM neurothay.documentos d"
                    " JOIN neurothay.relatorios r ON r.documento_id = d.id WHERE r.id = :id"
                ),
                {"id": rid},
            )
        ).one()
    assert documento.sha256 == hashlib.sha256(PDF_FALSO).digest()
    assert documento.tamanho_bytes == len(PDF_FALSO)
    assert documento.chave_objeto.startswith(f"clinicas/{A}/")
    assert "Teste" not in documento.nome_arquivo  # nunca o nome da criança
    assert (await cliente.get(caminho, headers=_ana(app))).json()["pdf_disponivel"] is True

    # Liberar: só o autor (403 auditado para o colega da equipe).
    negado = await cliente.post(f"{caminho}/liberar", headers=_bruno(app))
    verificar_problema(negado, 403, "sem_permissao")
    [evento] = await eventos(engine_dono, request_id=uuid.UUID(negado.headers["x-request-id"]))
    assert (evento["acao"], evento["resultado"]) == ("relatorio.liberar", "negado")
    liberado = await cliente.post(f"{caminho}/liberar", headers=_ana(app))
    assert liberado.status_code == 200, liberado.text
    assert liberado.json()["status"] == "liberado_responsaveis"
    assert liberado.json()["liberado_em"] is not None
    verificar_problema(await cliente.post(f"{caminho}/liberar", headers=_ana(app)), 409, "conflito")

    # Aviso por e-mail: uma tarefa por responsável com acesso ao portal, sem conteúdo.
    [aviso] = _da_tarefa(await tarefas(engine_dono, servico.TAREFA_EMAIL_LIBERADO), rid)
    assert aviso["args"]["responsavel_id"] == str(responsavel)
    enviador = EnviadorFalso()
    assert await servico.enviar_email_liberado(
        app.state.engines, enviador, app.state.config, A, uuid.UUID(rid), responsavel
    )
    [mensagem] = enviador.mensagens
    assert mensagem.para == email
    assert "/portal/relatorios" in mensagem.texto
    assert "Teste" not in mensagem.texto + mensagem.assunto
    outro = await inserir(engine_dono, "responsaveis", clinica_id=A, nome="Sem vínculo")
    assert not await servico.enviar_email_liberado(
        app.state.engines, enviador, app.state.config, A, uuid.UUID(rid), outro
    )

    # Download: URL assinada da API local, que entrega o arquivo como anexo.
    url = await cliente.get(f"{caminho}/pdf", headers=_ana(app))
    assert url.status_code == 200, url.text
    assert url.json()["metodo"] == "GET"
    arquivo = await cliente.get(url.json()["url"].removeprefix(app.state.config.api_url_publica))
    assert arquivo.status_code == 200
    assert arquivo.content == PDF_FALSO
    assert arquivo.headers["content-type"] == "application/pdf"
    assert arquivo.headers["content-disposition"].startswith("attachment;")
    assert arquivo.headers["cache-control"] == "private, no-store"

    # Portal: a família vê e baixa o relatório liberado.
    usuario = await _usuario_do(engine_dono, responsavel)
    portal = token(app, usuario, clinica_id=A, perfil="responsavel", otp=False)
    lista = await cliente.get(f"/v1/portal/criancas/{crianca}/relatorios", headers=portal)
    assert [r["id"] for r in lista.json()["dados"]] == [rid]
    assert (await cliente.get(f"/v1/portal/relatorios/{rid}/pdf", headers=portal)).is_success

    # Auditoria das ações (leituras incluídas), sem conteúdo nos detalhes.
    acoes = [e["acao"] for e in await eventos(engine_dono, recurso_id=uuid.UUID(rid))]
    for acao in (
        "relatorio.criar",
        "relatorio.ler",
        "relatorio.editar",
        "relatorio.finalizar",
        "relatorio.liberar",
        "relatorio.baixar",
        "portal.relatorio.baixar",
    ):
        assert acao in acoes


async def _usuario_do(engine_dono: AsyncEngine, responsavel: uuid.UUID) -> uuid.UUID:
    async with engine_dono.connect() as conexao:
        usuario: uuid.UUID = await conexao.scalar(
            text("SELECT usuario_id FROM neurothay.responsaveis WHERE id = :id"),
            {"id": responsavel},
        )
    return usuario


class _Desfazer(Exception):
    pass


async def _finalizar_e_desfazer(app: FastAPI, relatorio_id: uuid.UUID) -> None:
    """Finaliza como a rota faz e desfaz a transação no fim (erro depois de enfileirar)."""
    async with sessao_clinica(app.state.engines.app, A) as sessao:
        ctx = Contexto(
            usuario_id=id_seed("alfa", "usuario", "ana"),
            perfil=PROFISSIONAL,
            clinica_id=A,
            sessao=sessao,
            origem=Origem(request_id=uuid.uuid4(), ip=None, user_agent=None),
            acao="relatorio.finalizar",
            hoje=hoje_na_clinica(),
            profissional_id=ANA,
        )
        await servico.finalizar(ctx, relatorio_id, app.state.cifra_campos)
        raise _Desfazer


async def test_finalizar_desfeito_nao_deixa_tarefa(
    api: AppECliente, engine_dono: AsyncEngine
) -> None:
    app, cliente = api
    crianca = await nova_crianca(engine_dono, ANA)
    criado = await cliente.post(
        f"/v1/criancas/{crianca}/relatorios", json=ENTRADA_DEZEMBRO, headers=_ana(app)
    )
    rid = uuid.UUID(criado.json()["id"])

    with pytest.raises(_Desfazer):
        await _finalizar_e_desfazer(app, rid)

    assert _da_tarefa(await tarefas(engine_dono, servico.TAREFA_PDF), rid) == []
    lido = await cliente.get(f"/v1/relatorios/{rid}", headers=_ana(app))
    assert lido.json()["status"] == "rascunho"
    assert await _gerar_pdf(app, rid) is False  # rascunho não gera PDF


def _exigir_weasyprint() -> None:
    """Pula sem as bibliotecas nativas, a não ser na CI (NEUROTHAY_EXIGIR_WEASYPRINT=1)."""
    try:
        import weasyprint  # noqa: F401
    except OSError as exc:
        if os.environ.get("NEUROTHAY_EXIGIR_WEASYPRINT"):
            raise
        pytest.skip(
            f"bibliotecas nativas do WeasyPrint ausentes ({exc}); no Windows, rode "
            "infra/scripts/windows/instalar-gtk.ps1 e defina WEASYPRINT_DLL_DIRECTORIES"
        )


async def test_worker_gera_pdf_de_verdade(api: AppECliente, engine_dono: AsyncEngine) -> None:
    _exigir_weasyprint()
    app, cliente = api
    criado = await cliente.post(
        f"/v1/criancas/{LUCAS}/relatorios", json=ENTRADA_DEZEMBRO, headers=_ana(app)
    )
    rid = criado.json()["id"]
    secoes = criado.json()["conteudo"]["secoes"]
    secoes[-1]["texto"] = "Conclusão escrita pela profissional <b>sem HTML</b>."
    await cliente.patch(
        f"/v1/relatorios/{rid}", json={"conteudo": {"secoes": secoes}}, headers=_ana(app)
    )
    await cliente.post(f"/v1/relatorios/{rid}/finalizar", headers=_ana(app))

    assert await _gerar_pdf(app, uuid.UUID(rid)) is True

    async with engine_dono.connect() as conexao:
        documento = (
            await conexao.execute(
                text(
                    "SELECT d.chave_objeto, d.sha256 FROM neurothay.documentos d"
                    " JOIN neurothay.relatorios r ON r.documento_id = d.id WHERE r.id = :id"
                ),
                {"id": rid},
            )
        ).one()
    armazenamento: ArmazenamentoLocal = app.state.armazenamento
    conteudo = await armazenamento.ler(documento.chave_objeto)
    assert conteudo.startswith(b"%PDF-")
    assert hashlib.sha256(conteudo).digest() == documento.sha256
    paginas = PdfReader(armazenamento.caminho(documento.chave_objeto)).pages
    assert len(paginas) >= 1
    texto = " ".join(p.extract_text() for p in paginas)
    for trecho in ("Relatório de evolução: dezembro", "Lucas F.", "Ana Souza", "Frequência"):
        assert trecho in texto
    assert "<b>sem HTML</b>" in texto  # texto do profissional escapado, nunca interpretado
