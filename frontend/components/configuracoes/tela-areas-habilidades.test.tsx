import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TelaAreasHabilidades } from "@/components/configuracoes/tela-areas-habilidades";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, problema, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { AREAS, AUTONOMIA, COMUNICACAO, HABILIDADES } from "@/tests/dados-plano";

vi.mock("next/navigation", () => ({
  usePathname: () => "/configuracoes/areas-habilidades",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function renderizar(extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional"),
    "GET /areas": json({ dados: AREAS }),
    "GET /habilidades": json({ dados: HABILIDADES }),
    ...extras,
  });
  return { ...renderComSessao(<TelaAreasHabilidades />, api.cliente), api };
}

describe("TelaAreasHabilidades", () => {
  it("cria área validando o nome e mostra o conflito da API", async () => {
    const usuario = userEvent.setup();
    let nomes = 0;
    const { api, container } = renderizar({
      "POST /areas": ({ corpo }) => {
        nomes += 1;
        return nomes === 1
          ? problema(409, "conflito", { detail: "Já existe uma área com este nome." })
          : json({ id: "nova", ativa: true, ...(corpo as object) }, 201);
      },
    });
    const areas = await screen.findByRole("table", { name: "Áreas de desenvolvimento" });
    expect(within(areas).getAllByRole("row")).toHaveLength(3);
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.click(screen.getByRole("button", { name: "Criar área" }));
    expect(screen.getByLabelText("Nova área")).toHaveAccessibleDescription(
      "Informe o nome da área.",
    );
    await usuario.type(screen.getByLabelText("Nova área"), "Comunicação");
    await usuario.click(screen.getByRole("button", { name: "Criar área" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Já existe uma área com este nome.");
    await usuario.clear(screen.getByLabelText("Nova área"));
    await usuario.type(screen.getByLabelText("Nova área"), "Regulação");
    await usuario.click(screen.getByRole("button", { name: "Criar área" }));
    expect(await screen.findByText("Área criada: Regulação.")).toBeInTheDocument();
    expect(within(areas).getAllByRole("row")).toHaveLength(4);
    expect(api.doCaminho("POST", "/areas").map((c) => c.corpo)).toEqual([
      { nome: "Comunicação" },
      { nome: "Regulação" },
    ]);
  });

  it("cria habilidade na área escolhida, filtra por área e desativa", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "POST /habilidades": ({ corpo }) =>
        json({ id: "hb-nova", ativa: true, descricao: null, ...(corpo as object) }, 201),
      [`PATCH /habilidades/${HABILIDADES[0]?.id}`]: ({ corpo }) =>
        json({ ...HABILIDADES[0], ...(corpo as object) }),
    });
    const tabela = await screen.findByRole("table", { name: "Habilidades" });
    await usuario.selectOptions(screen.getByLabelText("Filtrar por área"), AUTONOMIA);
    expect(within(tabela).getAllByRole("row")).toHaveLength(2);
    await usuario.selectOptions(screen.getByLabelText("Filtrar por área"), "");

    await usuario.click(screen.getByRole("button", { name: "Nova habilidade" }));
    const dialogo = screen.getByRole("dialog", { name: "Nova habilidade" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar habilidade" }));
    expect(within(dialogo).getByLabelText("Área")).toHaveAccessibleDescription("Escolha a área.");
    await usuario.selectOptions(within(dialogo).getByLabelText("Área"), COMUNICACAO);
    await usuario.type(within(dialogo).getByLabelText("Nome da habilidade"), "Esperar a vez");
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar habilidade" }));
    expect(await screen.findByText("Habilidade criada: Esperar a vez.")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/habilidades")[0]?.corpo).toEqual({
      area_id: COMUNICACAO,
      nome: "Esperar a vez",
      descricao: "",
    });

    await usuario.click(screen.getByRole("button", { name: "Desativar Pedir ajuda" }));
    await waitFor(() =>
      expect(api.doCaminho("PATCH", `/habilidades/${HABILIDADES[0]?.id}`)[0]?.corpo).toEqual({
        ativa: false,
      }),
    );
    expect(await screen.findByText("Habilidade desativada: Pedir ajuda.")).toBeInTheDocument();
  });
});
