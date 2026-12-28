"""``sessao_clinica``: contexto de RLS local à transação, COMMIT e ROLLBACK."""

import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from neurothay.modulos.clinica.modelos import Sala
from neurothay.nucleo.banco import sessao_clinica
from neurothay.seeds.carga import id_seed
from tests.banco import Bancos

pytestmark = [pytest.mark.anyio, pytest.mark.integracao]

A = id_seed("alfa", "clinica")
CONTEXTO = text(
    "SELECT current_setting('app.clinica_id', true), current_setting('app.usuario_id', true),"
    " current_setting('app.request_id', true), current_setting('search_path')"
)


async def test_define_o_contexto_so_dentro_da_transacao(bancos: Bancos) -> None:
    # Uma única conexão no pool: a transação seguinte reaproveita a mesma sessão do PostgreSQL.
    engine = create_async_engine(bancos.app, pool_size=1, max_overflow=0)
    usuario, requisicao = uuid.uuid4(), uuid.uuid4()
    try:
        async with sessao_clinica(engine, A, usuario_id=usuario, request_id=requisicao) as sessao:
            dentro = (await sessao.execute(CONTEXTO)).one()
            pid = await sessao.scalar(text("SELECT pg_backend_pid()"))
        async with engine.connect() as conexao:
            depois = (await conexao.execute(CONTEXTO)).one()
            assert await conexao.scalar(text("SELECT pg_backend_pid()")) == pid
    finally:
        await engine.dispose()

    assert tuple(dentro) == (str(A), str(usuario), str(requisicao), "neurothay, procrastinate")
    assert depois[:3] == ("", "", "")


async def test_papel_da_api_nao_ignora_rls(engine_app: AsyncEngine) -> None:
    async with sessao_clinica(engine_app, A) as sessao:
        papel = (
            await sessao.execute(
                text(
                    "SELECT r.rolsuper, r.rolbypassrls, pg_has_role('neurothay_app', 'member')"
                    " FROM pg_roles r WHERE r.rolname = current_user"
                )
            )
        ).one()
    assert tuple(papel) == (False, False, True)


async def test_sem_usuario_as_funcoes_de_contexto_devolvem_nulo(engine_app: AsyncEngine) -> None:
    async with sessao_clinica(engine_app, A) as sessao:
        valores = (
            await sessao.execute(
                text("SELECT app_clinica_id(), app_usuario_id(), app_request_id()")
            )
        ).one()
    assert tuple(valores) == (A, None, None)


async def test_confirma_ao_sair_e_desfaz_em_erro(engine_app: AsyncEngine) -> None:
    confirmada, desfeita = uuid.uuid4(), uuid.uuid4()

    async with sessao_clinica(engine_app, A) as sessao:
        sessao.add(Sala(id=confirmada, clinica_id=A, nome=f"Sala teste {confirmada}"))

    async def gravar_e_falhar() -> None:
        async with sessao_clinica(engine_app, A) as sessao:
            sessao.add(Sala(id=desfeita, clinica_id=A, nome=f"Sala teste {desfeita}"))
            await sessao.flush()  # a linha chega ao banco antes do erro
            raise RuntimeError("falha simulada")

    with pytest.raises(RuntimeError, match="falha simulada"):
        await gravar_e_falhar()

    async with sessao_clinica(engine_app, A) as sessao:
        gravadas = await sessao.scalar(
            select(func.count()).where(Sala.id.in_([confirmada, desfeita]))
        )
    assert gravadas == 1
