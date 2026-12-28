import type { ReactNode } from "react";

/** Lista de definição do protótipo (`.definicao`): rótulo à esquerda, valor à direita. */
export function Definicoes({ itens }: { itens: readonly (readonly [string, ReactNode])[] }) {
  return (
    <dl className="m-0 grid grid-cols-1 gap-x-4 gap-y-[0.15rem] desktop:grid-cols-[11rem_minmax(0,1fr)] desktop:gap-y-[0.6rem]">
      {itens.map(([rotulo, valor]) => (
        <div key={rotulo} className="contents">
          <dt className="font-semibold text-texto-suave">{rotulo}</dt>
          <dd className="m-0 mb-[0.6rem] desktop:mb-0">{valor}</dd>
        </div>
      ))}
    </dl>
  );
}
