"use client";

import { useEffect, useRef, useState } from "react";

import { Botao } from "@/components/ui/botao";

/** Versão do build, embutida pelo next.config: muda a URL do service worker a cada build. */
const VERSAO_APP = process.env.NEXT_PUBLIC_VERSAO_APP ?? "dev";

/** Escopo do service worker: só o portal (a área da clínica não é PWA). */
export const ESCOPO_SW = "/portal";

/**
 * Registra `/sw.js?v=<versão>` e avisa quando um service worker novo terminou de instalar
 * e está esperando (só quando já há um no controle; o primeiro assume sozinho).
 */
export async function registrarServiceWorker(
  container: ServiceWorkerContainer,
  versao: string,
  aoTerAtualizacao: (esperando: ServiceWorker) => void,
): Promise<ServiceWorkerRegistration> {
  const registro = await container.register(`/sw.js?v=${encodeURIComponent(versao)}`, {
    scope: ESCOPO_SW,
  });
  const avisar = (trabalhador: ServiceWorker | null) => {
    if (trabalhador && container.controller) aoTerAtualizacao(trabalhador);
  };
  avisar(registro.waiting);
  registro.addEventListener("updatefound", () => {
    const novo = registro.installing;
    novo?.addEventListener("statechange", () => {
      if (novo.state === "installed") avisar(novo);
    });
  });
  return registro;
}

/**
 * PWA do portal: registra o service worker só no build de produção e mostra o aviso
 * "nova versão" com o botão Atualizar (o novo assume e a página recarrega uma vez).
 */
export function RegistroServiceWorker() {
  const [esperando, setEsperando] = useState<ServiceWorker | null>(null);
  const atualizando = useRef(false);

  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    const container = navigator.serviceWorker;
    const aoTrocarControle = () => {
      if (atualizando.current) window.location.reload();
    };
    container.addEventListener("controllerchange", aoTrocarControle);
    registrarServiceWorker(container, VERSAO_APP, setEsperando).catch(() => {
      // Sem service worker o portal funciona igual, só não instala nem tem página offline.
    });
    return () => container.removeEventListener("controllerchange", aoTrocarControle);
  }, []);

  if (!esperando) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-0 top-0 z-30 flex flex-wrap items-center justify-center gap-3 bg-acento-forte px-4 py-2 text-sobre-acento"
    >
      <p>Há uma nova versão do portal.</p>
      <Botao
        variante="secundario"
        tamanho="pequeno"
        onClick={() => {
          atualizando.current = true;
          esperando.postMessage({ tipo: "PULAR_ESPERA" });
        }}
      >
        Atualizar
      </Botao>
    </div>
  );
}
