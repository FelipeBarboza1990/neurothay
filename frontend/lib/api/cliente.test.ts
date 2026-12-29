import { describe, expect, it, vi } from "vitest";

import { ClienteApi } from "@/lib/api/cliente";
import { ErroApi, ErroRede, mensagemDeErro } from "@/lib/api/erros";
import { criarApiFalsa, json, problema, tokenFalso, URL_TESTE } from "@/tests/api-falsa";

const TOKEN_VELHO = tokenFalso({ perfil: "gestor", jti: "velho" });
const TOKEN_NOVO = tokenFalso({ perfil: "gestor", jti: "novo" });
const TOKENS_NOVOS = { access_token: TOKEN_NOVO, token_type: "Bearer", expires_in: 900 };

/** `/me` aceita só o token novo, como a API depois que o velho expira. */
const meSoComTokenNovo = ({ autorizacao }: { autorizacao: string | null }) =>
  autorizacao === `Bearer ${TOKEN_NOVO}`
    ? json({ id: "u1", nome: "Renata", email: "r@x.example", contextos: [] })
    : problema(401, "nao_autenticado");

describe("ClienteApi", () => {
  it("envia o Bearer, usa credentials só em /v1/auth/* e monta caminho e consulta", async () => {
    const api = criarApiFalsa({
      "GET /funcionarios": json({ dados: [], paginacao: { proximo_cursor: null } }),
      "POST /auth/logout": { status: 204 },
    });
    api.cliente.definirToken(TOKEN_VELHO);

    await api.cliente.get("/funcionarios", { consulta: { limite: 10, cursor: undefined } });
    await api.cliente.post("/auth/logout");

    const [lista, sair] = api.chamadas;
    expect(lista?.url.href).toBe(`${URL_TESTE}/v1/funcionarios?limite=10`);
    expect(lista?.autorizacao).toBe(`Bearer ${TOKEN_VELHO}`);
    expect(lista?.credenciais).toBe("omit");
    expect(sair?.credenciais).toBe("include");
  });

  it("envia cabeçalhos extras da operação (Idempotency-Key) e os repete na renovação", async () => {
    let tentativas = 0;
    const api = criarApiFalsa({
      "POST /sessoes": () => {
        tentativas += 1;
        return tentativas === 1 ? problema(401, "nao_autenticado") : json({ id: "s" }, 201);
      },
      "POST /auth/refresh": json(TOKENS_NOVOS),
    });
    api.cliente.definirToken(TOKEN_VELHO);
    await api.cliente.post("/sessoes", {
      corpo: { agendamento_id: "a", medidas: [] },
      cabecalhos: { "Idempotency-Key": "chave-1" },
    });
    expect(
      api.doCaminho("POST", "/sessoes").map((c) => c.cabecalhos.get("idempotency-key")),
    ).toEqual(["chave-1", "chave-1"]);
  });

  it("substitui parâmetros de caminho com codificação", async () => {
    const api = criarApiFalsa({ "PATCH /vinculos/a%2Fb": json({ id: "a/b" }) });
    await api.cliente.patch("/vinculos/{id}", {
      caminho: { id: "a/b" },
      corpo: { status: "ativo" },
    });
    expect(api.chamadas[0]?.url.pathname).toBe("/v1/vinculos/a%2Fb");
    expect(api.chamadas[0]?.corpo).toEqual({ status: "ativo" });
  });

  it("renova uma única vez para várias chamadas que recebem 401 juntas e repete cada uma", async () => {
    const { promise: refreshPendente, resolve: liberarRefresh } = Promise.withResolvers<void>();
    const api = criarApiFalsa({
      "GET /me": meSoComTokenNovo,
      "POST /auth/refresh": async () => {
        await refreshPendente;
        return json(TOKENS_NOVOS);
      },
    });
    api.cliente.definirToken(TOKEN_VELHO);

    const chamadas = Promise.all([
      api.cliente.get("/me"),
      api.cliente.get("/me"),
      api.cliente.get("/me"),
    ]);
    await vi.waitFor(() => expect(api.doCaminho("POST", "/auth/refresh")).toHaveLength(1));
    liberarRefresh();
    const respostas = await chamadas;

    expect(respostas.map((r) => r.nome)).toEqual(["Renata", "Renata", "Renata"]);
    expect(api.doCaminho("POST", "/auth/refresh")).toHaveLength(1);
    expect(api.doCaminho("POST", "/auth/refresh")[0]?.credenciais).toBe("include");
    expect(api.cliente.token).toBe(TOKEN_NOVO);
    expect(api.doCaminho("GET", "/me").map((c) => c.autorizacao)).toEqual([
      `Bearer ${TOKEN_VELHO}`,
      `Bearer ${TOKEN_VELHO}`,
      `Bearer ${TOKEN_VELHO}`,
      `Bearer ${TOKEN_NOVO}`,
      `Bearer ${TOKEN_NOVO}`,
      `Bearer ${TOKEN_NOVO}`,
    ]);
  });

  it("não entra em laço: se a chamada repetida também der 401, desiste com o erro", async () => {
    const api = criarApiFalsa({
      "GET /me": problema(401, "nao_autenticado"),
      "POST /auth/refresh": json(TOKENS_NOVOS),
    });
    api.cliente.definirToken(TOKEN_VELHO);

    await expect(api.cliente.get("/me")).rejects.toMatchObject({ status: 401 });
    expect(api.doCaminho("GET", "/me")).toHaveLength(2);
    expect(api.doCaminho("POST", "/auth/refresh")).toHaveLength(1);
  });

  it("refresh recusado encerra a sessão local e avisa os ouvintes", async () => {
    const api = criarApiFalsa({
      "GET /me": problema(401, "nao_autenticado"),
      "POST /auth/refresh": problema(401, "nao_autenticado"),
    });
    const ouvinte = vi.fn();
    api.cliente.definirToken(TOKEN_VELHO);
    api.cliente.aoMudarToken(ouvinte);

    await expect(api.cliente.get("/me")).rejects.toBeInstanceOf(ErroApi);
    expect(api.cliente.token).toBeNull();
    expect(ouvinte).toHaveBeenCalledWith(null);
  });

  it("não renova quando falta o segundo fator nem em rotas de login", async () => {
    const api = criarApiFalsa({
      "GET /me": problema(401, "segundo_fator_necessario"),
      "POST /auth/login": problema(401, "nao_autenticado"),
      "POST /auth/refresh": json(TOKENS_NOVOS),
    });
    api.cliente.definirToken(TOKEN_VELHO);

    await expect(api.cliente.get("/me")).rejects.toMatchObject({
      codigo: "segundo_fator_necessario",
    });
    await expect(
      api.cliente.post("/auth/login", { corpo: { email: "a@b.example", senha: "x" } }),
    ).rejects.toMatchObject({ status: 401 });
    expect(api.doCaminho("POST", "/auth/refresh")).toHaveLength(0);
  });

  it("chamada que esperou outra renovação reusa o token novo sem renovar de novo", async () => {
    const api = criarApiFalsa({
      "GET /me": async (chamada) => {
        // Enquanto esta chamada "viajava", outra já renovou o token.
        if (chamada.autorizacao === `Bearer ${TOKEN_VELHO}`) api.cliente.definirToken(TOKEN_NOVO);
        return meSoComTokenNovo(chamada);
      },
      "POST /auth/refresh": json(TOKENS_NOVOS),
    });
    api.cliente.definirToken(TOKEN_VELHO);

    await api.cliente.get("/me");
    expect(api.doCaminho("POST", "/auth/refresh")).toHaveLength(0);
  });

  it("serializa a renovação entre abas com o Web Lock, quando existe", async () => {
    const request = vi.fn((_nome: string, callback: () => Promise<unknown>) => callback());
    vi.stubGlobal("navigator", { ...navigator, locks: { request } });
    const api = criarApiFalsa({ "POST /auth/refresh": json(TOKENS_NOVOS) });

    await expect(api.cliente.renovar()).resolves.toBe(TOKEN_NOVO);
    expect(request).toHaveBeenCalledWith("neurothay:renovar-sessao", expect.any(Function));
  });

  it("lê problem+json: código, erros por campo, request_id e Retry-After", async () => {
    const api = criarApiFalsa({
      "POST /auth/login": problema(
        429,
        "limite_excedido",
        {
          detail: "Tente mais tarde",
          request_id: "r-1",
          erros: [{ campo: "email", mensagem: "x" }],
        },
        { "retry-after": "90" },
      ),
    });
    const erro = await api.cliente
      .post("/auth/login", { corpo: { email: "a@b.example", senha: "x" } })
      .catch((e: unknown) => e);

    expect(erro).toBeInstanceOf(ErroApi);
    expect(erro).toMatchObject({
      status: 429,
      codigo: "limite_excedido",
      detalhe: "Tente mais tarde",
      requestId: "r-1",
      tentarEmSegundos: 90,
      erros: [{ campo: "email", mensagem: "x" }],
    });
  });

  it("deduz o código pelo status quando a resposta não é problem+json", async () => {
    const fetchHtml = vi.fn(async () => new Response("<h1>Bad gateway</h1>", { status: 403 }));
    const cliente = new ClienteApi(URL_TESTE, { fetch: fetchHtml as typeof fetch });
    await expect(cliente.get("/convites")).rejects.toMatchObject({ codigo: "sem_permissao" });
  });

  it("falha de rede vira ErroRede, com mensagem para o usuário", async () => {
    const cliente = new ClienteApi(URL_TESTE, {
      fetch: vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }) as typeof fetch,
    });
    const erro = await cliente.get("/convites").catch((e: unknown) => e);
    expect(erro).toBeInstanceOf(ErroRede);
    expect(mensagemDeErro(erro)).toMatch(/servidor/);
  });
});
