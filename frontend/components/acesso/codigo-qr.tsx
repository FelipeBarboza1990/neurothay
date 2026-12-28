import { useMemo } from "react";
import { encode } from "uqr";

/**
 * QR code desenhado no navegador a partir do texto (a URI `otpauth://` do 2FA nunca sai
 * do aparelho para um serviço de terceiros). Cada módulo escuro vira um trecho de `path`.
 */
export function CodigoQr({ valor, rotulo }: { valor: string; rotulo: string }) {
  const { tamanho, caminho } = useMemo(() => {
    const { data } = encode(valor, { ecc: "M", border: 2 });
    const trechos: string[] = [];
    data.forEach((linha, y) =>
      linha.forEach((escuro, x) => {
        if (escuro) trechos.push(`M${x} ${y}h1v1h-1z`);
      }),
    );
    return { tamanho: data.length, caminho: trechos.join("") };
  }, [valor]);

  return (
    <svg
      role="img"
      aria-label={rotulo}
      viewBox={`0 0 ${tamanho} ${tamanho}`}
      shapeRendering="crispEdges"
      className="bg-white size-[200px] rounded-controle border border-borda"
    >
      <path d={caminho} fill="#000" />
    </svg>
  );
}
