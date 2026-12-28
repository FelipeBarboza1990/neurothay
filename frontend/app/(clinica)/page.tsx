import type { Metadata } from "next";

import { Aviso } from "@/components/ui/aviso";

export const metadata: Metadata = { title: "Dashboard" };

/** Página inicial do gestor. Indicadores e agenda da clínica chegam na etapa 5. */
export default function PaginaDashboard() {
  return (
    <div className="grid gap-6">
      <div>
        <h1>Dashboard</h1>
        <p className="mt-1 text-texto-suave">
          Indicadores da clínica: atendimentos, faltas, ocupação da agenda e pendências.
        </p>
      </div>
      <Aviso variante="neutro" titulo="Em construção">
        <p>
          Os indicadores chegam na etapa 5, com a agenda. Por enquanto, a gestão da equipe já está
          disponível em Equipe.
        </p>
      </Aviso>
    </div>
  );
}
