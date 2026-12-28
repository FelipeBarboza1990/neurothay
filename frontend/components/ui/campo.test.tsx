import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Campo } from "@/components/ui/campo";
import { violacoesAxe } from "@/tests/acessibilidade";

describe("Campo", () => {
  it("liga o rótulo à entrada", () => {
    render(<Campo rotulo="E-mail" type="email" />);
    expect(screen.getByRole("textbox", { name: "E-mail" })).toHaveAttribute("type", "email");
  });

  it("sem erro, descreve a entrada só pela ajuda e não a marca como inválida", () => {
    render(<Campo rotulo="Nome" ajuda="Como aparece nos relatórios." />);
    const entrada = screen.getByRole("textbox", { name: "Nome" });
    expect(entrada).not.toHaveAttribute("aria-invalid");
    expect(entrada).toHaveAccessibleDescription("Como aparece nos relatórios.");
  });

  it("com erro, marca aria-invalid e descreve pela ajuda e pelo erro, nessa ordem", () => {
    render(
      <Campo
        rotulo="Nome"
        ajuda="Como aparece nos relatórios."
        erro="Informe o nome."
        aria-describedby="dica-externa"
      />,
    );
    const entrada = screen.getByRole("textbox", { name: "Nome" });
    expect(entrada).toHaveAttribute("aria-invalid", "true");
    const ids = entrada.getAttribute("aria-describedby")?.split(" ") ?? [];
    expect(ids).toHaveLength(3);
    expect(ids[0]).toBe("dica-externa");
    expect(document.getElementById(ids[1] ?? "")).toHaveTextContent("Como aparece nos relatórios.");
    expect(document.getElementById(ids[2] ?? "")).toHaveTextContent("Informe o nome.");
  });

  it("dois campos na mesma tela recebem ids distintos", () => {
    render(
      <>
        <Campo rotulo="Senha" type="password" erro="Obrigatória." />
        <Campo rotulo="Confirmação" type="password" erro="Obrigatória." />
      </>,
    );
    const [primeiro, segundo] = document.querySelectorAll("input");
    expect(primeiro?.id).not.toBe(segundo?.id);
    expect(primeiro?.getAttribute("aria-describedby")).not.toBe(
      segundo?.getAttribute("aria-describedby"),
    );
  });

  it("não tem violações de acessibilidade com ajuda e erro", async () => {
    const { container } = render(
      <Campo rotulo="E-mail" type="email" ajuda="O mesmo do convite." erro="E-mail inválido." />,
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
