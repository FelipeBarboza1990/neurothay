"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { Aviso } from "@/components/ui/aviso";
import { INICIO_POR_PERFIL, podeAcessar } from "@/lib/autenticacao/perfis";
import { useSessao, type Sessao } from "@/lib/autenticacao/sessao";

/** Para onde mandar quem não pode ver `caminho` (ou `null` se pode). */
export function redirecionamentoDaGuarda(sessao: Sessao, caminho: string): string | null {
  switch (sessao.estado) {
    case "carregando":
      return null;
    case "anonimo":
      return sessao.motivo === "saiu" ? "/login" : `/login?volta=${encodeURIComponent(caminho)}`;
    case "sem-contexto":
      return `/login?volta=${encodeURIComponent(caminho)}`;
    case "autenticado":
      return podeAcessar(sessao.perfil, caminho) ? null : INICIO_POR_PERFIL[sessao.perfil];
  }
}

/**
 * Guarda das áreas autenticadas: sem sessão, vai ao login (com `volta`); com perfil que
 * não pode abrir a rota, vai à página inicial do próprio perfil. Nada da área aparece
 * antes da sessão confirmada.
 */
export function GuardaRota({ children }: { children: ReactNode }) {
  const { sessao } = useSessao();
  const caminho = usePathname();
  const router = useRouter();
  const destino = redirecionamentoDaGuarda(sessao, caminho);

  useEffect(() => {
    if (destino) router.replace(destino);
  }, [destino, router]);

  if (sessao.estado !== "autenticado" || destino) {
    return (
      <main id="conteudo" className="grid min-h-screen place-items-center px-6">
        <Aviso variante="neutro" icone="relogio" role="status">
          <p>{destino ? "Redirecionando…" : "Carregando sua sessão…"}</p>
        </Aviso>
      </main>
    );
  }
  return children;
}
