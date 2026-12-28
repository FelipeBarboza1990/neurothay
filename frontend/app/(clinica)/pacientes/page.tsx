import type { Metadata } from "next";

import { TelaPacientes } from "@/components/criancas/tela-pacientes";

export const metadata: Metadata = { title: "Pacientes" };

export default function PaginaPacientes() {
  return <TelaPacientes />;
}
