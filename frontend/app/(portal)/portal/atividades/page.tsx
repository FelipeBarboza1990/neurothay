import type { Metadata } from "next";

import { TelaAtividadesPortal } from "@/components/portal/tela-atividades";

export const metadata: Metadata = { title: "Atividades para casa" };

export default function Pagina() {
  return <TelaAtividadesPortal />;
}
