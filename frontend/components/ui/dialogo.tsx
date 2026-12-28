"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";

import { cn } from "@/lib/utils";

const FOCAVEIS =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

type PropsDialogo = {
  aberto: boolean;
  titulo: string;
  descricao?: ReactNode;
  /** Fecha sem confirmar (Esc, clique fora, botão Cancelar). */
  aoFechar: () => void;
  children: ReactNode;
  /** `alertdialog` para confirmações de ações com efeito. */
  papel?: "dialog" | "alertdialog";
  className?: string;
};

/**
 * Diálogo modal acessível: foco vai para o primeiro campo (ou botão) ao abrir, fica preso
 * dentro enquanto aberto (Tab e Shift+Tab circulam), Esc fecha e o foco volta para quem abriu.
 */
export function Dialogo({
  aberto,
  titulo,
  descricao,
  aoFechar,
  children,
  papel = "dialog",
  className,
}: PropsDialogo) {
  const idTitulo = useId();
  const idDescricao = useId();
  const caixa = useRef<HTMLDivElement>(null);
  const fechar = useRef(aoFechar);

  useEffect(() => {
    fechar.current = aoFechar;
  }, [aoFechar]);

  useEffect(() => {
    if (!aberto) return;
    const anterior = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const elemento = caixa.current;
    const focaveis = () => [...(elemento?.querySelectorAll<HTMLElement>(FOCAVEIS) ?? [])];
    (elemento?.querySelector<HTMLElement>("[data-foco-inicial]") ?? focaveis()[0])?.focus();

    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === "Escape") {
        evento.preventDefault();
        fechar.current();
        return;
      }
      if (evento.key !== "Tab") return;
      const lista = focaveis();
      const primeiro = lista[0];
      const ultimo = lista.at(-1);
      if (!primeiro || !ultimo) return;
      if (evento.shiftKey && document.activeElement === primeiro) {
        evento.preventDefault();
        ultimo.focus();
      } else if (!evento.shiftKey && document.activeElement === ultimo) {
        evento.preventDefault();
        primeiro.focus();
      }
    }
    document.addEventListener("keydown", aoTeclar);
    return () => {
      document.removeEventListener("keydown", aoTeclar);
      if (anterior?.isConnected) anterior.focus();
    };
  }, [aberto]);

  if (!aberto) return null;
  return (
    <div
      className="fixed inset-0 z-[60] grid place-items-center bg-texto/40 p-4"
      onMouseDown={(evento) => {
        if (evento.target === evento.currentTarget) aoFechar();
      }}
    >
      <div
        ref={caixa}
        role={papel}
        aria-modal="true"
        aria-labelledby={idTitulo}
        aria-describedby={descricao ? idDescricao : undefined}
        className={cn(
          "grid max-h-[calc(100vh-2rem)] w-full max-w-[36rem] gap-4 overflow-y-auto rounded-cartao border border-borda bg-superficie p-6 shadow-gaveta",
          className,
        )}
      >
        <h2 id={idTitulo} className="text-[1.25rem]">
          {titulo}
        </h2>
        {descricao ? (
          <div id={idDescricao} className="text-texto-suave">
            {descricao}
          </div>
        ) : null}
        {children}
      </div>
    </div>
  );
}
