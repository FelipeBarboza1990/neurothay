import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AbaPlano } from "@/components/plano/aba-plano";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { AGORA, ANA, LUCAS, usuarioNoContexto } from "@/tests/dados-agenda";
import { MEMBRO } from "@/tests/dados-crianca";
import {
  AREAS,
  AUTONOMIA,
  HABILIDADES,
  OBJ_PCT,
  PLANO_RASCUNHO,
  PLANO_VIGENTE,
  RESUMO_ANTIGO,
  RESUMO_RASCUNHO,
  RESUMO_VIGENTE,
} from "@/tests/dados-plano";

vi.mock("next/navigation", () => ({
  usePathname: () => `/criancas/${LUCAS}`,
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: AGORA });
});
afterEach(() => {
  vi.useRealTimers();
});

const PLANOS = `/criancas/${LUCAS}/planos`;

function renderizar(extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional", usuarioNoContexto("profissional", ANA)),
    [`GET ${PLANOS}`]: json({ dados: [RESUMO_ANTIGO, RESUMO_VIGENTE, RESUMO_RASCUNHO] }),
    "GET /planos/pl-1": json({ ...PLANO_VIGENTE, ...RESUMO_ANTIGO }),
    "GET /planos/pl-2": { ...json(PLANO_VIGENTE), cabecalhos: { etag: '"pv2"' } },
    "GET /planos/pl-3": json(PLANO_RASCUNHO),
    "GET /areas": json({ dados: AREAS }),
    "GET /habilidades": json({ dados: HABILIDADES }),
    [`GET /criancas/${LUCAS}/equipe`]: json({
      dados: [{ ...MEMBRO, profissional: { ...MEMBRO.profissional, id: ANA } }],
    }),
    ...extras,
  });
  return {
    ...renderComSessao(<AbaPlano criancaId={LUCAS} nomeCrianca="Lucas F." />, api.cliente),
    api,
  };
}

