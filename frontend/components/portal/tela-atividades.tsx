"use client";

import { useCallback } from "react";

import { CabecalhoPortal, ComCrianca } from "@/components/portal/contexto-crianca";
import { type CriancaPortal, nomeCurto } from "@/components/portal/textos";
import { Aviso } from "@/components/ui/aviso";
import { Cartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData } from "@/lib/formatos";
import { dataNaClinica } from "@/lib/tempo";

/** Atividades para casa publicadas pela equipe (protótipo portal/atividades.html). */
export function TelaAtividadesPortal() {
  return (
    <ComCrianca>
      {(crianca) => (
        <>
          <CabecalhoPortal
            titulo="Atividades para casa"
            subtitulo={`Sugeridas pela equipe para continuar o trabalho com ${nomeCurto(crianca)} no dia a dia.`}
          />
          <ListaAtividades crianca={crianca} />
        </>
      )}
    </ComCrianca>
  );
}

function ListaAtividades({ crianca }: { crianca: CriancaPortal }) {
  const { cliente } = useSessao();
  const atividades = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/portal/criancas/{id}/atividades-casa", { caminho: { id: crianca.id }, signal })
          .then((r) => r.dados),
      [cliente, crianca.id],
    ),
  );

  if (atividades.erro) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{atividades.erro}</p>
      </Aviso>
    );
  }
  if (!atividades.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando as atividades…
      </p>
    );
  }
  if (atividades.dados.length === 0) {
    return <EstadoVazio icone="tarefas">Nenhuma atividade para casa no momento.</EstadoVazio>;
  }
  return atividades.dados.map((a) => (
    <Cartao asChild key={a.id} className="grid gap-3 p-[1.15rem]">
      <article aria-labelledby={`atividade-${a.id}`}>
        <div>
          <h2 id={`atividade-${a.id}`} className="m-0 text-[1.125rem]">
            {a.titulo}
          </h2>
          <p className="text-pequeno text-texto-suave">
            {[
              a.profissional_nome,
              a.publicada_em ? `desde ${formatarData(dataNaClinica(a.publicada_em))}` : undefined,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        {a.instrucoes ? (
          <div>
            <h3 className="m-0 text-[1rem]">Como fazer</h3>
            <p className="mt-1 whitespace-pre-line">{a.instrucoes}</p>
          </div>
        ) : null}
        {a.frequencia_sugerida ? (
          <p>
            <span className="font-semibold">Quando:</span> {a.frequencia_sugerida}
          </p>
        ) : null}
      </article>
    </Cartao>
  ));
}
