"use client";

import { useCallback, useEffect, useState } from "react";

import { mensagemDeErro } from "@/lib/api/erros";

export type Recurso<T> = {
  dados: T | undefined;
  /** Erro original (para decidir pela situação, como 403 `fora_da_equipe`). */
  falha: unknown;
  erro: string | undefined;
  carregando: boolean;
  recarregar: () => void;
  /** Troca os dados pela versão devolvida numa edição, sem buscar de novo. */
  definir: (dados: T | ((atual: T | undefined) => T | undefined)) => void;
};

/**
 * Carrega um recurso com `buscar` (estável, via useCallback) e cancela a busca ao sair da tela.
 * `buscar` nulo = não carregar (perfil sem acesso, por exemplo).
 */
export function useRecurso<T>(buscar: ((signal: AbortSignal) => Promise<T>) | null): Recurso<T> {
  const [dados, setDados] = useState<T>();
  const [falha, setFalha] = useState<unknown>();
  const [carregando, setCarregando] = useState(buscar !== null);
  const [versao, setVersao] = useState(0);

  useEffect(() => {
    if (!buscar) return;
    const controle = new AbortController();
    buscar(controle.signal).then(
      (resultado) => {
        if (controle.signal.aborted) return;
        setDados(resultado);
        setFalha(undefined);
        setCarregando(false);
      },
      (erro: unknown) => {
        if (controle.signal.aborted) return;
        setFalha(erro);
        setCarregando(false);
      },
    );
    return () => controle.abort();
  }, [buscar, versao]);

  const recarregar = useCallback(() => {
    setCarregando(true);
    setVersao((v) => v + 1);
  }, []);

  return {
    dados,
    falha,
    erro: falha === undefined ? undefined : mensagemDeErro(falha),
    carregando,
    recarregar,
    definir: setDados,
  };
}
