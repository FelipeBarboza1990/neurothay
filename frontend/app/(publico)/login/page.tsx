import type { Metadata } from "next";
import { Suspense } from "react";

import { ColunaAcesso } from "@/components/acesso/estrutura";
import { FormularioLogin } from "@/components/acesso/formulario-login";

export const metadata: Metadata = { title: "Entrar" };

const PERFIS = [
  { nome: "Gestor da clínica", descricao: "dashboard com indicadores e agenda da clínica." },
  { nome: "Recepção", descricao: "agenda, agendamentos e faltas, sem conteúdo clínico." },
  {
    nome: "Profissional",
    descricao: "meu dia, perfil da criança, plano, evolução e registro de sessão.",
  },
  { nome: "Responsável", descricao: "portal dos pais, melhor em tela de celular." },
];

/** Tela de entrada no visual do protótipo: e-mail e senha, depois o 2FA e a escolha de contexto. */
export default function PaginaLogin() {
  return (
    <main id="conteudo" className="grid min-h-screen desktop:grid-cols-2">
      <section aria-label="Acesso" className="grid place-items-center bg-superficie px-6 py-12">
        <ColunaAcesso
          rodape={
            <p className="text-pequeno text-texto-suave">
              Recebeu um convite por e-mail? Use o link do convite para criar sua senha.
            </p>
          }
        >
          <Suspense>
            <FormularioLogin />
          </Suspense>
        </ColunaAcesso>
      </section>

      <section
        aria-labelledby="titulo-perfis"
        className="grid content-center gap-6 px-5 py-8 desktop:p-12"
      >
        <div className="grid gap-2">
          <h2 id="titulo-perfis">Um acesso para cada papel</h2>
          <p className="text-texto-suave">
            Cada pessoa vê só o que lhe cabe, conforme o perfil definido pela clínica:
          </p>
        </div>
        <ul className="grid gap-3 pl-5">
          {PERFIS.map(({ nome, descricao }) => (
            <li key={nome} className="list-disc">
              <b className="font-forte">{nome}:</b> {descricao}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
