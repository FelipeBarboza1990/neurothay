"use client";

import Link from "next/link";
import { useCallback, useRef, useState, type FormEvent } from "react";

import {
  lerMedidas,
  ObjetivosSessao,
  type EstadoMedidas,
  type ObjetivoSessao,
} from "@/components/sessoes/objetivos-sessao";
import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone } from "@/components/ui/icone";
import { Selo } from "@/components/ui/selo";
import { meuProfissionalId, STATUS_AGENDAMENTO } from "@/lib/agenda";
import { useAreas } from "@/lib/api/catalogos";
import { ErroApi, mensagemDeErro } from "@/lib/api/erros";
import type { Agendamento, MeuDia, Plano, Sessao } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { aceitaMedida, planoCom } from "@/lib/plano";
import { dataNaClinica, dataPorExtenso, horaNaClinica, somarDias } from "@/lib/tempo";
import { hojeIso } from "@/lib/formatos";
import { cn } from "@/lib/utils";

type Presenca = "presente" | "falta_justificada" | "falta";

const OPCOES_PRESENCA: readonly { valor: Presenca; rotulo: string }[] = [
  { valor: "presente", rotulo: "Presente" },
  { valor: "falta_justificada", rotulo: "Falta justificada" },
  { valor: "falta", rotulo: "Falta sem justificativa" },
];

/** "Hoje, 09:00", "Ontem, 16:00" ou "05/03, 10:00". */
function quando(instante: string): string {
  const hoje = hojeIso();
  const dia = dataNaClinica(instante);
  const prefixo =
    dia === hoje
      ? "Hoje"
      : dia === somarDias(hoje, -1)
        ? "Ontem"
        : `${dia.slice(8, 10)}/${dia.slice(5, 7)}`;
  return `${prefixo}, ${horaNaClinica(instante)}`;
}

/**
 * Registrar sessão (protótipo registrar-sessao.html): escolhe o atendimento (ou vem pelo link),
 * presença ou falta, objetivos com a medida de cada um, atividades e observação. Feito para levar
 * cerca de 2 minutos.
 */
export function TelaRegistrarSessao({ agendamentoId }: { agendamentoId?: string | undefined }) {
  const [escolhido, setEscolhido] = useState(agendamentoId);
  return (
    <div className="grid max-w-[55rem] grid-cols-[minmax(0,1fr)] gap-6">
      <nav aria-label="Você está em" className="text-[0.9375rem] text-texto-suave">
        <ol className="m-0 flex list-none flex-wrap gap-2 p-0">
          <li>
            <Link href="/meu-dia">Meu dia</Link>
          </li>
          <li aria-current="page" className="before:mr-2 before:content-['/']">
            Registrar sessão
          </li>
        </ol>
      </nav>
      {escolhido ? (
        <RegistroDoAgendamento
          key={escolhido}
          id={escolhido}
          aoTrocar={agendamentoId ? undefined : () => setEscolhido(undefined)}
        />
      ) : (
        <EscolherAtendimento aoEscolher={setEscolhido} />
      )}
    </div>
  );
}

