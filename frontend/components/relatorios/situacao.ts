import type { NomeIcone } from "@/components/ui/icone";
import type { RelatorioResumo } from "@/lib/api/tipos";
import { formatarData } from "@/lib/formatos";

/** Intervalo da consulta enquanto o PDF é gerado em segundo plano. */
export const INTERVALO_PDF = 3000;

type Situacao = {
  rotulo: string;
  variante: "ok" | "atencao" | "neutro" | "info";
  icone: NomeIcone;
};

/** Situação mostrada ao usuário: rascunho, gerando PDF, só a equipe ou liberado. */
export function situacaoRelatorio(r: RelatorioResumo): Situacao {
  switch (r.status) {
    case "rascunho":
      return { rotulo: "Rascunho", variante: "neutro", icone: "registrar" };
    case "finalizado":
      return r.pdf_disponivel
        ? { rotulo: "Finalizado · só a equipe", variante: "info", icone: "cadeado" }
        : { rotulo: "Gerando PDF…", variante: "atencao", icone: "relogio" };
    case "liberado_responsaveis":
      return {
        rotulo: "Liberado aos responsáveis",
        variante: "ok",
        icone: "olho",
      };
  }
}

export const gerandoPdf = (r: RelatorioResumo) => r.status === "finalizado" && !r.pdf_disponivel;

export const textoPeriodoRelatorio = (r: Pick<RelatorioResumo, "periodo_inicio" | "periodo_fim">) =>
  `${formatarData(r.periodo_inicio)} a ${formatarData(r.periodo_fim)}`;
