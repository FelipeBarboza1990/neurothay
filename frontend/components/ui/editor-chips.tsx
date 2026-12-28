"use client";

import { useId, useState, type KeyboardEvent } from "react";

import { Botao } from "@/components/ui/botao";
import { Icone } from "@/components/ui/icone";

type PropsEditorChips = {
  rotulo: string;
  valores: readonly string[];
  aoMudar: (valores: string[]) => void;
  ajuda?: string;
  /** Nome do item no singular, para os textos dos botões ("recurso"). */
  nomeItem: string;
};

/**
 * Lista curta de textos (marcadores): digitar e Enter (ou "Adicionar") inclui; cada marcador
 * tem um botão de remover com nome próprio. Duplicados são ignorados.
 */
export function EditorChips({ rotulo, valores, aoMudar, ajuda, nomeItem }: PropsEditorChips) {
  const id = useId();
  const [texto, setTexto] = useState("");
  const [aviso, setAviso] = useState("");

  function adicionar() {
    const novo = texto.trim();
    if (!novo) return;
    if (!valores.some((v) => v.toLowerCase() === novo.toLowerCase())) {
      aoMudar([...valores, novo]);
      setAviso(`${novo} adicionado.`);
    }
    setTexto("");
  }

  function aoTeclar(evento: KeyboardEvent<HTMLInputElement>) {
    if (evento.key === "Enter") {
      evento.preventDefault();
      adicionar();
    }
  }

  return (
    <fieldset className="grid gap-[0.4rem] border-0 p-0">
      <legend className="mb-[0.4rem] p-0 font-semibold">{rotulo}</legend>
      {valores.length > 0 ? (
        <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
          {valores.map((valor) => (
            <li
              key={valor}
              className="inline-flex items-center gap-1 rounded-full bg-acento-suave py-[0.15rem] pr-1 pl-3 text-pequeno font-semibold text-acento-forte"
            >
              {valor}
              <button
                type="button"
                onClick={() => {
                  aoMudar(valores.filter((v) => v !== valor));
                  setAviso(`${valor} removido.`);
                }}
                className="grid size-8 cursor-pointer place-items-center rounded-full border-0 bg-transparent text-acento-forte hover:bg-superficie"
              >
                <Icone nome="x" className="size-4" />
                <span className="sr-only">
                  Remover {nomeItem} {valor}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="flex flex-wrap items-end gap-2">
        <label htmlFor={id} className="sr-only">
          Novo {nomeItem}
        </label>
        <input
          id={id}
          value={texto}
          onChange={(evento) => setTexto(evento.target.value)}
          onKeyDown={aoTeclar}
          aria-describedby={ajuda ? `${id}-ajuda` : undefined}
          className="min-h-[46px] min-w-0 flex-1 rounded-controle border border-borda-forte bg-superficie px-[0.8rem] py-[0.6rem] text-texto focus-visible:border-foco focus-visible:outline-offset-0"
        />
        <Botao variante="secundario" onClick={adicionar}>
          <Icone nome="mais" />
          Adicionar <span className="sr-only">{nomeItem}</span>
        </Botao>
      </div>
      {ajuda ? (
        <p id={`${id}-ajuda`} className="text-pequeno text-texto-suave">
          {ajuda}
        </p>
      ) : null}
      <p role="status" className="sr-only">
        {aviso}
      </p>
    </fieldset>
  );
}
