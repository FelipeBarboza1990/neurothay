"use client";

import { useCallback } from "react";

import { CabecalhoPortal, ComCrianca } from "@/components/portal/contexto-crianca";
import {
  type AgendamentoPortal,
  type CriancaPortal,
  nomeCurto,
  STATUS_AGENDA,
  textoDiaHora,
} from "@/components/portal/textos";
import { Aviso } from "@/components/ui/aviso";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Selo } from "@/components/ui/selo";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { hojeIso, NOME_PROFISSAO } from "@/lib/formatos";
import { dataNaClinica, inicioDaSemana, somarDias, textoSemana } from "@/lib/tempo";

/** Semanas mostradas: a atual e as três seguintes. */
const SEMANAS = 4;

/** Agenda da criança (protótipo portal/agenda.html), da semana atual às próximas, por semana. */
export function TelaAgendaPortal() {
  return (
    <ComCrianca>
      {(crianca) => (
        <>
          <CabecalhoPortal
            titulo={`Agenda de ${nomeCurto(crianca)}`}
            subtitulo="Horários marcados pela clínica"
          />
          <SemanasAgenda crianca={crianca} />
          <p className="text-pequeno text-texto-suave">
            Para remarcar ou avisar uma falta, fale com a recepção da clínica.
          </p>
        </>
      )}
    </ComCrianca>
  );
}

function SemanasAgenda({ crianca }: { crianca: CriancaPortal }) {
  const { cliente } = useSessao();
  const semanaAtual = inicioDaSemana(hojeIso());
  const agenda = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/portal/criancas/{id}/agenda", {
            caminho: { id: crianca.id },
            consulta: { de: semanaAtual, ate: somarDias(semanaAtual, SEMANAS * 7) },
            signal,
          })
          .then((r) => r.dados),
      [cliente, crianca.id, semanaAtual],
    ),
  );

  if (agenda.erro) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{agenda.erro}</p>
      </Aviso>
    );
  }
  if (!agenda.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando a agenda…
      </p>
    );
  }
  if (agenda.dados.length === 0) {
    return (
      <EstadoVazio icone="agenda">Nenhuma sessão marcada para as próximas semanas.</EstadoVazio>
    );
  }

  const semanas = new Map<string, AgendamentoPortal[]>();
  for (const a of [...agenda.dados].sort((x, y) => x.inicio.localeCompare(y.inicio))) {
    const semana = inicioDaSemana(dataNaClinica(a.inicio));
    semanas.set(semana, [...(semanas.get(semana) ?? []), a]);
  }

  return [...semanas.entries()].map(([inicio, lista]) => {
    const titulo =
      inicio === semanaAtual
        ? "Esta semana"
        : inicio === somarDias(semanaAtual, 7)
          ? "Próxima semana"
          : textoSemana(inicio, somarDias(inicio, 6));
    return (
      <Cartao asChild key={inicio} className="p-[1.15rem]">
        <section aria-labelledby={`semana-${inicio}`}>
          <TituloCartao id={`semana-${inicio}`}>
            {titulo}
            {titulo.startsWith("Semana") ? null : (
              <span className="block text-pequeno font-normal text-texto-suave">
                {textoSemana(inicio, somarDias(inicio, 6))}
              </span>
            )}
          </TituloCartao>
          <ul className="m-0 grid list-none gap-0 p-0">
            {lista.map((a) => {
              const status = STATUS_AGENDA[a.status];
              return (
                <li
                  key={a.id}
                  className="grid gap-1 border-t border-borda py-3 first:border-t-0 first:pt-0 last:pb-0"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">{textoDiaHora(a.inicio)}</span>
                    <Selo variante={status.variante} icone={status.icone}>
                      {status.rotulo}
                    </Selo>
                  </div>
                  <span className={a.status === "cancelado" ? "text-texto-suave line-through" : ""}>
                    {NOME_PROFISSAO[a.profissao] ?? a.profissao} com {a.profissional_nome}
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      </Cartao>
    );
  });
}
