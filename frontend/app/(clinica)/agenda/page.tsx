import type { Metadata } from "next";

import { Aviso } from "@/components/ui/aviso";

export const metadata: Metadata = { title: "Agenda" };

/** Página inicial da recepção (e agenda da equipe). A agenda real chega na etapa 5. */
export default function PaginaAgenda() {
  return (
    <div className="grid gap-6">
      <div>
        <h1>Agenda</h1>
        <p className="mt-1 text-texto-suave">
          Agendamentos do dia e da semana, presença, faltas e remarcações.
        </p>
      </div>
      <Aviso variante="neutro" titulo="Em construção">
        <p>
          A agenda chega na etapa 5, junto com os agendamentos recorrentes e o controle de faltas.
        </p>
      </Aviso>
    </div>
  );
}
