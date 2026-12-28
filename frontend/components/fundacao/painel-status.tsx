import type { ComponentProps } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Selo } from "@/components/ui/selo";
import { TEMPO_LIMITE_MS, type ResultadoProntidao } from "@/lib/saude";

type PropsSelo = ComponentProps<typeof Selo>;

const SELO_OK = { variante: "ok", icone: "check" } as const satisfies PropsSelo;
const SELO_ERRO = { variante: "erro", icone: "x" } as const satisfies PropsSelo;

const MOTIVO_API: Record<Extract<ResultadoProntidao, { api: "erro" }>["motivo"], string> = {
  "tempo-esgotado": `A API não respondeu em ${TEMPO_LIMITE_MS / 1000} segundos.`,
  "sem-conexao": "Não foi possível conectar à API.",
  "resposta-inesperada": "A API respondeu fora do formato combinado.",
};

/** Cartão com o estado da API e do banco de dados, a partir de `GET /v1/saude/pronto`. */
export function PainelStatus({ resultado }: { resultado: ResultadoProntidao }) {
  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-status">
        <TituloCartao id="titulo-status">API e banco de dados</TituloCartao>
        <dl className="mb-5 grid gap-3 desktop:grid-cols-2">
          <div className="grid gap-1">
            <dt className="text-pequeno font-semibold text-texto-suave">API</dt>
            <dd>
              {resultado.api === "ok" ? (
                <Selo {...SELO_OK}>No ar</Selo>
              ) : (
                <Selo {...SELO_ERRO}>Fora do ar</Selo>
              )}
            </dd>
          </div>
          <div className="grid gap-1">
            <dt className="text-pequeno font-semibold text-texto-suave">Banco de dados</dt>
            <dd>
              {resultado.api === "erro" ? (
                <Selo variante="neutro" icone="falta">
                  Não verificado
                </Selo>
              ) : resultado.banco === "ok" ? (
                <Selo {...SELO_OK}>Conectado</Selo>
              ) : (
                <Selo {...SELO_ERRO}>Indisponível</Selo>
              )}
            </dd>
          </div>
        </dl>
        {resultado.api === "erro" ? (
          <Aviso variante="erro" titulo="API fora do ar">
            <p>
              {MOTIVO_API[resultado.motivo]} Confira se ela está em execução (no ambiente local,{" "}
              <code>docker compose up</code>).
            </p>
          </Aviso>
        ) : resultado.banco === "erro" ? (
          <Aviso variante="erro" titulo="Banco de dados indisponível">
            <p>A API está no ar, mas não conseguiu usar o banco: {resultado.detalhe}</p>
          </Aviso>
        ) : (
          <Aviso variante="ok" titulo="Tudo certo">
            <p>A API respondeu e o banco de dados aceitou a consulta de teste.</p>
          </Aviso>
        )}
      </section>
    </Cartao>
  );
}
