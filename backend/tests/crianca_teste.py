"""Criança nova na Clínica Alfa dos seeds, com equipe, para testes de plano e sessões que
mudam estado (o plano e as sessões dos seeds ficam intactos para os outros testes)."""

import random
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from neurothay.seeds.carga import id_seed
from tests.acesso import A, hoje_na_clinica
from tests.clinica_teste import inserir

ANA = id_seed("alfa", "profissional", "ana")
BRUNO = id_seed("alfa", "profissional", "bruno")
CARLA = id_seed("alfa", "profissional", "carla")
AREA_COMUNICACAO = id_seed("alfa", "area", "comunicacao")
AREA_AUTONOMIA = id_seed("alfa", "area", "autonomia")
HAB_PEDIR = id_seed("alfa", "habilidade", "pedir")
HAB_VESTIR = id_seed("alfa", "habilidade", "vestir")


async def nova_crianca(engine_dono: AsyncEngine, *equipe: uuid.UUID) -> uuid.UUID:
    crianca = await inserir(
        engine_dono,
        "criancas",
        clinica_id=A,
        nome=f"Criança Teste {uuid.uuid4().hex[:6]}",
        data_nascimento=date(2020, 1, 1),
    )
    for profissional in equipe:
        await inserir(
            engine_dono,
            "equipe_crianca",
            clinica_id=A,
            crianca_id=crianca,
            profissional_id=profissional,
            inicio=hoje_na_clinica() - timedelta(days=400),
        )
    return crianca


async def novo_agendamento(
    engine_dono: AsyncEngine,
    crianca: uuid.UUID,
    profissional: uuid.UUID,
    inicio: datetime,
    status: str = "agendado",
) -> uuid.UUID:
    """Atendimento direto no banco (sem sala: não disputa a agenda dos seeds)."""
    falta = status == "falta"
    return await inserir(
        engine_dono,
        "agendamentos",
        clinica_id=A,
        crianca_id=crianca,
        profissional_id=profissional,
        inicio=inicio,
        fim=inicio + timedelta(minutes=45),
        status=status,
        falta_justificada=False if falta else None,
        justificativa="Teste" if status == "cancelado" else None,
    )


_sorteio = random.Random()  # noqa: S311 - só espalha horários entre os testes


def passado_livre() -> datetime:
    """Horário passado sem nenhum atendimento dos seeds (2010 a 2019, faixas de 15 minutos)."""
    return datetime(2010, 1, 1, tzinfo=UTC) + timedelta(minutes=15 * _sorteio.randrange(350_000))
