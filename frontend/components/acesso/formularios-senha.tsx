"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  CamposNovaSenha,
  validarNovaSenha,
  type ErrosNovaSenha,
} from "@/components/acesso/campos-senha";
import { TituloPasso } from "@/components/acesso/estrutura";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { ErroApi, errosPorCampo, mensagemDeErro } from "@/lib/api/erros";
import { useSessao } from "@/lib/autenticacao/sessao";

/** `POST /auth/senha/esqueci`: a resposta é sempre a mesma, exista o e-mail ou não. */
export function FormularioEsqueciSenha() {
  const { cliente } = useSessao();
  const [erroEmail, setErroEmail] = useState<string>();
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviado, setEnviado] = useState(false);
  const [enviando, setEnviando] = useState(false);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const email = String(new FormData(evento.currentTarget).get("email") ?? "").trim();
    setErroEnvio(undefined);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setErroEmail(
        email ? "Informe um e-mail válido, como nome@exemplo.com." : "Informe o e-mail.",
      );
      return;
    }
    setErroEmail(undefined);
    setEnviando(true);
    try {
      await cliente.post("/auth/senha/esqueci", { corpo: { email } });
      setEnviado(true);
    } catch (erro) {
      setErroEnvio(mensagemDeErro(erro));
    } finally {
      setEnviando(false);
    }
  }

  if (enviado) {
    return (
      <>
        <TituloPasso focar>Confira seu e-mail</TituloPasso>
        <Aviso variante="ok" role="status">
          <p>
            Se o e-mail estiver cadastrado, você vai receber um link para criar uma nova senha. O
            link vale por pouco tempo e só pode ser usado uma vez.
          </p>
        </Aviso>
        <Link href="/login">Voltar para o login</Link>
      </>
    );
  }

  return (
    <>
      <TituloPasso>Esqueci minha senha</TituloPasso>
      <p className="mb-3 text-texto-suave">
        Informe o e-mail de acesso. Enviaremos um link para você criar uma nova senha.
      </p>
      <form noValidate onSubmit={enviar} className="grid gap-5">
        <Campo
          name="email"
          rotulo="E-mail"
          type="email"
          autoComplete="username"
          required
          erro={erroEmail}
        />
        {erroEnvio ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroEnvio}</p>
          </Aviso>
        ) : null}
        <Botao type="submit" bloco disabled={enviando}>
          {enviando ? "Enviando…" : "Enviar link"}
        </Botao>
      </form>
      <Link href="/login" className="w-fit text-pequeno">
        Voltar para o login
      </Link>
    </>
  );
}

/** `POST /auth/senha/redefinir` com o token do link do e-mail; encerra todas as sessões. */
export function FormularioRedefinirSenha() {
  const token = useSearchParams().get("token");
  const { cliente } = useSessao();
  const [erros, setErros] = useState<ErrosNovaSenha>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [linkInvalido, setLinkInvalido] = useState(false);
  const [concluido, setConcluido] = useState(false);
  const [enviando, setEnviando] = useState(false);

  if (!token) {
    return (
      <>
        <TituloPasso>Link incompleto</TituloPasso>
        <Aviso variante="atencao">
          <p>Abra o link exatamente como chegou no e-mail ou peça um novo.</p>
        </Aviso>
        <Link href="/esqueci-senha">Pedir um novo link</Link>
      </>
    );
  }

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (!token) return;
    const dados = new FormData(evento.currentTarget);
    const senha = String(dados.get("senha") ?? "");
    const novosErros = validarNovaSenha(senha, String(dados.get("confirmacao") ?? ""));
    setErros(novosErros);
    setErroEnvio(undefined);
    setLinkInvalido(false);
    if (novosErros.senha || novosErros.confirmacao) return;
    setEnviando(true);
    try {
      await cliente.post("/auth/senha/redefinir", { corpo: { token, nova_senha: senha } });
      setConcluido(true);
    } catch (erro) {
      const campo = errosPorCampo(erro).nova_senha;
      if (campo) setErros({ senha: campo });
      else if (
        erro instanceof ErroApi &&
        (erro.status === 404 || erro.status === 400 || erro.status === 410)
      ) {
        setLinkInvalido(true);
      } else setErroEnvio(mensagemDeErro(erro));
    } finally {
      setEnviando(false);
    }
  }

  if (concluido) {
    return (
      <>
        <TituloPasso focar>Senha alterada</TituloPasso>
        <Aviso variante="ok" role="status">
          <p>Sua senha foi alterada e as sessões abertas em outros aparelhos foram encerradas.</p>
        </Aviso>
        <Botao asChild bloco>
          <Link href="/login">Entrar</Link>
        </Botao>
      </>
    );
  }

  return (
    <>
      <TituloPasso>Criar nova senha</TituloPasso>
      <form noValidate onSubmit={enviar} className="grid gap-5">
        <CamposNovaSenha erros={erros} />
        {linkInvalido ? (
          <Aviso variante="atencao" role="alert">
            <p>Este link é inválido ou já expirou.</p>
            <Link href="/esqueci-senha">Pedir um novo link</Link>
          </Aviso>
        ) : null}
        {erroEnvio ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroEnvio}</p>
          </Aviso>
        ) : null}
        <Botao type="submit" bloco disabled={enviando}>
          {enviando ? "Salvando…" : "Salvar nova senha"}
        </Botao>
      </form>
    </>
  );
}
