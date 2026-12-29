import type { Metadata } from "next";

import { TelaRegistrarSessao } from "@/components/sessoes/tela-registrar-sessao";

export const metadata: Metadata = { title: "Registrar sessão" };

export default async function PaginaRegistrarSessao({
  searchParams,
}: PageProps<"/registrar-sessao">) {
  const { agendamento } = await searchParams;
  const id = typeof agendamento === "string" && agendamento ? agendamento : undefined;
  return <TelaRegistrarSessao key={id ?? "escolher"} agendamentoId={id} />;
}
