import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CascaClinica } from "@/components/casca/casca-clinica";
import { violacoesAxe } from "@/tests/acessibilidade";
import {
  criarApiFalsa,
  json,
  renderComSessao,
  rotasSessao,
  tokenFalso,
  usuarioFalso,
} from "@/tests/api-falsa";

const navegacao = vi.hoisted(() => ({
  roteador: { replace: vi.fn(), push: vi.fn() },
  caminho: "/",
}));
vi.mock("next/navigation", () => ({
  usePathname: () => navegacao.caminho,
  useRouter: () => navegacao.roteador,
}));

const ALFA = "00000000-0000-4000-8000-0000000000a1";
const BETA = "00000000-0000-4000-8000-0000000000b2";

async function renderizar(perfil: string, usuario = usuarioFalso(), extras = {}) {
  const api = criarApiFalsa({ ...rotasSessao(perfil, usuario), ...extras });
  const resultado = renderComSessao(
    <CascaClinica>
      <h1>Conteúdo</h1>
    </CascaClinica>,
    api.cliente,
  );
  await screen.findByText(usuario.nome);
  return { ...resultado, api };
}

beforeEach(() => {
  navegacao.caminho = "/";
  navegacao.roteador.replace.mockClear();
});

describe("CascaClinica", () => {
  it("menu do gestor segue o perfil do token: página atual marcada e telas futuras 'em breve'", async () => {
    await renderizar("gestor");
    const menu = screen.getByRole("navigation", { name: "Menu principal" });
    expect(within(menu).getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(menu).getByRole("link", { name: "Equipe" })).toHaveAttribute("href", "/equipe");
    expect(within(menu).getByRole("link", { name: "Pacientes" })).toHaveAttribute(
      "href",
      "/pacientes",
    );
    expect(within(menu).getByRole("link", { name: "Configurações" })).toHaveAttribute(
      "href",
      "/configuracoes",
    );
    expect(within(menu).getByRole("link", { name: "Profissionais" })).toHaveAttribute(
      "href",
      "/profissionais",
    );
    expect(within(menu).getByText("Relatórios").parentElement).toHaveTextContent(
      "Relatóriosem breve",
    );
  });

  it("segue o menu do perfil profissional, na ordem do protótipo", async () => {
    navegacao.caminho = "/meu-dia";
    await renderizar("profissional");
    const menu = screen.getByRole("navigation", { name: "Menu principal" });
    const rotulos = within(menu)
      .getAllByRole("listitem")
      .map((item) => item.textContent);
    expect(rotulos).toEqual([
      "Meu dia",
      "Minha agenda",
      "Minhas crianças",
      "Registrar sessãoem breve",
      "Profissionais",
      "Fundação",
    ]);
  });

  it("operador vê só Clínicas", async () => {
    navegacao.caminho = "/plataforma";
    await renderizar("operador", usuarioFalso({ nome: "Operador", contextos: [] }));
    const menu = screen.getByRole("navigation", { name: "Menu principal" });
    expect(
      within(menu)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["Clínicas"]);
    expect(screen.getByText("Operador da plataforma")).toBeInTheDocument();
  });

  it("mostra nome, perfil e clínica, e Sair encerra a sessão na API e vai ao login", async () => {
    const usuario = userEvent.setup();
    const { api } = await renderizar("gestor", usuarioFalso(), {
      "POST /auth/logout": { status: 204 },
    });
    const lateral = screen.getByRole("complementary", { name: "Navegação" });
    expect(within(lateral).getByText("Gestor da clínica · Clínica Alfa")).toBeInTheDocument();
    expect(within(lateral).queryByLabelText("Trocar clínica ou perfil")).not.toBeInTheDocument();

    await usuario.click(within(lateral).getByRole("button", { name: "Sair" }));
    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/login"));
    expect(api.doCaminho("POST", "/auth/logout")[0]?.credenciais).toBe("include");
    expect(api.cliente.token).toBeNull();
  });

  it("com mais de um vínculo, troca de contexto sem novo login", async () => {
    const usuario = userEvent.setup();
    const comDoisVinculos = usuarioFalso({
      contextos: [
        { clinica_id: ALFA, clinica_nome: "Clínica Alfa", perfis: ["gestor"] },
        { clinica_id: BETA, clinica_nome: "Clínica Beta", perfis: ["profissional"] },
      ],
    });
    const { api } = await renderizar("gestor", comDoisVinculos, {
      "POST /auth/contexto": json({
        access_token: tokenFalso({ perfil: "profissional", cid: BETA }),
        token_type: "Bearer",
        expires_in: 900,
      }),
    });

    await usuario.selectOptions(
      screen.getByLabelText("Trocar clínica ou perfil"),
      "Clínica Beta · Profissional",
    );
    await usuario.click(screen.getByRole("button", { name: "Trocar" }));

    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/meu-dia"));
    expect(api.doCaminho("POST", "/auth/contexto")[0]?.corpo).toEqual({
      clinica_id: BETA,
      perfil: "profissional",
    });
  });

  it("o botão Menu abre a gaveta, leva o foco a ela e Esc devolve o foco ao botão", async () => {
    const usuario = userEvent.setup();
    await renderizar("gestor");
    const botao = screen.getByRole("button", { name: "Menu" });
    const lateral = screen.getByRole("complementary", { name: "Navegação" });
    expect(botao).toHaveAttribute("aria-expanded", "false");
    expect(botao).toHaveAttribute("aria-controls", lateral.id);

    await usuario.click(botao);
    expect(botao).toHaveAttribute("aria-expanded", "true");
    expect(lateral).toHaveAttribute("data-aberta", "true");
    expect(lateral).toContainElement(document.activeElement as HTMLElement);

    await usuario.keyboard("{Escape}");
    expect(botao).toHaveAttribute("aria-expanded", "false");
    expect(botao).toHaveFocus();
  });

  it("não tem violações de acessibilidade na página", async () => {
    const { container } = await renderizar("gestor");
    expect(await violacoesAxe(container, "pagina")).toEqual([]);
  });
});
