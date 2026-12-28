"use client";

import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";

import { AvisoConflito } from "@/components/agenda/aviso-conflito";
import { rotuloProfissional } from "@/components/equipe/selecao-profissional";
import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Definicoes } from "@/components/ui/definicoes";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { STATUS_AGENDAMENTO } from "@/lib/agenda";
import { ErroApi, type ConflitoAgenda } from "@/lib/api/erros";
import type { Agendamento, Esquemas, Profissional, Sala } from "@/lib/api/tipos";
import { useSessao } from "@/lib/autenticacao/sessao";
import {
  dataNaClinica,
  dataPorExtenso,
  duracaoMinutos,
  horaNaClinica,
  instanteNaClinica,
  somarMinutos,
} from "@/lib/tempo";
import { textoDe } from "@/lib/validacao";

type Modo = "detalhe" | "realizado" | "falta" | "cancelado" | "remarcar" | "encerrar";

type PropsDetalhe = {
  agendamento: Agendamento;
  /** Pode registrar status e remarcar (perfil + própria agenda). */
  podeAlterar: boolean;
  /** Pode encerrar a série (gestor e recepção). */
  podeEncerrarSerie: boolean;
  /** Pode trocar o profissional ao remarcar (gestor e recepção). */
  podeTrocarProfissional: boolean;
  profissionais: readonly Profissional[];
  salas: readonly Sala[];
  conhecidos: readonly Agendamento[];
  agora: Date;
  /** Depois de cada mudança: o agendamento novo (ou nada, quando a série foi encerrada). */
  aoMudar: (atualizado: Agendamento | null, aviso: string) => void;
  aoFechar: () => void;
};

