"use client";

import { useCallback, useState } from "react";

import { CabecalhoPortal, useCriancaPortal } from "@/components/portal/contexto-crianca";
import { type ComunicadoRecebido, nomeCurto } from "@/components/portal/textos";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Cartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Selo } from "@/components/ui/selo";
import { mensagemDeErro } from "@/lib/api/erros";
import { usePaginado } from "@/lib/api/use-paginado";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarDataHora } from "@/lib/formatos";

/** Comunicados da clínica para a família (protótipo portal/comunicados.html), com "lido". */
export function TelaComunicadosPortal() {
  const { cliente } = useSessao();
  const { criancas } = useCriancaPortal();
  const lista = usePaginado<ComunicadoRecebido>(
    useCallback(
      (cursor: string | undefined, signal: AbortSignal) =>
        cliente.get("/portal/comunicados", { consulta: { cursor }, signal }),
      [cliente],
    ),
  );

  return (
    <>
      <CabecalhoPortal
        trilha="Comunicados"
        titulo="Comunicados"
        subtitulo="Avisos da clínica para a família."
      />
      {lista.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{lista.erro}</p>
        </Aviso>
      ) : null}
      {lista.carregando && lista.itens.length === 0 ? (
        <p role="status" className="text-texto-suave">
          Carregando os comunicados…
        </p>
      ) : null}
      {!lista.carregando && !lista.erro && lista.itens.length === 0 ? (
        <EstadoVazio icone="mensagem">Nenhum comunicado por enquanto.</EstadoVazio>
      ) : null}
      {lista.itens.map((c) => {
        const crianca = criancas.find((x) => x.id === c.crianca_id);
        return (
          <ItemComunicado
            key={c.id}
            comunicado={c}
            sobre={crianca ? nomeCurto(crianca) : undefined}
            aoLer={lista.atualizarItem}
          />
        );
      })}
      {lista.temMais ? (
        <Botao variante="secundario" onClick={lista.carregarMais} disabled={lista.carregando}>
          Ver comunicados anteriores
        </Botao>
      ) : null}
    </>
  );
}

function ItemComunicado({
  comunicado: c,
  sobre,
  aoLer,
}: {
  comunicado: ComunicadoRecebido;
  sobre: string | undefined;
  aoLer: (comunicado: ComunicadoRecebido) => void;
}) {
  const { cliente } = useSessao();
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string>();
  const lido = Boolean(c.lido_em);

  async function marcarLido() {
    setEnviando(true);
    setErro(undefined);
    try {
      await cliente.post("/portal/comunicados/{id}/lido", { caminho: { id: c.id } });
      aoLer({ ...c, lido_em: new Date().toISOString() });
    } catch (falha) {
      setErro(mensagemDeErro(falha));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <Cartao asChild className="grid gap-2 p-[1.15rem]">
      <article aria-labelledby={`comunicado-${c.id}`}>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h2 id={`comunicado-${c.id}`} className="m-0 text-[1.125rem]">
            {c.titulo}
          </h2>
          {lido ? null : (
            <Selo variante="acento" icone="info">
              Não lido
            </Selo>
          )}
        </div>
        <p className="text-pequeno text-texto-suave">
          {formatarDataHora(c.publicado_em)}
          {sobre ? ` · sobre ${sobre}` : ""}
        </p>
        <p className="whitespace-pre-line">{c.corpo}</p>
        {lido ? (
          <p className="text-pequeno text-texto-suave">Lido em {formatarDataHora(c.lido_em)}</p>
        ) : (
          <div className="grid justify-items-start gap-2">
            <Botao
              variante="secundario"
              tamanho="pequeno"
              onClick={marcarLido}
              disabled={enviando}
              aria-label={`Marcar como lido: ${c.titulo}`}
            >
              Marcar como lido
            </Botao>
            {erro ? (
              <p role="alert" className="text-pequeno font-semibold text-erro">
                {erro}
              </p>
            ) : null}
          </div>
        )}
      </article>
    </Cartao>
  );
}
