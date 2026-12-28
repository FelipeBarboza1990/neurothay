"use client";

import { useCallback, useId, useState } from "react";

import { DetalheAgendamento } from "@/components/agenda/detalhe-agendamento";
import {
  FormularioAgendamento,
  type ResultadoAgendamento,
} from "@/components/agenda/formulario-agendamento";
import { BotaoAgendamento, GradeSemana, type Visao } from "@/components/agenda/grade-semana";
import { rotuloProfissional } from "@/components/equipe/selecao-profissional";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import {
  gereAgendaDaClinica,
  meuProfissionalId,
  MOTIVO_CONFLITO,
  podeAlterar,
  STATUS_AGENDAMENTO,
} from "@/lib/agenda";
import { useProfissionaisAtivos, useSalas } from "@/lib/api/catalogos";
import type { Agendamento, Clinica, SerieAgendamentoCriada } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, hojeIso } from "@/lib/formatos";
import { cn } from "@/lib/utils";
import {
  dataNaClinica,
  dataPorExtenso,
  diaDaSemana,
  diaMes,
  horaNaClinica,
  inicioDaSemana,
  instanteNaClinica,
  minutosNoDia,
  NOMES_DIA_CURTO,
  somarDias,
  textoSemana,
} from "@/lib/tempo";

const DURACAO_PADRAO = 50;

/** Celular (até 960px) abre no dia; o computador, na semana. */
function modoInicial(): "semana" | "dia" {
  return typeof window !== "undefined" && window.matchMedia?.("(max-width: 960px)").matches
    ? "dia"
    : "semana";
}

/**
 * Agenda (protótipo agenda.html): semana por profissional ou por sala, dia no celular,
 * novo agendamento (avulso ou série), presença, falta, cancelamento e remarcação.
 * O profissional abre na própria agenda e só altera a própria (docs/07_api.md, 7.11).
 */
