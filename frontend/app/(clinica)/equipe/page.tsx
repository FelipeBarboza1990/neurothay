import type { Metadata } from "next";

import { TelaEquipe } from "@/components/equipe/tela-equipe";

export const metadata: Metadata = { title: "Equipe" };

export default function PaginaEquipe() {
  return <TelaEquipe />;
}
