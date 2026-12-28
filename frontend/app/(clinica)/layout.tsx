import { CascaClinica } from "@/components/casca/casca-clinica";

/* Até a etapa 3 (identidade e acesso) não há sessão: a casca mostra o menu do gestor,
   o mais completo. Depois, o perfil virá do usuário autenticado. */
export default function LayoutClinica({ children }: LayoutProps<"/">) {
  return <CascaClinica perfil="gestor">{children}</CascaClinica>;
}
