import type { Metadata } from "next";

import { TelaInicioPortal } from "@/components/portal/tela-inicio";

export const metadata: Metadata = { title: "Início" };

export default function Pagina() {
  return <TelaInicioPortal />;
}
