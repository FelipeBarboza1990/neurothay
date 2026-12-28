import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CascaPortal } from "@/components/casca/casca-portal";
import { violacoesAxe } from "@/tests/acessibilidade";

vi.mock("next/navigation", () => ({ usePathname: () => "/portal" }));

describe("CascaPortal", () => {
  it("tem a barra de cinco itens com Início como página atual", async () => {
    const { container } = render(
      <CascaPortal>
        <h1>Portal dos responsáveis</h1>
      </CascaPortal>,
    );
    const barra = screen.getByRole("navigation", { name: "Menu do portal" });
    expect(within(barra).getAllByRole("listitem")).toHaveLength(5);
    expect(within(barra).getByRole("link", { name: "Início" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(await violacoesAxe(container, "pagina")).toEqual([]);
  });
});
