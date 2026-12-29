import type { Metadata } from "next";

import { TelaRelatoriosPortal } from "@/components/portal/tela-relatorios";

export const metadata: Metadata = { title: "Relatórios" };

export default function Pagina() {
  return <TelaRelatoriosPortal />;
}
