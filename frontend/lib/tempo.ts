/**
 * Datas e horas no fuso da clínica (America/Sao_Paulo), qualquer que seja o fuso do navegador.
 *
 * Regras: datas sem hora (`AAAA-MM-DD`) são contadas como datas puras (aritmética em UTC, sem
 * fuso); instantes (`DataHora`) são sempre lidos e escritos por `Intl` com `timeZone` explícito.
 * Nada aqui usa `getHours()`/`getDay()` locais, que dependeriam do fuso do computador.
 */
export const FUSO_CLINICA = "America/Sao_Paulo";

const PARTES = new Intl.DateTimeFormat("en-US", {
  timeZone: FUSO_CLINICA,
  hourCycle: "h23",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});

type Partes = { ano: number; mes: number; dia: number; hora: number; minuto: number };

function partes(instante: Date): Partes & { segundo: number } {
  const valor: Record<string, number> = {};
  for (const { type, value } of PARTES.formatToParts(instante)) {
    if (type !== "literal") valor[type] = Number(value);
  }
  return {
    ano: valor.year ?? 0,
    mes: valor.month ?? 0,
    dia: valor.day ?? 0,
    hora: valor.hour ?? 0,
    minuto: valor.minute ?? 0,
    segundo: valor.second ?? 0,
  };
}

const dois = (n: number) => String(n).padStart(2, "0");

/** Data (`AAAA-MM-DD`) de um instante, no fuso da clínica. */
export function dataNaClinica(instante: string | Date): string {
  const p = partes(new Date(instante));
  return `${p.ano}-${dois(p.mes)}-${dois(p.dia)}`;
}

/** Hora `HH:MM` de um instante, no fuso da clínica. */
export function horaNaClinica(instante: string | Date): string {
  const p = partes(new Date(instante));
  return `${dois(p.hora)}:${dois(p.minuto)}`;
}

/** Minutos desde a meia-noite (no fuso da clínica), para posicionar na grade. */
export function minutosNoDia(instante: string | Date): number {
  const p = partes(new Date(instante));
  return p.hora * 60 + p.minuto;
}

/** Deslocamento do fuso da clínica em minutos (ex.: -180) no instante dado. */
function deslocamento(instante: Date): number {
  const p = partes(instante);
  const comoUtc = Date.UTC(p.ano, p.mes - 1, p.dia, p.hora, p.minuto, p.segundo);
  return Math.round((comoUtc - Math.floor(instante.getTime() / 1000) * 1000) / 60000);
}

/**
 * Instante ISO com o deslocamento da clínica (`2026-03-09T09:00:00-03:00`) para a data e a hora
 * locais da clínica. É o formato que a API pede (sem deslocamento, ela responde 422).
 */
export function instanteNaClinica(data: string, hora: string): string {
  const [ano, mes, dia] = data.split("-").map(Number) as [number, number, number];
  const [h, m] = hora.split(":").map(Number) as [number, number];
  const comoUtc = Date.UTC(ano, mes - 1, dia, h, m);
  // Duas passadas resolvem a troca de horário de verão (se o fuso voltar a ter).
  let desl = deslocamento(new Date(comoUtc));
  desl = deslocamento(new Date(comoUtc - desl * 60000));
  const sinal = desl < 0 ? "-" : "+";
  const abs = Math.abs(desl);
  return `${data}T${dois(h)}:${dois(m)}:00${sinal}${dois(Math.floor(abs / 60))}:${dois(abs % 60)}`;
}

function comoData(data: string): Date {
  return new Date(`${data.slice(0, 10)}T00:00:00Z`);
}

/** Soma dias a uma data pura. */
export function somarDias(data: string, dias: number): string {
  const d = comoData(data);
  d.setUTCDate(d.getUTCDate() + dias);
  return d.toISOString().slice(0, 10);
}

/** Dia da semana de uma data pura (0 = domingo, como no contrato). */
export function diaDaSemana(data: string): number {
  return comoData(data).getUTCDay();
}

/** Segunda-feira da semana da data. */
export function inicioDaSemana(data: string): string {
  return somarDias(data, -((diaDaSemana(data) + 6) % 7));
}

/** Primeiro dia do mês da data. */
export function inicioDoMes(data: string): string {
  return `${data.slice(0, 7)}-01`;
}

/** Último dia do mês da data. */
export function fimDoMes(data: string): string {
  const d = comoData(inicioDoMes(data));
  d.setUTCMonth(d.getUTCMonth() + 1, 0);
  return d.toISOString().slice(0, 10);
}

/** Duração em minutos entre dois instantes. */
export function duracaoMinutos(inicio: string, fim: string): number {
  return Math.round((new Date(fim).getTime() - new Date(inicio).getTime()) / 60000);
}

/** `HH:MM` a partir de minutos desde a meia-noite. */
export function textoHora(minutos: number): string {
  return `${dois(Math.floor(minutos / 60))}:${dois(minutos % 60)}`;
}

export const NOMES_DIA = [
  "Domingo",
  "Segunda",
  "Terça",
  "Quarta",
  "Quinta",
  "Sexta",
  "Sábado",
] as const;

export const NOMES_DIA_CURTO = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"] as const;

const DIA_MES = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "UTC",
  day: "2-digit",
  month: "2-digit",
});
const DATA_LONGA = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "UTC",
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
});
const DIA_MES_EXTENSO = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "UTC",
  day: "numeric",
  month: "long",
});

/** `09/03` de uma data pura. */
export function diaMes(data: string): string {
  return DIA_MES.format(comoData(data));
}

/** `segunda-feira, 9 de março de 2026` de uma data pura. */
export function dataPorExtenso(data: string): string {
  return DATA_LONGA.format(comoData(data));
}

/** `Semana de 9 a 13 de março de 2026` (meses diferentes aparecem nos dois lados). */
export function textoSemana(inicio: string, fim: string): string {
  const ano = fim.slice(0, 4);
  const a = DIA_MES_EXTENSO.format(comoData(inicio));
  const b = DIA_MES_EXTENSO.format(comoData(fim));
  if (inicio.slice(0, 4) !== ano) return `Semana de ${a} de ${inicio.slice(0, 4)} a ${b} de ${ano}`;
  return inicio.slice(0, 7) === fim.slice(0, 7)
    ? `Semana de ${a.split(" ")[0]} a ${b} de ${ano}`
    : `Semana de ${a} a ${b} de ${ano}`;
}

/** Soma minutos a um instante e devolve no fuso da clínica, com o deslocamento. */
export function somarMinutos(instante: string, minutos: number): string {
  const fim = new Date(new Date(instante).getTime() + minutos * 60000);
  return instanteNaClinica(dataNaClinica(fim), horaNaClinica(fim));
}
