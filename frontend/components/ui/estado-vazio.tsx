import type { ReactNode } from "react";

import { Icone, type NomeIcone } from "@/components/ui/icone";

/** Lista ou seção ainda sem itens: ícone, frase curta e, opcionalmente, a ação seguinte. */
export function EstadoVazio({
  icone = "info",
  children,
  acao,
}: {
  icone?: NomeIcone;
  children: ReactNode;
  acao?: ReactNode;
}) {
  return (
    <div className="grid justify-items-start gap-3 rounded-controle border border-dashed border-borda-forte px-4 py-5 text-texto-suave">
      <p className="flex items-start gap-2">
        <Icone nome={icone} className="mt-[0.15rem]" />
        <span>{children}</span>
      </p>
      {acao}
    </div>
  );
}
