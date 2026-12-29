import type { NomeIcone } from "@/components/ui/icone";

/** Item de menu. Sem `href`, a tela ainda não existe e o item aparece como "em breve". */
export type ItemNavegacao = {
  id: string;
  rotulo: string;
  icone: NomeIcone;
  href?: string;
};

/** Perfis que usam a casca com barra lateral (o responsável usa o portal). */
export type PerfilCasca = "gestor" | "recepcao" | "profissional" | "operador";

/** Página de status da fundação (etapa 1): API e banco, para a equipe da clínica. */
export const ITEM_FUNDACAO: ItemNavegacao = {
  id: "fundacao",
  rotulo: "Fundação",
  icone: "escudo",
  href: "/fundacao",
};

/** Menus por perfil, na ordem do protótipo (prototipo/assets/app.js, PERFIS). */
export const MENUS_POR_PERFIL: Record<PerfilCasca, readonly ItemNavegacao[]> = {
  gestor: [
    { id: "dashboard", rotulo: "Dashboard", icone: "inicio", href: "/" },
    { id: "agenda", rotulo: "Agenda", icone: "agenda", href: "/agenda" },
    { id: "pacientes", rotulo: "Pacientes", icone: "pessoas", href: "/pacientes" },
    { id: "profissionais", rotulo: "Profissionais", icone: "pessoa", href: "/profissionais" },
    { id: "equipe", rotulo: "Equipe", icone: "cracha", href: "/equipe" },
    { id: "comunicados", rotulo: "Comunicados", icone: "mensagem", href: "/comunicados" },
    { id: "relatorios", rotulo: "Relatórios", icone: "documento" },
    {
      id: "configuracoes",
      rotulo: "Configurações",
      icone: "ajustes",
      href: "/configuracoes",
    },
    ITEM_FUNDACAO,
  ],
  recepcao: [
    { id: "agenda", rotulo: "Agenda", icone: "agenda", href: "/agenda" },
    { id: "pacientes", rotulo: "Pacientes", icone: "pessoas", href: "/pacientes" },
    { id: "profissionais", rotulo: "Profissionais", icone: "pessoa", href: "/profissionais" },
    { id: "comunicados", rotulo: "Comunicados", icone: "mensagem", href: "/comunicados" },
    ITEM_FUNDACAO,
  ],
  profissional: [
    { id: "meu-dia", rotulo: "Meu dia", icone: "inicio", href: "/meu-dia" },
    { id: "agenda", rotulo: "Minha agenda", icone: "agenda", href: "/agenda" },
    { id: "criancas", rotulo: "Minhas crianças", icone: "pessoas", href: "/pacientes" },
    {
      id: "registrar",
      rotulo: "Registrar sessão",
      icone: "registrar",
      href: "/registrar-sessao",
    },
    { id: "profissionais", rotulo: "Profissionais", icone: "pessoa", href: "/profissionais" },
    ITEM_FUNDACAO,
  ],
  operador: [{ id: "clinicas", rotulo: "Clínicas", icone: "casa", href: "/plataforma" }],
};

/** Barra do portal dos responsáveis, na ordem do protótipo (prototipo/assets/app.js, PORTAL). */
export const MENU_PORTAL: readonly ItemNavegacao[] = [
  { id: "inicio", rotulo: "Início", icone: "inicio", href: "/portal" },
  { id: "agenda", rotulo: "Agenda", icone: "agenda", href: "/portal/agenda" },
  { id: "evolucao", rotulo: "Evolução", icone: "grafico", href: "/portal/evolucao" },
  { id: "atividades", rotulo: "Atividades", icone: "tarefas", href: "/portal/atividades" },
  { id: "mais", rotulo: "Mais", icone: "menu", href: "/portal/mais" },
];
