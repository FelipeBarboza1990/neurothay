"use client";

import { useCallback, useState, type FormEvent } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { Campo } from "@/components/ui/campo";
import { Cartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Icone } from "@/components/ui/icone";
import { Selo } from "@/components/ui/selo";
import { listarTodos } from "@/lib/api/listar-todos";
import type { Comunicado, ComunicadoEntrada, Crianca } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarDataHora } from "@/lib/formatos";
import { textoDe } from "@/lib/validacao";

/**
 * Comunicados da clínica aos responsáveis (gestor e recepção): rascunho, publicação para
 * todos ou para as famílias de crianças escolhidas, e quantos já leram.
 */
export function TelaComunicados() {
  const { cliente } = useSessao();
  const [novo, setNovo] = useState(false);
  const [publicando, setPublicando] = useState<Comunicado | null>(null);
  const [aviso, setAviso] = useState<string>();
  const lista = usePaginado<Comunicado>(
    useCallback(
      (cursor: string | undefined, signal: AbortSignal) =>
        cliente.get("/comunicados", { consulta: { limite: 20, cursor }, signal }),
      [cliente],
    ),
  );

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>Comunicados</h1>
          <p className="mt-1 text-texto-suave">
            Avisos da clínica para as famílias, no portal dos responsáveis. Publicado, o comunicado
            não pode mais ser alterado.
          </p>
        </div>
        <Botao onClick={() => setNovo(true)}>
          <Icone nome="mais" />
          Novo comunicado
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
        <EstadoVazio icone="mensagem">Nenhum comunicado ainda.</EstadoVazio>
      ) : null}
      {lista.itens.length > 0 ? (
        <ul className="m-0 grid list-none gap-4 p-0">
          {lista.itens.map((c) => (
            <li key={c.id}>
              <Cartao asChild>
                <article className="grid gap-2">
                  <header className="flex flex-wrap items-start justify-between gap-2">
                    <h2 className="m-0 text-[1.125rem]">{c.titulo}</h2>
                    {c.publicado_em ? (
                      <Selo variante="ok" icone="enviar">
                        Publicado em {formatarDataHora(c.publicado_em)}
                      </Selo>
                    ) : (
                      <Selo variante="neutro" icone="registrar">
                        Rascunho
                      </Selo>
                    )}
                  </header>
                  <p className="text-pequeno text-texto-suave">
                    {c.alcance === "todos_responsaveis"
                      ? "Para todos os responsáveis"
                      : `Para as famílias de ${c.crianca_ids?.length ?? 0} ${
                          c.crianca_ids?.length === 1 ? "criança" : "crianças"
                        }`}{" "}
                    · por {c.autor_nome}
                    {c.publicado_em && c.destinatarios !== undefined
                      ? ` · lido por ${c.lidos ?? 0} de ${c.destinatarios} ${
                          c.destinatarios === 1 ? "destinatário" : "destinatários"
                        }`
                      : ""}
                  </p>
                  <p className="whitespace-pre-line">{c.corpo}</p>
                  {!c.publicado_em ? (
                    <Botao className="w-fit" tamanho="pequeno" onClick={() => setPublicando(c)}>
                      <Icone nome="enviar" />
                      Publicar<span className="sr-only"> {c.titulo}</span>
                    </Botao>
                  ) : null}
                </article>
              </Cartao>
            </li>
          ))}
        </ul>
      ) : null}
      {lista.carregando ? (
        <p role="status" className="text-texto-suave">
          Carregando os comunicados…
        </p>
      ) : null}
      {lista.temMais && !lista.carregando ? (
        <Botao variante="secundario" className="w-fit" onClick={lista.carregarMais}>
          Carregar mais comunicados
        </Botao>
      ) : null}

      <Dialogo aberto={novo} titulo="Novo comunicado" aoFechar={() => setNovo(false)}>
        {novo ? (
          <FormularioComunicado
            aoCancelar={() => setNovo(false)}
            aoSalvar={() => {
              setNovo(false);
              setAviso("Rascunho salvo. Publique quando estiver pronto.");
              lista.recarregar();
            }}
          />
        ) : null}
      </Dialogo>
      <DialogoConfirmacao
        aberto={publicando !== null}
        titulo="Publicar o comunicado?"
        descricao={
          publicando ? (
            <>
              <b>{publicando.titulo}</b> ficará visível no portal para{" "}
              {publicando.alcance === "todos_responsaveis"
                ? "todos os responsáveis com acesso ao portal"
                : "os responsáveis com acesso ao portal das crianças escolhidas"}
              . Depois de publicado, não pode ser alterado.
            </>
          ) : null
        }
        rotuloConfirmar="Publicar"
        aoFechar={() => setPublicando(null)}
        aoConfirmar={async () => {
          if (!publicando) return;
          const publicado = await cliente.post("/comunicados/{id}/publicar", {
            caminho: { id: publicando.id },
          });
          setPublicando(null);
          lista.atualizarItem(publicado);
          setAviso(
            `Comunicado publicado para ${publicado.destinatarios ?? 0} ${
              publicado.destinatarios === 1 ? "responsável" : "responsáveis"
            }.`,
          );
        }}
      />
    </div>
  );
}

