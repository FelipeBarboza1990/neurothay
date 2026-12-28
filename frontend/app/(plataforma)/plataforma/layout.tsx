import type { Metadata } from "next";

import { CascaClinica } from "@/components/casca/casca-clinica";
import { GuardaRota } from "@/components/casca/guarda-rota";

export const metadata: Metadata = {
  title: { template: "%s · Plataforma · NeuroThay", default: "Plataforma" },
};

/** Área do operador da plataforma: clínicas clientes, sem acesso a dado clínico. */
export default function LayoutPlataforma({ children }: LayoutProps<"/plataforma">) {
  return (
    <GuardaRota>
      <CascaClinica>{children}</CascaClinica>
    </GuardaRota>
  );
}
