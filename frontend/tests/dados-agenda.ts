import type { Agendamento, Profissional, Sala, UsuarioAtual } from "@/lib/api/tipos";
import { usuarioFalso } from "@/tests/api-falsa";

/** Semana do protótipo: segunda 09/03/2026; "agora" é terça 10/03, 10:50 em Brasília. */
export const AGORA = new Date("2026-03-10T13:50:00Z");

export const ANA = "a0000000-0000-4000-8000-0000000000a1";
export const BRUNO = "b0000000-0000-4000-8000-0000000000b2";
export const SALA_2 = "50000000-0000-4000-8000-000000000002";
export const SALA_3 = "50000000-0000-4000-8000-000000000003";
export const LUCAS = "c0000000-0000-4000-8000-000000000001";
export const HELENA = "c0000000-0000-4000-8000-000000000002";

export const PROFISSIONAIS: Profissional[] = [
  {
    id: ANA,
    nome: "Ana Souza",
    email: "ana@clinica.example",
    profissao: "fonoaudiologia",
    conselho_sigla: "CRFa",
    conselho_numero: "2-12345",
    conselho_uf: "SP",
    status: "ativo",
    conta_ativa: true,
  },
  {
    id: BRUNO,
    nome: "Bruno Lima",
    email: "bruno@clinica.example",
    profissao: "terapia_ocupacional",
    status: "ativo",
    conta_ativa: false,
  },
];

export const SALAS: Sala[] = [
  { id: SALA_2, nome: "Sala 2", ativa: true },
  { id: SALA_3, nome: "Sala 3", ativa: true },
];

export function agendamento(dados: Partial<Agendamento> & { id: string }): Agendamento {
  return {
    crianca: { id: LUCAS, nome: "Lucas F." },
    profissional: { id: ANA, nome: "Ana Souza" },
    sala: { id: SALA_2, nome: "Sala 2" },
    serie_id: null,
    inicio: "2026-03-09T09:00:00-03:00",
    fim: "2026-03-09T09:50:00-03:00",
    status: "agendado",
    falta_justificada: null,
    justificativa: null,
    tem_sessao: false,
    ...dados,
  };
}

/** Segunda: Lucas realizado 09:00; terça: Helena (série) 14:00 com Bruno; quarta: Lucas 08:00. */
export const AGENDAMENTOS: Agendamento[] = [
  agendamento({ id: "ag-1", status: "realizado" }),
  agendamento({
    id: "ag-2",
    crianca: { id: HELENA, nome: "Helena M." },
    profissional: { id: BRUNO, nome: "Bruno Lima" },
    sala: { id: SALA_3, nome: "Sala 3" },
    serie_id: "se000000-0000-4000-8000-000000000001",
    inicio: "2026-03-10T14:00:00-03:00",
    fim: "2026-03-10T14:50:00-03:00",
  }),
  agendamento({
    id: "ag-3",
    inicio: "2026-03-09T10:00:00-03:00",
    fim: "2026-03-09T10:50:00-03:00",
  }),
];

/** Usuário com o contexto atual (o `profissional_id` liga a sessão ao cadastro). */
export function usuarioNoContexto(
  perfil: "gestor" | "recepcao" | "profissional",
  profissionalId: string | null = null,
): UsuarioAtual {
  return usuarioFalso({
    nome: perfil === "profissional" ? "Ana Souza" : "Renata Gestora",
    contexto_atual: {
      clinica_id: "00000000-0000-4000-8000-0000000000a1",
      perfil,
      profissional_id: profissionalId,
      permissoes: [],
    },
  });
}
