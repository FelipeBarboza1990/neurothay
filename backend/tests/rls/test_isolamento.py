"""Clínica A contra clínica B em cada tabela (docs/06_banco_de_dados.md, seções 6.3 e 6.13).

As tabelas de clínica vêm do ``MetaData`` (toda tabela com ``clinica_id`` obrigatório): uma
tabela nova entra no teste sem ninguém lembrar de incluí-la. Tudo roda pela engine da API, um
login comum membro de ``neurothay_app``, sobre os seeds fictícios das duas clínicas.
"""

import uuid
from typing import Any

import psycopg
import pytest
from sqlalchemy import Table, and_, delete, func, insert, select, text, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.modelos import tabelas_de_clinica
from neurothay.modulos.auditoria.modelos import Auditoria
from neurothay.modulos.clinica.modelos import Clinica
from neurothay.modulos.identidade.modelos import (
    CredencialUsuario,
    OperadorPlataforma,
    SessaoAutenticacao,
    TokenRedefinicaoSenha,
    Usuario,
    Vinculo,
)
from neurothay.nucleo.banco import sessao_clinica
from neurothay.seeds.carga import id_seed

pytestmark = [pytest.mark.anyio, pytest.mark.integracao]

TABELAS = tabelas_de_clinica()
A = id_seed("alfa", "clinica")
B = id_seed("beta", "clinica")


def _ids(tabela: Table) -> str:
    return tabela.name


def _erro_privilegio(erro: pytest.ExceptionInfo[ProgrammingError]) -> str:
    assert isinstance(erro.value.orig, psycopg.errors.InsufficientPrivilege)
    return str(erro.value.orig)


async def _linha_da_outra(engine_dono: AsyncEngine, tabela: Table) -> dict[str, Any]:
    """Uma linha da clínica B, lida pelo superusuário (que ignora a RLS)."""
    async with engine_dono.connect() as conexao:
        linha = (
            await conexao.execute(select(tabela).where(tabela.c.clinica_id == B).limit(1))
        ).one()
    return dict(linha._mapping)


def _mesma_chave(tabela: Table, linha: dict[str, Any]) -> Any:
    return and_(*(coluna == linha[coluna.name] for coluna in tabela.primary_key.columns))


async def _tem_privilegio(engine: AsyncEngine, tabela: Table, privilegio: str) -> bool:
    async with engine.connect() as conexao:
        return bool(
            await conexao.scalar(
                text("SELECT has_table_privilege(:tabela, :privilegio)"),
                {"tabela": f"neurothay.{tabela.name}", "privilegio": privilegio},
            )
        )


def test_todas_as_tabelas_de_clinica_estao_no_teste() -> None:
    assert len(TABELAS) == 40


@pytest.mark.parametrize(("propria", "outra"), [(A, B), (B, A)], ids=["alfa", "beta"])
@pytest.mark.parametrize("tabela", TABELAS, ids=_ids)
async def test_clinica_ve_apenas_as_proprias_linhas(
    engine_app: AsyncEngine, tabela: Table, propria: uuid.UUID, outra: uuid.UUID
) -> None:
    async with sessao_clinica(engine_app, propria) as sessao:
        consulta = select(tabela.c.clinica_id, func.count()).group_by(tabela.c.clinica_id)
        por_clinica = {clinica: linhas for clinica, linhas in await sessao.execute(consulta)}
        da_outra = await sessao.scalar(
            select(func.count()).select_from(tabela).where(tabela.c.clinica_id == outra)
        )

    assert set(por_clinica) == {propria}  # os seeds preenchem todas as tabelas
    assert por_clinica[propria] > 0
    assert da_outra == 0


@pytest.mark.parametrize("tabela", TABELAS, ids=_ids)
async def test_sem_contexto_nenhuma_linha_visivel(engine_app: AsyncEngine, tabela: Table) -> None:
    async with engine_app.connect() as conexao:
        assert await conexao.scalar(select(func.count()).select_from(tabela)) == 0


@pytest.mark.parametrize("tabela", TABELAS, ids=_ids)
async def test_nao_altera_linha_da_outra_clinica(
    engine_app: AsyncEngine, engine_dono: AsyncEngine, tabela: Table
) -> None:
    linha = await _linha_da_outra(engine_dono, tabela)
    comando = (
        update(tabela)
        .where(_mesma_chave(tabela, linha))
        .values(clinica_id=A)
        .execution_options(synchronize_session=False)
    )

    if await _tem_privilegio(engine_app, tabela, "UPDATE"):
        async with sessao_clinica(engine_app, A) as sessao:
            assert (await sessao.execute(comando)).rowcount == 0  # type: ignore[attr-defined]
    else:
        with pytest.raises(ProgrammingError) as erro:
            async with sessao_clinica(engine_app, A) as sessao:
                await sessao.execute(comando)
        assert "permission denied" in _erro_privilegio(erro)

    assert await _linha_da_outra(engine_dono, tabela) == linha


