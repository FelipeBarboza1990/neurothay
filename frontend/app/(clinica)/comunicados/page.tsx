import type { Metadata } from "next";

import { TelaComunicados } from "@/components/comunicados/tela-comunicados";

export const metadata: Metadata = { title: "Comunicados" };

export default function PaginaComunicados() {
  return <TelaComunicados />;
}
