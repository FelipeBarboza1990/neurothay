import type { Metadata } from "next";

import { TelaSalas } from "@/components/configuracoes/tela-salas";

export const metadata: Metadata = { title: "Salas" };

export default function PaginaSalas() {
  return <TelaSalas />;
}
