import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { PerfilCrianca } from "@/components/criancas/perfil-crianca";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, problema, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import {
  CONSENTIMENTO,
  CRIANCA,
  ID_CRIANCA,
  MAE,
  MEMBRO,
  PAI,
  PERFIL_CLINICO,
  TERMO,
} from "@/tests/dados-crianca";

vi.mock("next/navigation", () => ({
  usePathname: () => `/criancas/${ID_CRIANCA}`,
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const BASE = `/criancas/${ID_CRIANCA}`;

function renderizar(perfil: string, extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao(perfil),
    [`GET ${BASE}`]: { ...json(CRIANCA), cabecalhos: { etag: '"c1"' } },
    [`GET ${BASE}/responsaveis`]: json({ dados: [MAE, PAI] }),
    [`GET ${BASE}/consentimentos`]: json({ dados: [CONSENTIMENTO] }),
    [`GET ${BASE}/equipe`]: json({ dados: [MEMBRO] }),
    [`GET ${BASE}/perfil-clinico`]: { ...json(PERFIL_CLINICO), cabecalhos: { etag: '"p7"' } },
    "GET /termos-consentimento": json({ dados: [TERMO] }),
    ...extras,
  });
  return { ...renderComSessao(<PerfilCrianca id={ID_CRIANCA} />, api.cliente), api };
}

describe("PerfilCrianca — recepção", () => {
  it("mostra cadastro e responsável legal, sem nenhum dado clínico nem chamada ao perfil clínico", async () => {
    const { api, container } = renderizar("recepcao");
    expect(await screen.findByRole("heading", { level: 1, name: "Lucas F." })).toBeInTheDocument();
    expect(
      await screen.findByText(/Responsável legal: Mariana Ferreira \(mãe\)/),
    ).toBeInTheDocument();
    expect(screen.getByText("***.***.***-45")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Resumo sensorial" })).not.toBeInTheDocument();
    expect(screen.queryByText(/sons altos/)).not.toBeInTheDocument();
    expect(screen.queryByText("TEA")).not.toBeInTheDocument();
    expect(screen.getByText(/vistos só pelos profissionais da equipe/)).toBeInTheDocument();
    expect(api.doCaminho("GET", `${BASE}/perfil-clinico`)).toHaveLength(0);
    for (const aba of [/Plano terapêutico/, /Evolução/, /Sessões/, /Relatórios/]) {
      expect(screen.queryByRole("tab", { name: aba })).not.toBeInTheDocument();
    }
    expect(
      api.chamadas.some((c) =>
        /planos|evolucao|sessoes|relatorios|atividades|observacoes/.test(c.caminho),
      ),
    ).toBe(false);
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("adiciona responsável: cadastra a pessoa e cria o vínculo com a criança", async () => {
    const usuario = userEvent.setup();
    const novo = { ...PAI.responsavel, id: "r-avo", nome: "Rosa Lima" };
    const { api, container } = renderizar("recepcao", {
      "POST /responsaveis": json(novo, 201),
      [`POST ${BASE}/responsaveis`]: ({ corpo }) =>
        json({ ...PAI, id: "cr-avo", responsavel: novo, ...(corpo as object) }, 201),
    });
    await usuario.click(await screen.findByRole("tab", { name: "Família" }));
    expect(await screen.findByRole("heading", { name: "Mariana Ferreira" })).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Adicionar responsável" }));
    const dialogo = screen.getByRole("dialog", { name: "Adicionar responsável" });
    expect(within(dialogo).getByLabelText("Nome do responsável")).toHaveFocus();

    await usuario.click(within(dialogo).getByRole("button", { name: "Adicionar responsável" }));
    expect(within(dialogo).getByLabelText("Nome do responsável")).toHaveAccessibleDescription(
      "Informe o nome.",
    );
    expect(within(dialogo).getByLabelText("Parentesco")).toHaveAccessibleDescription(
      "Escolha o parentesco.",
    );
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.type(within(dialogo).getByLabelText("Nome do responsável"), "Rosa Lima");
    await usuario.type(within(dialogo).getByLabelText("Telefone (opcional)"), "(11) 98888-7777");
    await usuario.selectOptions(within(dialogo).getByLabelText("Parentesco"), "avo");
    await usuario.click(within(dialogo).getByRole("button", { name: "Adicionar responsável" }));

    expect(await screen.findByRole("heading", { name: "Rosa Lima" })).toBeInTheDocument();
    expect(api.doCaminho("POST", "/responsaveis")[0]?.corpo).toEqual({
      nome: "Rosa Lima",
      telefone: "11988887777",
    });
    expect(api.doCaminho("POST", `${BASE}/responsaveis`)[0]?.corpo).toEqual({
      responsavel_id: "r-avo",
      parentesco: "avo",
      representante_legal: false,
      pode_acessar_portal: false,
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("convida para o portal o responsável liberado, com o id do cadastro", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      "POST /convites": ({ corpo }) =>
        json({ id: "cv", expira_em: "2099-01-01T00:00:00Z", ...(corpo as object) }, 201),
    });
    await usuario.click(await screen.findByRole("tab", { name: "Família" }));
    await usuario.click(
      await screen.findByRole("button", { name: "Convidar para o portal Mariana Ferreira" }),
    );
    await usuario.click(screen.getByRole("button", { name: "Enviar convite" }));
    await waitFor(() => expect(api.doCaminho("POST", "/convites")).toHaveLength(1));
    expect(api.doCaminho("POST", "/convites")[0]?.corpo).toEqual({
      email: "mariana@familia.example",
      perfil: "responsavel",
      responsavel_id: "r-mae",
    });
  });

  it("consentimentos: registro desativado com a explicação; revogação em nome do representante legal", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar("recepcao", {
      [`POST /consentimentos/${CONSENTIMENTO.id}/revogar`]: ({ corpo }) =>
        json({
          ...CONSENTIMENTO,
          revogado_em: "2026-03-10T12:00:00Z",
          motivo_revogacao: (corpo as { motivo?: string }).motivo ?? null,
        }),
    });
    await usuario.click(await screen.findByRole("tab", { name: "Consentimentos" }));
    const registrar = await screen.findByRole("button", { name: "Registrar consentimento" });
    expect(registrar).toBeDisabled();
    expect(registrar).toHaveAccessibleDescription(
      "O registro do termo assinado chega com o envio de documentos.",
    );
    expect(await screen.findByText("Ativo")).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: /Registrar revogação/ }));
    const dialogo = screen.getByRole("alertdialog", { name: "Registrar revogação" });
    expect(within(dialogo).getByRole("button", { name: "Cancelar" })).toHaveFocus();
    const quem = within(dialogo).getByLabelText("Representante legal que pediu");
    expect(
      within(quem)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Mariana Ferreira (mãe)"]);
    await usuario.type(within(dialogo).getByLabelText("Motivo (opcional)"), "Mudança de cidade");
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar revogação" }));

    expect(await screen.findByText(/Revogado em/)).toBeInTheDocument();
    expect(api.doCaminho("POST", `/consentimentos/${CONSENTIMENTO.id}/revogar`)[0]?.corpo).toEqual({
      responsavel_id: "r-mae",
      motivo: "Mudança de cidade",
    });
  });

  it("sem representante legal, avisa e não deixa revogar", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      [`GET ${BASE}/responsaveis`]: json({ dados: [{ ...MAE, representante_legal: false }] }),
    });
    await usuario.click(await screen.findByRole("tab", { name: "Consentimentos" }));
    expect(await screen.findByText("Sem representante legal")).toBeInTheDocument();
    await usuario.click(await screen.findByRole("button", { name: /Registrar revogação/ }));
    const dialogo = screen.getByRole("alertdialog");
    expect(within(dialogo).getByText(/Nenhum representante legal ativo/)).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole("button", { name: "Registrar revogação" }));
    expect(
      within(dialogo).queryByLabelText("Representante legal que pediu"),
    ).not.toBeInTheDocument();
    expect(api.doCaminho("POST", `/consentimentos/${CONSENTIMENTO.id}/revogar`)).toHaveLength(0);
  });

  it("edita o cadastro mandando o ETag em If-Match", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("recepcao", {
      [`PATCH ${BASE}`]: ({ corpo }) => ({
        ...json({ ...CRIANCA, ...(corpo as object) }),
        cabecalhos: { etag: '"c2"' },
      }),
    });
    await usuario.click(await screen.findByRole("button", { name: "Editar cadastro" }));
    const preferido = screen.getByLabelText("Como prefere ser chamada (opcional)");
    await usuario.clear(preferido);
    await usuario.type(preferido, "Luquinhas");
    await usuario.click(screen.getByRole("button", { name: "Salvar cadastro" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Luquinhas" })).toBeInTheDocument();
    const [patch] = api.doCaminho("PATCH", BASE);
    expect(patch?.ifMatch).toBe('"c1"');
    expect(patch?.corpo).toMatchObject({ nome: "Lucas Ferreira", nome_preferido: "Luquinhas" });
  });
});

