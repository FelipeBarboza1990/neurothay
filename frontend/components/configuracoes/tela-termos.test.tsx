import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TelaTermos } from "@/components/configuracoes/tela-termos";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { TERMO } from "@/tests/dados-crianca";

vi.mock("next/navigation", () => ({
  usePathname: () => "/configuracoes/termos",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

describe("TelaTermos", () => {
  it("lista versões e publica a próxima, validando versão e texto", async () => {
    const usuario = userEvent.setup();
    let termos = [TERMO];
    const api = criarApiFalsa({
      ...rotasSessao("gestor"),
      "GET /termos-consentimento": () => json({ dados: termos }),
      "POST /termos-consentimento": ({ corpo }) => {
        const novo = { ...TERMO, id: "t2", ...(corpo as object) };
        termos = [novo, { ...TERMO, substituido_em: "2026-03-10T12:00:00Z" }];
        return json(novo, 201);
      },
    });
    const { container } = renderComSessao(<TelaTermos />, api.cliente);
    expect(await screen.findByText("Vigente")).toBeInTheDocument();
    expect(screen.getByLabelText("Versão")).toHaveValue("2");
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.clear(screen.getByLabelText("Versão"));
    await usuario.type(screen.getByLabelText("Versão"), "v2");
    await usuario.type(screen.getByLabelText("Texto do termo"), "curto");
    await usuario.click(screen.getByRole("button", { name: "Publicar versão" }));
    expect(screen.getByLabelText("Versão")).toHaveAccessibleDescription(
      expect.stringContaining("Use números separados por ponto"),
    );
    expect(screen.getByLabelText("Texto do termo")).toHaveAccessibleDescription(
      expect.stringContaining("pelo menos 50 caracteres"),
    );
    expect(api.doCaminho("POST", "/termos-consentimento")).toHaveLength(0);

    await usuario.clear(screen.getByLabelText("Versão"));
    await usuario.type(screen.getByLabelText("Versão"), "2");
    await usuario.type(
      screen.getByLabelText("Texto do termo"),
      " e mais texto para passar dos cinquenta caracteres exigidos.",
    );
    await usuario.click(screen.getByRole("button", { name: "Publicar versão" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Versão 2");
    expect(api.doCaminho("POST", "/termos-consentimento")[0]?.corpo).toMatchObject({
      finalidade: "atendimento_e_prontuario",
      versao: "2",
    });
    await waitFor(() => expect(screen.getByText(/Substituída em/)).toBeInTheDocument());
  });
});
