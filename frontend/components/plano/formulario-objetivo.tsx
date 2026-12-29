"use client";

import { useState, type FormEvent } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { Campo } from "@/components/ui/campo";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import type {
  Area,
  Habilidade,
  MembroEquipe,
  Objetivo,
  ObjetivoEntrada,
  TipoMedida,
} from "@/lib/api/tipos";
import { NOME_HORIZONTE, NOME_TIPO_MEDIDA } from "@/lib/plano";
import { textoDe } from "@/lib/validacao";

type CampoObjetivo =
  | "area_id"
  | "horizonte"
  | "descricao"
  | "criterio_alcance"
  | "tipo_medida"
  | "escala_min"
  | "escala_max"
  | "meta_valor";

const numero = (texto: string) => Number(texto.replace(",", "."));

/** Lê e valida o formulário do objetivo (espelha ObjetivoEntrada do contrato). */
export function lerObjetivo(dados: FormData): {
  corpo: ObjetivoEntrada;
  erros: Partial<Record<CampoObjetivo, string>>;
} {
  const area_id = textoDe(dados, "area_id");
  const horizonte = textoDe(dados, "horizonte") as ObjetivoEntrada["horizonte"];
  const descricao = textoDe(dados, "descricao");
  const criterio = textoDe(dados, "criterio_alcance");
  const tipo = textoDe(dados, "tipo_medida") as TipoMedida;
  const min = textoDe(dados, "escala_min");
  const max = textoDe(dados, "escala_max");
  const meta = textoDe(dados, "meta_valor");
  const rotuloMin = textoDe(dados, "rotulo_min");
  const rotuloMax = textoDe(dados, "rotulo_max");
  const responsavel = textoDe(dados, "profissional_responsavel_id");
  const erros: Partial<Record<CampoObjetivo, string>> = {};

  if (!area_id) erros.area_id = "Escolha a área.";
  if (!horizonte) erros.horizonte = "Escolha o horizonte.";
  if (descricao.length < 5) erros.descricao = "Descreva o objetivo (pelo menos 5 caracteres).";
  if (criterio.length < 5) erros.criterio_alcance = "Defina o critério de alcance.";
  if (!tipo) erros.tipo_medida = "Escolha como o objetivo é medido.";

  let escala_min: number | undefined;
  let escala_max: number | undefined;
  if (tipo === "escala") {
    escala_min = numero(min);
    escala_max = numero(max);
    if (min === "" || !Number.isInteger(escala_min)) erros.escala_min = "Use um número inteiro.";
    if (max === "" || !Number.isInteger(escala_max)) erros.escala_max = "Use um número inteiro.";
    else if (!erros.escala_min && escala_max <= escala_min) {
      erros.escala_max = "O maior nível precisa ser maior que o menor.";
    } else if (!erros.escala_min && escala_max - escala_min > 10) {
      erros.escala_max = "Use no máximo 11 níveis.";
    }
  }

  let meta_valor: number | undefined;
  if (meta !== "") {
    meta_valor = numero(meta);
    if (!Number.isFinite(meta_valor)) erros.meta_valor = "Use apenas números.";
    else if (tipo === "percentual" && (meta_valor < 0 || meta_valor > 100)) {
      erros.meta_valor = "Use um percentual de 0 a 100.";
    } else if (
      tipo === "escala" &&
      escala_min !== undefined &&
      escala_max !== undefined &&
      (meta_valor < escala_min || meta_valor > escala_max)
    ) {
      erros.meta_valor = `Use um nível de ${escala_min} a ${escala_max}.`;
    } else if (tipo === "frequencia" && meta_valor < 0) {
      erros.meta_valor = "A meta não pode ser negativa.";
    }
  }

  const rotulos: Record<string, string> = {};
  if (tipo === "escala" && escala_min !== undefined && rotuloMin) rotulos[escala_min] = rotuloMin;
  if (tipo === "escala" && escala_max !== undefined && rotuloMax) rotulos[escala_max] = rotuloMax;

  return {
    erros,
    corpo: {
      area_id,
      horizonte,
      descricao,
      criterio_alcance: criterio,
      tipo_medida: tipo,
      ...(tipo === "escala" ? { escala_min, escala_max, escala_rotulos: rotulos } : {}),
      ...(meta_valor !== undefined ? { meta_valor } : {}),
      ...(responsavel ? { profissional_responsavel_id: responsavel } : {}),
      habilidade_ids: dados.getAll("habilidade_ids").map(String),
      visivel_responsaveis: dados.get("visivel_responsaveis") === "on",
    },
  };
}

/**
 * Objetivo do rascunho do plano: área, horizonte, descrição, critério de alcance e a medida
 * (escala, percentual ou frequência), definidos pelo profissional; o sistema não sugere nada.
 */
