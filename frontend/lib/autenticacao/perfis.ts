import type { Perfil } from "@/lib/api/tipos";

/** Perfil de uma sessão: os da clínica mais o operador da plataforma (claim `perfil` do token). */
export type PerfilSessao = Perfil | "operador";

export const PERFIS_EQUIPE = ["gestor", "recepcao", "profissional"] as const;

/** Página inicial de cada perfil, para onde vão o login e os acessos negados. */
export const INICIO_POR_PERFIL: Record<PerfilSessao, string> = {
  gestor: "/",
  recepcao: "/agenda",
  profissional: "/meu-dia",
  responsavel: "/portal",
  operador: "/plataforma",
};

export const NOME_PERFIL: Record<PerfilSessao, string> = {
  gestor: "Gestor da clínica",
  recepcao: "Recepção",
  profissional: "Profissional",
  responsavel: "Responsável",
  operador: "Operador da plataforma",
};

export function ehPerfilSessao(valor: unknown): valor is PerfilSessao {
  return typeof valor === "string" && Object.hasOwn(INICIO_POR_PERFIL, valor);
}

/**
 * Quem pode abrir cada rota autenticada. Vale o prefixo mais longo; "/" vale só para a
 * raiz. Rota fora da tabela é negada (o perfil volta para a própria página inicial).
 * A API continua sendo quem decide de verdade: isto só evita mostrar a tela errada.
 */
const PERFIS_POR_ROTA: readonly (readonly [string, readonly PerfilSessao[]])[] = [
  ["/", ["gestor"]],
  ["/equipe", ["gestor"]],
  ["/pacientes", PERFIS_EQUIPE],
  ["/criancas", PERFIS_EQUIPE],
  ["/configuracoes", ["gestor"]],
  ["/configuracoes/areas-habilidades", ["gestor", "profissional"]],
  ["/agenda", PERFIS_EQUIPE],
  ["/profissionais", PERFIS_EQUIPE],
  ["/meu-dia", ["profissional"]],
  ["/registrar-sessao", ["profissional"]],
  ["/comunicados", ["gestor", "recepcao"]],
  ["/fundacao", PERFIS_EQUIPE],
  ["/portal", ["responsavel"]],
  ["/plataforma", ["operador"]],
];

export function podeAcessar(perfil: PerfilSessao, caminho: string): boolean {
  let melhor: (typeof PERFIS_POR_ROTA)[number] | undefined;
  for (const regra of PERFIS_POR_ROTA) {
    const [prefixo] = regra;
    const casa =
      prefixo === "/" ? caminho === "/" : caminho === prefixo || caminho.startsWith(`${prefixo}/`);
    if (casa && (!melhor || prefixo.length > melhor[0].length)) melhor = regra;
  }
  return melhor?.[1].includes(perfil) ?? false;
}

/**
 * Para onde ir depois do login: o `volta` (página que pediu o login), se for um caminho
 * interno que o perfil pode abrir; senão, a página inicial do perfil.
 */
export function destinoAposLogin(perfil: PerfilSessao, volta: string | null | undefined): string {
  if (volta && volta.startsWith("/") && !volta.startsWith("//") && !volta.includes("\\")) {
    const caminho = volta.split(/[?#]/, 1)[0] ?? "";
    if (podeAcessar(perfil, caminho)) return volta;
  }
  return INICIO_POR_PERFIL[perfil];
}
