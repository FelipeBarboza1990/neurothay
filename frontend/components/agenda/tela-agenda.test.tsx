import { screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TelaAgenda } from "@/components/agenda/tela-agenda";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, problema, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import {
  AGENDAMENTOS,
  AGORA,
  ANA,
  BRUNO,
  HELENA,
  LUCAS,
  PROFISSIONAIS,
  SALA_2,
  SALAS,
  usuarioNoContexto,
} from "@/tests/dados-agenda";

vi.mock("next/navigation", () => ({
  usePathname: () => "/agenda",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: AGORA });
});
afterEach(() => {
  vi.useRealTimers();
});

const CRIANCAS = [
  { id: LUCAS, nome: "Lucas F.", status: "ativa" },
  { id: HELENA, nome: "Helena M.", status: "ativa" },
];

function renderizar(
  perfil: "gestor" | "recepcao" | "profissional",
  extras: Parameters<typeof criarApiFalsa>[0] = {},
) {
  const usuario = usuarioNoContexto(perfil, perfil === "profissional" ? ANA : null);
  const api = criarApiFalsa({
    ...rotasSessao(perfil, usuario),
    "GET /profissionais": json({ dados: PROFISSIONAIS, paginacao: { proximo_cursor: null } }),
    "GET /salas": json({ dados: SALAS }),
    "GET /clinica": json({
      id: "cl",
      nome: "Clínica Alfa",
      status: "ativa",
      criado_em: "2025-01-01T00:00:00Z",
      configuracoes: { duracao_sessao_padrao_min: 50 },
    }),
    "GET /criancas": json({ dados: CRIANCAS, paginacao: { proximo_cursor: null } }),
    "GET /agendamentos": ({ url }) => {
      const prof = url.searchParams.get("profissional_id");
      const sala = url.searchParams.get("sala_id");
      return json({
        dados: AGENDAMENTOS.filter(
          (a) => (!prof || a.profissional.id === prof) && (!sala || a.sala?.id === sala),
        ),
      });
    },
    ...extras,
  });
  return { ...renderComSessao(<TelaAgenda />, api.cliente), api };
}

const cartao = (nome: RegExp) => screen.findByRole("button", { name: nome });

describe("TelaAgenda — grade da semana", () => {
  it("mostra a semana por profissional no horário de Brasília, com status em texto", async () => {
    const { api, container } = renderizar("recepcao");
    expect(await screen.findByRole("heading", { name: "Agenda da clínica" })).toBeInTheDocument();
    expect(screen.getByText("Semana de 9 a 13 de março de 2026")).toBeInTheDocument();
    expect(
      await cartao(/^Segunda, 09\/03, 09:00 a 09:50, Lucas F\., Sala 2, Realizado$/),
    ).toHaveTextContent("Realizado");
    expect(
      await cartao(/^Terça, 10\/03, 14:00 a 14:50, Helena M\., Sala 3, Agendado$/),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Terça \(hoje\)/ })).toBeInTheDocument();
    const chamada = api.doCaminho("GET", "/agendamentos")[0];
    expect(chamada?.url.searchParams.get("de")).toBe("2026-03-09T00:00:00-03:00");
    expect(chamada?.url.searchParams.get("ate")).toBe("2026-03-16T00:00:00-03:00");
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("vendo por sala, filtra pela sala e mostra o profissional no cartão", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("gestor");
    await cartao(/09:00 a 09:50, Lucas F\., Sala 2/);
    await usuario.click(screen.getByRole("button", { name: "Sala" }));
    expect(screen.getByRole("button", { name: "Sala" })).toHaveAttribute("aria-pressed", "true");
    await usuario.selectOptions(screen.getByRole("combobox", { name: "Sala" }), SALA_2);
    expect(await cartao(/09:00 a 09:50, Lucas F\., Ana Souza, Realizado/)).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: /Helena M\./ })).not.toBeInTheDocument(),
    );
    expect(api.doCaminho("GET", "/agendamentos").at(-1)?.url.searchParams.get("sala_id")).toBe(
      SALA_2,
    );
  });

  it("navega para a próxima semana e mostra o dia no modo Dia", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao");
    await cartao(/09:00 a 09:50, Lucas F\./);
    await usuario.click(screen.getByRole("button", { name: "Próxima semana" }));
    expect(await screen.findByText("Semana de 16 a 20 de março de 2026")).toBeInTheDocument();
    expect(api.doCaminho("GET", "/agendamentos").at(-1)?.url.searchParams.get("de")).toBe(
      "2026-03-16T00:00:00-03:00",
    );
    await usuario.click(screen.getByRole("button", { name: "Esta semana" }));
    await usuario.click(screen.getByRole("button", { name: "Dia" }));
    expect(
      await screen.findByRole("heading", { name: /terça-feira, 10 de março de 2026 \(hoje\)/ }),
    ).toBeInTheDocument();
    const dia = screen.getByRole("region", { name: "Dia" });
    expect(await within(dia).findByRole("button", { name: /Helena M\./ })).toBeInTheDocument();
    expect(within(dia).queryByRole("button", { name: /Lucas F\./ })).not.toBeInTheDocument();
  });
});

