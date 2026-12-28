"use client";

import { useCallback } from "react";

import { listarTodos } from "@/lib/api/listar-todos";
import type { Crianca, Profissional, Sala } from "@/lib/api/tipos";
import { useRecurso, type Recurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";

/** Profissionais ativos da clínica, para filtros e formulários da agenda. */
export function useProfissionaisAtivos(): Recurso<readonly Profissional[]> {
  const { cliente } = useSessao();
  return useRecurso<readonly Profissional[]>(
    useCallback(
      (signal: AbortSignal) =>
        listarTodos((cursor) =>
          cliente.get("/profissionais", {
            consulta: { status: "ativo", limite: 100, cursor },
            signal,
          }),
        ),
      [cliente],
    ),
  );
}

/** Salas da clínica (ativas e inativas; quem usa decide o que mostrar). */
export function useSalas(): Recurso<readonly Sala[]> {
  const { cliente } = useSessao();
  return useRecurso<readonly Sala[]>(
    useCallback(
      async (signal: AbortSignal) => (await cliente.get("/salas", { signal })).dados,
      [cliente],
    ),
  );
}

/** Crianças ativas que o perfil vê (para o profissional, só as da sua equipe). */
export function useCriancasAtivas(): Recurso<readonly Crianca[]> {
  const { cliente } = useSessao();
  return useRecurso<readonly Crianca[]>(
    useCallback(
      (signal: AbortSignal) =>
        listarTodos((cursor) =>
          cliente.get("/criancas", {
            consulta: { status: "ativa", limite: 100, cursor },
            signal,
          }),
        ),
      [cliente],
    ),
  );
}
