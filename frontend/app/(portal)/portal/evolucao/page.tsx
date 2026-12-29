import type { Metadata } from "next";

import { TelaEvolucaoPortal } from "@/components/portal/tela-evolucao";

export const metadata: Metadata = { title: "Evolução" };

export default function Pagina() {
  return <TelaEvolucaoPortal />;
}
