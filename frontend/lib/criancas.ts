import type { CriancaResponsavel } from "@/lib/api/tipos";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import { NOME_PARENTESCO } from "@/lib/formatos";

/** Gestor e recepção cuidam do cadastro (docs/07_api.md, 7.11); nunca veem dado clínico. */
export function editaCadastro(perfil: PerfilSessao | null): boolean {
  return perfil === "gestor" || perfil === "recepcao";
}

/** Só o profissional (da equipe, conferido pela API) vê e edita o perfil clínico. */
export function vePerfilClinico(perfil: PerfilSessao | null): boolean {
  return perfil === "profissional";
}

export function vinculoAtivo(vinculo: CriancaResponsavel, hoje: string): boolean {
  return !vinculo.fim || vinculo.fim > hoje;
}

/** "Mariana F. (mãe)" — com a descrição quando o parentesco é "outro". */
export function nomeComParentesco(vinculo: CriancaResponsavel): string {
  const parentesco =
    vinculo.parentesco === "outro" && vinculo.parentesco_descricao
      ? vinculo.parentesco_descricao
      : NOME_PARENTESCO[vinculo.parentesco];
  return `${vinculo.responsavel.nome} (${parentesco})`;
}
