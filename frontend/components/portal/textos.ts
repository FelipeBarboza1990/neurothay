import type { NomeIcone } from "@/components/ui/icone";
import type { Esquemas } from "@/lib/api/tipos";
import { formatarNumero } from "@/lib/plano";
import { dataNaClinica, diaDaSemana, diaMes, horaNaClinica, NOMES_DIA } from "@/lib/tempo";

export type CriancaPortal = Esquemas["CriancaPortal"];
export type AgendamentoPortal = Esquemas["AgendamentoPortal"];
export type ComunicadoRecebido = Esquemas["ComunicadoRecebido"];
export type Observacao = Esquemas["Observacao"];
export type ObjetivoEvolucao = Esquemas["Evolucao"]["objetivos"][number];

type Variante = "ok" | "atencao" | "info" | "neutro" | "acento" | "erro";

/** Como a família chama a criança: o nome preferido ou o primeiro nome. */
export function nomeCurto(crianca: Pick<CriancaPortal, "nome" | "nome_preferido">): string {
  return crianca.nome_preferido?.trim() || crianca.nome.split(/\s+/)[0] || crianca.nome;
}

export const STATUS_AGENDA: Record<
  AgendamentoPortal["status"],
  { rotulo: string; variante: Variante; icone: NomeIcone }
> = {
  agendado: { rotulo: "Agendada", variante: "info", icone: "relogio" },
  realizado: { rotulo: "Realizada", variante: "ok", icone: "check" },
  falta: { rotulo: "Falta", variante: "atencao", icone: "falta" },
  cancelado: { rotulo: "Cancelada", variante: "neutro", icone: "x" },
};

/** Situação do objetivo em palavras do dia a dia (sem termos técnicos). */
export const SITUACAO_OBJETIVO: Record<
  ObjetivoEvolucao["status"],
  { rotulo: string; variante: Variante; icone: NomeIcone }
> = {
  em_andamento: { rotulo: "Em andamento", variante: "acento", icone: "alvo" },
  alcancado: { rotulo: "Alcançado", variante: "ok", icone: "check" },
  suspenso: { rotulo: "Pausado", variante: "neutro", icone: "relogio" },
  reavaliar: { rotulo: "Em revisão pela equipe", variante: "info", icone: "info" },
};

/** `Quarta, 11/03 · 15:00` de um instante, no horário da clínica. */
export function textoDiaHora(instante: string): string {
  const data = dataNaClinica(instante);
  return `${NOMES_DIA[diaDaSemana(data)]}, ${diaMes(data)} · ${horaNaClinica(instante)}`;
}

/** Como a medida é contada, em linguagem simples. */
export function comoMedir(o: ObjetivoEvolucao): string {
  if (o.tipo_medida === "percentual") return "em porcentagem, de 0 a 100%";
  if (o.tipo_medida === "frequencia") return "número de vezes na sessão";
  return `de ${o.escala_min ?? 0} a ${o.escala_max ?? 4}`;
}

/** Valor de um ponto do gráfico em texto simples: `65%`, `3 de 4`, `2 vezes`. */
export function textoMedida(o: ObjetivoEvolucao, valor: number): string {
  if (o.tipo_medida === "percentual") return `${formatarNumero(valor)}%`;
  if (o.tipo_medida === "escala") return `${formatarNumero(valor)} de ${o.escala_max ?? 4}`;
  return valor === 1 ? "1 vez" : `${formatarNumero(valor)} vezes`;
}
