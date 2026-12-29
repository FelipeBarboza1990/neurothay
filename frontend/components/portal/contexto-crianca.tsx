"use client";

import Link from "next/link";
import { createContext, Fragment, useCallback, useContext, useState, type ReactNode } from "react";

import { type CriancaPortal } from "@/components/portal/textos";
import { Aviso } from "@/components/ui/aviso";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Selecao } from "@/components/ui/selecao";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";

type ValorCrianca = {
  criancas: readonly CriancaPortal[];
  /** Criança escolhida (a primeira, se nenhuma foi escolhida). */
  crianca: CriancaPortal | undefined;
  selecionar: (id: string) => void;
  carregando: boolean;
  erro: string | undefined;
};

const ContextoCrianca = createContext<ValorCrianca | null>(null);

/**
 * Crianças do responsável nesta clínica (`GET /portal/criancas`) e a escolhida no momento.
 * A escolha vive só na memória da aba: nada da criança fica guardado no aparelho.
 */
export function ProvedorCriancaPortal({ children }: { children: ReactNode }) {
  const { cliente } = useSessao();
  const lista = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        cliente.get("/portal/criancas", { signal }).then((resposta) => resposta.dados),
      [cliente],
    ),
  );
  const [escolhida, setEscolhida] = useState<string>();
  const criancas = lista.dados ?? [];
  const crianca = criancas.find((c) => c.id === escolhida) ?? criancas[0];

  return (
    <ContextoCrianca.Provider
      value={{
        criancas,
        crianca,
        selecionar: setEscolhida,
        carregando: lista.carregando,
        erro: lista.erro,
      }}
    >
      {children}
    </ContextoCrianca.Provider>
  );
}

export function useCriancaPortal(): ValorCrianca {
  const valor = useContext(ContextoCrianca);
  if (!valor) throw new Error("useCriancaPortal precisa estar dentro de <ProvedorCriancaPortal>.");
  return valor;
}

/** Troca de criança, só quando o responsável acompanha mais de uma. */
export function SeletorCrianca() {
  const { criancas, crianca, selecionar } = useCriancaPortal();
  if (criancas.length < 2 || !crianca) return null;
  return (
    <Selecao
      rotulo="Criança"
      value={crianca.id}
      onChange={(evento) => selecionar(evento.target.value)}
    >
      {criancas.map((c) => (
        <option key={c.id} value={c.id}>
          {c.nome}
        </option>
      ))}
    </Selecao>
  );
}

/**
 * Mostra o conteúdo da criança escolhida, ou o estado de carregamento, erro ou "sem
 * criança". `key` pela criança: trocar de criança recomeça o estado da tela.
 */
export function ComCrianca({ children }: { children: (crianca: CriancaPortal) => ReactNode }) {
  const { crianca, carregando, erro } = useCriancaPortal();
  if (erro) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{erro}</p>
      </Aviso>
    );
  }
  if (carregando && !crianca) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando…
      </p>
    );
  }
  if (!crianca) {
    return (
      <EstadoVazio icone="pessoas">
        Nenhuma criança ligada ao seu acesso nesta clínica. Se algo estiver errado, fale com a
        recepção.
      </EstadoVazio>
    );
  }
  return <Fragment key={crianca.id}>{children(crianca)}</Fragment>;
}

/** Título da página do portal, com a troca de criança logo abaixo quando houver mais de uma. */
export function CabecalhoPortal({
  titulo,
  subtitulo,
  trilha,
}: {
  titulo: ReactNode;
  subtitulo?: ReactNode;
  /** Página de "Mais": mostra o caminho de volta. */
  trilha?: string;
}) {
  return (
    <div className="grid gap-4">
      {trilha ? (
        <nav aria-label="Você está em">
          <ol className="m-0 flex list-none gap-2 p-0 text-pequeno">
            <li>
              <Link href="/portal/mais" className="text-acento-forte">
                Mais
              </Link>
              <span aria-hidden="true"> ›</span>
            </li>
            <li aria-current="page">{trilha}</li>
          </ol>
        </nav>
      ) : null}
      <div>
        <h1 className="text-[1.5rem]">{titulo}</h1>
        {subtitulo ? <p className="mt-1 text-texto-suave">{subtitulo}</p> : null}
      </div>
      <SeletorCrianca />
    </div>
  );
}
