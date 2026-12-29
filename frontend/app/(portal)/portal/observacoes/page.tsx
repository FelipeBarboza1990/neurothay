import type { Metadata } from "next";

import { TelaObservacoesPortal } from "@/components/portal/tela-observacoes";

export const metadata: Metadata = { title: "Minhas observações" };

export default function Pagina() {
  return <TelaObservacoesPortal />;
}
