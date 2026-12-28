import type { Parentesco } from "@/lib/api/tipos";

const FUSO = "America/Sao_Paulo";

const DATA = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeZone: "UTC" });
const DATA_HORA = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: FUSO,
});

/** Data do contrato (`AAAA-MM-DD`, sem fuso) em `dd/mm/aaaa`. */
export function formatarData(data: string | null | undefined): string {
  if (!data) return "—";
  return DATA.format(new Date(`${data.slice(0, 10)}T00:00:00Z`));
}

/** Data e hora (`DataHora` com fuso) no horário de Brasília. */
export function formatarDataHora(dataHora: string | null | undefined): string {
  if (!dataHora) return "—";
  return DATA_HORA.format(new Date(dataHora));
}

/** Hoje no fuso da clínica, em `AAAA-MM-DD` (valor padrão de campos de data). */
export function hojeIso(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: FUSO }).format(new Date());
}

export function textoIdade(anos: number): string {
  return anos === 1 ? "1 ano" : `${anos} anos`;
}

/** Iniciais do avatar: primeira letra do primeiro e do último nome. */
export function iniciais(nome: string): string {
  const partes = nome.trim().split(/\s+/).filter(Boolean);
  const primeira = partes[0]?.[0] ?? "";
  const ultima = partes.length > 1 ? (partes.at(-1)?.[0] ?? "") : "";
  return `${primeira}${ultima}`.toUpperCase();
}

export const NOME_PARENTESCO: Record<Parentesco, string> = {
  mae: "mãe",
  pai: "pai",
  avo: "avó/avô",
  irmao: "irmã/irmão",
  tio: "tia/tio",
  tutor_legal: "tutor legal",
  guardiao: "guardião",
  outro: "outro",
};

export const NOME_SEXO: Record<string, string> = {
  feminino: "Feminino",
  masculino: "Masculino",
  intersexo: "Intersexo",
  nao_informado: "Não informado",
};

export const NOME_FINALIDADE: Record<string, string> = {
  atendimento_e_prontuario: "Atendimento e prontuário",
  portal_responsaveis: "Portal dos responsáveis",
  ia_apoio_profissional: "IA de apoio ao profissional",
};

export const NOME_PROFISSAO: Record<string, string> = {
  psicologia: "Psicologia",
  fonoaudiologia: "Fonoaudiologia",
  terapia_ocupacional: "Terapia ocupacional",
  fisioterapia: "Fisioterapia",
  psicopedagogia: "Psicopedagogia",
  analise_do_comportamento: "Análise do comportamento",
  outra: "Outra",
};
