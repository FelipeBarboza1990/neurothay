import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AbaSessoes } from "@/components/sessoes/aba-sessoes";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { ANA, BRUNO, LUCAS, usuarioNoContexto } from "@/tests/dados-agenda";
import { OBJ_PCT, PLANO_VIGENTE, RESUMO_VIGENTE, sessao } from "@/tests/dados-plano";

vi.mock("next/navigation", () => ({
  usePathname: () => `/criancas/${LUCAS}`,
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const DA_ANA = sessao({ id: "s-ana" });
const DO_BRUNO = sessao({
  id: "s-bruno",
  profissional_id: BRUNO,
  profissional_nome: "Bruno Lima",
  profissao: "terapia_ocupacional",
  realizada_em: "2026-03-06T10:00:00-03:00",
  observacoes: "Vestiu a camiseta com dica verbal.",
});

function renderizar(profissional: string, extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional", usuarioNoContexto("profissional", profissional)),
    [`GET /criancas/${LUCAS}/planos`]: json({ dados: [RESUMO_VIGENTE] }),
    "GET /planos/pl-2": json(PLANO_VIGENTE),
    [`GET /criancas/${LUCAS}/equipe`]: json({ dados: [] }),
    "GET /sessoes": json({ dados: [DA_ANA, DO_BRUNO], paginacao: { proximo_cursor: null } }),
    "GET /sessoes/s-ana": { ...json(DA_ANA), cabecalhos: { etag: '"s1"' } },
    "GET /sessoes/s-bruno": json(DO_BRUNO),
    ...extras,
  });
  return { ...renderComSessao(<AbaSessoes criancaId={LUCAS} />, api.cliente), api };
}

describe("AbaSessoes", () => {
  it("lista as sessões com medidas e filtra por situação na API", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar(ANA);
    const tabela = await screen.findByRole("table", { name: "Sessões registradas" });
    expect(within(tabela).getAllByRole("row")).toHaveLength(3);
    expect(tabela).toHaveTextContent(`${OBJ_PCT.descricao}: 60%`);
    expect(tabela).toHaveTextContent("Terapia ocupacional");
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.selectOptions(screen.getByLabelText("Situação"), "invalidada");
    await waitFor(() =>
      expect(api.doCaminho("GET", "/sessoes").at(-1)?.url.searchParams.get("status")).toBe(
        "invalidada",
      ),
    );
    expect(api.doCaminho("GET", "/sessoes").at(-1)?.url.searchParams.get("crianca_id")).toBe(LUCAS);
  });

  it("quem não é autor vê a sessão finalizada sem editar nem invalidar", async () => {
    const usuario = userEvent.setup();
    renderizar(BRUNO);
    await usuario.click(await screen.findByRole("button", { name: /^Ver sessão de 09\/03/ }));
    const dialogo = await screen.findByRole("dialog", { name: "Sessão" });
    expect(await within(dialogo).findByText("Jogo de turnos")).toBeInTheDocument();
    expect(within(dialogo).queryByRole("button", { name: "Editar" })).not.toBeInTheDocument();
    expect(within(dialogo).queryByRole("button", { name: "Invalidar" })).not.toBeInTheDocument();
    expect(dialogo).toHaveTextContent("Só quem registrou a sessão pode editá-la ou invalidá-la.");
  });

  it("autor edita a sessão finalizada com motivo e If-Match", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar(ANA, {
      "PATCH /sessoes/s-ana": ({ corpo }) => json({ ...DA_ANA, ...(corpo as object) }),
    });
    await usuario.click(await screen.findByRole("button", { name: /^Ver sessão de 09\/03/ }));
    const dialogo = await screen.findByRole("dialog", { name: "Sessão" });
    await usuario.click(await within(dialogo).findByRole("button", { name: "Editar" }));
    const percentual = within(dialogo).getByLabelText(/Percentual nesta sessão/);
    await usuario.clear(percentual);
    await usuario.type(percentual, "70");
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar alterações" }));
    expect(within(dialogo).getByLabelText("Motivo da alteração")).toHaveAccessibleDescription(
      "Explique o motivo da alteração (pelo menos 5 caracteres).",
    );
    expect(api.doCaminho("PATCH", "/sessoes/s-ana")).toHaveLength(0);
    await usuario.type(
      within(dialogo).getByLabelText("Motivo da alteração"),
      "Valor digitado errado",
    );
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar alterações" }));
    expect(await screen.findByText("Sessão atualizada.")).toBeInTheDocument();
    const [patch] = api.doCaminho("PATCH", "/sessoes/s-ana");
    expect(patch?.ifMatch).toBe('"s1"');
    expect(patch?.corpo).toEqual({
      atividades: ["Jogo de turnos"],
      medidas: [{ objetivo_id: OBJ_PCT.id, valor: 70 }],
      observacoes: DA_ANA.observacoes,
      motivo_alteracao: "Valor digitado errado",
    });
  });

  it("autor invalida com motivo", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar(ANA, {
      "POST /sessoes/s-ana/invalidar": ({ corpo }) =>
        json({
          ...DA_ANA,
          status: "invalidada",
          motivo_invalidacao: (corpo as { motivo: string }).motivo,
        }),
    });
    await usuario.click(await screen.findByRole("button", { name: /^Ver sessão de 09\/03/ }));
    const dialogo = await screen.findByRole("dialog", { name: "Sessão" });
    await usuario.click(await within(dialogo).findByRole("button", { name: "Invalidar" }));
    await usuario.type(within(dialogo).getByLabelText("Motivo da invalidação"), "Criança errada");
    await usuario.click(within(dialogo).getByRole("button", { name: "Invalidar sessão" }));
    expect(await screen.findByText(/Sessão invalidada/)).toBeInTheDocument();
    expect(api.doCaminho("POST", "/sessoes/s-ana/invalidar")[0]?.corpo).toEqual({
      motivo: "Criança errada",
    });
    expect(screen.getByRole("table", { name: "Sessões registradas" })).toHaveTextContent(
      "Invalidada",
    );
  });
});
