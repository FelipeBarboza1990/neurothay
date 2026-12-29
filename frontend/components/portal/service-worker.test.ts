import { readFileSync } from "node:fs";
import { join } from "node:path";
import { runInNewContext } from "node:vm";
import { describe, expect, it, vi } from "vitest";

import { registrarServiceWorker } from "@/components/portal/registro-service-worker";

const ORIGEM = "https://app.neurothay.example";
const CODIGO = readFileSync(join(process.cwd(), "public", "sw.js"), "utf8");

type Ouvinte = (evento: unknown) => void;

/** Carrega public/sw.js num contexto isolado com `self` e `caches` simulados. */
function carregarSw() {
  const ouvintes: Record<string, Ouvinte> = {};
  const guardados = new Map<string, unknown>();
  const cache = {
    match: vi.fn(async () => undefined),
    put: vi.fn(async (pedido: { url: string }, resposta: unknown) => {
      guardados.set(pedido.url, resposta);
    }),
    addAll: vi.fn(async () => undefined),
  };
  const contexto: Record<string, unknown> = {
    URL,
    Response,
    Promise,
    self: {
      location: new URL(`${ORIGEM}/sw.js?v=abc`),
      addEventListener: (tipo: string, fn: Ouvinte) => {
        ouvintes[tipo] = fn;
      },
      skipWaiting: vi.fn(),
      clients: { claim: vi.fn() },
    },
    caches: { open: vi.fn(async () => cache), keys: vi.fn(async () => []), match: vi.fn() },
    // Resposta da própria origem (`type: "basic"`), como o navegador entrega ao service worker.
    fetch: vi.fn(async () => {
      const resposta = {
        status: 200,
        type: "basic",
        headers: new Headers({ "content-type": "application/javascript" }),
        clone: () => resposta,
      };
      return resposta;
    }),
  };
  runInNewContext(CODIGO, contexto);
  const podeGuardar = contexto.podeGuardar as (url: string, origem: string) => boolean;
  return { ouvintes, cache, contexto, podeGuardar, guardados };
}

function eventoFetch(url: string, mode: RequestMode = "cors", method = "GET") {
  return { request: { url, mode, method }, respondWith: vi.fn() };
}

describe("service worker do portal", () => {
  it("só guarda estáticos do build e ícones; nunca API nem páginas", () => {
    const { podeGuardar } = carregarSw();
    expect(podeGuardar(`${ORIGEM}/_next/static/chunks/app-123.js`, ORIGEM)).toBe(true);
    expect(podeGuardar(`${ORIGEM}/icones/icone-192.png`, ORIGEM)).toBe(true);
    expect(podeGuardar(`${ORIGEM}/v1/portal/criancas`, ORIGEM)).toBe(false);
    expect(podeGuardar("https://api.neurothay.example/v1/portal/criancas", ORIGEM)).toBe(false);
    expect(podeGuardar("https://api.neurothay.example/_next/static/a.js", ORIGEM)).toBe(false);
    expect(podeGuardar(`${ORIGEM}/portal`, ORIGEM)).toBe(false);
    expect(podeGuardar(`${ORIGEM}/portal/evolucao?_rsc=1`, ORIGEM)).toBe(false);
    expect(podeGuardar(`${ORIGEM}/offline.html`, ORIGEM)).toBe(false);
  });

  it("não intercepta chamadas da API nem envios", () => {
    const { ouvintes } = carregarSw();
    const api = eventoFetch("https://api.neurothay.example/v1/portal/relatorios/1/pdf");
    ouvintes.fetch?.(api);
    expect(api.respondWith).not.toHaveBeenCalled();
    const post = eventoFetch(`${ORIGEM}/_next/static/a.js`, "cors", "POST");
    ouvintes.fetch?.(post);
    expect(post.respondWith).not.toHaveBeenCalled();
  });

  it("guarda um estático na primeira busca, com o cache da versão", async () => {
    const { ouvintes, contexto, guardados } = carregarSw();
    const evento = eventoFetch(`${ORIGEM}/_next/static/chunks/a.js`);
    ouvintes.fetch?.(evento);
    await evento.respondWith.mock.calls[0]?.[0];
    expect(guardados.has(`${ORIGEM}/_next/static/chunks/a.js`)).toBe(true);
    expect((contexto.caches as { open: ReturnType<typeof vi.fn> }).open).toHaveBeenCalledWith(
      "neurothay-estaticos-abc",
    );
  });

  it("páginas vêm da rede; sem conexão, a página offline", async () => {
    const { ouvintes, contexto } = carregarSw();
    const offline = new Response("offline");
    contexto.fetch = vi.fn(async () => {
      throw new TypeError("sem rede");
    });
    (contexto.caches as { match: ReturnType<typeof vi.fn> }).match.mockResolvedValue(offline);
    const evento = eventoFetch(`${ORIGEM}/portal/agenda`, "navigate");
    ouvintes.fetch?.(evento);
    await expect(evento.respondWith.mock.calls[0]?.[0]).resolves.toBe(offline);
    expect((contexto.caches as { match: ReturnType<typeof vi.fn> }).match).toHaveBeenCalledWith(
      "/offline.html",
    );
  });

  it("pula a espera só quando o portal pede (botão Atualizar)", () => {
    const { ouvintes, contexto } = carregarSw();
    const self = contexto.self as { skipWaiting: ReturnType<typeof vi.fn> };
    ouvintes.message?.({ data: { tipo: "outra" } });
    expect(self.skipWaiting).not.toHaveBeenCalled();
    ouvintes.message?.({ data: { tipo: "PULAR_ESPERA" } });
    expect(self.skipWaiting).toHaveBeenCalledOnce();
  });
});

describe("registrarServiceWorker", () => {
  it("registra com a versão e o escopo do portal e avisa da versão nova esperando", async () => {
    const esperando = { state: "installed" } as ServiceWorker;
    const registro = { waiting: esperando, addEventListener: vi.fn() };
    const container = {
      register: vi.fn(async () => registro),
      controller: {},
    } as unknown as ServiceWorkerContainer;
    const aviso = vi.fn();
    await registrarServiceWorker(container, "b1", aviso);
    expect(container.register).toHaveBeenCalledWith("/sw.js?v=b1", { scope: "/portal" });
    expect(aviso).toHaveBeenCalledWith(esperando);
  });

  it("na primeira instalação (sem controle) não mostra aviso de atualização", async () => {
    const registro = { waiting: { state: "installed" }, addEventListener: vi.fn() };
    const container = {
      register: vi.fn(async () => registro),
      controller: null,
    } as unknown as ServiceWorkerContainer;
    const aviso = vi.fn();
    await registrarServiceWorker(container, "b1", aviso);
    expect(aviso).not.toHaveBeenCalled();
  });
});
