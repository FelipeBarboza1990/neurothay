"""Cálculo do painel de evolução (função pura, sem banco; testada com dados conhecidos).

Regras (``docs/07_api.md``, decisões da etapa 6):

* **Por objetivo:** um ponto por sessão finalizada com medida no período (data local da
  sessão), agrupado por ``objetivo_base_id`` (a linha atravessa as versões do plano). Os dados
  do objetivo (descrição, área, medida, status) são os da versão publicada mais recente.
* **Médias:** média aritmética simples dos pontos do período, com 2 casas; ``delta`` = média do
  período - média do período de comparação (nulo se faltar uma das duas).
* **Por habilidade:** cada medida é normalizada de 0 a 100 (escala: posição entre o mínimo e o
  máximo; percentual: o próprio valor; frequência: valor / meta, limitado a 100, e fora do
  cálculo quando o objetivo não tem meta); o ponto da sessão é a média das medidas
  normalizadas dos objetivos ligados à habilidade.
* **Contagem de objetivos:** status dos objetivos do plano vigente.
* Nenhuma interpretação em texto: só números (o sistema não diagnostica nem prescreve).
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

STATUS_OBJETIVO = ("em_andamento", "alcancado", "suspenso", "reavaliar")


@dataclass(frozen=True)
class VersaoObjetivo:
    id: uuid.UUID
    objetivo_base_id: uuid.UUID
    plano_versao: int
    plano_vigente: bool
    area_id: uuid.UUID
    area: str
    descricao: str
    tipo_medida: str
    escala_min: int | None
    escala_max: int | None
    meta_valor: float | None
    status: str
    ordem: int
    habilidades: tuple[tuple[uuid.UUID, str], ...] = ()


@dataclass(frozen=True)
class Medida:
    objetivo_id: uuid.UUID  # a versão do objetivo medida na sessão
    sessao_id: uuid.UUID
    data: date
    valor: float


@dataclass(frozen=True)
class Frequencia:
    realizadas: int = 0
    faltas: int = 0
    canceladas: int = 0
    agendadas: int = 0

    def resumo(self) -> dict[str, Any]:
        presencas = self.realizadas + self.faltas
        return {
            "previstas": self.realizadas + self.faltas + self.agendadas,
            "realizadas": self.realizadas,
            "faltas": self.faltas,
            "canceladas": self.canceladas,
            "taxa_presenca": (
                None if presencas == 0 else round(self.realizadas * 100 / presencas, 1)
            ),
        }


def media(valores: Sequence[float]) -> float | None:
    return None if not valores else round(sum(valores) / len(valores), 2)


def diferenca(atual: float | None, anterior: float | None) -> float | None:
    return None if atual is None or anterior is None else round(atual - anterior, 2)


def normalizar(versao: VersaoObjetivo, valor: float) -> float | None:
    """Valor de 0 a 100 para comparar objetivos de medidas diferentes (ou None)."""
    if versao.tipo_medida == "escala":
        assert versao.escala_min is not None  # noqa: S101 - CHECK do banco
        assert versao.escala_max is not None  # noqa: S101
        return (valor - versao.escala_min) * 100 / (versao.escala_max - versao.escala_min)
    if versao.tipo_medida == "percentual":
        return valor
    if not versao.meta_valor:
        return None
    return min(100.0, valor * 100 / versao.meta_valor)


def _ordenadas(medidas: Iterable[Medida]) -> list[Medida]:
    return sorted(medidas, key=lambda m: (m.data, str(m.sessao_id), str(m.objetivo_id)))


def calcular(
    versoes: Sequence[VersaoObjetivo],
    periodo: Sequence[Medida],
    comparacao: Sequence[Medida] | None,
    frequencia: Frequencia,
    area_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Objetivos, habilidades, frequência e contagem (sem o bloco ``periodo``)."""
    por_id = {v.id: v for v in versoes}
    # Versão de referência de cada objetivo-base: a do plano mais recente.
    referencia: dict[uuid.UUID, VersaoObjetivo] = {}
    for v in sorted(versoes, key=lambda v: v.plano_versao):
        referencia[v.objetivo_base_id] = v
    medidas_periodo = [m for m in _ordenadas(periodo) if m.objetivo_id in por_id]
    medidas_comparacao = [m for m in _ordenadas(comparacao or ()) if m.objetivo_id in por_id]

    def base(m: Medida) -> uuid.UUID:
        return por_id[m.objetivo_id].objetivo_base_id

    com_dados = {base(m) for m in [*medidas_periodo, *medidas_comparacao]}
    incluidas = [
        r
        for b, r in referencia.items()
        if (r.plano_vigente or b in com_dados) and (area_id is None or r.area_id == area_id)
    ]
    incluidas.sort(
        key=lambda r: (not r.plano_vigente, r.ordem, r.descricao, str(r.objetivo_base_id))
    )
    bases = {r.objetivo_base_id for r in incluidas}

    objetivos = []
    for r in incluidas:
        serie: list[dict[str, Any]] = [
            {"data": m.data, "valor": m.valor, "sessao_id": m.sessao_id}
            for m in medidas_periodo
            if base(m) == r.objetivo_base_id
        ]
        media_periodo = media([p["valor"] for p in serie])
        media_comparacao = (
            None
            if comparacao is None
            else media([m.valor for m in medidas_comparacao if base(m) == r.objetivo_base_id])
        )
        objetivos.append(
            {
                "objetivo_base_id": r.objetivo_base_id,
                "objetivo_id": r.id,
                "descricao": r.descricao,
                "area_id": r.area_id,
                "area": r.area,
                "tipo_medida": r.tipo_medida,
                "escala_min": r.escala_min,
                "escala_max": r.escala_max,
                "meta_valor": r.meta_valor,
                "status": r.status,
                "serie": serie,
                "media_periodo": media_periodo,
                "media_comparacao": media_comparacao,
                "delta": diferenca(media_periodo, media_comparacao),
            }
        )

    # Habilidades ligadas aos objetivos incluídos (pela versão de referência).
    nomes: dict[uuid.UUID, str] = {}
    bases_da_habilidade: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for r in incluidas:
        for habilidade_id, nome in r.habilidades:
            nomes[habilidade_id] = nome
            bases_da_habilidade[habilidade_id].add(r.objetivo_base_id)

    def pontos_normalizados(
        medidas: Sequence[Medida], habilidade_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        por_sessao: dict[uuid.UUID, tuple[date, list[float]]] = {}
        for m in medidas:
            if base(m) not in bases_da_habilidade[habilidade_id]:
                continue
            normalizado = normalizar(por_id[m.objetivo_id], m.valor)
            if normalizado is None:
                continue
            por_sessao.setdefault(m.sessao_id, (m.data, []))[1].append(normalizado)
        pontos = [
            {"data": dia, "valor": media(valores), "sessao_id": sessao_id}
            for sessao_id, (dia, valores) in por_sessao.items()
        ]
        return sorted(pontos, key=lambda p: (p["data"], str(p["sessao_id"])))

    habilidades = []
    for habilidade_id in sorted(nomes, key=lambda h: (nomes[h], str(h))):
        serie_h = pontos_normalizados(medidas_periodo, habilidade_id)
        media_periodo = media([p["valor"] for p in serie_h])
        media_comparacao = (
            None
            if comparacao is None
            else media([p["valor"] for p in pontos_normalizados(medidas_comparacao, habilidade_id)])
        )
        habilidades.append(
            {
                "habilidade_id": habilidade_id,
                "nome": nomes[habilidade_id],
                "serie": serie_h,
                "media_periodo": media_periodo,
                "media_comparacao": media_comparacao,
                "delta": diferenca(media_periodo, media_comparacao),
            }
        )

    contagem = dict.fromkeys(STATUS_OBJETIVO, 0)
    for r in incluidas:
        if r.plano_vigente and r.objetivo_base_id in bases:
            contagem[r.status] += 1

    return {
        "objetivos": objetivos,
        "habilidades": habilidades,
        "frequencia": frequencia.resumo(),
        "contagem_objetivos": contagem,
    }
