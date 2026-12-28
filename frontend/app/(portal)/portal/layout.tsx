import type { Metadata, Viewport } from "next";

import { CascaPortal } from "@/components/casca/casca-portal";

/* Manifesto mínimo do PWA. O service worker (só arquivos estáticos, nenhum dado
   clínico em cache) chega com o portal, na etapa 7. */
export const metadata: Metadata = {
  title: {
    template: "%s · Portal dos responsáveis · NeuroThay",
    default: "Portal dos responsáveis",
  },
  manifest: "/manifest.webmanifest",
};

export const viewport: Viewport = { themeColor: "#2b6776" };

export default function LayoutPortal({ children }: LayoutProps<"/portal">) {
  return <CascaPortal>{children}</CascaPortal>;
}
