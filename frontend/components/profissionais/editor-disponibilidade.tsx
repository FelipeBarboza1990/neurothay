"use client";

import { useCallback, useState, type FormEvent } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import { mensagemDeErro } from "@/lib/api/erros";
import type { Disponibilidade, Esquemas, Profissional, Sala } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, hojeIso } from "@/lib/formatos";
import { NOMES_DIA } from "@/lib/tempo";
import { semVazios, textoDe } from "@/lib/validacao";

/** Segunda primeiro, domingo por último (0 = domingo, como no contrato). */
const ORDEM_DIAS = [1, 2, 3, 4, 5, 6, 0] as const;
const HORA = /^[0-2]\d:[0-5]\d$/;

type Campos = "dia_semana" | "hora_inicio" | "hora_fim" | "sala_id" | "vigente_de" | "vigente_ate";

/** Valida uma faixa semanal: horários no formato HH:MM, fim depois do início, vigência em ordem. */
export function validarFaixa(faixa: {
  hora_inicio: string;
  hora_fim: string;
  vigente_de: string;
  vigente_ate: string;
}): Partial<Record<Campos, string>> {
  const erros: Partial<Record<Campos, string>> = {};
  if (!HORA.test(faixa.hora_inicio)) erros.hora_inicio = "Informe o início, como 08:00.";
  if (!HORA.test(faixa.hora_fim)) erros.hora_fim = "Informe o fim, como 12:00.";
  else if (HORA.test(faixa.hora_inicio) && faixa.hora_fim <= faixa.hora_inicio) {
    erros.hora_fim = "O fim precisa ser depois do início.";
  }
  if (faixa.vigente_de && faixa.vigente_ate && faixa.vigente_ate < faixa.vigente_de) {
    erros.vigente_ate = "O fim da vigência não pode ser antes do início.";
  }
  return erros;
}

/**
 * Horários de atendimento semanais do profissional: lista por dia, incluir e remover faixas.
 * Gestor e recepção editam de qualquer profissional; o profissional, só os próprios.
 */
