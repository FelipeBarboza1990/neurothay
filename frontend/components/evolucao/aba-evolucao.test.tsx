import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AbaEvolucao } from "@/components/evolucao/aba-evolucao";
import type { Evolucao } from "@/lib/api/tipos";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { AGORA, ANA, LUCAS, usuarioNoContexto } from "@/tests/dados-agenda";
import {
  AREAS,
  COMUNICACAO,
  EVOLUCAO,
  OBJ_ESCALA,
  OBJ_PCT,
  OBSERVACAO_ANA,
  OBSERVACAO_BRUNO,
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

const CAMINHO = `/criancas/${LUCAS}/evolucao`;
const OBS = `/criancas/${LUCAS}/observacoes-profissionais`;

const COMPARACAO = {
  ...EVOLUCAO,
  periodo: { de: "2025-12-09", ate: "2026-03-10" },
  comparacao: { de: "2025-09-09", ate: "2025-12-08" },
  objetivos: [
    { ...EVOLUCAO.objetivos[0], media_periodo: 57.5, media_comparacao: 31.25, delta: 26.25 },
    { ...EVOLUCAO.objetivos[1], media_periodo: 2, media_comparacao: 2.5, delta: -0.5 },
    { ...EVOLUCAO.objetivos[2], media_periodo: null, media_comparacao: 40, delta: null },
  ],
  habilidades: [
    { ...EVOLUCAO.habilidades[0], media_periodo: 57.5, media_comparacao: 50, delta: 7.5 },
  ],
} as Evolucao;

function renderizar(extras: Parameters<typeof criarApiFalsa>[0] = {}) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional", usuarioNoContexto("profissional", ANA)),
    "GET /areas": json({ dados: AREAS }),
    [`GET ${CAMINHO}`]: ({ url }) =>
      json(url.searchParams.has("comparar_de") ? COMPARACAO : EVOLUCAO),
    [`GET ${OBS}`]: json({
      dados: [OBSERVACAO_ANA, OBSERVACAO_BRUNO],
      paginacao: { proximo_cursor: null },
    }),
    ...extras,
  });
  return { ...renderComSessao(<AbaEvolucao criancaId={LUCAS} />, api.cliente), api };
}

