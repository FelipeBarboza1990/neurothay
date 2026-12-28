import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { validarFaixa } from "@/components/profissionais/editor-disponibilidade";
import { TelaProfissionais } from "@/components/profissionais/tela-profissionais";
import type { Disponibilidade } from "@/lib/api/tipos";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { ANA, BRUNO, PROFISSIONAIS, SALA_2, SALAS, usuarioNoContexto } from "@/tests/dados-agenda";

vi.mock("next/navigation", () => ({
  usePathname: () => "/profissionais",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const NOVO = "d0000000-0000-4000-8000-0000000000d4";
const FAIXA: Disponibilidade = {
  id: "disp-1",
  profissional_id: ANA,
  dia_semana: 1,
  hora_inicio: "08:00",
  hora_fim: "12:00",
  sala_id: SALA_2,
  vigente_de: "2026-01-01",
};

function renderizar(
  perfil: "gestor" | "recepcao" | "profissional",
  extras: Parameters<typeof criarApiFalsa>[0] = {},
) {
  const api = criarApiFalsa({
    ...rotasSessao(perfil, usuarioNoContexto(perfil, perfil === "profissional" ? ANA : null)),
    "GET /profissionais": json({ dados: PROFISSIONAIS, paginacao: { proximo_cursor: null } }),
    "GET /salas": json({ dados: SALAS }),
    [`GET /profissionais/${ANA}/disponibilidades`]: json({ dados: [FAIXA] }),
    [`GET /profissionais/${BRUNO}/disponibilidades`]: json({ dados: [] }),
    ...extras,
  });
  return { ...renderComSessao(<TelaProfissionais />, api.cliente), api };
}

describe("TelaProfissionais", () => {
  it("lista profissão, conselho e acesso; o gestor tem cadastro, edição e convite", async () => {
    const { container } = renderizar("gestor");
    const tabela = await screen.findByRole("table", { name: "Profissionais" });
    const [, ana, bruno] = within(tabela).getAllByRole("row");
    expect(ana).toHaveTextContent("Fonoaudiologia");
    expect(ana).toHaveTextContent("CRFa 2-12345/SP");
    expect(ana).toHaveTextContent("Conta ativa");
    expect(within(ana!).queryByRole("button", { name: /Convidar/ })).not.toBeInTheDocument();
    expect(within(bruno!).getByRole("button", { name: "Convidar Bruno Lima" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Novo profissional" })).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("cadastra (com validação) e oferece o convite com o profissional já escolhido", async () => {
    const usuario = userEvent.setup();
    const criado = {
      id: NOVO,
      nome: "Carla Mendes",
      email: "carla@clinica.example",
      profissao: "psicologia",
      conselho_sigla: "CRP",
      conselho_numero: "06/1234",
      conselho_uf: "SP",
      status: "ativo",
      conta_ativa: false,
    };
    let cadastrado = false;
    const { api } = renderizar("gestor", {
      "GET /profissionais": () =>
        json({
          dados: cadastrado ? [...PROFISSIONAIS, criado] : PROFISSIONAIS,
          paginacao: { proximo_cursor: null },
        }),
      "POST /profissionais": () => {
        cadastrado = true;
        return json(criado, 201);
      },
      "POST /convites": ({ corpo }) =>
        json({ id: "cv", expira_em: "2099-01-01T00:00:00Z", ...(corpo as object) }, 201),
    });
    await usuario.click(await screen.findByRole("button", { name: "Novo profissional" }));
    const dialogo = screen.getByRole("dialog", { name: "Novo profissional" });
    await usuario.type(within(dialogo).getByLabelText("UF"), "s1");
    await usuario.click(within(dialogo).getByRole("button", { name: "Cadastrar" }));
    expect(within(dialogo).getByText("Informe o nome.")).toBeInTheDocument();
    expect(within(dialogo).getByText("Escolha a profissão.")).toBeInTheDocument();
    expect(within(dialogo).getByText("Use a sigla do estado, como SP.")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/profissionais")).toHaveLength(0);

    await usuario.type(within(dialogo).getByLabelText("Nome completo"), "Carla Mendes");
    await usuario.type(within(dialogo).getByLabelText("E-mail"), "carla@clinica.example");
    await usuario.selectOptions(within(dialogo).getByLabelText("Profissão"), "psicologia");
    await usuario.type(within(dialogo).getByLabelText("Sigla"), "CRP");
    await usuario.type(within(dialogo).getByLabelText("Número"), "06/1234");
    await usuario.clear(within(dialogo).getByLabelText("UF"));
    await usuario.type(within(dialogo).getByLabelText("UF"), "sp");
    await usuario.click(within(dialogo).getByRole("button", { name: "Cadastrar" }));

    const convite = await screen.findByRole("dialog", { name: "Profissional cadastrado" });
    expect(api.doCaminho("POST", "/profissionais")[0]?.corpo).toEqual({
      nome: "Carla Mendes",
      email: "carla@clinica.example",
      profissao: "psicologia",
      conselho_sigla: "CRP",
      conselho_numero: "06/1234",
      conselho_uf: "SP",
    });
    expect(within(convite).getByLabelText("E-mail do convite")).toHaveValue(
      "carla@clinica.example",
    );
    await waitFor(() => expect(within(convite).getByLabelText("Profissional")).toHaveValue(NOVO));
    await usuario.click(within(convite).getByRole("button", { name: "Convidar para o sistema" }));
    expect(
      await screen.findByText(/Convite enviado para carla@clinica.example/),
    ).toBeInTheDocument();
    expect(api.doCaminho("POST", "/convites")[0]?.corpo).toEqual({
      email: "carla@clinica.example",
      perfil: "profissional",
      profissional_id: NOVO,
    });
  });

  it("recepção vê a lista sem cadastro e edita os horários de qualquer profissional", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      [`POST /profissionais/${BRUNO}/disponibilidades`]: ({ corpo }) =>
        json({ id: "disp-2", profissional_id: BRUNO, ...(corpo as object) }, 201),
    });
    await screen.findByRole("table", { name: "Profissionais" });
    expect(screen.queryByRole("button", { name: "Novo profissional" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Editar/ })).not.toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Horários de Bruno Lima" }));
    const dialogo = screen.getByRole("dialog", { name: "Horários de Bruno Lima" });
    expect(
      await within(dialogo).findByText("Nenhum horário de atendimento cadastrado."),
    ).toBeInTheDocument();

    await usuario.selectOptions(within(dialogo).getByLabelText("Dia da semana"), "3");
    const fim = within(dialogo).getByLabelText("Fim");
    await usuario.clear(fim);
    await usuario.type(fim, "07:00");
    await usuario.click(within(dialogo).getByRole("button", { name: "Incluir horário" }));
    expect(within(dialogo).getByLabelText("Fim")).toHaveAccessibleDescription(
      "O fim precisa ser depois do início.",
    );
    await usuario.clear(fim);
    await usuario.type(fim, "17:00");
    await usuario.selectOptions(within(dialogo).getByLabelText("Sala (opcional)"), SALA_2);
    await usuario.click(within(dialogo).getByRole("button", { name: "Incluir horário" }));
    const lista = await within(dialogo).findByRole("list", { name: "Horários de atendimento" });
    expect(lista).toHaveTextContent("Quarta, 08:00 às 17:00 · Sala 2");
    expect(api.doCaminho("POST", `/profissionais/${BRUNO}/disponibilidades`)[0]?.corpo).toEqual({
      dia_semana: 3,
      hora_inicio: "08:00",
      hora_fim: "17:00",
      sala_id: SALA_2,
    });
  });

  it("remove um horário depois de confirmar", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("gestor", { "DELETE /disponibilidades/disp-1": { status: 204 } });
    await usuario.click(await screen.findByRole("button", { name: "Horários de Ana Souza" }));
    const dialogo = screen.getByRole("dialog", { name: "Horários de Ana Souza" });
    await usuario.click(
      await within(dialogo).findByRole("button", {
        name: "Remover Segunda, 08:00 às 12:00 · Sala 2",
      }),
    );
    expect(api.doCaminho("DELETE", "/disponibilidades/disp-1")).toHaveLength(0);
    await usuario.click(within(dialogo).getByRole("button", { name: "Confirmar remoção" }));
    expect(
      await within(dialogo).findByText("Nenhum horário de atendimento cadastrado."),
    ).toBeInTheDocument();
    expect(api.doCaminho("DELETE", "/disponibilidades/disp-1")).toHaveLength(1);
  });

  it("profissional edita só os próprios horários", async () => {
    const usuario = userEvent.setup();
    renderizar("profissional");
    await usuario.click(await screen.findByRole("button", { name: "Horários de Bruno Lima" }));
    let dialogo = screen.getByRole("dialog", { name: "Horários de Bruno Lima" });
    await within(dialogo).findByText("Nenhum horário de atendimento cadastrado.");
    expect(
      within(dialogo).queryByRole("button", { name: "Incluir horário" }),
    ).not.toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Fechar" }));

    await usuario.click(screen.getByRole("button", { name: "Horários de Ana Souza" }));
    dialogo = screen.getByRole("dialog", { name: "Horários de Ana Souza" });
    expect(await within(dialogo).findByRole("button", { name: /^Remover/ })).toBeInTheDocument();
    expect(within(dialogo).getByRole("button", { name: "Incluir horário" })).toBeInTheDocument();
  });

  it("valida a faixa semanal", () => {
    expect(
      validarFaixa({ hora_inicio: "08:00", hora_fim: "12:00", vigente_de: "", vigente_ate: "" }),
    ).toEqual({});
    expect(
      validarFaixa({
        hora_inicio: "8h",
        hora_fim: "12:00",
        vigente_de: "2026-05-01",
        vigente_ate: "2026-04-01",
      }),
    ).toEqual({
      hora_inicio: "Informe o início, como 08:00.",
      vigente_ate: "O fim da vigência não pode ser antes do início.",
    });
  });
});
