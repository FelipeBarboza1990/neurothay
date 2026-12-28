import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Selo } from "@/components/ui/selo";

describe("Selo", () => {
  it("comunica o status pelo texto, com ícone apenas decorativo", () => {
    render(
      <Selo variante="ok" icone="check">
        Realizada
      </Selo>,
    );
    const selo = screen.getByText("Realizada");
    expect(selo).toHaveClass("bg-ok-suave", "text-ok");
    expect(selo.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
});