async function abrirNovo(usuario: UserEvent) {
  await cartao(/09:00 a 09:50, Lucas F\./);
  await usuario.click(screen.getByRole("button", { name: "Novo agendamento" }));
  const dialogo = screen.getByRole("dialog", { name: "Novo agendamento" });
  await waitFor(() =>
    expect(within(dialogo).getByRole("combobox", { name: "Criança" })).toBeEnabled(),
  );
  return dialogo;
}

describe("TelaAgenda — novo agendamento", () => {
  it("avulso em conflito mostra o horário ocupado e quem ocupa (sala dupla)", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      "POST /agendamentos": problema(409, "conflito_agenda", {
        detail: "Horário ocupado.",
        conflitos: [
          {
            agendamento_id: "ag-1",
            inicio: "2026-03-09T09:00:00-03:00",
            fim: "2026-03-09T09:50:00-03:00",
            motivo: "sala_ocupada",
          },
        ],
      }),
    });
    const dialogo = await abrirNovo(usuario);
    await usuario.selectOptions(within(dialogo).getByRole("combobox", { name: "Criança" }), HELENA);
    await usuario.selectOptions(
      within(dialogo).getByRole("combobox", { name: "Profissional" }),
      BRUNO,
    );
    await usuario.selectOptions(within(dialogo).getByRole("combobox", { name: "Sala" }), SALA_2);
    const data = within(dialogo).getByLabelText("Data");
    await usuario.clear(data);
    await usuario.type(data, "2026-03-09");
    await usuario.click(within(dialogo).getByRole("button", { name: "Agendar" }));

    const alerta = await within(dialogo).findByRole("alert");
    expect(alerta).toHaveTextContent("Horário ocupado");
    expect(alerta).toHaveTextContent(
      "Segunda, 09/03, das 09:00 às 09:50: a sala já está ocupada (Lucas F. com Ana Souza).",
    );
    expect(api.doCaminho("POST", "/agendamentos")[0]?.corpo).toEqual({
      crianca_id: HELENA,
      profissional_id: BRUNO,
      sala_id: SALA_2,
      inicio: "2026-03-09T09:00:00-03:00",
      fim: "2026-03-09T09:50:00-03:00",
    });
    expect(screen.getByRole("dialog", { name: "Novo agendamento" })).toBeInTheDocument();
  });

  it("série semanal: valida dias e data final, envia a recorrência e lista os horários que ficaram de fora", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      "POST /series-agendamento": json(
        {
          id: "se-novo",
          ocorrencias_criadas: 11,
          gerada_ate: "2026-05-26",
          conflitos: [{ inicio: "2026-03-17T14:00:00-03:00", motivo: "profissional_ocupado" }],
        },
        201,
      ),
    });
    const dialogo = await abrirNovo(usuario);
    await usuario.click(within(dialogo).getByRole("radio", { name: "Toda semana" }));
    // A data inicial (hoje, terça) já marca a terça.
    expect(within(dialogo).getByRole("checkbox", { name: "Terça" })).toBeChecked();
    await usuario.click(within(dialogo).getByRole("checkbox", { name: "Terça" }));
    await usuario.type(within(dialogo).getByLabelText("Repetir até (opcional)"), "2026-03-01");
    await usuario.click(within(dialogo).getByRole("button", { name: "Agendar" }));

    expect(within(dialogo).getByText("Escolha a criança.")).toBeInTheDocument();
    expect(within(dialogo).getByText("Escolha o profissional.")).toBeInTheDocument();
    expect(within(dialogo).getByText("Escolha pelo menos um dia da semana.")).toBeInTheDocument();
    expect(within(dialogo).getByLabelText("Repetir até (opcional)")).toHaveAccessibleDescription(
      expect.stringContaining("A data final não pode ser antes da data de início."),
    );
    expect(api.doCaminho("POST", "/series-agendamento")).toHaveLength(0);

    await usuario.selectOptions(within(dialogo).getByRole("combobox", { name: "Criança" }), LUCAS);
    await usuario.selectOptions(
      within(dialogo).getByRole("combobox", { name: "Profissional" }),
      ANA,
    );
    await usuario.click(within(dialogo).getByRole("checkbox", { name: "Terça" }));
    await usuario.click(within(dialogo).getByRole("checkbox", { name: "Quinta" }));
    const ate = within(dialogo).getByLabelText("Repetir até (opcional)");
    await usuario.clear(ate);
    await usuario.type(ate, "2026-06-30");
    const hora = within(dialogo).getByLabelText("Horário");
    await usuario.clear(hora);
    await usuario.type(hora, "14:00");
    await usuario.click(within(dialogo).getByRole("button", { name: "Agendar" }));

    await waitFor(() => expect(api.doCaminho("POST", "/series-agendamento")).toHaveLength(1));
    expect(api.doCaminho("POST", "/series-agendamento")[0]?.corpo).toEqual({
      crianca_id: LUCAS,
      profissional_id: ANA,
      dias_semana: [2, 4],
      hora_inicio: "14:00",
      duracao_minutos: 50,
      data_inicio: "2026-03-10",
      data_fim: "2026-06-30",
      intervalo_semanas: 1,
    });
    const resultado = await screen.findByText(
      /Série agendada: 11 sessões criadas até 26\/05\/2026/,
    );
    const aviso = resultado.closest("[role=status]") as HTMLElement;
    expect(aviso).toHaveTextContent("1 horário ficou de fora porque já estava ocupado:");
    expect(aviso).toHaveTextContent("17/03/2026, 14:00: o profissional já tem atendimento");
  });

  it("profissional agenda só para si e não cria séries", async () => {
    const usuario = userEvent.setup();
    renderizar("profissional");
    expect(await screen.findByRole("heading", { name: "Minha agenda" })).toBeInTheDocument();
    const dialogo = await abrirNovo(usuario);
    expect(within(dialogo).queryByRole("radio", { name: "Toda semana" })).not.toBeInTheDocument();
    expect(
      within(dialogo).queryByRole("combobox", { name: "Profissional" }),
    ).not.toBeInTheDocument();
    expect(within(dialogo).getByText("Você (Ana Souza)")).toBeInTheDocument();
  });
});

