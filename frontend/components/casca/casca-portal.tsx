"use client";

import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { ItemNavegacao } from "@/components/casca/item-navegacao";
import { Marca } from "@/components/casca/marca";
import { MenuUsuario } from "@/components/casca/menu-usuario";
import { Icone } from "@/components/ui/icone";
import { MENU_PORTAL } from "@/lib/navegacao";

const ID_CONTA = "painel-conta";

/** Páginas que se abrem a partir de "Mais" e marcam esse item na barra. */
const PAGINAS_DE_MAIS = ["/portal/comunicados", "/portal/observacoes", "/portal/relatorios"];

/**
 * Casca do portal dos responsáveis, pensada primeiro para o celular: topo com a
 * marca e o botão "Conta" (nome, troca de clínica e Sair), conteúdo em coluna
 * estreita e barra inferior fixa com cinco itens.
 */
export function CascaPortal({ children }: { children: ReactNode }) {
  const caminho = usePathname();
  const caminhoAtual = PAGINAS_DE_MAIS.some((p) => caminho === p || caminho.startsWith(`${p}/`))
    ? "/portal/mais"
    : caminho;
  const [contaAberta, setContaAberta] = useState(false);

  return (
    <>
      <header className="sticky top-0 z-10 border-b border-borda bg-superficie">
        <div className="flex items-center justify-between gap-3 px-4 py-3">
          <Marca href="/portal" className="text-subtitulo" />
          <button
            type="button"
            aria-expanded={contaAberta}
            aria-controls={ID_CONTA}
            onClick={() => setContaAberta(!contaAberta)}
            className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-controle border border-borda-forte bg-superficie px-3 text-pequeno font-semibold text-texto"
          >
            <Icone nome="pessoa" />
            Conta
          </button>
        </div>
        <div id={ID_CONTA} hidden={!contaAberta} className="mx-auto max-w-[560px] pb-4">
          <MenuUsuario className="border-t-0 pt-0" />
        </div>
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
