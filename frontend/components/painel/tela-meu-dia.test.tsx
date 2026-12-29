import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TelaMeuDia } from "@/components/painel/tela-meu-dia";
import type { MeuDia } from "@/lib/api/tipos";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { AGORA, ANA, HELENA, SALAS, agendamento, usuarioNoContexto } from "@/tests/dados-agenda";

vi.mock("next/navigation", () => ({
  usePathname: () => "/meu-dia",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: AGORA });
});
afterEach(() => {
  vi.useRealTimers();
});

const PAINEL: MeuDia = {
  atendimentos_hoje: [
    agendamento({
      id: "h1",
      status: "realizado",
      inicio: "2026-03-10T08:00:00-03:00",
      fim: "2026-03-10T08:50:00-03:00",
    }),
    agendamento({
      id: "h2",
      crianca: { id: HELENA, nome: "Helena M." },
      inicio: "2026-03-10T10:00:00-03:00",
      fim: "2026-03-10T10:50:00-03:00",
    }),
    agendamento({
      id: "h3",
      inicio: "2026-03-10T14:00:00-03:00",
      fim: "2026-03-10T14:50:00-03:00",
    }),
  ],
  sessoes_pendentes: [
    agendamento({
      id: "p1",
      inicio: "2026-03-09T16:00:00-03:00",
      fim: "2026-03-09T16:50:00-03:00",
      status: "realizado",
    }),
  ],
  planos_revisao_vencida: [
    {
      crianca_id: HELENA,
      crianca_nome: "Helena M.",
      plano_id: "pl-1",
      data_proxima_revisao: "2026-03-09",
    },
  ],
};

function renderizar(extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional", usuarioNoContexto("profissional", ANA)),
    "GET /painel/meu-dia": json(PAINEL),
    "GET /salas": json({ dados: SALAS }),
    ...extras,
  });
  return { ...renderComSessao(<TelaMeuDia />, api.cliente), api };
}

describe("TelaMeuDia", () => {
  it("cumprimenta, lista as sessões de hoje no horário da clínica, pendências e revisões", async () => {
    const { container } = renderizar();
    expect(await screen.findByRole("heading", { name: "Bom dia, Ana" })).toBeInTheDocument();
    expect(
      screen.getByText(/terça-feira, 10 de março de 2026 · 3 sessões hoje/),
    ).toBeInTheDocument();
    const hoje = screen.getByRole("region", { name: "Sessões de hoje" });
    const itens = within(hoje).getAllByRole("listitem");
    expect(itens.map((i) => i.textContent?.slice(0, 5))).toEqual(["08:00", "10:00", "14:00"]);
    expect(itens[0]).toHaveTextContent("Realizado");
    expect(within(hoje).getByText("Todas na Sala 2")).toBeInTheDocument();
    const pendentes = screen.getByRole("region", { name: "Registros pendentes" });
    expect(pendentes).toHaveTextContent("Lucas F.Ontem, 16:00");
    expect(
      within(pendentes).getByRole("link", { name: "Registrar sessão de Lucas F. de Ontem, 16:00" }),
    ).toHaveAttribute("href", "/registrar-sessao?agendamento=p1");
    expect(
      within(hoje).getByRole("link", { name: "Registrar sessão de Helena M." }),
    ).toHaveAttribute("href", "/registrar-sessao?agendamento=h2");
    expect(within(hoje).queryAllByRole("link", { name: /^Registrar/ })).toHaveLength(2);
    const revisoes = screen.getByRole("region", { name: "Revisões de plano" });
    expect(revisoes).toHaveTextContent("Revisão prevista para 09/03/2026");
    expect(within(revisoes).getByRole("link", { name: "Abrir a criança" })).toHaveAttribute(
      "href",
      `/criancas/${HELENA}`,
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("registra a presença de uma sessão que já começou", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "POST /agendamentos/h2/status": json({ ...PAINEL.atendimentos_hoje[1], status: "realizado" }),
    });
    await usuario.click(await screen.findByRole("button", { name: "Abrir sessão de Helena M." }));
    const dialogo = screen.getByRole("dialog", { name: "Sessão de Helena M." });
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar presença" }));
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar presença" }));
    expect(await screen.findByText("Presença de Helena M. registrada.")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/agendamentos/h2/status")[0]?.corpo).toEqual({
      status: "realizado",
    });
    expect(api.doCaminho("GET", "/painel/meu-dia")).toHaveLength(2);
  });
});
