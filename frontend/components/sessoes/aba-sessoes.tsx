"use client";

import Link from "next/link";
import { useCallback, useState, type FormEvent } from "react";

import {
  lerMedidas,
  ObjetivosSessao,
  type EstadoMedidas,
  type ObjetivoSessao,
} from "@/components/sessoes/objetivos-sessao";
import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Definicoes } from "@/components/ui/definicoes";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { meuProfissionalId } from "@/lib/agenda";
import { useEquipe } from "@/lib/api/catalogos";
import { mensagemDeErro } from "@/lib/api/erros";
import type { Objetivo, Sessao } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarDataHora, NOME_PROFISSAO } from "@/lib/formatos";
import { aceitaMedida, planoCom, STATUS_SESSAO, textoValor } from "@/lib/plano";
import { textoDe } from "@/lib/validacao";

type Filtros = { profissional: string; status: "" | Sessao["status"]; de: string; ate: string };

/**
 * Aba "Sessões" (protótipo crianca.html, histórico de atendimentos): lista com filtros,
 * detalhe e, só para quem registrou, edição da sessão finalizada (com motivo) e invalidação.
 */
export function AbaSessoes({ criancaId }: { criancaId: string }) {
  const { cliente, sessao } = useSessao();
  const proprio = meuProfissionalId(sessao);
  const equipe = useEquipe(criancaId);
  const [filtros, setFiltros] = useState<Filtros>({
    profissional: "",
    status: "",
    de: "",
    ate: "",
  });
  const [aberta, setAberta] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string>();
  const objetivos = useRecurso<readonly Objetivo[]>(
    useCallback(
      async (signal: AbortSignal) => {
        const planos = await cliente.get("/criancas/{id}/planos", {
          caminho: { id: criancaId },
          signal,
        });
        const vigente = planoCom(planos.dados, "vigente");
        if (!vigente) return [];
        return (await cliente.get("/planos/{id}", { caminho: { id: vigente.id }, signal }))
          .objetivos;
      },
      [cliente, criancaId],
    ),
  );
  const lista = usePaginado<Sessao>(
    useCallback(
      (cursor: string | undefined, signal: AbortSignal) =>
        cliente.get("/sessoes", {
          consulta: {
            crianca_id: criancaId,
            ...(filtros.profissional ? { profissional_id: filtros.profissional } : {}),
            ...(filtros.status ? { status: filtros.status } : {}),
            ...(filtros.de ? { de: filtros.de } : {}),
            ...(filtros.ate ? { ate: filtros.ate } : {}),
            limite: 20,
            cursor,
          },
          signal,
        }),
      [cliente, criancaId, filtros],
    ),
  );
  const filtrar = (parte: Partial<Filtros>) => setFiltros((atual) => ({ ...atual, ...parte }));

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-sessoes" className="grid gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <TituloCartao id="titulo-sessoes" className="mb-0">
            Histórico de sessões
          </TituloCartao>
          <Botao asChild>
            <Link href="/registrar-sessao">Registrar sessão</Link>
          </Botao>
        </div>
        <div className="grid gap-4 desktop:grid-cols-4">
          <Selecao
            rotulo="Profissional"
            value={filtros.profissional}
            onChange={(e) => filtrar({ profissional: e.target.value })}
          >
            <option value="">Todos os profissionais</option>
            {(equipe.dados ?? []).map((m) => (
              <option key={m.profissional.id} value={m.profissional.id}>
                {m.profissional.nome}
              </option>
            ))}
          </Selecao>
          <Selecao
            rotulo="Situação"
            value={filtros.status}
            onChange={(e) => filtrar({ status: e.target.value as Filtros["status"] })}
          >
            <option value="">Todas</option>
            {Object.entries(STATUS_SESSAO).map(([valor, s]) => (
              <option key={valor} value={valor}>
                {s.rotulo}
              </option>
            ))}
          </Selecao>
          <Campo
            rotulo="De"
            type="date"
            value={filtros.de}
            onChange={(e) => filtrar({ de: e.target.value })}
          />
          <Campo
            rotulo="Até"
            type="date"
            value={filtros.ate}
            onChange={(e) => filtrar({ ate: e.target.value })}
          />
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
          <EstadoVazio icone="registrar">Nenhuma sessão registrada com estes filtros.</EstadoVazio>
        ) : null}
        {lista.itens.length > 0 ? (
          <Tabela rotulo="Sessões registradas" className="min-w-[40rem]">
            <thead>
              <tr>
                <Th>Data</Th>
                <Th>Profissional</Th>
                <Th>Situação</Th>
                <Th>Objetivos trabalhados</Th>
                <Th>
                  <span className="sr-only">Ações</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {lista.itens.map((s) => {
                const status = STATUS_SESSAO[s.status];
                return (
                  <tr key={s.id}>
                    <Td className="whitespace-nowrap tabular-nums">
                      {formatarDataHora(s.realizada_em)}
                    </Td>
                    <Td>
                      <span className="block">{s.profissional_nome}</span>
                      <span className="text-pequeno text-texto-suave">
                        {s.profissao ? (NOME_PROFISSAO[s.profissao] ?? s.profissao) : ""}
                      </span>
                    </Td>
                    <Td>
                      <Selo variante={status.variante} icone={status.icone}>
                        {status.rotulo}
                      </Selo>
                    </Td>
                    <Td>
                      {s.medidas.length === 0 ? (
                        <span className="text-texto-suave">—</span>
                      ) : (
                        <ul className="m-0 list-none p-0">
                          {s.medidas.map((m) => (
                            <li key={m.objetivo_id}>
                              {m.objetivo_descricao}:{" "}
                              {m.tipo_medida ? textoValor(m.tipo_medida, m.valor) : m.valor}
                            </li>
                          ))}
                        </ul>
                      )}
                    </Td>
                    <Td className="text-right">
                      <Botao
                        tamanho="pequeno"
                        variante="secundario"
                        onClick={() => setAberta(s.id)}
                      >
                        Ver{" "}
                        <span className="sr-only">
                          sessão de {formatarDataHora(s.realizada_em)}
                        </span>
                      </Botao>
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </Tabela>
        ) : null}
        {lista.carregando ? (
          <p role="status" className="text-texto-suave">
            Carregando as sessões…
          </p>
        ) : null}
        {lista.temMais && !lista.carregando ? (
          <Botao variante="secundario" className="w-fit" onClick={lista.carregarMais}>
            Carregar mais sessões
          </Botao>
        ) : null}
        <Dialogo
          aberto={aberta !== null}
          titulo="Sessão"
          aoFechar={() => setAberta(null)}
          className="max-w-[44rem]"
        >
          {aberta ? (
            <DetalheSessao
              key={aberta}
              id={aberta}
              proprio={proprio}
              objetivos={objetivos.dados ?? []}
              aoMudar={(atualizada, mensagem) => {
                lista.atualizarItem(atualizada);
                setAviso(mensagem);
                setAberta(null);
              }}
              aoFechar={() => setAberta(null)}
            />
          ) : null}
        </Dialogo>
      </section>
    </Cartao>
  );
}

type Modo = "detalhe" | "editar" | "invalidar";

function DetalheSessao({
  id,
  proprio,
  objetivos,
  aoMudar,
  aoFechar,
}: {
  id: string;
  proprio: string | null;
  objetivos: readonly Objetivo[];
  aoMudar: (sessao: Sessao, mensagem: string) => void;
  aoFechar: () => void;
}) {
  const { cliente } = useSessao();
  const sessao = useRecurso<{ dados: Sessao; versao: string | undefined }>(
    useCallback(
      (signal: AbortSignal) =>
        cliente.comVersao("get", "/sessoes/{id}", { caminho: { id }, signal }),
      [cliente, id],
    ),
  );
  const [modo, setModo] = useState<Modo>("detalhe");
  const [erro, setErro] = useState<string>();
  const [finalizando, setFinalizando] = useState(false);

  if (sessao.carregando && !sessao.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando a sessão…
      </p>
    );
  }
  if (!sessao.dados) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{sessao.erro}</p>
      </Aviso>
    );
  }
  const s = sessao.dados.dados;
  const autor = proprio !== null && s.profissional_id === proprio;
  const status = STATUS_SESSAO[s.status];

  if (modo === "editar") {
    return (
      <EditarSessao
        sessao={s}
        versao={sessao.dados.versao}
        objetivos={objetivos}
        aoCancelar={() => setModo("detalhe")}
        aoSalvar={(atualizada) => aoMudar(atualizada, "Sessão atualizada.")}
      />
    );
  }
  if (modo === "invalidar") {
    return (
      <InvalidarSessao
        sessao={s}
        aoCancelar={() => setModo("detalhe")}
        aoSalvar={(atualizada) =>
          aoMudar(atualizada, "Sessão invalidada. Ela não conta mais na evolução.")
        }
      />
    );
  }

  async function finalizar() {
    setFinalizando(true);
    setErro(undefined);
    try {
      const atualizada = await cliente.post("/sessoes/{id}/finalizar", { caminho: { id } });
      aoMudar(atualizada, "Sessão finalizada. As medidas entram no painel de evolução.");
    } catch (falha) {
      setErro(mensagemDeErro(falha));
    } finally {
      setFinalizando(false);
    }
  }

  return (
    <div className="grid gap-4">
      <Definicoes
        itens={[
          ["Data", formatarDataHora(s.realizada_em)],
          [
            "Profissional",
            `${s.profissional_nome ?? "—"}${s.profissao ? ` (${NOME_PROFISSAO[s.profissao] ?? s.profissao})` : ""}`,
          ],
          [
            "Situação",
            <Selo key="situacao" variante={status.variante} icone={status.icone}>
              {status.rotulo}
            </Selo>,
          ],
          ["Atividades", (s.atividades ?? []).length > 0 ? (s.atividades ?? []).join("; ") : "—"],
          [
            "Objetivos trabalhados",
            s.medidas.length === 0 ? (
              "—"
            ) : (
              <ul key="medidas" className="m-0 list-none p-0">
                {s.medidas.map((m) => (
                  <li key={m.objetivo_id}>
                    {m.objetivo_descricao}:{" "}
                    {m.tipo_medida ? textoValor(m.tipo_medida, m.valor) : m.valor}
                  </li>
                ))}
              </ul>
            ),
          ],
          [
            "Observação",
            <span key="obs" className="whitespace-pre-line">
              {s.observacoes || "—"}
            </span>,
          ],
          ...(s.finalizada_em
            ? [["Finalizada em", formatarDataHora(s.finalizada_em)] as const]
            : []),
          ...(s.motivo_invalidacao
            ? [["Motivo da invalidação", s.motivo_invalidacao] as const]
            : []),
        ]}
      />
      {erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{erro}</p>
        </Aviso>
      ) : null}
      {!autor && s.status !== "invalidada" ? (
        <p className="text-pequeno text-texto-suave">
          Só quem registrou a sessão pode editá-la ou invalidá-la.
        </p>
      ) : null}
      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="secundario" onClick={aoFechar}>
          Fechar
        </Botao>
        {autor && s.status !== "invalidada" ? (
          <>
            {s.status === "finalizada" ? (
              <Botao variante="secundario" onClick={() => setModo("invalidar")}>
                Invalidar
              </Botao>
            ) : null}
            <Botao variante="secundario" onClick={() => setModo("editar")}>
              Editar
            </Botao>
            {s.status === "rascunho" ? (
              <Botao onClick={finalizar} disabled={finalizando}>
                {finalizando ? "Salvando…" : "Finalizar"}
              </Botao>
            ) : null}
          </>
        ) : null}
      </div>
    </div>
  );
}

