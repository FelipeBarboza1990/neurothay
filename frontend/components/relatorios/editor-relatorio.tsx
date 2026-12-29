"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";

import { GraficoObjetivo } from "@/components/evolucao/aba-evolucao";
import { ConfirmarLiberacao, useBaixarPdf } from "@/components/relatorios/acoes-relatorio";
import {
  gerandoPdf,
  INTERVALO_PDF,
  situacaoRelatorio,
  textoPeriodoRelatorio,
} from "@/components/relatorios/situacao";
import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { Icone } from "@/components/ui/icone";
import { Selo } from "@/components/ui/selo";
import { ErroApi, mensagemDeErro } from "@/lib/api/erros";
import type { CriancaResponsavel, Evolucao, Relatorio, SecaoRelatorio } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarDataHora } from "@/lib/formatos";
import { formatarNumero, textoVariacao } from "@/lib/plano";

type RelatorioVersionado = { dados: Relatorio; versao: string | undefined };
/** Seção em edição, com chave estável para a lista (não vai para a API). */
type Secao = { chave: string; secao: SecaoRelatorio };

let contador = 0;
const comChave = (secao: SecaoRelatorio): Secao => ({ chave: `s${++contador}`, secao });

/**
 * Relatório aberto: dados do período montados pela API (objetivos, medidas, gráficos e
 * frequência, congelados ao finalizar) e as seções de texto, escritas pela profissional.
 */
export function EditorRelatorio({
  relatorioId,
  responsaveis,
  aoVoltar,
}: {
  relatorioId: string;
  responsaveis: readonly CriancaResponsavel[];
  aoVoltar: () => void;
}) {
  const { cliente } = useSessao();
  const recurso = useRecurso<RelatorioVersionado>(
    useCallback(
      (signal: AbortSignal) =>
        cliente.comVersao("get", "/relatorios/{id}", { caminho: { id: relatorioId }, signal }),
      [cliente, relatorioId],
    ),
  );
  const relatorio = recurso.dados?.dados;
  const emGeracao = relatorio ? gerandoPdf(relatorio) : false;
  const { recarregar } = recurso;
  useEffect(() => {
    if (!emGeracao) return;
    const relogio = setInterval(recarregar, INTERVALO_PDF);
    return () => clearInterval(relogio);
  }, [emGeracao, recarregar]);

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <Botao variante="texto" className="w-fit px-0" onClick={aoVoltar}>
        <Icone nome="seta" className="rotate-180" />
        Voltar aos relatórios
      </Botao>
      {recurso.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{recurso.erro}</p>
        </Aviso>
      ) : null}
      {recurso.carregando && !relatorio ? (
        <p role="status" className="text-texto-suave">
          Carregando o relatório…
        </p>
      ) : null}
      {recurso.dados && relatorio ? (
        relatorio.status === "rascunho" ? (
          <Rascunho
            key={recurso.dados.versao ?? relatorio.id}
            relatorio={relatorio}
            versao={recurso.dados.versao}
            aoMudar={(novo) => recurso.definir(novo)}
            aoConflito={recarregar}
          />
        ) : (
          <Fechado
            relatorio={relatorio}
            responsaveis={responsaveis}
            aoLiberar={(r) => recurso.definir((atual) => ({ dados: r, versao: atual?.versao }))}
          />
        )
      ) : null}
    </div>
  );
}

function Cabecalho({ relatorio, children }: { relatorio: Relatorio; children?: ReactNode }) {
  const situacao = situacaoRelatorio(relatorio);
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="grid gap-1">
        <h2 className="m-0 text-[1.25rem]">{relatorio.titulo}</h2>
        <p className="flex flex-wrap items-center gap-2 text-texto-suave">
          {textoPeriodoRelatorio(relatorio)}
          {relatorio.autor_nome ? ` · ${relatorio.autor_nome}` : ""}
          <Selo variante={situacao.variante} icone={situacao.icone}>
            {situacao.rotulo}
          </Selo>
        </p>
      </div>
      {children}
    </div>
  );
}

function AvisoSemConclusoes() {
  return (
    <Aviso variante="info" icone="info" titulo="O sistema não escreve conclusões">
      <p>
        O NeuroThay só reúne os dados registrados no período: objetivos, medidas, gráficos e
        frequência. Interpretações, conclusões e recomendações são escritas por você, nas seções de
        texto.
      </p>
    </Aviso>
  );
}

