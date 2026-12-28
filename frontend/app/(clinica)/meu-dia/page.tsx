import type { Metadata } from "next";

import { TelaMeuDia } from "@/components/painel/tela-meu-dia";

export const metadata: Metadata = { title: "Meu dia" };

export default function PaginaMeuDia() {
  return <TelaMeuDia />;
}
