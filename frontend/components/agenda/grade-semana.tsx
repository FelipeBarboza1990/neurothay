import { Icone } from "@/components/ui/icone";
import { STATUS_AGENDAMENTO } from "@/lib/agenda";
import type { Agendamento } from "@/lib/api/tipos";
import { cn } from "@/lib/utils";
import {
  dataNaClinica,
  diaDaSemana,
  diaMes,
  horaNaClinica,
  minutosNoDia,
  NOMES_DIA,
  textoHora,
} from "@/lib/tempo";

/** Altura de uma hora na grade, em pixels (a do protótipo). */
const ALTURA_HORA = 84;

export type Visao = "profissional" | "sala";

/** O segundo dado do cartão: a sala (vendo por profissional) ou o profissional (vendo por sala). */
export function complemento(agendamento: Agendamento, visao: Visao): string {
  return visao === "profissional"
    ? (agendamento.sala?.nome ?? "Sem sala")
    : agendamento.profissional.nome;
}

/** Texto completo do cartão, lido pelo leitor de tela e usado no detalhe. */
export function descricaoAgendamento(agendamento: Agendamento, visao: Visao): string {
  const dia = dataNaClinica(agendamento.inicio);
  return [
    `${NOMES_DIA[diaDaSemana(dia)]}, ${diaMes(dia)}`,
    `${horaNaClinica(agendamento.inicio)} a ${horaNaClinica(agendamento.fim)}`,
    agendamento.crianca.nome,
    complemento(agendamento, visao),
    STATUS_AGENDAMENTO[agendamento.status].rotulo,
  ].join(", ");
}

type Posicionado = { agendamento: Agendamento; faixa: number; faixas: number };

/**
 * Distribui em faixas lado a lado os agendamentos que se sobrepõem no mesmo dia (vendo todos os
 * profissionais, ou um cancelado e o reagendamento no mesmo horário).
 */
function emFaixas(lista: readonly Agendamento[]): Posicionado[] {
  const ordenados = [...lista].sort((a, b) => a.inicio.localeCompare(b.inicio));
  const resultado: Posicionado[] = [];
  let grupo: Posicionado[] = [];
  let fimFaixas: number[] = [];
  let fimGrupo = -Infinity;
  const fecharGrupo = () => {
    for (const item of grupo) item.faixas = fimFaixas.length;
    resultado.push(...grupo);
    grupo = [];
    fimFaixas = [];
  };
  for (const agendamento of ordenados) {
    const inicio = new Date(agendamento.inicio).getTime();
    const fim = new Date(agendamento.fim).getTime();
    if (inicio >= fimGrupo) fecharGrupo();
    let faixa = fimFaixas.findIndex((f) => f <= inicio);
    if (faixa === -1) faixa = fimFaixas.push(fim) - 1;
    else fimFaixas[faixa] = fim;
    fimGrupo = Math.max(fimGrupo, fim);
    grupo.push({ agendamento, faixa, faixas: 1 });
  }
  fecharGrupo();
  return resultado;
}

type PropsGrade = {
  dias: readonly string[];
  agendamentos: readonly Agendamento[];
  visao: Visao;
  hoje: string;
  /** Minutos desde a meia-noite agora (linha do "agora" no dia de hoje). */
  agoraMinutos: number;
  aoAbrir: (agendamento: Agendamento) => void;
};

