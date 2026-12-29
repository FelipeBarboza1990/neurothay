"use client";

import { useCallback, useState, type FormEvent } from "react";

import { ObservacoesProfissionais } from "@/components/evolucao/observacoes-profissionais";
import { GraficoBarras, GraficoLinha } from "@/components/painel/graficos";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { useAreas } from "@/lib/api/catalogos";
import type { Evolucao } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, hojeIso } from "@/lib/formatos";
import {
  descricaoMedida,
  formatarNumero,
  limitesMedida,
  STATUS_OBJETIVO,
  textoValor,
  textoVariacao,
} from "@/lib/plano";
import { somarDias } from "@/lib/tempo";
import { cn } from "@/lib/utils";

type Periodo = { de: string; ate: string };
type ObjetivoEvolucao = Evolucao["objetivos"][number];
type HabilidadeEvolucao = Evolucao["habilidades"][number];

/** Valida um período `de`–`ate` (datas do formulário). */
function erroPeriodo(p: Periodo): string | undefined {
  if (!p.de || !p.ate) return "Informe as duas datas do período.";
  return p.de > p.ate ? "A data inicial precisa ser anterior à final." : undefined;
}

const textoPeriodo = (p: Periodo) => `${formatarData(p.de)} a ${formatarData(p.ate)}`;

/**
 * Aba "Evolução" (protótipo crianca.html): gráfico por objetivo com a linha da meta, visão por
 * habilidade, frequência, objetivos alcançados e em andamento, filtro por área, comparação entre
 * dois períodos e observações dos profissionais. Tudo vem calculado pela API; nada é inferido.
 */