/** Detalhe de um agendamento e as ações sobre ele (presença, falta, cancelamento, remarcação). */
export function DetalheAgendamento(props: PropsDetalhe) {
  const { agendamento: a, podeAlterar, podeEncerrarSerie, agora, aoFechar } = props;
  const [modo, setModo] = useState<Modo>("detalhe");
  const status = STATUS_AGENDAMENTO[a.status];
  const comecou = new Date(a.inicio).getTime() <= agora.getTime();
  const voltar = () => setModo("detalhe");

  if (modo === "realizado" || modo === "falta" || modo === "cancelado") {
    return <FormularioStatus {...props} status={modo} aoVoltar={voltar} />;
  }
  if (modo === "remarcar") return <FormularioRemarcar {...props} aoVoltar={voltar} />;
  if (modo === "encerrar") return <FormularioEncerrarSerie {...props} aoVoltar={voltar} />;

  const dia = dataNaClinica(a.inicio);
  const itens: [string, ReactNode][] = [
    [
      "Criança",
      <Link key="crianca" href={`/criancas/${a.crianca.id}`}>
        {a.crianca.nome}
      </Link>,
    ],
    ["Profissional", a.profissional.nome],
    ["Sala", a.sala?.nome ?? "Sem sala"],
    ["Data", dataPorExtenso(dia)],
    [
      "Horário",
      `${horaNaClinica(a.inicio)} às ${horaNaClinica(a.fim)} (${duracaoMinutos(a.inicio, a.fim)} min)`,
    ],
    [
      "Situação",
      <Selo key="situacao" variante={status.variante} icone={status.icone}>
        {status.rotulo}
        {a.status === "falta" ? (a.falta_justificada ? " justificada" : " sem justificativa") : ""}
      </Selo>,
    ],
  ];
  if (a.justificativa) itens.push(["Justificativa", a.justificativa]);
  if (a.serie_id) itens.push(["Repetição", "Faz parte de uma série semanal"]);

  return (
    <div className="grid gap-4">
      <Definicoes itens={itens} />
      {podeAlterar ? (
        <div className="grid gap-2">
          {!comecou ? (
            <p className="text-pequeno text-texto-suave">
              Presença e falta podem ser registradas a partir do horário de início.
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            {comecou ? (
              <>
                <Botao tamanho="pequeno" onClick={() => setModo("realizado")}>
                  Registrar presença
                </Botao>
                <Botao tamanho="pequeno" variante="secundario" onClick={() => setModo("falta")}>
                  Registrar falta
                </Botao>
              </>
            ) : null}
            <Botao tamanho="pequeno" variante="secundario" onClick={() => setModo("remarcar")}>
              Remarcar
            </Botao>
            <Botao tamanho="pequeno" variante="secundario" onClick={() => setModo("cancelado")}>
              Cancelar sessão
            </Botao>
          </div>
        </div>
      ) : null}
      <div className="flex flex-wrap justify-between gap-2">
        {a.serie_id && podeEncerrarSerie ? (
          <Botao variante="texto" onClick={() => setModo("encerrar")}>
            Encerrar série
          </Botao>
        ) : (
          <span />
        )}
        <Botao variante="secundario" onClick={aoFechar}>
          Fechar
        </Botao>
      </div>
    </div>
  );
}

type PropsAcao = PropsDetalhe & { aoVoltar: () => void };

const TITULO_STATUS = {
  realizado: "Registrar presença",
  falta: "Registrar falta",
  cancelado: "Cancelar sessão",
} as const;

/**
 * Presença, falta ou cancelamento (regras do contrato): a falta diz se foi justificada; a
 * justificativa é obrigatória no cancelamento e na falta justificada.
 */
function FormularioStatus({
  agendamento: a,
  status,
  aoMudar,
  aoVoltar,
}: PropsAcao & { status: "realizado" | "falta" | "cancelado" }) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "falta_justificada" | "justificativa" | "status"
  >();
  const [justificada, setJustificada] = useState<"sim" | "nao" | "">("");
  const exigeJustificativa =
    status === "cancelado" || (status === "falta" && justificada === "sim");

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const justificativa = textoDe(new FormData(evento.currentTarget), "justificativa");
    const locais = {
      falta_justificada:
        status === "falta" && !justificada ? "Diga se a falta foi justificada." : undefined,
      justificativa:
        exigeJustificativa && !justificativa
          ? status === "cancelado"
            ? "Informe o motivo do cancelamento."
            : "Informe a justificativa da falta."
          : undefined,
    };
    await executar(locais, async () => {
      const corpo: Esquemas["MudancaStatusAgendamento"] = { status };
      if (status === "falta") corpo.falta_justificada = justificada === "sim";
      if (status !== "realizado" && justificativa) corpo.justificativa = justificativa;
      const atualizado = await cliente.post("/agendamentos/{id}/status", {
        caminho: { id: a.id },
        corpo,
      });
      aoMudar(
        atualizado,
        status === "realizado"
          ? `Presença de ${a.crianca.nome} registrada.`
          : status === "falta"
            ? `Falta de ${a.crianca.nome} registrada.`
            : `Sessão de ${a.crianca.nome} cancelada.`,
      );
    });
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <h3 className="text-[1.0625rem]">{TITULO_STATUS[status]}</h3>
      <p className="text-texto-suave">
        {a.crianca.nome}, {dataPorExtenso(dataNaClinica(a.inicio))}, às {horaNaClinica(a.inicio)}.
      </p>
      {status === "falta" ? (
        <fieldset
          className="grid gap-2"
          aria-describedby={erros.falta_justificada ? "erro-falta-justificada" : undefined}
        >
          <legend className="mb-2 font-semibold">A falta foi justificada?</legend>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {(
              [
                ["sim", "Justificada"],
                ["nao", "Sem justificativa"],
              ] as const
            ).map(([valor, rotulo]) => (
              <label key={valor} className="flex min-h-11 cursor-pointer items-center gap-2">
                <input
                  type="radio"
                  name="falta_justificada"
                  value={valor}
                  checked={justificada === valor}
                  onChange={() => setJustificada(valor)}
                  className="size-5 accent-acento"
                />
                {rotulo}
              </label>
            ))}
          </div>
          {erros.falta_justificada ? (
            <p id="erro-falta-justificada" className="text-pequeno font-semibold text-erro">
              {erros.falta_justificada}
            </p>
          ) : null}
        </fieldset>
      ) : null}
      {status !== "realizado" ? (
        <AreaTexto
          name="justificativa"
          rotulo={exigeJustificativa ? "Justificativa" : "Justificativa (opcional)"}
          ajuda="Registre só o motivo informado (ex.: a família avisou que não poderia vir). Não escreva detalhes de saúde: este campo aparece para a recepção."
          maxLength={500}
          erro={erros.justificativa}
        />
      ) : (
        <p>
          Confirme que a sessão aconteceu. O registro clínico é feito depois, em “Registrar sessão”.
        </p>
      )}
      {erros.status ? (
        <Aviso variante="atencao" role="alert">
          <p>{erros.status}</p>
        </Aviso>
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo={status === "cancelado" ? "Cancelar sessão" : TITULO_STATUS[status]}
        aoCancelar={aoVoltar}
      />
    </form>
  );
}

/** Remarcação: novo dia, horário, sala e (gestor e recepção) profissional. */
function FormularioRemarcar({
  agendamento: a,
  podeTrocarProfissional,
  profissionais,
  salas,
  conhecidos,
  aoMudar,
  aoVoltar,
}: PropsAcao) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "data" | "hora" | "duracao" | "inicio" | "fim" | "sala_id" | "profissional_id"
  >();
  const [conflitos, setConflitos] = useState<readonly ConflitoAgenda[]>([]);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const campos = new FormData(evento.currentTarget);
    const data = textoDe(campos, "data");
    const hora = textoDe(campos, "hora");
    const duracao = Number(textoDe(campos, "duracao"));
    const locais = {
      data: /^\d{4}-\d{2}-\d{2}$/.test(data) ? undefined : "Informe a data.",
      hora: /^[0-2]\d:[0-5]\d$/.test(hora) ? undefined : "Informe o horário, como 09:00.",
      duracao:
        Number.isInteger(duracao) && duracao >= 15 && duracao <= 240
          ? undefined
          : "A duração vai de 15 a 240 minutos.",
    };
    setConflitos([]);
    await executar(locais, async () => {
      const inicio = instanteNaClinica(data, hora);
      const corpo: {
        inicio: string;
        fim: string;
        sala_id: string | null;
        profissional_id?: string;
      } = {
        inicio,
        fim: somarMinutos(inicio, duracao),
        sala_id: textoDe(campos, "sala_id") || null,
      };
      if (podeTrocarProfissional) corpo.profissional_id = textoDe(campos, "profissional_id");
      try {
        const atualizado = await cliente.patch("/agendamentos/{id}", {
          caminho: { id: a.id },
          corpo,
        });
        aoMudar(atualizado, `Sessão de ${a.crianca.nome} remarcada.`);
      } catch (falha) {
        if (falha instanceof ErroApi && falha.conflitos.length > 0) {
          setConflitos(falha.conflitos);
          return;
        }
        throw falha;
      }
    });
  }

  const salasVisiveis = salas.filter((s) => s.ativa || s.id === a.sala?.id);
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <h3 className="text-[1.0625rem]">Remarcar a sessão de {a.crianca.nome}</h3>
      <div className="grid gap-4 desktop:grid-cols-3">
        <Campo
          name="data"
          type="date"
          rotulo="Data"
          defaultValue={dataNaClinica(a.inicio)}
          required
          erro={erros.data ?? erros.inicio}
        />
        <Campo
          name="hora"
          type="time"
          step={300}
          rotulo="Horário"
          defaultValue={horaNaClinica(a.inicio)}
          required
          erro={erros.hora}
        />
        <Campo
          name="duracao"
          type="number"
          inputMode="numeric"
          min={15}
          max={240}
          step={5}
          rotulo="Duração (min)"
          defaultValue={duracaoMinutos(a.inicio, a.fim)}
          required
          erro={erros.duracao ?? erros.fim}
        />
      </div>
      <div className="grid gap-4 desktop:grid-cols-2">
        {podeTrocarProfissional ? (
          <Selecao
            name="profissional_id"
            rotulo="Profissional"
            defaultValue={a.profissional.id}
            erro={erros.profissional_id}
          >
            {profissionais.some((p) => p.id === a.profissional.id) ? null : (
              <option value={a.profissional.id}>{a.profissional.nome}</option>
            )}
            {profissionais.map((p) => (
              <option key={p.id} value={p.id}>
                {rotuloProfissional(p)}
              </option>
            ))}
          </Selecao>
        ) : null}
        <Selecao name="sala_id" rotulo="Sala" defaultValue={a.sala?.id ?? ""} erro={erros.sala_id}>
          <option value="">Sem sala</option>
          {salasVisiveis.map((s) => (
            <option key={s.id} value={s.id}>
              {s.nome}
            </option>
          ))}
        </Selecao>
      </div>
      {conflitos.length > 0 ? (
        <AvisoConflito conflitos={conflitos} conhecidos={conhecidos} />
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Remarcar"
        aoCancelar={aoVoltar}
      />
    </form>
  );
}

/** Encerra a série a partir de uma data: as ocorrências futuras ainda agendadas são canceladas. */
function FormularioEncerrarSerie({ agendamento: a, aoMudar, aoVoltar }: PropsAcao) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "a_partir_de" | "justificativa"
  >();

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const campos = new FormData(evento.currentTarget);
    const aPartirDe = textoDe(campos, "a_partir_de");
    const justificativa = textoDe(campos, "justificativa");
    const locais = {
      a_partir_de: aPartirDe ? undefined : "Informe a data.",
      justificativa:
        justificativa.length >= 3 ? undefined : "Informe o motivo (pelo menos 3 caracteres).",
    };
    await executar(locais, async () => {
      if (!a.serie_id) return;
      const { ocorrencias_canceladas: n } = await cliente.post(
        "/series-agendamento/{id}/encerrar",
        {
          caminho: { id: a.serie_id },
          corpo: { a_partir_de: aPartirDe, justificativa },
        },
      );
      aoMudar(
        null,
        `Série de ${a.crianca.nome} encerrada: ${n === 1 ? "1 sessão cancelada" : `${n} sessões canceladas`}.`,
      );
    });
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <h3 className="text-[1.0625rem]">Encerrar a série de {a.crianca.nome}</h3>
      <p className="text-texto-suave">
        As sessões ainda agendadas a partir da data escolhida são canceladas. Sessões realizadas e
        faltas continuam no histórico.
      </p>
      <Campo
        name="a_partir_de"
        type="date"
        rotulo="Encerrar a partir de"
        defaultValue={dataNaClinica(a.inicio)}
        required
        erro={erros.a_partir_de}
      />
      <AreaTexto
        name="justificativa"
        rotulo="Motivo"
        ajuda="Ex.: a família pediu para encerrar os atendimentos às terças."
        maxLength={500}
        erro={erros.justificativa}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Encerrar série"
        aoCancelar={aoVoltar}
      />
    </form>
  );
}
