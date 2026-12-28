"""Seeds fictícios: idempotentes e carregados pela API sob RLS."""

import pytest
from sqlalchemy import pool, text
from sqlalchemy.ext.asyncio import create_async_engine

from neurothay.modelos import tabelas_de_clinica
from neurothay.nucleo.cifra import CifraCampos
from neurothay.seeds.__main__ import main
from neurothay.seeds.carga import CLINICAS, MARCADOR, carregar, contar, id_seed
from tests.banco import Bancos, executar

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
    bancos: Bancos, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("NEUROTHAY_BANCO_URL", bancos.app)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_AUTH", bancos.auth)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_PLATAFORMA", bancos.plataforma)
    monkeypatch.setenv("NEUROTHAY_BANCO_URL_MIGRACOES", bancos.dono)
    monkeypatch.setenv("NEUROTHAY_AMBIENTE", "local")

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
