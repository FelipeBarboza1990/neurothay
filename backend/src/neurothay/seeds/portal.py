"""Dados fictícios do portal dos responsáveis (etapa 7), nas duas clínicas.

Idempotente (``ON CONFLICT DO NOTHING`` pelos ids determinísticos): completa bancos carregados
por versões anteriores sem mexer no que já existe. Na primeira criança de cada clínica:

* uma atividade para casa publicada há 3 dias (além da de dezembro) e uma em rascunho, que
  não aparece no portal;
* um comunicado só para a família da criança (``criancas_selecionadas``), publicado há 2 dias
  pelo primeiro profissional e ainda não lido pelo representante legal;
* objetivos visíveis aos responsáveis já vêm do plano (``pedir`` e ``interagir``).
"""

import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.modulos.portal.modelos import (
    AtividadeCasa,
    Comunicado,
    ComunicadoCrianca,
    ComunicadoDestinatario,
)
from neurothay.seeds.carga import FUSO_CLINICAS, ClinicaSeed, id_seed


def _instante(dia: date, hora: int) -> datetime:
    return datetime.combine(dia, time(hora), tzinfo=ZoneInfo(FUSO_CLINICAS))


async def carregar_portal(sessao: AsyncSession, c: ClinicaSeed, hoje: date) -> None:
    def i(*partes: str) -> uuid.UUID:
        return id_seed(c.chave, *partes)

    cid = id_seed(c.chave, "clinica")
    crianca = id_seed(c.chave, "crianca", c.criancas[0].chave)
    legal = id_seed(c.chave, "responsavel", c.responsaveis[0][0].chave)
    primeiro, segundo = c.profissionais[0], c.profissionais[1]
    comunicado = i("comunicado", "familia")
    await sessao.execute(
        insert(AtividadeCasa)
        .values(
            [
                {
                    "id": i("atividade_casa", "vez"),
                    "clinica_id": cid,
                    "crianca_id": crianca,
                    "profissional_id": id_seed(c.chave, "profissional", primeiro.chave),
                    "objetivo_id": i("objetivo", "v2", "pedir"),
                    "titulo": "Jogo de vez com a família",
                    "instrucoes": (
                        "Escolham um jogo curto (dominó de figuras ou blocos). Diga 'minha vez' "
                        "e 'sua vez' apontando para quem joga; elogie quando ele esperar."
                    ),
                    "frequencia_sugerida": "3 vezes por semana, 10 minutos",
                    "status": "publicada",
                    "publicada_em": _instante(hoje - timedelta(days=3), 18),
                },
                {
                    "id": i("atividade_casa", "rotina-banho"),
                    "clinica_id": cid,
                    "crianca_id": crianca,
                    "profissional_id": id_seed(c.chave, "profissional", segundo.chave),
                    "objetivo_id": None,
                    "titulo": "Rotina visual do banho",
                    "instrucoes": "Rascunho: sequência de 5 figuras para o banho.",
                    "frequencia_sugerida": None,
                    "status": "rascunho",
                    "publicada_em": None,
                },
            ]
        )
        .on_conflict_do_nothing()
    )
    await sessao.execute(
        insert(Comunicado)
        .values(
            id=comunicado,
            clinica_id=cid,
            autor_usuario_id=id_seed(c.chave, "usuario", primeiro.chave),
            titulo="Oficina para famílias: comunicação no dia a dia",
            corpo=(
                "Convidamos a família para uma conversa de 40 minutos, depois da sessão de "
                "quinta-feira, sobre como usar os cartões de ajuda e pausa em casa (convite "
                "fictício)."
            ),
            alcance="criancas_selecionadas",
            publicado_em=_instante(hoje - timedelta(days=2), 10),
        )
        .on_conflict_do_nothing()
    )
    await sessao.execute(
        insert(ComunicadoCrianca)
        .values(
            id=i("comunicado_crianca", "familia"),
            clinica_id=cid,
            comunicado_id=comunicado,
            crianca_id=crianca,
        )
        .on_conflict_do_nothing()
    )
    await sessao.execute(
        insert(ComunicadoDestinatario)
        .values(
            id=i("destinatario", "familia"),
            clinica_id=cid,
            comunicado_id=comunicado,
            responsavel_id=legal,
            crianca_id=crianca,
        )
        .on_conflict_do_nothing()
    )
