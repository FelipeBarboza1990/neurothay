import Link from "next/link";
import type { ReactNode } from "react";

import { Icone, type NomeIcone } from "@/components/ui/icone";

export type Atalho = { href: string; icone: NomeIcone; titulo: string; detalhe?: ReactNode };

/** Lista de atalhos do portal (protótipo: `.atalhos`): ícone, título, detalhe e seta. */
export function ListaAtalhos({ itens }: { itens: readonly Atalho[] }) {
  return (
    <ul className="m-0 grid list-none gap-2 p-0">
      {itens.map((item) => (
        <li key={item.href + item.titulo}>
          <Link
            href={item.href}
            className="flex min-h-14 items-center gap-3 rounded-cartao border border-borda bg-superficie px-4 py-3 text-texto no-underline shadow-cartao hover:bg-superficie-2 hover:text-texto"
          >
            <Icone nome={item.icone} className="text-acento" />
            <span className="grid flex-1 leading-snug">
              <span className="font-semibold">{item.titulo}</span>
              {item.detalhe ? (
                <span className="text-pequeno text-texto-suave">{item.detalhe}</span>
              ) : null}
            </span>
            <Icone nome="seta" className="text-texto-suave" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