export function FormularioObjetivo({
  objetivo,
  areas,
  habilidades,
  equipe,
  aoEnviar,
  aoCancelar,
}: {
  objetivo: Objetivo | null;
  areas: readonly Area[];
  habilidades: readonly Habilidade[];
  equipe: readonly MembroEquipe[];
  aoEnviar: (corpo: ObjetivoEntrada) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CampoObjetivo>();
  const [tipo, setTipo] = useState<string>(objetivo?.tipo_medida ?? "");
  const [area, setArea] = useState(objetivo?.area_id ?? "");
  const opcoesArea = areas.filter((a) => a.ativa || a.id === objetivo?.area_id);
  const ligadas = new Set(objetivo?.habilidade_ids ?? []);
  const opcoesHabilidade = habilidades.filter(
    (h) => h.area_id === area && (h.ativa || ligadas.has(h.id)),
  );
  const min = objetivo?.escala_min ?? 0;
  const max = objetivo?.escala_max ?? 4;

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const { corpo, erros: locais } = lerObjetivo(new FormData(evento.currentTarget));
    void executar(locais, () => aoEnviar(corpo));
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <div className="grid gap-4 desktop:grid-cols-2">
        <Selecao
          name="area_id"
          rotulo="Área"
          value={area}
          onChange={(e) => setArea(e.target.value)}
          erro={erros.area_id}
        >
          <option value="">Selecione</option>
          {opcoesArea.map((a) => (
            <option key={a.id} value={a.id}>
              {a.nome}
            </option>
          ))}
        </Selecao>
        <Selecao
          name="horizonte"
          rotulo="Horizonte"
          defaultValue={objetivo?.horizonte ?? ""}
          erro={erros.horizonte}
        >
          <option value="">Selecione</option>
          {Object.entries(NOME_HORIZONTE).map(([valor, rotulo]) => (
            <option key={valor} value={valor}>
              {rotulo}
            </option>
          ))}
        </Selecao>
      </div>
      <AreaTexto
        name="descricao"
        rotulo="Objetivo"
        placeholder="Ex.: Pedir ajuda ou pausa com cartão ou fala"
        defaultValue={objetivo?.descricao}
        maxLength={2000}
        erro={erros.descricao}
      />
      <AreaTexto
        name="criterio_alcance"
        rotulo="Critério de alcance"
        placeholder="Ex.: 80% das oportunidades em 3 sessões seguidas"
        defaultValue={objetivo?.criterio_alcance}
        maxLength={2000}
        erro={erros.criterio_alcance}
      />
      <div className="grid gap-4 desktop:grid-cols-2">
        <Selecao
          name="tipo_medida"
          rotulo="Tipo de medida"
          value={tipo}
          onChange={(e) => setTipo(e.target.value)}
          ajuda="A medida registrada em cada sessão segue este tipo."
          erro={erros.tipo_medida}
        >
          <option value="">Selecione</option>
          {Object.entries(NOME_TIPO_MEDIDA).map(([valor, rotulo]) => (
            <option key={valor} value={valor}>
              {rotulo}
            </option>
          ))}
        </Selecao>
        <Campo
          name="meta_valor"
          rotulo={
            tipo === "percentual"
              ? "Meta (%) (opcional)"
              : tipo === "escala"
                ? "Nível da meta (opcional)"
                : "Meta (opcional)"
          }
          inputMode="decimal"
          defaultValue={objetivo?.meta_valor ?? ""}
          ajuda="Aparece como linha de referência no gráfico de evolução."
          erro={erros.meta_valor}
        />
      </div>
      {tipo === "escala" ? (
        <fieldset className="m-0 grid gap-4 rounded-controle border border-borda p-4">
          <legend className="px-1 font-semibold">Escala</legend>
          <div className="grid gap-4 desktop:grid-cols-2">
            <Campo
              name="escala_min"
              rotulo="Menor nível"
              inputMode="numeric"
              defaultValue={min}
              erro={erros.escala_min}
            />
            <Campo
              name="escala_max"
              rotulo="Maior nível"
              inputMode="numeric"
              defaultValue={max}
              erro={erros.escala_max}
            />
            <Campo
              name="rotulo_min"
              rotulo="O que significa o menor nível (opcional)"
              placeholder="Ex.: ajuda total"
              defaultValue={objetivo?.escala_rotulos?.[String(min)] ?? ""}
            />
            <Campo
              name="rotulo_max"
              rotulo="O que significa o maior nível (opcional)"
              placeholder="Ex.: independente"
              defaultValue={objetivo?.escala_rotulos?.[String(max)] ?? ""}
            />
          </div>
        </fieldset>
      ) : null}
      <Selecao
        name="profissional_responsavel_id"
        rotulo="Profissional responsável (opcional)"
        defaultValue={objetivo?.profissional_responsavel_id ?? ""}
      >
        <option value="">Sem responsável definido</option>
        {equipe.map((m) => (
          <option key={m.profissional.id} value={m.profissional.id}>
            {m.profissional.nome}
          </option>
        ))}
      </Selecao>
      <fieldset className="m-0 grid gap-2 border-0 p-0">
        <legend className="mb-1 font-semibold">Habilidades ligadas (opcional)</legend>
        {!area ? (
          <p className="text-pequeno text-texto-suave">Escolha a área para ver as habilidades.</p>
        ) : opcoesHabilidade.length === 0 ? (
          <p className="text-pequeno text-texto-suave">Nenhuma habilidade cadastrada nesta área.</p>
        ) : (
          opcoesHabilidade.map((h) => (
            <CaixaMarcacao
              key={h.id}
              name="habilidade_ids"
              value={h.id}
              rotulo={h.nome}
              defaultChecked={ligadas.has(h.id)}
            />
          ))
        )}
      </fieldset>
      <CaixaMarcacao
        name="visivel_responsaveis"
        rotulo="Mostrar este objetivo aos responsáveis"
        ajuda="Fica marcado para o portal dos responsáveis; nada é mostrado antes de a evolução ser liberada."
        defaultChecked={objetivo?.visivel_responsaveis ?? false}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo={objetivo ? "Salvar objetivo" : "Adicionar objetivo"}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
