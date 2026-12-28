import type { Metadata } from "next";

import { ColunaAcesso, PaginaAcessoSimples } from "@/components/acesso/estrutura";
import { FormularioEsqueciSenha } from "@/components/acesso/formularios-senha";

export const metadata: Metadata = { title: "Esqueci minha senha" };

export default function PaginaEsqueciSenha() {
  return (
    <PaginaAcessoSimples>
      <ColunaAcesso>
        <FormularioEsqueciSenha />
      </ColunaAcesso>
    </PaginaAcessoSimples>
  );
}
