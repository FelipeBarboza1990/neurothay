import type { NextConfig } from "next";

const emDesenvolvimento = process.env.NODE_ENV === "development";

/* O navegador chama a API em outra origem (access token em memória, refresh em cookie
   httpOnly de `/v1/auth`): a origem dela precisa estar em connect-src. */
const origemApi = new URL(process.env.NEXT_PUBLIC_NEUROTHAY_API_URL ?? "http://localhost:8000")
  .origin;

/* CSP de base. Sem nonce, o Next precisa de 'unsafe-inline' para os scripts de hidratação;
   'unsafe-eval' só existe em desenvolvimento (recarga rápida). A CSP com nonce prevista em
   docs/05_arquitetura.md (5.11) entra junto com as telas autenticadas. */
const politicaDeConteudo = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${emDesenvolvimento ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self' ${origemApi}${emDesenvolvimento ? " ws:" : ""}`,
  "manifest-src 'self'",
  "worker-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const cabecalhosDeSeguranca = [
  { key: "Content-Security-Policy", value: politicaDeConteudo },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
];

/* Versão do build: entra na URL do service worker do portal (`/sw.js?v=`), então cada build
   instala um service worker novo e descarta o cache de estáticos do anterior. */
const versaoApp = process.env.NEXT_PUBLIC_VERSAO_APP ?? Date.now().toString(36);

const nextConfig: NextConfig = {
  output: "standalone",
  env: { NEXT_PUBLIC_VERSAO_APP: versaoApp },
  poweredByHeader: false,
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    root: __dirname,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  outputFileTracingRoot: __dirname,
  async headers() {
    return [
      { source: "/:path*", headers: cabecalhosDeSeguranca },
      { source: "/sw.js", headers: [{ key: "Cache-Control", value: "no-cache" }] },
    ];
  },
};

export default nextConfig;
