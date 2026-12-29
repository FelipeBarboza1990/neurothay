"use client";

import { useCallback, useState, type FormEvent } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import type { AtividadeCasa, Objetivo } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarDataHora } from "@/lib/formatos";
import { planoCom } from "@/lib/plano";
import { textoDe } from "@/lib/validacao";

const SITUACAO: Record<
  AtividadeCasa["status"],
  { rotulo: string; variante: "ok" | "neutro" | "info"; icone: "olho" | "cadeado" | "check" }
> = {
  publicada: { rotulo: "Visível no portal", variante: "ok", icone: "olho" },
  rascunho: { rotulo: "Rascunho · só a equipe", variante: "neutro", icone: "cadeado" },
  encerrada: { rotulo: "Encerrada", variante: "info", icone: "check" },
};

/**
 * Atividades para casa (protótipo crianca.html, aba Família): a equipe escreve, liga a um
 * objetivo do plano vigente se quiser e publica; só as publicadas aparecem no portal.
 */
export function SecaoAtividades({ criancaId }: { criancaId: string }) {
  const { cliente } = useSessao();
  const [editando, setEditando] = useState<AtividadeCasa | "nova" | null>(null);
  const [aviso, setAviso] = useState<string>();
  const atividades = useRecurso<readonly AtividadeCasa[]>(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/criancas/{id}/atividades-casa", { caminho: { id: criancaId }, signal })
          .then(({ dados }) => dados),
      [cliente, criancaId],
    ),
  );
  const objetivos = useRecurso<readonly Objetivo[]>(
    useCallback(
      async (signal: AbortSignal) => {
        const { dados } = await cliente.get("/criancas/{id}/planos", {
          caminho: { id: criancaId },
          signal,
        });
        const vigente = planoCom(dados, "vigente");
        if (!vigente) return [];
        const plano = await cliente.get("/planos/{id}", { caminho: { id: vigente.id }, signal });
        return plano.objetivos;
      },
      [cliente, criancaId],
    ),
  );
  const nomeObjetivo = (id: string | undefined) =>
    id ? objetivos.dados?.find((o) => o.id === id)?.descricao : undefined;
  const lista = [...(atividades.dados ?? [])].sort(
    (a, b) => ORDEM.indexOf(a.status) - ORDEM.indexOf(b.status),
  );

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-atividades" className="grid content-start gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <TituloCartao id="titulo-atividades" className="mb-0">
            Atividades para casa
          </TituloCartao>
          <Botao tamanho="pequeno" onClick={() => setEditando("nova")}>
            <Icone nome="mais" />
            Nova atividade
          </Botao>
        </div>
        {aviso ? (
          <Aviso variante="ok" role="status">
            <p>{aviso}</p>
          </Aviso>
        ) : null}
        {atividades.erro ? (
          <Aviso variante="atencao" role="alert">
            <p>{atividades.erro}</p>
          </Aviso>
        ) : null}
        {atividades.carregando && !atividades.dados ? (
          <p role="status" className="text-texto-suave">
            Carregando as atividades…
          </p>
        ) : null}
        {atividades.dados && lista.length === 0 ? (
          <EstadoVazio icone="tarefas">Nenhuma atividade para casa ainda.</EstadoVazio>
        ) : null}
        {lista.length > 0 ? (
          <ul className="m-0 grid list-none gap-0 p-0">
            {lista.map((a) => {
              const s = SITUACAO[a.status];
              const objetivo = nomeObjetivo(a.objetivo_id);
              return (
                <li
                  key={a.id}
                  className="flex flex-wrap items-start justify-between gap-3 border-b border-borda py-3 last:border-b-0"
                >
                  <div className="grid gap-1">
                    <span className="font-forte">{a.titulo}</span>
                    <span className="text-pequeno text-texto-suave">
                      {[
                        a.profissional_nome,
                        a.publicada_em ? `publicada em ${formatarDataHora(a.publicada_em)}` : null,
                        a.frequencia_sugerida,
                        objetivo ? `objetivo: ${objetivo}` : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Selo variante={s.variante} icone={s.icone}>
                      {s.rotulo}
                    </Selo>
                    {a.status !== "encerrada" ? (
                      <Botao tamanho="pequeno" variante="secundario" onClick={() => setEditando(a)}>
                        Editar<span className="sr-only"> {a.titulo}</span>
                      </Botao>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        ) : null}
        <Dialogo
          aberto={editando !== null}
          titulo={editando === "nova" ? "Nova atividade para casa" : "Editar atividade"}
          aoFechar={() => setEditando(null)}
        >
          {editando ? (
            <FormularioAtividade
              criancaId={criancaId}
              atividade={editando === "nova" ? null : editando}
              objetivos={objetivos.dados ?? []}
              aoCancelar={() => setEditando(null)}
              aoSalvar={(a, mensagem) => {
                setEditando(null);
                setAviso(mensagem);
                atividades.definir((atual) =>
                  (atual ?? []).some((x) => x.id === a.id)
                    ? (atual ?? []).map((x) => (x.id === a.id ? a : x))
                    : [a, ...(atual ?? [])],
                );
              }}
            />
          ) : null}
        </Dialogo>
      </section>
    </Cartao>
  );
}

const ORDEM: readonly AtividadeCasa["status"][] = ["publicada", "rascunho", "encerrada"];

type CamposAtividade = "titulo" | "instrucoes";

function FormularioAtividade({
  criancaId,
  atividade,
  objetivos,
  aoSalvar,
  aoCancelar,
}: {
  criancaId: string;
  atividade: AtividadeCasa | null;
  objetivos: readonly Objetivo[];
  aoSalvar: (atividade: AtividadeCasa, mensagem: string) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CamposAtividade>();
  const jaPublicada = atividade?.status === "publicada";
  const [publicar, setPublicar] = useState(false);
  const ativos = objetivos.filter(
    (o) => o.status !== "suspenso" || o.id === atividade?.objetivo_id,
  );

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const titulo = textoDe(dados, "titulo");
    const instrucoes = textoDe(dados, "instrucoes");
    const frequencia = textoDe(dados, "frequencia_sugerida");
    const objetivo = textoDe(dados, "objetivo_id");
    const encerrar = dados.get("encerrar") === "on";
    void executar(
      {
        titulo: titulo.length < 2 ? "Dê um título à atividade." : undefined,
        instrucoes: instrucoes.length < 2 ? "Escreva as instruções para a família." : undefined,
      },
      async () => {
        const corpo = {
          titulo,
          instrucoes,
          ...(frequencia ? { frequencia_sugerida: frequencia } : {}),
          ...(objetivo ? { objetivo_id: objetivo } : {}),
        };
        // Transições da API: rascunho → publicada → encerrada (sem volta).
        const status = jaPublicada
          ? encerrar
            ? ("encerrada" as const)
            : undefined
          : publicar
            ? ("publicada" as const)
            : undefined;
        const mensagem =
          status === "encerrada"
            ? "Atividade encerrada. Ela saiu do portal."
            : status === "publicada"
              ? "Atividade publicada. Os responsáveis já podem vê-la no portal."
              : "Atividade salva.";
        if (atividade) {
          const salva = await cliente.patch("/atividades-casa/{id}", {
            caminho: { id: atividade.id },
            corpo: { ...corpo, ...(status ? { status } : {}) },
          });
          aoSalvar(salva, mensagem);
          return;
        }
        const criada = await cliente.post("/criancas/{id}/atividades-casa", {
          caminho: { id: criancaId },
          corpo,
        });
        const final =
          status === "publicada"
            ? await cliente.patch("/atividades-casa/{id}", {
                caminho: { id: criada.id },
                corpo: { status },
              })
            : criada;
        aoSalvar(final, mensagem);
      },
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <Campo
        name="titulo"
        rotulo="Título"
        defaultValue={atividade?.titulo ?? ""}
        maxLength={200}
        erro={erros.titulo}
      />
      <AreaTexto
        name="instrucoes"
        rotulo="Instruções para a família"
        ajuda="Escreva como se estivesse falando com os pais: o que fazer, como e quando parar."
        defaultValue={atividade?.instrucoes ?? ""}
        rows={5}
        maxLength={5000}
        erro={erros.instrucoes}
      />
      <Campo
        name="frequencia_sugerida"
        rotulo="Frequência sugerida (opcional)"
        placeholder="Ex.: 3 vezes por semana, 10 minutos"
        defaultValue={atividade?.frequencia_sugerida ?? ""}
      />
      <Selecao
        name="objetivo_id"
        rotulo="Objetivo do plano (opcional)"
        defaultValue={atividade?.objetivo_id ?? ""}
      >
        <option value="">Sem objetivo ligado</option>
        {ativos.map((o) => (
          <option key={o.id} value={o.id}>
            {o.descricao}
          </option>
        ))}
      </Selecao>
      {jaPublicada ? (
        <CaixaMarcacao
          name="encerrar"
          rotulo="Encerrar a atividade"
          ajuda="Publicada, ela está visível no portal. Encerrada, sai do portal e não pode mais ser editada; continua no histórico."
        />
      ) : (
        <CaixaMarcacao
          rotulo="Publicar no portal"
          ajuda="Publicada, a atividade fica visível para os responsáveis com acesso ao portal e não volta a ser rascunho."
          checked={publicar}
          onChange={(e) => setPublicar(e.target.checked)}
        />
      )}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo={atividade ? "Salvar atividade" : "Criar atividade"}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
