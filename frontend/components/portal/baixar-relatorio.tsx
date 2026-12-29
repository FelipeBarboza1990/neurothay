"use client";

import { useState } from "react";

import { abrirArquivo } from "@/components/portal/abrir-arquivo";
import type { RelatorioResumo } from "@/lib/api/tipos";
import { Botao } from "@/components/ui/botao";
import { Icone } from "@/components/ui/icone";
import { mensagemDeErro } from "@/lib/api/erros";
import { useSessao } from "@/lib/autenticacao/sessao";

/**
 * "Baixar PDF" de um relatório liberado: pede a URL assinada na hora do toque (ela vale
 * poucos minutos) e abre o arquivo. Nada fica guardado no aparelho além do download.
 */
export function BaixarRelatorio({ relatorio }: { relatorio: RelatorioResumo }) {
  const { cliente } = useSessao();
  const [buscando, setBuscando] = useState(false);
  const [erro, setErro] = useState<string>();

  if (!relatorio.pdf_disponivel) {
    return <p className="text-pequeno text-texto-suave">O PDF está sendo preparado.</p>;
  }

  async function baixar() {
    setBuscando(true);
    setErro(undefined);
    try {
      const assinada = await cliente.get("/portal/relatorios/{id}/pdf", {
        caminho: { id: relatorio.id },
      });
      abrirArquivo(assinada.url);
    } catch (falha) {
      setErro(mensagemDeErro(falha));
    } finally {
      setBuscando(false);
    }
  }

  return (
    <div className="grid justify-items-start gap-2">
      <Botao
        variante="secundario"
        tamanho="pequeno"
        onClick={baixar}
        disabled={buscando}
        aria-label={`Baixar PDF: ${relatorio.titulo}`}
      >
        <Icone nome="baixar" />
        {buscando ? "Preparando…" : "Baixar PDF"}
      </Botao>
      {erro ? (
        <p role="alert" className="text-pequeno font-semibold text-erro">
          {erro}
        </p>
      ) : null}
    </div>
  );
}