describe("AbaEvolucao", () => {
  it("desenha um gráfico por objetivo com descrição, meta e a tabela como alternativa", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar();
    const grafico = await screen.findByRole("img", { name: new RegExp(`^${OBJ_PCT.descricao}`) });
    expect(grafico).toHaveAccessibleName(
      `${OBJ_PCT.descricao}. Percentual (0 a 100%). 2 medidas de 09/09/2025 a 10/03/2026: 03/03/2026, 55%; 05/03/2026, 60%. Meta: 80%.`,
    );
    expect(grafico.querySelectorAll("circle")).toHaveLength(2);
    expect(within(grafico).getByText("Meta: 80%", { exact: false })).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: new RegExp(`^${OBJ_ESCALA.descricao}`) }),
    ).toHaveAccessibleName(expect.stringContaining("06/03/2026, nível 2. Meta: nível 3."));

    const cartao = grafico.closest("article") as HTMLElement;
    await usuario.click(within(cartao).getByText("Ver dados em tabela"));
    const tabela = within(cartao).getByRole("table");
    expect(
      within(tabela)
        .getAllByRole("row")
        .map((r) => r.textContent),
    ).toEqual(["DataMedida", "03/03/202655%", "05/03/202660%"]);

    expect(screen.getByText(/90% de presença no período \(9 de 10 sessões/)).toBeInTheDocument();
    const objetivos = screen.getByRole("region", { name: "Objetivos" });
    expect(objetivos).toHaveTextContent("alcançados1");
    expect(objetivos).toHaveTextContent("em andamento3");
    expect(objetivos).toHaveTextContent("Nomear 20 figuras do cotidiano");
    expect(api.doCaminho("GET", CAMINHO)[0]?.url.searchParams.get("de")).toBe("2025-09-09");
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("filtra por área na API e troca para a visão por habilidade", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar();
    await screen.findByRole("img", { name: new RegExp(`^${OBJ_PCT.descricao}`) });
    await usuario.selectOptions(screen.getByLabelText("Área"), COMUNICACAO);
    await waitFor(() =>
      expect(api.doCaminho("GET", CAMINHO).at(-1)?.url.searchParams.get("area_id")).toBe(
        COMUNICACAO,
      ),
    );
    await usuario.click(await screen.findByRole("button", { name: "Por habilidade" }));
    expect(screen.getByRole("button", { name: "Por habilidade" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(
      screen.getByRole("img", { name: /^Pedir ajuda\. Média normalizada/ }),
    ).toHaveAccessibleName(expect.stringContaining("05/03/2026, 60 de 100"));
  });

  it("compara dois períodos mostrando as médias e a variação calculadas pela API", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar();
    const secao = await screen.findByRole("region", { name: "Comparar dois períodos" });
    const periodoA = within(secao).getByRole("group", { name: "Período A" });
    await usuario.clear(within(periodoA).getByLabelText("Até"));
    await usuario.click(within(secao).getByRole("button", { name: "Comparar" }));
    expect(within(periodoA).getByLabelText("De")).toHaveAccessibleDescription(
      "Informe as duas datas do período.",
    );
    await usuario.type(within(periodoA).getByLabelText("Até"), "2025-12-08");
    await usuario.click(within(secao).getByRole("button", { name: "Comparar" }));

    const tabela = await within(secao).findByRole("table");
    const linhas = within(tabela)
      .getAllByRole("row")
      .slice(1)
      .map((r) =>
        within(r)
          .getAllByRole("cell")
          .slice(0, 5)
          .map((c) => c.textContent),
      );
    expect(linhas).toEqual([
      [OBJ_PCT.descricao, "Percentual (0 a 100%)", "31,25%", "57,5%", "+26,25 p.p."],
      [OBJ_ESCALA.descricao, "Escala de 0 a 4", "nível 2,5", "nível 2", "−0,5 nível"],
      ["Nomear 20 figuras do cotidiano", "Percentual (0 a 100%)", "40%", "—", "—"],
      ["Habilidade: Pedir ajuda", "média normalizada (0 a 100)", "50", "57,5", "+7,5 p.p."],
    ]);
    const pedido = api.doCaminho("GET", CAMINHO).at(-1)?.url.searchParams;
    expect(Object.fromEntries(pedido ?? [])).toEqual({
      de: "2025-12-09",
      ate: "2026-03-10",
      comparar_de: "2025-09-09",
      comparar_ate: "2025-12-08",
    });
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("observações: registra nova e só o autor invalida a própria", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      [`POST ${OBS}`]: ({ corpo }) =>
        json({ ...OBSERVACAO_ANA, id: "obs-3", ...(corpo as object) }, 201),
      [`POST /observacoes-profissionais/${OBSERVACAO_ANA.id}/invalidar`]: json({
        ...OBSERVACAO_ANA,
        invalidada_em: "2026-03-10T13:00:00Z",
      }),
    });
    const secao = await screen.findByRole("region", { name: "Observações dos profissionais" });
    expect(await within(secao).findByText(OBSERVACAO_BRUNO.texto)).toBeInTheDocument();
    expect(within(secao).getAllByRole("button", { name: /^Invalidar/ })).toHaveLength(1);

    await usuario.click(within(secao).getByRole("button", { name: "Nova observação" }));
    const nova = screen.getByRole("dialog", { name: "Nova observação" });
    await usuario.type(within(nova).getByLabelText("Observação"), "Chegou tranquilo.");
    await usuario.click(within(nova).getByRole("button", { name: "Registrar observação" }));
    await waitFor(() => expect(api.doCaminho("POST", OBS)).toHaveLength(1));
    expect(api.doCaminho("POST", OBS)[0]?.corpo).toEqual({
      texto: "Chegou tranquilo.",
      data_referencia: "2026-03-10",
    });

    await usuario.click(
      await within(secao).findByRole("button", { name: /^Invalidar observação/ }),
    );
    const dialogo = screen.getByRole("alertdialog", { name: "Invalidar observação" });
    await usuario.type(within(dialogo).getByLabelText("Motivo"), "Era de outra criança");
    await usuario.click(within(dialogo).getByRole("button", { name: "Invalidar observação" }));
    expect(await within(secao).findByText(/Invalidada em/)).toBeInTheDocument();
    expect(within(secao).queryAllByRole("button", { name: /^Invalidar/ })).toHaveLength(0);
  });
});
