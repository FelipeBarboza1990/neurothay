import { describe, expect, it, vi } from "vitest";

import { consultarProntidao } from "@/lib/saude";

function responder(corpo: unknown, status: number, tipo: string) {
  return vi
    .fn<typeof fetch>()
    .mockResolvedValue(
      new Response(JSON.stringify(corpo), { status, headers: { "content-type": tipo } }),
    );
}

describe("consultarProntidao", () => {
  it("API e banco ok quando a resposta segue o contrato", async () => {
    const fetchFalso = responder({ status: "ok", banco: "ok" }, 200, "application/json");
    vi.stubGlobal("fetch", fetchFalso);
    await expect(consultarProntidao("http://api:8000/")).resolves.toEqual({
      api: "ok",
      banco: "ok",
    });
    expect(fetchFalso).toHaveBeenCalledWith(
      "http://api:8000/v1/saude/pronto",
      expect.objectContaining({ cache: "no-store" }),
    );
  });

  it("503 em problem+json: API no ar, banco com erro e o detalhe do problema", async () => {
    vi.stubGlobal(
      "fetch",
      responder(
        { type: "about:blank", title: "Serviço indisponível", status: 503, detail: "Banco fora." },
        503,
        "application/problem+json",
      ),
    );
    await expect(consultarProntidao("http://api:8000")).resolves.toEqual({
      api: "ok",
      banco: "erro",
      detalhe: "Banco fora.",
    });
  });

  it("200 fora do contrato vira resposta inesperada", async () => {
    vi.stubGlobal("fetch", responder({ status: "ok" }, 200, "application/json"));
    await expect(consultarProntidao("http://api:8000")).resolves.toEqual({
      api: "erro",
      motivo: "resposta-inesperada",
    });
  });

  it("falha de rede vira sem conexão", async () => {
    vi.stubGlobal("fetch", vi.fn<typeof fetch>().mockRejectedValue(new TypeError("fetch failed")));
    await expect(consultarProntidao("http://api:8000")).resolves.toEqual({
      api: "erro",
      motivo: "sem-conexao",
    });
  });

  it("estouro do tempo limite vira tempo esgotado", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>((_url, opcoes) => {
        const sinal = opcoes?.signal;
        return new Promise((_resolver, rejeitar) => {
          sinal?.addEventListener("abort", () => rejeitar(sinal.reason));
        });
      }),
    );
    await expect(consultarProntidao("http://api:8000", 10)).resolves.toEqual({
      api: "erro",
      motivo: "tempo-esgotado",
    });
  });
});
