"use client";

import { useState, type FormEvent, type ReactNode } from "react";

import { Definicoes } from "@/components/ui/definicoes";
import type { PerfilVersionado } from "@/components/criancas/perfil-crianca";
import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { Campo } from "@/components/ui/campo";
import { Cartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { EditorChips } from "@/components/ui/editor-chips";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import type {
  CriancaResponsavel,
  Diagnostico,
  Esquemas,
  FonteInformacao,
  ItemPerfil,
  PerfilClinico,
  TipoItemPerfil,
} from "@/lib/api/tipos";
import type { Recurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { nomeComParentesco, vinculoAtivo } from "@/lib/criancas";
import { formatarData, formatarDataHora, hojeIso } from "@/lib/formatos";
import { textoDe } from "@/lib/validacao";

export const NOME_FONTE: Record<FonteInformacao, string> = {
  informado_por_responsavel: "informado pelo responsável",
  registrado_por_profissional: "registrado por profissional",
};

const NOME_SISTEMA: Record<NonNullable<ItemPerfil["sistema"]>, string> = {
  auditivo: "Auditivo",
  visual: "Visual",
  tatil: "Tátil",
  olfativo: "Olfativo",
  gustativo: "Gustativo",
  vestibular: "Vestibular (equilíbrio, movimento)",
  proprioceptivo: "Proprioceptivo (força, posição do corpo)",
  interoceptivo: "Interoceptivo (fome, sede, dor)",
};

const NOME_RESPOSTA: Record<NonNullable<ItemPerfil["tipo_resposta"]>, string> = {
  hiper_responsivo: "Reage muito (hiper-responsivo)",
  hipo_responsivo: "Reage pouco (hiporresponsivo)",
  busca_sensorial: "Busca o estímulo",
};

const NOME_COMUNICACAO: Record<string, string> = {
  verbal: "Verbal",
  nao_verbal: "Não verbal",
};

const TITULO_ITEM: Record<TipoItemPerfil, { novo: string; editar: string; nome: string }> = {
  sensibilidade: {
    novo: "Nova sensibilidade sensorial",
    editar: "Editar sensibilidade sensorial",
    nome: "sensibilidade",
  },
  interesse: { novo: "Novo interesse", editar: "Editar interesse", nome: "interesse" },
  necessidade_adaptacao: {
    novo: "Nova adaptação",
    editar: "Editar adaptação",
    nome: "adaptação",
  },
};

const LISTA_DO_TIPO = {
  sensibilidade: "sensibilidades",
  interesse: "interesses",
  necessidade_adaptacao: "necessidades_adaptacao",
} as const satisfies Record<TipoItemPerfil, keyof PerfilClinico>;

type EdicaoItem = { tipo: TipoItemPerfil; item?: ItemPerfil };
type EdicaoDiagnostico = { diagnostico?: Diagnostico };

function CabecalhoCartao({ id, titulo, acao }: { id: string; titulo: string; acao?: ReactNode }) {
  return (
    <header className="mb-4 flex flex-wrap items-baseline justify-between gap-4">
      <h2 id={id} className="m-0 text-[1.125rem]">
        {titulo}
      </h2>
      {acao}
    </header>
  );
}

function BotaoAdicionar({ nome, aoClicar }: { nome: string; aoClicar: () => void }) {
  return (
    <Botao variante="secundario" tamanho="pequeno" onClick={aoClicar}>
      <Icone nome="mais" />
      Adicionar <span className="sr-only">{nome}</span>
    </Botao>
  );
}

function AcoesItem({
  nome,
  aoEditar,
  aoRemover,
}: {
  nome: string;
  aoEditar: () => void;
  aoRemover?: () => void;
}) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      <Botao variante="texto" tamanho="pequeno" onClick={aoEditar}>
        Editar <span className="sr-only">{nome}</span>
      </Botao>
      {aoRemover ? (
        <Botao variante="texto" tamanho="pequeno" onClick={aoRemover}>
          Remover <span className="sr-only">{nome}</span>
        </Botao>
      ) : null}
    </span>
  );
}

/**
 * Perfil clínico (só para o profissional da equipe; a API recusa os demais perfis):
 * comunicação, sensibilidades, interesses, adaptações, diagnósticos com a fonte, nível de
 * suporte e histórico de desenvolvimento, com inclusão e edição.
 */
