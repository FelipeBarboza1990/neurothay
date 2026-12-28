import type { Metadata } from "next";
import { Suspense } from "react";

import { ColunaAcesso, PaginaAcessoSimples } from "@/components/acesso/estrutura";
import { FormularioConvite } from "@/components/acesso/formulario-convite";

export const metadata: Metadata = { title: "Convite", referrer: "no-referrer" };

export default function PaginaConvite() {
  return (
    <PaginaAcessoSimples>
      <ColunaAcesso>
        <Suspense>
          <FormularioConvite />
        </Suspense>
      </ColunaAcesso>
    </PaginaAcessoSimples>
  );
}
