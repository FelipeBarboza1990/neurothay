import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AbaRelatorios } from "@/components/relatorios/aba-relatorios";
import type { Relatorio, RelatorioResumo } from "@/lib/api/tipos";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, problema, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { AGORA, ANA, LUCAS, usuarioNoContexto } from "@/tests/dados-agenda";
import { MAE, PAI } from "@/tests/dados-crianca";
import { relatorio, resumoRelatorio } from "@/tests/dados-relatorios";

vi.mock("next/navigation", () => ({
  usePathname: () => `/criancas/${LUCAS}`,
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"], now: AGORA });
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const LISTA = `/criancas/${LUCAS}/relatorios`;
const RASCUNHO = resumoRelatorio({ id: "rel-1" });
const PRONTO = resumoRelatorio({
  id: "rel-2",
  titulo: "Evolução em terapia ocupacional",
  status: "finalizado",
  pdf_disponivel: true,
  finalizado_em: "2026-03-03T10:00:00-03:00",
});
const LIBERADO = resumoRelatorio({
  id: "rel-3",
  titulo: "Evolução multidisciplinar",
  status: "liberado_responsaveis",
  pdf_disponivel: true,
  liberado_em: "2026-01-10T10:00:00-03:00",
});

function renderizar(rotas: Parameters<typeof criarApiFalsa>[0]) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional", usuarioNoContexto("profissional", ANA)),
    ...rotas,
  });
  return {
    ...renderComSessao(<AbaRelatorios criancaId={LUCAS} responsaveis={[MAE, PAI]} />, api.cliente),
    api,
  };
}

const linha = (titulo: string) =>
  screen.getByRole("cell", { name: titulo }).closest("tr") as HTMLElement;