function EditarSessao({
  sessao,
  versao,
  objetivos,
  aoSalvar,
  aoCancelar,
}: {
  sessao: Sessao;
  versao: string | undefined;
  objetivos: readonly Objetivo[];
  aoSalvar: (sessao: Sessao) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "atividades" | "motivo_alteracao"
  >();
  const finalizada = sessao.status === "finalizada";
  const doPlano: ObjetivoSessao[] = objetivos
    .filter(aceitaMedida)
    .map((o) => ({ id: o.id, descricao: o.descricao, config: o }));
  const conhecidos = new Set(doPlano.map((o) => o.id));
  const opcoes: ObjetivoSessao[] = [
    ...doPlano,
    ...sessao.medidas
      .filter((m) => !conhecidos.has(m.objetivo_id))
      .map((m) => ({
        id: m.objetivo_id,
        descricao: m.objetivo_descricao ?? "Objetivo",
        config: { tipo_medida: m.tipo_medida ?? "percentual" },
      })),
  ];
  const [medidas, setMedidas] = useState<EstadoMedidas>(() =>
    Object.fromEntries(
      sessao.medidas.map((m) => [m.objetivo_id, { marcado: true, valor: String(m.valor) }]),
    ),
  );
  const [errosMedida, setErrosMedida] = useState<Record<string, string>>({});

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const atividades = textoDe(dados, "atividades")
      .split(/[;\n]/)
      .map((t) => t.trim())
      .filter(Boolean);
    const observacoes = textoDe(dados, "observacoes");
    const motivo = textoDe(dados, "motivo_alteracao");
    const lidas = lerMedidas(opcoes, medidas);
    setErrosMedida(lidas.erros);
    if (Object.keys(lidas.erros).length > 0) return;
    void executar(
      {
        motivo_alteracao:
          finalizada && motivo.length < 5
            ? "Explique o motivo da alteração (pelo menos 5 caracteres)."
            : undefined,
      },
      async () => {
        aoSalvar(
          await cliente.patch("/sessoes/{id}", {
            caminho: { id: sessao.id },
            versao,
            corpo: {
              atividades,
              medidas: lidas.medidas,
              observacoes,
              ...(finalizada ? { motivo_alteracao: motivo } : {}),
            },
          }),
        );
      },
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      {finalizada ? (
        <Aviso variante="info">
          <p>A sessão já foi finalizada: a alteração fica no histórico, com o motivo.</p>
        </Aviso>
      ) : null}
      {opcoes.length > 0 ? (
        <ObjetivosSessao
          objetivos={opcoes}
          estado={medidas}
          aoMudar={setMedidas}
          erros={errosMedida}
        />
      ) : null}
      <Campo
        name="atividades"
        rotulo="Atividades realizadas"
        ajuda="Separe as atividades com ponto e vírgula."
        defaultValue={(sessao.atividades ?? []).join("; ")}
        erro={erros.atividades}
      />
      <AreaTexto
        name="observacoes"
        rotulo="Observação"
        maxLength={10000}
        defaultValue={sessao.observacoes ?? ""}
      />
      {finalizada ? (
        <Campo name="motivo_alteracao" rotulo="Motivo da alteração" erro={erros.motivo_alteracao} />
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Salvar alterações"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

function InvalidarSessao({
  sessao,
  aoSalvar,
  aoCancelar,
}: {
  sessao: Sessao;
  aoSalvar: (sessao: Sessao) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<"motivo">();
  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const motivo = textoDe(new FormData(evento.currentTarget), "motivo");
    void executar(
      {
        motivo: motivo.length < 5 ? "Explique o motivo (pelo menos 5 caracteres)." : undefined,
      },
      async () => {
        aoSalvar(
          await cliente.post("/sessoes/{id}/invalidar", {
            caminho: { id: sessao.id },
            corpo: { motivo },
          }),
        );
      },
    );
  }
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <p>
        O registro não é apagado: ele fica no histórico como invalidado e deixa de contar na
        evolução.
      </p>
      <AreaTexto
        name="motivo"
        rotulo="Motivo da invalidação"
        maxLength={1000}
        erro={erros.motivo}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Invalidar sessão"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
