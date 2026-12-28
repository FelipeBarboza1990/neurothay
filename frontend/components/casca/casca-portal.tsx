"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { ItemNavegacao } from "@/components/casca/item-navegacao";
import { Marca } from "@/components/casca/marca";
import { MENU_PORTAL } from "@/lib/navegacao";

/**
 * Casca do portal dos responsáveis, pensada primeiro para o celular: topo com a
 * marca, conteúdo em coluna estreita e barra inferior fixa com cinco itens.
 */
export function CascaPortal({ children }: { children: ReactNode }) {
  const caminhoAtual = usePathname();
  return (
    <>
      <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-borda bg-superficie px-4 py-3">
        <Marca href="/portal" className="text-subtitulo" />
      </header>
      <main
        id="conteudo"
        tabIndex={-1}
        className="mx-auto grid w-full max-w-[560px] gap-5 px-4 pt-5 pb-26"
      >
        {children}
      </main>
      <div className="fixed inset-x-0 bottom-0 z-20 border-t border-borda bg-superficie pb-[env(safe-area-inset-bottom)]">
        <nav aria-label="Menu do portal">
          <ul className="mx-auto grid max-w-[560px] list-none grid-cols-5 p-0">
            {MENU_PORTAL.map((item) => (
              <li key={item.id}>
                <ItemNavegacao item={item} caminhoAtual={caminhoAtual} formato="barra" />
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </>
  );
}
