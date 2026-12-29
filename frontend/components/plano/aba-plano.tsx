"use client";

import Link from "next/link";
import { useCallback, useState, type FormEvent, type ReactNode } from "react";

import { FormularioItem } from "@/components/plano/formulario-item";
import { FormularioObjetivo } from "@/components/plano/formulario-objetivo";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { useAreas, useEquipe, useHabilidades } from "@/lib/api/catalogos";
import { ErroApi, mensagemDeErro } from "@/lib/api/erros";
import type {
  Area,
  Habilidade,
  ItemPlano,
  ItemPlanoEntrada,
  MembroEquipe,
  Objetivo,
  ObjetivoEntrada,
  Plano,
  PlanoResumo,
  StatusObjetivo,
  TipoItemPlano,
} from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, formatarDataHora, hojeIso, NOME_PROFISSAO } from "@/lib/formatos";
import {
  descricaoMedida,
  formatarNumero,
  NOME_HORIZONTE,
  planoCom,
  STATUS_OBJETIVO,
  STATUS_PLANO,
  textoValor,
} from "@/lib/plano";
import { dataNaClinica } from "@/lib/tempo";
import { textoDe } from "@/lib/validacao";

type PlanoVersionado = { dados: Plano; versao: string | undefined };

type DialogoAberto =
  | { tipo: "objetivo"; objetivo: Objetivo | null }
  | { tipo: "item"; item: TipoItemPlano; atual: ItemPlano | null }
  | { tipo: "remover-objetivo"; objetivo: Objetivo }
  | { tipo: "remover-item"; item: TipoItemPlano; atual: ItemPlano }
  | { tipo: "situacao"; objetivo: Objetivo }
  | { tipo: "publicar" }
  | { tipo: "encerrar" }
  | { tipo: "revisao" };

const NOME_ITEM: Record<TipoItemPlano, string> = {
  estrategia: "estratégia",
  adaptacao: "adaptação",
  frequencia: "frequência prevista",
};

function mensagemAcao(falha: unknown): string {
  if (falha instanceof ErroApi && falha.codigo === "plano_nao_editavel") {
    return "Este plano não é mais um rascunho e não pode ser editado. Atualize a página.";
  }
  return falha instanceof ErroApi && falha.status === 409 && falha.detalhe
    ? falha.detalhe
    : mensagemDeErro(falha);
}

/** "Fonoaudiologia 2x por semana (50 min)". */
function textoFrequencia(item: ItemPlano, nomeProfissional: Map<string, string>): string {
  const area = item.profissao ? (NOME_PROFISSAO[item.profissao] ?? item.profissao) : "Atendimento";
  const quem = item.profissional_id ? nomeProfissional.get(item.profissional_id) : undefined;
  return `${area}${quem ? ` com ${quem}` : ""}: ${formatarNumero(item.sessoes_por_semana ?? 0)}x por semana${
    item.duracao_minutos ? ` (${item.duracao_minutos} min)` : ""
  }`;
}

/**
 * Aba "Plano terapêutico" (protótipo crianca.html): plano vigente e rascunho da próxima versão,
 * edição só no rascunho, publicação com data da próxima revisão e histórico de versões.
 * Os objetivos, metas e critérios são definidos pelos profissionais; o sistema não sugere nada.
 */
