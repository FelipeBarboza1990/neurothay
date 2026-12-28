import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TelaClinica } from "@/components/configuracoes/tela-clinica";
import { TelaSalas } from "@/components/configuracoes/tela-salas";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, problema, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { SALA_2, SALAS } from "@/tests/dados-agenda";

vi.mock("next/navigation", () => ({
  usePathname: () => "/configuracoes",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const CLINICA = {
  id: "cl",
  nome: "Clínica Alfa",
  razao_social: "Alfa Terapias Ltda.",
  cnpj: "12345678000190",
  fuso_horario: "America/Sao_Paulo",
  encarregado_nome: null,
  encarregado_email: null,
  status: "ativa",
  criado_em: "2025-01-01T00:00:00Z",
  configuracoes: {
    duracao_sessao_padrao_min: 50,
    horario_funcionamento: [{ dia_semana: 1, inicio: "08:00", fim: "18:00" }],
  },
};

describe("TelaClinica", () => {
  it("edita dados, encarregado e horário de funcionamento; CNPJ só leitura", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa({
      ...rotasSessao("gestor"),
      "GET /clinica": json(CLINICA),
      "PATCH /clinica": ({ corpo }) => json({ ...CLINICA, ...(corpo as object) }),
    });
    const { container } = renderComSessao(<TelaClinica />, api.cliente);
    expect(await screen.findByText("12.345.678/0001-90")).toBeInTheDocument();
    expect(screen.queryByLabelText("CNPJ")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Abre (Segunda)")).toHaveValue("08:00");
    expect(screen.queryByLabelText("Abre (Terça)")).not.toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("checkbox", { name: "Terça" }));
    const fecha = screen.getByLabelText("Fecha (Terça)");
    await usuario.clear(fecha);
    await usuario.type(fecha, "07:00");
    await usuario.type(screen.getByLabelText("E-mail do encarregado"), "dpo@alfa");
    await usuario.click(screen.getByRole("button", { name: "Salvar dados da clínica" }));
    expect(screen.getByText(/Confira o horário de Terça/)).toBeInTheDocument();
    expect(screen.getByLabelText("E-mail do encarregado")).toHaveAccessibleDescription(
      expect.stringContaining("Informe um e-mail válido"),
    );
    expect(api.doCaminho("PATCH", "/clinica")).toHaveLength(0);

    await usuario.clear(fecha);
    await usuario.type(fecha, "12:00");
    await usuario.type(screen.getByLabelText("E-mail do encarregado"), ".example");
    await usuario.click(screen.getByRole("button", { name: "Salvar dados da clínica" }));
    expect(await screen.findByText("Dados da clínica salvos.")).toBeInTheDocument();
    expect(api.doCaminho("PATCH", "/clinica")[0]?.corpo).toEqual({
      nome: "Clínica Alfa",
      razao_social: "Alfa Terapias Ltda.",
      encarregado_nome: null,
      encarregado_email: "dpo@alfa.example",
      configuracoes: {
        duracao_sessao_padrao_min: 50,
        horario_funcionamento: [
          { dia_semana: 1, inicio: "08:00", fim: "18:00" },
          { dia_semana: 2, inicio: "08:00", fim: "12:00" },
        ],
      },
    });
  });
});

describe("TelaSalas", () => {
  it("cria, renomeia e desativa salas", async () => {
    const usuario = userEvent.setup();
    let sala2 = SALAS[0];
    const api = criarApiFalsa({
      ...rotasSessao("gestor"),
      "GET /salas": json({ dados: SALAS }),
      "POST /salas": ({ corpo }) => json({ id: "s-nova", ativa: true, ...(corpo as object) }, 201),
      [`PATCH /salas/${SALA_2}`]: ({ corpo }) => {
        sala2 = { ...sala2!, ...(corpo as object) };
        return json(sala2);
      },
      "PATCH /salas/50000000-0000-4000-8000-000000000003": problema(409, "conflito", {
        detail: "A sala tem agendamentos futuros.",
      }),
    });
    const { container } = renderComSessao(<TelaSalas />, api.cliente);
    const tabela = await screen.findByRole("table", { name: "Salas da clínica" });
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: "Criar sala" }));
    expect(screen.getByLabelText("Nome da sala")).toHaveAccessibleDescription(
      "Informe o nome da sala.",
    );
    await usuario.type(screen.getByLabelText("Nome da sala"), "Ginásio");
    await usuario.click(screen.getByRole("button", { name: "Criar sala" }));
    expect(
      await within(tabela).findByRole("button", { name: "Renomear Ginásio" }),
    ).toBeInTheDocument();

    await usuario.click(within(tabela).getByRole("button", { name: "Renomear Sala 2" }));
    const nome = within(tabela).getByLabelText("Novo nome de Sala 2");
    await usuario.clear(nome);
    await usuario.type(nome, "Sala Azul");
    await usuario.click(within(tabela).getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText("Sala renomeada para Sala Azul.")).toBeInTheDocument();

    await usuario.click(within(tabela).getByRole("button", { name: "Desativar Sala Azul" }));
    await waitFor(() =>
      expect(
        within(tabela).getByRole("button", { name: "Reativar Sala Azul" }),
      ).toBeInTheDocument(),
    );
    expect(api.doCaminho("PATCH", `/salas/${SALA_2}`).at(-1)?.corpo).toEqual({ ativa: false });

    await usuario.click(within(tabela).getByRole("button", { name: "Desativar Sala 3" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A sala tem agendamentos futuros.");
  });
});