describe("AbaPlano", () => {
  it("plano vigente é só leitura: objetivos por área, sem edição de conteúdo", async () => {
    const { container } = renderizar();
    expect(
      await screen.findByRole("heading", { name: "Plano terapêutico · versão 2" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { level: 3, name: "Comunicação" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Autonomia" })).toBeInTheDocument();
    expect(
      screen.getByText("Fonoaudiologia com Ana Souza: 2x por semana (50 min)", {
        selector: "span",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Alcançado em 12/02/2026")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Novo objetivo" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Editar objetivo/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Adicionar/ })).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /^Atualizar situação/ })).toHaveLength(4);
    expect(
      screen.getByRole("button", { name: "Continuar revisão (rascunho)" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/O sistema não sugere diagnóstico nem tratamento/)).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("no rascunho, adiciona objetivo com medida em escala, validando antes de enviar", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar({
      "POST /planos/pl-3/objetivos": ({ corpo }) =>
        json({ ...OBJ_PCT, id: "novo", ...(corpo as object) }, 201),
    });
    await usuario.click(
      await screen.findByRole("button", { name: "Continuar revisão (rascunho)" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Plano terapêutico · versão 3" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /^Editar objetivo Pedir ajuda/ }),
    ).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Novo objetivo" }));
    const dialogo = screen.getByRole("dialog", { name: "Novo objetivo" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Adicionar objetivo" }));
    expect(within(dialogo).getByLabelText("Área")).toHaveAccessibleDescription("Escolha a área.");
    expect(within(dialogo).getByLabelText("Critério de alcance")).toHaveAccessibleDescription(
      "Defina o critério de alcance.",
    );
    expect(api.doCaminho("POST", "/planos/pl-3/objetivos")).toHaveLength(0);

    await usuario.selectOptions(within(dialogo).getByLabelText("Área"), AUTONOMIA);
    await usuario.selectOptions(within(dialogo).getByLabelText("Horizonte"), "medio");
    await usuario.type(within(dialogo).getByLabelText("Objetivo"), "Recortar em linha reta");
    await usuario.type(
      within(dialogo).getByLabelText("Critério de alcance"),
      "Nível 3 em 4 sessões",
    );
    await usuario.selectOptions(within(dialogo).getByLabelText("Tipo de medida"), "escala");
    await usuario.clear(within(dialogo).getByLabelText("Maior nível"));
    await usuario.type(within(dialogo).getByLabelText("Maior nível"), "0");
    await usuario.type(within(dialogo).getByLabelText("Nível da meta (opcional)"), "3");
    await usuario.click(within(dialogo).getByRole("checkbox", { name: "Vestir-se" }));
    await usuario.click(within(dialogo).getByRole("button", { name: "Adicionar objetivo" }));
    expect(within(dialogo).getByLabelText("Maior nível")).toHaveAccessibleDescription(
      "O maior nível precisa ser maior que o menor.",
    );
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.clear(within(dialogo).getByLabelText("Maior nível"));
    await usuario.type(within(dialogo).getByLabelText("Maior nível"), "4");
    await usuario.type(
      within(dialogo).getByLabelText("O que significa o maior nível (opcional)"),
      "independente",
    );
    await usuario.click(within(dialogo).getByRole("button", { name: "Adicionar objetivo" }));

    await waitFor(() => expect(api.doCaminho("POST", "/planos/pl-3/objetivos")).toHaveLength(1));
    expect(api.doCaminho("POST", "/planos/pl-3/objetivos")[0]?.corpo).toEqual({
      area_id: AUTONOMIA,
      horizonte: "medio",
      descricao: "Recortar em linha reta",
      criterio_alcance: "Nível 3 em 4 sessões",
      tipo_medida: "escala",
      escala_min: 0,
      escala_max: 4,
      escala_rotulos: { "4": "independente" },
      meta_valor: 3,
      habilidade_ids: ["hb000000-0000-4000-8000-000000000002"],
      visivel_responsaveis: false,
    });
    expect(await screen.findByText("Objetivo adicionado ao rascunho.")).toBeInTheDocument();
  });

  it("publicar exige a data da próxima revisão, depois do início da vigência", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "POST /planos/pl-3/publicar": ({ corpo }) =>
        json({ ...PLANO_RASCUNHO, status: "vigente", ...(corpo as object) }),
    });
    await usuario.click(
      await screen.findByRole("button", { name: "Continuar revisão (rascunho)" }),
    );
    await usuario.click(await screen.findByRole("button", { name: "Publicar" }));
    const dialogo = screen.getByRole("dialog", { name: "Publicar a versão 3" });
    expect(dialogo).toHaveTextContent("a versão 2 fica guardada");
    expect(within(dialogo).getByLabelText("Vigente desde")).toHaveValue("2026-03-10");
    await usuario.click(within(dialogo).getByRole("button", { name: "Publicar plano" }));
    expect(within(dialogo).getByLabelText("Data da próxima revisão")).toHaveAccessibleDescription(
      expect.stringContaining("Informe a data da próxima revisão."),
    );
    await usuario.type(within(dialogo).getByLabelText("Data da próxima revisão"), "2026-03-01");
    await usuario.click(within(dialogo).getByRole("button", { name: "Publicar plano" }));
    expect(within(dialogo).getByLabelText("Data da próxima revisão")).toHaveAccessibleDescription(
      expect.stringContaining("A revisão precisa ser depois do início da vigência."),
    );
    expect(api.doCaminho("POST", "/planos/pl-3/publicar")).toHaveLength(0);

    await usuario.clear(within(dialogo).getByLabelText("Data da próxima revisão"));
    await usuario.type(within(dialogo).getByLabelText("Data da próxima revisão"), "2026-06-10");
    await usuario.click(within(dialogo).getByRole("button", { name: "Publicar plano" }));
    expect(
      await screen.findByText("Plano publicado: a versão 3 está vigente."),
    ).toBeInTheDocument();
    expect(api.doCaminho("POST", "/planos/pl-3/publicar")[0]?.corpo).toEqual({
      vigente_desde: "2026-03-10",
      data_proxima_revisao: "2026-06-10",
    });
    expect(api.doCaminho("GET", PLANOS)).toHaveLength(2);
  });

  it("no vigente, só a situação do objetivo muda (alcançado com a data)", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      [`PATCH /objetivos/${OBJ_PCT.id}`]: ({ corpo }) => json({ ...OBJ_PCT, ...(corpo as object) }),
    });
    await usuario.click(
      await screen.findByRole("button", { name: `Atualizar situação de ${OBJ_PCT.descricao}` }),
    );
    const dialogo = screen.getByRole("dialog", { name: "Atualizar situação do objetivo" });
    await usuario.selectOptions(within(dialogo).getByLabelText("Situação"), "alcancado");
    expect(within(dialogo).getByLabelText("Alcançado em")).toHaveValue("2026-03-10");
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar situação" }));
    expect(await screen.findByText("Situação atualizada: Alcançado.")).toBeInTheDocument();
    expect(api.doCaminho("PATCH", `/objetivos/${OBJ_PCT.id}`)[0]?.corpo).toEqual({
      status: "alcancado",
      alcancado_em: "2026-03-10",
    });
  });

  it("versão anterior abre só para leitura", async () => {
    const usuario = userEvent.setup();
    renderizar();
    await usuario.click(await screen.findByRole("button", { name: "Ver versão 1" }));
    expect(await screen.findByText("Versão anterior, somente leitura.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Atualizar situação/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Novo objetivo" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Publicar" })).not.toBeInTheDocument();
  });

  it("sem rascunho, “Revisar plano” cria o rascunho copiando o vigente", async () => {
    const usuario = userEvent.setup();
    let lista = [RESUMO_ANTIGO, RESUMO_VIGENTE];
    const { api } = renderizar({
      [`GET ${PLANOS}`]: () => json({ dados: lista }),
      [`POST ${PLANOS}`]: () => {
        lista = [...lista, RESUMO_RASCUNHO];
        return json(PLANO_RASCUNHO, 201);
      },
    });
    await usuario.click(await screen.findByRole("button", { name: "Revisar plano" }));
    expect(
      await screen.findByRole("heading", { name: "Plano terapêutico · versão 3" }),
    ).toBeInTheDocument();
    expect(api.doCaminho("POST", PLANOS)[0]?.corpo).toEqual({ copiar_vigente: true });
    expect(screen.getByRole("button", { name: "Novo objetivo" })).toBeInTheDocument();
  });

  it("criança sem plano: cria o primeiro rascunho vazio", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      [`GET ${PLANOS}`]: json({ dados: [] }),
      [`POST ${PLANOS}`]: json({ ...PLANO_RASCUNHO, versao: 1, objetivos: [] }, 201),
    });
    expect(await screen.findByText(/ainda não tem plano terapêutico/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Criar plano" }));
    await waitFor(() => expect(api.doCaminho("POST", PLANOS)).toHaveLength(1));
    expect(api.doCaminho("POST", PLANOS)[0]?.corpo).toEqual({ copiar_vigente: false });
  });
});
