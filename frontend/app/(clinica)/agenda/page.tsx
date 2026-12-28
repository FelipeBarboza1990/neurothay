import type { Metadata } from "next";

import { TelaAgenda } from "@/components/agenda/tela-agenda";

export const metadata: Metadata = { title: "Agenda" };

export default function PaginaAgenda() {
  return <TelaAgenda />;
}
