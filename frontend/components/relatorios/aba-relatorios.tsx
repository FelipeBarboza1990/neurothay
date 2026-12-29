"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { EditorRelatorio } from "@/components/relatorios/editor-relatorio";
import { ConfirmarLiberacao, useBaixarPdf } from "@/components/relatorios/acoes-relatorio";
import {
  gerandoPdf,
  INTERVALO_PDF,
  situacaoRelatorio,
  textoPeriodoRelatorio,
} from "@/components/relatorios/situacao";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Icone } from "@/components/ui/icone";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import type { CriancaResponsavel, Relatorio, RelatorioResumo } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { hojeIso } from "@/lib/formatos";
import { somarDias } from "@/lib/tempo";
import { textoDe } from "@/lib/validacao";

/**
 * Aba "Relatórios" do perfil (protótipo crianca.html): relatórios de evolução por período,
 * com rascunho, finalização (PDF gerado em segundo plano) e liberação aos responsáveis.
 * Só o profissional da equipe chega aqui; o texto é sempre escrito por ele.
 */
export function AbaRelatorios({
  criancaId,
  responsaveis,
}: {
  criancaId: string;
  responsaveis: readonly CriancaResponsavel[];
}) {
  const { cliente } = useSessao();
  const [aberto, setAberto] = useState<string | null>(null);
  const [gerando, setGerando] = useState(false);
  const [liberando, setLiberando] = useState<RelatorioResumo | null>(null);
  const [aviso, setAviso] = useState<string>();
  const baixar = useBaixarPdf();

  const lista = useRecurso<readonly RelatorioResumo[]>(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/criancas/{id}/relatorios", { caminho: { id: criancaId }, signal })
          .then(({ dados }) => dados),
      [cliente, criancaId],
    ),
  );
  const algumGerando = (lista.dados ?? []).some(gerandoPdf);
  const { recarregar } = lista;
  useEffect(() => {
    if (!algumGerando || aberto) return;
    const relogio = setInterval(recarregar, INTERVALO_PDF);
    return () => clearInterval(relogio);
  }, [algumGerando, aberto, recarregar]);

  if (aberto) {
    return (
      <EditorRelatorio
        relatorioId={aberto}
        responsaveis={responsaveis}
        aoVoltar={() => {
          setAberto(null);
          recarregar();
        }}
      />
    );
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <Cartao asChild>
        <section aria-labelledby="titulo-relatorios" className="grid gap-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <TituloCartao id="titulo-relatorios" className="mb-1">
                Relatórios de evolução
              </TituloCartao>
              <p className="text-texto-suave">
                Em PDF, por período. Os responsáveis só veem os relatórios liberados.
              </p>
            </div>
            <Botao onClick={() => setGerando(true)}>
              <Icone nome="documento" />
              Novo relatório
            </Botao>
          </div>
          {aviso ? (
            <Aviso variante="ok" role="status">
              <p>{aviso}</p>
            </Aviso>
          ) : null}
          {lista.erro || baixar.erro ? (
            <Aviso variante="atencao" role="alert">
              <p>{lista.erro ?? baixar.erro}</p>
            </Aviso>
          ) : null}
          {lista.carregando && !lista.dados ? (
            <p role="status" className="text-texto-suave">
              Carregando os relatórios…
            </p>
          ) : null}
          {lista.dados && lista.dados.length === 0 ? (
            <EstadoVazio icone="documento">Nenhum relatório para esta criança ainda.</EstadoVazio>
          ) : null}
          {lista.dados && lista.dados.length > 0 ? (
            <Tabela rotulo="Relatórios da criança">
              <thead>
                <tr>
                  <Th>Relatório</Th>
                  <Th>Período</Th>
                  <Th>Autoria</Th>
                  <Th>Situação</Th>
                  <Th>
                    <span className="sr-only">Ações</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {lista.dados.map((r) => {
                  const situacao = situacaoRelatorio(r);
                  return (
                    <tr key={r.id}>
                      <Td className="font-forte">{r.titulo}</Td>
                      <Td>{textoPeriodoRelatorio(r)}</Td>
                      <Td>{r.autor_nome ?? "—"}</Td>
                      <Td>
                        <Selo variante={situacao.variante} icone={situacao.icone}>
                          {situacao.rotulo}
                        </Selo>
                      </Td>
                      <Td>
                        <div className="flex flex-wrap gap-2">
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => setAberto(r.id)}
                          >
                            {r.status === "rascunho" ? "Editar" : "Abrir"}
                            <span className="sr-only"> {r.titulo}</span>
                          </Botao>
                          {r.pdf_disponivel ? (
                            <Botao
                              tamanho="pequeno"
                              variante="secundario"
                              disabled={baixar.baixando === r.id}
                              onClick={() => void baixar.baixar(r.id)}
                            >
                              <Icone nome="baixar" />
                              PDF<span className="sr-only"> de {r.titulo}</span>
                            </Botao>
                          ) : null}
                          {r.status === "finalizado" && r.pdf_disponivel ? (
                            <Botao
                              tamanho="pequeno"
                              variante="secundario"
                              onClick={() => setLiberando(r)}
                            >
                              <Icone nome="olho" />
                              Liberar aos responsáveis
                              <span className="sr-only"> {r.titulo}</span>
                            </Botao>
                          ) : null}
                        </div>
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Tabela>
          ) : null}
          {algumGerando ? (
            <p role="status" className="text-pequeno text-texto-suave">
              O PDF está sendo gerado. A lista se atualiza sozinha.
            </p>
          ) : null}
        </section>
      </Cartao>
      <Aviso variante="neutro" icone="escudo">
        <p>
          Finalizar um relatório não o libera para a família. A liberação é um passo separado, feito
          por quem assina o relatório, e fica registrada na trilha de auditoria.
        </p>
      </Aviso>

      <Dialogo
        aberto={gerando}
        titulo="Novo relatório de evolução"
        aoFechar={() => setGerando(false)}
      >
        {gerando ? (
          <FormularioNovoRelatorio
            criancaId={criancaId}
            aoCancelar={() => setGerando(false)}
            aoCriar={(r) => {
              setGerando(false);
              setAberto(r.id);
            }}
          />
        ) : null}
      </Dialogo>
      <ConfirmarLiberacao
        relatorio={liberando}
        responsaveis={responsaveis}
        aoFechar={() => setLiberando(null)}
        aoLiberar={(r) => {
          setLiberando(null);
          lista.definir((atual) => atual?.map((item) => (item.id === r.id ? r : item)));
          setAviso("Relatório liberado. Os responsáveis com acesso ao portal já podem vê-lo.");
        }}
      />
    </div>
  );
}

type CamposNovo = "titulo" | "periodo_inicio" | "periodo_fim" | "comparacao_inicio";

function FormularioNovoRelatorio({
  criancaId,
  aoCriar,
  aoCancelar,
}: {
  criancaId: string;
  aoCriar: (relatorio: Relatorio) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CamposNovo>();
  const hoje = hojeIso();

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const titulo = textoDe(dados, "titulo");
    const de = textoDe(dados, "periodo_inicio");
    const ate = textoDe(dados, "periodo_fim");
    const compDe = textoDe(dados, "comparacao_inicio");
    const compAte = textoDe(dados, "comparacao_fim");
    void executar(
      {
        titulo: titulo.length < 2 ? "Dê um título ao relatório." : undefined,
        periodo_inicio: !de || !ate ? "Informe o período." : undefined,
        periodo_fim:
          de && ate && de > ate
            ? "A data final precisa ser depois da inicial."
            : ate > hoje
              ? "O período não pode terminar no futuro."
              : undefined,
        comparacao_inicio:
          Boolean(compDe) !== Boolean(compAte)
            ? "Informe as duas datas da comparação, ou nenhuma."
            : compDe && compAte && compDe > compAte
              ? "A data final da comparação precisa ser depois da inicial."
              : undefined,
      },
      async () => {
        aoCriar(
          await cliente.post("/criancas/{id}/relatorios", {
            caminho: { id: criancaId },
            corpo: {
              titulo,
              periodo_inicio: de,
              periodo_fim: ate,
              ...(compDe && compAte ? { comparacao_inicio: compDe, comparacao_fim: compAte } : {}),
            },
          }),
        );
      },
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <p className="text-texto-suave">
        O rascunho já vem com os dados do período: objetivos, medidas, gráficos e frequência. Os
        textos você escreve em seguida.
      </p>
      <Campo
        name="titulo"
        rotulo="Título"
        defaultValue="Relatório de evolução"
        maxLength={200}
        erro={erros.titulo}
      />
      <div className="grid gap-4 desktop:grid-cols-2">
        <Campo
          name="periodo_inicio"
          type="date"
          rotulo="Período: de"
          defaultValue={somarDias(hoje, -90)}
          max={hoje}
          erro={erros.periodo_inicio}
        />
        <Campo
          name="periodo_fim"
          type="date"
          rotulo="Período: até"
          defaultValue={hoje}
          max={hoje}
          erro={erros.periodo_fim}
        />
      </div>
      <fieldset className="grid gap-3">
        <legend className="font-semibold">Comparar com outro período (opcional)</legend>
        <div className="grid gap-4 desktop:grid-cols-2">
          <Campo
            name="comparacao_inicio"
            type="date"
            rotulo="Comparação: de"
            max={hoje}
            erro={erros.comparacao_inicio}
          />
          <Campo name="comparacao_fim" type="date" rotulo="Comparação: até" max={hoje} />
        </div>
      </fieldset>
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Criar rascunho"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
