import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TelaEquipe } from "@/components/equipe/tela-equipe";
import type { Convite, Vinculo } from "@/lib/api/tipos";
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
  usePathname: () => "/equipe",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const EU = usuarioFalso();
const FUTURO = "2099-01-01T12:00:00Z";
const PROFISSIONAL_ID = "3f1c2b8e-8a8d-4b8e-9a51-0c6a2d9e7f10";

const vinculo = (dados: Partial<Vinculo>): Vinculo => ({
  id: "v-renata",
  usuario_id: EU.id,
  nome: "Renata Gestora",
  email: "renata@clinica-alfa.example",
  perfil: "gestor",
  status: "ativo",
  dois_fatores_ativo: true,
  ...dados,
});
const VINCULOS = [
  vinculo({}),
  vinculo({
    id: "v-lia",
    usuario_id: "u-lia",
    nome: "Lia Recepção",
    email: "lia@x.example",
    perfil: "recepcao",
  }),
  vinculo({
    id: "v-bruno",
    usuario_id: "u-bruno",
    nome: "Bruno Fono",
    email: "bruno@x.example",
    perfil: "profissional",
    status: "suspenso",
    dois_fatores_ativo: false,
  }),
];
const CONVITE: Convite = {
  id: "c1",
  email: "novo@x.example",
  perfil: "recepcao",
  expira_em: FUTURO,
};

function renderizar(extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao("gestor", EU),
    "GET /funcionarios": json({ dados: VINCULOS, paginacao: { proximo_cursor: null } }),
    "GET /convites": json({ dados: [CONVITE] }),
    ...extras,
  });
  return { ...renderComSessao(<TelaEquipe />, api.cliente), api };
}

