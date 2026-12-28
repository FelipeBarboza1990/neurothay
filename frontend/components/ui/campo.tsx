import { useId, type ComponentProps, type ReactNode } from "react";

import { Icone } from "@/components/ui/icone";
import { cn } from "@/lib/utils";

type PropsCampo = Omit<ComponentProps<"input">, "children"> & {
  /** Rótulo visível, sempre presente (placeholder não substitui rótulo). */
  rotulo: ReactNode;
  /** Texto de apoio abaixo do campo, ligado por `aria-describedby`. */
  ajuda?: ReactNode;
  /** Mensagem de erro; quando presente, marca o campo com `aria-invalid`. */
  erro?: ReactNode;
};

/**
 * Campo de formulário: rótulo + entrada + ajuda + erro, com `aria-describedby`
 * apontando para a ajuda e o erro, nessa ordem.
 */
export function Campo({
  rotulo,
  ajuda,
  erro,
  id,
  className,
  "aria-describedby": descritoPorExterno,
  ...props
}: PropsCampo) {
  const gerado = useId();
  const idCampo = id ?? `campo-${gerado}`;
  const idAjuda = ajuda ? `${idCampo}-ajuda` : undefined;
  const idErro = erro ? `${idCampo}-erro` : undefined;
  const descritoPor = [descritoPorExterno, idAjuda, idErro].filter(Boolean).join(" ") || undefined;

  return (
    <div className="grid gap-[0.4rem]">
      <label htmlFor={idCampo} className="font-semibold">
        {rotulo}
      </label>
      <input
        id={idCampo}
        aria-invalid={erro ? true : undefined}
        aria-describedby={descritoPor}
        className={cn(
          "min-h-[46px] w-full rounded-controle border border-borda-forte bg-superficie px-[0.8rem] py-[0.6rem] text-texto",
          "focus-visible:border-foco focus-visible:outline-offset-0",
          "aria-invalid:border-erro",
          "disabled:cursor-not-allowed disabled:bg-superficie-2",
          className,
        )}
        {...props}
      />
      {ajuda ? (
        <p id={idAjuda} className="text-pequeno text-texto-suave">
          {ajuda}
        </p>
      ) : null}
      {erro ? (
        <p id={idErro} className="flex items-start gap-2 text-pequeno font-semibold text-erro">
          <Icone nome="alerta" className="mt-[0.1rem]" />
          <span>{erro}</span>
        </p>
      ) : null}
    </div>
  );
}
