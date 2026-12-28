import type { Metadata } from "next";

import { TelaClinica } from "@/components/configuracoes/tela-clinica";

export const metadata: Metadata = { title: "Dados da clínica" };

export default function PaginaClinica() {
  return <TelaClinica />;
}
