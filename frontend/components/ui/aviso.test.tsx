import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Aviso } from "@/components/ui/aviso";
import { violacoesAxe } from "@/tests/acessibilidade";

describe("Aviso", () => {
  it("mostra título e texto, com o ícone escondido de leitores de tela", () => {
    const { container } = render(
      <Aviso variante="atencao" titulo="Atenção" role="alert">
        <p>Confira os dados.</p>
      </Aviso>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("AtençãoConfira os dados.");
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("não tem violações de acessibilidade em nenhuma variante", async () => {
    const { container } = render(
      <div>
        {(["info", "neutro", "atencao", "ok", "erro"] as const).map((variante) => (
          <Aviso key={variante} variante={variante} titulo={variante}>
            <p>Mensagem {variante}</p>
          </Aviso>
        ))}
      </div>,
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