describe("TelaEquipe", () => {
  it("lista a equipe com perfil, 2FA e situação, sem ações sobre o próprio vínculo", async () => {
    const { container } = renderizar();
    const tabela = await screen.findByRole("table", { name: "Pessoas da equipe" });
    const linhas = within(tabela).getAllByRole("row").slice(1);
    expect(linhas.map((linha) => linha.textContent)).toEqual([
      expect.stringContaining("Renata Gestora (você)"),
      expect.stringContaining("Recepção"),
      expect.stringContaining("Suspenso"),
    ]);
    expect(within(linhas[0]!).queryByRole("button")).not.toBeInTheDocument();
    expect(within(linhas[2]!).getByText("Pendente")).toBeInTheDocument();
    expect(await screen.findByRole("table", { name: "Convites pendentes" })).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("suspende com confirmação e mostra o motivo de um conflito", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "PATCH /vinculos/v-lia": ({ corpo }) =>
        json(vinculo({ ...VINCULOS[1], ...(corpo as Partial<Vinculo>) })),
      "PATCH /vinculos/v-bruno": problema(409, "conflito", {
        detail: "O profissional tem atendimentos futuros.",
      }),
    });

    await usuario.click(
      await screen.findByRole("button", { name: "Suspender acesso de Lia Recepção" }),
    );
    expect(api.doCaminho("PATCH", "/vinculos/v-lia")).toHaveLength(0);
    await usuario.click(screen.getByRole("button", { name: "Confirmar suspensão" }));
    await waitFor(() => expect(api.doCaminho("PATCH", "/vinculos/v-lia")).toHaveLength(1));
    expect(api.doCaminho("PATCH", "/vinculos/v-lia")[0]?.corpo).toEqual({ status: "suspenso" });
    expect(
      await screen.findByRole("button", { name: "Reativar acesso de Lia Recepção" }),
    ).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Reativar acesso de Bruno Fono" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "O profissional tem atendimentos futuros.",
    );
  });

  it("sem a lista de profissionais, o convite pede o identificador do cadastro e entra nos pendentes", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "POST /convites": ({ corpo }) =>
        json({ id: "c2", expira_em: FUTURO, ...(corpo as object) }, 201),
    });
    await screen.findByRole("table", { name: "Convites pendentes" });
    await screen.findByLabelText("Identificador do cadastro do profissional");

    await usuario.type(screen.getByLabelText("E-mail"), "ana@x.example");
    expect(screen.getByLabelText("Perfil")).toHaveValue("profissional");
    await usuario.click(screen.getByRole("button", { name: "Enviar convite" }));
    expect(
      screen.getByLabelText("Identificador do cadastro do profissional"),
    ).toHaveAccessibleDescription(expect.stringContaining("Escolha o profissional."));
    expect(api.doCaminho("POST", "/convites")).toHaveLength(0);

    await usuario.type(
      screen.getByLabelText("Identificador do cadastro do profissional"),
      PROFISSIONAL_ID,
    );
    await usuario.click(screen.getByRole("button", { name: "Enviar convite" }));
    expect(await screen.findByText(/Convite enviado para ana@x.example/)).toBeInTheDocument();
    expect(api.doCaminho("POST", "/convites")[0]?.corpo).toEqual({
      email: "ana@x.example",
      perfil: "profissional",
      profissional_id: PROFISSIONAL_ID,
    });
    const pendentes = screen.getByRole("table", { name: "Convites pendentes" });
    expect(within(pendentes).getByText("ana@x.example")).toBeInTheDocument();
  });

  it("convite de profissional: escolhe na lista pesquisável (nome, profissão e conselho)", async () => {
    const usuario = userEvent.setup();
    const profissional = (id: string, nome: string, extra: Record<string, unknown> = {}) => ({
      id,
      nome,
      email: `${nome.split(" ")[0]?.toLowerCase()}@x.example`,
      profissao: "fonoaudiologia",
      status: "ativo",
      conta_ativa: false,
      ...extra,
    });
    const { api, container } = renderizar({
      "GET /profissionais": ({ url }) =>
        url.searchParams.get("cursor") === "p2"
          ? json({
              dados: [
                profissional("b0000000-0000-4000-8000-00000000b0b0", "Bruno Lima", {
                  profissao: "terapia_ocupacional",
                }),
              ],
              paginacao: { proximo_cursor: null },
            })
          : json({
              dados: [
                profissional(PROFISSIONAL_ID, "Ana Souza", {
                  conselho_sigla: "CRFa",
                  conselho_numero: "2-12345",
                  conselho_uf: "SP",
                }),
              ],
              paginacao: { proximo_cursor: "p2" },
            }),
      "POST /convites": ({ corpo }) =>
        json({ id: "c3", expira_em: FUTURO, ...(corpo as object) }, 201),
    });
    const escolha = await screen.findByLabelText("Profissional");
    await waitFor(() => expect(within(escolha).getAllByRole("option")).toHaveLength(3));
    expect(api.doCaminho("GET", "/profissionais")[0]?.url.searchParams.get("status")).toBe("ativo");
    await usuario.type(screen.getByLabelText("Buscar profissional"), "crfa 2-123");
    expect(
      within(escolha)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Selecione", "Ana Souza · Fonoaudiologia · CRFa 2-12345/SP"]);
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.selectOptions(escolha, PROFISSIONAL_ID);
    await usuario.type(screen.getByLabelText("E-mail"), "ana@x.example");
    await usuario.click(screen.getByRole("button", { name: "Enviar convite" }));
    expect(await screen.findByText(/Convite enviado para ana@x.example/)).toBeInTheDocument();
    expect(api.doCaminho("POST", "/convites")[0]?.corpo).toEqual({
      email: "ana@x.example",
      perfil: "profissional",
      profissional_id: PROFISSIONAL_ID,
    });
    expect(screen.getByLabelText("Profissional")).toHaveValue("");
  });

  it("convite de gestor não pede cadastro; erros da API vão para o campo", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "POST /convites": problema(422, "validacao", {
        erros: [{ campo: "email", mensagem: "Este e-mail já tem vínculo ativo na clínica." }],
      }),
    });
    await usuario.selectOptions(await screen.findByLabelText("Perfil"), "gestor");
    expect(screen.queryByLabelText(/Identificador do cadastro/)).not.toBeInTheDocument();
    await usuario.type(screen.getByLabelText("E-mail"), "julia@x.example");
    await usuario.click(screen.getByRole("button", { name: "Enviar convite" }));

    await waitFor(() =>
      expect(screen.getByLabelText("E-mail")).toHaveAccessibleDescription(
        "Este e-mail já tem vínculo ativo na clínica.",
      ),
    );
    expect(api.doCaminho("POST", "/convites")[0]?.corpo).toEqual({
      email: "julia@x.example",
      perfil: "gestor",
    });
  });

  it("revoga convite pendente depois de confirmar", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({ "POST /convites/c1/revogar": { status: 204 } });

    await usuario.click(
      await screen.findByRole("button", { name: "Revogar convite para novo@x.example" }),
    );
    await usuario.click(screen.getByRole("button", { name: "Confirmar revogação" }));

    expect(await screen.findByText("Nenhum convite pendente.")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/convites/c1/revogar")).toHaveLength(1);
    expect(screen.getByText("Convite para novo@x.example revogado.")).toBeInTheDocument();
  });

  it("pagina a equipe pelo cursor", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "GET /funcionarios": ({ url }) =>
        url.searchParams.get("cursor") === "p2"
          ? json({ dados: [VINCULOS[2]], paginacao: { proximo_cursor: null } })
          : json({ dados: VINCULOS.slice(0, 2), paginacao: { proximo_cursor: "p2" } }),
    });
    await usuario.click(await screen.findByRole("button", { name: "Carregar mais" }));
    expect(await screen.findByText("Bruno Fono")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Carregar mais" })).not.toBeInTheDocument();
    expect(
      api.doCaminho("GET", "/funcionarios").map((c) => c.url.searchParams.get("cursor")),
    ).toEqual([null, "p2"]);
  });
});
