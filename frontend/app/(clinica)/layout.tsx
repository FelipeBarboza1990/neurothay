import { Suspense } from "react";

import { CascaClinica } from "@/components/casca/casca-clinica";
import { GuardaRota } from "@/components/casca/guarda-rota";
import { Aviso } from "@/components/ui/aviso";

/**
 * Área da equipe da clínica: só com sessão e perfil de equipe (o menu segue o perfil).
 * O Suspense dá ao pré-render um esqueleto estático para as rotas com parâmetro
 * (`/criancas/[id]`), cujo caminho só existe na requisição.
 */
export default function LayoutClinica({ children }: LayoutProps<"/">) {
  return (
    <Suspense
      fallback={
        <main id="conteudo" className="grid min-h-screen place-items-center px-6">
          <Aviso variante="neutro" icone="relogio" role="status">
            <p>Carregando sua sessão…</p>
          </Aviso>
        </main>
      }
    >
      <GuardaRota>
        <CascaClinica>{children}</CascaClinica>
      </GuardaRota>
    </Suspense>
  );
}
