import { act, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ClienteApi } from "@/lib/api/cliente";
import { useSessao } from "@/lib/autenticacao/sessao";
import {
  criarApiFalsa,
  problema,
  renderComSessao,
  rotasSessao,
  URL_TESTE,
} from "@/tests/api-falsa";

function Estado() {
  const { sessao } = useSessao();
  return (
    <p>
      {sessao.estado}
      {sessao.estado === "anonimo" && sessao.motivo ? `:${sessao.motivo}` : ""}
      {sessao.estado === "autenticado" ? `:${sessao.perfil}:${sessao.usuario.nome}` : ""}
    </p>
  );
}

describe("ProvedorSessao", () => {
  it("ao abrir, renova pelo cookie e carrega o usuário, sem gravar nada no navegador", async () => {
    const gravacoes = vi.spyOn(Storage.prototype, "setItem");
    const api = criarApiFalsa(rotasSessao("gestor"));
    renderComSessao(<Estado />, api.cliente);

    expect(screen.getByText("carregando")).toBeInTheDocument();
    expect(await screen.findByText("autenticado:gestor:Renata Gestora")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/auth/refresh")).toHaveLength(1);
    expect(gravacoes).not.toHaveBeenCalled();
    expect(localStorage.length + sessionStorage.length).toBe(0);
    expect(document.cookie).toBe("");
  });

  it("sem cookie válido, fica anônimo", async () => {
    const api = criarApiFalsa({ "POST /auth/refresh": problema(401, "nao_autenticado") });
    renderComSessao(<Estado />, api.cliente);
    expect(await screen.findByText("anonimo")).toBeInTheDocument();
  });

  it("API fora do ar ao abrir: anônimo por falta de conexão", async () => {
    const cliente = new ClienteApi(URL_TESTE, {
      fetch: vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }) as typeof fetch,
    });
    renderComSessao(<Estado />, cliente);
    expect(await screen.findByText("anonimo:sem-conexao")).toBeInTheDocument();
  });

  it("quando uma renovação posterior falha, a sessão vira expirada", async () => {
    const api = criarApiFalsa(rotasSessao("gestor"));
    renderComSessao(<Estado />, api.cliente);
    await screen.findByText(/^autenticado/);

    act(() => api.cliente.definirToken(null));
    expect(screen.getByText("anonimo:expirada")).toBeInTheDocument();
  });
});
