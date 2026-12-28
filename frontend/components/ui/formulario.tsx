"use client";

import { useRef, useState } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { ErroApi, errosPorCampo, mensagemDeErro } from "@/lib/api/erros";
import { cn } from "@/lib/utils";
import { focarPrimeiroErro, type Erros } from "@/lib/validacao";

/**
 * Estado de envio de um formulário: erros por campo (locais ou da API, 422), erro geral
 * (conflitos 409 mostram o motivo da API) e foco no primeiro campo inválido.
 */
export function useFormulario<C extends string>() {
  const formulario = useRef<HTMLFormElement>(null);
  const [erros, setErros] = useState<Erros<C>>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);

  /** Mostra os erros locais; sem erros, executa a ação e trata os erros da API. */
  async function executar(locais: Erros<C>, acao: () => Promise<void>) {
    const comErro = Object.fromEntries(Object.entries(locais).filter(([, v]) => v)) as Erros<C>;
    setErros(comErro);
    setErroEnvio(undefined);
    if (Object.keys(comErro).length > 0) {
      focarPrimeiroErro(formulario.current);
      return;
    }
    setEnviando(true);
    try {
      await acao();
    } catch (falha) {
      const porCampo = errosPorCampo(falha);
      if (Object.keys(porCampo).length > 0) {
        setErros(porCampo as Erros<C>);
        focarPrimeiroErro(formulario.current);
      } else {
        setErroEnvio(
          falha instanceof ErroApi && falha.status === 409 && falha.detalhe
            ? falha.detalhe
            : mensagemDeErro(falha),
        );
      }
    } finally {
      setEnviando(false);
    }
  }
  return { formulario, erros, erroEnvio, enviando, executar };
}

/** Erro geral + Cancelar e enviar, alinhados à direita. */
export function RodapeFormulario({
  erro,
  enviando,
  rotulo,
  aoCancelar,
  className,
}: {
  erro: string | undefined;
  enviando: boolean;
  rotulo: string;
  aoCancelar: () => void;
  className?: string;
}) {
  return (
    <div className={cn("grid gap-3", className)}>
      {erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{erro}</p>
        </Aviso>
      ) : null}
      <div className="flex flex-wrap justify-end gap-2">
        <Botao variante="secundario" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao type="submit" disabled={enviando}>
          {enviando ? "Salvando…" : rotulo}
        </Botao>
      </div>
    </div>
  );
}
