import type { Metadata } from "next";

import { TelaAgendaPortal } from "@/components/portal/tela-agenda";

export const metadata: Metadata = { title: "Agenda" };

export default function Pagina() {
  return <TelaAgendaPortal />;
}
