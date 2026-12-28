import type { Metadata } from "next";

import { Aviso } from "@/components/ui/aviso";

export const metadata: Metadata = { title: "Meu dia" };

/** Página inicial do profissional. Os atendimentos do dia chegam com a agenda (etapa 5). */
export default function PaginaMeuDia() {
  return (
    <div className="grid gap-6">
      <div>
        <h1>Meu dia</h1>
        <p className="mt-1 text-texto-suave">
          Os atendimentos de hoje, as crianças da sua equipe e os registros pendentes.
        </p>
      </div>
      <Aviso variante="neutro" titulo="Em construção">
        <p>
          Os atendimentos do dia chegam na etapa 5, com a agenda; o registro de sessão, na etapa 6.
        </p>
      </Aviso>
    </div>
  );
}
