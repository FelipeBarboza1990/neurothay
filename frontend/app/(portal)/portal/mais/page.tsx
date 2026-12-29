import type { Metadata } from "next";

import { TelaMaisPortal } from "@/components/portal/tela-mais";

export const metadata: Metadata = { title: "Mais" };

export default function Pagina() {
  return <TelaMaisPortal />;
}
