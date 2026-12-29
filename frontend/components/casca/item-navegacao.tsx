import Link from "next/link";

import { Icone } from "@/components/ui/icone";
import type { ItemNavegacao as Item } from "@/lib/navegacao";
import { cn } from "@/lib/utils";

type PropsItem = {
  item: Item;
  /** Caminho da página aberta, para marcar o item com `aria-current="page"`. */
  caminhoAtual: string;
  /** `lateral` = menu da barra lateral; `barra` = barra inferior do celular. */
  formato: "lateral" | "barra";
  /** Chamado ao seguir o link (a casca usa para fechar a gaveta do celular). */
  aoSelecionar?: () => void;
};

const PAGINAS_INICIAIS = new Set(["/", "/portal"]);

const CLASSES = {
  lateral:
    "flex min-h-[46px] items-center gap-3 rounded-controle px-3 py-[0.55rem] font-medium text-texto no-underline",
  barra:
    "grid min-h-16 w-full justify-items-center gap-[0.15rem] px-1 py-[0.55rem] text-center text-barra font-semibold text-texto-suave no-underline",
};

/**
 * Item de menu da casca. Telas que ainda não existem não viram link: aparecem com a
 * indicação "em breve", para não levar a uma página falsa.
 */
export function ItemNavegacao({ item, caminhoAtual, formato, aoSelecionar }: PropsItem) {
  const icone = <Icone nome={item.icone} tamanho={formato === "barra" ? "grande" : "padrao"} />;

  if (!item.href) {
    return formato === "lateral" ? (
      <span className={cn(CLASSES.lateral, "py-[0.4rem] text-texto-suave")}>
        {icone}
        <span className="grid leading-tight">
          <span>{item.rotulo}</span>
          <span className="text-mini">em breve</span>
        </span>
      </span>
    ) : (
      <span className={CLASSES.barra}>
        {icone}
        <span>{item.rotulo}</span>
        <span className="font-normal">em breve</span>
      </span>
    );
  }

  // Subpáginas marcam o item da seção (Configurações > Salas marca Configurações); as
  // páginas iniciais ("/" e "/portal") só marcam a si mesmas.
  const ativo =
    item.href === caminhoAtual ||
    (!PAGINAS_INICIAIS.has(item.href) && caminhoAtual.startsWith(`${item.href}/`));
  return (
    <Link
      href={item.href}
      onClick={aoSelecionar}
      aria-current={ativo ? "page" : undefined}
      className={cn(
        CLASSES[formato],
        formato === "lateral" && "hover:bg-superficie-2 hover:text-texto",
        formato === "lateral" &&
          "aria-[current=page]:bg-acento-suave aria-[current=page]:font-forte aria-[current=page]:text-acento-forte",
        formato === "barra" &&
          "focus-visible:outline-offset-[-3px] aria-[current=page]:text-acento-forte aria-[current=page]:after:h-[3px] aria-[current=page]:after:w-6 aria-[current=page]:after:rounded-[3px] aria-[current=page]:after:bg-acento aria-[current=page]:after:content-['']",
        "aria-[current=page]:[&>svg]:text-acento",
      )}
    >
      {icone}
      <span>{item.rotulo}</span>
    </Link>
  );
}
