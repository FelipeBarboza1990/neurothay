import type { ReactElement, SVGProps } from "react";

import { cn } from "@/lib/utils";

/* Desenhos de traço simples reaproveitados do protótipo (prototipo/assets/app.js, ICONES). */
const ICONES = {
  inicio: (
    <>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5 9.5V21h14V9.5" />
      <path d="M10 21v-6h4v6" />
    </>
  ),
  agenda: (
    <>
      <rect x="3" y="4.5" width="18" height="16" rx="2" />
      <path d="M3 9.5h18M8 2.5v4M16 2.5v4" />
    </>
  ),
  pessoas: (
    <>
      <circle cx="9" cy="8" r="3.5" />
      <path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6" />
      <path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2c2 .7 3.5 2.8 3.5 5.8" />
    </>
  ),
  pessoa: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7" />
    </>
  ),
  cracha: (
    <>
      <rect x="3" y="5" width="18" height="15" rx="2" />
      <circle cx="9" cy="11.5" r="2.5" />
      <path d="M5.5 17c.6-1.6 2-2.5 3.5-2.5s2.9.9 3.5 2.5M15 10h3.5M15 13.5h3.5" />
    </>
  ),
  grafico: (
    <>
      <path d="M3 3v18h18" />
      <path d="m7 15 4-4 3 3 5-6" />
    </>
  ),
  documento: (
    <>
      <path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z" />
      <path d="M14 3v5h5M9 13h6M9 17h6" />
    </>
  ),
  ajustes: (
    <>
      <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12" />
      <circle cx="16" cy="6" r="2" />
      <circle cx="10" cy="12" r="2" />
      <circle cx="18" cy="18" r="2" />
    </>
  ),
  registrar: (
    <>
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" />
    </>
  ),
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  x: <path d="M6 6l12 12M18 6 6 18" />,
  relogio: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  alerta: (
    <>
      <path d="M12 3.5 2.5 20h19z" />
      <path d="M12 10v4.5M12 17.2v.01" />
    </>
  ),
  info: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v6M12 7.6v.01" />
    </>
  ),
  mensagem: <path d="M4 5h16v11H9l-5 4z" />,
  tarefas: <path d="m3.5 6.5 2 2 3.5-3.5M3.5 16.5l2 2 3.5-3.5M13 7h8M13 17h8" />,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  sair: (
    <>
      <path d="M14 4h5v16h-5" />
      <path d="M10 16l-4-4 4-4M6 12h11" />
    </>
  ),
  baixar: <path d="M12 3.5v11.5M7 10.5l5 5 5-5M4.5 20.5h15" />,
  cadeado: (
    <>
      <rect x="4.5" y="10.5" width="15" height="10" rx="2" />
      <path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
    </>
  ),
  mais: <path d="M12 5v14M5 12h14" />,
  alvo: (
    <>
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="12" r="5" />
      <circle cx="12" cy="12" r="1.2" />
    </>
  ),
  sala: <path d="M5 21V4h11v17M3 21h18M13 12.5v.01" />,
  seta: <path d="m9 5 7 7-7 7" />,
  escudo: (
    <>
      <path d="M12 3 4.5 6v5.5c0 4.6 3.2 8.3 7.5 9.5 4.3-1.2 7.5-4.9 7.5-9.5V6z" />
      <path d="m9 12 2.2 2.2L15.5 10" />
    </>
  ),
  olho: (
    <>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
  casa: (
    <>
      <path d="M4 11 12 4l8 7" />
      <path d="M6 10v10h12V10" />
      <path d="M12 20v-4" />
      <circle cx="12" cy="13" r="1.5" />
    </>
  ),
  falta: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M8 12h8" />
    </>
  ),
  enviar: <path d="M21 3 10 14M21 3l-7 18-4-7-7-4z" />,
} satisfies Record<string, ReactElement>;

export type NomeIcone = keyof typeof ICONES;

type PropsIcone = Omit<SVGProps<SVGSVGElement>, "children"> & {
  nome: NomeIcone;
  /** `grande` = 1,5rem (barras inferiores, atalhos); padrão = 1,25em, acompanha o texto. */
  tamanho?: "padrao" | "grande";
};

/**
 * Ícone decorativo do design system. É sempre `aria-hidden`: quem usa
 * precisa colocar um texto visível ao lado, porque o ícone sozinho não comunica nada.
 */
export function Icone({ nome, tamanho = "padrao", className, ...props }: PropsIcone) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      {...props}
      aria-hidden="true"
      focusable="false"
      className={cn(
        "flex-none",
        tamanho === "grande" ? "size-6" : "size-[1.25em] align-[-0.25em]",
        className,
      )}
    >
      {ICONES[nome]}
    </svg>
  );
}