function EscolherAtendimento({ aoEscolher }: { aoEscolher: (id: string) => void }) {
  const { cliente } = useSessao();
  const painel = useRecurso<MeuDia>(
    useCallback((signal: AbortSignal) => cliente.get("/painel/meu-dia", { signal }), [cliente]),
  );
  const [agora] = useState(() => Date.now());
  const pendentes = painel.dados?.sessoes_pendentes ?? [];
  const idsPendentes = new Set(pendentes.map((a) => a.id));
  const hoje = (painel.dados?.atendimentos_hoje ?? []).filter(
    (a) =>
      !idsPendentes.has(a.id) &&
      !a.tem_sessao &&
      (a.status === "agendado" || a.status === "realizado"),
  );

  const item = (a: Agendamento) => {
    const futuro = new Date(a.inicio).getTime() > agora;
    const status = STATUS_AGENDAMENTO[a.status];
    return (
      <li
        key={a.id}
        className="flex flex-wrap items-center justify-between gap-3 border-b border-borda py-3 last:border-b-0"
      >
        <span>
          <span className="font-semibold">{a.crianca.nome}</span>
          <span className="block text-pequeno text-texto-suave">
            {quando(a.inicio)} · {a.sala?.nome ?? "Sem sala"}
          </span>
        </span>
        <span className="flex flex-wrap items-center gap-2">
          <Selo variante={status.variante} icone={status.icone}>
            {a.tem_sessao ? "Rascunho salvo" : status.rotulo}
          </Selo>
          {futuro ? (
            <span className="text-pequeno text-texto-suave">
              Disponível a partir das {horaNaClinica(a.inicio)}
            </span>
          ) : (
            <Botao tamanho="pequeno" onClick={() => aoEscolher(a.id)}>
              Registrar <span className="sr-only">sessão de {a.crianca.nome}</span>
            </Botao>
          )}
        </span>
      </li>
    );
  };

  return (
    <>
      <div>
        <h1>Registrar sessão</h1>
        <p className="mt-1 text-texto-suave">Escolha o atendimento que você quer registrar.</p>
      </div>
      {painel.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{painel.erro}</p>
        </Aviso>
      ) : null}
      {painel.carregando && !painel.dados ? (
        <p role="status" className="text-texto-suave">
          Carregando os seus atendimentos…
        </p>
      ) : null}
      {painel.dados ? (
        <>
          <Cartao asChild>
            <section aria-labelledby="titulo-escolher-pendentes">
              <TituloCartao id="titulo-escolher-pendentes">Registros pendentes</TituloCartao>
              {pendentes.length === 0 ? (
                <p className="text-texto-suave">Nenhum registro pendente.</p>
              ) : (
                <ul className="m-0 list-none p-0">{pendentes.map(item)}</ul>
              )}
            </section>
          </Cartao>
          <Cartao asChild>
            <section aria-labelledby="titulo-escolher-hoje">
              <TituloCartao id="titulo-escolher-hoje">Atendimentos de hoje</TituloCartao>
              {hoje.length === 0 ? (
                <EstadoVazio icone="agenda">
                  Nenhum outro atendimento para registrar hoje.
                </EstadoVazio>
              ) : (
                <ul className="m-0 list-none p-0">{hoje.map(item)}</ul>
              )}
            </section>
          </Cartao>
        </>
      ) : null}
    </>
  );
}

type DadosRegistro = {
  agendamento: Agendamento;
  plano: Plano | null;
  /** Sessão já existente deste atendimento (rascunho para continuar, ou já finalizada). */
  sessao: { dados: Sessao; versao: string | undefined } | null;
  sensorial: string[];
};

function RegistroDoAgendamento({ id, aoTrocar }: { id: string; aoTrocar?: () => void }) {
  const { cliente, sessao } = useSessao();
  const proprio = meuProfissionalId(sessao);
  const dados = useRecurso<DadosRegistro>(
    useCallback(
      async (signal: AbortSignal) => {
        const agendamento = await cliente.get("/agendamentos/{id}", { caminho: { id }, signal });
        const criancaId = agendamento.crianca.id;
        const [planos, existente, perfil] = await Promise.all([
          cliente.get("/criancas/{id}/planos", { caminho: { id: criancaId }, signal }),
          agendamento.tem_sessao
            ? cliente
                .get("/sessoes", {
                  consulta: {
                    crianca_id: criancaId,
                    ...(proprio ? { profissional_id: proprio } : {}),
                    limite: 100,
                  },
                  signal,
                })
                .then(({ dados: lista }) => lista.find((s) => s.agendamento_id === id) ?? null)
            : Promise.resolve(null),
          cliente
            .get("/criancas/{id}/perfil-clinico", { caminho: { id: criancaId }, signal })
            .catch(() => null),
        ]);
        const vigente = planoCom(planos.dados, "vigente");
        const plano = vigente
          ? await cliente.get("/planos/{id}", { caminho: { id: vigente.id }, signal })
          : null;
        const sessaoExistente =
          existente && existente.status === "rascunho"
            ? await cliente.comVersao("get", "/sessoes/{id}", {
                caminho: { id: existente.id },
                signal,
              })
            : existente
              ? { dados: existente, versao: undefined }
              : null;
        return {
          agendamento,
          plano,
          sessao: sessaoExistente,
          sensorial: (perfil?.sensibilidades ?? [])
            .filter((s) => s.destaque)
            .map((s) => s.descricao),
        };
      },
      [cliente, id, proprio],
    ),
  );

  if (dados.carregando && !dados.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando o atendimento…
      </p>
    );
  }
  if (!dados.dados) {
    return (
      <>
        <h1>Registrar sessão</h1>
        <Aviso variante="atencao" role="alert">
          <p>{dados.erro}</p>
        </Aviso>
        <Link href="/meu-dia" className="w-fit">
          Voltar para Meu dia
        </Link>
      </>
    );
  }
  return <FormularioRegistro dados={dados.dados} aoTrocar={aoTrocar} />;
}