function Rascunho({
  relatorio,
  versao,
  aoMudar,
  aoConflito,
}: {
  relatorio: Relatorio;
  versao: string | undefined;
  aoMudar: (novo: RelatorioVersionado) => void;
  aoConflito: () => void;
}) {
  const { cliente } = useSessao();
  const [titulo, setTitulo] = useState(relatorio.titulo);
  const [secoes, setSecoes] = useState<Secao[]>(() =>
    (relatorio.conteudo?.secoes ?? []).map(comChave),
  );
  const [alterado, setAlterado] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string>();
  const [aviso, setAviso] = useState<string>();
  const [finalizando, setFinalizando] = useState(false);
  const dados = relatorio.dados;

  function mudar(chave: string, parcial: Partial<SecaoRelatorio>) {
    setSecoes((atual) =>
      atual.map((s) => (s.chave === chave ? { chave, secao: { ...s.secao, ...parcial } } : s)),
    );
    setAlterado(true);
  }

  /** Grava título e seções (If-Match); devolve o relatório e a versão nova. */
  async function gravar(): Promise<RelatorioVersionado> {
    const novo = await cliente.comVersao("patch", "/relatorios/{id}", {
      caminho: { id: relatorio.id },
      versao,
      corpo: { titulo: titulo.trim(), conteudo: { secoes: secoes.map((s) => s.secao) } },
    });
    setAlterado(false);
    return novo;
  }

  async function salvar() {
    if (titulo.trim().length < 2) {
      setErro("Dê um título ao relatório (pelo menos 2 caracteres).");
      return;
    }
    setSalvando(true);
    setErro(undefined);
    setAviso(undefined);
    try {
      aoMudar(await gravar());
    } catch (falha) {
      if (falha instanceof ErroApi && falha.status === 412) {
        setErro(
          "Este relatório foi alterado por outra pessoa. Recarregue para ver a versão atual antes de editar.",
        );
      } else setErro(mensagemDeErro(falha));
    } finally {
      setSalvando(false);
    }
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <Cabecalho relatorio={relatorio}>
        <div className="flex flex-wrap gap-2">
          <Botao variante="secundario" onClick={() => void salvar()} disabled={salvando}>
            {salvando ? "Salvando…" : "Salvar rascunho"}
          </Botao>
          <Botao onClick={() => setFinalizando(true)}>
            <Icone nome="cadeado" />
            Finalizar
          </Botao>
        </div>
      </Cabecalho>
      <p role="status" className="sr-only">
        {aviso}
      </p>
      {erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{erro}</p>
          {erro.includes("outra pessoa") ? (
            <Botao variante="secundario" tamanho="pequeno" onClick={aoConflito}>
              Recarregar
            </Botao>
          ) : null}
        </Aviso>
      ) : null}
      {alterado ? <p className="text-pequeno text-texto-suave">Há alterações não salvas.</p> : null}
      <AvisoSemConclusoes />
      <Campo
        rotulo="Título do relatório"
        value={titulo}
        maxLength={200}
        onChange={(e) => {
          setTitulo(e.target.value);
          setAlterado(true);
        }}
      />
      {dados ? <ResumoPeriodo dados={dados} /> : null}
      <ol className="m-0 grid list-none gap-4 p-0">
        {secoes.map((s, indice) => (
          <li key={s.chave}>
            <SecaoEditavel
              secao={s.secao}
              numero={indice + 1}
              dados={dados}
              aoMudar={(parcial) => mudar(s.chave, parcial)}
              aoRemover={() => {
                setSecoes((atual) => atual.filter((x) => x.chave !== s.chave));
                setAlterado(true);
              }}
            />
          </li>
        ))}
      </ol>
      <Botao
        variante="secundario"
        className="w-fit"
        onClick={() => {
          setSecoes((atual) => [...atual, comChave({ tipo: "texto", titulo: "", texto: "" })]);
          setAlterado(true);
        }}
      >
        <Icone nome="mais" />
        Adicionar seção de texto
      </Botao>

      <DialogoConfirmacao
        aberto={finalizando}
        titulo="Finalizar o relatório?"
        descricao="Depois de finalizado, o relatório não pode mais ser editado: o conteúdo e os dados do período ficam congelados e o PDF é gerado em segundo plano."
        rotuloConfirmar="Finalizar e gerar PDF"
        aoFechar={() => setFinalizando(false)}
        aoConfirmar={async () => {
          if (titulo.trim().length < 2) throw new Error("Dê um título ao relatório antes.");
          const atual = alterado ? (await gravar()).versao : versao;
          const finalizado = await cliente.post("/relatorios/{id}/finalizar", {
            caminho: { id: relatorio.id },
          });
          setFinalizando(false);
          setAviso("Relatório finalizado. O PDF está sendo gerado.");
          aoMudar({ dados: finalizado, versao: atual });
        }}
      >
        {alterado ? (
          <p className="text-pequeno text-texto-suave">
            As alterações não salvas serão gravadas antes de finalizar.
          </p>
        ) : null}
      </DialogoConfirmacao>
    </div>
  );
}

