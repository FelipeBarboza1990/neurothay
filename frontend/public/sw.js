/*
 * Service worker do portal dos responsáveis (docs/05_arquitetura.md, 5.11).
 *
 * Guarda SÓ arquivos estáticos do build (`/_next/static/`, com hash no nome) e os ícones.
 * Nunca guarda respostas da API (`/v1/`, outra origem) nem páginas HTML, que podem conter
 * dados da criança. Sem conexão, uma navegação recebe `offline.html`, uma página sem dados.
 * A versão vem do registro (`/sw.js?v=<build>`): um build novo instala outro service worker,
 * que espera o responsável tocar em "Atualizar" (mensagem `PULAR_ESPERA`).
 */
const VERSAO = new URL(self.location.href).searchParams.get("v") || "dev";
const PREFIXO_CACHE = "neurothay-estaticos-";
const CACHE = PREFIXO_CACHE + VERSAO;
const PAGINA_OFFLINE = "/offline.html";
const ARQUIVOS_FIXOS = [
  "/manifest.webmanifest",
  "/icone.svg",
  "/icones/icone-192.png",
  "/icones/icone-512.png",
  "/icones/icone-maskable-512.png",
];

/** Se a resposta deste endereço pode ir para o cache: só estáticos da própria origem. */
function podeGuardar(endereco, origem) {
  const url = new URL(endereco, origem);
  if (url.origin !== origem) return false;
  if (url.pathname.startsWith("/v1/")) return false;
  return url.pathname.startsWith("/_next/static/") || ARQUIVOS_FIXOS.includes(url.pathname);
}

/** Resposta própria para guardar: completa (200), mesma origem e que não seja HTML. */
function respostaGuardavel(resposta) {
  const tipo = resposta.headers.get("content-type") || "";
  return resposta.status === 200 && resposta.type === "basic" && !tipo.includes("text/html");
}

self.addEventListener("install", (evento) => {
  evento.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll([PAGINA_OFFLINE, ...ARQUIVOS_FIXOS])),
  );
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil(
    caches
      .keys()
      .then((nomes) =>
        Promise.all(
          nomes
            .filter((nome) => nome.startsWith(PREFIXO_CACHE) && nome !== CACHE)
            .map((nome) => caches.delete(nome)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("message", (evento) => {
  if (evento.data && evento.data.tipo === "PULAR_ESPERA") self.skipWaiting();
});

self.addEventListener("fetch", (evento) => {
  const pedido = evento.request;
  if (pedido.method !== "GET") return;

  if (pedido.mode === "navigate") {
    // Páginas sempre da rede; sem conexão, a página offline (sem dados).
    evento.respondWith(
      fetch(pedido).catch(() =>
        caches.match(PAGINA_OFFLINE).then((offline) => offline || Response.error()),
      ),
    );
    return;
  }

  if (!podeGuardar(pedido.url, self.location.origin)) return;

  evento.respondWith(
    caches.open(CACHE).then((cache) =>
      cache.match(pedido).then(
        (guardada) =>
          guardada ||
          fetch(pedido).then((resposta) => {
            if (respostaGuardavel(resposta)) cache.put(pedido, resposta.clone());
            return resposta;
          }),
      ),
    ),
  );
});
