"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { mensagemDeErro } from "@/lib/api/erros";

type Pagina<T> = { dados: T[]; paginacao: { proximo_cursor?: string | null } };

export type ListaPaginada<T> = {
  itens: readonly T[];
  carregando: boolean;
  erro: string | undefined;
  temMais: boolean;
  carregarMais: () => void;
  /** Recarrega do começo (depois de criar um item, por exemplo). */
  recarregar: () => void;
  /** Troca um item já listado pela versão devolvida pela API. */
  atualizarItem: (item: T) => void;
};

/**
 * Lista com paginação por cursor (docs/07_api.md, 7.4). `buscar` deve ser estável
 * (useCallback): quando muda, a lista recomeça.
 */
export function usePaginado<T extends { id: string }>(
  buscar: (cursor: string | undefined, signal: AbortSignal) => Promise<Pagina<T>>,
): ListaPaginada<T> {
  const [itens, setItens] = useState<T[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string>();
  const [versao, setVersao] = useState(0);
  const controle = useRef<AbortController | null>(null);

  /** Busca uma página (`depois` = cursor) e anexa; sem cursor, substitui a lista. */
  const carregar = useCallback(
    (depois: string | undefined) => {
      controle.current?.abort();
      const atual = new AbortController();
      controle.current = atual;
      buscar(depois, atual.signal).then(
        (pagina) => {
          if (atual.signal.aborted) return;
          setItens((anteriores) => (depois ? [...anteriores, ...pagina.dados] : pagina.dados));
          setCursor(pagina.paginacao.proximo_cursor ?? null);
          setCarregando(false);
        },
        (falha: unknown) => {
          if (atual.signal.aborted) return;
          setErro(mensagemDeErro(falha));
          setCarregando(false);
        },
      );
      return atual;
    },
    [buscar],
  );

  useEffect(() => {
    const atual = carregar(undefined);
    return () => atual.abort();
  }, [carregar, versao]);

  return {
    itens,
    carregando,
    erro,
    temMais: cursor !== null,
    carregarMais: () => {
      if (!cursor) return;
      setCarregando(true);
      setErro(undefined);
      carregar(cursor);
    },
    recarregar: () => {
      setCarregando(true);
      setErro(undefined);
      setVersao((v) => v + 1);
    },
    atualizarItem: (item) =>
      setItens((anteriores) =>
        anteriores.map((existente) => (existente.id === item.id ? item : existente)),
      ),
  };
}
