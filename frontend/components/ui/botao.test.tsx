import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Botao } from "@/components/ui/botao";
import { violacoesAxe } from "@/tests/acessibilidade";

describe("Botao", () => {
  it("é um botão do tipo button por padrão, para não enviar formulários por engano", () => {
    render(<Botao>Salvar</Botao>);
    expect(screen.getByRole("button", { name: "Salvar" })).toHaveAttribute("type", "button");
  });

  it("com asChild, aplica a aparência ao filho sem criar um <button>", () => {
    render(
      <Botao asChild variante="secundario">
        <a href="/agenda">Ver agenda</a>
      </Botao>,
    );
    const link = screen.getByRole("link", { name: "Ver agenda" });
    expect(link).toHaveAttribute("href", "/agenda");
    expect(link).toHaveClass("border-borda-forte", "min-h-11");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("desativado não dispara a ação", () => {
    render(<Botao disabled>Continuar</Botao>);
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("não tem violações de acessibilidade nas três variantes", async () => {
    const { container } = render(
      <div>
        <Botao>Primário</Botao>
        <Botao variante="secundario">Secundário</Botao>
        <Botao variante="texto" tamanho="pequeno">
          Texto
        </Botao>
      </div>,
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
