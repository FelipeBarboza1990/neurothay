import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps, ReactNode } from "react";

import { Icone, type NomeIcone } from "@/components/ui/icone";
import { cn } from "@/lib/utils";

const variantesAviso = cva("flex items-start gap-3 rounded-controle px-4 py-[0.9rem] text-texto", {
  variants: {
    variante: {
      info: "bg-info-suave",
      neutro: "bg-neutro-suave",
      atencao: "bg-atencao-suave",
      ok: "bg-ok-suave",
      erro: "bg-erro-suave",
    },
  },
  defaultVariants: { variante: "info" },
});

type Variante = NonNullable<VariantProps<typeof variantesAviso>["variante"]>;

const ICONE_PADRAO: Record<Variante, NomeIcone> = {
  info: "info",
  neutro: "info",
  atencao: "alerta",
  ok: "check",
  erro: "alerta",
};

const COR_ICONE: Record<Variante, string> = {
  info: "text-info",
  neutro: "text-texto-suave",
  atencao: "text-atencao",
  ok: "text-ok",
  erro: "text-erro",
};

type PropsAviso = ComponentProps<"div"> &
  VariantProps<typeof variantesAviso> & {
    /** Título curto em negrito antes do texto. */
    titulo?: ReactNode;
    /** Troca o ícone padrão da variante. */
    icone?: NomeIcone;
  };

/**
 * Mensagem em bloco, sempre com ícone e texto (a cor nunca é a única pista).
 * Passe `role="alert"` para erros que surgem após uma ação ou `role="status"` para resultados.
 */
export function Aviso({ variante, titulo, icone, className, children, ...props }: PropsAviso) {
  const v = variante ?? "info";
  return (
    <div className={cn(variantesAviso({ variante: v }), className)} {...props}>
      <Icone nome={icone ?? ICONE_PADRAO[v]} className={cn("mt-[0.15rem]", COR_ICONE[v])} />
      <div className="grid min-w-0 gap-1">
        {titulo ? <p className="font-forte">{titulo}</p> : null}
        <div>{children}</div>
      </div>
    </div>
  );
}
