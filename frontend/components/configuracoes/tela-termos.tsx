"use client";

import { useCallback, useState, type FormEvent } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import type { Esquemas, Termo } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarDataHora, NOME_FINALIDADE } from "@/lib/formatos";
import { textoDe } from "@/lib/validacao";

type Finalidade = Esquemas["TermoEntrada"]["finalidade"];
const FINALIDADES: readonly Finalidade[] = ["atendimento_e_prontuario", "portal_responsaveis"];

/** Próxima versão sugerida: soma 1 ao último número ("1.2" → "1.3"; sem versão, "1"). */
function proximaVersao(atual: string | undefined): string {
  if (!atual) return "1";
  const partes = atual.split(".").map(Number);
  partes[partes.length - 1] = (partes.at(-1) ?? 0) + 1;
  return partes.join(".");
}

/**
 * Configurações > Termos (gestor): versões publicadas de cada termo de consentimento.
 * Publicar uma versão nova marca a anterior como substituída; o texto não muda depois.
 */
export function TelaTermos() {
  const { cliente } = useSessao();
  const termos = useRecurso<readonly Termo[]>(
    useCallback(
      (signal: AbortSignal) =>
        cliente.get("/termos-consentimento", { signal }).then(({ dados }) => dados),
      [cliente],
    ),
  );
  const [finalidade, setFinalidade] = useState<Finalidade>("atendimento_e_prontuario");
  const [sucesso, setSucesso] = useState<string>();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "finalidade" | "versao" | "texto"
  >();
  const lista = termos.dados ?? [];
  const vigente = lista.find((t) => t.finalidade === finalidade && !t.substituido_em);

  function publicar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const versao = textoDe(dados, "versao");
    const texto = textoDe(dados, "texto");
    setSucesso(undefined);
    void executar(
      {
        versao: !versao
          ? "Informe a versão."
          : /^[0-9]+(\.[0-9]+)*$/.test(versao)
            ? undefined
            : "Use números separados por ponto, como 1 ou 1.2.",
        texto: !texto
          ? "Cole o texto do termo."
          : texto.length < 50
            ? "O texto do termo precisa ter pelo menos 50 caracteres."
            : undefined,
      },
      async () => {
        const termo = await cliente.post("/termos-consentimento", {
          corpo: { finalidade, versao, texto },
        });
        termos.recarregar();
        formulario.reset();
        setSucesso(
          `Versão ${termo.versao} de “${NOME_FINALIDADE[termo.finalidade]}” publicada. As versões anteriores ficam guardadas.`,
        );
      },
    );
  }

  return (
    <div className="grid gap-6">
      <div>
        <h1>Termos de consentimento</h1>
        <p className="mt-1 text-texto-suave">
          O texto que o representante legal assina. Cada versão publicada fica registrada, com a
          data e o resumo (hash) do texto, para provar o que foi consentido.
        </p>
      </div>

      <Cartao asChild>
        <section aria-labelledby="titulo-publicar">
          <TituloCartao id="titulo-publicar">Publicar nova versão</TituloCartao>
          <form
            ref={formulario}
            noValidate
            onSubmit={publicar}
            className="grid items-start gap-5 desktop:grid-cols-2"
          >
            <Selecao
              name="finalidade"
              rotulo="Termo"
              value={finalidade}
              onChange={(e) => setFinalidade(e.target.value as Finalidade)}
              erro={erros.finalidade}
            >
              {FINALIDADES.map((f) => (
                <option key={f} value={f}>
                  {NOME_FINALIDADE[f]}
                </option>
              ))}
            </Selecao>
            <Campo
              key={`${finalidade}-${vigente?.versao ?? ""}`}
              name="versao"
              rotulo="Versão"
              autoComplete="off"
              inputMode="decimal"
              defaultValue={proximaVersao(vigente?.versao)}
              ajuda={
                vigente
                  ? `Versão vigente: ${vigente.versao}.`
                  : "Ainda não há versão publicada deste termo."
              }
              erro={erros.versao}
            />
            <div className="desktop:col-span-2">
              <AreaTexto
                name="texto"
                rotulo="Texto do termo"
                rows={8}
                ajuda="Mínimo de 50 caracteres. Depois de publicado, o texto não pode ser alterado: publique outra versão."
                erro={erros.texto}
              />
            </div>
            <div className="grid gap-3 desktop:col-span-2">
              {erroEnvio ? (
                <Aviso variante="atencao" role="alert">
                  <p>{erroEnvio}</p>
                </Aviso>
              ) : null}
              {sucesso ? (
                <Aviso variante="ok" role="status">
                  <p>{sucesso}</p>
                </Aviso>
              ) : null}
              <Botao type="submit" disabled={enviando} className="w-fit">
                {enviando ? "Publicando…" : "Publicar versão"}
              </Botao>
            </div>
          </form>
        </section>
      </Cartao>

      <Cartao asChild>
        <section aria-labelledby="titulo-versoes">
          <TituloCartao id="titulo-versoes">Versões publicadas</TituloCartao>
          {termos.erro ? (
            <Aviso variante="atencao" role="alert">
              <p>{termos.erro}</p>
            </Aviso>
          ) : null}
          {termos.carregando && !termos.dados ? (
            <p role="status" className="text-texto-suave">
              Carregando termos…
            </p>
          ) : null}
          {termos.dados && lista.length === 0 ? (
            <EstadoVazio icone="documento">Nenhum termo publicado ainda.</EstadoVazio>
          ) : null}
          {lista.length > 0 ? (
            <ul className="m-0 grid list-none gap-3 p-0">
              {lista.map((t) => (
                <li key={t.id} className="rounded-controle border border-borda p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-forte">
                      {NOME_FINALIDADE[t.finalidade] ?? t.finalidade} · versão {t.versao}
                    </span>
                    {t.substituido_em ? (
                      <Selo variante="neutro">
                        Substituída em {formatarDataHora(t.substituido_em)}
                      </Selo>
                    ) : (
                      <Selo variante="ok" icone="check">
                        Vigente
                      </Selo>
                    )}
                  </div>
                  <p className="mt-1 text-pequeno text-texto-suave">
                    Publicada em {formatarDataHora(t.publicado_em)} · resumo SHA-256{" "}
                    <span className="font-mono break-all">{t.texto_sha256.slice(0, 16)}…</span>
                  </p>
                  <details className="mt-2">
                    <summary className="cursor-pointer font-semibold text-acento-forte">
                      Ler o texto
                    </summary>
                    <p className="mt-2 whitespace-pre-line">{t.texto}</p>
                  </details>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      </Cartao>
    </div>
  );
}