function Fechado({
  relatorio,
  responsaveis,
  aoLiberar,
}: {
  relatorio: Relatorio;
  responsaveis: readonly CriancaResponsavel[];
  aoLiberar: (relatorio: Relatorio) => void;
}) {
  const baixar = useBaixarPdf();
  const [liberando, setLiberando] = useState(false);
  const [aviso, setAviso] = useState<string>();
  const dados = relatorio.dados;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <Cabecalho relatorio={relatorio}>
        <div className="flex flex-wrap gap-2">
          {relatorio.pdf_disponivel ? (
            <Botao
              variante="secundario"
              disabled={baixar.baixando !== null}
              onClick={() => void baixar.baixar(relatorio.id)}
            >
              <Icone nome="baixar" />
              Baixar PDF
            </Botao>
          ) : null}
          {relatorio.status === "finalizado" && relatorio.pdf_disponivel ? (
            <Botao onClick={() => setLiberando(true)}>
              <Icone nome="olho" />
              Liberar aos responsáveis
            </Botao>
          ) : null}
        </div>
      </Cabecalho>
      {aviso ? (
        <Aviso variante="ok" role="status">
          <p>{aviso}</p>
        </Aviso>
      ) : null}
      {gerandoPdf(relatorio) ? (
        <Aviso variante="neutro" icone="relogio" role="status">
          <p>
            Gerando o PDF em segundo plano. Esta tela se atualiza sozinha quando ele ficar pronto.
          </p>
        </Aviso>
      ) : null}
      {baixar.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{baixar.erro}</p>
        </Aviso>
      ) : null}
      <p className="text-pequeno text-texto-suave">
        {relatorio.finalizado_em
          ? `Finalizado em ${formatarDataHora(relatorio.finalizado_em)}`
          : ""}
        {relatorio.liberado_em
          ? ` · liberado aos responsáveis em ${formatarDataHora(relatorio.liberado_em)}`
          : " · visível só para a equipe"}
        . O conteúdo não pode mais ser alterado.
      </p>
      {dados ? <ResumoPeriodo dados={dados} /> : null}
      <ol className="m-0 grid list-none gap-4 p-0">
        {(relatorio.conteudo?.secoes ?? []).map((s, indice) => (
          <li key={`${s.tipo}-${indice}`}>
            <Cartao asChild>
              <section className="grid gap-3">
                <h3 className="m-0 text-[1.0625rem]">{tituloSecao(s, indice + 1, dados)}</h3>
                <DadosSecao secao={s} dados={dados} />
                {s.texto ? (
                  <p className="whitespace-pre-line">{s.texto}</p>
                ) : (
                  <p className="text-texto-suave">Sem texto nesta seção.</p>
                )}
              </section>
            </Cartao>
          </li>
        ))}
      </ol>
      <ConfirmarLiberacao
        relatorio={liberando ? relatorio : null}
        responsaveis={responsaveis}
        aoFechar={() => setLiberando(false)}
        aoLiberar={(r) => {
          setLiberando(false);
          setAviso("Relatório liberado. Os responsáveis com acesso ao portal já podem vê-lo.");
          aoLiberar(r);
        }}
      />
    </div>
  );
}

const NOME_TIPO_SECAO: Record<SecaoRelatorio["tipo"], string> = {
  texto: "Texto",
  objetivo: "Objetivo",
  frequencia: "Frequência",
  habilidades: "Habilidades",
};

function objetivoDa(secao: SecaoRelatorio, dados: Evolucao | undefined) {
  return dados?.objetivos.find((o) => o.objetivo_base_id === secao.objetivo_base_id);
}

function tituloSecao(secao: SecaoRelatorio, numero: number, dados: Evolucao | undefined): string {
  const base =
    secao.titulo?.trim() ||
    (secao.tipo === "objetivo" ? objetivoDa(secao, dados)?.descricao : undefined) ||
    NOME_TIPO_SECAO[secao.tipo];
  return `${numero}. ${base}`;
}

