import type { Metadata } from "next";

import { TelaTermos } from "@/components/configuracoes/tela-termos";

export const metadata: Metadata = { title: "Termos de consentimento" };

export default function PaginaTermos() {
  return <TelaTermos />;
}
