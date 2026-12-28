import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * Tabela do protótipo (`.tabela-rolagem` + `table`): rola na horizontal em telas estreitas.
 * Largura mínima: em telas estreitas a tabela rola, em vez de espremer as colunas. `relative`
 * prende ao contêiner os textos `sr-only` (absolutos) das células, que senão alargariam a página.
 * O `rotulo` vira o `<caption>` (lido pelo leitor de tela; visível só se `legendaVisivel`).
 */
export function Tabela({
  rotulo,
  legendaVisivel = false,
  className,
  children,
  ...props
}: ComponentProps<"table"> & { rotulo: string; legendaVisivel?: boolean }) {
  return (
    <div className="relative overflow-x-auto">
      <table
        className={cn("w-full min-w-[36rem] border-collapse text-[0.9875rem]", className)}
        {...props}
      >
        <caption className={cn("text-left", !legendaVisivel && "sr-only")}>{rotulo}</caption>
        {children}
      </table>
    </div>
  );
}

export function Th({ className, ...props }: ComponentProps<"th">) {
  return (
    <th
      scope="col"
      className={cn(
        "border-b border-borda bg-superficie-2 p-3 text-left align-top text-pequeno font-forte whitespace-nowrap text-texto-suave",
        className,
      )}
      {...props}
    />
  );
}

export function Td({ className, ...props }: ComponentProps<"td">) {
  return (
    <td className={cn("border-b border-borda p-3 text-left align-top", className)} {...props} />
  );
}
