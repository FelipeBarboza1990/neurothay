"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { CabecalhoPortal, ComCrianca } from "@/components/portal/contexto-crianca";
import {
  comoMedir,
  type CriancaPortal,
  nomeCurto,
  type ObjetivoEvolucao,
  SITUACAO_OBJETIVO,
  textoMedida,
} from "@/components/portal/textos";
import { GraficoLinha } from "@/components/painel/graficos";
import { Aviso } from "@/components/ui/aviso";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, hojeIso } from "@/lib/formatos";
import { limitesMedida } from "@/lib/plano";
import { somarDias } from "@/lib/tempo";

const PERIODOS = [
  { dias: 91, rotulo: "Últimos 3 meses" },
  { dias: 182, rotulo: "Últimos 6 meses" },
  { dias: 365, rotulo: "Últimos 12 meses" },
] as const;

/**
 * Evolução no portal (protótipo portal/evolucao.html): só os objetivos que a equipe marcou
 * como visíveis para a família, com números calculados pela API e nenhuma interpretação.
 */
export function TelaEvolucaoPortal() {
  return (
    <ComCrianca>
      {(crianca) => (
        <>
          <CabecalhoPortal
            titulo={`Evolução de ${nomeCurto(crianca)}`}
            subtitulo="O que a equipe liberou para vocês acompanharem."
          />
          <PainelEvolucao crianca={crianca} />
        </>
      )}
    </ComCrianca>
  );
}

function PainelEvolucao({ crianca }: { crianca: CriancaPortal }) {
  const { cliente } = useSessao();
  const [dias, setDias] = useState<number>(182);
  const hoje = hojeIso();
  const de = somarDias(hoje, -dias);
  const evolucao = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        cliente.get("/portal/criancas/{id}/evolucao", {
          caminho: { id: crianca.id },
          consulta: { de, ate: hoje },
          signal,
        }),
      [cliente, crianca.id, de, hoje],
    ),
  );
  const e = evolucao.dados;
  const nome = nomeCurto(crianca);
  const acompanhados = (e?.objetivos ?? []).filter((o) => o.status !== "alcancado");
  const alcancados = (e?.objetivos ?? []).filter((o) => o.status === "alcancado");
  const comPresenca = e ? e.frequencia.realizadas + e.frequencia.faltas : 0;

  return (
    <>
      <div className="max-w-[18rem]">
        <Selecao
          rotulo="Período"
          value={dias}
          onChange={(evento) => setDias(Number(evento.target.value))}
        >
          {PERIODOS.map((p) => (
            <option key={p.dias} value={p.dias}>
              {p.rotulo}
            </option>
          ))}
        </Selecao>
      </div>

      {evolucao.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{evolucao.erro}</p>
        </Aviso>
      ) : null}
      {!e && !evolucao.erro ? (
        <p role="status" className="text-texto-suave">
          Carregando a evolução…
        </p>
      ) : null}

      {e ? (
        <>
          <Cartao asChild className="p-[1.15rem]">
            <section aria-labelledby="titulo-resumo">
              <TituloCartao id="titulo-resumo">Resumo</TituloCartao>
              <dl className="m-0 grid grid-cols-2 gap-3">
                <div className="grid">
                  <dt className="order-2 text-pequeno">objetivos alcançados</dt>
                  <dd className="order-1 m-0 text-[1.75rem] font-forte text-ok">
                    {alcancados.length}
                  </dd>
                </div>
                <div className="grid">
                  <dt className="order-2 text-pequeno">em andamento</dt>
                  <dd className="order-1 m-0 text-[1.75rem] font-forte text-acento-forte">
                    {acompanhados.filter((o) => o.status === "em_andamento").length}
                  </dd>
                </div>
              </dl>
              <p className="mt-4">
                {comPresenca > 0 ? (
                  <>
                    Presença de {formatarData(e.periodo.de)} a {formatarData(e.periodo.ate)}:{" "}
                    <span className="font-forte">
                      {e.frequencia.realizadas} de {comPresenca} sessões
                    </span>
                    .
                  </>
                ) : (
                  "Ainda sem sessões realizadas no período."
                )}
              </p>
            </section>
          </Cartao>

          <section aria-labelledby="titulo-acompanhados" className="grid gap-3">
            <h2 id="titulo-acompanhados" className="m-0 text-[1.25rem]">
              Objetivos acompanhados
            </h2>
            {acompanhados.length === 0 ? (
              <EstadoVazio icone="grafico">
                {e.objetivos.length === 0
                  ? `A equipe ainda não liberou objetivos de ${nome} para acompanhamento no portal.`
                  : "Nenhum objetivo em andamento no período."}
              </EstadoVazio>
            ) : (
              acompanhados.map((o) => (
                <CartaoObjetivo
                  key={o.objetivo_base_id}
                  objetivo={o}
                  de={e.periodo.de}
                  ate={e.periodo.ate}
                />
              ))
            )}
          </section>

          {alcancados.length > 0 ? (
            <Cartao asChild className="p-[1.15rem]">
              <section aria-labelledby="titulo-alcancados">
                <TituloCartao id="titulo-alcancados">Alcançados</TituloCartao>
                <ul className="m-0 grid list-none gap-2 p-0">
                  {alcancados.map((o) => (
                    <li key={o.objetivo_base_id} className="flex items-start justify-between gap-2">
                      <span>{o.descricao}</span>
                      <Selo variante="ok" icone="check">
                        Alcançado
                      </Selo>
                    </li>
                  ))}
                </ul>
              </section>
            </Cartao>
          ) : null}
        </>
      ) : null}

      <Link
        href="/portal/relatorios"
        className="inline-flex items-center gap-2 font-semibold text-acento-forte"
      >
        <Icone nome="documento" />
        Ver relatórios liberados
      </Link>
    </>
  );
}

