"use client";

import { useCallback } from "react";

import { BaixarRelatorio } from "@/components/portal/baixar-relatorio";
import { CabecalhoPortal, ComCrianca } from "@/components/portal/contexto-crianca";
import { type CriancaPortal, nomeCurto } from "@/components/portal/textos";
import { Aviso } from "@/components/ui/aviso";
import { Cartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData } from "@/lib/formatos";
import { dataNaClinica } from "@/lib/tempo";

/** Relatórios que a equipe liberou para a família, com o PDF para baixar. */
export function TelaRelatoriosPortal() {
  return (
    <ComCrianca>
      {(crianca) => (
        <>
          <CabecalhoPortal
            trilha="Relatórios"
            titulo="Relatórios liberados"
            subtitulo={`Relatórios de ${nomeCurto(crianca)} que a equipe liberou para vocês.`}
          />
          <ListaRelatorios crianca={crianca} />
        </>
      )}
    </ComCrianca>
  );
}

function ListaRelatorios({ crianca }: { crianca: CriancaPortal }) {
  const { cliente } = useSessao();
  const relatorios = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/portal/criancas/{id}/relatorios", { caminho: { id: crianca.id }, signal })
          .then((r) => r.dados),
      [cliente, crianca.id],
    ),
  );

  if (relatorios.erro) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{relatorios.erro}</p>
      </Aviso>
    );
  }
  if (!relatorios.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando os relatórios…
      </p>
    );
  }
  if (relatorios.dados.length === 0) {
    return (
      <EstadoVazio icone="documento">
        Nenhum relatório liberado ainda. Quando a equipe liberar, ele aparece aqui.
      </EstadoVazio>
    );
  }
  return (
    <ul className="m-0 grid list-none gap-3 p-0">
      {relatorios.dados.map((r) => (
        <li key={r.id}>
          <Cartao asChild className="grid gap-3 p-[1.15rem]">
            <article aria-labelledby={`relatorio-${r.id}`}>
              <h2 id={`relatorio-${r.id}`} className="m-0 text-[1.0625rem]">
                {r.titulo}
              </h2>
              <p className="text-pequeno text-texto-suave">
                {formatarData(r.periodo_inicio)} a {formatarData(r.periodo_fim)}
                {r.autor_nome ? ` · ${r.autor_nome}` : ""}
                {r.liberado_em
                  ? ` · liberado em ${formatarData(dataNaClinica(r.liberado_em))}`
                  : ""}
              </p>
              <BaixarRelatorio relatorio={r} />
            </article>
          </Cartao>
        </li>
      ))}
    </ul>
  );
}