type Resultado = { mensagem: string; criancaId: string };

function FormularioRegistro({
  dados: { agendamento: a, plano, sessao: existente, sensorial },
  aoTrocar,
}: {
  dados: DadosRegistro;
  aoTrocar: (() => void) | undefined;
}) {
  const { cliente, sessao } = useSessao();
  const proprio = meuProfissionalId(sessao);
  const areas = useAreas();
  const nomeArea = new Map((areas.dados ?? []).map((ar) => [ar.id, ar.nome]));
  const rascunho = existente?.dados.status === "rascunho" ? existente : null;
  const objetivos: ObjetivoSessao[] = (plano?.objetivos ?? []).filter(aceitaMedida).map((o) => ({
    id: o.id,
    descricao: o.descricao,
    config: o,
    detalhe: nomeArea.get(o.area_id),
  }));
  const [presenca, setPresenca] = useState<Presenca>("presente");
  const [justificativa, setJustificativa] = useState("");
  /* Rascunho: retoma as medidas salvas. Novo: já marca os objetivos sob responsabilidade de quem registra. */
  const [medidas, setMedidas] = useState<EstadoMedidas>(() =>
    rascunho
      ? Object.fromEntries(
          rascunho.dados.medidas.map((m) => [
            m.objetivo_id,
            { marcado: true, valor: String(m.valor) },
          ]),
        )
      : Object.fromEntries(
          (plano?.objetivos ?? [])
            .filter((o) => aceitaMedida(o) && proprio && o.profissional_responsavel_id === proprio)
            .map((o) => [o.id, { marcado: true, valor: "" }]),
        ),
  );
  const [atividades, setAtividades] = useState((rascunho?.dados.atividades ?? []).join("; "));
  const [observacoes, setObservacoes] = useState(rascunho?.dados.observacoes ?? "");
  const [erros, setErros] = useState<Record<string, string>>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);
  const [resultado, setResultado] = useState<Resultado>();
  /** Trava síncrona contra duplo clique (o estado só muda na próxima renderização). */
  const travado = useRef(false);
  /** Chave de idempotência por tentativa lógica: repetir o mesmo corpo reaproveita a chave. */
  const ultimaTentativa = useRef<{ corpo: string; chave: string } | null>(null);
  const formulario = useRef<HTMLFormElement>(null);

  const crianca = a.crianca;
  const podeFalta = a.status === "agendado";

  if (existente && existente.dados.status !== "rascunho") {
    return (
      <>
        <h1>Registrar sessão</h1>
        <Aviso variante="info" role="status">
          <p>
            A sessão de {crianca.nome} de {quando(a.inicio)} já foi registrada.{" "}
            <Link href={`/criancas/${crianca.id}?aba=sessoes`}>Ver as sessões</Link>
          </p>
        </Aviso>
      </>
    );
  }
  if (a.status === "falta" || a.status === "cancelado") {
    return (
      <>
        <h1>Registrar sessão</h1>
        <Aviso variante="info" role="status">
          <p>
            Este atendimento está como {STATUS_AGENDAMENTO[a.status].rotulo.toLowerCase()}: não há
            sessão para registrar.
          </p>
        </Aviso>
        <Link href="/meu-dia" className="w-fit">
          Voltar para Meu dia
        </Link>
      </>
    );
  }

  if (resultado) {
    return (
      <>
        <h1>Registrar sessão</h1>
        <Aviso variante="ok" role="status">
          <p>{resultado.mensagem}</p>
        </Aviso>
        <div className="flex flex-wrap gap-3">
          <Botao asChild>
            <Link href="/meu-dia">Voltar para Meu dia</Link>
          </Botao>
          <Botao asChild variante="secundario">
            <Link href={`/criancas/${resultado.criancaId}?aba=sessoes`}>
              Ver sessões de {crianca.nome}
            </Link>
          </Botao>
        </div>
      </>
    );
  }

  async function enviar(finalizar: boolean) {
    if (travado.current) return;
    setErroEnvio(undefined);
    if (presenca !== "presente") {
      if (presenca === "falta_justificada" && !justificativa.trim()) {
        setErros({ justificativa: "Informe a justificativa da falta." });
        requestAnimationFrame(() =>
          formulario.current?.querySelector<HTMLElement>("[aria-invalid='true']")?.focus(),
        );
        return;
      }
      setErros({});
      await executar(async () => {
        await cliente.post("/agendamentos/{id}/status", {
          caminho: { id: a.id },
          corpo: {
            status: "falta",
            falta_justificada: presenca === "falta_justificada",
            ...(presenca === "falta_justificada" ? { justificativa: justificativa.trim() } : {}),
          },
        });
        setResultado({
          mensagem: `Falta de ${crianca.nome} registrada.`,
          criancaId: crianca.id,
        });
      });
      return;
    }

    const lidas = lerMedidas(objetivos, medidas);
    const lista = atividades
      .split(/[;\n]/)
      .map((t) => t.trim())
      .filter(Boolean);
    const errosLocais: Record<string, string> = { ...lidas.erros };
    if (lista.some((t) => t.length > 200)) {
      errosLocais.atividades = "Cada atividade pode ter até 200 caracteres.";
    }
    setErros(errosLocais);
    if (Object.keys(errosLocais).length > 0) {
      requestAnimationFrame(() =>
        formulario.current
          ?.querySelector<HTMLElement>(
            "input[aria-invalid='true'], fieldset[aria-invalid='true'] input",
          )
          ?.focus(),
      );
      return;
    }
    const texto = observacoes.trim();
    await executar(async () => {
      if (rascunho) {
        await cliente.patch("/sessoes/{id}", {
          caminho: { id: rascunho.dados.id },
          versao: rascunho.versao,
          corpo: { atividades: lista, medidas: lidas.medidas, observacoes: texto },
        });
        if (finalizar) {
          await cliente.post("/sessoes/{id}/finalizar", { caminho: { id: rascunho.dados.id } });
        }
      } else {
        const corpo = {
          agendamento_id: a.id,
          atividades: lista,
          medidas: lidas.medidas,
          ...(texto ? { observacoes: texto } : {}),
          finalizar,
        };
        const serializado = JSON.stringify(corpo);
        if (ultimaTentativa.current?.corpo !== serializado) {
          ultimaTentativa.current = { corpo: serializado, chave: crypto.randomUUID() };
        }
        await cliente.post("/sessoes", {
          corpo,
          cabecalhos: { "Idempotency-Key": ultimaTentativa.current.chave },
        });
      }
      setResultado({
        mensagem: finalizar
          ? `Sessão registrada. As medidas entram no painel de evolução de ${crianca.nome}.`
          : "Rascunho salvo. Ele continua em Registros pendentes.",
        criancaId: crianca.id,
      });
    });
  }

  async function executar(acao: () => Promise<void>) {
    travado.current = true;
    setEnviando(true);
    try {
      await acao();
    } catch (falha) {
      if (falha instanceof ErroApi && falha.erros.length > 0) {
        setErroEnvio(falha.erros.map((e) => e.mensagem).join(" "));
      } else {
        setErroEnvio(
          falha instanceof ErroApi && falha.status === 409 && falha.detalhe
            ? falha.detalhe
            : mensagemDeErro(falha),
        );
      }
    } finally {
      travado.current = false;
      setEnviando(false);
    }
  }

  function aoEnviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    void enviar(true);
  }

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1>Registrar sessão</h1>
          <p className="mt-1 text-texto-suave">
            <Link href={`/criancas/${crianca.id}`}>{crianca.nome}</Link> ·{" "}
            {dataPorExtenso(dataNaClinica(a.inicio))}, {horaNaClinica(a.inicio)} às{" "}
            {horaNaClinica(a.fim)} · {a.sala?.nome ?? "Sem sala"}
          </p>
        </div>
        {aoTrocar ? (
          <Botao variante="secundario" tamanho="pequeno" onClick={aoTrocar}>
            Trocar atendimento
          </Botao>
        ) : null}
      </div>
      <Cartao asChild>
        <form
          ref={formulario}
          noValidate
          onSubmit={aoEnviar}
          aria-label={`Registro da sessão de ${crianca.nome}`}
          className="grid gap-6"
        >
          {sensorial.length > 0 ? (
            <section
              aria-label="Resumo sensorial"
              className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-controle bg-atencao-suave px-3 py-2 text-[0.9375rem]"
            >
              <span className="inline-flex items-center gap-[0.4rem] font-bold text-atencao">
                <Icone nome="alerta" />
                Atenção sensorial:
              </span>
              <span>{sensorial.join(" · ")}</span>
            </section>
          ) : null}
          {rascunho ? (
            <Aviso variante="info">
              <p>Você está continuando um rascunho salvo desta sessão.</p>
            </Aviso>
          ) : null}

          {rascunho ? null : (
            <fieldset className="m-0 grid gap-2 border-0 p-0">
              <legend className="mb-2 text-[1.0625rem] font-forte">Presença</legend>
              <div className="flex flex-wrap gap-2">
                {OPCOES_PRESENCA.map((opcao) => {
                  const desativada = opcao.valor !== "presente" && !podeFalta;
                  return (
                    <label
                      key={opcao.valor}
                      className={cn(
                        "flex min-h-[46px] cursor-pointer items-center gap-3 rounded-controle border border-borda-forte bg-superficie px-[0.8rem] py-[0.6rem] has-checked:border-acento has-checked:bg-acento-suave",
                        desativada && "cursor-not-allowed opacity-55",
                      )}
                    >
                      <input
                        type="radio"
                        name="presenca"
                        value={opcao.valor}
                        checked={presenca === opcao.valor}
                        disabled={desativada}
                        onChange={() => setPresenca(opcao.valor)}
                        className="size-5 accent-acento"
                      />
                      {opcao.rotulo}
                    </label>
                  );
                })}
              </div>
              {!podeFalta ? (
                <p className="text-pequeno text-texto-suave">
                  A presença deste atendimento já foi registrada.
                </p>
              ) : null}
            </fieldset>
          )}

          {presenca === "falta_justificada" ? (
            <Campo
              rotulo="Justificativa da falta"
              placeholder="Ex.: consulta médica, informada pela mãe"
              value={justificativa}
              onChange={(evento) => setJustificativa(evento.target.value)}
              erro={erros.justificativa}
            />
          ) : null}

          {presenca === "presente" ? (
            <>
              {objetivos.length > 0 ? (
                <ObjetivosSessao
                  objetivos={objetivos}
                  estado={medidas}
                  aoMudar={setMedidas}
                  erros={erros}
                />
              ) : (
                <EstadoVazio icone="alvo">
                  {plano
                    ? "O plano vigente não tem objetivos em andamento. A sessão pode ser registrada só com atividades e observação."
                    : "Esta criança ainda não tem plano publicado. A sessão pode ser registrada só com atividades e observação."}
                </EstadoVazio>
              )}
              <Campo
                rotulo="Atividades realizadas"
                ajuda="Separe as atividades com ponto e vírgula."
                placeholder="Ex.: rotina visual; jogo de turnos; pareamento de figuras"
                value={atividades}
                onChange={(evento) => setAtividades(evento.target.value)}
                erro={erros.atividades}
              />
              <AreaTexto
                rotulo="Observação"
                ajuda={`O que a equipe precisa saber desta sessão. Visível só para a equipe de ${crianca.nome.replace(/\.$/, "")}.`}
                maxLength={10000}
                value={observacoes}
                onChange={(evento) => setObservacoes(evento.target.value)}
              />
            </>
          ) : null}

          {erroEnvio ? (
            <Aviso variante="atencao" role="alert">
              <p>{erroEnvio}</p>
            </Aviso>
          ) : null}
          <div className="flex flex-wrap items-center justify-end gap-2">
            <span className="mr-auto text-pequeno text-texto-suave">Leva cerca de 2 minutos</span>
            {presenca === "presente" ? (
              <Botao variante="secundario" disabled={enviando} onClick={() => void enviar(false)}>
                Salvar rascunho
              </Botao>
            ) : null}
            <Botao type="submit" disabled={enviando}>
              {enviando
                ? "Salvando…"
                : presenca === "presente"
                  ? "Salvar registro"
                  : "Registrar falta"}
            </Botao>
          </div>
        </form>
      </Cartao>
    </>
  );
}
