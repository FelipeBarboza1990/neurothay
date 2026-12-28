import { Tabela, Td, Th } from "@/components/ui/tabela";

export type Serie = { nome: string; cor: string; valores: readonly number[] };

const NUMERO = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const PORCENTO = new Intl.NumberFormat("pt-BR", { style: "percent", maximumFractionDigits: 0 });

/** Fração (0..1) em porcentagem: `0,78` → `78%`. */
export function porcentagem(fracao: number): string {
  return PORCENTO.format(fracao);
}

/** Marcas do eixo: até 5 valores "redondos" de 0 ao máximo. */
function marcas(maximo: number): number[] {
  if (maximo <= 0) return [0, 1];
  const bruto = maximo / 4;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 5, 10].map((m) => m * potencia).find((p) => p >= bruto) ?? bruto;
  const topo = Math.ceil(maximo / passo) * passo;
  return Array.from({ length: Math.round(topo / passo) + 1 }, (_, i) => i * passo);
}

/**
 * Barras empilhadas em SVG (protótipo: `NC.grafico`, tipo "barras"). O desenho é decorativo para o
 * leitor de tela: ele lê a descrição (`role="img"`) e a tabela com os mesmos dados.
 */
export function GraficoBarras({
  descricao,
  rotulos,
  series,
  rotuloEixo,
}: {
  descricao: string;
  rotulos: readonly string[];
  series: readonly Serie[];
  rotuloEixo: string;
}) {
  const largura = 640;
  const altura = 240;
  const m = { t: 22, r: 12, b: 34, l: 40 };
  const totais = rotulos.map((_, i) => series.reduce((soma, s) => soma + (s.valores[i] ?? 0), 0));
  const eixo = marcas(Math.max(0, ...totais));
  const maximo = eixo.at(-1) ?? 1;
  const iw = largura - m.l - m.r;
  const ih = altura - m.t - m.b;
  const passo = iw / Math.max(1, rotulos.length);
  const barra = Math.min(passo * 0.62, 56);
  const x = (i: number) => m.l + passo * (i + 0.5);
  const y = (v: number) => m.t + ih - (v / maximo) * ih;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-3">
      <ul aria-hidden="true" className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-mini">
        {series.map((s) => (
          <li key={s.nome} className="flex items-center gap-2">
            <span className="inline-block size-3 rounded-[3px]" style={{ background: s.cor }} />
            {s.nome}
          </li>
        ))}
      </ul>
      <div role="img" aria-label={descricao}>
        <svg
          viewBox={`0 0 ${largura} ${altura}`}
          className="block h-auto w-full"
          aria-hidden="true"
          focusable="false"
        >
          {eixo.map((t) => (
            <g key={t}>
              <line x1={m.l} x2={largura - m.r} y1={y(t)} y2={y(t)} stroke="var(--borda)" />
              <text
                x={m.l - 8}
                y={y(t) + 4}
                textAnchor="end"
                fontSize={12}
                fill="var(--texto-suave)"
              >
                {NUMERO.format(t)}
              </text>
            </g>
          ))}
          {rotulos.map((r, i) => {
            let base = 0;
            return (
              <g key={r}>
                {series.map((s) => {
                  const v = s.valores[i] ?? 0;
                  if (!v) return null;
                  const ret = (
                    <rect
                      key={s.nome}
                      x={x(i) - barra / 2}
                      y={y(base + v)}
                      width={barra}
                      height={y(base) - y(base + v)}
                      fill={s.cor}
                      stroke="#fff"
                    />
                  );
                  base += v;
                  return ret;
                })}
                {totais[i] ? (
                  <text
                    x={x(i)}
                    y={y(totais[i] ?? 0) - 6}
                    textAnchor="middle"
                    fontSize={12}
                    fontWeight={650}
                    fill="var(--texto)"
                  >
                    {NUMERO.format(totais[i] ?? 0)}
                  </text>
                ) : null}
                <text
                  x={x(i)}
                  y={altura - 10}
                  textAnchor="middle"
                  fontSize={rotulos.length > 10 ? 10 : 12}
                  fill="var(--texto-suave)"
                >
                  {r}
                </text>
              </g>
            );
          })}
          <line x1={m.l} x2={largura - m.r} y1={y(0)} y2={y(0)} stroke="var(--borda-forte)" />
        </svg>
      </div>
      <details>
        <summary className="cursor-pointer font-semibold text-acento-forte">
          Ver dados em tabela
        </summary>
        <div className="mt-2">
          <Tabela rotulo={descricao} className="min-w-0">
            <thead>
              <tr>
                <Th>{rotuloEixo}</Th>
                {series.map((s) => (
                  <Th key={s.nome} className="text-right">
                    {s.nome}
                  </Th>
                ))}
                <Th className="text-right">Total</Th>
              </tr>
            </thead>
            <tbody>
              {rotulos.map((r, i) => (
                <tr key={r}>
                  <Th scope="row" className="bg-transparent font-semibold text-texto">
                    {r}
                  </Th>
                  {series.map((s) => (
                    <Td key={s.nome} className="text-right tabular-nums">
                      {NUMERO.format(s.valores[i] ?? 0)}
                    </Td>
                  ))}
                  <Td className="text-right tabular-nums">{NUMERO.format(totais[i] ?? 0)}</Td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </div>
      </details>
    </div>
  );
}

/** Barras horizontais com o valor escrito ao lado (protótipo: `.barras-h`). */
export function BarrasHorizontais({
  itens,
  rotulo,
}: {
  itens: readonly { nome: string; detalhe?: string; fracao: number }[];
  rotulo: string;
}) {
  return (
    <ul aria-label={rotulo} className="m-0 grid list-none gap-[0.85rem] p-0">
      {itens.map((item) => (
        <li
          key={item.nome}
          className="grid grid-cols-[minmax(0,1fr)_3.5rem] items-center gap-x-3 gap-y-1"
        >
          <span className="col-span-2 flex justify-between gap-2 text-pequeno">
            <span>{item.nome}</span>
            {item.detalhe ? <span className="text-texto-suave">{item.detalhe}</span> : null}
          </span>
          <span
            aria-hidden="true"
            className="block h-[10px] overflow-hidden rounded-full bg-neutro-suave"
          >
            <span
              className="block h-full rounded-full bg-acento"
              style={{ width: `${Math.min(100, Math.round(item.fracao * 100))}%` }}
            />
          </span>
          <span className="text-right font-forte tabular-nums">{porcentagem(item.fracao)}</span>
        </li>
      ))}
    </ul>
  );
}
