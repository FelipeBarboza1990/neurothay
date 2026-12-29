import type { Metadata, Viewport } from "next";

import { CascaPortal } from "@/components/casca/casca-portal";
import { GuardaRota } from "@/components/casca/guarda-rota";
import { ProvedorCriancaPortal } from "@/components/portal/contexto-crianca";
import { RegistroServiceWorker } from "@/components/portal/registro-service-worker";

/* PWA do portal: manifesto e service worker que guarda só arquivos estáticos do build
   (nenhuma resposta da API nem página com dados; docs/05_arquitetura.md, 5.11). */
export const metadata: Metadata = {
  title: {
    template: "%s · Portal dos responsáveis · NeuroThay",
    default: "Portal dos responsáveis",
  },
  manifest: "/manifest.webmanifest",
  icons: { apple: "/icones/apple-touch-icon.png" },
};

export const viewport: Viewport = { themeColor: "#2b6776" };

export default function LayoutPortal({ children }: LayoutProps<"/portal">) {
  return (
    <>
      <RegistroServiceWorker />
      <GuardaRota>
        <ProvedorCriancaPortal>
          <CascaPortal>{children}</CascaPortal>
        </ProvedorCriancaPortal>
      </GuardaRota>
    </>
  );
}
