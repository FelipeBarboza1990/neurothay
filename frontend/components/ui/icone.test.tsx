import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Icone } from "@/components/ui/icone";

describe("Icone", () => {
  it("continua escondido de leitores de tela mesmo se pedirem o contrário", () => {
    const { container } = render(<Icone nome="agenda" aria-hidden={false} />);
    const svg = container.querySelector("svg");
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).toHaveAttribute("focusable", "false");
    expect(svg?.querySelector("rect")).toBeInTheDocument();
  });
});
