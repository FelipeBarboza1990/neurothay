import type {
  Area,
  Evolucao,
  Habilidade,
  Objetivo,
  Observacao,
  Plano,
  PlanoResumo,
  Sessao,
} from "@/lib/api/tipos";
import { ANA, BRUNO, LUCAS } from "@/tests/dados-agenda";

/** Plano, sessões e evolução fictícios do Lucas (como os seeds de demonstração). */
export const COMUNICACAO = "ar000000-0000-4000-8000-000000000001";
export const AUTONOMIA = "ar000000-0000-4000-8000-000000000002";

export const AREAS: Area[] = [
  { id: COMUNICACAO, nome: "Comunicação", ativa: true },
  { id: AUTONOMIA, nome: "Autonomia", ativa: true },
];

export const HABILIDADES: Habilidade[] = [
  {
    id: "hb000000-0000-4000-8000-000000000001",
    area_id: COMUNICACAO,
    nome: "Pedir ajuda",
    descricao: null,
    ativa: true,
  },
  {
    id: "hb000000-0000-4000-8000-000000000002",
    area_id: AUTONOMIA,
    nome: "Vestir-se",
    descricao: null,
    ativa: true,
  },
];

export function objetivo(dados: Partial<Objetivo> & { id: string }): Objetivo {
  return {
    objetivo_base_id: `base-${dados.id}`,
    area_id: COMUNICACAO,
    horizonte: "curto",
    descricao: "Pedir ajuda ou pausa com cartão ou fala",
    criterio_alcance: "80% em 3 sessões seguidas",
    tipo_medida: "percentual",
    escala_min: null,
    escala_max: null,
    escala_rotulos: null,
    meta_valor: 80,
    profissional_responsavel_id: ANA,
    habilidade_ids: ["hb000000-0000-4000-8000-000000000001"],
    visivel_responsaveis: false,
    ordem: 1,
    status: "em_andamento",
    alcancado_em: null,
    estrategias: [],
    ...dados,
  } as Objetivo;
}

export const OBJ_PCT = objetivo({ id: "ob-pct" });
export const OBJ_ESCALA = objetivo({
  id: "ob-esc",
  area_id: AUTONOMIA,
  descricao: "Vestir camiseta com apoio mínimo",
  criterio_alcance: "Nível 3 em 4 sessões seguidas",
  tipo_medida: "escala",
  escala_min: 0,
  escala_max: 4,
  escala_rotulos: { "0": "ajuda total", "4": "independente" },
  meta_valor: 3,
  profissional_responsavel_id: BRUNO,
  habilidade_ids: ["hb000000-0000-4000-8000-000000000002"],
});
export const OBJ_FREQ = objetivo({
  id: "ob-freq",
  descricao: "Iniciar interação com um colega",
  criterio_alcance: "3 vezes por sessão em 4 sessões",
  tipo_medida: "frequencia",
  meta_valor: 3,
  habilidade_ids: [],
});
export const OBJ_ALCANCADO = objetivo({
  id: "ob-ok",
  descricao: "Nomear 20 figuras do cotidiano",
  status: "alcancado",
  alcancado_em: "2026-02-12",
});

const resumo = (dados: Partial<PlanoResumo> & { id: string; versao: number }): PlanoResumo =>
  ({
    status: "vigente",
    vigente_desde: "2026-01-05",
    vigente_ate: null,
    data_proxima_revisao: "2026-04-05",
    revisao_vencida: false,
    revisado_por: "Ana Souza",
    revisado_em: "2026-01-05T12:00:00Z",
    plano_anterior_id: null,
    ...dados,
  }) as PlanoResumo;

export const RESUMO_ANTIGO = resumo({
  id: "pl-1",
  versao: 1,
  status: "substituido",
  vigente_desde: "2025-07-01",
  vigente_ate: "2026-01-04",
});
export const RESUMO_VIGENTE = resumo({ id: "pl-2", versao: 2 });
export const RESUMO_RASCUNHO = resumo({
  id: "pl-3",
  versao: 3,
  status: "rascunho",
  vigente_desde: null,
  data_proxima_revisao: null,
  revisado_por: null,
  revisado_em: null,
});

function plano(base: PlanoResumo, objetivos: Objetivo[]): Plano {
  return {
    ...base,
    crianca_id: LUCAS,
    objetivos,
    estrategias_gerais: [
      {
        id: "it-est",
        tipo: "estrategia",
        descricao: "Rotina visual no início da sessão",
        objetivo_id: null,
        contexto: null,
        profissao: null,
        profissional_id: null,
        sessoes_por_semana: null,
        duracao_minutos: null,
      },
    ],
    adaptacoes: [],
    frequencias: [
      {
        id: "it-freq",
        tipo: "frequencia",
        descricao: null,
        objetivo_id: null,
        contexto: null,
        profissao: "fonoaudiologia",
        profissional_id: ANA,
        sessoes_por_semana: 2,
        duracao_minutos: 50,
      },
    ],
  } as Plano;
}

