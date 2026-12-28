import type { Metadata } from "next";

import { TelaPlataforma } from "@/components/plataforma/tela-plataforma";

export const metadata: Metadata = { title: "Clínicas" };

export default function PaginaPlataforma() {
  return <TelaPlataforma />;
}
