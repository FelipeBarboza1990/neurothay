import type { Metadata } from "next";

import { TelaComunicadosPortal } from "@/components/portal/tela-comunicados";

export const metadata: Metadata = { title: "Comunicados" };

export default function Pagina() {
  return <TelaComunicadosPortal />;
}
