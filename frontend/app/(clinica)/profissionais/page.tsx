import type { Metadata } from "next";

import { TelaProfissionais } from "@/components/profissionais/tela-profissionais";

export const metadata: Metadata = { title: "Profissionais" };

export default function PaginaProfissionais() {
  return <TelaProfissionais />;
}
