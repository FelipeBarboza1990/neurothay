import { Slot } from "@radix-ui/react-slot";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

type PropsCartao = ComponentProps<"div"> & {
  /** `plano` tira a sombra e usa a superfície secundária, para blocos de apoio. */
  variante?: "padrao" | "plano";
  /** Renderiza o filho (por exemplo, `<section>` ou `<article>`) com a aparência de cartão. */
  asChild?: boolean;
};

/** Superfície branca com borda e cantos arredondados que agrupa um assunto da tela. */
export function Cartao({ variante = "padrao", asChild = false, className, ...props }: PropsCartao) {
  const Componente = asChild ? Slot : "div";
  return (
    <Componente
      className={cn(
        "min-w-0 rounded-cartao border border-borda p-6",
        variante === "plano" ? "bg-superficie-2" : "bg-superficie shadow-cartao",
        className,
      )}
      {...props}
    />
  );
}

/** Título do cartão (`<h2>` com o tamanho do protótipo). */
export function TituloCartao({ className, ...props }: ComponentProps<"h2">) {
  return <h2 className={cn("mb-4 text-[1.125rem]", className)} {...props} />;
}
