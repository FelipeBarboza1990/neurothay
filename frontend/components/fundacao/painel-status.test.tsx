import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PainelStatus } from "@/components/fundacao/painel-status";
import { consultarProntidao } from "@/lib/saude";
import { violacoesAxe } from "@/tests/acessibilidade";

async function renderizarCom(fetchFalso: typeof fetch) {
  vi.stubGlobal("fetch", fetchFalso);
  const resultado = await consultarProntidao("http://api:8000");
  return render(<PainelStatus resultado={resultado} />);
}

describe("PainelStatus", () => {
  it("mostra API no ar e banco conectado quando a prontidão responde ok", async () => {
    const { container } = await renderizarCom(
      vi.fn<typeof fetch>().mockResolvedValue(Response.json({ status: "ok", banco: "ok" })),
    );
    expect(screen.getByText("No ar")).toBeInTheDocument();
    expect(screen.getByText("Conectado")).toBeInTheDocument();
    expect(screen.getByText("Tudo certo")).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("mostra banco indisponível com o detalhe quando a API devolve 503", async () => {
    await renderizarCom(
      vi.fn<typeof fetch>().mockResolvedValue(
        new Response(JSON.stringify({ title: "Indisponível", status: 503, detail: "Sem banco." }), {
          status: 503,
          headers: { "content-type": "application/problem+json" },
        }),
      ),
    );
    expect(screen.getByText("No ar")).toBeInTheDocument();
    expect(screen.getByText("Indisponível")).toBeInTheDocument();
    expect(screen.getByText(/Sem banco\./)).toBeInTheDocument();
  });

  it("mostra API fora do ar e banco não verificado quando a API não responde", async () => {
    const { container } = await renderizarCom(
      vi.fn<typeof fetch>().mockRejectedValue(new TypeError("fetch failed")),
    );
    expect(screen.getByText("Fora do ar")).toBeInTheDocument();
    expect(screen.getByText("Não verificado")).toBeInTheDocument();
    expect(screen.getByText("API fora do ar")).toBeInTheDocument();
    expect(screen.getByText(/Não foi possível conectar à API\./)).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
