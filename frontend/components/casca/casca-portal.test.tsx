import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { CascaPortal } from "@/components/casca/casca-portal";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, renderComSessao, rotasSessao, usuarioFalso } from "@/tests/api-falsa";

vi.mock("next/navigation", () => ({
  usePathname: () => "/portal",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

describe("CascaPortal", () => {
  it("tem a barra de cinco itens com Início como página atual e o menu da conta", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa(rotasSessao("responsavel", usuarioFalso({ nome: "Mariana" })));
    const { container } = renderComSessao(
      <CascaPortal>
        <h1>Portal dos responsáveis</h1>
      </CascaPortal>,
      api.cliente,
    );

    const barra = screen.getByRole("navigation", { name: "Menu do portal" });
    expect(within(barra).getAllByRole("listitem")).toHaveLength(5);
    expect(within(barra).getByRole("link", { name: "Início" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    const conta = screen.getByRole("button", { name: "Conta" });
    expect(conta).toHaveAttribute("aria-expanded", "false");
    await usuario.click(conta);
    expect(conta).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByText("Mariana")).toBeVisible();
    expect(screen.getByRole("button", { name: "Sair" })).toBeVisible();
    expect(await violacoesAxe(container, "pagina")).toEqual([]);
  });
});