export const PLANO_VIGENTE = plano(RESUMO_VIGENTE, [OBJ_PCT, OBJ_ESCALA, OBJ_FREQ, OBJ_ALCANCADO]);
export const PLANO_RASCUNHO = plano(RESUMO_RASCUNHO, [
  { ...OBJ_PCT, id: "ob-pct-3" },
  { ...OBJ_ESCALA, id: "ob-esc-3" },
]);

export function sessao(dados: Partial<Sessao> & { id: string }): Sessao {
  return {
    agendamento_id: "p1",
    crianca_id: LUCAS,
    profissional_id: ANA,
    profissional_nome: "Ana Souza",
    profissao: "fonoaudiologia",
    realizada_em: "2026-03-09T16:00:00-03:00",
    atividades: ["Jogo de turnos"],
    medidas: [
      {
        objetivo_id: OBJ_PCT.id,
        valor: 60,
        objetivo_descricao: OBJ_PCT.descricao,
        tipo_medida: "percentual",
      },
    ],
    observacoes: "Usou o cartão “pausa” sozinho duas vezes.",
    status: "finalizada",
    finalizada_em: "2026-03-09T19:55:00Z",
    motivo_invalidacao: null,
    ...dados,
  } as Sessao;
}

export const EVOLUCAO: Evolucao = {
  periodo: { de: "2025-09-09", ate: "2026-03-10" },
  comparacao: null,
  objetivos: [
    {
      objetivo_base_id: "base-ob-pct",
      objetivo_id: "ob-pct",
      area_id: COMUNICACAO,
      descricao: OBJ_PCT.descricao,
      area: "Comunicação",
      tipo_medida: "percentual",
      escala_min: null,
      escala_max: null,
      meta_valor: 80,
      status: "em_andamento",
      serie: [
        { data: "2026-03-03", valor: 55, sessao_id: "s1" },
        { data: "2026-03-05", valor: 60, sessao_id: "s2" },
      ],
      media_periodo: 57.5,
      media_comparacao: null,
      delta: null,
    },
    {
      objetivo_base_id: "base-ob-esc",
      objetivo_id: "ob-esc",
      area_id: AUTONOMIA,
      descricao: OBJ_ESCALA.descricao,
      area: "Autonomia",
      tipo_medida: "escala",
      escala_min: 0,
      escala_max: 4,
      meta_valor: 3,
      status: "em_andamento",
      serie: [{ data: "2026-03-06", valor: 2, sessao_id: "s3" }],
      media_periodo: 2,
      media_comparacao: null,
      delta: null,
    },
    {
      objetivo_base_id: "base-ob-ok",
      objetivo_id: "ob-ok",
      area_id: COMUNICACAO,
      descricao: OBJ_ALCANCADO.descricao,
      area: "Comunicação",
      tipo_medida: "percentual",
      escala_min: null,
      escala_max: null,
      meta_valor: 80,
      status: "alcancado",
      serie: [],
      media_periodo: null,
      media_comparacao: null,
      delta: null,
    },
  ],
  habilidades: [
    {
      habilidade_id: "hb000000-0000-4000-8000-000000000001",
      nome: "Pedir ajuda",
      serie: [
        { data: "2026-03-03", valor: 55 },
        { data: "2026-03-05", valor: 60 },
      ],
      media_periodo: 57.5,
      media_comparacao: null,
      delta: null,
    },
  ],
  frequencia: { previstas: 12, realizadas: 9, faltas: 1, canceladas: 2, taxa_presenca: 90 },
  contagem_objetivos: { em_andamento: 3, alcancado: 1, suspenso: 0, reavaliar: 0 },
} as Evolucao;

export const OBSERVACAO_ANA: Observacao = {
  id: "obs-1",
  crianca_id: LUCAS,
  autor: {
    nome: "Ana Souza",
    tipo: "profissional",
    profissao: "fonoaudiologia",
    profissional_id: ANA,
  },
  texto: "Pediu pausa com o cartão sem dica.",
  data_referencia: "2026-03-05",
  criado_em: "2026-03-05T15:00:00Z",
  invalidada_em: null,
} as Observacao;

export const OBSERVACAO_BRUNO: Observacao = {
  ...OBSERVACAO_ANA,
  id: "obs-2",
  autor: {
    nome: "Bruno Lima",
    tipo: "profissional",
    profissao: "terapia_ocupacional",
    profissional_id: BRUNO,
  },
  texto: "Vestiu a camiseta com dica verbal.",
} as Observacao;