export function PerfilClinicoSecoes({
  id,
  recurso,
  responsaveis,
}: {
  id: string;
  recurso: Recurso<PerfilVersionado>;
  responsaveis: readonly CriancaResponsavel[];
}) {
  const { cliente } = useSessao();
  const [editandoPerfil, setEditandoPerfil] = useState(false);
  const [item, setItem] = useState<EdicaoItem | null>(null);
  const [removendo, setRemovendo] = useState<ItemPerfil | null>(null);
  const [diagnostico, setDiagnostico] = useState<EdicaoDiagnostico | null>(null);
  const [aviso, setAviso] = useState<string>();

  if (recurso.carregando && !recurso.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando o perfil clínico…
      </p>
    );
  }
  if (!recurso.dados) {
    return (
      <Aviso variante="atencao" role="alert" titulo="Perfil clínico">
        <p>{recurso.erro}</p>
      </Aviso>
    );
  }
  const perfil = recurso.dados.dados;
  const busca = perfil.sensibilidades.filter((s) => s.tipo_resposta === "busca_sensorial");
  const reacoes = perfil.sensibilidades.filter((s) => s.tipo_resposta !== "busca_sensorial");
  const historico = perfil.historico_desenvolvimento ?? {};

  /** Itens e diagnósticos mudam a versão do perfil: recarrega para manter o ETag em dia. */
  function aposMudanca(mensagem: string) {
    setAviso(mensagem);
    recurso.recarregar();
  }

  function substituirItem(novo: ItemPerfil, remover = false) {
    const lista = LISTA_DO_TIPO[novo.tipo];
    recurso.definir((atual) => {
      if (!atual) return atual;
      const itens = atual.dados[lista];
      const existe = itens.some((i) => i.id === novo.id);
      const proximos = remover
        ? itens.filter((i) => i.id !== novo.id)
        : existe
          ? itens.map((i) => (i.id === novo.id ? novo : i))
          : [...itens, novo];
      return { ...atual, dados: { ...atual.dados, [lista]: proximos } };
    });
  }

  return (
    <div className="grid gap-6">
      <p role="status" className="sr-only">
        {aviso}
      </p>
      <div className="grid gap-6 desktop:grid-cols-2">
        <Cartao asChild>
          <section aria-labelledby="titulo-comunicacao">
            <CabecalhoCartao
              id="titulo-comunicacao"
              titulo="Comunicação"
              acao={
                perfil.comunicacao_tipo ? (
                  <Selo variante="acento" icone="mensagem">
                    {NOME_COMUNICACAO[perfil.comunicacao_tipo] ?? perfil.comunicacao_tipo}
                  </Selo>
                ) : null
              }
            />
            {perfil.comunicacao_descricao ? (
              <p className="whitespace-pre-line">{perfil.comunicacao_descricao}</p>
            ) : (
              <EstadoVazio icone="mensagem">Comunicação ainda não descrita.</EstadoVazio>
            )}
            {perfil.recursos_comunicacao && perfil.recursos_comunicacao.length > 0 ? (
              <>
                <h3 className="mt-4 text-corpo">Recursos de comunicação</h3>
                <ul className="m-0 mt-2 flex list-none flex-wrap gap-2 p-0">
                  {perfil.recursos_comunicacao.map((recurso) => (
                    <li
                      key={recurso}
                      className="rounded-full bg-acento-suave px-3 py-1 text-[0.9375rem] font-semibold text-acento-forte"
                    >
                      {recurso}
                    </li>
                  ))}
                </ul>
              </>
            ) : null}
          </section>
        </Cartao>

        <Cartao asChild>
          <section aria-labelledby="titulo-sensorial">
            <CabecalhoCartao
              id="titulo-sensorial"
              titulo="Sensibilidades sensoriais"
              acao={
                <BotaoAdicionar
                  nome="sensibilidade sensorial"
                  aoClicar={() => setItem({ tipo: "sensibilidade" })}
                />
              }
            />
            {reacoes.length > 0 ? (
              <Tabela rotulo="Sensibilidades sensoriais" className="min-w-[30rem]">
                <thead>
                  <tr>
                    <Th>Situação</Th>
                    <Th>Como reage</Th>
                    <Th>O que ajuda</Th>
                    <Th>
                      <span className="sr-only">Ações</span>
                    </Th>
                  </tr>
                </thead>
                <tbody>
                  {reacoes.map((s) => (
                    <tr key={s.id}>
                      <Td>
                        {s.descricao}
                        {s.sistema ? (
                          <span className="block text-pequeno text-texto-suave">
                            {NOME_SISTEMA[s.sistema]}
                          </span>
                        ) : null}
                        {s.destaque ? (
                          <Selo variante="atencao" className="mt-1">
                            No topo do perfil
                          </Selo>
                        ) : null}
                      </Td>
                      <Td>{s.tipo_resposta ? NOME_RESPOSTA[s.tipo_resposta] : "—"}</Td>
                      <Td>{s.o_que_ajuda || "—"}</Td>
                      <Td className="text-right">
                        <AcoesItem
                          nome={s.descricao}
                          aoEditar={() => setItem({ tipo: "sensibilidade", item: s })}
                          aoRemover={() => setRemovendo(s)}
                        />
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Tabela>
            ) : busca.length === 0 ? (
              <EstadoVazio icone="alerta">Nenhuma sensibilidade registrada.</EstadoVazio>
            ) : null}
            {busca.length > 0 ? (
              <ul className="m-0 mt-4 grid list-none gap-2 p-0">
                {busca.map((s) => (
                  <li key={s.id} className="flex flex-wrap items-baseline justify-between gap-2">
                    <span>
                      {/^busca\b/i.test(s.descricao) ? null : (
                        <span className="font-forte">Busca: </span>
                      )}
                      {s.descricao}
                      {s.o_que_ajuda ? (
                        <span className="text-texto-suave"> · ajuda: {s.o_que_ajuda}</span>
                      ) : null}
                    </span>
                    <AcoesItem
                      nome={s.descricao}
                      aoEditar={() => setItem({ tipo: "sensibilidade", item: s })}
                      aoRemover={() => setRemovendo(s)}
                    />
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        </Cartao>

        <Cartao asChild>
          <section aria-labelledby="titulo-interesses">
            <CabecalhoCartao
              id="titulo-interesses"
              titulo="Preferências e interesses"
              acao={
                <BotaoAdicionar nome="interesse" aoClicar={() => setItem({ tipo: "interesse" })} />
              }
            />
            {perfil.interesses.length > 0 ? (
              <ul className="m-0 grid list-none gap-2 p-0">
                {perfil.interesses.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center justify-between gap-2">
                    <span>
                      <span className="rounded-full bg-acento-suave px-3 py-1 text-[0.9375rem] font-semibold text-acento-forte">
                        {i.descricao}
                      </span>
                      {i.observacao ? (
                        <span className="ml-2 text-pequeno text-texto-suave">{i.observacao}</span>
                      ) : null}
                    </span>
                    <AcoesItem
                      nome={i.descricao}
                      aoEditar={() => setItem({ tipo: "interesse", item: i })}
                      aoRemover={() => setRemovendo(i)}
                    />
                  </li>
                ))}
              </ul>
            ) : (
              <EstadoVazio>Nenhum interesse registrado.</EstadoVazio>
            )}
          </section>
        </Cartao>

        <Cartao asChild>
          <section aria-labelledby="titulo-adaptacoes">
            <CabecalhoCartao
              id="titulo-adaptacoes"
              titulo="Adaptações"
              acao={
                <BotaoAdicionar
                  nome="adaptação"
                  aoClicar={() => setItem({ tipo: "necessidade_adaptacao" })}
                />
              }
            />
            {perfil.necessidades_adaptacao.length > 0 ? (
              <ul className="m-0 grid list-none gap-2 p-0">
                {perfil.necessidades_adaptacao.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-2">
                    <span>
                      {a.descricao}
                      {a.contexto ? (
                        <span className="block text-pequeno text-texto-suave">{a.contexto}</span>
                      ) : null}
                    </span>
                    <AcoesItem
                      nome={a.descricao}
                      aoEditar={() => setItem({ tipo: "necessidade_adaptacao", item: a })}
                      aoRemover={() => setRemovendo(a)}
                    />
                  </li>
                ))}
              </ul>
            ) : (
              <EstadoVazio>Nenhuma adaptação registrada.</EstadoVazio>
            )}
          </section>
        </Cartao>
      </div>

      <Cartao asChild>
        <section aria-labelledby="titulo-clinico">
          <CabecalhoCartao
            id="titulo-clinico"
            titulo="Diagnósticos e histórico"
            acao={
              <span className="flex flex-wrap gap-2">
                <Botao variante="secundario" tamanho="pequeno" onClick={() => setDiagnostico({})}>
                  <Icone nome="mais" />
                  Registrar diagnóstico
                </Botao>
                <Botao
                  variante="secundario"
                  tamanho="pequeno"
                  onClick={() => setEditandoPerfil(true)}
                >
                  Editar perfil
                </Botao>
              </span>
            }
          />
          <div className="grid gap-6 desktop:grid-cols-2">
            <div className="grid content-start gap-4">
              <h3 className="text-corpo">Diagnósticos</h3>
              {perfil.diagnosticos.length > 0 ? (
                <ul className="m-0 grid list-none gap-3 p-0">
                  {perfil.diagnosticos.map((d) => (
                    <li key={d.id} className="grid gap-1 rounded-controle border border-borda p-3">
                      <span className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="font-forte">
                          {d.descricao}
                          {d.cid_codigo ? (
                            <span className="font-normal text-texto-suave">
                              {" "}
                              ({d.cid_versao ?? "CID"} {d.cid_codigo})
                            </span>
                          ) : null}
                        </span>
                        <AcoesItem
                          nome={`diagnóstico ${d.descricao}`}
                          aoEditar={() => setDiagnostico({ diagnostico: d })}
                        />
                      </span>
                      <span className="flex flex-wrap gap-2 text-pequeno text-texto-suave">
                        <Selo
                          variante={d.fonte === "registrado_por_profissional" ? "info" : "neutro"}
                        >
                          {NOME_FONTE[d.fonte]}
                        </Selo>
                        {d.data_diagnostico ? (
                          <span>em {formatarData(d.data_diagnostico)}</span>
                        ) : null}
                        {d.status === "inativo" ? <Selo variante="neutro">Inativo</Selo> : null}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <EstadoVazio>Nenhum diagnóstico registrado.</EstadoVazio>
              )}
            </div>
            <Definicoes
              itens={[
                [
                  "Nível de suporte",
                  perfil.nivel_suporte
                    ? `${perfil.nivel_suporte}${
                        perfil.nivel_suporte_fonte
                          ? `, ${NOME_FONTE[perfil.nivel_suporte_fonte as FonteInformacao] ?? perfil.nivel_suporte_fonte}`
                          : ""
                      }`
                    : "Não informado",
                ],
                ["Gestação e nascimento", historico.gestacao_e_nascimento || "—"],
                [
                  "Desenvolvimento",
                  historico.marcos && historico.marcos.length > 0 ? (
                    <ul className="m-0 grid list-none gap-1 p-0">
                      {historico.marcos.map((m, indice) => (
                        <li key={`${m.marco}-${indice}`}>
                          {m.marco}
                          {m.idade_meses !== undefined ? ` aos ${m.idade_meses} meses` : ""}
                          {m.observacao ? `. ${m.observacao}` : ""}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    "—"
                  ),
                ],
                ["Escola", historico.historico_escolar || "—"],
                ["Atendimentos anteriores", historico.atendimentos_anteriores || "—"],
                ["Observações", historico.observacoes || "—"],
              ]}
            />
          </div>
          {perfil.atualizado_em ? (
            <p className="mt-4 text-pequeno text-texto-suave">
              Última alteração em {formatarDataHora(perfil.atualizado_em)}.
            </p>
          ) : null}
        </section>
      </Cartao>

      <Dialogo
        aberto={editandoPerfil}
        titulo="Editar perfil clínico"
        descricao="Nível de suporte, comunicação e histórico de desenvolvimento."
        aoFechar={() => setEditandoPerfil(false)}
        className="max-w-[48rem]"
      >
        <FormularioPerfil
          perfil={perfil}
          aoCancelar={() => setEditandoPerfil(false)}
          aoEnviar={async (corpo) => {
            const resposta = await cliente.comVersao("put", "/criancas/{id}/perfil-clinico", {
              caminho: { id },
              corpo,
              versao: recurso.dados?.versao,
            });
            recurso.definir(resposta);
            setEditandoPerfil(false);
            setAviso("Perfil clínico salvo.");
          }}
        />
      </Dialogo>

      <Dialogo
        aberto={item !== null}
        titulo={item ? TITULO_ITEM[item.tipo][item.item ? "editar" : "novo"] : ""}
        aoFechar={() => setItem(null)}
      >
        {item ? (
          <FormularioItem
            key={`${item.tipo}-${item.item?.id ?? "novo"}`}
            tipo={item.tipo}
            inicial={item.item}
            aoCancelar={() => setItem(null)}
            aoEnviar={async (corpo) => {
              const salvo = item.item
                ? await cliente.patch("/itens-perfil/{tipo}/{id}", {
                    caminho: { tipo: item.tipo, id: item.item.id },
                    corpo,
                  })
                : await cliente.post("/criancas/{id}/itens-perfil", { caminho: { id }, corpo });
              substituirItem(salvo);
              setItem(null);
              aposMudanca(`${corpo.descricao}: salvo.`);
            }}
          />
        ) : null}
      </Dialogo>

      <DialogoConfirmacao
        aberto={removendo !== null}
        titulo={`Remover ${removendo ? TITULO_ITEM[removendo.tipo].nome : ""}`}
        descricao={`“${removendo?.descricao ?? ""}” sai do perfil. A versão anterior fica no histórico de alterações.`}
        rotuloConfirmar="Remover"
        aoFechar={() => setRemovendo(null)}
        aoConfirmar={async () => {
          if (!removendo) return;
          await cliente.delete("/itens-perfil/{tipo}/{id}", {
            caminho: { tipo: removendo.tipo, id: removendo.id },
          });
          substituirItem(removendo, true);
          setRemovendo(null);
          aposMudanca(`${removendo.descricao}: removido.`);
        }}
      />

      <Dialogo
        aberto={diagnostico !== null}
        titulo={diagnostico?.diagnostico ? "Editar diagnóstico" : "Registrar diagnóstico"}
        descricao="Registre quem informou: o responsável (laudo externo, por exemplo) ou o profissional."
        aoFechar={() => setDiagnostico(null)}
      >
        {diagnostico ? (
          <FormularioDiagnostico
            inicial={diagnostico.diagnostico}
            responsaveis={responsaveis}
            aoCancelar={() => setDiagnostico(null)}
            aoEnviar={async (corpo) => {
              const anterior = diagnostico.diagnostico;
              const salvo = anterior
                ? await cliente.patch("/diagnosticos/{id}", {
                    caminho: { id: anterior.id },
                    corpo,
                  })
                : await cliente.post("/criancas/{id}/diagnosticos", { caminho: { id }, corpo });
              recurso.definir((atual) =>
                atual
                  ? {
                      ...atual,
                      dados: {
                        ...atual.dados,
                        diagnosticos: anterior
                          ? atual.dados.diagnosticos.map((d) => (d.id === salvo.id ? salvo : d))
                          : [...atual.dados.diagnosticos, salvo],
                      },
                    }
                  : atual,
              );
              setDiagnostico(null);
              aposMudanca("Diagnóstico salvo.");
            }}
          />
        ) : null}
      </Dialogo>
    </div>
  );
}

type ItemEntrada = Esquemas["ItemPerfilEntrada"];

function FormularioItem({
  tipo,
  inicial,
  aoEnviar,
  aoCancelar,
}: {
  tipo: TipoItemPerfil;
  inicial?: ItemPerfil;
  aoEnviar: (corpo: ItemEntrada) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "descricao" | "sistema" | "tipo_resposta"
  >();

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const descricao = textoDe(dados, "descricao");
    const corpo: ItemEntrada = { tipo, descricao };
    if (tipo === "sensibilidade") {
      const sistema = textoDe(dados, "sistema");
      const resposta = textoDe(dados, "tipo_resposta");
      if (sistema) corpo.sistema = sistema as NonNullable<ItemEntrada["sistema"]>;
      if (resposta) corpo.tipo_resposta = resposta as NonNullable<ItemEntrada["tipo_resposta"]>;
      corpo.o_que_ajuda = textoDe(dados, "o_que_ajuda");
      corpo.destaque = dados.get("destaque") === "sim";
    }
    if (tipo === "interesse") corpo.observacao = textoDe(dados, "observacao");
    if (tipo === "necessidade_adaptacao") corpo.contexto = textoDe(dados, "contexto");
    void executar(
      {
        descricao: !descricao
          ? "Descreva o item."
          : descricao.length < 2
            ? "Use pelo menos 2 caracteres."
            : undefined,
        sistema:
          tipo === "sensibilidade" && !corpo.sistema ? "Escolha o sistema sensorial." : undefined,
        tipo_resposta:
          tipo === "sensibilidade" && !corpo.tipo_resposta
            ? "Escolha como a criança reage."
            : undefined,
      },
      () => aoEnviar(corpo),
    );
  }

  const rotuloDescricao =
    tipo === "sensibilidade"
      ? "Situação ou estímulo"
      : tipo === "interesse"
        ? "Interesse ou preferência"
        : "Adaptação";

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <AreaTexto
        name="descricao"
        rotulo={rotuloDescricao}
        rows={2}
        maxLength={1000}
        required
        defaultValue={inicial?.descricao}
        erro={erros.descricao}
      />
      {tipo === "sensibilidade" ? (
        <>
          <div className="grid gap-4 desktop:grid-cols-2">
            <Selecao
              name="sistema"
              rotulo="Sistema sensorial"
              defaultValue={inicial?.sistema ?? ""}
              erro={erros.sistema}
            >
              <option value="">Não informado</option>
              {Object.entries(NOME_SISTEMA).map(([valor, rotulo]) => (
                <option key={valor} value={valor}>
                  {rotulo}
                </option>
              ))}
            </Selecao>
            <Selecao
              name="tipo_resposta"
              rotulo="Como reage"
              defaultValue={inicial?.tipo_resposta ?? ""}
              erro={erros.tipo_resposta}
            >
              <option value="">Não informado</option>
              {Object.entries(NOME_RESPOSTA).map(([valor, rotulo]) => (
                <option key={valor} value={valor}>
                  {rotulo}
                </option>
              ))}
            </Selecao>
          </div>
          <AreaTexto
            name="o_que_ajuda"
            rotulo="O que ajuda"
            rows={2}
            defaultValue={inicial?.o_que_ajuda ?? ""}
          />
          <CaixaMarcacao
            name="destaque"
            value="sim"
            rotulo="Mostrar no topo do perfil"
            ajuda="Aparece no alerta sensorial do cabeçalho, para quem for atender."
            defaultChecked={inicial?.destaque ?? false}
          />
        </>
      ) : null}
      {tipo === "interesse" ? (
        <Campo
          name="observacao"
          rotulo="Observação (opcional)"
          defaultValue={inicial?.observacao ?? ""}
        />
      ) : null}
      {tipo === "necessidade_adaptacao" ? (
        <Campo
          name="contexto"
          rotulo="Quando ou onde (opcional)"
          defaultValue={inicial?.contexto ?? ""}
        />
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Salvar"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

type DiagnosticoEntrada = Esquemas["DiagnosticoEntrada"];

function FormularioDiagnostico({
  inicial,
  responsaveis,
  aoEnviar,
  aoCancelar,
}: {
  inicial?: Diagnostico;
  responsaveis: readonly CriancaResponsavel[];
  aoEnviar: (corpo: DiagnosticoEntrada) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "descricao" | "cid_codigo" | "fonte" | "data_diagnostico"
  >();
  const [fonte, setFonte] = useState<FonteInformacao>(
    inicial?.fonte ?? "informado_por_responsavel",
  );
  const hoje = hojeIso();
  const ativos = responsaveis.filter((v) => vinculoAtivo(v, hoje));

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const descricao = textoDe(dados, "descricao");
    const cid = textoDe(dados, "cid_codigo").toUpperCase();
    const data = textoDe(dados, "data_diagnostico");
    const corpo: DiagnosticoEntrada = { descricao, fonte };
    const versaoCid = textoDe(dados, "cid_versao");
    if (versaoCid) corpo.cid_versao = versaoCid as NonNullable<DiagnosticoEntrada["cid_versao"]>;
    if (cid) corpo.cid_codigo = cid;
    if (data) corpo.data_diagnostico = data;
    const informante = textoDe(dados, "informado_por_responsavel_id");
    if (fonte === "informado_por_responsavel" && informante) {
      corpo.informado_por_responsavel_id = informante;
    }
    if (inicial) corpo.status = textoDe(dados, "status") as DiagnosticoEntrada["status"];
    void executar(
      {
        descricao: !descricao
          ? "Descreva o diagnóstico."
          : descricao.length < 2
            ? "Use pelo menos 2 caracteres."
            : undefined,
        cid_codigo:
          cid && !/^[0-9A-Z]{3,4}(\.[0-9A-Z]{1,4})?$/.test(cid)
            ? "Use o formato do CID, como F84.0."
            : cid && !versaoCid
              ? "Escolha a classificação (CID-10 ou CID-11) do código."
              : versaoCid && !cid
                ? "Informe o código ou deixe a classificação em branco."
                : undefined,
        data_diagnostico: data && data > hoje ? "A data não pode estar no futuro." : undefined,
      },
      () => aoEnviar(corpo),
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <Campo
        name="descricao"
        rotulo="Diagnóstico"
        required
        maxLength={500}
        defaultValue={inicial?.descricao}
        erro={erros.descricao}
      />
      <div className="grid gap-4 desktop:grid-cols-2">
        <Selecao
          name="cid_versao"
          rotulo="Classificação (opcional)"
          defaultValue={inicial?.cid_versao ?? ""}
        >
          <option value="">Sem código</option>
          <option value="CID-10">CID-10</option>
          <option value="CID-11">CID-11</option>
        </Selecao>
        <Campo
          name="cid_codigo"
          rotulo="Código (opcional)"
          autoComplete="off"
          defaultValue={inicial?.cid_codigo ?? ""}
          erro={erros.cid_codigo}
        />
      </div>
      <fieldset className="grid gap-2 border-0 p-0">
        <legend className="mb-2 p-0 font-semibold">Fonte da informação</legend>
        {(["informado_por_responsavel", "registrado_por_profissional"] as const).map((valor) => (
          <label key={valor} className="flex min-h-11 cursor-pointer items-center gap-3">
            <input
              type="radio"
              name="fonte"
              value={valor}
              checked={fonte === valor}
              onChange={() => setFonte(valor)}
              className="size-5 accent-acento"
            />
            {valor === "informado_por_responsavel"
              ? "Informado pelo responsável (laudo ou relato da família)"
              : "Registrado por profissional"}
          </label>
        ))}
      </fieldset>
      {fonte === "informado_por_responsavel" && ativos.length > 0 ? (
        <Selecao
          name="informado_por_responsavel_id"
          rotulo="Quem informou (opcional)"
          defaultValue={inicial?.informado_por_responsavel_id ?? ""}
        >
          <option value="">Não registrar</option>
          {ativos.map((v) => (
            <option key={v.responsavel.id} value={v.responsavel.id}>
              {nomeComParentesco(v)}
            </option>
          ))}
        </Selecao>
      ) : null}
      <Campo
        name="data_diagnostico"
        rotulo="Data do diagnóstico (opcional)"
        type="date"
        max={hoje}
        defaultValue={inicial?.data_diagnostico ?? ""}
        erro={erros.data_diagnostico}
      />
      {inicial ? (
        <Selecao name="status" rotulo="Situação" defaultValue={inicial.status ?? "ativo"}>
          <option value="ativo">Ativo</option>
          <option value="inativo">Inativo</option>
        </Selecao>
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Salvar diagnóstico"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

type Marco = { marco: string; idade: string; observacao: string };

function FormularioPerfil({
  perfil,
  aoEnviar,
  aoCancelar,
}: {
  perfil: PerfilClinico;
  aoEnviar: (corpo: Esquemas["PerfilClinicoEntrada"]) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "nivel_suporte" | "nivel_suporte_fonte" | "comunicacao_tipo"
  >();
  const [recursos, setRecursos] = useState<string[]>([...(perfil.recursos_comunicacao ?? [])]);
  const historico = perfil.historico_desenvolvimento ?? {};
  const [marcos, setMarcos] = useState<Marco[]>(
    (historico.marcos ?? []).map((m) => ({
      marco: m.marco,
      idade: m.idade_meses === undefined ? "" : String(m.idade_meses),
      observacao: m.observacao ?? "",
    })),
  );

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const nivel = textoDe(dados, "nivel_suporte");
    const fonteNivel = textoDe(dados, "nivel_suporte_fonte");
    const comunicacao = textoDe(dados, "comunicacao_tipo");
    const corpo: Esquemas["PerfilClinicoEntrada"] = {
      nivel_suporte: nivel ? Number(nivel) : null,
      comunicacao_tipo: (comunicacao ||
        null) as Esquemas["PerfilClinicoEntrada"]["comunicacao_tipo"],
      comunicacao_descricao: textoDe(dados, "comunicacao_descricao") || null,
      recursos_comunicacao: recursos,
      historico_desenvolvimento: {
        gestacao_e_nascimento: textoDe(dados, "gestacao_e_nascimento"),
        marcos: marcos
          .filter((m) => m.marco.trim())
          .map((m) => ({
            marco: m.marco.trim(),
            ...(m.idade.trim() ? { idade_meses: Number(m.idade) } : {}),
            ...(m.observacao.trim() ? { observacao: m.observacao.trim() } : {}),
          })),
        historico_escolar: textoDe(dados, "historico_escolar"),
        atendimentos_anteriores: textoDe(dados, "atendimentos_anteriores"),
        observacoes: textoDe(dados, "observacoes"),
      },
    };
    corpo.nivel_suporte_fonte = nivel && fonteNivel ? (fonteNivel as FonteInformacao) : null;
    void executar(
      {
        nivel_suporte_fonte:
          nivel && !fonteNivel ? "Informe quem indicou o nível de suporte." : undefined,
      },
      () => aoEnviar(corpo),
    );
  }

  function mudarMarco(indice: number, campo: keyof Marco, valor: string) {
    setMarcos((atuais) => atuais.map((m, i) => (i === indice ? { ...m, [campo]: valor } : m)));
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-5">
      <div className="grid gap-4 desktop:grid-cols-2">
        <Selecao
          name="nivel_suporte"
          rotulo="Nível de suporte (opcional)"
          defaultValue={perfil.nivel_suporte ? String(perfil.nivel_suporte) : ""}
          erro={erros.nivel_suporte}
        >
          <option value="">Não informado</option>
          <option value="1">1</option>
          <option value="2">2</option>
          <option value="3">3</option>
        </Selecao>
        <Selecao
          name="nivel_suporte_fonte"
          rotulo="Quem indicou o nível"
          defaultValue={perfil.nivel_suporte_fonte ?? ""}
          erro={erros.nivel_suporte_fonte}
        >
          <option value="">Selecione</option>
          <option value="informado_por_responsavel">Informado pelo responsável</option>
          <option value="registrado_por_profissional">Registrado por profissional</option>
        </Selecao>
      </div>
      <Selecao
        name="comunicacao_tipo"
        rotulo="Comunicação"
        defaultValue={perfil.comunicacao_tipo ?? ""}
        erro={erros.comunicacao_tipo}
      >
        <option value="">Não informado</option>
        <option value="verbal">Verbal</option>
        <option value="nao_verbal">Não verbal</option>
      </Selecao>
      <AreaTexto
        name="comunicacao_descricao"
        rotulo="Como se comunica"
        defaultValue={perfil.comunicacao_descricao ?? ""}
      />
      <EditorChips
        rotulo="Recursos de comunicação"
        nomeItem="recurso"
        valores={recursos}
        aoMudar={setRecursos}
        ajuda="Por exemplo: CAA, cartões com figuras, gestos. Enter adiciona."
      />
      <AreaTexto
        name="gestacao_e_nascimento"
        rotulo="Gestação e nascimento"
        defaultValue={historico.gestacao_e_nascimento ?? ""}
      />
      <fieldset className="grid gap-3 border-0 p-0">
        <legend className="mb-2 p-0 font-semibold">Marcos do desenvolvimento</legend>
        {marcos.map((m, indice) => (
          <div
            key={indice}
            className="grid items-end gap-3 rounded-controle border border-borda p-3 desktop:grid-cols-[minmax(0,2fr)_8rem_minmax(0,2fr)_auto]"
          >
            <Campo
              rotulo={`Marco ${indice + 1}`}
              value={m.marco}
              onChange={(e) => mudarMarco(indice, "marco", e.target.value)}
            />
            <Campo
              rotulo="Idade (meses)"
              type="number"
              min={0}
              inputMode="numeric"
              value={m.idade}
              onChange={(e) => mudarMarco(indice, "idade", e.target.value)}
            />
            <Campo
              rotulo="Observação"
              value={m.observacao}
              onChange={(e) => mudarMarco(indice, "observacao", e.target.value)}
            />
            <Botao
              variante="texto"
              tamanho="pequeno"
              onClick={() => setMarcos((atuais) => atuais.filter((_, i) => i !== indice))}
            >
              Remover <span className="sr-only">marco {indice + 1}</span>
            </Botao>
          </div>
        ))}
        <Botao
          variante="secundario"
          tamanho="pequeno"
          className="w-fit"
          onClick={() =>
            setMarcos((atuais) => [...atuais, { marco: "", idade: "", observacao: "" }])
          }
        >
          <Icone nome="mais" />
          Adicionar marco
        </Botao>
      </fieldset>
      <AreaTexto
        name="historico_escolar"
        rotulo="Escola"
        defaultValue={historico.historico_escolar ?? ""}
      />
      <AreaTexto
        name="atendimentos_anteriores"
        rotulo="Atendimentos anteriores"
        defaultValue={historico.atendimentos_anteriores ?? ""}
      />
      <AreaTexto
        name="observacoes"
        rotulo="Observações"
        defaultValue={historico.observacoes ?? ""}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Salvar perfil"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
