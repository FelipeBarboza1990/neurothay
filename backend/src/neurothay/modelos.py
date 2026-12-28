"""Todos os modelos do NeuroThay em um só ``MetaData``.

Importar este módulo registra as 46 tabelas de ``docs/banco/schema.sql`` em ``Base.metadata``.
Quem precisa do esquema inteiro (Alembic, testes de RLS, seeds) importa daqui; o código de
cada módulo de domínio importa só os próprios modelos.
"""

from sqlalchemy import Table

from neurothay.modulos.agenda import modelos as agenda
from neurothay.modulos.auditoria import modelos as auditoria
from neurothay.modulos.clinica import modelos as clinica
from neurothay.modulos.ia import modelos as ia
from neurothay.modulos.identidade import modelos as identidade
from neurothay.modulos.pessoas import modelos as pessoas
from neurothay.modulos.plano import modelos as plano
from neurothay.modulos.portal import modelos as portal
from neurothay.modulos.relatorios import modelos as relatorios
from neurothay.modulos.sessoes import modelos as sessoes
from neurothay.nucleo.modelos import Base

__all__ = [
    "Base",
    "agenda",
    "auditoria",
    "clinica",
    "ia",
    "identidade",
    "pessoas",
    "plano",
    "portal",
    "relatorios",
    "sessoes",
    "tabelas_de_clinica",
]


def tabelas_de_clinica() -> list[Table]:
    """Tabelas com ``clinica_id`` obrigatório: as 39 com a política ``isolamento_clinica``."""
    return [
        t
        for t in Base.metadata.sorted_tables
        if "clinica_id" in t.c and not t.c.clinica_id.nullable
    ]
