import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Cartao, TituloCartao } from "@/components/ui/cartao";

describe("Cartao", () => {
  it("com asChild, vira a seção do filho e mantém o título como cabeçalho", () => {
    render(
      <Cartao asChild variante="plano">
        <section aria-labelledby="t">
          <TituloCartao id="t">Próximas sessões</TituloCartao>
        </section>
      </Cartao>,
    );
    const secao = screen.getByRole("region", { name: "Próximas sessões" });
    expect(secao).toHaveClass("rounded-cartao", "bg-superficie-2");
    expect(secao).not.toHaveClass("shadow-cartao");
    expect(screen.getByRole("heading", { level: 2, name: "Próximas sessões" })).toBeInTheDocument();
  });
});
