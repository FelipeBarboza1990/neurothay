import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { Icone, type NomeIcone } from "@/components/ui/icone";
import { cn } from "@/lib/utils";

const variantesSelo = cva(
  "inline-flex items-center gap-[0.35rem] rounded-full px-[0.65rem] py-[0.15rem] text-mini/normal font-semibold whitespace-nowrap",
  {
    variants: {
      variante: {
        ok: "bg-ok-suave text-ok",
        atencao: "bg-atencao-suave text-atencao",
        info: "bg-info-suave text-info",
        neutro: "bg-neutro-suave text-texto-suave",
        acento: "bg-acento-suave text-acento-forte",
        erro: "bg-erro-suave text-erro",
      },
    },
    defaultVariants: { variante: "neutro" },
  },
);

type PropsSelo = ComponentProps<"span"> &
  VariantProps<typeof variantesSelo> & {
    /** Ícone opcional; o texto do selo é sempre obrigatório. */
    icone?: NomeIcone;
  };

/** Etiqueta de status (badge) com texto curto e, opcionalmente, ícone. */
export function Selo({ variante, icone, className, children, ...props }: PropsSelo) {
  return (
    <span className={cn(variantesSelo({ variante }), className)} {...props}>
      {icone ? <Icone nome={icone} className="size-4 align-[0]" /> : null}
      {children}
    </span>
  );
}