export function TelaAgenda() {
  const { cliente, sessao } = useSessao();
  const perfil = sessao.estado === "autenticado" ? sessao.perfil : null;
  const proprio = meuProfissionalId(sessao);
  const gere = gereAgendaDaClinica(perfil);
  const [agora] = useState(() => new Date());
  const hoje = hojeIso();
  const [semana, setSemana] = useState(() => inicioDaSemana(hoje));
  const [visao, setVisao] = useState<Visao>("profissional");
  const [filtro, setFiltro] = useState(proprio ?? "");
  const [modo, setModo] = useState<"semana" | "dia">(modoInicial);
  const [dia, setDia] = useState(hoje);
  const [novo, setNovo] = useState(false);
  const [aberto, setAberto] = useState<Agendamento | null>(null);
  const [aviso, setAviso] = useState<string>();
  const [serie, setSerie] = useState<SerieAgendamentoCriada>();

  const profissionais = useProfissionaisAtivos();
  const salas = useSalas();
  const clinica = useRecurso<Clinica>(
    useCallback((signal: AbortSignal) => cliente.get("/clinica", { signal }), [cliente]),
  );
  const agendamentos = useRecurso<readonly Agendamento[]>(
    useCallback(
      async (signal: AbortSignal) =>
        (
          await cliente.get("/agendamentos", {
            consulta: {
              de: instanteNaClinica(semana, "00:00"),
              ate: instanteNaClinica(somarDias(semana, 7), "00:00"),
              profissional_id: visao === "profissional" && filtro ? filtro : undefined,
              sala_id: visao === "sala" && filtro ? filtro : undefined,
            },
            signal,
          })
        ).dados,
      [cliente, semana, visao, filtro],
    ),
  );
  const lista = agendamentos.dados ?? [];

  // Segunda a sexta, mais sábado e domingo quando houver atendimento.
  const semanaToda = Array.from({ length: 7 }, (_, i) => somarDias(semana, i));
  const comAtendimento = new Set(lista.map((a) => dataNaClinica(a.inicio)));
  const dias = semanaToda.filter((d, i) => i < 5 || comAtendimento.has(d));
  const diaVisivel = semanaToda.includes(dia) ? dia : semana;

  function irParaSemana(nova: string) {
    setSemana(nova);
    setDia(nova === inicioDaSemana(hoje) ? hoje : nova);
  }

  function aoAgendar(resultado: ResultadoAgendamento) {
    setNovo(false);
    if (resultado.tipo === "avulso") {
      const a = resultado.agendamento;
      setSerie(undefined);
      setAviso(
        `Sessão de ${a.crianca.nome} agendada para ${formatarData(dataNaClinica(a.inicio))}, às ${horaNaClinica(a.inicio)}.`,
      );
      irParaSemana(inicioDaSemana(dataNaClinica(a.inicio)));
    } else {
      setAviso(undefined);
      setSerie(resultado.serie);
    }
    agendamentos.recarregar();
  }

  const duracaoPadrao = clinica.dados?.configuracoes?.duracao_sessao_padrao_min ?? DURACAO_PADRAO;
  const opcoesFiltro =
    visao === "profissional"
      ? (profissionais.dados ?? []).map((p) => ({ id: p.id, nome: rotuloProfissional(p) }))
      : (salas.dados ?? []).map((s) => ({
          id: s.id,
          nome: s.ativa ? s.nome : `${s.nome} (inativa)`,
        }));
  const nomeFiltro = opcoesFiltro.find((o) => o.id === filtro)?.nome;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1>{perfil === "profissional" ? "Minha agenda" : "Agenda da clínica"}</h1>
          <p className="mt-1 text-texto-suave">
            {textoSemana(semana, somarDias(semana, dias.length - 1))}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Botao
            variante="secundario"
            tamanho="pequeno"
            onClick={() => irParaSemana(somarDias(semana, -7))}
          >
            Semana anterior
          </Botao>
          <Botao
            variante="secundario"
            tamanho="pequeno"
            onClick={() => irParaSemana(inicioDaSemana(hoje))}
            disabled={semana === inicioDaSemana(hoje)}
          >
            Esta semana
          </Botao>
          <Botao
            variante="secundario"
            tamanho="pequeno"
            onClick={() => irParaSemana(somarDias(semana, 7))}
          >
            Próxima semana
          </Botao>
          {gere || proprio ? (
            <Botao onClick={() => setNovo(true)}>
              <Icone nome="mais" />
              Novo agendamento
            </Botao>
          ) : null}
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
        <Segmentado
          rotulo="Ver por"
          opcoes={[
            ["profissional", "Profissional"],
            ["sala", "Sala"],
          ]}
          valor={visao}
          aoMudar={(v) => {
            setVisao(v);
            setFiltro(v === "profissional" ? (proprio ?? "") : "");
          }}
        />
        <div className="min-w-[16rem]">
          <Selecao
            rotulo={visao === "profissional" ? "Profissional" : "Sala"}
            value={filtro}
            onChange={(e) => setFiltro(e.target.value)}
          >
            <option value="">
              {visao === "profissional" ? "Todos os profissionais" : "Todas as salas"}
            </option>
            {opcoesFiltro.map((o) => (
              <option key={o.id} value={o.id}>
                {o.nome}
              </option>
            ))}
          </Selecao>
        </div>
        <Segmentado
          rotulo="Mostrar"
          opcoes={[
            ["semana", "Semana"],
            ["dia", "Dia"],
          ]}
          valor={modo}
          aoMudar={setModo}
        />
        <ul aria-label="Legenda" className="m-0 ml-auto flex list-none flex-wrap gap-2 p-0">
          {Object.values(STATUS_AGENDAMENTO).map((s) => (
            <li key={s.rotulo} className="flex items-center gap-1 text-mini font-semibold">
              <Icone nome={s.icone} />
              {s.rotulo}
            </li>
          ))}
        </ul>
      </div>

      {perfil === "profissional" && !proprio ? (
        <Aviso variante="atencao">
          <p>
            Seu acesso não está ligado a um cadastro de profissional. Peça à gestão da clínica para
            conferir o convite.
          </p>
        </Aviso>
      ) : null}
      {aviso ? (
        <Aviso variante="ok" role="status">
          <p>{aviso}</p>
        </Aviso>
      ) : null}
      {serie ? <ResultadoSerie serie={serie} aoFechar={() => setSerie(undefined)} /> : null}
      {agendamentos.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{agendamentos.erro}</p>
        </Aviso>
      ) : null}

      <p role="status" className="sr-only">
        {agendamentos.carregando
          ? "Carregando a agenda…"
          : `${lista.length === 1 ? "1 agendamento" : `${lista.length} agendamentos`} na semana${nomeFiltro ? ` (${nomeFiltro})` : ""}.`}
      </p>

      {modo === "semana" ? (
        <section aria-labelledby="titulo-semana">
          <h2 id="titulo-semana" className="sr-only">
            Semana
          </h2>
          <GradeSemana
            dias={dias}
            agendamentos={lista}
            visao={visao}
            hoje={hoje}
            agoraMinutos={minutosNoDia(agora)}
            aoAbrir={setAberto}
          />
        </section>
      ) : (
        <section aria-label="Dia" className="grid gap-4">
          <div role="group" aria-label="Dia da semana" className="flex flex-wrap gap-2">
            {semanaToda.map((d) => (
              <Botao
                key={d}
                tamanho="pequeno"
                variante={d === diaVisivel ? "primario" : "secundario"}
                aria-pressed={d === diaVisivel}
                onClick={() => setDia(d)}
              >
                {NOMES_DIA_CURTO[diaDaSemana(d)]} {diaMes(d)}
              </Botao>
            ))}
          </div>
          <h2 className="text-[1.125rem]">
            {dataPorExtenso(diaVisivel)}
            {diaVisivel === hoje ? " (hoje)" : ""}
          </h2>
          {(() => {
            const doDia = lista.filter((a) => dataNaClinica(a.inicio) === diaVisivel);
            return doDia.length > 0 ? (
              <ol className="m-0 grid list-none gap-2 p-0">
                {doDia.map((a) => (
                  <li key={a.id}>
                    <BotaoAgendamento agendamento={a} visao={visao} aoAbrir={setAberto} />
                  </li>
                ))}
              </ol>
            ) : agendamentos.carregando ? null : (
              <EstadoVazio icone="agenda">Nenhum agendamento neste dia.</EstadoVazio>
            );
          })()}
        </section>
      )}

      <Dialogo
        aberto={novo}
        titulo="Novo agendamento"
        aoFechar={() => setNovo(false)}
        className="max-w-[44rem]"
      >
        {novo ? (
          <FormularioAgendamento
            profissionais={profissionais.dados ?? []}
            salas={salas.dados ?? []}
            profissionalFixo={gere ? null : proprio}
            podeCriarSerie={gere}
            dataInicial={
              modo === "dia" ? diaVisivel : semana === inicioDaSemana(hoje) ? hoje : semana
            }
            duracaoPadrao={duracaoPadrao}
            conhecidos={lista}
            aoConcluir={aoAgendar}
            aoCancelar={() => setNovo(false)}
          />
        ) : null}
      </Dialogo>

      <Dialogo
        aberto={aberto !== null}
        titulo={aberto ? `Sessão de ${aberto.crianca.nome}` : "Sessão"}
        aoFechar={() => setAberto(null)}
        className="max-w-[40rem]"
      >
        {aberto ? (
          <DetalheAgendamento
            key={aberto.id}
            agendamento={aberto}
            podeAlterar={podeAlterar(perfil, aberto, proprio)}
            podeEncerrarSerie={gere}
            podeTrocarProfissional={gere}
            profissionais={profissionais.dados ?? []}
            salas={salas.dados ?? []}
            conhecidos={lista}
            agora={agora}
            aoMudar={(atualizado, mensagem) => {
              setAberto(null);
              setSerie(undefined);
              setAviso(mensagem);
              if (atualizado) irParaSemana(inicioDaSemana(dataNaClinica(atualizado.inicio)));
              agendamentos.recarregar();
            }}
            aoFechar={() => setAberto(null)}
          />
        ) : null}
      </Dialogo>
    </div>
  );
}