describe("TelaAgenda — presença, falta e cancelamento", () => {
  it("falta exige dizer se foi justificada e, se foi, a justificativa", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      "POST /agendamentos/ag-3/status": ({ corpo }) =>
        json({ ...AGENDAMENTOS[2], ...(corpo as object) }),
    });
    await usuario.click(await cartao(/10:00 a 10:50, Lucas F\./));
    const dialogo = screen.getByRole("dialog", { name: "Sessão de Lucas F." });
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar falta" }));
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar falta" }));
    expect(within(dialogo).getByText("Diga se a falta foi justificada.")).toBeInTheDocument();

    await usuario.click(within(dialogo).getByRole("radio", { name: "Justificada" }));
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar falta" }));
    expect(within(dialogo).getByLabelText("Justificativa")).toHaveAccessibleDescription(
      expect.stringContaining("Informe a justificativa da falta."),
    );
    expect(api.doCaminho("POST", "/agendamentos/ag-3/status")).toHaveLength(0);

    await usuario.type(
      within(dialogo).getByLabelText("Justificativa"),
      "A mãe avisou por telefone",
    );
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar falta" }));
    expect(await screen.findByText("Falta de Lucas F. registrada.")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/agendamentos/ag-3/status")[0]?.corpo).toEqual({
      status: "falta",
      falta_justificada: true,
      justificativa: "A mãe avisou por telefone",
    });
  });

  it("falta sem justificativa dispensa o texto; cancelamento exige o motivo", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      "POST /agendamentos/ag-3/status": ({ corpo }) =>
        json({ ...AGENDAMENTOS[2], ...(corpo as object) }),
    });
    await usuario.click(await cartao(/10:00 a 10:50, Lucas F\./));
    let dialogo = screen.getByRole("dialog", { name: "Sessão de Lucas F." });
    await usuario.click(within(dialogo).getByRole("button", { name: "Cancelar sessão" }));
    expect(within(dialogo).getByLabelText("Justificativa")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Cancelar sessão" }));
    expect(within(dialogo).getByText("Informe o motivo do cancelamento.")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Cancelar" }));

    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar falta" }));
    dialogo = screen.getByRole("dialog", { name: "Sessão de Lucas F." });
    await usuario.click(within(dialogo).getByRole("radio", { name: "Sem justificativa" }));
    expect(within(dialogo).getByLabelText("Justificativa (opcional)")).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar falta" }));
    await waitFor(() =>
      expect(api.doCaminho("POST", "/agendamentos/ag-3/status")[0]?.corpo).toEqual({
        status: "falta",
        falta_justificada: false,
      }),
    );
  });

  it("sessão futura: só remarcar ou cancelar; o conflito da remarcação aparece no diálogo", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      "PATCH /agendamentos/ag-2": problema(409, "conflito_agenda", {
        conflitos: [
          {
            agendamento_id: "outro",
            inicio: "2026-03-10T15:00:00-03:00",
            fim: "2026-03-10T15:50:00-03:00",
            motivo: "profissional_ocupado",
          },
        ],
      }),
    });
    await usuario.click(await cartao(/Helena M\./));
    const dialogo = screen.getByRole("dialog", { name: "Sessão de Helena M." });
    expect(
      within(dialogo).queryByRole("button", { name: "Registrar presença" }),
    ).not.toBeInTheDocument();
    expect(within(dialogo).getByText(/a partir do horário de início/)).toBeInTheDocument();
    expect(within(dialogo).getByRole("button", { name: "Encerrar série" })).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Remarcar" }));
    const hora = within(dialogo).getByLabelText("Horário");
    await usuario.clear(hora);
    await usuario.type(hora, "15:00");
    await usuario.click(within(dialogo).getByRole("button", { name: "Remarcar" }));
    expect(await within(dialogo).findByRole("alert")).toHaveTextContent(
      "Terça, 10/03, das 15:00 às 15:50: o profissional já tem atendimento.",
    );
    expect(api.doCaminho("PATCH", "/agendamentos/ag-2")[0]?.corpo).toEqual({
      inicio: "2026-03-10T15:00:00-03:00",
      fim: "2026-03-10T15:50:00-03:00",
      sala_id: "50000000-0000-4000-8000-000000000003",
      profissional_id: BRUNO,
    });
  });

  it("encerra a série a partir da data, com motivo", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("gestor", {
      "POST /series-agendamento/se000000-0000-4000-8000-000000000001/encerrar": json({
        ocorrencias_canceladas: 4,
      }),
    });
    await usuario.click(await cartao(/Helena M\./));
    const dialogo = screen.getByRole("dialog", { name: "Sessão de Helena M." });
    await usuario.click(within(dialogo).getByRole("button", { name: "Encerrar série" }));
    await usuario.click(within(dialogo).getByRole("button", { name: "Encerrar série" }));
    expect(within(dialogo).getByText(/pelo menos 3 caracteres/)).toBeInTheDocument();
    await usuario.type(within(dialogo).getByLabelText("Motivo"), "Alta da terapia");
    await usuario.click(within(dialogo).getByRole("button", { name: "Encerrar série" }));
    expect(
      await screen.findByText("Série de Helena M. encerrada: 4 sessões canceladas."),
    ).toBeInTheDocument();
    expect(
      api.doCaminho("POST", "/series-agendamento/se000000-0000-4000-8000-000000000001/encerrar")[0]
        ?.corpo,
    ).toEqual({ a_partir_de: "2026-03-10", justificativa: "Alta da terapia" });
  });

  it("profissional altera só a própria agenda e não encerra séries", async () => {
    const usuario = userEvent.setup();
    renderizar("profissional");
    await usuario.click(await cartao(/Helena M\./));
    let dialogo = screen.getByRole("dialog", { name: "Sessão de Helena M." });
    expect(within(dialogo).queryByRole("button", { name: "Remarcar" })).not.toBeInTheDocument();
    expect(
      within(dialogo).queryByRole("button", { name: "Encerrar série" }),
    ).not.toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Fechar" }));

    await usuario.click(await cartao(/10:00 a 10:50, Lucas F\./));
    dialogo = screen.getByRole("dialog", { name: "Sessão de Lucas F." });
    expect(within(dialogo).getByRole("button", { name: "Registrar presença" })).toBeInTheDocument();
    expect(within(dialogo).getByRole("button", { name: "Remarcar" })).toBeInTheDocument();
  });
});
