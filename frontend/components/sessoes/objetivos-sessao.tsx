"use client";

import { EntradaMedida } from "@/components/sessoes/entrada-medida";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import type { Medida } from "@/lib/api/tipos";
import { descricaoMedida, validarMedida, type ConfigMedida } from "@/lib/plano";
import { cn } from "@/lib/utils";

/** Objetivo que pode receber medida na sessão. */
export type ObjetivoSessao = {
  id: string;
  descricao: string;
  config: ConfigMedida;
  /** Texto de apoio (área, responsável). */
  detalhe?: string;
};

export type EstadoMedidas = Record<string, { marcado: boolean; valor: string }>;

/** Lê o estado do formulário: medidas para a API ou erros por objetivo. */
export function lerMedidas(
  objetivos: readonly ObjetivoSessao[],
  estado: EstadoMedidas,
): { medidas: Medida[]; erros: Record<string, string> } {
  const medidas: Medida[] = [];
  const erros: Record<string, string> = {};
  for (const objetivo of objetivos) {
    const item = estado[objetivo.id];
    if (!item?.marcado) continue;
    const erro = validarMedida(objetivo.config, item.valor);
    if (erro) erros[objetivo.id] = erro;
    else medidas.push({ objetivo_id: objetivo.id, valor: Number(item.valor.replace(",", ".")) });
  }
  return { medidas, erros };
}

/** "Objetivos trabalhados" (protótipo registrar-sessao.html): marcar e registrar a medida de cada um. */
export function ObjetivosSessao({
  objetivos,
  estado,
  aoMudar,
  erros,
}: {
  objetivos: readonly ObjetivoSessao[];
  estado: EstadoMedidas;
  aoMudar: (estado: EstadoMedidas) => void;
  erros: Record<string, string>;
}) {
  function alterar(id: string, parte: Partial<EstadoMedidas[string]>) {
    const atual = estado[id] ?? { marcado: false, valor: "" };
    aoMudar({ ...estado, [id]: { ...atual, ...parte } });
  }

  return (
    <fieldset className="m-0 grid gap-3 border-0 p-0">
      <legend className="mb-1 text-[1.0625rem] font-forte">Objetivos trabalhados</legend>
      <p className="text-pequeno text-texto-suave">
        Objetivos em andamento do plano vigente. Marque os trabalhados hoje e registre a medida
        definida em cada um.
      </p>
      {objetivos.map((objetivo) => {
        const item = estado[objetivo.id] ?? { marcado: false, valor: "" };
        return (
          <div
            key={objetivo.id}
            className={cn(
              "grid gap-3 rounded-controle border border-borda p-4",
              item.marcado ? "bg-superficie" : "bg-superficie-2",
            )}
          >
            <CaixaMarcacao
              rotulo={objetivo.descricao}
              ajuda={[descricaoMedida(objetivo.config), objetivo.detalhe]
                .filter(Boolean)
                .join(" · ")}
              checked={item.marcado}
              onChange={(evento) => alterar(objetivo.id, { marcado: evento.target.checked })}
            />
            {item.marcado ? (
              <div className="pl-8">
                <EntradaMedida
                  config={objetivo.config}
                  objetivo={objetivo.descricao}
                  valor={item.valor}
                  aoMudar={(valor) => alterar(objetivo.id, { valor })}
                  erro={erros[objetivo.id]}
                />
              </div>
            ) : null}
          </div>
        );
      })}
    </fieldset>
  );
}
