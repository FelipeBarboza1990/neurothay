import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { EditorChips } from "@/components/ui/editor-chips";
import { violacoesAxe } from "@/tests/acessibilidade";

function Exemplo() {
  const [valores, setValores] = useState<string[]>(["CAA"]);
  return (
    <EditorChips rotulo="Recursos" nomeItem="recurso" valores={valores} aoMudar={setValores} />
  );
}

describe("EditorChips", () => {
  it("Enter adiciona, ignora repetido (sem diferenciar maiúsculas) e remove pelo botão nomeado", async () => {
    const usuario = userEvent.setup();
    const { container } = render(<Exemplo />);
    const entrada = screen.getByLabelText("Novo recurso");
    await usuario.type(entrada, "Gestos{Enter}");
    await usuario.type(entrada, "caa{Enter}");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "CAARemover recurso CAA",
      "GestosRemover recurso Gestos",
    ]);
    expect(entrada).toHaveValue("");
    await usuario.click(screen.getByRole("button", { name: "Remover recurso CAA" }));
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent("CAA removido.");
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
