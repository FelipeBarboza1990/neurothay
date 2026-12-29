import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SecaoAtividades } from "@/components/atividades/secao-atividades";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { ANA, LUCAS, usuarioNoContexto } from "@/tests/dados-agenda";
import { OBJ_PCT, PLANO_VIGENTE, RESUMO_VIGENTE } from "@/tests/dados-plano";
import { atividade } from "@/tests/dados-relatorios";

vi.mock("next/navigation", () => ({
  usePathname: () => `/criancas/${LUCAS}`,
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const LISTA = `/criancas/${LUCAS}/atividades-casa`;
const PUBLICADA = atividade({
  id: "at-1",
  status: "publicada",
  publicada_em: "2026-03-05T10:00:00-03:00",
});

function renderizar(rotas: Parameters<typeof criarApiFalsa>[0]) {
  const api = criarApiFalsa({
    ...rotasSessao("profissional", usuarioNoContexto("profissional", ANA)),
    [`GET /criancas/${LUCAS}/planos`]: json({ dados: [RESUMO_VIGENTE] }),
    [`GET /planos/${RESUMO_VIGENTE.id}`]: json(PLANO_VIGENTE),
    ...rotas,
  });
  return { ...renderComSessao(<SecaoAtividades criancaId={LUCAS} />, api.cliente), api };
}

describe("SecaoAtividades", () => {
  it("cria com objetivo e publica: rascunho na API e depois status publicada", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [] }),
      [`POST ${LISTA}`]: ({ corpo }) => json(atividade({ id: "at-9", ...(corpo as object) }), 201),
      "PATCH /atividades-casa/at-9": ({ corpo }) =>
        json(atividade({ id: "at-9", status: "publicada", ...(corpo as object) })),
    });
    await usuario.click(await screen.findByRole("button", { name: "Nova atividade" }));
    const dialogo = screen.getByRole("dialog", { name: "Nova atividade para casa" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar atividade" }));
    expect(within(dialogo).getByLabelText("Título")).toHaveAccessibleDescription(
      "Dê um título à atividade.",
    );
    await usuario.type(within(dialogo).getByLabelText("Título"), "Pedir com cartão");
    await usuario.type(
      within(dialogo).getByLabelText("Instruções para a família"),
      "No lanche, mostre dois cartões.",
    );
    await within(dialogo).findByRole("option", { name: OBJ_PCT.descricao });
    await usuario.selectOptions(
      within(dialogo).getByLabelText("Objetivo do plano (opcional)"),
      OBJ_PCT.id,
    );
    await usuario.click(within(dialogo).getByLabelText("Publicar no portal"));
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar atividade" }));

    expect(await screen.findByText(/Atividade publicada/)).toBeInTheDocument();
    expect(api.doCaminho("POST", LISTA)[0]?.corpo).toEqual({
      titulo: "Pedir com cartão",
      instrucoes: "No lanche, mostre dois cartões.",
      objetivo_id: OBJ_PCT.id,
    });
    expect(api.doCaminho("PATCH", "/atividades-casa/at-9")[0]?.corpo).toEqual({
      status: "publicada",
    });
    expect(screen.getByText("Visível no portal")).toBeInTheDocument();
  });

  it("sem marcar publicar, fica rascunho e não chama o PATCH", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [] }),
      [`POST ${LISTA}`]: ({ corpo }) => json(atividade({ id: "at-9", ...(corpo as object) }), 201),
    });
    await usuario.click(await screen.findByRole("button", { name: "Nova atividade" }));
    const dialogo = screen.getByRole("dialog");
    await usuario.type(within(dialogo).getByLabelText("Título"), "Vestir em etapas");
    await usuario.type(
      within(dialogo).getByLabelText("Instruções para a família"),
      "Passo a passo.",
    );
    await usuario.click(within(dialogo).getByRole("button", { name: "Criar atividade" }));
    expect(await screen.findByText("Rascunho · só a equipe")).toBeInTheDocument();
    expect(api.doCaminho("PATCH", "/atividades-casa/at-9")).toHaveLength(0);
  });

  it("publicada não volta a rascunho: a edição só oferece encerrar", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [PUBLICADA] }),
      "PATCH /atividades-casa/at-1": ({ corpo }) => json({ ...PUBLICADA, ...(corpo as object) }),
    });
    await usuario.click(await screen.findByRole("button", { name: /^Editar/ }));
    const dialogo = screen.getByRole("dialog", { name: "Editar atividade" });
    expect(within(dialogo).queryByLabelText("Publicar no portal")).not.toBeInTheDocument();
    await usuario.click(within(dialogo).getByLabelText("Encerrar a atividade"));
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar atividade" }));
    expect(await screen.findByText(/Atividade encerrada/)).toBeInTheDocument();
    expect(api.doCaminho("PATCH", "/atividades-casa/at-1")[0]?.corpo).toMatchObject({
      titulo: PUBLICADA.titulo,
      status: "encerrada",
    });
    expect(screen.queryByRole("button", { name: /^Editar/ })).not.toBeInTheDocument();
  });

  it("editar sem mudar a situação não envia status", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      [`GET ${LISTA}`]: json({ dados: [PUBLICADA] }),
      "PATCH /atividades-casa/at-1": ({ corpo }) => json({ ...PUBLICADA, ...(corpo as object) }),
    });
    await usuario.click(await screen.findByRole("button", { name: /^Editar/ }));
    await usuario.click(screen.getByRole("button", { name: "Salvar atividade" }));
    expect(await screen.findByText("Atividade salva.")).toBeInTheDocument();
    expect(api.doCaminho("PATCH", "/atividades-casa/at-1")[0]?.corpo).not.toHaveProperty("status");
  });
});
