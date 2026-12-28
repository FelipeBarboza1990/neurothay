import type { Metadata } from "next";

import { ProvedorSessao } from "@/lib/autenticacao/sessao";

import "./globals.css";

export const metadata: Metadata = {
  title: { template: "%s · NeuroThay", default: "NeuroThay" },
  description:
    "Acompanhamento de crianças neurodivergentes por equipes multidisciplinares de clínicas.",
  robots: { index: false, follow: false },
};

export default function LayoutRaiz({ children }: LayoutProps<"/">) {
  return (
    <html lang="pt-BR">
      <body>
        <a
          href="#conteudo"
          className="absolute -top-16 left-4 z-[100] rounded-controle border-2 border-foco bg-superficie px-4 py-3 text-texto focus:top-4"
        >
          Pular para o conteúdo
        </a>
        <ProvedorSessao>{children}</ProvedorSessao>
      </body>
    </html>
  );
}
