import { CascaClinica } from "@/components/casca/casca-clinica";
import { GuardaRota } from "@/components/casca/guarda-rota";

/** Área da equipe da clínica: só com sessão e perfil de equipe (o menu segue o perfil). */
export default function LayoutClinica({ children }: LayoutProps<"/">) {
  return (
    <GuardaRota>
      <CascaClinica>{children}</CascaClinica>
    </GuardaRota>
  );
}
