"use client";

import Link from "next/link";
import { useCallback, useState, type ReactNode } from "react";

import { rotuloProfissional } from "@/components/equipe/selecao-profissional";
import { BarrasHorizontais, GraficoBarras, porcentagem } from "@/components/painel/graficos";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone, type NomeIcone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { useProfissionaisAtivos } from "@/lib/api/catalogos";
import type { Agendamento, Indicadores, StatusAgendamento } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, hojeIso } from "@/lib/formatos";
import { cn } from "@/lib/utils";
import {
  dataNaClinica,
  diaDaSemana,
  diaMes,
  fimDoMes,
  inicioDaSemana,
  inicioDoMes,
  instanteNaClinica,
  NOMES_DIA_CURTO,
  somarDias,
} from "@/lib/tempo";

type Periodo = "esta-semana" | "semana-anterior" | "este-mes" | "mes-anterior";

const NOME_PERIODO: Record<Periodo, string> = {
  "esta-semana": "Esta semana",
  "semana-anterior": "Semana anterior",
  "este-mes": "Este mês",
  "mes-anterior": "Mês anterior",
};

/** Datas (inclusivas, no fuso da clínica) de cada período. */
export function intervaloDoPeriodo(periodo: Periodo, hoje: string): { de: string; ate: string } {
  switch (periodo) {
    case "esta-semana": {
      const de = inicioDaSemana(hoje);
      return { de, ate: somarDias(de, 6) };
    }
    case "semana-anterior": {
      const de = somarDias(inicioDaSemana(hoje), -7);
      return { de, ate: somarDias(de, 6) };
    }
    case "este-mes":
      return { de: inicioDoMes(hoje), ate: fimDoMes(hoje) };
    case "mes-anterior": {
      const de = inicioDoMes(somarDias(inicioDoMes(hoje), -1));
      return { de, ate: fimDoMes(de) };
    }
  }
}

const SERIES: readonly { status: StatusAgendamento; nome: string; cor: string }[] = [
  { status: "realizado", nome: "Realizadas", cor: "var(--ok)" },
  { status: "falta", nome: "Faltas", cor: "var(--atencao)" },
  { status: "agendado", nome: "Agendadas", cor: "var(--info)" },
  { status: "cancelado", nome: "Canceladas", cor: "var(--borda-forte)" },
];

/** Sessões do período por dia (semana) ou por semana (mês), contadas por status. */
function sessoesNoPeriodo(agendamentos: readonly Agendamento[], de: string, ate: string) {
  const dias: string[] = [];
  for (let d = de; d <= ate; d = somarDias(d, 1)) dias.push(d);
  const porSemana = dias.length > 7;
  const grupos = porSemana ? [...new Set(dias.map(inicioDaSemana))] : dias;
  // Fim de semana só aparece se tiver atendimento.
  const comAtendimento = new Set(agendamentos.map((a) => dataNaClinica(a.inicio)));
  const visiveis = porSemana
    ? grupos
    : grupos.filter((d) => diaDaSemana(d) % 6 !== 0 || comAtendimento.has(d));
  const indice = new Map(visiveis.map((g, i) => [g, i]));
  const valores = SERIES.map(() => visiveis.map(() => 0));
  for (const a of agendamentos) {
    const dia = dataNaClinica(a.inicio);
    const i = indice.get(porSemana ? inicioDaSemana(dia) : dia);
    const s = SERIES.findIndex((serie) => serie.status === a.status);
    const linha = valores[s];
    if (i !== undefined && linha) linha[i] = (linha[i] ?? 0) + 1;
  }
  return {
    porSemana,
    rotulos: visiveis.map((g) =>
      porSemana
        ? `Sem. ${diaMes(g < de ? de : g)}`
        : `${NOMES_DIA_CURTO[diaDaSemana(g)]} ${diaMes(g)}`,
    ),
    series: SERIES.map((s, i) => ({ nome: s.nome, cor: s.cor, valores: valores[i] ?? [] })),
  };
}

