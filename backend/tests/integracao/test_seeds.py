"""Seeds fictícios: idempotentes e carregados pela API sob RLS."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from sqlalchemy import pool, text
from sqlalchemy.ext.asyncio import create_async_engine

from neurothay.modelos import tabelas_de_clinica
from neurothay.modulos.relatorios import pdf
from neurothay.nucleo.armazenamento import ArmazenamentoLocal
from neurothay.nucleo.cifra import CifraCampos
from neurothay.seeds.__main__ import main
from neurothay.seeds.carga import CLINICAS, MARCADOR, carregar, contar, id_seed
from tests.apoio import SENHAS_TESTE
from tests.banco import Bancos, banco_temporario, config_alembic, executar, login_app

pytestmark = pytest.mark.integracao


def _contagens(bancos: Bancos) -> dict[str, dict[str, int]]:
    async def contar_tudo() -> dict[str, dict[str, int]]:
        engine = create_async_engine(bancos.app, poolclass=pool.NullPool)
        try:
            return {c.chave: await contar(engine, id_seed(c.chave, "clinica")) for c in CLINICAS}
        finally:
            await engine.dispose()

    return executar(contar_tudo)


def test_seeds_preenchem_todas_as_tabelas_de_clinica(bancos: Bancos) -> None:
    contagens = _contagens(bancos)
    for clinica in contagens.values():
        assert set(clinica) == {t.name for t in tabelas_de_clinica()}
        assert min(clinica.values()) > 0
    # Outros testes do mesmo banco cadastram crianças novas: as dos seeds são o mínimo.
    for c in CLINICAS:
        assert contagens[c.chave]["criancas"] >= len(c.criancas)


def test_seeds_sao_idempotentes(bancos: Bancos) -> None:
    antes = _contagens(bancos)

    async def de_novo() -> dict[str, bool]:
        engine_app = create_async_engine(bancos.app, poolclass=pool.NullPool)
        engine_dono = create_async_engine(bancos.dono, poolclass=pool.NullPool)
        try:
            return await carregar(engine_app, engine_dono)
        finally:
            await engine_app.dispose()
            await engine_dono.dispose()

    assert executar(de_novo) == {c.nome: False for c in CLINICAS}
    assert _contagens(bancos) == antes


def test_linha_de_comando(
    bancos: Bancos,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("NEUROTHAY_BANCO_URL", bancos.app)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_AUTH", bancos.auth)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_PLATAFORMA", bancos.plataforma)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_MIGRACOES", bancos.dono)
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", "local")
    monkeypatch.setenv("NEUROTHAY_ARMAZENAMENTO_DIR", str(tmp_path))

    assert main() == 0

    saida = capsys.readouterr().out
    assert "Clínica Exemplo Alfa: já existia (pulada)" in saida
    assert "Clínica Exemplo Beta: já existia (pulada)" in saida
    assert "renata@clinica-alfa.example" in saida
    assert "(sem 2FA)" in saida


def test_seeds_cifram_os_textos_e_migram_marcadores_antigos(bancos: Bancos) -> None:
    observacao = id_seed("alfa", "observacao_responsavel", "1")
    alfa = id_seed("alfa", "clinica")
    campos = CifraCampos.de_desenvolvimento()
    ler = text("SELECT texto_cifrado FROM neurothay.observacoes_responsaveis WHERE id = :id")

    def decifrar(valor: bytes) -> str:
        return campos.decifrar(
            alfa,
            valor,
            tabela="observacoes_responsaveis",
            coluna="texto_cifrado",
            registro_id=observacao,
        )

    async def cenario() -> tuple[str, bytes, str]:
        engine_app = create_async_engine(bancos.app, poolclass=pool.NullPool)
        engine_dono = create_async_engine(bancos.dono, poolclass=pool.NullPool)
        try:
            async with engine_dono.begin() as conexao:
                original = decifrar((await conexao.execute(ler, {"id": observacao})).scalar_one())
                # Valor gravado por uma versão antiga da carga (marcador legível).
                await conexao.execute(text("SET LOCAL search_path TO neurothay"))
                await conexao.execute(
                    text("UPDATE observacoes_responsaveis SET texto_cifrado = :v WHERE id = :id"),
                    {"v": MARCADOR + b"texto antigo", "id": observacao},
                )
            await carregar(engine_app, engine_dono)
            async with engine_dono.connect() as conexao:
                migrado = (await conexao.execute(ler, {"id": observacao})).scalar_one()
            return original, migrado, decifrar(migrado)
        finally:
            await engine_app.dispose()
            await engine_dono.dispose()

    original, migrado, texto_migrado = executar(cenario)
    assert original == "Pediu 'água, por favor' sozinho no almoço."
    assert not migrado.startswith(MARCADOR)
    assert texto_migrado == "texto antigo"


# Volta um banco semeado agora ao estado da etapa 5: sem os objetivos que entraram depois
# (interagir, regular) e sem o histórico das 17h. Sem gatilhos (o plano publicado é imutável).
_VOLTAR_A_ETAPA_5 = (
    "SET LOCAL session_replication_role = replica",
    """CREATE TEMP TABLE historico ON COMMIT DROP AS
       SELECT id FROM neurothay.agendamentos
        WHERE to_char(inicio AT TIME ZONE 'UTC', 'HH24:MI') = '20:00'""",
    """DELETE FROM neurothay.sessao_objetivos WHERE objetivo_id = ANY(:novos)
        OR sessao_id IN (SELECT id FROM neurothay.sessoes
                          WHERE agendamento_id IN (SELECT id FROM historico))""",
    "DELETE FROM neurothay.objetivo_habilidades WHERE objetivo_id = ANY(:novos)",
    "DELETE FROM neurothay.objetivos WHERE id = ANY(:novos)",
    "DELETE FROM neurothay.sessoes WHERE agendamento_id IN (SELECT id FROM historico)",
    "DELETE FROM neurothay.agendamentos WHERE id IN (SELECT id FROM historico)",
)


def test_seeds_atualizam_banco_de_versao_anterior() -> None:
    """Banco semeado pela etapa 5 (plano publicado sem os objetivos novos): os seeds atuais
    completam o histórico sem erro, só com os objetivos que existem, e de novo não mudam nada."""
    novos = [
        id_seed(c.chave, "objetivo", versao, nome)
        for c in CLINICAS
        for versao, nome in (("v1", "interagir"), ("v2", "interagir"), ("v2", "regular"))
    ]
    alfa = id_seed("alfa", "clinica")
    with banco_temporario() as url_dono:
        command.upgrade(config_alembic(url_dono), "head")
        with login_app(url_dono) as url_app:

            async def cenario() -> tuple[dict[str, bool], dict[str, int], dict[str, int]]:
                engine_app = create_async_engine(url_app, poolclass=pool.NullPool)
                engine_dono = create_async_engine(url_dono, poolclass=pool.NullPool)
                try:
                    await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                    async with engine_dono.begin() as conexao:
                        for sql in _VOLTAR_A_ETAPA_5:
                            await conexao.execute(text(sql), {"novos": novos})
                    gravadas = await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                    depois = await contar(engine_app, alfa)
                    await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                    return gravadas, depois, await contar(engine_app, alfa)
                finally:
                    await engine_app.dispose()
                    await engine_dono.dispose()

            gravadas, depois, de_novo = executar(cenario)
    assert gravadas == {c.nome: False for c in CLINICAS}
    assert depois == de_novo
    assert depois["sessao_objetivos"] > 0


# Banco semeado pela etapa 6: sem a tabela de crianças dos comunicados preenchida nem os dados
# do portal da etapa 7 (atividade publicada recente, rascunho e comunicado para a família).
_VOLTAR_A_ETAPA_6 = (
    "DELETE FROM neurothay.comunicado_destinatarios WHERE comunicado_id = ANY(:comunicados)",
    "DELETE FROM neurothay.comunicado_criancas WHERE comunicado_id = ANY(:comunicados)",
    "DELETE FROM neurothay.comunicados WHERE id = ANY(:comunicados)",
    "DELETE FROM neurothay.atividades_casa WHERE id = ANY(:atividades)",
)


def test_seeds_do_portal_completam_banco_da_etapa_6() -> None:
    comunicados = [id_seed(c.chave, "comunicado", "familia") for c in CLINICAS]
    atividades = [
        id_seed(c.chave, "atividade_casa", chave)
        for c in CLINICAS
        for chave in ("vez", "rotina-banho")
    ]
    alfa = id_seed("alfa", "clinica")
    with banco_temporario() as url_dono:
        command.upgrade(config_alembic(url_dono), "head")
        with login_app(url_dono) as url_app:

            async def cenario() -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
                engine_app = create_async_engine(url_app, poolclass=pool.NullPool)
                engine_dono = create_async_engine(url_dono, poolclass=pool.NullPool)
                try:
                    await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                    async with engine_dono.begin() as conexao:
                        for sql in _VOLTAR_A_ETAPA_6:
                            await conexao.execute(
                                text(sql), {"comunicados": comunicados, "atividades": atividades}
                            )
                    antes = await contar(engine_app, alfa)
                    await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                    depois = await contar(engine_app, alfa)
                    await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                    return antes, depois, await contar(engine_app, alfa)
                finally:
                    await engine_app.dispose()
                    await engine_dono.dispose()

            antes, depois, de_novo = executar(cenario)
    assert antes["comunicado_criancas"] == 0
    assert depois["comunicado_criancas"] == 1
    assert depois["atividades_casa"] == antes["atividades_casa"] + 2
    assert depois["comunicado_destinatarios"] == antes["comunicado_destinatarios"] + 1
    assert depois == de_novo


def test_seeds_dos_relatorios_completam_banco_da_etapa_6(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Banco da etapa 6 (relatório de dezembro com texto livre e documento sem arquivo, sem o
    rascunho): os seeds escrevem as seções, congelam os dados, geram e gravam o PDF e criam o
    rascunho; de novo, não mudam nada."""
    monkeypatch.setattr(pdf, "renderizar", lambda _dados: b"%PDF-1.7 seed")
    armazenamento = ArmazenamentoLocal(tmp_path, b"chave", "http://api.teste", 300)
    campos = CifraCampos.de_desenvolvimento()
    alfa = id_seed("alfa", "clinica")
    dezembro = id_seed("alfa", "relatorio", "dez")
    documento = id_seed("alfa", "documento", "relatorio-dez")
    rascunhos = [id_seed(c.chave, "relatorio", "rascunho-trimestre") for c in CLINICAS]
    estado = text(
        "SELECT r.conteudo_cifrado, d.sha256, d.tamanho_bytes, d.chave_objeto"
        " FROM neurothay.relatorios r JOIN neurothay.documentos d ON d.id = r.documento_id"
        " WHERE r.id = :id"
    )
    with banco_temporario() as url_dono:
        command.upgrade(config_alembic(url_dono), "head")
        with login_app(url_dono) as url_app:

            async def cenario() -> tuple[Any, Any, dict[str, int], dict[str, int]]:
                engine_app = create_async_engine(url_app, poolclass=pool.NullPool)
                engine_dono = create_async_engine(url_dono, poolclass=pool.NullPool)
                try:
                    await carregar(engine_app, engine_dono, senhas=SENHAS_TESTE)
                    antigo = campos.cifrar(
                        alfa,
                        "Relatório fictício.",
                        tabela="relatorios",
                        coluna="conteudo_cifrado",
                        registro_id=dezembro,
                    )
                    async with engine_dono.begin() as conexao:
                        await conexao.execute(
                            text("DELETE FROM neurothay.relatorios WHERE id = ANY(:ids)"),
                            {"ids": rascunhos},
                        )
                        await conexao.execute(
                            text(
                                "UPDATE neurothay.relatorios SET conteudo_cifrado = :c"
                                " WHERE id = :id"
                            ),
                            {"c": antigo, "id": dezembro},
                        )
                    antes = await contar(engine_app, alfa)
                    await carregar(
                        engine_app, engine_dono, senhas=SENHAS_TESTE, armazenamento=armazenamento
                    )
                    async with engine_dono.connect() as conexao:
                        depois = (await conexao.execute(estado, {"id": dezembro})).one()
                    contagem = await contar(engine_app, alfa)
                    await carregar(
                        engine_app, engine_dono, senhas=SENHAS_TESTE, armazenamento=armazenamento
                    )
                    async with engine_dono.connect() as conexao:
                        de_novo = (await conexao.execute(estado, {"id": dezembro})).one()
                    assert await contar(engine_app, alfa) == contagem
                    return depois, de_novo, antes, contagem
                finally:
                    await engine_app.dispose()
                    await engine_dono.dispose()

            depois, de_novo, antes, contagem = executar(cenario)
    assert contagem["relatorios"] == antes["relatorios"] + 1  # o rascunho
    conteudo = json.loads(
        campos.decifrar(
            alfa,
            depois.conteudo_cifrado,
            tabela="relatorios",
            coluna="conteudo_cifrado",
            registro_id=dezembro,
        )
    )
    assert conteudo["dados"]["periodo"] == {"de": "2026-12-01", "ate": "2026-12-22"}
    assert conteudo["secoes"][0]["texto"].startswith("Relatório das sessões de dezembro")
    assert depois.sha256 == hashlib.sha256(b"%PDF-1.7 seed").digest()
    assert depois.tamanho_bytes == len(b"%PDF-1.7 seed")
    assert depois.chave_objeto == f"clinicas/{alfa}/{documento}"
    assert (tmp_path / "clinicas" / str(alfa) / str(documento)).read_bytes() == b"%PDF-1.7 seed"
    assert de_novo == depois