function CartaoObjetivo({
  objetivo: o,
  de,
  ate,
}: {
  objetivo: ObjetivoEvolucao;
  de: string;
  ate: string;
}) {
  const situacao = SITUACAO_OBJETIVO[o.status];
  const formatar = (valor: number) => textoMedida(o, valor);
  const [min, max] = limitesMedida(
    o,
    o.serie.map((p) => p.valor),
  );
  const meta = o.meta_valor ?? undefined;
  const pontos = [...o.serie].sort((a, b) => a.data.localeCompare(b.data));
  const descricao = `${o.descricao}, ${comoMedir(o)}. ${
    pontos.length === 0
      ? "Sem registros no período."
      : `Registros: ${pontos.map((p) => `${formatarData(p.data)}, ${formatar(p.valor)}`).join("; ")}.`
  }${meta !== undefined ? ` Meta: ${formatar(meta)}.` : ""}`;

  return (
    <Cartao asChild className="p-[1.15rem]">
      <article className="grid gap-3">
        <header className="flex flex-wrap items-start justify-between gap-2">
          <h3 className="m-0 text-[1.0625rem]">{o.descricao}</h3>
          <Selo variante={situacao.variante} icone={situacao.icone}>
            {situacao.rotulo}
          </Selo>
        </header>
        <p className="text-pequeno text-texto-suave">
          {o.area} · {comoMedir(o)}
        </p>
        {pontos.length === 0 ? (
          <EstadoVazio icone="grafico">Sem registros no período.</EstadoVazio>
        ) : (
          <GraficoLinha
            descricao={descricao}
            pontos={pontos}
            de={de}
            ate={ate}
            min={min}
            max={max}
            meta={
              meta !== undefined ? { valor: meta, rotulo: `Meta: ${formatar(meta)}` } : undefined
            }
            formatar={formatar}
            rotuloValor="Registro"
          />
        )}
      </article>
    </Cartao>
  );
}