export function AbaPlano({ criancaId, nomeCrianca }: { criancaId: string; nomeCrianca: string }) {
  const { cliente } = useSessao();
  const areas = useAreas();
  const habilidades = useHabilidades();
  const equipe = useEquipe(criancaId);
  const planos = useRecurso<readonly PlanoResumo[]>(
    useCallback(
      async (signal: AbortSignal) =>
        (await cliente.get("/criancas/{id}/planos", { caminho: { id: criancaId }, signal })).dados,
      [cliente, criancaId],
    ),
  );
  const [escolhido, setEscolhido] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string>();
  const [erroAcao, setErroAcao] = useState<string>();
  const [criando, setCriando] = useState(false);

  const lista = planos.dados ?? [];
  const vigente = planoCom(lista, "vigente");
  const rascunho = planoCom(lista, "rascunho");
  const maisRecente = [...lista].sort((a, b) => b.versao - a.versao)[0];
  const selecionadoId =
    (escolhido && lista.some((p) => p.id === escolhido) ? escolhido : null) ??
    vigente?.id ??
    rascunho?.id ??
    maisRecente?.id ??
    null;

  async function criarRascunho() {
    setCriando(true);
    setErroAcao(undefined);
    setAviso(undefined);
    try {
      const novo = await cliente.post("/criancas/{id}/planos", {
        caminho: { id: criancaId },
        corpo: { copiar_vigente: Boolean(vigente) },
      });
      planos.recarregar();
      setEscolhido(novo.id);
      setAviso(
        vigente
          ? `Rascunho da versão ${novo.versao} criado a partir do plano vigente.`
          : "Rascunho do primeiro plano criado.",
      );
    } catch (falha) {
      setErroAcao(mensagemAcao(falha));
    } finally {
      setCriando(false);
    }
  }

  if (planos.carregando && !planos.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando o plano terapêutico…
      </p>
    );
  }
  if (!planos.dados) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{planos.erro}</p>
      </Aviso>
    );
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      {aviso ? (
        <Aviso variante="ok" role="status">
          <p>{aviso}</p>
        </Aviso>
      ) : null}
      {erroAcao ? (
        <Aviso variante="atencao" role="alert">
          <p>{erroAcao}</p>
        </Aviso>
      ) : null}
      {selecionadoId ? (
        <DetalhePlano
          key={selecionadoId}
          id={selecionadoId}
          nomeCrianca={nomeCrianca}
          vigente={vigente}
          rascunho={rascunho}
          criando={criando}
          aoCriarRascunho={criarRascunho}
          aoVer={(id) => {
            setEscolhido(id);
            setAviso(undefined);
          }}
          aoMudarVersoes={(mensagem, verId) => {
            planos.recarregar();
            if (verId) setEscolhido(verId);
            setAviso(mensagem);
          }}
          catalogos={{
            areas: areas.dados ?? [],
            habilidades: habilidades.dados ?? [],
            equipe: equipe.dados ?? [],
          }}
        />
      ) : (
        <Cartao asChild>
          <section aria-labelledby="titulo-sem-plano" className="grid gap-4">
            <TituloCartao id="titulo-sem-plano" className="mb-0">
              Plano terapêutico
            </TituloCartao>
            <EstadoVazio
              icone="alvo"
              acao={
                <Botao onClick={criarRascunho} disabled={criando}>
                  {criando ? "Criando…" : "Criar plano"}
                </Botao>
              }
            >
              {nomeCrianca} ainda não tem plano terapêutico. Crie o rascunho, inclua os objetivos e
              publique com a data da próxima revisão.
            </EstadoVazio>
          </section>
        </Cartao>
      )}

      {lista.length > 0 ? (
        <Cartao asChild>
          <section aria-labelledby="titulo-versoes">
            <TituloCartao id="titulo-versoes">Versões do plano</TituloCartao>
            <Tabela rotulo="Versões do plano terapêutico" className="min-w-[36rem]">
              <thead>
                <tr>
                  <Th>Versão</Th>
                  <Th>Situação</Th>
                  <Th>Vigência</Th>
                  <Th>Revisão</Th>
                  <Th>
                    <span className="sr-only">Ações</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {[...lista]
                  .sort((a, b) => b.versao - a.versao)
                  .map((p) => (
                    <tr key={p.id} aria-current={p.id === selecionadoId ? "true" : undefined}>
                      <Td className="font-semibold">Versão {p.versao}</Td>
                      <Td>
                        <Selo variante={STATUS_PLANO[p.status].variante}>
                          {STATUS_PLANO[p.status].rotulo}
                        </Selo>
                      </Td>
                      <Td>
                        {p.vigente_desde
                          ? `${formatarData(p.vigente_desde)}${p.vigente_ate ? ` a ${formatarData(p.vigente_ate)}` : " em diante"}`
                          : "—"}
                      </Td>
                      <Td>
                        {p.revisado_por
                          ? `${p.revisado_por}${p.revisado_em ? `, ${formatarDataHora(p.revisado_em)}` : ""}`
                          : "—"}
                      </Td>
                      <Td className="text-right">
                        {p.id === selecionadoId ? (
                          <span className="text-pequeno text-texto-suave">Em exibição</span>
                        ) : (
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => {
                              setEscolhido(p.id);
                              setAviso(undefined);
                            }}
                          >
                            Ver <span className="sr-only">versão {p.versao}</span>
                          </Botao>
                        )}
                      </Td>
                    </tr>
                  ))}
              </tbody>
            </Tabela>
          </section>
        </Cartao>
      ) : null}
      <p className="text-pequeno text-texto-suave">
        Os objetivos, metas e critérios são definidos pelos profissionais. O sistema não sugere
        diagnóstico nem tratamento.{" "}
        <Link href="/configuracoes/areas-habilidades">Gerenciar áreas e habilidades</Link>
      </p>
    </div>
  );
}

