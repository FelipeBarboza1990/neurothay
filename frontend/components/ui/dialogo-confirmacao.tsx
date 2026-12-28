"use client";

import { useState, type ReactNode } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Dialogo } from "@/components/ui/dialogo";
import { mensagemDeErro } from "@/lib/api/erros";

type PropsConfirmacao = {
  aberto: boolean;
  titulo: string;
  descricao: ReactNode;
  rotuloConfirmar: string;
  /** A ação; se falhar, o erro aparece no próprio diálogo e ele continua aberto. */
  aoConfirmar: () => Promise<void>;
  aoFechar: () => void;
  /** Campos extras (motivo, data) entre a descrição e os botões. */
  children?: ReactNode;
};

/** Confirmação de ação com efeito: Cancelar recebe o foco inicial, para evitar confirmar sem ler. */
export function DialogoConfirmacao({
  aberto,
  titulo,
  descricao,
  rotuloConfirmar,
  aoConfirmar,
  aoFechar,
  children,
}: PropsConfirmacao) {
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string>();

  function fechar() {
    setErro(undefined);
    aoFechar();
  }

  async function confirmar() {
    setEnviando(true);
    setErro(undefined);
    try {
      await aoConfirmar();
    } catch (falha) {
      setErro(mensagemDeErro(falha));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <Dialogo
      aberto={aberto}
      titulo={titulo}
      descricao={descricao}
      aoFechar={fechar}
      papel="alertdialog"
    >
      {children}
      {erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{erro}</p>
        </Aviso>
      ) : null}
      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="secundario" onClick={fechar} data-foco-inicial>
          Cancelar
        </Botao>
        <Botao onClick={confirmar} disabled={enviando}>
          {enviando ? "Salvando…" : rotuloConfirmar}
        </Botao>
      </div>
    </Dialogo>
  );
}