function SecaoEditavel({
  secao,
  numero,
  dados,
  aoMudar,
  aoRemover,
}: {
  secao: SecaoRelatorio;
  numero: number;
  dados: Evolucao | undefined;
  aoMudar: (parcial: Partial<SecaoRelatorio>) => void;
  aoRemover: () => void;
}) {
  const nome = tituloSecao(secao, numero, dados);
  return (
    <Cartao asChild>
      <section aria-label={nome} className="grid gap-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h3 className="m-0 text-[1.0625rem]">{nome}</h3>
          <Botao tamanho="pequeno" variante="texto" onClick={aoRemover}>
            Remover<span className="sr-only"> a seção {nome}</span>
          </Botao>
        </div>
        {secao.tipo === "texto" ? (
          <Campo
            rotulo="Título da seção"
            value={secao.titulo ?? ""}
            maxLength={200}
            onChange={(e) => aoMudar({ titulo: e.target.value })}
          />
        ) : null}
        <DadosSecao secao={secao} dados={dados} />
        {secao.tipo === "objetivo" || secao.tipo === "habilidades" ? (
          <CaixaMarcacao
            rotulo="Incluir o gráfico no PDF"
            checked={secao.incluir_grafico ?? false}
            onChange={(e) => aoMudar({ incluir_grafico: e.target.checked })}
          />
        ) : null}
        <AreaTexto
          rotulo={secao.tipo === "texto" ? "Texto" : "Seu comentário"}
          ajuda={secao.tipo === "texto" ? undefined : "Opcional. Aparece abaixo dos dados no PDF."}
          value={secao.texto ?? ""}
          rows={4}
          maxLength={10000}
          onChange={(e) => aoMudar({ texto: e.target.value })}
        />
      </section>
    </Cartao>
  );
}

/** Dados montados pela API para a seção (nunca um texto gerado). */
function DadosSecao({ secao, dados }: { secao: SecaoRelatorio; dados: Evolucao | undefined }) {
  if (!dados) return null;
  if (secao.tipo === "objetivo") {
    const o = objetivoDa(secao, dados);
    if (!o) {
      return <p className="text-texto-suave">Sem dados deste objetivo no período.</p>;
    }
    return (
      <>
        {secao.incluir_grafico ? (
          <GraficoObjetivo objetivo={o} periodo={dados.periodo} />
        ) : (
          <p className="text-pequeno text-texto-suave">
            {o.serie.length} {o.serie.length === 1 ? "medida" : "medidas"} no período
            {o.media_periodo !== null ? ` · média ${formatarNumero(o.media_periodo)}` : ""}
          </p>
        )}
        {o.delta !== null ? (
          <p className="text-pequeno text-texto-suave">
            Em relação ao período de comparação: {textoVariacao(o.tipo_medida, o.delta)}
          </p>
        ) : null}
      </>
    );
  }
  if (secao.tipo === "frequencia") return <TextoFrequencia dados={dados} />;
  if (secao.tipo === "habilidades") {
    if (dados.habilidades.length === 0) {
      return <p className="text-texto-suave">Sem habilidades medidas no período.</p>;
    }
    return (
      <ul className="m-0 grid gap-1 pl-5">
        {dados.habilidades.map((h) => (
          <li key={h.habilidade_id}>
            {h.nome}:{" "}
            {h.media_periodo !== null
              ? `média ${formatarNumero(h.media_periodo)} de 100`
              : "sem medidas no período"}
            {h.delta !== null ? ` (${textoVariacao("normalizado", h.delta)})` : ""}
          </li>
        ))}
      </ul>
    );
  }
  return null;
}

function TextoFrequencia({ dados }: { dados: Evolucao }) {
  const f = dados.frequencia;
  return (
    <p className="text-pequeno text-texto-suave">
      {f.previstas} sessões previstas · {f.realizadas} realizadas · {f.faltas}{" "}
      {f.faltas === 1 ? "falta" : "faltas"} · {f.canceladas}{" "}
      {f.canceladas === 1 ? "cancelada" : "canceladas"}
      {f.taxa_presenca !== null ? ` · ${formatarNumero(f.taxa_presenca)}% de presença` : ""}
    </p>
  );
}

/** Quadro dos dados do período, como a API os montou. */
function ResumoPeriodo({ dados }: { dados: Evolucao }) {
  const c = dados.contagem_objetivos;
  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-dados-periodo" className="grid gap-2">
        <TituloCartao id="titulo-dados-periodo" className="mb-0">
          Dados do período
        </TituloCartao>
        <p className="text-pequeno text-texto-suave">
          Reunidos das sessões finalizadas (sessões invalidadas não entram)
          {dados.comparacao ? ", com comparação com o período anterior escolhido" : ""}.
        </p>
        <TextoFrequencia dados={dados} />
        <p className="text-pequeno text-texto-suave">
          Objetivos: {c.em_andamento} em andamento · {c.alcancado} alcançados · {c.suspenso}{" "}
          suspensos · {c.reavaliar} para reavaliar
        </p>
      </section>
    </Cartao>
  );
}