/** Grade da semana (protótipo agenda.html): um dia por coluna, horas na vertical. */
export function GradeSemana({
  dias,
  agendamentos,
  visao,
  hoje,
  agoraMinutos,
  aoAbrir,
}: PropsGrade) {
  const porDia = new Map<string, Agendamento[]>(dias.map((d) => [d, []]));
  for (const a of agendamentos) porDia.get(dataNaClinica(a.inicio))?.push(a);

  // Das 7h às 19h, ampliando para caber o que estiver fora disso.
  let primeiraHora = 7;
  let ultimaHora = 19;
  for (const a of agendamentos) {
    primeiraHora = Math.min(primeiraHora, Math.floor(minutosNoDia(a.inicio) / 60));
    const fim = dataNaClinica(a.fim) === dataNaClinica(a.inicio) ? minutosNoDia(a.fim) : 24 * 60;
    ultimaHora = Math.max(ultimaHora, Math.ceil(fim / 60));
  }
  const altura = (ultimaHora - primeiraHora) * ALTURA_HORA;
  const topo = (minutos: number) => ((minutos - primeiraHora * 60) / 60) * ALTURA_HORA;
  const horas = Array.from(
    { length: ultimaHora - primeiraHora - 1 },
    (_, i) => primeiraHora + 1 + i,
  );

  return (
    <div className="overflow-x-auto rounded-cartao border border-borda bg-superficie">
      <div
        className="grid"
        style={{
          gridTemplateColumns: `4.25rem repeat(${dias.length}, minmax(150px, 1fr))`,
          minWidth: `${4.25 * 16 + dias.length * 150}px`,
        }}
      >
        <div className="border-b border-borda" />
        {dias.map((dia) => (
          <h3
            key={dia}
            id={`dia-${dia}`}
            className={cn(
              "sticky top-0 border-b border-l border-borda bg-superficie p-3 text-[1rem] font-forte",
              dia === hoje && "bg-acento-suave text-acento-forte",
            )}
          >
            {NOMES_DIA[diaDaSemana(dia)]}
            {dia === hoje ? " (hoje)" : ""}
            <small className="block font-normal text-texto-suave">{diaMes(dia)}</small>
          </h3>
        ))}
        <div className="relative" style={{ height: altura }} aria-hidden="true">
          {horas.map((h) => (
            <span
              key={h}
              className="absolute right-[0.6rem] -translate-y-[0.6em] text-mini text-texto-suave tabular-nums"
              style={{ top: (h - primeiraHora) * ALTURA_HORA }}
            >
              {textoHora(h * 60)}
            </span>
          ))}
        </div>
        {dias.map((dia) => {
          const lista = emFaixas(porDia.get(dia) ?? []);
          return (
            <div
              key={dia}
              className="relative border-l border-borda"
              style={{
                height: altura,
                backgroundImage: "linear-gradient(var(--borda) 1px, transparent 1px)",
                backgroundSize: `100% ${ALTURA_HORA}px`,
              }}
            >
              {lista.length > 0 ? (
                <ol aria-labelledby={`dia-${dia}`} className="m-0 list-none p-0">
                  {lista.map(({ agendamento: a, faixa, faixas }) => {
                    const inicio = minutosNoDia(a.inicio);
                    const fim =
                      dataNaClinica(a.fim) === dia ? minutosNoDia(a.fim) : ultimaHora * 60;
                    return (
                      <li
                        key={a.id}
                        className="absolute px-[3px]"
                        style={{
                          top: topo(inicio) + 2,
                          height: Math.max(topo(fim) - topo(inicio) - 3, 40),
                          left: `${(faixa / faixas) * 100}%`,
                          width: `${100 / faixas}%`,
                        }}
                      >
                        <BotaoAgendamento
                          agendamento={a}
                          visao={visao}
                          aoAbrir={aoAbrir}
                          className="h-full"
                        />
                      </li>
                    );
                  })}
                </ol>
              ) : null}
              {dia === hoje &&
              agoraMinutos > primeiraHora * 60 &&
              agoraMinutos < ultimaHora * 60 ? (
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-0 border-t-2 border-erro"
                  style={{ top: topo(agoraMinutos) }}
                />
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}

const COR_CARTAO = {
  agendado: "border-l-info bg-info-suave",
  realizado: "border-l-ok bg-ok-suave",
  falta: "border-l-atencao bg-atencao-suave",
  cancelado: "border-l-borda-forte bg-neutro-suave",
} as const;

const COR_STATUS = {
  agendado: "text-info",
  realizado: "text-ok",
  falta: "text-atencao",
  cancelado: "text-texto-suave",
} as const;

/** Cartão clicável de um agendamento (na grade e na lista do dia). */
export function BotaoAgendamento({
  agendamento: a,
  visao,
  aoAbrir,
  className,
}: {
  agendamento: Agendamento;
  visao: Visao;
  aoAbrir: (agendamento: Agendamento) => void;
  className?: string;
}) {
  const status = STATUS_AGENDAMENTO[a.status];
  return (
    <button
      type="button"
      onClick={() => aoAbrir(a)}
      aria-label={descricaoAgendamento(a, visao)}
      className={cn(
        "grid w-full cursor-pointer content-start gap-[0.1rem] overflow-hidden rounded-[8px] border-0 border-l-4 px-2 py-[0.35rem] text-left text-mini/snug text-texto",
        "hover:brightness-[0.97] focus-visible:outline-offset-1",
        COR_CARTAO[a.status],
        a.status === "cancelado" && "line-through decoration-texto-suave",
        className,
      )}
    >
      <b className="truncate text-pequeno">{a.crianca.nome}</b>
      <span className="truncate">
        {horaNaClinica(a.inicio)}–{horaNaClinica(a.fim)} · {complemento(a, visao)}
      </span>
      <span className={cn("inline-flex items-center gap-1 font-forte", COR_STATUS[a.status])}>
        <Icone nome={status.icone} className="size-[0.95rem]" />
        {status.rotulo}
      </span>
    </button>
  );
}
