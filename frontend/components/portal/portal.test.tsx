import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { abrirArquivo } from "@/components/portal/abrir-arquivo";
import { ProvedorCriancaPortal } from "@/components/portal/contexto-crianca";
import { TelaAgendaPortal } from "@/components/portal/tela-agenda";
import { TelaAtividadesPortal } from "@/components/portal/tela-atividades";
import { TelaComunicadosPortal } from "@/components/portal/tela-comunicados";
import { TelaEvolucaoPortal } from "@/components/portal/tela-evolucao";
import { TelaInicioPortal } from "@/components/portal/tela-inicio";
import { TelaMaisPortal } from "@/components/portal/tela-mais";
import { TelaObservacoesPortal } from "@/components/portal/tela-observacoes";
import { TelaRelatoriosPortal } from "@/components/portal/tela-relatorios";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao, usuarioFalso } from "@/tests/api-falsa";
import { hojeIso } from "@/lib/formatos";
import { somarDias } from "@/lib/tempo";

vi.mock("next/navigation", () => ({
  usePathname: () => "/portal",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/components/portal/abrir-arquivo", () => ({ abrirArquivo: vi.fn() }));

const LUCAS = "00000000-0000-4000-8000-00000000c001";
const ANA = "00000000-0000-4000-8000-00000000c002";
const hoje = hojeIso();

const criancas = [
  {
    id: LUCAS,
    nome: "Lucas F.",
    nome_preferido: null,
    parentesco: "mae",
    representante_legal: true,
  },
  {
    id: ANA,
    nome: "Ana F.",
    nome_preferido: "Aninha",
    parentesco: "mae",
    representante_legal: true,
  },
];

const relatorio = {
  id: "00000000-0000-4000-8000-0000000000r1",
  titulo: "Evolução em terapia ocupacional",
  periodo_inicio: "2026-09-01",
  periodo_fim: "2026-11-30",
  status: "liberado_responsaveis",
  autor_nome: "Bruno Lima",
  finalizado_em: "2026-12-02T10:00:00-03:00",
  liberado_em: "2026-12-03T10:00:00-03:00",
  pdf_disponivel: true,
};

function sessaoMariana(rotas: Record<string, unknown>, lista = criancas.slice(0, 1)) {
  return criarApiFalsa({
    ...rotasSessao("responsavel", usuarioFalso({ nome: "Mariana F." })),
    "GET /portal/criancas": json({ dados: lista }),
    ...(rotas as Record<string, ReturnType<typeof json>>),
  });
}

type ApiFalsa = ReturnType<typeof sessaoMariana>;

function renderPortal(ui: ReactElement, api: ApiFalsa) {
  return renderComSessao(<ProvedorCriancaPortal>{ui}</ProvedorCriancaPortal>, api.cliente);
}

beforeEach(() => vi.mocked(abrirArquivo).mockClear());

describe("Início do portal", () => {
  it("mostra a próxima sessão, as novidades e baixa o último relatório", async () => {
    const usuario = userEvent.setup();
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/inicio`]: json({
        crianca: criancas[0],
        proxima_sessao: {
          id: "a1",
          inicio: "2027-01-06T15:00:00-03:00",
          fim: "2027-01-06T15:50:00-03:00",
          status: "agendado",
          profissional_nome: "Carla Mendes",
          profissao: "psicologia",
        },
        novidades: { relatorios_novos: 1, atividades_novas: 2, comunicados_nao_lidos: 1 },
        consentimentos_pendentes: 0,
      }),
      [`GET /portal/criancas/${LUCAS}/relatorios`]: json({ dados: [relatorio] }),
      [`GET /portal/relatorios/${relatorio.id}/pdf`]: json({
        url: "http://api.teste/v1/arquivos/tok",
        metodo: "GET",
        expira_em: "2027-01-01T00:05:00Z",
      }),
    });
    const { container } = renderPortal(<TelaInicioPortal />, api);

    expect(await screen.findByText("Quarta, 06/01 · 15:00")).toBeVisible();
    expect(screen.getByText("Psicologia com Carla Mendes")).toBeVisible();
    expect(screen.getByRole("link", { name: /Novas atividades para casa/ })).toHaveAttribute(
      "href",
      "/portal/atividades",
    );
    expect(screen.getByRole("link", { name: /Comunicados da clínica.*1 não lido/ })).toBeVisible();
    await usuario.click(
      await screen.findByRole("button", { name: `Baixar PDF: ${relatorio.titulo}` }),
    );
    await waitFor(() =>
      expect(abrirArquivo).toHaveBeenCalledWith("http://api.teste/v1/arquivos/tok"),
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("sem sessão marcada nem novidades, diz isso", async () => {
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/inicio`]: json({
        crianca: criancas[0],
        proxima_sessao: null,
        novidades: { relatorios_novos: 0, atividades_novas: 0, comunicados_nao_lidos: 0 },
      }),
      [`GET /portal/criancas/${LUCAS}/relatorios`]: json({ dados: [] }),
    });
    renderPortal(<TelaInicioPortal />, api);
    expect(await screen.findByText(/Nenhuma sessão marcada para Lucas/)).toBeVisible();
    expect(screen.getByText("Nenhuma novidade nos últimos 30 dias.")).toBeVisible();
    expect(await screen.findByText(/Quando a equipe liberar um relatório/)).toBeVisible();
  });

  it("sem criança vinculada, mostra o estado vazio", async () => {
    const api = sessaoMariana({}, []);
    renderPortal(<TelaInicioPortal />, api);
    expect(await screen.findByText(/Nenhuma criança ligada ao seu acesso/)).toBeVisible();
  });
});

