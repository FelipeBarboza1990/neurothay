import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";

import { ClienteApi } from "@/lib/api/cliente";
import type { UsuarioAtual } from "@/lib/api/tipos";
import { ProvedorSessao } from "@/lib/autenticacao/sessao";

export const URL_TESTE = "http://api.teste";

/** JWT só com o payload legível (a assinatura é conferida pela API, nunca pelo frontend). */
export function tokenFalso(claims: Record<string, unknown>): string {
  const base64url = (valor: unknown) =>
    btoa(JSON.stringify(valor)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `${base64url({ alg: "EdDSA", kid: "teste" })}.${base64url({ exp: 4102444800, ...claims })}.assinatura`;
}

export type Chamada = {
  metodo: string;
  caminho: string;
  url: URL;
  corpo: unknown;
  autorizacao: string | null;
  credenciais: RequestCredentials | undefined;
  ifMatch: string | null;
  cabecalhos: Headers;
};

type Resposta = { status: number; corpo?: unknown; cabecalhos?: Record<string, string> };
type Rota = (chamada: Chamada) => Resposta | Promise<Resposta>;

export function json(corpo: unknown, status = 200): Resposta {
  return { status, corpo };
}

export function problema(
  status: number,
  codigo: string,
  extra: Record<string, unknown> = {},
  cabecalhos?: Record<string, string>,
): Resposta {
  return {
    status,
    corpo: { type: "about:blank", title: "Erro", status, codigo, ...extra },
    cabecalhos: { "content-type": "application/problem+json", ...cabecalhos },
  };
}

/**
 * `fetch` simulado por rota ("POST /auth/login"). Rotas não registradas respondem 404,
 * e todas as chamadas ficam em `chamadas` para as asserções.
 */
export function criarApiFalsa(rotas: Record<string, Rota | Resposta>) {
  const chamadas: Chamada[] = [];
  const fetchFalso = vi.fn(async (entrada: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(entrada));
    const cabecalhos = new Headers(init?.headers);
    const chamada: Chamada = {
      metodo: init?.method ?? "GET",
      caminho: url.pathname.replace(/^\/v1/, ""),
      url,
      corpo: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
      autorizacao: cabecalhos.get("authorization"),
      credenciais: init?.credentials,
      ifMatch: cabecalhos.get("if-match"),
      cabecalhos,
    };
    chamadas.push(chamada);
    const rota = rotas[`${chamada.metodo} ${chamada.caminho}`];
    const resposta: Resposta = !rota
      ? problema(404, "nao_encontrado")
      : typeof rota === "function"
        ? await rota(chamada)
        : rota;
    if (resposta.status === 204) return new Response(null, { status: 204 });
    return new Response(JSON.stringify(resposta.corpo ?? {}), {
      status: resposta.status,
      headers: { "content-type": "application/json", ...resposta.cabecalhos },
    });
  });
  const cliente = new ClienteApi(URL_TESTE, { fetch: fetchFalso as typeof fetch });
  const doCaminho = (metodo: string, caminho: string) =>
    chamadas.filter((c) => c.metodo === metodo && c.caminho === caminho);
  return { cliente, chamadas, doCaminho, fetch: fetchFalso };
}

export function usuarioFalso(dados: Partial<UsuarioAtual> = {}): UsuarioAtual {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    nome: "Renata Gestora",
    email: "renata@clinica-alfa.example",
    dois_fatores_ativo: true,
    contextos: [
      {
        clinica_id: "00000000-0000-4000-8000-0000000000a1",
        clinica_nome: "Clínica Alfa",
        perfis: ["gestor"],
      },
    ],
    ...dados,
  };
}

/** Rotas de uma sessão já aberta (refresh pelo cookie + /me) para um perfil. */
export function rotasSessao(perfil: string, usuario: UsuarioAtual = usuarioFalso()) {
  return {
    "POST /auth/refresh": json({
      access_token: tokenFalso({ perfil, cid: usuario.contextos[0]?.clinica_id }),
      token_type: "Bearer",
      expires_in: 900,
    }),
    "GET /me": json(usuario),
  };
}

/** Renderiza dentro do provedor de sessão com o cliente de testes. */
export function renderComSessao(ui: ReactElement, cliente: ClienteApi): RenderResult {
  return render(<ProvedorSessao cliente={cliente}>{ui}</ProvedorSessao>);
}