describe("PerfilCrianca — profissional", () => {
  it("cabeçalho com alerta sensorial e o que ajuda; perfil clínico com diagnóstico e fonte", async () => {
    const { container } = renderizar("profissional");
    const resumo = await screen.findByRole("region", { name: "Resumo sensorial" });
    expect(resumo).toHaveTextContent("sons altos e repentinos");
    expect(resumo).toHaveTextContent("O que ajuda: fone abafador; sala com luz reduzida");
    expect(screen.getByText("informado pelo responsável")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Editar Dinossauros" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Editar cadastro" })).not.toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("salva o perfil clínico com If-Match e inclui interesse", async () => {
    const usuario = userEvent.setup();
    let interesses = PERFIL_CLINICO.interesses;
    const { api, container } = renderizar("profissional", {
      [`GET ${BASE}/perfil-clinico`]: () => ({
        ...json({ ...PERFIL_CLINICO, interesses }),
        cabecalhos: { etag: '"p9"' },
      }),
      [`PUT ${BASE}/perfil-clinico`]: ({ corpo }) => ({
        ...json({ ...PERFIL_CLINICO, ...(corpo as object) }),
        cabecalhos: { etag: '"p8"' },
      }),
      [`POST ${BASE}/itens-perfil`]: ({ corpo }) => {
        const item = { id: "i2", ...(corpo as { tipo: "interesse"; descricao: string }) };
        interesses = [...interesses, item];
        return json(item, 201);
      },
    });
    await usuario.click(await screen.findByRole("button", { name: "Editar perfil" }));
    const dialogo = screen.getByRole("dialog", { name: "Editar perfil clínico" });
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.type(within(dialogo).getByLabelText("Novo recurso"), "Gestos{Enter}");
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar perfil" }));
    await waitFor(() => expect(api.doCaminho("PUT", `${BASE}/perfil-clinico`)).toHaveLength(1));
    const [put] = api.doCaminho("PUT", `${BASE}/perfil-clinico`);
    expect(put?.ifMatch).toBe('"p9"');
    expect(put?.corpo).toMatchObject({
      nivel_suporte: 2,
      nivel_suporte_fonte: "informado_por_responsavel",
      comunicacao_tipo: "verbal",
      recursos_comunicacao: ["Cartões com figuras", "Gestos"],
      historico_desenvolvimento: {
        marcos: [{ marco: "Andou", idade_meses: 15 }],
        historico_escolar: "1º ano, com mediadora.",
      },
    });

    await usuario.click(screen.getByRole("button", { name: "Adicionar interesse" }));
    const item = screen.getByRole("dialog", { name: "Novo interesse" });
    await usuario.type(within(item).getByLabelText("Interesse ou preferência"), "Trens");
    await usuario.click(within(item).getByRole("button", { name: "Salvar" }));
    expect(await screen.findByRole("button", { name: "Editar Trens" })).toBeInTheDocument();
    expect(api.doCaminho("POST", `${BASE}/itens-perfil`)[0]?.corpo).toEqual({
      tipo: "interesse",
      descricao: "Trens",
      observacao: "",
    });
  });

  it("sensibilidade exige sistema e reação antes de enviar", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar("profissional");
    await usuario.click(
      await screen.findByRole("button", { name: "Adicionar sensibilidade sensorial" }),
    );
    const dialogo = screen.getByRole("dialog", { name: "Nova sensibilidade sensorial" });
    await usuario.type(within(dialogo).getByLabelText("Situação ou estímulo"), "Cheiro forte");
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar" }));
    expect(within(dialogo).getByLabelText("Sistema sensorial")).toHaveAccessibleDescription(
      "Escolha o sistema sensorial.",
    );
    expect(api.doCaminho("POST", `${BASE}/itens-perfil`)).toHaveLength(0);
    await usuario.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("fora da equipe: bloqueado com explicação, sem dados", async () => {
    renderizar("profissional", {
      [`GET ${BASE}`]: problema(403, "fora_da_equipe"),
    });
    expect(
      await screen.findByRole("heading", { name: "Sem acesso a esta criança" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/não faz parte da equipe/);
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
  });
});

describe("PerfilCrianca — abas clínicas", () => {
  it("profissional vê Plano, Evolução e Sessões, e `?aba=sessoes` abre direto a aba", async () => {
    const api = criarApiFalsa({
      ...rotasSessao("profissional"),
      [`GET ${BASE}`]: json(CRIANCA),
      [`GET ${BASE}/responsaveis`]: json({ dados: [MAE] }),
      [`GET ${BASE}/perfil-clinico`]: json(PERFIL_CLINICO),
      [`GET ${BASE}/planos`]: json({ dados: [] }),
      [`GET ${BASE}/equipe`]: json({ dados: [] }),
      "GET /sessoes": json({ dados: [], paginacao: { proximo_cursor: null } }),
    });
    renderComSessao(<PerfilCrianca id={ID_CRIANCA} abaInicial="sessoes" />, api.cliente);
    expect(await screen.findByRole("tab", { name: "Sessões" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "Plano terapêutico" })).toBeEnabled();
    expect(screen.getByRole("tab", { name: "Evolução" })).toBeEnabled();
    expect(screen.getByRole("tab", { name: "Relatórios" })).toBeEnabled();
    expect(
      await screen.findByText("Nenhuma sessão registrada com estes filtros."),
    ).toBeInTheDocument();
  });

  it("gestor não vê as abas clínicas nem abre por `?aba=plano`", async () => {
    const api = criarApiFalsa({
      ...rotasSessao("gestor"),
      [`GET ${BASE}`]: json(CRIANCA),
      [`GET ${BASE}/responsaveis`]: json({ dados: [MAE] }),
    });
    renderComSessao(<PerfilCrianca id={ID_CRIANCA} abaInicial="plano" />, api.cliente);
    expect(await screen.findByRole("tab", { name: "Visão geral" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(
      screen.queryByRole("tab", { name: /Plano|Evolução|Sessões|Relatórios/ }),
    ).not.toBeInTheDocument();
    expect(api.chamadas.some((c) => /planos|evolucao|sessoes|perfil-clinico/.test(c.caminho))).toBe(
      false,
    );
  });
});

describe("PerfilCrianca — gestor", () => {
  it("inclui profissional na equipe e encerra participação", async () => {
    const usuario = userEvent.setup();
    const bruno = {
      ...MEMBRO.profissional,
      id: "b0000000-0000-4000-8000-00000000b0b0",
      nome: "Bruno Lima",
      profissao: "terapia_ocupacional" as const,
    };
    const carla = {
      ...MEMBRO.profissional,
      id: "c0000000-0000-4000-8000-00000000c0c0",
      nome: "Carla Mendes",
      profissao: "psicologia" as const,
      conselho_sigla: "CRP",
      conselho_numero: "06/12345",
      conselho_uf: "SP",
    };
    const { api, container } = renderizar("gestor", {
      "GET /profissionais": json({
        dados: [MEMBRO.profissional, bruno, carla],
        paginacao: { proximo_cursor: null },
      }),
      [`POST ${BASE}/equipe`]: ({ corpo }) =>
        json(
          {
            id: "eq-2",
            profissional: bruno,
            inicio: "2026-03-10",
            fim: null,
            ...(corpo as object),
          },
          201,
        ),
      [`POST /equipe/${MEMBRO.id}/encerrar`]: ({ corpo }) =>
        json({ ...MEMBRO, ...(corpo as object) }),
    });
    expect(screen.queryByText(/sons altos/)).not.toBeInTheDocument();
    await usuario.click(await screen.findByRole("tab", { name: "Equipe" }));
    expect(await screen.findByText("Ana Souza")).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: "Incluir profissional" }));
    const dialogo = screen.getByRole("dialog", { name: "Incluir profissional na equipe" });
    // Ana já está na equipe: só Bruno e Carla aparecem, com profissão e conselho.
    await waitFor(() =>
      expect(
        within(dialogo)
          .getAllByRole("option")
          .map((o) => o.textContent),
      ).toEqual([
        "Selecione",
        "Bruno Lima · Terapia ocupacional",
        "Carla Mendes · Psicologia · CRP 06/12345/SP",
      ]),
    );
    expect(within(dialogo).getByLabelText("Buscar profissional")).toHaveFocus();
    await usuario.type(within(dialogo).getByLabelText("Buscar profissional"), "terapia");
    expect(within(dialogo).getAllByRole("option")).toHaveLength(2);
    expect(within(dialogo).getByLabelText("Profissional")).toHaveAccessibleDescription(
      "1 de 2 profissionais.",
    );
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.selectOptions(
      within(dialogo).getByLabelText("Profissional"),
      "b0000000-0000-4000-8000-00000000b0b0",
    );
    await usuario.click(within(dialogo).getByRole("button", { name: "Incluir na equipe" }));
    expect(await screen.findByText("Bruno Lima")).toBeInTheDocument();
    expect(api.doCaminho("POST", `${BASE}/equipe`)[0]?.corpo).toMatchObject({
      profissional_id: "b0000000-0000-4000-8000-00000000b0b0",
    });

    await usuario.click(screen.getByRole("button", { name: "Encerrar participação de Ana Souza" }));
    await usuario.click(screen.getByRole("button", { name: "Encerrar participação" }));
    await waitFor(() =>
      expect(api.doCaminho("POST", `/equipe/${MEMBRO.id}/encerrar`)).toHaveLength(1),
    );
  });
});

describe("PerfilCrianca — equipe sem a lista de profissionais", () => {
  it("se a lista de profissionais falhar, pede o identificador do cadastro e valida o formato", async () => {
    const usuario = userEvent.setup();
    const id = "3f1c2b8e-8a8d-4b8e-9a51-0c6a2d9e7f10";
    const { api } = renderizar("gestor", {
      [`POST ${BASE}/equipe`]: ({ corpo }) =>
        json({ ...MEMBRO, id: "eq-3", ...(corpo as object) }, 201),
    });
    await usuario.click(await screen.findByRole("tab", { name: "Equipe" }));
    await usuario.click(await screen.findByRole("button", { name: "Incluir profissional" }));
    const campo = await screen.findByLabelText("Identificador do cadastro do profissional");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await usuario.type(campo, "123");
    await usuario.click(screen.getByRole("button", { name: "Incluir na equipe" }));
    expect(campo).toHaveAccessibleDescription(
      expect.stringContaining("O identificador tem o formato"),
    );
    await usuario.clear(campo);
    await usuario.type(campo, id);
    await usuario.click(screen.getByRole("button", { name: "Incluir na equipe" }));
    await waitFor(() => expect(api.doCaminho("POST", `${BASE}/equipe`)).toHaveLength(1));
    expect(api.doCaminho("POST", `${BASE}/equipe`)[0]?.corpo).toMatchObject({
      profissional_id: id,
    });
  });
});

describe("PerfilCrianca — Família para a equipe clínica", () => {
  it("profissional vê as observações dos responsáveis e as atividades para casa", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa({
      ...rotasSessao("profissional"),
      [`GET ${BASE}`]: json(CRIANCA),
      [`GET ${BASE}/responsaveis`]: json({ dados: [MAE] }),
      [`GET ${BASE}/perfil-clinico`]: json(PERFIL_CLINICO),
      [`GET ${BASE}/planos`]: json({ dados: [] }),
      [`GET ${BASE}/atividades-casa`]: json({ dados: [] }),
      [`GET ${BASE}/observacoes-responsaveis`]: json({
        dados: [
          {
            id: "or-1",
            crianca_id: ID_CRIANCA,
            autor: { nome: "Mariana Ferreira", tipo: "responsavel" },
            texto: "Pediu água sozinho no almoço.",
            data_referencia: "2026-03-08",
            criado_em: "2026-03-08T15:00:00-03:00",
          },
        ],
        paginacao: { proximo_cursor: null },
      }),
    });
    const { container } = renderComSessao(<PerfilCrianca id={ID_CRIANCA} />, api.cliente);
    await usuario.click(await screen.findByRole("tab", { name: "Família" }));
    const obs = await screen.findByRole("region", { name: "Observações dos responsáveis" });
    expect(await within(obs).findByText("Pediu água sozinho no almoço.")).toBeInTheDocument();
    expect(within(obs).getByText("08/03/2026 · Mariana Ferreira")).toBeInTheDocument();
    expect(await screen.findByText("Nenhuma atividade para casa ainda.")).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
