"use client";

import type { FormEvent } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { Campo } from "@/components/ui/campo";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import type {
  ItemPlano,
  ItemPlanoEntrada,
  MembroEquipe,
  Objetivo,
  Profissao,
  TipoItemPlano,
} from "@/lib/api/tipos";
import { NOME_PROFISSAO } from "@/lib/formatos";
import { textoDe } from "@/lib/validacao";

type CampoItem = "descricao" | "profissao" | "sessoes_por_semana" | "duracao_minutos";

/** Estratégia, adaptação ou frequência prevista do rascunho do plano (ItemPlanoEntrada). */
export function FormularioItem({
  tipo,
  item,
  objetivos,
  equipe,
  aoEnviar,
  aoCancelar,
}: {
  tipo: TipoItemPlano;
  item: ItemPlano | null;
  objetivos: readonly Objetivo[];
  equipe: readonly MembroEquipe[];
  aoEnviar: (corpo: ItemPlanoEntrada) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CampoItem>();

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    if (tipo === "frequencia") {
      const profissao = textoDe(dados, "profissao") as Profissao | "";
      const profissional = textoDe(dados, "profissional_id");
      const vezes = Number(textoDe(dados, "sessoes_por_semana").replace(",", "."));
      const duracao = Number(textoDe(dados, "duracao_minutos"));
      void executar(
        {
          profissao: profissao ? undefined : "Escolha a área profissional.",
          sessoes_por_semana:
            vezes > 0 && vezes <= 20 ? undefined : "Use um número maior que 0 e até 20.",
          duracao_minutos:
            Number.isInteger(duracao) && duracao >= 15 && duracao <= 240
              ? undefined
              : "Use de 15 a 240 minutos.",
        },
        () =>
          aoEnviar({
            tipo,
            profissao: profissao as Profissao,
            ...(profissional ? { profissional_id: profissional } : {}),
            sessoes_por_semana: vezes,
            duracao_minutos: duracao,
          }),
      );
      return;
    }
    const descricao = textoDe(dados, "descricao");
    const extra = textoDe(dados, tipo === "estrategia" ? "objetivo_id" : "contexto");
    void executar({ descricao: descricao.length >= 2 ? undefined : "Descreva o item." }, () =>
      aoEnviar({
        tipo,
        descricao,
        ...(extra ? (tipo === "estrategia" ? { objetivo_id: extra } : { contexto: extra }) : {}),
      }),
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      {tipo === "frequencia" ? (
        <>
          <Selecao
            name="profissao"
            rotulo="Área profissional"
            defaultValue={item?.profissao ?? ""}
            erro={erros.profissao}
          >
            <option value="">Selecione</option>
            {Object.entries(NOME_PROFISSAO).map(([valor, rotulo]) => (
              <option key={valor} value={valor}>
                {rotulo}
              </option>
            ))}
          </Selecao>
          <Selecao
            name="profissional_id"
            rotulo="Profissional (opcional)"
            defaultValue={item?.profissional_id ?? ""}
          >
            <option value="">Qualquer profissional da área</option>
            {equipe.map((m) => (
              <option key={m.profissional.id} value={m.profissional.id}>
                {m.profissional.nome}
              </option>
            ))}
          </Selecao>
          <div className="grid gap-4 desktop:grid-cols-2">
            <Campo
              name="sessoes_por_semana"
              rotulo="Sessões por semana"
              inputMode="decimal"
              defaultValue={item?.sessoes_por_semana ?? ""}
              erro={erros.sessoes_por_semana}
            />
            <Campo
              name="duracao_minutos"
              rotulo="Duração (minutos)"
              inputMode="numeric"
              defaultValue={item?.duracao_minutos ?? 50}
              erro={erros.duracao_minutos}
            />
          </div>
        </>
      ) : (
        <>
          <AreaTexto
            name="descricao"
            rotulo={tipo === "estrategia" ? "Estratégia" : "Adaptação"}
            placeholder={
              tipo === "estrategia"
                ? "Ex.: Cartões “ajuda” e “pausa” sempre à vista"
                : "Ex.: Fone abafador disponível na sala"
            }
            defaultValue={item?.descricao ?? ""}
            erro={erros.descricao}
          />
          {tipo === "estrategia" ? (
            <Selecao
              name="objetivo_id"
              rotulo="Objetivo (opcional)"
              defaultValue={item?.objetivo_id ?? ""}
              ajuda="Sem objetivo, a estratégia vale para o plano todo."
            >
              <option value="">Estratégia geral do plano</option>
              {objetivos.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.descricao}
                </option>
              ))}
            </Selecao>
          ) : (
            <Campo
              name="contexto"
              rotulo="Contexto (opcional)"
              placeholder="Ex.: sala de atendimento, escola"
              defaultValue={item?.contexto ?? ""}
            />
          )}
        </>
      )}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo={item ? "Salvar" : "Adicionar"}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
