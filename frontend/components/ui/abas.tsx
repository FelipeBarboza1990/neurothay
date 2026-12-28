"use client";

import * as PrimitivoAbas from "@radix-ui/react-tabs";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * Abas acessíveis sobre o Radix Tabs (padrão WAI-ARIA: setas, Home e End movem a
 * seleção). Uso: `<Abas><ListaAbas aria-label="…"><Aba value="a">…</Aba></ListaAbas><PainelAba value="a">…</PainelAba></Abas>`.
 */
export const Abas = PrimitivoAbas.Root;

/** Lista de abas com rolagem horizontal em telas estreitas. Dê um `aria-label`. */
export function ListaAbas({ className, ...props }: ComponentProps<typeof PrimitivoAbas.List>) {
  return (
    <PrimitivoAbas.List
      className={cn("flex [scrollbar-width:thin] gap-1 overflow-x-auto", className)}
      {...props}
    />
  );
}

/** Uma aba; a selecionada ganha sublinhado no acento. */
export function Aba({ className, ...props }: ComponentProps<typeof PrimitivoAbas.Trigger>) {
  return (
    <PrimitivoAbas.Trigger
      className={cn(
        "min-h-12 cursor-pointer border-b-[3px] border-transparent bg-transparent px-[0.9rem] py-3 font-semibold whitespace-nowrap text-texto-suave",
        "hover:text-texto focus-visible:outline-offset-[-3px]",
        "data-[state=active]:border-acento data-[state=active]:text-acento-forte",
        className,
      )}
      {...props}
    />
  );
}

/** Conteúdo ligado a uma aba pelo mesmo `value`. */
export function PainelAba({ className, ...props }: ComponentProps<typeof PrimitivoAbas.Content>) {
  return (
    <PrimitivoAbas.Content
      className={cn("pt-7 focus-visible:outline-none", className)}
      {...props}
    />
  );
}