@pytest.mark.parametrize("tabela", TABELAS, ids=_ids)
async def test_nao_apaga_linha_da_outra_clinica(
    engine_app: AsyncEngine, engine_dono: AsyncEngine, tabela: Table
) -> None:
    linha = await _linha_da_outra(engine_dono, tabela)
    comando = (
        delete(tabela)
        .where(_mesma_chave(tabela, linha))
        .execution_options(synchronize_session=False)
    )

    if await _tem_privilegio(engine_app, tabela, "DELETE"):
        async with sessao_clinica(engine_app, A) as sessao:
            assert (await sessao.execute(comando)).rowcount == 0  # type: ignore[attr-defined]
    else:
        with pytest.raises(ProgrammingError) as erro:
            async with sessao_clinica(engine_app, A) as sessao:
                await sessao.execute(comando)
        assert "permission denied" in _erro_privilegio(erro)

    assert await _linha_da_outra(engine_dono, tabela) == linha


@pytest.mark.parametrize("tabela", TABELAS, ids=_ids)
async def test_nao_insere_linha_com_clinica_id_da_outra(
    engine_app: AsyncEngine, engine_dono: AsyncEngine, tabela: Table
) -> None:
    # Cópia de uma linha válida da clínica B com chave nova: só a política pode recusá-la.
    linha = await _linha_da_outra(engine_dono, tabela)
    valores = {nome: valor for nome, valor in linha.items() if tabela.c[nome].identity is None}
    if "id" in valores:
        valores["id"] = uuid.uuid4()

    with pytest.raises(ProgrammingError) as erro:
        async with sessao_clinica(engine_app, A) as sessao:
            await sessao.execute(insert(tabela).values(valores))
    assert "violates row-level security policy" in _erro_privilegio(erro)


# --- Tabelas globais (sem clinica_id obrigatório): visibilidade definida em 6.3 -----------


async def test_clinicas_so_a_propria(engine_app: AsyncEngine) -> None:
    async with sessao_clinica(engine_app, A) as sessao:
        assert (await sessao.scalars(select(Clinica.id))).all() == [A]
    async with engine_app.connect() as conexao:
        assert await conexao.scalar(select(func.count()).select_from(Clinica)) == 0


async def test_usuarios_so_os_com_vinculo_na_clinica(
    engine_app: AsyncEngine, engine_dono: AsyncEngine
) -> None:
    # Outros testes criam usuários com vínculo na clínica A: a referência vem do banco
    # (superusuário), e os usuários dos seeds de cada clínica são conferidos à parte.
    async with engine_dono.connect() as conexao:
        com_vinculo_em_a = set(
            await conexao.scalars(
                select(Vinculo.usuario_id).where(Vinculo.clinica_id == A).distinct()
            )
        )
    async with sessao_clinica(engine_app, A) as sessao:
        visiveis = set((await sessao.scalars(select(Usuario.id))).all())
    assert visiveis == com_vinculo_em_a
    assert {
        id_seed("alfa", "usuario", u) for u in ("renata", "lia", "fabio", "mariana")
    } <= visiveis
    assert id_seed("beta", "usuario", "julia") not in visiveis
    async with engine_app.connect() as conexao:
        assert await conexao.scalar(select(func.count()).select_from(Usuario)) == 0


@pytest.mark.parametrize(
    "modelo",
    [CredencialUsuario, SessaoAutenticacao, TokenRedefinicaoSenha, OperadorPlataforma],
    ids=lambda m: m.__tablename__,
)
async def test_tabelas_de_identidade_fechadas_para_a_api(
    engine_app: AsyncEngine, modelo: type[Any]
) -> None:
    with pytest.raises(ProgrammingError) as erro:
        async with sessao_clinica(engine_app, A) as sessao:
            await sessao.execute(select(func.count()).select_from(modelo))
    assert "permission denied" in _erro_privilegio(erro)


async def test_auditoria_so_da_propria_clinica_e_somente_inclusao(
    engine_app: AsyncEngine,
) -> None:
    evento = {"acao": "teste.rls.isolamento", "resultado": "sucesso"}
    async with sessao_clinica(engine_app, A) as sessao:
        await sessao.execute(insert(Auditoria).values(clinica_id=A, **evento))
        clinicas = set((await sessao.scalars(select(Auditoria.clinica_id))).all())
    assert clinicas == {A}

    with pytest.raises(ProgrammingError) as erro:
        async with sessao_clinica(engine_app, A) as sessao:
            await sessao.execute(insert(Auditoria).values(clinica_id=B, **evento))
    assert "violates row-level security policy" in _erro_privilegio(erro)

    with pytest.raises(ProgrammingError) as erro:
        async with sessao_clinica(engine_app, A) as sessao:
            await sessao.execute(update(Auditoria).values(resultado="erro"))
    assert "permission denied" in _erro_privilegio(erro)
