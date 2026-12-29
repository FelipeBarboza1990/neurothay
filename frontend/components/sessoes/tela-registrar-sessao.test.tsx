import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TelaRegistrarSessao } from "@/components/sessoes/tela-registrar-sessao";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, problema, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { AGORA, ANA, LUCAS, agendamento, usuarioNoContexto } from "@/tests/dados-agenda";
import {
  AREAS,
  OBJ_ESCALA,
  OBJ_FREQ,
  OBJ_PCT,
  PLANO_VIGENTE,
  RESUMO_RASCUNHO,
  RESUMO_VIGENTE,
  sessao,
} from "@/tests/dados-plano";

vi.mock("next/navigation", () => ({
  usePathname: () => "/registrar-sessao",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: AGORA });
});
afterEach(() => {
  vi.useRealTimers();
});

const PENDENTE = agendamento({
  id: "p1",
  inicio: "2026-03-09T16:00:00-03:00",
  fim: "2026-03-09T16:50:00-03:00",
});

function renderizar(
  extras: Parameters<typeof criarApiFalsa>[0] = {},
  agendamentoId: string | null = "p1",
) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional", usuarioNoContexto("profissional", ANA)),
    "GET /agendamentos/p1": json(PENDENTE),
    [`GET /criancas/${LUCAS}/planos`]: json({ dados: [RESUMO_VIGENTE, RESUMO_RASCUNHO] }),
    "GET /planos/pl-2": json(PLANO_VIGENTE),
    "GET /areas": json({ dados: AREAS }),
    ...extras,
  });
  return {
    ...renderComSessao(
      <TelaRegistrarSessao agendamentoId={agendamentoId ?? undefined} />,
      api.cliente,
    ),
    api,
  };
}

