import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { Aba, Abas, ListaAbas, PainelAba } from "@/components/ui/abas";

function Exemplo({ inicial = "visao" }: { inicial?: string }) {
  return (
    <Abas defaultValue={inicial}>
      <ListaAbas aria-label="Seções do perfil">
        <Aba value="visao">Visão geral</Aba>
        <Aba value="plano">Plano</Aba>
        <Aba value="sessoes">Sessões</Aba>
      </ListaAbas>
      <PainelAba value="visao">Resumo</PainelAba>
      <PainelAba value="plano">Objetivos</PainelAba>
      <PainelAba value="sessoes">Histórico</PainelAba>
    </Abas>
  );
}

describe("Abas", () => {
  it("setas, Home e End movem a seleção e trocam o painel", async () => {
    const usuario = userEvent.setup();
    render(<Exemplo />);
    const visao = screen.getByRole("tab", { name: "Visão geral" });
    expect(visao).toHaveAttribute("aria-selected", "true");

    await usuario.click(visao);
    await usuario.keyboard("{ArrowRight}");
    const plano = screen.getByRole("tab", { name: "Plano" });
    expect(plano).toHaveFocus();
    expect(plano).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Objetivos");

    await usuario.keyboard("{End}");
    expect(screen.getByRole("tab", { name: "Sessões" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Histórico");

    await usuario.keyboard("{Home}");
    expect(visao).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveAccessibleName("Visão geral");
  });

  it("Tab entra na lista pela aba selecionada", async () => {
    const usuario = userEvent.setup();
    render(<Exemplo inicial="plano" />);
    await usuario.tab();
    expect(screen.getByRole("tab", { name: "Plano" })).toHaveFocus();
  });
});