describe("AbaRelatorios — lista", () => {
  it("mostra a situação e só as ações que cada status permite", async () => {
    const { container } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [RASCUNHO, PRONTO, LIBERADO] }),
    });
    expect(await screen.findByRole("table", { name: "Relatórios da criança" })).toBeInTheDocument();

    const rascunho = linha(RASCUNHO.titulo);
    expect(within(rascunho).getByText("Rascunho")).toBeInTheDocument();
    expect(within(rascunho).getByRole("button", { name: /^Editar/ })).toBeInTheDocument();
    expect(within(rascunho).queryByRole("button", { name: /PDF/ })).not.toBeInTheDocument();
    expect(within(rascunho).queryByRole("button", { name: /Liberar/ })).not.toBeInTheDocument();

    const pronto = linha(PRONTO.titulo);
    expect(within(pronto).getByText("Finalizado · só a equipe")).toBeInTheDocument();
    expect(within(pronto).getByRole("button", { name: /^PDF/ })).toBeInTheDocument();
    expect(
      within(pronto).getByRole("button", { name: /^Liberar aos responsáveis/ }),
    ).toBeInTheDocument();

    const liberado = linha(LIBERADO.titulo);
    expect(within(liberado).getByText("Liberado aos responsáveis")).toBeInTheDocument();
    expect(within(liberado).queryByRole("button", { name: /Liberar/ })).not.toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("enquanto o PDF é gerado, consulta a lista de novo até ele ficar pronto", async () => {
    let pronto = false;
    const gerando = { ...PRONTO, pdf_disponivel: false };
    const { api } = renderizar({
      [`GET ${LISTA}`]: () => json({ dados: [pronto ? PRONTO : gerando] }),
    });
    expect(await screen.findByText("Gerando PDF…")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^PDF/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Liberar/ })).not.toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(api.doCaminho("GET", LISTA)).toHaveLength(2);
    pronto = true;
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(await screen.findByRole("button", { name: /^PDF/ })).toBeInTheDocument();
    const chamadas = api.doCaminho("GET", LISTA).length;
    await act(() => vi.advanceTimersByTimeAsync(9000));
    expect(api.doCaminho("GET", LISTA)).toHaveLength(chamadas);
  });

  it("liberar pede confirmação, mostra quem vai ver e só então chama a API", async () => {
    const usuario = userEvent.setup();
    const liberado: Relatorio = relatorio({
      ...PRONTO,
      status: "liberado_responsaveis",
      liberado_em: "2026-03-10T10:50:00-03:00",
    });
    const { api } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [PRONTO] }),
      [`POST /relatorios/${PRONTO.id}/liberar`]: json(liberado),
    });
    await usuario.click(await screen.findByRole("button", { name: /^Liberar aos responsáveis/ }));
    const dialogo = screen.getByRole("alertdialog", { name: "Liberar aos responsáveis?" });
    expect(
      within(dialogo).getByText("Mariana Ferreira (mãe), representante legal"),
    ).toBeInTheDocument();
    expect(within(dialogo).getByRole("button", { name: "Cancelar" })).toHaveFocus();
    await usuario.click(within(dialogo).getByRole("button", { name: "Cancelar" }));
    expect(api.doCaminho("POST", `/relatorios/${PRONTO.id}/liberar`)).toHaveLength(0);

    await usuario.click(screen.getByRole("button", { name: /^Liberar aos responsáveis/ }));
    await usuario.click(
      within(screen.getByRole("alertdialog")).getByRole("button", {
        name: "Liberar aos responsáveis",
      }),
    );
    expect(await screen.findByText(/Relatório liberado/)).toBeInTheDocument();
    expect(api.doCaminho("POST", `/relatorios/${PRONTO.id}/liberar`)).toHaveLength(1);
    expect(within(linha(PRONTO.titulo)).getByText("Liberado aos responsáveis")).toBeInTheDocument();
  });

  it("liberar recusado (quem não assina) mostra o erro no diálogo", async () => {
    const usuario = userEvent.setup();
    renderizar({
      [`GET ${LISTA}`]: json({ dados: [PRONTO] }),
      [`POST /relatorios/${PRONTO.id}/liberar`]: problema(403, "somente_autor", {
        detail: "Só quem assina o relatório pode liberá-lo.",
      }),
    });
    await usuario.click(await screen.findByRole("button", { name: /^Liberar aos responsáveis/ }));
    const dialogo = screen.getByRole("alertdialog");
    await usuario.click(within(dialogo).getByRole("button", { name: "Liberar aos responsáveis" }));
    expect(await within(dialogo).findByRole("alert")).toBeInTheDocument();
  });

  it("baixa o PDF pela URL assinada", async () => {
    const usuario = userEvent.setup();
    const abrir = vi.spyOn(window, "open").mockReturnValue(null);
    renderizar({
      [`GET ${LISTA}`]: json({ dados: [PRONTO] }),
      [`GET /relatorios/${PRONTO.id}/pdf`]: json({
        url: "https://arquivos.teste/rel-2.pdf?assinatura=x",
        metodo: "GET",
        expira_em: "2026-03-10T14:00:00Z",
      }),
    });
    await usuario.click(await screen.findByRole("button", { name: /^PDF/ }));
    await waitFor(() =>
      expect(abrir).toHaveBeenCalledWith(
        "https://arquivos.teste/rel-2.pdf?assinatura=x",
        "_blank",
        "noopener",
      ),
    );
  });
});

