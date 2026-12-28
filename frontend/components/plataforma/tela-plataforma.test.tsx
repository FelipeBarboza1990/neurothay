import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TelaPlataforma } from "@/components/plataforma/tela-plataforma";
import type { Clinica } from "@/lib/api/tipos";
import { violacoesAxe } from "@/tests/acessibilidade";
import {
  criarApiFalsa,
  json,
  problema,
  renderComSessao,
  rotasSessao,
  usuarioFalso,
} from "@/tests/api-falsa";

vi.mock("next/navigation", () => ({
  usePathname: () => "/plataforma",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const ALFA: Clinica = {
  id: "c-alfa",
  nome: "Clínica Alfa",
  status: "ativa",
  criado_em: "2026-01-10T12:00:00Z",
  cnpj: "12345678000190",
};

function renderizar(extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  let clinicas: Clinica[] = [ALFA];
  const api = criarApiFalsa({
    ...rotasSessao("operador", usuarioFalso({ nome: "Operador", contextos: [] })),
    "GET /plataforma/clinicas": () =>
      json({ dados: clinicas, paginacao: { proximo_cursor: null } }),
    "POST /plataforma/clinicas": ({ corpo }) => {
      const nova = {
        id: "c-nova",
        status: "ativa",
        criado_em: "2026-12-28T12:00:00Z",
        ...(corpo as object),
      } as Clinica;
      clinicas = [nova, ...clinicas];
      return json(nova, 201);
    },
    ...extras,
  });
  return { ...renderComSessao(<TelaPlataforma />, api.cliente), api };
}

describe("TelaPlataforma", () => {
  it("lista clínicas e cria uma nova convidando o primeiro gestor", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar();
    const tabela = await screen.findByRole("table", { name: "Clínicas clientes" });
    expect(within(tabela).getByText("Clínica Alfa")).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: "Criar clínica e convidar gestor" }));
    expect(screen.getByLabelText("Nome da clínica")).toHaveAccessibleDescription(
      "Informe o nome da clínica.",
    );
    expect(api.doCaminho("POST", "/plataforma/clinicas")).toHaveLength(0);

    await usuario.type(screen.getByLabelText("Nome da clínica"), "Clínica Gama");
    await usuario.type(screen.getByLabelText("E-mail do primeiro gestor"), "gestor@gama.example");
    await usuario.type(screen.getByLabelText("CNPJ (opcional)"), "12.345.678/0001-90");
    await usuario.click(screen.getByRole("button", { name: "Criar clínica e convidar gestor" }));

    expect(await screen.findByText(/Clínica Gama foi criada/)).toBeInTheDocument();
    expect(api.doCaminho("POST", "/plataforma/clinicas")[0]?.corpo).toEqual({
      nome: "Clínica Gama",
      email_gestor: "gestor@gama.example",
      cnpj: "12345678000190",
    });
    expect(await within(tabela).findByText("Clínica Gama")).toBeInTheDocument();
  });

  it("muda a situação com motivo obrigatório", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "PATCH /plataforma/clinicas/c-alfa": ({ corpo }) => json({ ...ALFA, ...(corpo as object) }),
    });
    await usuario.click(
      await screen.findByRole("button", { name: "Alterar situação de Clínica Alfa" }),
    );
    expect(screen.getByRole("heading", { name: "Alterar situação de Clínica Alfa" })).toHaveFocus();

    await usuario.click(screen.getByRole("button", { name: "Salvar" }));
    expect(screen.getByLabelText("Motivo")).toHaveAttribute("aria-invalid", "true");

    await usuario.type(screen.getByLabelText("Motivo"), "Inadimplência de 3 meses");
    await usuario.click(screen.getByRole("button", { name: "Salvar" }));

    await waitFor(() => expect(screen.getByText("Suspensa")).toBeInTheDocument());
    expect(api.doCaminho("PATCH", "/plataforma/clinicas/c-alfa")[0]?.corpo).toEqual({
      status: "suspensa",
      motivo: "Inadimplência de 3 meses",
    });
  });

  it("mostra o motivo de conflito ao criar clínica duplicada", async () => {
    const usuario = userEvent.setup();
    renderizar({
      "POST /plataforma/clinicas": problema(409, "conflito", { detail: "CNPJ já cadastrado." }),
    });
    await usuario.type(await screen.findByLabelText("Nome da clínica"), "Clínica Alfa");
    await usuario.type(screen.getByLabelText("E-mail do primeiro gestor"), "a@b.example");
    await usuario.click(screen.getByRole("button", { name: "Criar clínica e convidar gestor" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("CNPJ já cadastrado.");
  });
});
