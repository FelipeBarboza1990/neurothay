import { useId, type ComponentProps, type ReactNode } from "react";

import { cn } from "@/lib/utils";

type PropsCaixa = Omit<ComponentProps<"input">, "type" | "children"> & {
  rotulo: ReactNode;
  /** Explicação curta abaixo do rótulo, ligada por `aria-describedby`. */
  ajuda?: ReactNode;
};

/** Caixa de marcação com rótulo clicável e área de toque de 44px. */
export function CaixaMarcacao({ rotulo, ajuda, id, className, ...props }: PropsCaixa) {
  const gerado = useId();
  const idCampo = id ?? `caixa-${gerado}`;
  const idAjuda = ajuda ? `${idCampo}-ajuda` : undefined;
  return (
    <div className={cn("flex items-start gap-3", className)}>
      <input
        id={idCampo}
        type="checkbox"
        aria-describedby={idAjuda}
        className="mt-[0.2rem] size-5 flex-none cursor-pointer accent-acento"
        {...props}
      />
      <div className="grid gap-[0.15rem]">
        <label htmlFor={idCampo} className="min-h-6 cursor-pointer font-semibold">
          {rotulo}
        </label>
        {ajuda ? (
          <p id={idAjuda} className="text-pequeno text-texto-suave">
            {ajuda}
          </p>
        ) : null}
      </div>
    </div>
  );
}