/** Botões de escolha única (protótipo: `.segmentado`), com `aria-pressed`. */
function Segmentado<V extends string>({
  rotulo,
  opcoes,
  valor,
  aoMudar,
}: {
  rotulo: string;
  opcoes: readonly (readonly [V, string])[];
  valor: V;
  aoMudar: (valor: V) => void;
}) {
  const id = useId();
  return (
    <div className="grid gap-[0.4rem]">
      <span className="font-semibold" id={id}>
        {rotulo}
      </span>
      <div
        role="group"
        aria-labelledby={id}
        className="inline-flex rounded-controle border border-borda-forte bg-superficie p-[3px]"
      >
        {opcoes.map(([v, texto]) => (
          <button
            key={v}
            type="button"
            aria-pressed={valor === v}
            onClick={() => aoMudar(v)}
            className={cn(
              "min-h-10 cursor-pointer rounded-[7px] border-0 bg-transparent px-4 font-semibold text-texto-suave",
              "aria-pressed:bg-acento aria-pressed:text-sobre-acento",
            )}
          >
            {texto}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Resultado da série: quantas sessões foram criadas e quais horários ficaram de fora. */
function ResultadoSerie({
  serie,
  aoFechar,
}: {
  serie: SerieAgendamentoCriada;
  aoFechar: () => void;
}) {
  const criadas =
    serie.ocorrencias_criadas === 1
      ? "1 sessão criada"
      : `${serie.ocorrencias_criadas} sessões criadas`;
  return (
    <Aviso
      variante={serie.conflitos.length > 0 ? "atencao" : "ok"}
      role="status"
      titulo={`Série agendada: ${criadas}${serie.gerada_ate ? ` até ${formatarData(serie.gerada_ate)}` : ""}.`}
    >
      {serie.conflitos.length > 0 ? (
        <>
          <p>
            {serie.conflitos.length === 1
              ? "1 horário ficou de fora porque já estava ocupado:"
              : `${serie.conflitos.length} horários ficaram de fora porque já estavam ocupados:`}
          </p>
          <ul className="mt-1 list-disc pl-5">
            {serie.conflitos.map((c) => (
              <li key={`${c.inicio}-${c.motivo}`}>
                {formatarData(dataNaClinica(c.inicio))}, {horaNaClinica(c.inicio)}:{" "}
                {MOTIVO_CONFLITO[c.motivo]}
              </li>
            ))}
          </ul>
          <p className="mt-1">
            Agende esses horários como sessões avulsas, em outro horário ou sala.
          </p>
        </>
      ) : null}
      <Botao variante="texto" tamanho="pequeno" className="mt-1 px-0" onClick={aoFechar}>
        Fechar aviso
      </Botao>
    </Aviso>
  );
}