describe("AbaRelatorios — rascunho até o PDF", () => {
  it("cria pelo período, mostra os dados montados e avisa que o sistema não escreve conclusões", async () => {
    const usuario = userEvent.setup();
    const criado = relatorio({ id: "rel-9", titulo: "Relatório de evolução" });
    const { api, container } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [] }),
      [`POST ${LISTA}`]: json(criado, 201),
      "GET /relatorios/rel-9": { ...json(criado), cabecalhos: { etag: '"v1"' } },
    });
    await usuario.click(await screen.findByRole("button", { name: "Novo relatório" }));
    const dialogo = screen.getByRole("dialog", { name: "Novo relatório de evolução" });
    const de = within(dialogo).getByLabelText("Período: de");
    await usuario.clear(de);
    await usuario.type(de, "2025-12-01");
    await usuario.type(within(dialogo).getByLabelText("Comparação: de"), "2025-09-01");
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar rascunho" }));
    expect(within(dialogo).getByLabelText("Comparação: de")).toHaveAccessibleDescription(
      "Informe as duas datas da comparação, ou nenhuma.",
    );
    await usuario.clear(within(dialogo).getByLabelText("Comparação: de"));
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar rascunho" }));

    expect(await screen.findByText("O sistema não escreve conclusões")).toBeInTheDocument();
    expect(api.doCaminho("POST", LISTA)[0]?.corpo).toEqual({
      titulo: "Relatório de evolução",
      periodo_inicio: "2025-12-01",
      periodo_fim: "2026-03-10",
    });
    expect(screen.getByRole("region", { name: "Dados do período" })).toHaveTextContent(
      "12 sessões previstas · 9 realizadas · 1 falta · 2 canceladas · 90% de presença",
    );
    const objetivo = screen.getByRole("region", { name: /^2\. Pedir ajuda/ });
    expect(within(objetivo).getByRole("img")).toBeInTheDocument();
    expect(within(objetivo).getByLabelText("Incluir o gráfico no PDF")).toBeChecked();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("salva com If-Match, finaliza com confirmação e acompanha a geração do PDF", async () => {
    const usuario = userEvent.setup();
    const rascunho = relatorio({ id: "rel-1" });
    let atual: Relatorio = rascunho;
    const { api } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [RASCUNHO] }),
      "GET /relatorios/rel-1": () => ({ ...json(atual), cabecalhos: { etag: '"v1"' } }),
      "PATCH /relatorios/rel-1": ({ corpo }) => {
        atual = { ...rascunho, ...(corpo as Partial<Relatorio>) };
        return { ...json(atual), cabecalhos: { etag: '"v2"' } };
      },
      "POST /relatorios/rel-1/finalizar": () => {
        atual = { ...atual, status: "finalizado", finalizado_em: "2026-03-10T10:50:00-03:00" };
        return json(atual, 202);
      },
    });
    await usuario.click(await screen.findByRole("button", { name: /^Editar/ }));
    const intro = await screen.findByRole("region", { name: "1. Introdução" });
    await usuario.type(within(intro).getByLabelText("Texto"), "Lucas passou a pedir pausa.");
    await usuario.click(screen.getByRole("button", { name: "Salvar rascunho" }));
    await waitFor(() => expect(api.doCaminho("PATCH", "/relatorios/rel-1")).toHaveLength(1));
    const patch = api.doCaminho("PATCH", "/relatorios/rel-1")[0];
    expect(patch?.ifMatch).toBe('"v1"');
    // Corpo enviado pelo editor: título + conteúdo completo (formato do contrato).
    const corpo = patch?.corpo as { conteudo: { secoes: unknown[] } };
    expect(corpo.conteudo.secoes[0]).toEqual({
      tipo: "texto",
      titulo: "Introdução",
      texto: "Lucas passou a pedir pausa.",
    });

    await usuario.click(await screen.findByRole("button", { name: "Finalizar" }));
    const dialogo = screen.getByRole("alertdialog", { name: "Finalizar o relatório?" });
    expect(dialogo).toHaveTextContent("não pode mais ser editado");
    await usuario.click(within(dialogo).getByRole("button", { name: "Cancelar" }));
    expect(api.doCaminho("POST", "/relatorios/rel-1/finalizar")).toHaveLength(0);
    await usuario.click(screen.getByRole("button", { name: "Finalizar" }));
    await usuario.click(
      within(screen.getByRole("alertdialog")).getByRole("button", {
        name: "Finalizar e gerar PDF",
      }),
    );
    expect(await screen.findByText(/Gerando o PDF em segundo plano/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Salvar rascunho" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Texto")).not.toBeInTheDocument();
    expect(screen.getByText("Lucas passou a pedir pausa.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Baixar PDF" })).not.toBeInTheDocument();

    atual = { ...atual, pdf_disponivel: true };
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(await screen.findByRole("button", { name: "Baixar PDF" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Liberar aos responsáveis" })).toBeInTheDocument();
  });

  it("edição concorrente (412) avisa e oferece recarregar", async () => {
    const usuario = userEvent.setup();
    renderizar({
      [`GET ${LISTA}`]: json({ dados: [RASCUNHO] as RelatorioResumo[] }),
      "GET /relatorios/rel-1": {
        ...json(relatorio({ id: "rel-1" })),
        cabecalhos: { etag: '"v1"' },
      },
      "PATCH /relatorios/rel-1": problema(412, "versao_desatualizada"),
    });
    await usuario.click(await screen.findByRole("button", { name: /^Editar/ }));
    await usuario.click(await screen.findByRole("button", { name: "Salvar rascunho" }));
    expect(await screen.findByText(/alterado por outra pessoa/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Recarregar" })).toBeInTheDocument();
  });
});
