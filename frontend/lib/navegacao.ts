import type { NomeIcone } from "@/components/ui/icone";

/** Item de menu. Sem `href`, a tela ainda não existe e o item aparece como "em breve". */
export type ItemNavegacao = {
  id: string;
  rotulo: string;
  icone: NomeIcone;
  href?: string;
};

/** Perfis da equipe da clínica com menu próprio (o responsável usa o portal). */
export type PerfilEquipe = "gestor" | "recepcao" | "profissional";

/** Página de status da fundação (etapa 1), comum a todos os perfis até as telas reais chegarem. */
export const ITEM_FUNDACAO: ItemNavegacao = {
  id: "fundacao",
  rotulo: "Fundação",
  icone: "escudo",
  href: "/",
};

/** Menus por perfil, na ordem do protótipo (prototipo/assets/app.js, PERFIS). */
export const MENUS_POR_PERFIL: Record<PerfilEquipe, readonly ItemNavegacao[]> = {
  gestor: [
    { id: "dashboard", rotulo: "Dashboard", icone: "inicio" },
    { id: "agenda", rotulo: "Agenda", icone: "agenda" },
    { id: "pacientes", rotulo: "Pacientes", icone: "pessoas" },
    { id: "equipe", rotulo: "Equipe", icone: "cracha" },
    { id: "relatorios", rotulo: "Relatórios", icone: "documento" },
    { id: "configuracoes", rotulo: "Configurações", icone: "ajustes" },
  ],
  recepcao: [
    { id: "agenda", rotulo: "Agenda", icone: "agenda" },
    { id: "pacientes", rotulo: "Pacientes", icone: "pessoas" },
  ],
  profissional: [
    { id: "meu-dia", rotulo: "Meu dia", icone: "inicio" },
    { id: "agenda", rotulo: "Minha agenda", icone: "agenda" },
    { id: "criancas", rotulo: "Minhas crianças", icone: "pessoas" },
    { id: "registrar", rotulo: "Registrar sessão", icone: "registrar" },
  ],
};

/** Barra do portal dos responsáveis, na ordem do protótipo (prototipo/assets/app.js, PORTAL). */
export const MENU_PORTAL: readonly ItemNavegacao[] = [
  { id: "inicio", rotulo: "Início", icone: "inicio", href: "/portal" },
  { id: "agenda", rotulo: "Agenda", icone: "agenda" },
  { id: "evolucao", rotulo: "Evolução", icone: "grafico" },
  { id: "atividades", rotulo: "Atividades", icone: "tarefas" },
  { id: "mais", rotulo: "Mais", icone: "menu" },
];
