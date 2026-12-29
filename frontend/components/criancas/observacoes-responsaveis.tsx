"use client";

import { useCallback } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import type { Observacao } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData } from "@/lib/formatos";

/** Observações que os responsáveis registraram no portal (só leitura para a equipe). */
export function ObservacoesResponsaveis({ criancaId }: { criancaId: string }) {
  const { cliente } = useSessao();
  const lista = usePaginado<Observacao>(
    useCallback(
      (cursor: string | undefined, signal: AbortSignal) =>
        cliente.get("/criancas/{id}/observacoes-responsaveis", {
          caminho: { id: criancaId },
          consulta: { limite: 10, cursor },
          signal,
        }),
      [cliente, criancaId],
    ),
  );
  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-obs-responsaveis" className="grid content-start gap-4">
        <div>
          <TituloCartao id="titulo-obs-responsaveis" className="mb-1">
            Observações dos responsáveis
          </TituloCartao>
          <p className="text-texto-suave">Registradas pela família no portal.</p>
        </div>
        {lista.erro ? (
          <Aviso variante="atencao" role="alert">
            <p>{lista.erro}</p>
          </Aviso>
        ) : null}
        {!lista.carregando && lista.itens.length === 0 && !lista.erro ? (
          <EstadoVazio icone="mensagem">Nenhuma observação da família ainda.</EstadoVazio>
        ) : null}
        {lista.itens.length > 0 ? (
          <ul className="m-0 grid list-none gap-0 p-0">
            {lista.itens.map((o) => (
              <li key={o.id} className="grid gap-1 border-b border-borda py-3 last:border-b-0">
                <p className="text-pequeno text-texto-suave">
                  {formatarData(o.data_referencia)} · {o.autor.nome}
                </p>
                <p className="whitespace-pre-line">{o.texto}</p>
              </li>
            ))}
          </ul>
        ) : null}
        {lista.carregando ? (
          <p role="status" className="text-texto-suave">
            Carregando as observações…
          </p>
        ) : null}
        {lista.temMais && !lista.carregando ? (
          <Botao variante="secundario" className="w-fit" onClick={lista.carregarMais}>
            Carregar mais observações
          </Botao>
        ) : null}
      </section>
    </Cartao>
  );
}
