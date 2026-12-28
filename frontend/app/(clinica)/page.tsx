import type { Metadata } from "next";

import { TelaDashboard } from "@/components/painel/tela-dashboard";

export const metadata: Metadata = { title: "Dashboard" };

export default function PaginaDashboard() {
  return <TelaDashboard />;
}