describe("Troca de criança", () => {
  it("com duas crianças, o seletor troca os dados pedidos à API", async () => {
    const usuario = userEvent.setup();
    const atividade = (id: string, titulo: string, crianca: string) => ({
      id,
      crianca_id: crianca,
      titulo,
      instrucoes: "Mostre dois cartões.",
      frequencia_sugerida: "no lanche",
      status: "publicada",
      profissional_nome: "Ana Souza",
      publicada_em: "2026-12-01T10:00:00-03:00",
    });
    const api = sessaoMariana(
      {
        [`GET /portal/criancas/${LUCAS}/atividades-casa`]: json({
          dados: [atividade("t1", "Escolher com cartões", LUCAS)],
        }),
        [`GET /portal/criancas/${ANA}/atividades-casa`]: json({
          dados: [atividade("t2", "Vestir a camiseta", ANA)],
        }),
      },
      criancas,
    );
    const { container } = renderPortal(<TelaAtividadesPortal />, api);

    expect(await screen.findByRole("heading", { name: "Escolher com cartões" })).toBeVisible();
    expect(screen.getByText("Ana Souza · desde 01/12/2026")).toBeVisible();
    expect(screen.getByText(/Quando:/).parentElement).toHaveTextContent("no lanche");
    await usuario.selectOptions(screen.getByRole("combobox", { name: "Criança" }), ANA);
    expect(await screen.findByRole("heading", { name: "Vestir a camiseta" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Escolher com cartões" })).toBeNull();
    expect(screen.getByText(/trabalho com Aninha/)).toBeVisible();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("atividades: estado vazio", async () => {
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/atividades-casa`]: json({ dados: [] }),
    });
    renderPortal(<TelaAtividadesPortal />, api);
    expect(await screen.findByText("Nenhuma atividade para casa no momento.")).toBeVisible();
  });
});

describe("Agenda do portal", () => {
  it("agrupa por semana com o status de cada sessão", async () => {
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/agenda`]: json({
        dados: [
          {
            id: "a1",
            inicio: `${hoje}T14:00:00-03:00`,
            fim: `${hoje}T14:50:00-03:00`,
            status: "realizado",
            profissional_nome: "Fábio Nunes",
            profissao: "analise_do_comportamento",
          },
          {
            id: "a2",
            inicio: `${somarDias(hoje, 7)}T09:00:00-03:00`,
            fim: `${somarDias(hoje, 7)}T09:50:00-03:00`,
            status: "agendado",
            profissional_nome: "Ana Souza",
            profissao: "fonoaudiologia",
          },
        ],
      }),
    });
    const { container } = renderPortal(<TelaAgendaPortal />, api);
    const esta = await screen.findByRole("region", { name: /Esta semana/ });
    expect(within(esta).getByText("Realizada")).toBeVisible();
    expect(within(esta).getByText("Análise do comportamento com Fábio Nunes")).toBeVisible();
    const proxima = screen.getByRole("region", { name: /Próxima semana/ });
    expect(within(proxima).getByText("Agendada")).toBeVisible();
    const pedido = api.chamadas.find((c) => c.caminho.endsWith("/agenda"));
    expect(pedido?.url.searchParams.get("de")).toBeTruthy();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("sem sessões, mostra o estado vazio", async () => {
    const api = sessaoMariana({ [`GET /portal/criancas/${LUCAS}/agenda`]: json({ dados: [] }) });
    renderPortal(<TelaAgendaPortal />, api);
    expect(
      await screen.findByText(/Nenhuma sessão marcada para as próximas semanas/),
    ).toBeVisible();
  });
});

const evolucaoBase = {
  periodo: { de: somarDias(hoje, -182), ate: hoje },
  comparacao: null,
  habilidades: [],
  frequencia: { previstas: 22, realizadas: 20, faltas: 2, canceladas: 0, taxa_presenca: 90.9 },
  contagem_objetivos: { em_andamento: 1, alcancado: 1, suspenso: 0, reavaliar: 0 },
};

describe("Evolução do portal", () => {
  it("mostra só o que veio liberado, com gráfico e tabela de dados", async () => {
    const usuario = userEvent.setup();
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/evolucao`]: json({
        ...evolucaoBase,
        objetivos: [
          {
            objetivo_base_id: "b1",
            objetivo_id: "o1",
            descricao: "Pedir ajuda ou pausa",
            area_id: "ar1",
            area: "Comunicação",
            tipo_medida: "percentual",
            escala_min: null,
            escala_max: null,
            meta_valor: 80,
            status: "em_andamento",
            serie: [
              { data: somarDias(hoje, -20), valor: 40, sessao_id: "s1" },
              { data: somarDias(hoje, -5), valor: 65, sessao_id: "s2" },
            ],
            media_periodo: 52.5,
            media_comparacao: null,
            delta: null,
          },
          {
            objetivo_base_id: "b2",
            objetivo_id: "o2",
            descricao: "Nomear 20 figuras",
            area_id: "ar1",
            area: "Comunicação",
            tipo_medida: "escala",
            escala_min: 0,
            escala_max: 4,
            meta_valor: 4,
            status: "alcancado",
            serie: [],
            media_periodo: null,
            media_comparacao: null,
            delta: null,
          },
        ],
      }),
    });
    const { container } = renderPortal(<TelaEvolucaoPortal />, api);

    expect(await screen.findByRole("heading", { name: "Pedir ajuda ou pausa" })).toBeVisible();
    expect(screen.getByText("Comunicação · em porcentagem, de 0 a 100%")).toBeVisible();
    expect(screen.getByText("20 de 22 sessões")).toBeVisible();
    const alcancados = screen.getByRole("region", { name: "Alcançados" });
    expect(within(alcancados).getByText("Nomear 20 figuras")).toBeVisible();
    await usuario.click(screen.getByText("Ver dados em tabela"));
    expect(screen.getByRole("cell", { name: "65%" })).toBeVisible();
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.selectOptions(screen.getByRole("combobox", { name: "Período" }), "91");
    await waitFor(() =>
      expect(
        api.chamadas
          .filter((c) => c.caminho.endsWith("/evolucao"))
          .at(-1)
          ?.url.searchParams.get("de"),
      ).toBe(somarDias(hoje, -91)),
    );
  });

  it("sem objetivos liberados, explica que a equipe ainda não liberou", async () => {
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/evolucao`]: json({ ...evolucaoBase, objetivos: [] }),
    });
    renderPortal(<TelaEvolucaoPortal />, api);
    expect(await screen.findByText(/A equipe ainda não liberou objetivos de Lucas/)).toBeVisible();
  });
});

describe("Relatórios do portal", () => {
  it("lista os liberados e baixa o PDF pela URL assinada", async () => {
    const usuario = userEvent.setup();
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/relatorios`]: json({
        dados: [relatorio, { ...relatorio, id: "r2", titulo: "Em preparo", pdf_disponivel: false }],
      }),
      [`GET /portal/relatorios/${relatorio.id}/pdf`]: json({
        url: "http://api.teste/v1/arquivos/abc",
        metodo: "GET",
        expira_em: "2027-01-01T00:05:00Z",
      }),
    });
    const { container } = renderPortal(<TelaRelatoriosPortal />, api);
    expect(
      (
        await screen.findAllByText("01/09/2026 a 30/11/2026 · Bruno Lima · liberado em 03/12/2026")
      )[0],
    ).toBeVisible();
    expect(screen.getByText("O PDF está sendo preparado.")).toBeVisible();
    await usuario.click(screen.getByRole("button", { name: `Baixar PDF: ${relatorio.titulo}` }));
    await waitFor(() =>
      expect(abrirArquivo).toHaveBeenCalledWith("http://api.teste/v1/arquivos/abc"),
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("sem relatórios liberados, mostra o estado vazio", async () => {
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/relatorios`]: json({ dados: [] }),
    });
    renderPortal(<TelaRelatoriosPortal />, api);
    expect(await screen.findByText(/Nenhum relatório liberado ainda/)).toBeVisible();
  });
});