type Catalogos = {
  areas: readonly Area[];
  habilidades: readonly Habilidade[];
  equipe: readonly MembroEquipe[];
};

function DetalhePlano({
  id,
  nomeCrianca,
  vigente,
  rascunho,
  criando,
  aoCriarRascunho,
  aoVer,
  aoMudarVersoes,
  catalogos,
}: {
  id: string;
  nomeCrianca: string;
  vigente: PlanoResumo | undefined;
  rascunho: PlanoResumo | undefined;
  criando: boolean;
  aoCriarRascunho: () => void;
  aoVer: (id: string) => void;
  aoMudarVersoes: (mensagem: string, verId?: string) => void;
  catalogos: Catalogos;
}) {
  const { cliente } = useSessao();
  const plano = useRecurso<PlanoVersionado>(
    useCallback(
      (signal: AbortSignal) =>
        cliente.comVersao("get", "/planos/{id}", { caminho: { id }, signal }),
      [cliente, id],
    ),
  );
  const [dialogo, setDialogo] = useState<DialogoAberto | null>(null);
  const [aviso, setAviso] = useState<string>();
  const fechar = () => setDialogo(null);

  if (plano.carregando && !plano.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando a versão do plano…
      </p>
    );
  }
  if (!plano.dados) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{plano.erro}</p>
      </Aviso>
    );
  }

  const p = plano.dados.dados;
  const editavel = p.status === "rascunho";
  const nomeArea = new Map(catalogos.areas.map((a) => [a.id, a.nome]));
  const nomeHabilidade = new Map(catalogos.habilidades.map((h) => [h.id, h.nome]));
  const nomeProfissional = new Map(
    catalogos.equipe.map((m) => [m.profissional.id, m.profissional.nome]),
  );
  const grupos = new Map<string, Objetivo[]>();
  for (const o of [...p.objetivos].sort((a, b) => (a.ordem ?? 0) - (b.ordem ?? 0))) {
    grupos.set(o.area_id, [...(grupos.get(o.area_id) ?? []), o]);
  }
  const ordemAreas = [...grupos.keys()].sort((a, b) =>
    (nomeArea.get(a) ?? "").localeCompare(nomeArea.get(b) ?? "", "pt-BR"),
  );

  function concluir(mensagem: string) {
    setDialogo(null);
    setAviso(mensagem);
    plano.recarregar();
  }

  async function salvarObjetivo(corpo: ObjetivoEntrada, atual: Objetivo | null) {
    if (atual) {
      await cliente.patch("/objetivos/{id}", { caminho: { id: atual.id }, corpo });
      concluir("Objetivo salvo.");
    } else {
      await cliente.post("/planos/{id}/objetivos", { caminho: { id }, corpo });
      concluir("Objetivo adicionado ao rascunho.");
    }
  }

  async function salvarItem(corpo: ItemPlanoEntrada, atual: ItemPlano | null) {
    if (atual) {
      await cliente.patch("/planos/{plano_id}/itens/{tipo}/{id}", {
        caminho: { plano_id: id, tipo: corpo.tipo, id: atual.id },
        corpo,
      });
    } else {
      await cliente.post("/planos/{id}/itens", { caminho: { id }, corpo });
    }
    concluir(`${NOME_ITEM[corpo.tipo][0]?.toUpperCase()}${NOME_ITEM[corpo.tipo].slice(1)} salva.`);
  }

  const itensDe = (lista: readonly ItemPlano[], tipo: TipoItemPlano, vazio: string) => (
    <ListaItens
      itens={lista}
      tipo={tipo}
      editavel={editavel}
      vazio={vazio}
      texto={(item) =>
        tipo === "frequencia"
          ? textoFrequencia(item, nomeProfissional)
          : `${item.descricao ?? ""}${item.contexto ? ` (${item.contexto})` : ""}`
      }
      aoEditar={(item) => setDialogo({ tipo: "item", item: tipo, atual: item })}
      aoRemover={(item) => setDialogo({ tipo: "remover-item", item: tipo, atual: item })}
      aoAdicionar={() => setDialogo({ tipo: "item", item: tipo, atual: null })}
    />
  );

  const acoes: ReactNode[] = [];
  if (p.status === "vigente") {
    if (rascunho) {
      acoes.push(
        <Botao key="ver-rascunho" variante="secundario" onClick={() => aoVer(rascunho.id)}>
          Continuar revisão (rascunho)
        </Botao>,
      );
    } else {
      acoes.push(
        <Botao key="revisar" onClick={aoCriarRascunho} disabled={criando}>
          {criando ? "Criando…" : "Revisar plano"}
        </Botao>,
      );
    }
    acoes.push(
      <Botao key="revisao" variante="secundario" onClick={() => setDialogo({ tipo: "revisao" })}>
        Alterar próxima revisão
      </Botao>,
      <Botao key="encerrar" variante="secundario" onClick={() => setDialogo({ tipo: "encerrar" })}>
        Encerrar plano
      </Botao>,
    );
  } else if (p.status === "rascunho") {
    if (vigente) {
      acoes.push(
        <Botao key="ver-vigente" variante="secundario" onClick={() => aoVer(vigente.id)}>
          Ver plano vigente
        </Botao>,
      );
    }
    acoes.push(
      <Botao key="publicar" onClick={() => setDialogo({ tipo: "publicar" })}>
        Publicar
      </Botao>,
    );
  } else if (!rascunho) {
    acoes.push(
      <Botao key="novo" onClick={aoCriarRascunho} disabled={criando}>
        {criando ? "Criando…" : "Criar nova versão"}
      </Botao>,
    );
  }

  const frequencias = p.frequencias.map((f) => textoFrequencia(f, nomeProfissional));

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <Cartao asChild>
        <section aria-labelledby="titulo-plano" className="grid gap-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <TituloCartao id="titulo-plano" className="mb-0">
                Plano terapêutico · versão {p.versao}
              </TituloCartao>
              <Selo variante={STATUS_PLANO[p.status].variante}>
                {STATUS_PLANO[p.status].rotulo}
              </Selo>
            </div>
            <div className="flex flex-wrap gap-2">{acoes}</div>
          </div>
          {p.status === "rascunho" ? (
            <Aviso variante="info">
              <p>
                Rascunho da próxima versão: só ele pode ser editado. Ao publicar, ele passa a valer
                e a versão atual fica guardada, sem alterações.
              </p>
            </Aviso>
          ) : p.status !== "vigente" ? (
            <Aviso variante="neutro">
              <p>Versão anterior, somente leitura.</p>
            </Aviso>
          ) : null}
          {aviso ? (
            <Aviso variante="ok" role="status">
              <p>{aviso}</p>
            </Aviso>
          ) : null}
          <dl className="m-0 grid gap-4 desktop:grid-cols-4">
            {(
              [
                [
                  "Vigente desde",
                  p.vigente_desde
                    ? `${formatarData(p.vigente_desde)}${p.vigente_ate ? ` até ${formatarData(p.vigente_ate)}` : ""}`
                    : "Ainda não publicado",
                ],
                [
                  "Próxima revisão",
                  p.data_proxima_revisao ? (
                    <span className="inline-flex flex-wrap items-center gap-2">
                      {formatarData(p.data_proxima_revisao)}
                      {p.revisao_vencida ? (
                        <Selo variante="atencao" icone="alerta">
                          Vencida
                        </Selo>
                      ) : null}
                    </span>
                  ) : (
                    "—"
                  ),
                ],
                [
                  "Revisado por",
                  p.revisado_por
                    ? `${p.revisado_por}${p.revisado_em ? `, em ${formatarData(dataNaClinica(p.revisado_em))}` : ""}`
                    : "—",
                ],
                ["Frequência prevista", frequencias.length > 0 ? frequencias.join(" · ") : "—"],
              ] as const
            ).map(([rotulo, valor]) => (
              <div key={rotulo} className="grid gap-1">
                <dt className="text-pequeno font-semibold text-texto-suave">{rotulo}</dt>
                <dd className="m-0">{valor}</dd>
              </div>
            ))}
          </dl>
        </section>
      </Cartao>

      <section aria-labelledby="titulo-objetivos" className="grid gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="titulo-objetivos" className="m-0 text-[1.25rem]">
            Objetivos
          </h2>
          {editavel ? (
            <Botao onClick={() => setDialogo({ tipo: "objetivo", objetivo: null })}>
              Novo objetivo
            </Botao>
          ) : null}
        </div>
        {p.objetivos.length === 0 ? (
          <EstadoVazio icone="alvo">
            {editavel
              ? "Nenhum objetivo ainda. Adicione os objetivos por área, com horizonte, critério de alcance e medida."
              : "Esta versão não tem objetivos."}
          </EstadoVazio>
        ) : null}
        {ordemAreas.map((areaId) => (
          <section key={areaId} aria-labelledby={`area-${areaId}`} className="grid gap-3">
            <h3 id={`area-${areaId}`} className="m-0 text-[1.125rem]">
              {nomeArea.get(areaId) ?? "Área"}
            </h3>
            {(grupos.get(areaId) ?? []).map((o) => (
              <CartaoObjetivo
                key={o.id}
                objetivo={o}
                habilidades={(o.habilidade_ids ?? []).map((h) => nomeHabilidade.get(h) ?? "")}
                responsavel={
                  o.profissional_responsavel_id
                    ? nomeProfissional.get(o.profissional_responsavel_id)
                    : undefined
                }
                acoes={
                  editavel ? (
                    <>
                      <Botao
                        tamanho="pequeno"
                        variante="secundario"
                        onClick={() => setDialogo({ tipo: "objetivo", objetivo: o })}
                      >
                        Editar <span className="sr-only">objetivo {o.descricao}</span>
                      </Botao>
                      <Botao
                        tamanho="pequeno"
                        variante="secundario"
                        onClick={() => setDialogo({ tipo: "remover-objetivo", objetivo: o })}
                      >
                        Remover <span className="sr-only">objetivo {o.descricao}</span>
                      </Botao>
                    </>
                  ) : p.status === "vigente" ? (
                    <Botao
                      tamanho="pequeno"
                      variante="secundario"
                      onClick={() => setDialogo({ tipo: "situacao", objetivo: o })}
                    >
                      Atualizar situação <span className="sr-only">de {o.descricao}</span>
                    </Botao>
                  ) : null
                }
              />
            ))}
          </section>
        ))}
      </section>

      <div className="grid gap-6 desktop:grid-cols-3">
        <Cartao asChild>
          <section aria-labelledby="titulo-estrategias">
            <TituloCartao id="titulo-estrategias">Estratégias gerais</TituloCartao>
            {itensDe(p.estrategias_gerais, "estrategia", "Nenhuma estratégia geral.")}
          </section>
        </Cartao>
        <Cartao asChild>
          <section aria-labelledby="titulo-adaptacoes">
            <TituloCartao id="titulo-adaptacoes">Adaptações individuais</TituloCartao>
            {itensDe(p.adaptacoes, "adaptacao", "Nenhuma adaptação registrada.")}
          </section>
        </Cartao>
        <Cartao asChild>
          <section aria-labelledby="titulo-frequencias">
            <TituloCartao id="titulo-frequencias">Frequência prevista</TituloCartao>
            {itensDe(p.frequencias, "frequencia", "Nenhuma frequência prevista.")}
          </section>
        </Cartao>
      </div>

      <Dialogo
        aberto={dialogo?.tipo === "objetivo"}
        titulo={
          dialogo?.tipo === "objetivo" && dialogo.objetivo ? "Editar objetivo" : "Novo objetivo"
        }
        aoFechar={fechar}
        className="max-w-[44rem]"
      >
        {dialogo?.tipo === "objetivo" ? (
          <FormularioObjetivo
            objetivo={dialogo.objetivo}
            areas={catalogos.areas}
            habilidades={catalogos.habilidades}
            equipe={catalogos.equipe}
            aoEnviar={(corpo) => salvarObjetivo(corpo, dialogo.objetivo)}
            aoCancelar={fechar}
          />
        ) : null}
      </Dialogo>
      <Dialogo
        aberto={dialogo?.tipo === "item"}
        titulo={
          dialogo?.tipo === "item"
            ? `${dialogo.atual ? "Editar" : "Nova"} ${NOME_ITEM[dialogo.item]}`
            : "Item do plano"
        }
        aoFechar={fechar}
      >
        {dialogo?.tipo === "item" ? (
          <FormularioItem
            tipo={dialogo.item}
            item={dialogo.atual}
            objetivos={p.objetivos}
            equipe={catalogos.equipe}
            aoEnviar={(corpo) => salvarItem(corpo, dialogo.atual)}
            aoCancelar={fechar}
          />
        ) : null}
      </Dialogo>
      <DialogoConfirmacao
        aberto={dialogo?.tipo === "remover-objetivo"}
        titulo="Remover objetivo"
        descricao={
          dialogo?.tipo === "remover-objetivo"
            ? `“${dialogo.objetivo.descricao}” sai do rascunho. As versões publicadas não mudam.`
            : ""
        }
        rotuloConfirmar="Remover objetivo"
        aoFechar={fechar}
        aoConfirmar={async () => {
          if (dialogo?.tipo !== "remover-objetivo") return;
          await cliente.delete("/objetivos/{id}", { caminho: { id: dialogo.objetivo.id } });
          concluir("Objetivo removido do rascunho.");
        }}
      />
      <DialogoConfirmacao
        aberto={dialogo?.tipo === "remover-item"}
        titulo="Remover item"
        descricao={
          dialogo?.tipo === "remover-item"
            ? `A ${NOME_ITEM[dialogo.item]} sai do rascunho. As versões publicadas não mudam.`
            : ""
        }
        rotuloConfirmar="Remover"
        aoFechar={fechar}
        aoConfirmar={async () => {
          if (dialogo?.tipo !== "remover-item") return;
          await cliente.delete("/planos/{plano_id}/itens/{tipo}/{id}", {
            caminho: { plano_id: id, tipo: dialogo.item, id: dialogo.atual.id },
          });
          concluir("Item removido do rascunho.");
        }}
      />
      <Dialogo
        aberto={dialogo?.tipo === "situacao"}
        titulo="Atualizar situação do objetivo"
        aoFechar={fechar}
      >
        {dialogo?.tipo === "situacao" ? (
          <FormularioSituacao
            objetivo={dialogo.objetivo}
            aoCancelar={fechar}
            aoSalvar={(o) => concluir(`Situação atualizada: ${STATUS_OBJETIVO[o.status].rotulo}.`)}
          />
        ) : null}
      </Dialogo>
      <Dialogo
        aberto={dialogo?.tipo === "publicar"}
        titulo={`Publicar a versão ${p.versao}`}
        descricao={`A versão ${p.versao} passa a valer para ${nomeCrianca}${vigente ? ` e a versão ${vigente.versao} fica guardada, sem alterações` : ""}. A revisão fica registrada com seu nome.`}
        aoFechar={fechar}
      >
        {dialogo?.tipo === "publicar" ? (
          <FormularioPublicar
            plano={p}
            aoCancelar={fechar}
            aoPublicar={(publicado) => {
              setAviso(undefined);
              setDialogo(null);
              aoMudarVersoes(
                `Plano publicado: a versão ${publicado.versao} está vigente.`,
                publicado.id,
              );
              plano.recarregar();
            }}
          />
        ) : null}
      </Dialogo>
      <Dialogo aberto={dialogo?.tipo === "encerrar"} titulo="Encerrar o plano" aoFechar={fechar}>
        {dialogo?.tipo === "encerrar" ? (
          <FormularioData
            nome="vigente_ate"
            rotulo="Vigente até"
            ajuda="Use para alta ou interrupção do atendimento. O plano fica guardado, sem alterações."
            inicial={hojeIso()}
            validar={(valor) =>
              !valor
                ? "Informe a data de encerramento."
                : p.vigente_desde && valor < p.vigente_desde
                  ? "A data não pode ser anterior ao início da vigência."
                  : undefined
            }
            rotuloEnviar="Encerrar plano"
            aoCancelar={fechar}
            aoEnviar={async (valor) => {
              await cliente.post("/planos/{id}/encerrar", {
                caminho: { id },
                corpo: { vigente_ate: valor },
              });
              setDialogo(null);
              aoMudarVersoes("Plano encerrado.");
              plano.recarregar();
            }}
          />
        ) : null}
      </Dialogo>
      <Dialogo
        aberto={dialogo?.tipo === "revisao"}
        titulo="Alterar próxima revisão"
        aoFechar={fechar}
      >
        {dialogo?.tipo === "revisao" ? (
          <FormularioData
            nome="data_proxima_revisao"
            rotulo="Data da próxima revisão"
            inicial={p.data_proxima_revisao ?? ""}
            validar={(valor) =>
              !valor
                ? "Informe a data da próxima revisão."
                : p.vigente_desde && valor <= p.vigente_desde
                  ? "A revisão precisa ser depois do início da vigência."
                  : undefined
            }
            rotuloEnviar="Salvar data"
            aoCancelar={fechar}
            aoEnviar={async (valor) => {
              await cliente.patch("/planos/{id}", {
                caminho: { id },
                versao: plano.dados?.versao,
                corpo: { data_proxima_revisao: valor },
              });
              setDialogo(null);
              aoMudarVersoes(`Próxima revisão marcada para ${formatarData(valor)}.`);
              plano.recarregar();
            }}
          />
        ) : null}
      </Dialogo>
    </div>
  );
}

