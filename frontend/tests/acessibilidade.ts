import { configureAxe } from "vitest-axe";

/* O jsdom não desenha (sem canvas), então o axe não mede contraste aqui:
   o contraste dos tokens é verificado em tests/contraste.test.ts. */
const semContraste = { "color-contrast": { enabled: false } };
/* A regra "region" avalia a página inteira; em componente isolado ela não se aplica. */
const axeComponente = configureAxe({ rules: { ...semContraste, region: { enabled: false } } });
const axePagina = configureAxe({ rules: semContraste });

/**
 * Roda o axe-core e devolve as violações em texto curto (regra, ajuda e alvos),
 * para que `expect(...).toEqual([])` mostre exatamente o que falhou.
 */
export async function violacoesAxe(
  elemento: Element,
  escopo: "componente" | "pagina" = "componente",
): Promise<string[]> {
  const resultado = await (escopo === "pagina" ? axePagina : axeComponente)(elemento);
  return resultado.violations.map(
    (violacao) =>
      `${violacao.id}: ${violacao.help} (${violacao.nodes.map((no) => no.target.join(" ")).join(", ")})`,
  );
}