describe("Comunicados do portal", () => {
  it("marca um comunicado como lido", async () => {
    const usuario = userEvent.setup();
    const api = sessaoMariana({
      "GET /portal/comunicados": json({
        dados: [
          {
            id: "c1",
            titulo: "Troca de sala",
            corpo: "Na terça a sessão será na Sala 5.",
            publicado_em: "2026-12-20T09:00:00-03:00",
            crianca_id: LUCAS,
            lido_em: null,
          },
          {
            id: "c2",
            titulo: "Feriado",
            corpo: "Fechado no dia 1º.",
            publicado_em: "2026-12-18T09:00:00-03:00",
            crianca_id: null,
            lido_em: "2026-12-19T09:00:00-03:00",
          },
        ],
        paginacao: { proximo_cursor: null },
      }),
      "POST /portal/comunicados/c1/lido": { status: 204 },
    });
    const { container } = renderPortal(<TelaComunicadosPortal />, api);
    const primeiro = (await screen.findByRole("heading", { name: "Troca de sala" })).closest(
      "article",
    )!;
    expect(within(primeiro).getByText("Não lido")).toBeVisible();
    expect(within(primeiro).getByText(/sobre Lucas/)).toBeVisible();
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.click(
      within(primeiro).getByRole("button", { name: "Marcar como lido: Troca de sala" }),
    );
    expect(await within(primeiro).findByText(/Lido em/)).toBeVisible();
    expect(within(primeiro).queryByText("Não lido")).toBeNull();
    expect(api.doCaminho("POST", "/portal/comunicados/c1/lido")).toHaveLength(1);
  });

  it("sem comunicados, mostra o estado vazio", async () => {
    const api = sessaoMariana({
      "GET /portal/comunicados": json({ dados: [], paginacao: { proximo_cursor: null } }),
    });
    renderPortal(<TelaComunicadosPortal />, api);
    expect(await screen.findByText("Nenhum comunicado por enquanto.")).toBeVisible();
  });
});

