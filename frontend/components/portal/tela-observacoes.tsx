"use client";

import { useCallback, useState, type FormEvent } from "react";

import { CabecalhoPortal, ComCrianca } from "@/components/portal/contexto-crianca";
import { type CriancaPortal, nomeCurto, type Observacao } from "@/components/portal/textos";
import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone } from "@/components/ui/icone";
import { Selo } from "@/components/ui/selo";
import { errosPorCampo, mensagemDeErro } from "@/lib/api/erros";
import { usePaginado } from "@/lib/api/use-paginado";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData } from "@/lib/formatos";

/** Observações da família para a equipe (protótipo portal/observacoes.html). */
export function TelaObservacoesPortal() {
  return (
    <ComCrianca>
      {(crianca) => (
        <>
          <CabecalhoPortal
            trilha="Minhas observações"
            titulo="Minhas observações"
            subtitulo="Conte para a equipe o que você percebeu em casa."
          />
          <Observacoes crianca={crianca} />
        </>
      )}
    </ComCrianca>
  );
}

function Observacoes({ crianca }: { crianca: CriancaPortal }) {
  const { cliente } = useSessao();
  const nome = nomeCurto(crianca);
  const [texto, setTexto] = useState("");
  const [erro, setErro] = useState<string>();
  const [enviando, setEnviando] = useState(false);
  const [enviada, setEnviada] = useState(false);
  const [retirar, setRetirar] = useState<Observacao | null>(null);
  const lista = usePaginado<Observacao>(
    useCallback(
      (cursor: string | undefined, signal: AbortSignal) =>
        cliente.get("/portal/criancas/{id}/observacoes", {
          caminho: { id: crianca.id },
          consulta: { cursor },
          signal,
        }),
      [cliente, crianca.id],
    ),
  );

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (enviando) return;
    const valor = texto.trim();
    if (valor.length < 2) {
      setErro("Escreva a observação antes de enviar.");
      return;
    }
    setEnviando(true);
    setErro(undefined);
    setEnviada(false);
    try {
      await cliente.post("/portal/criancas/{id}/observacoes", {
        caminho: { id: crianca.id },
        corpo: { texto: valor },
      });
      setTexto("");
      setEnviada(true);
      lista.recarregar();
    } catch (falha) {
      setErro(errosPorCampo(falha).texto ?? mensagemDeErro(falha));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <Cartao asChild className="grid gap-4 p-[1.15rem]">
        <form noValidate onSubmit={enviar} aria-label="Nova observação">
          <AreaTexto
            rotulo="O que você observou?"
            ajuda="Por exemplo: uma palavra nova, uma situação difícil, mudanças no sono ou na alimentação."
            rows={5}
            maxLength={5000}
            value={texto}
            onChange={(evento) => setTexto(evento.target.value)}
            erro={erro}
          />
          <Botao type="submit" bloco disabled={enviando}>
            <Icone nome="enviar" />
            {enviando ? "Enviando…" : "Enviar observação"}
          </Botao>
          <p className="text-pequeno text-texto-suave">
            Só a equipe de {nome} lê as observações. Em caso de urgência, ligue para a clínica.
          </p>
        </form>
      </Cartao>
      <div aria-live="polite">
        {enviada ? (
          <Aviso variante="ok" role="status">
            <p>Observação enviada para a equipe de {nome}.</p>
          </Aviso>
        ) : null}
      </div>

      <Cartao asChild className="p-[1.15rem]">
        <section aria-labelledby="titulo-enviadas">
          <TituloCartao id="titulo-enviadas">Enviadas</TituloCartao>
          {lista.erro ? (
            <Aviso variante="atencao" role="alert">
              <p>{lista.erro}</p>
            </Aviso>
          ) : null}
          {lista.carregando && lista.itens.length === 0 ? (
            <p role="status" className="text-texto-suave">
              Carregando…
            </p>
          ) : null}
          {!lista.carregando && !lista.erro && lista.itens.length === 0 ? (
            <EstadoVazio icone="registrar">Você ainda não enviou observações.</EstadoVazio>
          ) : null}
          <ul className="m-0 grid list-none gap-0 p-0">
            {lista.itens.map((o) => (
              <li key={o.id} className="grid gap-1 border-t border-borda py-3 first:border-t-0">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-pequeno text-texto-suave">
                    {formatarData(o.data_referencia)} · {o.autor.nome}
                  </p>
                  {o.invalidada_em ? <Selo variante="neutro">Retirada</Selo> : null}
                </div>
                <p
                  className={
                    o.invalidada_em ? "whitespace-pre-line text-texto-suave" : "whitespace-pre-line"
                  }
                >
                  {o.texto}
                </p>
                {o.invalidada_em ? null : (
                  <Botao
                    variante="texto"
                    tamanho="pequeno"
                    className="justify-self-start"
                    onClick={() => setRetirar(o)}
                    aria-label={`Retirar a observação de ${formatarData(o.data_referencia)}`}
                  >
                    Retirar
                  </Botao>
                )}
              </li>
            ))}
          </ul>
          {lista.temMais ? (
            <Botao variante="secundario" onClick={lista.carregarMais} disabled={lista.carregando}>
              Ver mais
            </Botao>
          ) : null}
        </section>
      </Cartao>

      <DialogoConfirmacao
        aberto={retirar !== null}
        titulo="Retirar observação?"
        descricao="Ela deixa de aparecer para a equipe. Se quiser, você pode enviar outra depois."
        rotuloConfirmar="Retirar"
        aoFechar={() => setRetirar(null)}
        aoConfirmar={async () => {
          if (!retirar) return;
          await cliente.delete("/portal/observacoes/{id}", { caminho: { id: retirar.id } });
          setRetirar(null);
          setEnviada(false);
          lista.recarregar();
        }}
      />
    </>
  );
}
