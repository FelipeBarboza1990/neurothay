/** Tempo máximo de espera pela API antes de considerá-la fora do ar. */
export const TEMPO_LIMITE_MS = 3000;

/** Resultado de `GET /v1/saude/pronto`, já interpretado para a tela. */
export type ResultadoProntidao =
  | { api: "ok"; banco: "ok" }
  | { api: "ok"; banco: "erro"; detalhe: string }
  | { api: "erro"; motivo: "tempo-esgotado" | "sem-conexao" | "resposta-inesperada" };

const DETALHE_PADRAO = "O banco de dados não respondeu à consulta de teste.";

function ehObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === "object" && valor !== null;
}

/**
 * Consulta a prontidão da API (que testa o banco com `SELECT 1`). Nunca lança erro:
 * falha de rede, tempo esgotado ou resposta fora do contrato viram um resultado de erro.
 * O 503 segue o RFC 9457 (`application/problem+json`).
 */
export async function consultarProntidao(
  urlBase: string,
  tempoLimiteMs: number = TEMPO_LIMITE_MS,
): Promise<ResultadoProntidao> {
  const url = `${urlBase.replace(/\/+$/, "")}/v1/saude/pronto`;
  try {
    const resposta = await fetch(url, {
      cache: "no-store",
      headers: { accept: "application/json, application/problem+json" },
      signal: AbortSignal.timeout(tempoLimiteMs),
    });
    const tipo = resposta.headers.get("content-type") ?? "";

    if (resposta.status === 503 && tipo.includes("application/problem+json")) {
      const problema: unknown = await resposta.json();
      const detalhe = ehObjeto(problema)
        ? [problema.detail, problema.title].find(
            (texto): texto is string => typeof texto === "string",
          )
        : undefined;
      return { api: "ok", banco: "erro", detalhe: detalhe ?? DETALHE_PADRAO };
    }

    if (resposta.ok && tipo.includes("application/json")) {
      const corpo: unknown = await resposta.json();
      if (ehObjeto(corpo) && corpo.status === "ok" && corpo.banco === "ok") {
        return { api: "ok", banco: "ok" };
      }
    }
    return { api: "erro", motivo: "resposta-inesperada" };
  } catch (erro) {
    if (ehObjeto(erro) && erro.name === "TimeoutError") {
      return { api: "erro", motivo: "tempo-esgotado" };
    }
    if (erro instanceof SyntaxError) {
      return { api: "erro", motivo: "resposta-inesperada" };
    }
    return { api: "erro", motivo: "sem-conexao" };
  }
}
