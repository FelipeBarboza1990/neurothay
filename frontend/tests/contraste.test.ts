// @vitest-environment node
import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

/* Lê os tokens de app/globals.css e confere o contraste (WCAG 2.1) dos pares realmente usados. */
const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const raiz = css.slice(css.indexOf(":root"), css.indexOf("}", css.indexOf(":root")));
const tokens = Object.fromEntries(
  [...raiz.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6});/gi)].map(([, nome, cor]) => [nome, cor]),
);

function luminancia(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const canal = parseInt(hex.slice(i, i + 2), 16) / 255;
    return canal <= 0.03928 ? canal / 12.92 : ((canal + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contraste(frente: string, fundo: string): number {
  const [clara, escura] = [luminancia(frente), luminancia(fundo)].sort((a, b) => b - a) as [
    number,
    number,
  ];
  return (clara + 0.05) / (escura + 0.05);
}

/** [texto, fundo]: texto normal precisa de 4,5:1. */
const PARES_DE_TEXTO: [string, string][] = [
  ["texto", "fundo"],
  ["texto", "superficie"],
  ["texto", "superficie-2"],
  ["texto", "info-suave"],
  ["texto", "neutro-suave"],
  ["texto", "atencao-suave"],
  ["texto", "ok-suave"],
  ["texto", "erro-suave"],
  ["texto-suave", "fundo"],
  ["texto-suave", "superficie"],
  ["texto-suave", "superficie-2"],
  ["texto-suave", "neutro-suave"],
  ["acento-forte", "superficie"],
  ["acento-forte", "fundo"],
  ["acento-forte", "acento-suave"],
  ["acento", "superficie"],
  ["sobre-acento", "acento"],
  ["sobre-acento", "acento-forte"],
  ["ok", "ok-suave"],
  ["atencao", "atencao-suave"],
  ["info", "info-suave"],
  ["erro", "erro-suave"],
  ["erro", "superficie"],
];

/** [elemento, fundo]: bordas de campo e anel de foco precisam de 3:1 (WCAG 1.4.11). */
const PARES_NAO_TEXTUAIS: [string, string][] = [
  ["borda-forte", "superficie"],
  ["foco", "fundo"],
  ["foco", "superficie"],
];

describe("contraste dos tokens", () => {
  it.each(PARES_DE_TEXTO)("%s sobre %s passa em AA (4,5:1)", (frente, fundo) => {
    expect(contraste(tokens[frente] ?? "", tokens[fundo] ?? "")).toBeGreaterThanOrEqual(4.5);
  });

  it.each(PARES_NAO_TEXTUAIS)("%s sobre %s passa em 3:1", (frente, fundo) => {
    expect(contraste(tokens[frente] ?? "", tokens[fundo] ?? "")).toBeGreaterThanOrEqual(3);
  });
});
