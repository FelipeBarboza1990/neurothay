"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { mensagemDeErro } from "@/lib/api/erros";
import type { Perfil } from "@/lib/api/tipos";
import { INICIO_POR_PERFIL, NOME_PERFIL } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { cn } from "@/lib/utils";

/**
 * Bloco do usuário (como `.usuario` do protótipo): nome, perfil e clínica atuais, troca de
 * contexto quando há mais de um vínculo e o botão Sair.
 */
export function MenuUsuario({ className }: { className?: string }) {
  const { sessao, escolherContexto, sair } = useSessao();
  const router = useRouter();
  const [erro, setErro] = useState<string>();
  const [trocando, setTrocando] = useState(false);

  if (sessao.estado !== "autenticado") return null;
  const { usuario, perfil, clinicaId } = sessao;

  const opcoes = usuario.contextos.flatMap((contexto) =>
    contexto.perfis.map((perfilContexto) => ({
      valor: `${contexto.clinica_id}|${perfilContexto}`,
      rotulo: `${contexto.clinica_nome} · ${NOME_PERFIL[perfilContexto]}`,
    })),
  );
  const atual = `${clinicaId ?? ""}|${perfil}`;
  const clinicaAtual = usuario.contextos.find((c) => c.clinica_id === clinicaId)?.clinica_nome;

  async function trocar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const escolha = String(new FormData(evento.currentTarget).get("contexto") ?? "");
    if (escolha === atual) return;
    const [novaClinica, novoPerfil] = escolha.split("|") as [string, Perfil];
    setErro(undefined);
    setTrocando(true);
    try {
      const perfilNovo = await escolherContexto(novaClinica, novoPerfil);
      if (perfilNovo) router.replace(INICIO_POR_PERFIL[perfilNovo]);
    } catch (falha) {
      setErro(mensagemDeErro(falha));
    } finally {
      setTrocando(false);
    }
  }

  return (
    <div className={cn("grid gap-[0.15rem] border-t border-borda px-3 pt-4", className)}>
      <span className="font-forte">{usuario.nome}</span>
      <span className="text-pequeno text-texto-suave">
        {NOME_PERFIL[perfil]}
        {clinicaAtual ? ` · ${clinicaAtual}` : ""}
      </span>
      {opcoes.length > 1 ? (
        <form onSubmit={trocar} className="mt-3 grid gap-2">
          <Selecao
            name="contexto"
            rotulo="Trocar clínica ou perfil"
            defaultValue={atual}
            className="text-pequeno"
          >
            {opcoes.map((opcao) => (
              <option key={opcao.valor} value={opcao.valor}>
                {opcao.rotulo}
              </option>
            ))}
          </Selecao>
          <Botao type="submit" variante="secundario" tamanho="pequeno" disabled={trocando}>
            {trocando ? "Trocando…" : "Trocar"}
          </Botao>
          {erro ? (
            <Aviso variante="atencao" role="alert">
              <p>{erro}</p>
            </Aviso>
          ) : null}
        </form>
      ) : null}
      <Botao
        variante="texto"
        tamanho="pequeno"
        className="mt-2 w-fit px-0"
        onClick={async () => {
          await sair();
          router.replace("/login");
        }}
      >
        <Icone nome="sair" />
        Sair
      </Botao>
    </div>
  );
}
