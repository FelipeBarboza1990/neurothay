"use client";

import { useEffect, useRef, type ReactNode } from "react";

import { Marca } from "@/components/casca/marca";
import { Icone } from "@/components/ui/icone";
import { cn } from "@/lib/utils";

/** Coluna central das telas públicas de acesso (login, convite, senha). */
export function ColunaAcesso({ children, rodape }: { children: ReactNode; rodape?: ReactNode }) {
  return (
    <div className="grid w-full max-w-[440px] gap-6">
      <Marca />
      <div className="grid gap-3">{children}</div>
      {rodape}
    </div>
  );
}

/** Página pública com uma coluna só (convite, esqueci a senha, redefinir senha). */
export function PaginaAcessoSimples({ children }: { children: ReactNode }) {
  return (
    <main
      id="conteudo"
      className="grid min-h-screen place-items-center bg-superficie px-6 py-12 desktop:bg-fundo"
    >
      <div className="grid w-full max-w-[520px] justify-items-center desktop:rounded-cartao desktop:border desktop:border-borda desktop:bg-superficie desktop:p-10 desktop:shadow-cartao">
        {children}
      </div>
    </main>
  );
}

/** Indicador "passo N de M" do protótipo (passos concluídos ganham o ícone de check). */
export function IndicadorPassos({ passos, atual }: { passos: readonly string[]; atual: number }) {
  return (
    <ol
      aria-label="Etapas do acesso"
      className="flex list-none flex-wrap gap-x-2 gap-y-1 p-0 text-pequeno text-texto-suave"
    >
      {passos.map((passo, indice) => (
        <li
          key={passo}
          aria-current={indice === atual ? "step" : undefined}
          className={cn(
            "inline-flex items-center gap-[0.4rem] aria-[current=step]:font-forte aria-[current=step]:text-acento-forte",
            indice > 0 &&
              "before:mr-1 before:w-6 before:border-t before:border-borda-forte before:content-['']",
          )}
        >
          <span
            aria-hidden="true"
            className={cn(
              "inline-grid size-[1.6rem] place-items-center rounded-full text-[0.8rem] font-bold",
              indice < atual && "bg-ok-suave text-ok",
              indice === atual && "bg-acento-suave text-acento-forte",
              indice > atual && "bg-neutro-suave text-texto-suave",
            )}
          >
            {indice < atual ? <Icone nome="check" className="size-[0.9rem]" /> : indice + 1}
          </span>
          {indice < atual ? <span className="sr-only">Concluído: </span> : null}
          {passo}
        </li>
      ))}
    </ol>
  );
}

/**
 * Título do passo. Com `focar`, recebe o foco ao aparecer: quem usa leitor de tela ouve
 * que o passo mudou sem precisar procurar (como no protótipo).
 */
export function TituloPasso({ children, focar = false }: { children: ReactNode; focar?: boolean }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (focar) ref.current?.focus();
  }, [focar]);
  return (
    <h1 ref={ref} tabIndex={-1} className="mb-1 focus:outline-none">
      {children}
    </h1>
  );
}