export function EditorDisponibilidade({
  profissional,
  salas,
  podeEditar,
}: {
  profissional: Profissional;
  salas: readonly Sala[];
  podeEditar: boolean;
}) {
  const { cliente } = useSessao();
  const faixas = useRecurso<readonly Disponibilidade[]>(
    useCallback(
      async (signal: AbortSignal) =>
        (
          await cliente.get("/profissionais/{id}/disponibilidades", {
            caminho: { id: profissional.id },
            signal,
          })
        ).dados,
      [cliente, profissional.id],
    ),
  );
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<Campos>();
  const [aviso, setAviso] = useState<string>();
  const [removendo, setRemovendo] = useState<string | null>(null);
  const [erroRemover, setErroRemover] = useState<string>();
  const nomeSala = (id: string | null | undefined) => salas.find((s) => s.id === id)?.nome;
  const ordenadas = [...(faixas.dados ?? [])].sort(
    (a, b) =>
      ORDEM_DIAS.indexOf(a.dia_semana as (typeof ORDEM_DIAS)[number]) -
        ORDEM_DIAS.indexOf(b.dia_semana as (typeof ORDEM_DIAS)[number]) ||
      a.hora_inicio.localeCompare(b.hora_inicio),
  );

  function descrever(f: Disponibilidade): string {
    const sala = nomeSala(f.sala_id);
    const inicioFuturo =
      (f.vigente_de ?? "") > hojeIso() ? ` a partir de ${formatarData(f.vigente_de)}` : "";
    const ate = f.vigente_ate ? ` até ${formatarData(f.vigente_ate)}` : "";
    const vigencia = inicioFuturo || ate ? ` · vale${inicioFuturo}${ate}` : "";
    return `${NOMES_DIA[f.dia_semana]}, ${f.hora_inicio.slice(0, 5)} às ${f.hora_fim.slice(0, 5)}${sala ? ` · ${sala}` : ""}${vigencia}`;
  }

  async function incluir(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const elemento = evento.currentTarget;
    const campos = new FormData(elemento);
    const faixa = {
      hora_inicio: textoDe(campos, "hora_inicio"),
      hora_fim: textoDe(campos, "hora_fim"),
      vigente_de: textoDe(campos, "vigente_de"),
      vigente_ate: textoDe(campos, "vigente_ate"),
    };
    setAviso(undefined);
    await executar(validarFaixa(faixa), async () => {
      const corpo = {
        dia_semana: Number(textoDe(campos, "dia_semana")),
        ...semVazios({ ...faixa, sala_id: textoDe(campos, "sala_id") }),
      } as Esquemas["DisponibilidadeEntrada"];
      const criada = await cliente.post("/profissionais/{id}/disponibilidades", {
        caminho: { id: profissional.id },
        corpo,
      });
      faixas.definir((atuais) => [...(atuais ?? []), criada]);
      setAviso(`Horário incluído: ${descrever(criada)}.`);
      elemento.reset();
    });
  }

  async function remover(f: Disponibilidade) {
    setErroRemover(undefined);
    try {
      await cliente.delete("/disponibilidades/{id}", { caminho: { id: f.id } });
      faixas.definir((atuais) => atuais?.filter((x) => x.id !== f.id));
      setAviso(`Horário removido: ${descrever(f)}.`);
    } catch (falha) {
      setErroRemover(mensagemDeErro(falha));
    } finally {
      setRemovendo(null);
    }
  }

  return (
    <div className="grid gap-5">
      {faixas.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{faixas.erro}</p>
        </Aviso>
      ) : null}
      {erroRemover ? (
        <Aviso variante="atencao" role="alert">
          <p>{erroRemover}</p>
        </Aviso>
      ) : null}
      {aviso ? (
        <Aviso variante="ok" role="status">
          <p>{aviso}</p>
        </Aviso>
      ) : null}
      {faixas.carregando && !faixas.dados ? (
        <p className="text-texto-suave">Carregando os horários…</p>
      ) : null}
      {faixas.dados && ordenadas.length === 0 ? (
        <EstadoVazio icone="relogio">Nenhum horário de atendimento cadastrado.</EstadoVazio>
      ) : null}
      {ordenadas.length > 0 ? (
        <ul aria-label="Horários de atendimento" className="m-0 grid list-none gap-2 p-0">
          {ordenadas.map((f) => (
            <li
              key={f.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-controle border border-borda px-3 py-2"
            >
              <span>{descrever(f)}</span>
              {!podeEditar ? null : removendo === f.id ? (
                <span className="flex gap-2">
                  <Botao tamanho="pequeno" onClick={() => remover(f)}>
                    Confirmar remoção
                  </Botao>
                  <Botao tamanho="pequeno" variante="secundario" onClick={() => setRemovendo(null)}>
                    Manter
                  </Botao>
                </span>
              ) : (
                <Botao tamanho="pequeno" variante="secundario" onClick={() => setRemovendo(f.id)}>
                  Remover <span className="sr-only">{descrever(f)}</span>
                </Botao>
              )}
            </li>
          ))}
        </ul>
      ) : null}
      {podeEditar ? (
        <form
          ref={formulario}
          noValidate
          onSubmit={incluir}
          aria-labelledby="titulo-incluir-horario"
          className="grid gap-4 rounded-controle bg-superficie-2 p-4"
        >
          <h3 id="titulo-incluir-horario">Incluir horário</h3>
          <div className="grid gap-4 desktop:grid-cols-3">
            <Selecao name="dia_semana" rotulo="Dia da semana" defaultValue="1">
              {ORDEM_DIAS.map((d) => (
                <option key={d} value={d}>
                  {NOMES_DIA[d]}
                </option>
              ))}
            </Selecao>
            <Campo
              name="hora_inicio"
              type="time"
              step={300}
              rotulo="Início"
              defaultValue="08:00"
              erro={erros.hora_inicio}
            />
            <Campo
              name="hora_fim"
              type="time"
              step={300}
              rotulo="Fim"
              defaultValue="12:00"
              erro={erros.hora_fim}
            />
          </div>
          <div className="grid gap-4 desktop:grid-cols-3">
            <Selecao name="sala_id" rotulo="Sala (opcional)" defaultValue="" erro={erros.sala_id}>
              <option value="">Qualquer sala</option>
              {salas
                .filter((s) => s.ativa)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.nome}
                  </option>
                ))}
            </Selecao>
            <Campo
              name="vigente_de"
              type="date"
              rotulo="Vale a partir de (opcional)"
              erro={erros.vigente_de}
            />
            <Campo
              name="vigente_ate"
              type="date"
              rotulo="Vale até (opcional)"
              erro={erros.vigente_ate}
            />
          </div>
          {erroEnvio ? (
            <Aviso variante="atencao" role="alert">
              <p>{erroEnvio}</p>
            </Aviso>
          ) : null}
          <Botao type="submit" disabled={enviando} className="w-fit">
            {enviando ? "Salvando…" : "Incluir horário"}
          </Botao>
        </form>
      ) : null}
    </div>
  );
}
