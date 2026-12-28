import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { intervaloDoPeriodo, TelaDashboard } from "@/components/painel/tela-dashboard";
import type { Indicadores } from "@/lib/api/tipos";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { AGENDAMENTOS, AGORA, ANA, BRUNO, PROFISSIONAIS, agendamento } from "@/tests/dados-agenda";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: AGORA });
});
afterEach(() => {
  vi.useRealTimers();
});

const INDICADORES: Indicadores = {
  periodo: { de: "2026-03-09", ate: "2026-03-15" },
  sessoes_realizadas: 1,
  faltas: { total: 1, justificadas: 1, taxa: 0.5 },
  cancelamentos: 0,
  ocupacao_agenda: 0.78,
  pacientes_ativos: 64,
  planos_revisao_vencida: 5,
  por_profissional: [
    { profissional_id: BRUNO, nome: "Bruno Lima", sessoes_realizadas: 0, faltas: 0, ocupacao: 0.4 },
    { profissional_id: ANA, nome: "Ana Souza", sessoes_realizadas: 1, faltas: 1, ocupacao: 0.92 },
  ],
};

const DA_SEMANA = [
  ...AGENDAMENTOS,
  agendamento({
    id: "ag-falta",
    status: "falta",
    falta_justificada: true,
    inicio: "2026-03-10T08:00:00-03:00",
    fim: "2026-03-10T08:50:00-03:00",
  }),
];

function renderizar() {
  const api = criarApiFalsa({
    ...rotasSessao("gestor"),
    "GET /profissionais": json({ dados: PROFISSIONAIS, paginacao: { proximo_cursor: null } }),
    "GET /indicadores": json(INDICADORES),
    "GET /agendamentos": json({ dados: DA_SEMANA }),
  });
  return { ...renderComSessao(<TelaDashboard />, api.cliente), api };
}

describe("TelaDashboard", () => {
  it("mostra os indicadores da semana e pede o período em datas da clínica", async () => {
    const { api, container } = renderizar();
    const kpis = await screen.findByRole("region", { name: "Indicadores do período" });
    const cartao = (rotulo: string) =>
      within(kpis).getByRole("heading", { name: rotulo }).closest("article") as HTMLElement;
    expect(cartao("Sessões realizadas")).toHaveTextContent("1de 4 previstas · 0 canceladas");
    expect(cartao("Faltas")).toHaveTextContent("50%1 falta · 1 justificada");
    expect(cartao("Ocupação")).toHaveTextContent("78%");
    expect(cartao("Pacientes ativos")).toHaveTextContent("64");
    expect(cartao("Revisões vencidas")).toHaveTextContent("5planos terapêuticos");
    const consulta = api.doCaminho("GET", "/indicadores")[0]?.url.searchParams;
    expect(consulta?.get("de")).toBe("2026-03-09");
    expect(consulta?.get("ate")).toBe("2026-03-15");
    expect(api.doCaminho("GET", "/agendamentos")[0]?.url.searchParams.get("ate")).toBe(
      "2026-03-16T00:00:00-03:00",
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("o gráfico de sessões tem descrição e a mesma informação em tabela", async () => {
    const usuario = userEvent.setup();
    renderizar();
    const grafico = await screen.findByRole("img", { name: /^Sessões por dia, de 09\/03\/2026/ });
    expect(grafico).toHaveAccessibleName(
      expect.stringContaining("1 realizadas, 1 faltas, 2 agendadas"),
    );
    await usuario.click(screen.getByText("Ver dados em tabela"));
    const tabela = screen.getByRole("table", { name: /Sessões por dia/ });
    const linhas = within(tabela).getAllByRole("row");
    expect(linhas[0]).toHaveTextContent("DiaRealizadasFaltasAgendadasCanceladasTotal");
    expect(linhas[1]).toHaveTextContent("Seg 09/0310102");
    expect(linhas[2]).toHaveTextContent("Ter 10/0301102");
    expect(linhas).toHaveLength(6);
  });

  it("ocupação por profissional em ordem, com o valor escrito", async () => {
    renderizar();
    const lista = await screen.findByRole("list", { name: "Ocupação por profissional" });
    expect(
      within(lista)
        .getAllByRole("listitem")
        .map((i) => i.textContent),
    ).toEqual(["Ana Souza1 realizada · 1 falta92%", "Bruno Lima0 realizadas · 0 faltas40%"]);
  });

  it("troca o período e o profissional", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar();
    await screen.findByRole("region", { name: "Indicadores do período" });
    await usuario.selectOptions(screen.getByRole("combobox", { name: "Período" }), "mes-anterior");
    await usuario.selectOptions(screen.getByRole("combobox", { name: "Profissional" }), ANA);
    await waitFor(() => {
      const consulta = api.doCaminho("GET", "/indicadores").at(-1)?.url.searchParams;
      expect(consulta?.get("de")).toBe("2026-02-01");
      expect(consulta?.get("ate")).toBe("2026-02-28");
      expect(consulta?.get("profissional_id")).toBe(ANA);
    });
    expect(await screen.findByRole("img", { name: /^Sessões por semana/ })).toBeInTheDocument();
  });

  it("calcula os períodos a partir de hoje", () => {
    expect(intervaloDoPeriodo("semana-anterior", "2026-03-10")).toEqual({
      de: "2026-03-02",
      ate: "2026-03-08",
    });
    expect(intervaloDoPeriodo("este-mes", "2026-03-10")).toEqual({
      de: "2026-03-01",
      ate: "2026-03-31",
    });
  });
});