describe("TelaRegistrarSessao", () => {
  it("mostra só objetivos em andamento do plano vigente, com a entrada certa para cada medida", async () => {
    const { container } = renderizar();
    const form = await screen.findByRole("form", { name: "Registro da sessão de Lucas F." });
    expect(within(form).getAllByRole("checkbox")).toHaveLength(3);
    expect(screen.queryByText("Nomear 20 figuras do cotidiano")).not.toBeInTheDocument();
    // Os objetivos da própria profissional já vêm marcados.
    expect(screen.getByRole("checkbox", { name: OBJ_PCT.descricao })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: OBJ_ESCALA.descricao })).not.toBeChecked();
    expect(screen.getByLabelText(/Percentual nesta sessão/)).toHaveAttribute("max", "100");

    const usuario = userEvent.setup();
    await usuario.click(screen.getByRole("checkbox", { name: OBJ_ESCALA.descricao }));
    const escala = screen.getByRole("group", { name: /Nível nesta sessão/ });
    expect(
      within(escala)
        .getAllByRole("radio")
        .map((r) => (r as HTMLInputElement).value),
    ).toEqual(["0", "1", "2", "3", "4"]);
    expect(escala).toHaveTextContent("ajuda total");
    expect(
      screen.getByRole("checkbox", { name: OBJ_ESCALA.descricao }),
    ).toHaveAccessibleDescription("Escala de 0 (ajuda total) a 4 (independente) · Autonomia");

    expect(screen.getByRole("checkbox", { name: OBJ_FREQ.descricao })).toBeChecked();
    const vezes = screen.getByLabelText(/Vezes nesta sessão/);
    await usuario.click(screen.getByRole("button", { name: "Aumentar" }));
    await usuario.click(screen.getByRole("button", { name: "Aumentar" }));
    expect(vezes).toHaveValue(2);
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("valida cada medida pelo tipo do objetivo antes de enviar", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar();
    const percentual = await screen.findByLabelText(/Percentual nesta sessão/);
    await usuario.click(screen.getByRole("checkbox", { name: OBJ_ESCALA.descricao }));
    await usuario.type(screen.getByLabelText(/Vezes nesta sessão/), "-1");
    await usuario.type(percentual, "120");
    await usuario.click(screen.getByRole("button", { name: "Salvar registro" }));

    expect(percentual).toHaveAccessibleDescription("Use um percentual de 0 a 100.");
    expect(screen.getByRole("group", { name: /Nível nesta sessão/ })).toHaveAccessibleDescription(
      "Registre a medida deste objetivo ou desmarque-o.",
    );
    expect(screen.getByLabelText(/Vezes nesta sessão/)).toHaveAccessibleDescription(
      "A contagem não pode ser negativa.",
    );
    expect(api.doCaminho("POST", "/sessoes")).toHaveLength(0);
  });

  it("envia uma única vez com Idempotency-Key, mesmo com duplo clique", async () => {
    const usuario = userEvent.setup();
    const resposta = Promise.withResolvers<void>();
    const { api } = renderizar({
      "POST /sessoes": async ({ corpo }) => {
        await resposta.promise;
        return json(sessao({ id: "s-nova", ...(corpo as object) }), 201);
      },
    });
    await usuario.type(await screen.findByLabelText(/Percentual nesta sessão/), "65");
    await usuario.click(screen.getByRole("checkbox", { name: OBJ_FREQ.descricao }));
    await usuario.click(screen.getByRole("checkbox", { name: OBJ_ESCALA.descricao }));
    await usuario.click(
      within(screen.getByRole("group", { name: /Nível nesta sessão/ })).getByRole("radio", {
        name: /3/,
      }),
    );
    await usuario.type(
      screen.getByLabelText("Atividades realizadas"),
      "Rotina visual; jogo de trens",
    );
    await usuario.type(screen.getByLabelText("Observação"), "Pediu pausa duas vezes.");
    const salvar = screen.getByRole("button", { name: "Salvar registro" });
    await usuario.dblClick(salvar);
    await waitFor(() => expect(api.doCaminho("POST", "/sessoes")).toHaveLength(1));
    expect(screen.getByRole("button", { name: "Salvando…" })).toBeDisabled();
    resposta.resolve();

    expect(await screen.findByText(/Sessão registrada/)).toBeInTheDocument();
    expect(api.doCaminho("POST", "/sessoes")).toHaveLength(1);
    const [post] = api.doCaminho("POST", "/sessoes");
    expect(post?.cabecalhos.get("idempotency-key")).toMatch(/^[0-9a-f-]{36}$/);
    expect(post?.corpo).toEqual({
      agendamento_id: "p1",
      atividades: ["Rotina visual", "jogo de trens"],
      medidas: [
        { objetivo_id: OBJ_PCT.id, valor: 65 },
        { objetivo_id: OBJ_ESCALA.id, valor: 3 },
      ],
      observacoes: "Pediu pausa duas vezes.",
      finalizar: true,
    });
    expect(screen.getByRole("link", { name: "Ver sessões de Lucas F." })).toHaveAttribute(
      "href",
      `/criancas/${LUCAS}?aba=sessoes`,
    );
  });

  it("tentar de novo com o mesmo conteúdo reaproveita a chave; mudar o conteúdo gera outra", async () => {
    const usuario = userEvent.setup();
    let respostas = 0;
    const { api } = renderizar({
      "POST /sessoes": () => {
        respostas += 1;
        return respostas < 3 ? problema(503, "indisponivel") : json(sessao({ id: "s" }), 201);
      },
    });
    await usuario.type(await screen.findByLabelText(/Percentual nesta sessão/), "50");
    await usuario.click(screen.getByRole("checkbox", { name: OBJ_FREQ.descricao }));
    await usuario.click(screen.getByRole("button", { name: "Salvar registro" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Erro inesperado/);
    await usuario.click(screen.getByRole("button", { name: "Salvar registro" }));
    await waitFor(() => expect(api.doCaminho("POST", "/sessoes")).toHaveLength(2));
    await usuario.clear(screen.getByLabelText(/Percentual nesta sessão/));
    await usuario.type(screen.getByLabelText(/Percentual nesta sessão/), "55");
    await usuario.click(screen.getByRole("button", { name: "Salvar registro" }));
    expect(await screen.findByText(/Sessão registrada/)).toBeInTheDocument();
    const chaves = api
      .doCaminho("POST", "/sessoes")
      .map((c) => c.cabecalhos.get("idempotency-key"));
    expect(chaves[0]).toBe(chaves[1]);
    expect(chaves[2]).not.toBe(chaves[1]);
  });

  it("salvar rascunho manda finalizar = false", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "POST /sessoes": ({ corpo }) =>
        json(sessao({ id: "s", status: "rascunho", ...(corpo as object) }), 201),
    });
    await usuario.click(await screen.findByRole("checkbox", { name: OBJ_PCT.descricao }));
    await usuario.click(screen.getByRole("checkbox", { name: OBJ_FREQ.descricao }));
    await usuario.click(screen.getByRole("button", { name: "Salvar rascunho" }));
    expect(await screen.findByText(/Rascunho salvo/)).toBeInTheDocument();
    expect(api.doCaminho("POST", "/sessoes")[0]?.corpo).toMatchObject({
      medidas: [],
      finalizar: false,
    });
  });

  it("falta esconde os objetivos e registra a falta no agendamento, sem criar sessão", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "POST /agendamentos/p1/status": ({ corpo }) => json({ ...PENDENTE, ...(corpo as object) }),
    });
    await screen.findByRole("checkbox", { name: OBJ_PCT.descricao });
    await usuario.click(screen.getByRole("radio", { name: "Falta justificada" }));
    expect(screen.queryByRole("group", { name: "Objetivos trabalhados" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Observação")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Salvar rascunho" })).not.toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Registrar falta" }));
    expect(screen.getByLabelText("Justificativa da falta")).toHaveAccessibleDescription(
      "Informe a justificativa da falta.",
    );
    await usuario.type(screen.getByLabelText("Justificativa da falta"), "Consulta médica");
    await usuario.click(screen.getByRole("button", { name: "Registrar falta" }));
    expect(await screen.findByText("Falta de Lucas F. registrada.")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/agendamentos/p1/status")[0]?.corpo).toEqual({
      status: "falta",
      falta_justificada: true,
      justificativa: "Consulta médica",
    });
    expect(api.doCaminho("POST", "/sessoes")).toHaveLength(0);
  });

  it("sem link, escolhe o atendimento entre os registros pendentes", async () => {
    const usuario = userEvent.setup();
    renderizar(
      {
        "GET /painel/meu-dia": json({
          atendimentos_hoje: [],
          sessoes_pendentes: [PENDENTE],
          planos_revisao_vencida: [],
        }),
      },
      null,
    );
    await usuario.click(
      await screen.findByRole("button", { name: "Registrar sessão de Lucas F." }),
    );
    expect(
      await screen.findByRole("form", { name: "Registro da sessão de Lucas F." }),
    ).toBeInTheDocument();
  });

  it("continua o rascunho salvo: edita com If-Match e finaliza", async () => {
    const usuario = userEvent.setup();
    const rascunho = sessao({ id: "s-r", status: "rascunho", finalizada_em: null });
    const { api } = renderizar({
      "GET /agendamentos/p1": json({ ...PENDENTE, status: "realizado", tem_sessao: true }),
      "GET /sessoes": json({ dados: [rascunho], paginacao: { proximo_cursor: null } }),
      "GET /sessoes/s-r": { ...json(rascunho), cabecalhos: { etag: '"v4"' } },
      "PATCH /sessoes/s-r": ({ corpo }) => json({ ...rascunho, ...(corpo as object) }),
      "POST /sessoes/s-r/finalizar": json({ ...rascunho, status: "finalizada" }),
    });
    expect(await screen.findByLabelText(/Percentual nesta sessão/)).toHaveValue(60);
    expect(screen.queryByRole("radio", { name: "Falta justificada" })).not.toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Salvar registro" }));
    expect(await screen.findByText(/Sessão registrada/)).toBeInTheDocument();
    expect(api.doCaminho("PATCH", "/sessoes/s-r")[0]?.ifMatch).toBe('"v4"');
    expect(api.doCaminho("POST", "/sessoes/s-r/finalizar")).toHaveLength(1);
    expect(api.doCaminho("POST", "/sessoes")).toHaveLength(0);
  });
});
