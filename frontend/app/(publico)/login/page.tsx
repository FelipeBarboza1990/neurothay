import type { Metadata } from "next";

import { Marca } from "@/components/casca/marca";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Entrar" };

const PASSOS = ["E-mail e senha", "Código de verificação"];

const PERFIS = [
  { nome: "Gestor da clínica", descricao: "dashboard com indicadores e agenda da clínica." },
  { nome: "Recepção", descricao: "agenda, agendamentos e faltas, sem conteúdo clínico." },
  {
    nome: "Profissional",
    descricao: "meu dia, perfil da criança, plano, evolução e registro de sessão.",
  },
  { nome: "Responsável", descricao: "portal dos pais, melhor em tela de celular." },
];

/**
 * Tela de entrada no visual do protótipo (passo 1). O formulário fica desativado:
 * a autenticação de verdade (senha + 2FA na API) é a etapa 3.
 */
export default function PaginaLogin() {
  return (
    <main id="conteudo" className="grid min-h-screen desktop:grid-cols-2">
      <section
        aria-labelledby="titulo-login"
        className="grid place-items-center bg-superficie px-6 py-12"
      >
        <div className="grid w-full max-w-[420px] gap-6">
          <Marca />
          <div className="grid gap-3">
            <ol
              aria-label="Etapas do acesso"
              className="flex list-none gap-2 p-0 text-pequeno text-texto-suave"
            >
              {PASSOS.map((passo, indice) => (
                <li
                  key={passo}
                  aria-current={indice === 0 ? "step" : undefined}
                  className={cn(
                    "inline-flex items-center gap-[0.4rem] aria-[current=step]:font-forte aria-[current=step]:text-acento-forte",
                    indice > 0 &&
                      "before:mr-1 before:w-6 before:border-t before:border-borda-forte before:content-['']",
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "inline-grid size-[1.6rem] place-items-center rounded-full text-[0.8rem] font-bold",
                      indice === 0
                        ? "bg-acento-suave text-acento-forte"
                        : "bg-neutro-suave text-texto-suave",
                    )}
                  >
                    {indice + 1}
                  </span>
                  {passo}
                </li>
              ))}
            </ol>
            <h1 id="titulo-login" className="mb-2">
              Entrar
            </h1>
            <p className="mb-3 text-texto-suave">Use o e-mail cadastrado pela sua clínica.</p>
            <form aria-describedby="aviso-autenticacao" className="grid gap-5">
              <fieldset disabled className="m-0 grid min-w-0 gap-5 border-0 p-0">
                <legend className="sr-only">Dados de acesso</legend>
                <Campo rotulo="E-mail" type="email" autoComplete="username" />
                <Campo rotulo="Senha" type="password" autoComplete="current-password" />
                <Aviso variante="neutro" icone="cadeado" id="aviso-autenticacao">
                  <p>Autenticação chega na etapa 3.</p>
                </Aviso>
                <Botao type="submit" bloco>
                  Continuar
                </Botao>
              </fieldset>
            </form>
          </div>
          <p className="text-pequeno text-texto-suave">
            Recebeu um convite por e-mail? Use o link do convite para criar sua senha.
          </p>
        </div>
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
