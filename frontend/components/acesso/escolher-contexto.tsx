"use client";

import { useState, type FormEvent } from "react";

import { TituloPasso } from "@/components/acesso/estrutura";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { mensagemDeErro } from "@/lib/api/erros";
import type { ContextoDisponivel, Perfil } from "@/lib/api/tipos";
import { NOME_PERFIL } from "@/lib/autenticacao/perfis";

type PropsEscolherContexto = {
  contextos: readonly ContextoDisponivel[];
  aoEscolher: (clinicaId: string, perfil: Perfil) => Promise<void>;
};

/** Escolha de clínica e perfil para quem tem mais de um vínculo. */
export function EscolherContexto({ contextos, aoEscolher }: PropsEscolherContexto) {
  const [erro, setErro] = useState<string>();
  const [enviando, setEnviando] = useState(false);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const escolha = String(new FormData(evento.currentTarget).get("contexto") ?? "");
    const [clinicaId, perfil] = escolha.split("|") as [string, Perfil | undefined];
    if (!perfil) {
      setErro("Escolha uma clínica e um perfil.");
      return;
    }
    setErro(undefined);
    setEnviando(true);
    try {
      await aoEscolher(clinicaId, perfil);
    } catch (falha) {
      setErro(mensagemDeErro(falha));
      setEnviando(false);
    }
  }

  return (
    <>
      <TituloPasso focar>Escolha onde entrar</TituloPasso>
      <p className="mb-3 text-texto-suave">
        Você tem acesso a mais de uma clínica ou perfil. Dá para trocar depois, no menu do usuário.
      </p>
      <form noValidate onSubmit={enviar} className="grid gap-5">
        <fieldset
          className="m-0 grid min-w-0 gap-4 border-0 p-0"
          aria-describedby={erro ? "erro-contexto" : undefined}
        >
          <legend className="sr-only">Clínica e perfil</legend>
          {contextos.map((contexto) => (
            <div key={contexto.clinica_id} className="grid gap-2">
              <p className="font-forte">{contexto.clinica_nome}</p>
              {contexto.perfis.map((perfil) => {
                const valor = `${contexto.clinica_id}|${perfil}`;
                return (
                  <label
                    key={valor}
                    className="flex min-h-[46px] cursor-pointer items-center gap-3 rounded-controle border border-borda-forte bg-superficie px-[0.8rem] py-[0.6rem] has-checked:border-acento has-checked:bg-acento-suave"
                  >
                    <input
                      type="radio"
                      name="contexto"
                      value={valor}
                      className="size-5 accent-acento"
                    />
                    <span>
                      {NOME_PERFIL[perfil]}{" "}
                      <span className="sr-only">em {contexto.clinica_nome}</span>
                    </span>
                  </label>
                );
              })}
            </div>
          ))}
        </fieldset>
        {erro ? (
          <Aviso variante="atencao" role="alert" id="erro-contexto">
            <p>{erro}</p>
          </Aviso>
        ) : null}
        <Botao type="submit" bloco disabled={enviando}>
          {enviando ? "Entrando…" : "Entrar"}
        </Botao>
      </form>
    </>
  );
}
