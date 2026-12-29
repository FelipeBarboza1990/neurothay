import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TelaComunicados } from "@/components/comunicados/tela-comunicados";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, json, renderComSessao, rotasSessao } from "@/tests/api-falsa";
import { CRIANCA, ID_CRIANCA } from "@/tests/dados-crianca";
import { comunicado } from "@/tests/dados-relatorios";

vi.mock("next/navigation", () => ({
  usePathname: () => "/comunicados",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const PUBLICADO = comunicado({
  id: "co-1",
  titulo: "Troca de sala em 17/03",
  publicado_em: "2026-03-09T10:00:00-03:00",
  destinatarios: 40,
  lidos: 12,
});
const RASCUNHO = comunicado({ id: "co-2" });
const pagina = (dados: unknown[]) => json({ dados, paginacao: { proximo_cursor: null } });

function renderizar(rotas: Parameters<typeof criarApiFalsa>[0]) {
  const api = criarApiFalsa({ ...rotasSessao("recepcao"), ...rotas });
  return { ...renderComSessao(<TelaComunicados />, api.cliente), api };
}

describe("TelaComunicados", () => {
  it("lista com alcance e contagem de leitura; publica o rascunho depois de confirmar", async () => {
    const usuario = userEvent.setup();
    const { api, container } = renderizar({
      "GET /comunicados": pagina([RASCUNHO, PUBLICADO]),
      "POST /comunicados/co-2/publicar": json({
        ...RASCUNHO,
        publicado_em: "2026-03-10T10:50:00-03:00",
        destinatarios: 38,
        lidos: 0,
      }),
    });
    expect(
      await screen.findByText(/Para todos os responsáveis · por Lia Recepção · lido por 12 de 40/),
    ).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: /^Publicar/ }));
    const dialogo = screen.getByRole("alertdialog", { name: "Publicar o comunicado?" });
    await usuario.click(within(dialogo).getByRole("button", { name: "Cancelar" }));
    expect(api.doCaminho("POST", "/comunicados/co-2/publicar")).toHaveLength(0);
    await usuario.click(screen.getByRole("button", { name: /^Publicar/ }));
    await usuario.click(
      within(screen.getByRole("alertdialog")).getByRole("button", { name: "Publicar" }),
    );
    expect(
      await screen.findByText("Comunicado publicado para 38 responsáveis."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Publicar/ })).not.toBeInTheDocument();
  });

  it("para crianças escolhidas exige ao menos uma e envia os ids", async () => {
    const usuario = userEvent.setup();
    const { api } = renderizar({
      "GET /comunicados": pagina([]),
      "GET /criancas": pagina([CRIANCA]),
      "POST /comunicados": ({ corpo }) =>
        json(comunicado({ id: "co-3", ...(corpo as object) }), 201),
    });
    await usuario.click(await screen.findByRole("button", { name: "Novo comunicado" }));
    const dialogo = screen.getByRole("dialog", { name: "Novo comunicado" });
    await usuario.type(within(dialogo).getByLabelText("Título"), "Festa junina");
    await usuario.type(within(dialogo).getByLabelText("Mensagem"), "Dia 20, às 15h.");
    await usuario.click(within(dialogo).getByLabelText("Famílias de crianças escolhidas"));
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar rascunho" }));
    expect(within(dialogo).getByText("Escolha pelo menos uma criança.")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/comunicados")).toHaveLength(0);

    await usuario.click(await within(dialogo).findByLabelText("Lucas F."));
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar rascunho" }));
    expect(await screen.findByText(/Rascunho salvo/)).toBeInTheDocument();
    expect(api.doCaminho("POST", "/comunicados")[0]?.corpo).toEqual({
      titulo: "Festa junina",
      corpo: "Dia 20, às 15h.",
      alcance: "criancas_selecionadas",
      crianca_ids: [ID_CRIANCA],
    });
  });
});
