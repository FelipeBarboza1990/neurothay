import type { Metadata } from "next";

import { TelaAreasHabilidades } from "@/components/configuracoes/tela-areas-habilidades";

export const metadata: Metadata = { title: "Áreas e habilidades" };

export default function PaginaAreasHabilidades() {
  return <TelaAreasHabilidades />;
}
