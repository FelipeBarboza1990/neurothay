import type { NomeIcone } from "@/components/ui/icone";
import type {
  Horizonte,
  Objetivo,
  PlanoResumo,
  Sessao,
  StatusObjetivo,
  TipoMedida,
} from "@/lib/api/tipos";

type Variante = "ok" | "atencao" | "info" | "neutro" | "acento" | "erro";

export const NOME_HORIZONTE: Record<Horizonte, string> = {
  curto: "Curto prazo",
  medio: "Médio prazo",
  longo: "Longo prazo",
};

export const NOME_TIPO_MEDIDA: Record<TipoMedida, string> = {
  escala: "Escala",
  percentual: "Percentual",
  frequencia: "Frequência (contagem)",
};

export const STATUS_OBJETIVO: Record<
  StatusObjetivo,
  { rotulo: string; variante: Variante; icone: NomeIcone }
> = {
  em_andamento: { rotulo: "Em andamento", variante: "acento", icone: "alvo" },
  alcancado: { rotulo: "Alcançado", variante: "ok", icone: "check" },
  suspenso: { rotulo: "Suspenso", variante: "neutro", icone: "relogio" },
  reavaliar: { rotulo: "Reavaliar", variante: "atencao", icone: "alerta" },
};

export const STATUS_PLANO: Record<PlanoResumo["status"], { rotulo: string; variante: Variante }> = {
  rascunho: { rotulo: "Rascunho", variante: "info" },
  vigente: { rotulo: "Vigente", variante: "ok" },
  substituido: { rotulo: "Substituído", variante: "neutro" },
  encerrado: { rotulo: "Encerrado", variante: "neutro" },
};

export const STATUS_SESSAO: Record<
  Sessao["status"],
  { rotulo: string; variante: Variante; icone: NomeIcone }
> = {
  rascunho: { rotulo: "Rascunho", variante: "info", icone: "relogio" },
  finalizada: { rotulo: "Finalizada", variante: "ok", icone: "check" },
  invalidada: { rotulo: "Invalidada", variante: "erro", icone: "x" },
};

/** Configuração de medida de um objetivo (do plano ou da evolução). */
export type ConfigMedida = {
  tipo_medida: TipoMedida;
  escala_min?: number | null;
  escala_max?: number | null;
  escala_rotulos?: Record<string, string> | null;
};

const NUMERO = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });

export function formatarNumero(valor: number): string {
  return NUMERO.format(valor);
}

/** Valor de uma medida em texto: `65%`, `nível 3`, `4 vezes`. */
export function textoValor(tipo: TipoMedida, valor: number): string {
  if (tipo === "percentual") return `${NUMERO.format(valor)}%`;
  if (tipo === "escala") return `nível ${NUMERO.format(valor)}`;
  return valor === 1 ? "1 vez" : `${NUMERO.format(valor)} vezes`;
}

/** Variação entre períodos: `+12 p.p.`, `−0,5 nível`, `+2 vezes`, `sem variação`. */
export function textoVariacao(tipo: TipoMedida | "normalizado", delta: number): string {
  if (delta === 0) return "sem variação";
  const sinal = delta > 0 ? "+" : "−";
  const abs = Math.abs(delta);
  const unidade =
    tipo === "percentual" || tipo === "normalizado"
      ? " p.p."
      : tipo === "escala"
        ? abs < 2
          ? " nível"
          : " níveis"
        : abs < 2
          ? " vez"
          : " vezes";
  return `${sinal}${NUMERO.format(abs)}${unidade}`;
}

/** Descrição da medida: `Escala de 0 (não realiza) a 4 (independente)`. */
export function descricaoMedida(config: ConfigMedida): string {
  if (config.tipo_medida === "percentual") return "Percentual (0 a 100%)";
  if (config.tipo_medida === "frequencia") return "Frequência (número de vezes na sessão)";
  const min = config.escala_min ?? 0;
  const max = config.escala_max ?? 4;
  const rotulo = (n: number) => {
    const texto = config.escala_rotulos?.[String(n)];
    return texto ? ` (${texto})` : "";
  };
  return `Escala de ${min}${rotulo(min)} a ${max}${rotulo(max)}`;
}

/** Limites do eixo do gráfico conforme o tipo de medida. */
export function limitesMedida(config: ConfigMedida, valores: readonly number[]): [number, number] {
  if (config.tipo_medida === "percentual") return [0, 100];
  if (config.tipo_medida === "escala") return [config.escala_min ?? 0, config.escala_max ?? 4];
  return [0, Math.max(1, ...valores)];
}

/**
 * Valida o valor digitado para uma medida (espelha as regras da API): percentual de 0 a 100,
 * escala inteira entre o mínimo e o máximo do objetivo, frequência inteira a partir de 0.
 */
export function validarMedida(config: ConfigMedida, texto: string): string | undefined {
  if (texto.trim() === "") return "Registre a medida deste objetivo ou desmarque-o.";
  const valor = Number(texto.replace(",", "."));
  if (!Number.isFinite(valor)) return "Use apenas números.";
  if (config.tipo_medida === "percentual") {
    return valor < 0 || valor > 100 ? "Use um percentual de 0 a 100." : undefined;
  }
  if (!Number.isInteger(valor)) return "Use um número inteiro.";
  if (config.tipo_medida === "escala") {
    const min = config.escala_min ?? 0;
    const max = config.escala_max ?? 4;
    return valor < min || valor > max ? `Escolha um nível de ${min} a ${max}.` : undefined;
  }
  return valor < 0 ? "A contagem não pode ser negativa." : undefined;
}

/** Objetivos que aceitam medida numa sessão (regra da API: vigente, em andamento ou a reavaliar). */
export function aceitaMedida(objetivo: Pick<Objetivo, "status">): boolean {
  return objetivo.status === "em_andamento" || objetivo.status === "reavaliar";
}

/** Plano mais recente com o status pedido (a lista vem do contrato sem ordem garantida). */
export function planoCom(
  planos: readonly PlanoResumo[],
  status: PlanoResumo["status"],
): PlanoResumo | undefined {
  return planos.filter((p) => p.status === status).sort((a, b) => b.versao - a.versao)[0];
}
