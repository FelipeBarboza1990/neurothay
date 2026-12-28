"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { ItemNavegacao } from "@/components/casca/item-navegacao";
import { Marca } from "@/components/casca/marca";
import { MenuUsuario } from "@/components/casca/menu-usuario";
import { Icone } from "@/components/ui/icone";
import { INICIO_POR_PERFIL } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { MENUS_POR_PERFIL } from "@/lib/navegacao";
import { cn } from "@/lib/utils";

const ID_LATERAL = "lateral";

/**
 * Casca da equipe da clínica e do operador: barra lateral com o menu do perfil no computador;
 * no celular (até 960px), topo com a marca, barra inferior com os quatro primeiros
 * itens e o botão "Menu", que abre a lateral como gaveta (Esc fecha). O menu segue o perfil
 * do token da sessão; nome, troca de contexto e Sair ficam no rodapé da lateral.
 */
export function CascaClinica({ children }: { children: ReactNode }) {
  const caminhoAtual = usePathname();
  const { sessao } = useSessao();
  const perfil =
    sessao.estado === "autenticado" && sessao.perfil !== "responsavel" ? sessao.perfil : null;
  const itens = perfil ? MENUS_POR_PERFIL[perfil] : [];
  const inicio = perfil ? INICIO_POR_PERFIL[perfil] : "/";
  // Guarda a página em que a gaveta foi aberta: ao navegar, ela fecha sozinha.
  const [abertaEm, setAbertaEm] = useState<string | null>(null);
  const aberta = abertaEm === caminhoAtual;
  const lateralRef = useRef<HTMLElement>(null);
  const botaoMenuRef = useRef<HTMLButtonElement>(null);
  const fechar = () => setAbertaEm(null);

  useEffect(() => {
    if (!aberta) return;
    lateralRef.current?.querySelector<HTMLElement>("a, button")?.focus();
    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === "Escape") {
        setAbertaEm(null);
        botaoMenuRef.current?.focus();
      }
    }
    document.addEventListener("keydown", aoTeclar);
    return () => document.removeEventListener("keydown", aoTeclar);
  }, [aberta]);

  return (
    <>
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-borda bg-superficie px-4 py-3 desktop:hidden">
        <Marca href={inicio} />
      </header>
      <div className="grid min-h-screen grid-cols-[minmax(0,1fr)] desktop:grid-cols-[264px_minmax(0,1fr)]">
        <aside
          id={ID_LATERAL}
          ref={lateralRef}
          aria-label="Navegação"
          data-aberta={aberta}
          className={cn(
            "hidden flex-col gap-6 border-r border-borda bg-superficie px-4 py-6",
            "data-[aberta=true]:fixed data-[aberta=true]:inset-y-0 data-[aberta=true]:left-0 data-[aberta=true]:z-50 data-[aberta=true]:flex data-[aberta=true]:w-[min(320px,85vw)] data-[aberta=true]:shadow-gaveta",
            "desktop:sticky desktop:top-0 desktop:flex desktop:h-screen desktop:overflow-y-auto",
          )}
        >
          <Marca href={inicio} className="px-3" />
          <nav aria-label="Menu principal">
            <ul className="grid list-none gap-1 p-0">
              {itens.map((item) => (
                <li key={item.id}>
                  <ItemNavegacao
                    item={item}
                    caminhoAtual={caminhoAtual}
                    formato="lateral"
                    aoSelecionar={fechar}
                  />
                </li>
              ))}
            </ul>
          </nav>
          <MenuUsuario className="mt-auto" />
          <p className="mx-3 rounded-controle bg-neutro-suave px-3 py-2 text-mini text-texto-suave">
            Versão 0.1.0 · sem dados de pacientes
          </p>
        </aside>
        <main
          id="conteudo"
          tabIndex={-1}
          className="min-w-0 px-4 pt-5 pb-26 desktop:px-10 desktop:pt-8 desktop:pb-12"
        >
          <div className="mx-auto max-w-[1200px]">{children}</div>
        </main>
      </div>
      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-borda bg-superficie desktop:hidden">
        <nav aria-label="Menu principal (celular)">
          <ul className="m-0 grid list-none grid-cols-5 p-0">
            {itens.slice(0, 4).map((item) => (
              <li key={item.id}>
                <ItemNavegacao item={item} caminhoAtual={caminhoAtual} formato="barra" />
              </li>
            ))}
            <li>
              <button
                ref={botaoMenuRef}
                type="button"
                aria-expanded={aberta}
                aria-controls={ID_LATERAL}
                onClick={() => setAbertaEm(aberta ? null : caminhoAtual)}
                className="grid min-h-16 w-full cursor-pointer justify-items-center gap-[0.15rem] border-0 bg-transparent px-1 py-[0.55rem] text-center text-barra font-semibold text-texto-suave focus-visible:outline-offset-[-3px]"
              >
                <Icone nome="menu" tamanho="grande" />
                <span>Menu</span>
              </button>
            </li>
          </ul>
        </nav>
      </div>
    </>
  );
}