type CamposComunicado = "titulo" | "corpo" | "crianca_ids";

function FormularioComunicado({
  aoSalvar,
  aoCancelar,
}: {
  aoSalvar: () => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CamposComunicado>();
  const [alcance, setAlcance] = useState<ComunicadoEntrada["alcance"]>("todos_responsaveis");
  const criancas = useRecurso<readonly Crianca[]>(
    useCallback(
      (signal: AbortSignal) =>
        listarTodos((cursor) =>
          cliente.get("/criancas", {
            consulta: { limite: 100, status: "ativa", cursor },
            signal,
          }),
        ),
      [cliente],
    ),
  );

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const titulo = textoDe(dados, "titulo");
    const corpo = textoDe(dados, "corpo");
    const ids = dados.getAll("crianca_ids").map(String);
    void executar(
      {
        titulo: titulo.length < 2 ? "Dê um título ao comunicado." : undefined,
        corpo: corpo.length < 2 ? "Escreva o comunicado." : undefined,
        crianca_ids:
          alcance === "criancas_selecionadas" && ids.length === 0
            ? "Escolha pelo menos uma criança."
            : undefined,
      },
      async () => {
        await cliente.post("/comunicados", {
          corpo: {
            titulo,
            corpo,
            alcance,
            ...(alcance === "criancas_selecionadas" ? { crianca_ids: ids } : {}),
          },
        });
        aoSalvar();
      },
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <Campo name="titulo" rotulo="Título" maxLength={200} erro={erros.titulo} />
      <AreaTexto name="corpo" rotulo="Mensagem" rows={6} maxLength={10000} erro={erros.corpo} />
      <fieldset className="grid gap-2">
        <legend className="mb-1 font-semibold">Para quem</legend>
        <label className="flex min-h-11 items-center gap-3">
          <input
            type="radio"
            name="alcance"
            value="todos_responsaveis"
            checked={alcance === "todos_responsaveis"}
            onChange={() => setAlcance("todos_responsaveis")}
            className="size-5"
          />
          Todos os responsáveis
        </label>
        <label className="flex min-h-11 items-center gap-3">
          <input
            type="radio"
            name="alcance"
            value="criancas_selecionadas"
            checked={alcance === "criancas_selecionadas"}
            onChange={() => setAlcance("criancas_selecionadas")}
            className="size-5"
          />
          Famílias de crianças escolhidas
        </label>
      </fieldset>
      {alcance === "criancas_selecionadas" ? (
        <fieldset
          className="grid max-h-64 gap-1 overflow-y-auto rounded-controle border border-borda p-3"
          aria-describedby={erros.crianca_ids ? "erro-criancas" : undefined}
        >
          <legend className="font-semibold">Crianças</legend>
          {criancas.erro ? <p role="alert">{criancas.erro}</p> : null}
          {criancas.carregando ? (
            <p role="status" className="text-texto-suave">
              Carregando as crianças…
            </p>
          ) : null}
          {(criancas.dados ?? []).map((c) => (
            <CaixaMarcacao
              key={c.id}
              name="crianca_ids"
              value={c.id}
              rotulo={c.nome_preferido || c.nome}
            />
          ))}
          {erros.crianca_ids ? (
            <p id="erro-criancas" className="font-semibold text-erro">
              {erros.crianca_ids}
            </p>
          ) : null}
        </fieldset>
      ) : null}
      <p className="text-pequeno text-texto-suave">
        O comunicado é salvo como rascunho; ele só chega às famílias quando você publicar.
      </p>
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Salvar rascunho"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
