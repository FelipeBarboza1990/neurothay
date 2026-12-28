import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { GuardaRota, redirecionamentoDaGuarda } from "@/components/casca/guarda-rota";
import {
  criarApiFalsa,
  problema,
  renderComSessao,
  rotasSessao,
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

function renderizar(rotas: Parameters<typeof criarApiFalsa>[0]) {
  const api = criarApiFalsa(rotas);
  renderComSessao(
    <GuardaRota>
      <h1>Área protegida</h1>
    </GuardaRota>,
    api.cliente,
  );
  return api;
}

beforeEach(() => {
  navegacao.roteador.replace.mockClear();
});

describe("GuardaRota", () => {
  it("sem sessão, manda para o login guardando a página pedida, sem mostrar a área", async () => {
    navegacao.caminho = "/equipe";
    renderizar({ "POST /auth/refresh": problema(401, "nao_autenticado") });
    expect(screen.getByRole("status")).toHaveTextContent("Carregando sua sessão");
    await waitFor(() =>
      expect(navegacao.roteador.replace).toHaveBeenCalledWith("/login?volta=%2Fequipe"),
    );
    expect(screen.queryByText("Área protegida")).not.toBeInTheDocument();
  });

  it("perfil sem acesso à rota vai para a própria página inicial", async () => {
    navegacao.caminho = "/equipe";
    renderizar(rotasSessao("recepcao"));
    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/agenda"));
    expect(screen.queryByText("Área protegida")).not.toBeInTheDocument();
  });

  it("responsável não entra na área da clínica, e a equipe não entra no portal", async () => {
    navegacao.caminho = "/";
    renderizar(rotasSessao("responsavel"));
    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/portal"));
  });

  it("perfil com acesso vê a área depois de renovar a sessão pelo cookie", async () => {
    navegacao.caminho = "/equipe";
    const api = renderizar(rotasSessao("gestor"));
    expect(await screen.findByText("Área protegida")).toBeInTheDocument();
    expect(navegacao.roteador.replace).not.toHaveBeenCalled();
    expect(api.doCaminho("POST", "/auth/refresh")).toHaveLength(1);
  });

  it("decide o destino para cada estado da sessão", () => {
    const usuario = usuarioFalso();
    expect(redirecionamentoDaGuarda({ estado: "carregando" }, "/")).toBeNull();
    expect(redirecionamentoDaGuarda({ estado: "anonimo", motivo: "saiu" }, "/equipe")).toBe(
      "/login",
    );
    expect(redirecionamentoDaGuarda({ estado: "sem-contexto", usuario }, "/equipe")).toBe(
      "/login?volta=%2Fequipe",
    );
    expect(
      redirecionamentoDaGuarda(
        { estado: "autenticado", perfil: "operador", clinicaId: null, usuario },
        "/portal",
      ),
    ).toBe("/plataforma");
  });
});
