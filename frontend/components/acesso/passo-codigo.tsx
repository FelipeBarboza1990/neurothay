"use client";

import { useRef, useState, type FormEvent } from "react";

import { TituloPasso } from "@/components/acesso/estrutura";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { ErroApi, mensagemDeErro } from "@/lib/api/erros";
import type { ResultadoLogin } from "@/lib/api/tipos";
import { useSessao } from "@/lib/autenticacao/sessao";

/** Tentativas por desafio aceitas pela API (docs/07_api.md, 7.10); depois, novo login. */
const TENTATIVAS_POR_DESAFIO = 5;

type PropsPassoCodigo = {
  desafio: string;
  aoResultado: (resultado: ResultadoLogin) => Promise<void>;
  /** Volta ao e-mail e senha, com uma mensagem opcional (desafio esgotado). */
  aoVoltar: (mensagem?: string) => void;
};

/** Passo 2 do login: código do app autenticador ou um código de recuperação. */
export function PassoCodigo({ desafio, aoResultado, aoVoltar }: PropsPassoCodigo) {
  const { cliente } = useSessao();
  const [recuperacao, setRecuperacao] = useState(false);
  const [erroCampo, setErroCampo] = useState<string>();
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);
  const falhas = useRef(0);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const bruto = String(new FormData(evento.currentTarget).get("codigo") ?? "");
    const codigo = recuperacao ? bruto.trim().toUpperCase() : bruto.replace(/\s/g, "");
    const valido = recuperacao ? /^[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(codigo) : /^\d{6}$/.test(codigo);
    setErroEnvio(undefined);
    if (!valido) {
      setErroCampo(
        recuperacao
          ? "Digite o código de recuperação no formato XXXX-XXXX."
          : "Digite os 6 dígitos do aplicativo autenticador.",
      );
      return;
    }
    setErroCampo(undefined);
    setEnviando(true);
    try {
      const resultado = await cliente.post("/auth/2fa/verificar", {
        corpo: { desafio_2fa: desafio, codigo },
      });
      await aoResultado(resultado);
    } catch (erro) {
      if (erro instanceof ErroApi && erro.status === 401) {
        falhas.current += 1;
        if (falhas.current >= TENTATIVAS_POR_DESAFIO) {
          aoVoltar("Por segurança, entre de novo com seu e-mail e sua senha.");
          return;
        }
        setErroEnvio(
          recuperacao
            ? "Código de recuperação incorreto ou já usado."
            : "Código incorreto. Digite os 6 dígitos do aplicativo autenticador.",
        );
      } else if (erro instanceof ErroApi && erro.status === 429) {
        aoVoltar("Muitas tentativas de código. Entre de novo com seu e-mail e sua senha.");
        return;
      } else {
        setErroEnvio(mensagemDeErro(erro));
      }
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <TituloPasso focar>Código de verificação</TituloPasso>
      <p className="mb-3 text-texto-suave">
        {recuperacao
          ? "Digite um dos códigos de recuperação que você guardou ao ativar a verificação. Cada código vale uma vez."
          : "Abra o aplicativo autenticador do seu celular e digite o código de 6 dígitos da conta NeuroThay."}
      </p>
      <form noValidate onSubmit={enviar} className="grid gap-5">
        <Campo
          key={recuperacao ? "recuperacao" : "app"}
          name="codigo"
          rotulo={recuperacao ? "Código de recuperação" : "Código de 6 dígitos"}
          inputMode={recuperacao ? "text" : "numeric"}
          autoComplete="one-time-code"
          autoCapitalize={recuperacao ? "characters" : undefined}
          maxLength={recuperacao ? 9 : 6}
          required
          erro={erroCampo}
          className="text-[1.25rem] tracking-[0.3em]"
        />
        {erroEnvio ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroEnvio}</p>
          </Aviso>
        ) : null}
        <Aviso variante="neutro" icone="escudo">
          <p>
            A verificação em duas etapas é obrigatória para a equipe da clínica, porque o sistema
            guarda dados de saúde de crianças. Para responsáveis, ela é opcional.
          </p>
        </Aviso>
        <Botao type="submit" bloco disabled={enviando}>
          {enviando ? "Verificando…" : "Entrar"}
        </Botao>
        <div className="flex flex-wrap justify-between gap-2">
          <Botao variante="texto" onClick={() => aoVoltar()}>
            Voltar
          </Botao>
          <Botao
            variante="texto"
            onClick={() => {
              setRecuperacao(!recuperacao);
              setErroCampo(undefined);
              setErroEnvio(undefined);
            }}
          >
            {recuperacao ? "Usar o aplicativo autenticador" : "Usar um código de recuperação"}
          </Botao>
        </div>
      </form>
    </>
  );
}
