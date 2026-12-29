"use client";

import { useId } from "react";

import { Botao } from "@/components/ui/botao";
import { Icone } from "@/components/ui/icone";
import type { ConfigMedida } from "@/lib/plano";
import { cn } from "@/lib/utils";

type Props = {
  config: ConfigMedida;
  /** Nome do objetivo, para os rótulos acessíveis. */
  objetivo: string;
  valor: string;
  aoMudar: (valor: string) => void;
  erro?: string | undefined;
  desativado?: boolean;
};

const CLASSE_ENTRADA =
  "min-h-[46px] w-28 rounded-controle border border-borda-forte bg-superficie px-[0.8rem] py-[0.6rem] text-texto tabular-nums focus-visible:border-foco aria-invalid:border-erro disabled:bg-superficie-2";

/**
 * Entrada da medida conforme o tipo definido no objetivo: botões de nível para escala,
 * número de 0 a 100 para percentual e contador para frequência.
 */
export function EntradaMedida({ config, objetivo, valor, aoMudar, erro, desativado }: Props) {
  const id = useId();
  const idErro = erro ? `${id}-erro` : undefined;

  const mensagemErro = erro ? (
    <p id={idErro} className="flex items-start gap-2 text-pequeno font-semibold text-erro">
      <Icone nome="alerta" className="mt-[0.1rem]" />
      <span>{erro}</span>
    </p>
  ) : null;

  if (config.tipo_medida === "escala") {
    const min = config.escala_min ?? 0;
    const max = config.escala_max ?? 4;
    const niveis = Array.from({ length: Math.max(0, max - min + 1) }, (_, i) => min + i);
    return (
      <fieldset
        className="m-0 grid gap-2 border-0 p-0"
        aria-describedby={idErro}
        aria-invalid={erro ? true : undefined}
        disabled={desativado}
      >
        <legend className="mb-2 font-semibold">
          Nível nesta sessão <span className="sr-only">— {objetivo}</span>
        </legend>
        <div className="flex flex-wrap gap-2">
          {niveis.map((n) => {
            const rotulo = config.escala_rotulos?.[String(n)];
            return (
              <label
                key={n}
                className={cn(
                  "inline-flex min-h-11 min-w-11 cursor-pointer items-center justify-center gap-1 rounded-controle border border-borda-forte bg-superficie px-3 font-semibold",
                  "has-checked:border-acento has-checked:bg-acento has-checked:text-sobre-acento",
                  "has-focus-visible:outline-[3px] has-focus-visible:outline-offset-2 has-focus-visible:outline-foco has-focus-visible:outline-solid",
                  "has-disabled:cursor-not-allowed has-disabled:opacity-55",
                )}
              >
                <input
                  type="radio"
                  name={`${id}-nivel`}
                  value={n}
                  checked={valor === String(n)}
                  onChange={() => aoMudar(String(n))}
                  className="sr-only"
                />
                {n}
                {rotulo ? <span className="text-mini font-normal">{rotulo}</span> : null}
              </label>
            );
          })}
        </div>
        {mensagemErro}
      </fieldset>
    );
  }

  const percentual = config.tipo_medida === "percentual";
  const numero = Number(valor || 0);
  return (
    <div className="grid gap-[0.4rem]">
      <label htmlFor={id} className="font-semibold">
        {percentual ? "Percentual nesta sessão" : "Vezes nesta sessão"}
        <span className="sr-only"> — {objetivo}</span>
      </label>
      <div className="flex items-center gap-2">
        {percentual ? null : (
          <Botao
            variante="secundario"
            tamanho="pequeno"
            disabled={desativado || numero <= 0}
            onClick={() => aoMudar(String(Math.max(0, Math.round(numero) - 1)))}
          >
            <span aria-hidden="true">−</span>
            <span className="sr-only">Diminuir</span>
          </Botao>
        )}
        <input
          id={id}
          type="number"
          inputMode={percentual ? "decimal" : "numeric"}
          min={0}
          max={percentual ? 100 : undefined}
          step={percentual ? 5 : 1}
          value={valor}
          disabled={desativado}
          onChange={(evento) => aoMudar(evento.target.value)}
          aria-invalid={erro ? true : undefined}
          aria-describedby={idErro}
          className={CLASSE_ENTRADA}
        />
        {percentual ? (
          <span aria-hidden="true">%</span>
        ) : (
          <Botao
            variante="secundario"
            tamanho="pequeno"
            disabled={desativado}
            onClick={() => aoMudar(String(Math.round(numero) + 1))}
          >
            <span aria-hidden="true">+</span>
            <span className="sr-only">Aumentar</span>
          </Botao>
        )}
      </div>
      {mensagemErro}
    </div>
  );
}