type Dados = { indicadores: Indicadores; agendamentos: readonly Agendamento[] };

/** Dashboard da clínica (protótipo dashboard.html): indicadores administrativos, sem dado clínico. */
export function TelaDashboard() {
  const { cliente } = useSessao();
  const hoje = hojeIso();
  const [periodo, setPeriodo] = useState<Periodo>("esta-semana");
  const [profissional, setProfissional] = useState("");
  const { de, ate } = intervaloDoPeriodo(periodo, hoje);
  const profissionais = useProfissionaisAtivos();
  const dados = useRecurso<Dados>(
    useCallback(
      async (signal: AbortSignal) => {
        const profissional_id = profissional || undefined;
        const [indicadores, agendamentos] = await Promise.all([
          cliente.get("/indicadores", { consulta: { de, ate, profissional_id }, signal }),
          cliente.get("/agendamentos", {
            consulta: {
              de: instanteNaClinica(de, "00:00"),
              ate: instanteNaClinica(somarDias(ate, 1), "00:00"),
              profissional_id,
            },
            signal,
          }),
        ]);
        return { indicadores, agendamentos: agendamentos.dados };
      },
      [cliente, de, ate, profissional],
    ),
  );
  const ind = dados.dados?.indicadores;
  const lista = dados.dados?.agendamentos ?? [];
  const previstas = lista.filter((a) => a.status !== "cancelado").length;
  const grafico = sessoesNoPeriodo(lista, de, ate);
  const faltas = ind?.faltas ?? {};

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1>Dashboard da clínica</h1>
          <p className="mt-1 text-texto-suave">
            {NOME_PERIODO[periodo]}: {formatarData(de)} a {formatarData(ate)}
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <Selecao
            rotulo="Período"
            value={periodo}
            onChange={(e) => setPeriodo(e.target.value as Periodo)}
          >
            {(Object.keys(NOME_PERIODO) as Periodo[]).map((p) => (
              <option key={p} value={p}>
                {NOME_PERIODO[p]}
              </option>
            ))}
          </Selecao>
          <Selecao
            rotulo="Profissional"
            value={profissional}
            onChange={(e) => setProfissional(e.target.value)}
          >
            <option value="">Todos os profissionais</option>
            {(profissionais.dados ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {rotuloProfissional(p)}
              </option>
            ))}
          </Selecao>
          <Botao asChild>
            <Link href="/agenda">
              <Icone nome="agenda" />
              Abrir a agenda
            </Link>
          </Botao>
        </div>
      </div>

      {dados.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{dados.erro}</p>
        </Aviso>
      ) : null}
      <p role="status" className="sr-only">
        {dados.carregando ? "Carregando os indicadores…" : ""}
      </p>

      {ind ? (
        <>
          <section aria-labelledby="titulo-indicadores">
            <h2 id="titulo-indicadores" className="sr-only">
              Indicadores do período
            </h2>
            <div className="grid grid-cols-2 gap-4 desktop:grid-cols-5">
              <Kpi
                icone="check"
                rotulo="Sessões realizadas"
                valor={String(ind.sessoes_realizadas)}
                contexto={`de ${previstas} previstas · ${plural(ind.cancelamentos, "cancelada", "canceladas")}`}
              />
              <Kpi
                icone="falta"
                rotulo="Faltas"
                valor={porcentagem(faltas.taxa ?? 0)}
                contexto={`${plural(faltas.total ?? 0, "falta", "faltas")} · ${plural(faltas.justificadas ?? 0, "justificada", "justificadas")}`}
              />
              <Kpi
                icone="agenda"
                rotulo="Ocupação"
                valor={porcentagem(ind.ocupacao_agenda)}
                contexto="das horas disponíveis dos profissionais"
              />
              <Kpi
                icone="pessoas"
                rotulo="Pacientes ativos"
                valor={String(ind.pacientes_ativos)}
                contexto="crianças em atendimento"
              />
              <Kpi
                icone="alerta"
                rotulo="Revisões vencidas"
                valor={String(ind.planos_revisao_vencida)}
                contexto="planos terapêuticos"
                atencao={ind.planos_revisao_vencida > 0}
              />
            </div>
          </section>

          <div className="grid grid-cols-[minmax(0,1fr)] gap-6 desktop:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Cartao asChild>
              <section aria-labelledby="titulo-sessoes">
                <TituloCartao id="titulo-sessoes" className="mb-1">
                  {grafico.porSemana ? "Sessões por semana" : "Sessões por dia"}
                </TituloCartao>
                <p className="mb-4 text-pequeno text-texto-suave">Por situação do agendamento</p>
                {lista.length > 0 ? (
                  <GraficoBarras
                    descricao={`${grafico.porSemana ? "Sessões por semana" : "Sessões por dia"}, de ${formatarData(de)} a ${formatarData(ate)}: ${grafico.series
                      .map((s) => `${s.valores.reduce((a, b) => a + b, 0)} ${s.nome.toLowerCase()}`)
                      .join(", ")}.`}
                    rotulos={grafico.rotulos}
                    series={grafico.series}
                    rotuloEixo={grafico.porSemana ? "Semana" : "Dia"}
                  />
                ) : (
                  <EstadoVazio icone="agenda">Nenhuma sessão agendada no período.</EstadoVazio>
                )}
              </section>
            </Cartao>
            <Cartao asChild>
              <section aria-labelledby="titulo-ocupacao">
                <TituloCartao id="titulo-ocupacao" className="mb-1">
                  Ocupação por profissional
                </TituloCartao>
                <p className="mb-4 text-pequeno text-texto-suave">
                  Horas agendadas sobre as horas disponíveis
                </p>
                {ind.por_profissional && ind.por_profissional.length > 0 ? (
                  <BarrasHorizontais
                    rotulo="Ocupação por profissional"
                    itens={[...ind.por_profissional]
                      .sort((a, b) => (b.ocupacao ?? 0) - (a.ocupacao ?? 0))
                      .map((p) => ({
                        nome: p.nome ?? "—",
                        detalhe: `${plural(p.sessoes_realizadas ?? 0, "realizada", "realizadas")} · ${plural(p.faltas ?? 0, "falta", "faltas")}`,
                        fracao: p.ocupacao ?? 0,
                      }))}
                  />
                ) : (
                  <EstadoVazio icone="pessoas">
                    Sem disponibilidade cadastrada no período.
                  </EstadoVazio>
                )}
              </section>
            </Cartao>
          </div>
          <p className="text-pequeno text-texto-suave">
            O dashboard mostra só números administrativos. O conteúdo dos planos e das sessões fica
            restrito à equipe de cada criança.
          </p>
        </>
      ) : null}
    </div>
  );
}

function Kpi({
  icone,
  rotulo,
  valor,
  contexto,
  atencao = false,
}: {
  icone: NomeIcone;
  rotulo: string;
  valor: string;
  contexto: ReactNode;
  atencao?: boolean;
}) {
  return (
    <article
      className={cn(
        "grid content-start gap-[0.35rem] rounded-cartao border border-borda bg-superficie p-5 shadow-cartao",
        atencao && "border-atencao-suave bg-atencao-suave",
      )}
    >
      <h3 className="flex items-center gap-2 text-pequeno font-semibold text-texto-suave">
        <Icone nome={icone} />
        {rotulo}
      </h3>
      <p className={cn("text-[2.125rem]/[1.1] font-bold tabular-nums", atencao && "text-atencao")}>
        {valor}
      </p>
      <p className="text-pequeno text-texto-suave">{contexto}</p>
    </article>
  );
}

/** "1 falta", "2 faltas". */
function plural(n: number, um: string, varios: string): string {
  return `${n} ${n === 1 ? um : varios}`;
}