export function AbaEvolucao({ criancaId }: { criancaId: string }) {
  const { cliente } = useSessao();
  const areas = useAreas();
  const hoje = hojeIso();
  const [periodo, setPeriodo] = useState<Periodo>({ de: somarDias(hoje, -182), ate: hoje });
  const [area, setArea] = useState("");
  const [visao, setVisao] = useState<"objetivo" | "habilidade">("objetivo");
  const [erroFiltro, setErroFiltro] = useState<string>();

  const evolucao = useRecurso<Evolucao>(
    useCallback(
      (signal: AbortSignal) =>
        cliente.get("/criancas/{id}/evolucao", {
          caminho: { id: criancaId },
          consulta: { de: periodo.de, ate: periodo.ate, ...(area ? { area_id: area } : {}) },
          signal,
        }),
      [cliente, criancaId, periodo, area],
    ),
  );

  function aplicar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const novo = { de: String(dados.get("de") ?? ""), ate: String(dados.get("ate") ?? "") };
    const erro = erroPeriodo(novo);
    setErroFiltro(erro);
    if (!erro) setPeriodo(novo);
  }

  const e = evolucao.dados;
  const alcancados = (e?.objetivos ?? []).filter((o) => o.status === "alcancado");
  const contagem: Partial<Record<keyof typeof STATUS_OBJETIVO, number>> =
    e?.contagem_objetivos ?? {};
  const grupos = new Map<string, ObjetivoEvolucao[]>();
  for (const o of e?.objetivos ?? []) {
    const chave = o.area ?? "Sem área";
    grupos.set(chave, [...(grupos.get(chave) ?? []), o]);
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <form
        noValidate
        onSubmit={aplicar}
        aria-label="Período e área da evolução"
        className="flex flex-wrap items-end gap-4"
      >
        <div className="min-w-[12rem]">
          <Selecao rotulo="Área" value={area} onChange={(ev) => setArea(ev.target.value)}>
            <option value="">Todas as áreas</option>
            {(areas.dados ?? []).map((a) => (
              <option key={a.id} value={a.id}>
                {a.nome}
              </option>
            ))}
          </Selecao>
        </div>
        <Campo name="de" type="date" rotulo="De" defaultValue={periodo.de} erro={erroFiltro} />
        <Campo name="ate" type="date" rotulo="Até" max={hoje} defaultValue={periodo.ate} />
        <Botao type="submit" variante="secundario">
          Aplicar período
        </Botao>
      </form>
      <p className="-mt-3 text-texto-suave">
        {textoPeriodo(periodo)} · uma medida por sessão finalizada; sessões invalidadas não entram.
      </p>

      {evolucao.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{evolucao.erro}</p>
        </Aviso>
      ) : null}
      {evolucao.carregando && !e ? (
        <p role="status" className="text-texto-suave">
          Carregando a evolução…
        </p>
      ) : null}

      {e ? (
        <>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-6 desktop:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Cartao asChild>
              <section aria-labelledby="titulo-frequencia">
                <TituloCartao id="titulo-frequencia" className="mb-1">
                  Frequência
                </TituloCartao>
                <p className="mb-4 text-pequeno text-texto-suave">
                  {e.frequencia.taxa_presenca !== undefined && e.frequencia.taxa_presenca !== null
                    ? `${formatarNumero(e.frequencia.taxa_presenca)}% de presença no período (${e.frequencia.realizadas} de ${e.frequencia.realizadas + e.frequencia.faltas} sessões com presença registrada)`
                    : "Sem presença registrada no período."}
                </p>
                <GraficoBarras
                  descricao={`Sessões de ${textoPeriodo(e.periodo)}: ${e.frequencia.previstas} previstas, ${e.frequencia.realizadas} realizadas, ${e.frequencia.faltas} faltas e ${e.frequencia.canceladas} canceladas.`}
                  rotulos={["Previstas", "Realizadas", "Faltas", "Canceladas"]}
                  rotuloEixo="Sessões"
                  series={[
                    {
                      nome: "Sessões",
                      cor: "#2b6776",
                      valores: [
                        e.frequencia.previstas,
                        e.frequencia.realizadas,
                        e.frequencia.faltas,
                        e.frequencia.canceladas,
                      ],
                    },
                  ]}
                />
              </section>
            </Cartao>
            <Cartao asChild>
              <section aria-labelledby="titulo-situacao">
                <TituloCartao id="titulo-situacao">Objetivos</TituloCartao>
                <dl className="m-0 grid grid-cols-2 gap-3">
                  {(
                    [
                      ["alcancado", "alcançados", "text-ok"],
                      ["em_andamento", "em andamento", "text-acento-forte"],
                      ["reavaliar", "a reavaliar", "text-atencao"],
                      ["suspenso", "suspensos", "text-texto-suave"],
                    ] as const
                  ).map(([chave, rotulo, cor]) => (
                    <div key={chave} className="grid">
                      <dt className="order-2 text-pequeno">{rotulo}</dt>
                      <dd className={cn("order-1 m-0 text-[1.75rem] font-forte", cor)}>
                        {contagem[chave] ?? 0}
                      </dd>
                    </div>
                  ))}
                </dl>
                <h3 className="mt-5 mb-2 text-[1rem]">Alcançados</h3>
                {alcancados.length === 0 ? (
                  <p className="text-pequeno text-texto-suave">
                    Nenhum objetivo alcançado nesta seleção.
                  </p>
                ) : (
                  <ul className="m-0 grid list-none gap-2 p-0">
                    {alcancados.map((o) => (
                      <li
                        key={o.objetivo_base_id}
                        className="flex items-start justify-between gap-2"
                      >
                        <span>{o.descricao}</span>
                        <Selo variante="ok" icone="check">
                          Alcançado
                        </Selo>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </Cartao>
          </div>

          <section aria-labelledby="titulo-por" className="grid gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="titulo-por" className="m-0 text-[1.25rem]">
                {visao === "objetivo" ? "Evolução por objetivo" : "Evolução por habilidade"}
              </h2>
              <div role="group" aria-label="Ver evolução por" className="flex gap-2">
                <Botao
                  tamanho="pequeno"
                  variante={visao === "objetivo" ? "primario" : "secundario"}
                  aria-pressed={visao === "objetivo"}
                  onClick={() => setVisao("objetivo")}
                >
                  Por objetivo
                </Botao>
                <Botao
                  tamanho="pequeno"
                  variante={visao === "habilidade" ? "primario" : "secundario"}
                  aria-pressed={visao === "habilidade"}
                  onClick={() => setVisao("habilidade")}
                >
                  Por habilidade
                </Botao>
              </div>
            </div>
            {visao === "objetivo" ? (
              e.objetivos.length === 0 ? (
                <EstadoVazio icone="grafico">
                  Nenhum objetivo com medidas nesta seleção.
                </EstadoVazio>
              ) : (
                [...grupos.entries()].map(([nome, lista]) => (
                  <section key={nome} aria-label={nome} className="grid gap-3">
                    <h3 className="m-0 text-[1.125rem]">{nome}</h3>
                    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 desktop:grid-cols-2">
                      {lista.map((o) => (
                        <GraficoObjetivo
                          key={o.objetivo_base_id}
                          objetivo={o}
                          periodo={e.periodo}
                        />
                      ))}
                    </div>
                  </section>
                ))
              )
            ) : e.habilidades.length === 0 ? (
              <EstadoVazio icone="grafico">
                Nenhuma habilidade ligada a objetivos com medidas nesta seleção.
              </EstadoVazio>
            ) : (
              <div className="grid grid-cols-[minmax(0,1fr)] gap-4 desktop:grid-cols-2">
                {e.habilidades.map((h) => (
                  <GraficoHabilidade key={h.habilidade_id} habilidade={h} periodo={e.periodo} />
                ))}
              </div>
            )}
          </section>
        </>
      ) : null}

      <CompararPeriodos criancaId={criancaId} area={area} />
      <ObservacoesProfissionais criancaId={criancaId} />
    </div>
  );
}

export function GraficoObjetivo({
  objetivo: o,
  periodo,
}: {
  objetivo: ObjetivoEvolucao;
  periodo: Periodo;
}) {
  const valores = o.serie.map((p) => p.valor);
  const [min, max] = limitesMedida(o, valores);
  const meta = o.meta_valor ?? undefined;
  const status = STATUS_OBJETIVO[o.status];
  const formatar = (v: number) => textoValor(o.tipo_medida, v);
  const descricao = `${o.descricao}. ${descricaoMedida(o)}. ${
    o.serie.length === 0
      ? "Sem medidas no período."
      : `${o.serie.length} ${o.serie.length === 1 ? "medida" : "medidas"} de ${textoPeriodo(periodo)}: ${[
          ...o.serie,
        ]
          .sort((a, b) => a.data.localeCompare(b.data))
          .map((p) => `${formatarData(p.data)}, ${formatar(p.valor)}`)
          .join("; ")}.`
  }${meta !== undefined ? ` Meta: ${formatar(meta)}.` : ""}`;
  return (
    <Cartao asChild>
      <article className="grid gap-3">
        <header className="flex flex-wrap items-start justify-between gap-2">
          <h4 className="m-0 text-[1.0625rem]">{o.descricao}</h4>
          <Selo variante={status.variante} icone={status.icone}>
            {status.rotulo}
          </Selo>
        </header>
        <p className="text-pequeno text-texto-suave">
          {descricaoMedida(o)}
          {o.media_periodo !== undefined && o.media_periodo !== null ? (
            <>
              {" "}
              · média no período:{" "}
              <span className="font-forte text-texto">{formatar(o.media_periodo)}</span>
            </>
          ) : null}
        </p>
        {o.serie.length === 0 ? (
          <EstadoVazio icone="grafico">Sem medidas registradas no período.</EstadoVazio>
        ) : (
          <GraficoLinha
            descricao={descricao}
            pontos={o.serie}
            de={periodo.de}
            ate={periodo.ate}
            min={min}
            max={max}
            meta={
              meta !== undefined ? { valor: meta, rotulo: `Meta: ${formatar(meta)}` } : undefined
            }
            formatar={formatar}
            rotuloValor="Medida"
          />
        )}
      </article>
    </Cartao>
  );
}

function GraficoHabilidade({
  habilidade: h,
  periodo,
}: {
  habilidade: HabilidadeEvolucao;
  periodo: Periodo;
}) {
  const formatar = (v: number) => `${formatarNumero(v)} de 100`;
  const descricao = `${h.nome}. Média normalizada (0 a 100) dos objetivos ligados à habilidade. ${
    h.serie.length === 0
      ? "Sem medidas no período."
      : `${h.serie.length} ${h.serie.length === 1 ? "registro" : "registros"} de ${textoPeriodo(periodo)}: ${[
          ...h.serie,
        ]
          .sort((a, b) => a.data.localeCompare(b.data))
          .map((p) => `${formatarData(p.data)}, ${formatar(p.valor)}`)
          .join("; ")}.`
  }`;
  return (
    <Cartao asChild>
      <article className="grid gap-3">
        <h4 className="m-0 text-[1.0625rem]">{h.nome}</h4>
        <p className="text-pequeno text-texto-suave">
          Média normalizada (0 a 100) dos objetivos ligados
          {h.media_periodo !== undefined && h.media_periodo !== null ? (
            <>
              {" "}
              · média no período:{" "}
              <span className="font-forte text-texto">{formatar(h.media_periodo)}</span>
            </>
          ) : null}
        </p>
        {h.serie.length === 0 ? (
          <EstadoVazio icone="grafico">Sem medidas registradas no período.</EstadoVazio>
        ) : (
          <GraficoLinha
            descricao={descricao}
            pontos={h.serie}
            de={periodo.de}
            ate={periodo.ate}
            min={0}
            max={100}
            formatar={formatar}
            rotuloValor="Média normalizada"
          />
        )}
      </article>
    </Cartao>
  );
}

/** Comparação entre dois períodos: médias de cada um e a variação, calculadas pela API. */
function CompararPeriodos({ criancaId, area }: { criancaId: string; area: string }) {
  const { cliente } = useSessao();
  const hoje = hojeIso();
  const [periodos, setPeriodos] = useState<{ a: Periodo; b: Periodo } | null>(null);
  const [erros, setErros] = useState<{ a?: string | undefined; b?: string | undefined }>({});
  const buscar = useCallback(
    (signal: AbortSignal) =>
      periodos
        ? cliente.get("/criancas/{id}/evolucao", {
            caminho: { id: criancaId },
            consulta: {
              de: periodos.b.de,
              ate: periodos.b.ate,
              comparar_de: periodos.a.de,
              comparar_ate: periodos.a.ate,
              ...(area ? { area_id: area } : {}),
            },
            signal,
          })
        : Promise.reject(new Error("sem período")),
    [cliente, criancaId, periodos, area],
  );
  const comparacao = useRecurso<Evolucao>(periodos ? buscar : null);

  function comparar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const ler = (prefixo: string) => ({
      de: String(dados.get(`${prefixo}_de`) ?? ""),
      ate: String(dados.get(`${prefixo}_ate`) ?? ""),
    });
    const a = ler("a");
    const b = ler("b");
    const novos = { a: erroPeriodo(a), b: erroPeriodo(b) };
    setErros(novos);
    if (!novos.a && !novos.b) setPeriodos({ a, b });
  }

  const c = comparacao.dados;
  const periodoA = periodos?.a;
  const periodoB = periodos?.b;

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-comparar" className="grid gap-4">
        <TituloCartao id="titulo-comparar" className="mb-0">
          Comparar dois períodos
        </TituloCartao>
        <form
          noValidate
          onSubmit={comparar}
          aria-label="Períodos para comparar"
          className="grid gap-4"
        >
          <div className="grid gap-4 desktop:grid-cols-2">
            <fieldset className="m-0 grid gap-3 rounded-controle border border-borda p-4">
              <legend className="px-1 font-semibold">Período A</legend>
              <div className="grid grid-cols-2 gap-3">
                <Campo
                  name="a_de"
                  type="date"
                  rotulo="De"
                  defaultValue={somarDias(hoje, -182)}
                  erro={erros.a}
                />
                <Campo name="a_ate" type="date" rotulo="Até" defaultValue={somarDias(hoje, -92)} />
              </div>
            </fieldset>
            <fieldset className="m-0 grid gap-3 rounded-controle border border-borda p-4">
              <legend className="px-1 font-semibold">Período B</legend>
              <div className="grid grid-cols-2 gap-3">
                <Campo
                  name="b_de"
                  type="date"
                  rotulo="De"
                  defaultValue={somarDias(hoje, -91)}
                  erro={erros.b}
                />
                <Campo name="b_ate" type="date" rotulo="Até" defaultValue={hoje} />
              </div>
            </fieldset>
          </div>
          <Botao type="submit" className="w-fit">
            Comparar
          </Botao>
        </form>
        {comparacao.erro ? (
          <Aviso variante="atencao" role="alert">
            <p>{comparacao.erro}</p>
          </Aviso>
        ) : null}
        {periodos && comparacao.carregando ? (
          <p role="status" className="text-texto-suave">
            Comparando os períodos…
          </p>
        ) : null}
        {c && periodoA && periodoB && !comparacao.carregando ? (
          c.objetivos.length === 0 && c.habilidades.length === 0 ? (
            <EstadoVazio icone="grafico">Nenhum objetivo com medidas nesta seleção.</EstadoVazio>
          ) : (
            <>
              <Tabela
                rotulo={`Média das medidas por objetivo: período A (${textoPeriodo(periodoA)}) e período B (${textoPeriodo(periodoB)})`}
                className="min-w-[44rem]"
              >
                <thead>
                  <tr>
                    <Th>Objetivo ou habilidade</Th>
                    <Th>Medida</Th>
                    <Th className="text-right">
                      Período A<span className="block font-normal">{textoPeriodo(periodoA)}</span>
                    </Th>
                    <Th className="text-right">
                      Período B<span className="block font-normal">{textoPeriodo(periodoB)}</span>
                    </Th>
                    <Th className="text-right">Variação</Th>
                    <Th>
                      <span className="sr-only">Visual</span>
                    </Th>
                  </tr>
                </thead>
                <tbody>
                  {c.objetivos.map((o) => {
                    const [min, max] = limitesMedida(o, [
                      o.media_periodo ?? 0,
                      o.media_comparacao ?? 0,
                    ]);
                    return (
                      <LinhaComparacao
                        key={o.objetivo_base_id}
                        nome={o.descricao}
                        medida={descricaoMedida(o)}
                        a={o.media_comparacao ?? null}
                        b={o.media_periodo ?? null}
                        delta={o.delta ?? null}
                        formatar={(v) => textoValor(o.tipo_medida, v)}
                        variacao={(d) => textoVariacao(o.tipo_medida, d)}
                        min={min}
                        max={max}
                      />
                    );
                  })}
                  {c.habilidades.map((h) => (
                    <LinhaComparacao
                      key={h.habilidade_id}
                      nome={`Habilidade: ${h.nome}`}
                      medida="média normalizada (0 a 100)"
                      a={h.media_comparacao ?? null}
                      b={h.media_periodo ?? null}
                      delta={h.delta ?? null}
                      formatar={formatarNumero}
                      variacao={(d) => textoVariacao("normalizado", d)}
                      min={0}
                      max={100}
                    />
                  ))}
                </tbody>
              </Tabela>
              <p className="text-pequeno text-texto-suave">
                Variação = média do período B menos a do período A. p.p. = pontos percentuais. “—”:
                sem medidas em um dos períodos.
              </p>
            </>
          )
        ) : null}
      </section>
    </Cartao>
  );
}

function LinhaComparacao({
  nome,
  medida,
  a,
  b,
  delta,
  formatar,
  variacao,
  min,
  max,
}: {
  nome: string;
  medida: string;
  a: number | null;
  b: number | null;
  delta: number | null;
  formatar: (valor: number) => string;
  variacao: (delta: number) => string;
  min: number;
  max: number;
}) {
  const largura = (v: number | null) =>
    v === null ? 0 : Math.max(2, Math.min(100, ((v - min) / Math.max(1e-9, max - min)) * 100));
  return (
    <tr>
      <Td>{nome}</Td>
      <Td className="text-texto-suave">{medida}</Td>
      <Td className="text-right tabular-nums">{a === null ? "—" : formatar(a)}</Td>
      <Td className="text-right tabular-nums">{b === null ? "—" : formatar(b)}</Td>
      <Td
        className={cn(
          "text-right font-forte whitespace-nowrap tabular-nums",
          delta !== null && delta > 0 && "text-ok",
          delta !== null && delta < 0 && "text-erro",
        )}
      >
        {delta === null ? "—" : variacao(delta)}
      </Td>
      <Td className="w-32">
        <span aria-hidden="true" className="grid gap-1">
          <span className="block h-2 rounded-full bg-neutro-suave">
            <span
              className="block h-full rounded-full bg-borda-forte"
              style={{ width: `${largura(a)}%` }}
            />
          </span>
          <span className="block h-2 rounded-full bg-neutro-suave">
            <span
              className="block h-full rounded-full bg-acento"
              style={{ width: `${largura(b)}%` }}
            />
          </span>
        </span>
      </Td>
    </tr>
  );
}
