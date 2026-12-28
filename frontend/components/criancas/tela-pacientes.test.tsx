import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TelaPacientes } from "@/components/criancas/tela-pacientes";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, problema, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { CRIANCA } from "@/tests/dados-crianca";

const roteador = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/pacientes",
  useRouter: () => roteador,
}));

function renderizar(perfil: string, extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao(perfil),
    "GET /criancas": json({ dados: [CRIANCA], paginacao: { proximo_cursor: null } }),
    ...extras,
  });
  return { ...renderComSessao(<TelaPacientes />, api.cliente), api };
}

describe("TelaPacientes", () => {
  it("lista com link para o perfil e busca por nome ou CPF (CPF vai só com dígitos)", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar("recepcao");
    const tabela = await screen.findByRole("table", { name: "Crianças" });
    expect(within(tabela).getByRole("link", { name: "Lucas Ferreira" })).toHaveAttribute(
      "href",
      `/criancas/${CRIANCA.id}`,
    );
    expect(
      api.chamadas.find((c) => c.caminho === "/criancas")?.url.searchParams.get("status"),
    ).toBe("ativa");
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.type(screen.getByLabelText("Nome ou CPF"), "a");
    await usuario.click(screen.getByRole("button", { name: "Buscar" }));
    expect(screen.getByLabelText("Nome ou CPF")).toHaveAccessibleDescription(
      expect.stringContaining("Digite pelo menos 2 letras"),
    );
    await usuario.clear(screen.getByLabelText("Nome ou CPF"));
    await usuario.type(screen.getByLabelText("Nome ou CPF"), "123.456.789-09");
    await usuario.selectOptions(screen.getByLabelText("Situação"), "");
    await usuario.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() => {
      const ultima = api.doCaminho("GET", "/criancas").at(-1);
      expect(ultima?.url.searchParams.get("busca")).toBe("12345678909");
      expect(ultima?.url.searchParams.has("status")).toBe(false);
    });
  });

  it("recepção cadastra criança: valida, envia e abre o perfil", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar("recepcao", {
      "POST /criancas": ({ corpo }) => json({ ...CRIANCA, id: "nova", ...(corpo as object) }, 201),
    });
    await usuario.click(await screen.findByRole("button", { name: "Nova criança" }));
    const dialogo = screen.getByRole("dialog", { name: "Nova criança" });
    expect(within(dialogo).getByLabelText("Nome completo")).toHaveFocus();
    await usuario.click(within(dialogo).getByRole("button", { name: "Cadastrar criança" }));
    expect(within(dialogo).getByLabelText("Nome completo")).toHaveAccessibleDescription(
      "Informe o nome.",
    );
    expect(within(dialogo).getByLabelText("Data de nascimento")).toHaveAccessibleDescription(
      "Informe a data de nascimento.",
    );
    await waitFor(() => expect(within(dialogo).getByLabelText("Nome completo")).toHaveFocus());
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.type(within(dialogo).getByLabelText("Nome completo"), "Bia Santos");
    await usuario.type(within(dialogo).getByLabelText("Data de nascimento"), "2020-05-02");
    await usuario.type(within(dialogo).getByLabelText("CPF (opcional)"), "123");
    await usuario.click(within(dialogo).getByRole("button", { name: "Cadastrar criança" }));
    expect(within(dialogo).getByLabelText("CPF (opcional)")).toHaveAccessibleDescription(
      expect.stringContaining("O CPF tem 11 dígitos."),
    );
    await usuario.clear(within(dialogo).getByLabelText("CPF (opcional)"));
    await usuario.click(within(dialogo).getByRole("button", { name: "Cadastrar criança" }));

    await waitFor(() => expect(roteador.push).toHaveBeenCalledWith("/criancas/nova"));
    expect(api.doCaminho("POST", "/criancas")[0]?.corpo).toEqual({
      nome: "Bia Santos",
      data_nascimento: "2020-05-02",
    });
  });

  it("erro de validação da API aparece no campo", async () => {
    const usuario = userEvent.setup();
    renderizar("gestor", {
      "POST /criancas": problema(422, "validacao", {
        erros: [{ campo: "cpf", mensagem: "CPF inválido." }],
      }),
    });
    await usuario.click(await screen.findByRole("button", { name: "Nova criança" }));
    const dialogo = screen.getByRole("dialog");
    await usuario.type(within(dialogo).getByLabelText("Nome completo"), "Bia Santos");
    await usuario.type(within(dialogo).getByLabelText("Data de nascimento"), "2020-05-02");
    await usuario.type(within(dialogo).getByLabelText("CPF (opcional)"), "11111111111");
    await usuario.click(within(dialogo).getByRole("button", { name: "Cadastrar criança" }));
    expect(await within(dialogo).findByText("CPF inválido.")).toBeInTheDocument();
  });

  it("profissional vê 'Minhas crianças' sem botão de cadastro", async () => {
    renderizar("profissional");
    expect(await screen.findByRole("heading", { name: "Minhas crianças" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nova criança" })).not.toBeInTheDocument();
  });
});
