"use client";

import { useCallback } from "react";

import { type Atalho, ListaAtalhos } from "@/components/portal/atalhos";
import { CabecalhoPortal, useCriancaPortal } from "@/components/portal/contexto-crianca";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";

/** "Mais" (protótipo portal/mais.html): comunicados, observações e relatórios. */
export function TelaMaisPortal() {
  const { sessao, cliente } = useSessao();
  const { crianca } = useCriancaPortal();
  const inicio = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        crianca
          ? cliente.get("/portal/criancas/{id}/inicio", { caminho: { id: crianca.id }, signal })
          : Promise.resolve(undefined),
      [cliente, crianca],
    ),
  );
  const naoLidos = inicio.dados?.novidades.comunicados_nao_lidos ?? 0;
  const nome = sessao.estado === "autenticado" ? sessao.usuario.nome : "";
  const itens: Atalho[] = [
    {
      href: "/portal/comunicados",
      icone: "mensagem",
      titulo: "Comunicados",
      detalhe:
        naoLidos > 0
          ? `${naoLidos} ${naoLidos === 1 ? "não lido" : "não lidos"}`
          : "Avisos da clínica",
    },
    {
      href: "/portal/observacoes",
      icone: "registrar",
      titulo: "Minhas observações",
      detalhe: "Conte para a equipe o que você percebeu",
    },
    {
      href: "/portal/relatorios",
      icone: "documento",
      titulo: "Relatórios liberados",
      detalhe: "Relatórios em PDF",
    },
  ];
  return (
    <>
      <CabecalhoPortal
        titulo="Mais"
        subtitulo={crianca ? `${nome} · responsável por ${crianca.nome}` : nome}
      />
      <nav aria-label="Outras seções do portal">
        <ListaAtalhos itens={itens} />
      </nav>
    </>
  );
}