function CartaoObjetivo({
  objetivo: o,
  habilidades,
  responsavel,
  acoes,
}: {
  objetivo: Objetivo;
  habilidades: readonly string[];
  responsavel: string | undefined;
  acoes: ReactNode;
}) {
  const status = STATUS_OBJETIVO[o.status];
  const nomes = habilidades.filter(Boolean);
  return (
    <article
      className={
        o.status === "alcancado"
          ? "grid gap-3 rounded-cartao border border-borda bg-superficie-2 p-5"
          : "grid gap-3 rounded-cartao border border-borda bg-superficie p-5 shadow-cartao"
      }
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h4 className="m-0 text-[1.0625rem]">{o.descricao}</h4>
          <span className="text-pequeno text-texto-suave">
            {NOME_HORIZONTE[o.horizonte]}
            {responsavel ? ` · ${responsavel}` : ""}
          </span>
        </div>
        <Selo variante={status.variante} icone={status.icone}>
          {o.status === "alcancado" && o.alcancado_em
            ? `Alcançado em ${formatarData(o.alcancado_em)}`
            : status.rotulo}
        </Selo>
      </header>
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-pequeno">
        <span>
          <b>Medida:</b> {descricaoMedida(o)}
        </span>
        <span>
          <b>Critério de alcance:</b> {o.criterio_alcance}
        </span>
        {o.meta_valor !== undefined && o.meta_valor !== null ? (
          <span>
            <b>Meta:</b> {textoValor(o.tipo_medida, o.meta_valor)}
          </span>
        ) : null}
      </div>
      {nomes.length > 0 ? (
        <p className="text-pequeno">
          <b>Habilidades:</b> {nomes.join(", ")}
        </p>
      ) : null}
      {(o.estrategias ?? []).length > 0 ? (
        <p className="text-pequeno">
          <b>Estratégias:</b> {(o.estrategias ?? []).map((e) => e.descricao).join("; ")}
        </p>
      ) : null}
      {o.visivel_responsaveis ? (
        <p className="text-pequeno text-texto-suave">Marcado para mostrar aos responsáveis.</p>
      ) : null}
      {acoes ? <div className="flex flex-wrap gap-2">{acoes}</div> : null}
    </article>
  );
}