describe("Observações do portal", () => {
  it("envia uma observação e retira uma própria", async () => {
    const usuario = userEvent.setup();
    const obs = {
      id: "ob1",
      crianca_id: LUCAS,
      autor: { nome: "Mariana F.", tipo: "responsavel" },
      texto: "Pediu água sozinho.",
      data_referencia: "2026-12-20",
      criado_em: "2026-12-20T20:00:00-03:00",
      invalidada_em: null,
    };
    let lista = [obs];
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/observacoes`]: () =>
        json({ dados: lista, paginacao: { proximo_cursor: null } }),
      [`POST /portal/criancas/${LUCAS}/observacoes`]: (c: { corpo: unknown }) => {
        const texto =
          c.corpo && typeof c.corpo === "object" && "texto" in c.corpo ? String(c.corpo.texto) : "";
        const nova = { ...obs, id: "ob2", texto, data_referencia: hoje };
        lista = [nova, ...lista];
        return json(nova, 201);
      },
      "DELETE /portal/observacoes/ob1": () => {
        lista = lista.filter((o) => o.id !== "ob1");
        return { status: 204 };
      },
    });
    const { container } = renderPortal(<TelaObservacoesPortal />, api);
    expect(await screen.findByText("Pediu água sozinho.")).toBeVisible();
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: /Enviar observação/ }));
    expect(screen.getByText("Escreva a observação antes de enviar.")).toBeVisible();
    await usuario.type(
      screen.getByRole("textbox", { name: "O que você observou?" }),
      "Dormiu melhor.",
    );
    await usuario.click(screen.getByRole("button", { name: /Enviar observação/ }));
    expect(await screen.findByText("Observação enviada para a equipe de Lucas.")).toBeVisible();
    expect(await screen.findByText("Dormiu melhor.")).toBeVisible();
    expect(api.doCaminho("POST", `/portal/criancas/${LUCAS}/observacoes`)[0]?.corpo).toEqual({
      texto: "Dormiu melhor.",
    });

    await usuario.click(screen.getByRole("button", { name: "Retirar a observação de 20/12/2026" }));
    const dialogo = await screen.findByRole("alertdialog", { name: "Retirar observação?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Retirar" }));
    await waitFor(() => expect(screen.queryByText("Pediu água sozinho.")).toBeNull());
    expect(api.doCaminho("DELETE", "/portal/observacoes/ob1")).toHaveLength(1);
  });

  it("sem observações, mostra o estado vazio", async () => {
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/observacoes`]: json({
        dados: [],
        paginacao: { proximo_cursor: null },
      }),
    });
    renderPortal(<TelaObservacoesPortal />, api);
    expect(await screen.findByText("Você ainda não enviou observações.")).toBeVisible();
  });
});

describe("Mais", () => {
  it("leva a comunicados (com não lidos), observações e relatórios", async () => {
    const api = sessaoMariana({
      [`GET /portal/criancas/${LUCAS}/inicio`]: json({
        crianca: criancas[0],
        proxima_sessao: null,
        novidades: { comunicados_nao_lidos: 2 },
      }),
    });
    const { container } = renderPortal(<TelaMaisPortal />, api);
    expect(await screen.findByRole("link", { name: /Comunicados.*2 não lidos/ })).toHaveAttribute(
      "href",
      "/portal/comunicados",
    );
    expect(screen.getByRole("link", { name: /Minhas observações/ })).toHaveAttribute(
      "href",
      "/portal/observacoes",
    );
    expect(screen.getByRole("link", { name: /Relatórios liberados/ })).toHaveAttribute(
      "href",
      "/portal/relatorios",
    );
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
