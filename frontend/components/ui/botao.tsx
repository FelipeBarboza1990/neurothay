import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const variantesBotao = cva(
  [
    "inline-flex cursor-pointer items-center justify-center gap-2 whitespace-nowrap",
    "rounded-controle border border-transparent text-botao font-semibold no-underline",
    "disabled:cursor-not-allowed disabled:opacity-55",
    "aria-disabled:cursor-not-allowed aria-disabled:opacity-55",
  ],
  {
    variants: {
      variante: {
        primario: "bg-acento text-sobre-acento hover:bg-acento-forte hover:text-sobre-acento",
        secundario:
          "border-borda-forte bg-superficie text-texto hover:bg-superficie-2 hover:text-texto",
        texto: "bg-transparent text-acento-forte underline underline-offset-3 hover:text-texto",
      },
      tamanho: {
        padrao: "min-h-11 px-[1.1rem] py-[0.55rem]",
        pequeno: "min-h-10 px-[0.85rem] py-[0.4rem] text-pequeno",
      },
      bloco: {
        true: "w-full",
        false: "",
      },
    },
    compoundVariants: [{ variante: "texto", class: "px-2" }],
    defaultVariants: { variante: "primario", tamanho: "padrao", bloco: false },
  },
);

type PropsBotao = ComponentProps<"button"> &
  VariantProps<typeof variantesBotao> & {
    /** Renderiza o filho (por exemplo, um `<Link>`) com a aparência de botão. */
    asChild?: boolean;
  };

/**
 * Botão do design system: `primario` para a ação principal da tela, `secundario`
 * para as demais e `texto` para ações discretas. Área de toque mínima de 44px.
 */
export function Botao({
  variante,
  tamanho,
  bloco,
  asChild = false,
  className,
  type,
  ...props
}: PropsBotao) {
  const classes = cn(variantesBotao({ variante, tamanho, bloco }), className);
  if (asChild) {
    return <Slot className={classes} {...props} />;
  }
  return <button type={type ?? "button"} className={classes} {...props} />;
}
