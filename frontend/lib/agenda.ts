import type { NomeIcone } from "@/components/ui/icone";
import type { Agendamento, StatusAgendamento } from "@/lib/api/tipos";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import type { Sessao } from "@/lib/autenticacao/sessao";

/** Rótulo, ícone e cor de cada status: a cor nunca é a única pista (sempre há texto). */
export const STATUS_AGENDAMENTO: Record<
  StatusAgendamento,
  { rotulo: string; icone: NomeIcone; variante: "ok" | "atencao" | "info" | "neutro" }
> = {
  agendado: { rotulo: "Agendado", icone: "relogio", variante: "info" },
  realizado: { rotulo: "Realizado", icone: "check", variante: "ok" },
  falta: { rotulo: "Falta", icone: "falta", variante: "atencao" },
  cancelado: { rotulo: "Cancelado", icone: "x", variante: "neutro" },
};

export const MOTIVO_CONFLITO: Record<"profissional_ocupado" | "sala_ocupada", string> = {
  profissional_ocupado: "o profissional já tem atendimento",
  sala_ocupada: "a sala já está ocupada",
};

/** Gestor e recepção agendam para qualquer profissional e criam séries (docs/07_api.md, 7.11). */
export function gereAgendaDaClinica(perfil: PerfilSessao | null): boolean {
  return perfil === "gestor" || perfil === "recepcao";
}

/** Cadastro do profissional ligado à sessão (só no perfil profissional). */
export function meuProfissionalId(sessao: Sessao): string | null {
  if (sessao.estado !== "autenticado" || sessao.perfil !== "profissional") return null;
  return sessao.usuario.contexto_atual?.profissional_id ?? null;
}

/**
 * Pode remarcar e registrar presença, falta ou cancelamento: gestor e recepção sempre;
 * o profissional só na própria agenda. A API confere de novo (equipe da criança).
 */
export function podeAlterar(
  perfil: PerfilSessao | null,
  agendamento: Agendamento,
  profissionalId: string | null,
): boolean {
  if (agendamento.status !== "agendado") return false;
  if (gereAgendaDaClinica(perfil)) return true;
  return perfil === "profissional" && agendamento.profissional.id === profissionalId;
}