function ListaItens({
  itens,
  tipo,
  editavel,
  vazio,
  texto,
  aoEditar,
  aoRemover,
  aoAdicionar,
}: {
  itens: readonly ItemPlano[];
  tipo: TipoItemPlano;
  editavel: boolean;
  vazio: string;
  texto: (item: ItemPlano) => string;
  aoEditar: (item: ItemPlano) => void;
  aoRemover: (item: ItemPlano) => void;
  aoAdicionar: () => void;
}) {
  return (
    <div className="grid gap-3">
      {itens.length === 0 ? <p className="text-texto-suave">{vazio}</p> : null}
      {itens.length > 0 ? (
        <ul className="m-0 grid list-none gap-3 p-0">
          {itens.map((item) => (
            <li key={item.id} className="grid gap-2 border-b border-borda pb-3 last:border-b-0">
              <span>{texto(item)}</span>
              {editavel ? (
                <span className="flex flex-wrap gap-2">
                  <Botao tamanho="pequeno" variante="secundario" onClick={() => aoEditar(item)}>
                    Editar{" "}
                    <span className="sr-only">
                      {NOME_ITEM[tipo]}: {texto(item)}
                    </span>
                  </Botao>
                  <Botao tamanho="pequeno" variante="secundario" onClick={() => aoRemover(item)}>
                    Remover{" "}
                    <span className="sr-only">
                      {NOME_ITEM[tipo]}: {texto(item)}
                    </span>
                  </Botao>
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      {editavel ? (
        <Botao variante="secundario" tamanho="pequeno" className="w-fit" onClick={aoAdicionar}>
          Adicionar {NOME_ITEM[tipo]}
        </Botao>
      ) : null}
    </div>
  );
}

function FormularioSituacao({
  objetivo,
  aoSalvar,
  aoCancelar,
}: {
  objetivo: Objetivo;
  aoSalvar: (objetivo: Objetivo) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "status" | "alcancado_em"
  >();
  const [status, setStatus] = useState<StatusObjetivo>(objetivo.status);
  const hoje = hojeIso();

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const data = textoDe(new FormData(evento.currentTarget), "alcancado_em");
    void executar(
      {
        alcancado_em:
          status === "alcancado" && data > hoje ? "A data não pode estar no futuro." : undefined,
      },
      async () => {
        aoSalvar(
          await cliente.patch("/objetivos/{id}", {
            caminho: { id: objetivo.id },
            corpo: { status, ...(status === "alcancado" && data ? { alcancado_em: data } : {}) },
          }),
        );
      },
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <p className="font-semibold">{objetivo.descricao}</p>
      <Selecao
        name="status"
        rotulo="Situação"
        value={status}
        onChange={(e) => setStatus(e.target.value as StatusObjetivo)}
        erro={erros.status}
      >
        {Object.entries(STATUS_OBJETIVO).map(([valor, s]) => (
          <option key={valor} value={valor}>
            {s.rotulo}
          </option>
        ))}
      </Selecao>
      {status === "alcancado" ? (
        <Campo
          name="alcancado_em"
          type="date"
          rotulo="Alcançado em"
          max={hoje}
          defaultValue={objetivo.alcancado_em ?? hoje}
          erro={erros.alcancado_em}
        />
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Salvar situação"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

function FormularioPublicar({
  plano,
  aoPublicar,
  aoCancelar,
}: {
  plano: Plano;
  aoPublicar: (plano: Plano) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "vigente_desde" | "data_proxima_revisao"
  >();

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const desde = textoDe(dados, "vigente_desde");
    const revisao = textoDe(dados, "data_proxima_revisao");
    void executar(
      {
        vigente_desde: desde ? undefined : "Informe a partir de quando o plano vale.",
        data_proxima_revisao: !revisao
          ? "Informe a data da próxima revisão."
          : desde && revisao <= desde
            ? "A revisão precisa ser depois do início da vigência."
            : undefined,
      },
      async () => {
        aoPublicar(
          await cliente.post("/planos/{id}/publicar", {
            caminho: { id: plano.id },
            corpo: { vigente_desde: desde, data_proxima_revisao: revisao },
          }),
        );
      },
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      {plano.objetivos.length === 0 ? (
        <Aviso variante="atencao">
          <p>Este rascunho não tem objetivos.</p>
        </Aviso>
      ) : null}
      <Campo
        name="vigente_desde"
        type="date"
        rotulo="Vigente desde"
        defaultValue={hojeIso()}
        erro={erros.vigente_desde}
      />
      <Campo
        name="data_proxima_revisao"
        type="date"
        rotulo="Data da próxima revisão"
        ajuda="Obrigatória: os profissionais revisam o plano periodicamente."
        defaultValue={plano.data_proxima_revisao ?? ""}
        erro={erros.data_proxima_revisao}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Publicar plano"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

function FormularioData({
  nome,
  rotulo,
  ajuda,
  inicial,
  validar,
  rotuloEnviar,
  aoEnviar,
  aoCancelar,
}: {
  nome: string;
  rotulo: string;
  ajuda?: string;
  inicial: string;
  validar: (valor: string) => string | undefined;
  rotuloEnviar: string;
  aoEnviar: (valor: string) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<"data">();
  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const valor = textoDe(new FormData(evento.currentTarget), nome);
    void executar({ data: validar(valor) }, () => aoEnviar(valor));
  }
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <Campo
        name={nome}
        type="date"
        rotulo={rotulo}
        ajuda={ajuda}
        defaultValue={inicial}
        erro={erros.data}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo={rotuloEnviar}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
