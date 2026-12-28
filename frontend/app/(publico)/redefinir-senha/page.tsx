import type { Metadata } from "next";
import { Suspense } from "react";

import { ColunaAcesso, PaginaAcessoSimples } from "@/components/acesso/estrutura";
import { FormularioRedefinirSenha } from "@/components/acesso/formularios-senha";

export const metadata: Metadata = { title: "Criar nova senha", referrer: "no-referrer" };

export default function PaginaRedefinirSenha() {
  return (
    <PaginaAcessoSimples>
      <ColunaAcesso>
        <Suspense>
          <FormularioRedefinirSenha />
        </Suspense>
      </ColunaAcesso>
    </PaginaAcessoSimples>
  );
}
