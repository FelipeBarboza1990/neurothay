"use client";

import { useCallback, useState, type FormEvent } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selo } from "@/components/ui/selo";
import { meuProfissionalId } from "@/lib/agenda";
import type { Observacao } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, formatarDataHora, hojeIso, NOME_PROFISSAO } from "@/lib/formatos";
import { textoDe } from "@/lib/validacao";

/** Observações dos profissionais sobre a criança: lista, registro e invalidação pelo autor. */
export function ObservacoesProfissionais({ criancaId }: { criancaId: string }) {
  const { cliente, sessao } = useSessao();
  const proprio = meuProfissionalId(sessao);
  const lista = usePaginado<Observacao>(
    useCallback(
      (cursor: string | undefined, signal: AbortSignal) =>
        cliente.get("/criancas/{id}/observacoes-profissionais", {
          caminho: { id: criancaId },
          consulta: { limite: 10, cursor },
          signal,
        }),
      [cliente, criancaId],
    ),
  );
  const [nova, setNova] = useState(false);
  const [invalidando, setInvalidando] = useState<Observacao | null>(null);
  const [aviso, setAviso] = useState<string>();

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-observacoes" className="grid gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <TituloCartao id="titulo-observacoes" className="mb-0">
            Observações dos profissionais
          </TituloCartao>
          <Botao variante="secundario" onClick={() => setNova(true)}>
            Nova observação
          </Botao>
        </div>
        {aviso ? (
          <Aviso variante="ok" role="status">
            <p>{aviso}</p>
          </Aviso>
        ) : null}
        {lista.erro ? (
          <Aviso variante="atencao" role="alert">
            <p>{lista.erro}</p>
          </Aviso>
        ) : null}
        {!lista.carregando && lista.itens.length === 0 && !lista.erro ? (
          <EstadoVazio icone="mensagem">Nenhuma observação registrada.</EstadoVazio>
        ) : null}
        {lista.itens.length > 0 ? (
          <ul className="m-0 grid list-none gap-0 p-0">
            {lista.itens.map((o) => {
              const autor = proprio !== null && o.autor.profissional_id === proprio;
              return (
                <li key={o.id} className="grid gap-1 border-b border-borda py-3 last:border-b-0">
                  <p className="flex flex-wrap items-center gap-2 text-pequeno text-texto-suave">
                    {formatarData(o.data_referencia)} · {o.autor.nome}
                    {o.autor.profissao
                      ? ` (${NOME_PROFISSAO[o.autor.profissao] ?? o.autor.profissao})`
                      : ""}
                    {o.invalidada_em ? (
                      <Selo variante="erro" icone="x">
                        Invalidada em {formatarDataHora(o.invalidada_em)}
                      </Selo>
                    ) : null}
                  </p>
                  <p
                    className={
                      o.invalidada_em
                        ? "whitespace-pre-line text-texto-suave line-through"
                        : "whitespace-pre-line"
                    }
                  >
                    {o.texto}
                  </p>
                  {autor && !o.invalidada_em ? (
                    <Botao
                      tamanho="pequeno"
                      variante="texto"
                      className="w-fit px-0"
                      onClick={() => setInvalidando(o)}
                    >
                      Invalidar{" "}
                      <span className="sr-only">
                        observação de {formatarData(o.data_referencia)}
                      </span>
                    </Botao>
                  ) : null}
                </li>
              );
            })}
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
        <Dialogo aberto={nova} titulo="Nova observação" aoFechar={() => setNova(false)}>
          {nova ? (
            <FormularioObservacao
              criancaId={criancaId}
              aoCancelar={() => setNova(false)}
              aoSalvar={() => {
                setNova(false);
                setAviso("Observação registrada.");
                lista.recarregar();
              }}
            />
          ) : null}
        </Dialogo>
        <Dialogo
          aberto={invalidando !== null}
          titulo="Invalidar observação"
          papel="alertdialog"
          aoFechar={() => setInvalidando(null)}
        >
          {invalidando ? (
            <FormularioInvalidar
              observacao={invalidando}
              aoCancelar={() => setInvalidando(null)}
              aoSalvar={(o) => {
                setInvalidando(null);
                lista.atualizarItem(o);
                setAviso("Observação invalidada. Ela continua no histórico, marcada.");
              }}
            />
          ) : null}
        </Dialogo>
      </section>
    </Cartao>
  );
}

function FormularioObservacao({
  criancaId,
  aoSalvar,
  aoCancelar,
}: {
  criancaId: string;
  aoSalvar: () => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "texto" | "data_referencia"
  >();
  const hoje = hojeIso();
  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const texto = textoDe(dados, "texto");
    const data = textoDe(dados, "data_referencia");
    void executar(
      {
        texto: texto.length < 2 ? "Escreva a observação." : undefined,
        data_referencia: data > hoje ? "A data não pode estar no futuro." : undefined,
      },
      async () => {
        await cliente.post("/criancas/{id}/observacoes-profissionais", {
          caminho: { id: criancaId },
          corpo: { texto, ...(data ? { data_referencia: data } : {}) },
        });
        aoSalvar();
      },
    );
  }
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <AreaTexto
        name="texto"
        rotulo="Observação"
        ajuda="Visível só para a equipe da criança."
        maxLength={5000}
        rows={5}
        erro={erros.texto}
      />
      <Campo
        name="data_referencia"
        type="date"
        rotulo="Data de referência"
        max={hoje}
        defaultValue={hoje}
        erro={erros.data_referencia}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Registrar observação"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

function FormularioInvalidar({
  observacao,
  aoSalvar,
  aoCancelar,
}: {
  observacao: Observacao;
  aoSalvar: (observacao: Observacao) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<"motivo">();
  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const motivo = textoDe(new FormData(evento.currentTarget), "motivo");
    void executar(
      { motivo: motivo.length < 5 ? "Explique o motivo (pelo menos 5 caracteres)." : undefined },
      async () => {
        aoSalvar(
          await cliente.post("/observacoes-profissionais/{id}/invalidar", {
            caminho: { id: observacao.id },
            corpo: { motivo },
          }),
        );
      },
    );
  }
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <p>A observação não é apagada: ela fica no histórico, marcada como invalidada.</p>
      <AreaTexto name="motivo" rotulo="Motivo" maxLength={1000} erro={erros.motivo} />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Invalidar observação"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
