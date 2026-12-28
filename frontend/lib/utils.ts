import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/* Ensina ao tailwind-merge os tokens próprios de app/globals.css; sem isso,
   `text-pequeno` (tamanho) e `text-texto-suave` (cor) seriam tratados como conflito. */
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: ["corpo", "botao", "pequeno", "mini", "barra", "marca", "titulo", "subtitulo"],
      "font-weight": ["forte"],
      radius: ["cartao", "controle"],
      shadow: ["cartao", "gaveta"],
    },
  },
});

/** Junta classes condicionais e resolve conflitos do Tailwind (convenção do shadcn/ui). */
export function cn(...entradas: ClassValue[]): string {
  return twMerge(clsx(entradas));
}
