import type { Metadata } from "next";

import { PerfilCrianca } from "@/components/criancas/perfil-crianca";

/* O título não leva o nome da criança: a aba do navegador e o histórico ficam sem dado pessoal. */
export const metadata: Metadata = { title: "Perfil da criança" };

export default async function PaginaCrianca({ params }: PageProps<"/criancas/[id]">) {
  const { id } = await params;
  return <PerfilCrianca key={id} id={id} />;
}
