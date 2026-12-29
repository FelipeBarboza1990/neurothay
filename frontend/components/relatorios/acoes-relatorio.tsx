"use client";

import { useState } from "react";

import { textoPeriodoRelatorio } from "@/components/relatorios/situacao";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { mensagemDeErro } from "@/lib/api/erros";
import type { CriancaResponsavel, Relatorio, RelatorioResumo } from "@/lib/api/tipos";
import { useSessao } from "@/lib/autenticacao/sessao";
import { nomeComParentesco, vinculoAtivo } from "@/lib/criancas";
import { hojeIso } from "@/lib/formatos";

/**
 * Baixa o PDF: a API devolve uma URL assinada de 5 minutos, aberta numa nova aba
 * (o arquivo não passa pelo aplicativo nem fica guardado no navegador).
 */
export function useBaixarPdf() {
  const { cliente } = useSessao();
  const [baixando, setBaixando] = useState<string | null>(null);
  const [erro, setErro] = useState<string>();
  async function baixar(id: string) {
    setBaixando(id);
    setErro(undefined);
    try {
      const { url } = await cliente.get("/relatorios/{id}/pdf", { caminho: { id } });
      window.open(url, "_blank", "noopener");
    } catch (falha) {
      setErro(mensagemDeErro(falha));
    } finally {
      setBaixando(null);
    }
  }
  return { baixar, baixando, erro };
}

/** Confirmação da liberação, com quem passa a ver o relatório no portal. */
export function ConfirmarLiberacao({
  relatorio,
  responsaveis,
  aoLiberar,
  aoFechar,
}: {
  relatorio: RelatorioResumo | null;
  responsaveis: readonly CriancaResponsavel[];
  aoLiberar: (relatorio: Relatorio) => void;
  aoFechar: () => void;
}) {
  const { cliente } = useSessao();
  const hoje = hojeIso();
  const comPortal = responsaveis.filter((v) => vinculoAtivo(v, hoje) && v.pode_acessar_portal);
  return (
    <DialogoConfirmacao
      aberto={relatorio !== null}
      titulo="Liberar aos responsáveis?"
      descricao={
        relatorio ? (
          <>
            O relatório <b>{relatorio.titulo}</b> ({textoPeriodoRelatorio(relatorio)}) ficará
            disponível no portal{comPortal.length > 0 ? " para:" : "."}
          </>
        ) : null
      }
      rotuloConfirmar="Liberar aos responsáveis"
      aoFechar={aoFechar}
      aoConfirmar={async () => {
        if (!relatorio) return;
        aoLiberar(
          await cliente.post("/relatorios/{id}/liberar", { caminho: { id: relatorio.id } }),
        );
      }}
    >
      {comPortal.length > 0 ? (
        <ul className="m-0 grid gap-1 pl-5">
          {comPortal.map((v) => (
            <li key={v.id}>
              {nomeComParentesco(v)}
              {v.representante_legal ? ", representante legal" : ""}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-texto-suave">
          Nenhum responsável tem acesso ao portal ainda; o relatório aparece quando o acesso for
          liberado.
        </p>
      )}
      <p className="text-pequeno text-texto-suave">
        Só quem assina o relatório pode liberá-lo. A liberação fica registrada com seu nome, data e
        hora, e não pode ser desfeita pelo aplicativo.
      </p>
    </DialogoConfirmacao>
  );
}
