import type { AtividadeCasa, Comunicado, Relatorio, RelatorioResumo } from "@/lib/api/tipos";
import { LUCAS } from "@/tests/dados-agenda";
import { EVOLUCAO } from "@/tests/dados-plano";

export function resumoRelatorio(dados: Partial<RelatorioResumo> & { id: string }): RelatorioResumo {
  return {
    titulo: "Evolução em fonoaudiologia",
    periodo_inicio: "2025-12-01",
    periodo_fim: "2026-02-28",
    status: "rascunho",
    autor_nome: "Ana Souza",
    finalizado_em: null,
    liberado_em: null,
    pdf_disponivel: false,
    ...dados,
  };
}

export function relatorio(dados: Partial<Relatorio> & { id: string }): Relatorio {
  return {
    ...resumoRelatorio(dados),
    crianca_id: LUCAS,
    comparacao_inicio: null,
    comparacao_fim: null,
    dados: { ...EVOLUCAO, periodo: { de: "2025-12-01", ate: "2026-02-28" } },
    conteudo: {
      secoes: [
        { tipo: "texto", titulo: "Introdução", texto: "" },
        {
          tipo: "objetivo",
          titulo: EVOLUCAO.objetivos[0]?.descricao ?? "",
          objetivo_base_id: "base-ob-pct",
          incluir_grafico: true,
          texto: "",
        },
        { tipo: "frequencia", titulo: "Frequência", texto: "" },
        { tipo: "texto", titulo: "Considerações finais", texto: "" },
      ],
    },
    ...dados,
  } as Relatorio;
}

export function atividade(dados: Partial<AtividadeCasa> & { id: string }): AtividadeCasa {
  return {
    crianca_id: LUCAS,
    titulo: "Escolher com cartões no lanche",
    instrucoes: "Mostre dois cartões e espere ele apontar.",
    profissional_nome: "Ana Souza",
    status: "rascunho",
    publicada_em: null,
    ...dados,
  };
}

export function comunicado(dados: Partial<Comunicado> & { id: string }): Comunicado {
  return {
    titulo: "Reunião de pais em 20/03",
    corpo: "Às 18h, na sala de espera.",
    alcance: "todos_responsaveis",
    autor_nome: "Lia Recepção",
    publicado_em: null,
    ...dados,
  };
}
