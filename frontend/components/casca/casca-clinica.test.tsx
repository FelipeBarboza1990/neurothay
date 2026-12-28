import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { CascaClinica } from "@/components/casca/casca-clinica";
import { violacoesAxe } from "@/tests/acessibilidade";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

function renderizar() {
  return render(
    <CascaClinica perfil="gestor">
      <h1>Fundação</h1>
    </CascaClinica>,
  );
}

describe("CascaClinica", () => {
  it("marca a página atual e mostra telas futuras como 'em breve', sem link", () => {
    renderizar();
    const menu = screen.getByRole("navigation", { name: "Menu principal" });
    expect(within(menu).getByRole("link", { name: "Fundação" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(menu).queryByRole("link", { name: /Agenda/ })).not.toBeInTheDocument();
    expect(within(menu).getByText("Agenda").parentElement).toHaveTextContent("Agendaem breve");
  });

  it("segue o menu do perfil, na ordem do protótipo", () => {
    render(
      <CascaClinica perfil="profissional">
        <p>conteúdo</p>
      </CascaClinica>,
    );
    const menu = screen.getByRole("navigation", { name: "Menu principal" });
    const rotulos = within(menu)
      .getAllByRole("listitem")
      .map((item) => item.textContent);
    expect(rotulos).toEqual([
      "Fundação",
      "Meu diaem breve",
      "Minha agendaem breve",
      "Minhas criançasem breve",
      "Registrar sessãoem breve",
    ]);
  });

  it("o botão Menu abre a gaveta, leva o foco a ela e Esc devolve o foco ao botão", async () => {
    const usuario = userEvent.setup();
    renderizar();
    const botao = screen.getByRole("button", { name: "Menu" });
    const lateral = screen.getByRole("complementary", { name: "Navegação" });
    expect(botao).toHaveAttribute("aria-expanded", "false");
    expect(botao).toHaveAttribute("aria-controls", lateral.id);

    await usuario.click(botao);
    expect(botao).toHaveAttribute("aria-expanded", "true");
    expect(lateral).toHaveAttribute("data-aberta", "true");
    expect(lateral).toContainElement(document.activeElement as HTMLElement);

    await usuario.keyboard("{Escape}");
    expect(botao).toHaveAttribute("aria-expanded", "false");
    expect(botao).toHaveFocus();
  });

  it("não tem violações de acessibilidade na página", async () => {
    const { container } = renderizar();
    expect(await violacoesAxe(container, "pagina")).toEqual([]);
  });
});
