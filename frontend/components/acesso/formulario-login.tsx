"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { IndicadorPassos, TituloPasso } from "@/components/acesso/estrutura";
import { PassosSeguintes, useFluxoAcesso } from "@/components/acesso/fluxo-acesso";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { ErroApi, mensagemDeErro, minutosDeEspera } from "@/lib/api/erros";
import { destinoAposLogin } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";

const PRIMEIRO_PASSO = "E-mail e senha";

/** Mensagem do login negado. Bloqueio por excesso de falhas responde igual (não revela contas). */
function mensagemLogin(erro: unknown): string {
  if (erro instanceof ErroApi && erro.status === 401) {
    return "E-mail ou senha incorretos. Confira os dados de acesso que você recebeu. Depois de várias tentativas erradas, o acesso fica bloqueado por alguns minutos.";
  }
  if (erro instanceof ErroApi && erro.status === 429) {
    const minutos = minutosDeEspera(erro);
    return `Muitas tentativas de acesso. Por segurança, aguarde ${
      minutos ? `${minutos} ${minutos === 1 ? "minuto" : "minutos"}` : "alguns minutos"
    } e tente de novo.`;
  }
  return mensagemDeErro(erro);
}

type ErrosCredenciais = { email?: string; senha?: string };

/** Login real: e-mail e senha, depois o passo que a API indicar (`etapa`). */
export function FormularioLogin() {
  const volta = useSearchParams().get("volta");
  const { sessao, cliente } = useSessao();
  const router = useRouter();
  const fluxo = useFluxoAcesso(volta);
  const { estado, setEstado, aplicar, avisoRetorno } = fluxo;
  const [erros, setErros] = useState<ErrosCredenciais>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);

  // Quem já tem sessão (cookie de refresh válido) não precisa entrar de novo.
  useEffect(() => {
    if (estado.passo !== "credenciais") return;
    if (sessao.estado === "autenticado") {
      router.replace(destinoAposLogin(sessao.perfil, volta));
    } else if (sessao.estado === "sem-contexto" && cliente.token) {
      setEstado({
        passo: "contexto",
        contextos: sessao.usuario.contextos,
        tokenSemContexto: cliente.token,
      });
    }
  }, [sessao, estado.passo, router, volta, cliente, setEstado]);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const email = String(dados.get("email") ?? "").trim();
    const senha = String(dados.get("senha") ?? "");
    const novosErros: ErrosCredenciais = {};
    if (!email) novosErros.email = "Informe o e-mail.";
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      novosErros.email = "Informe um e-mail válido, como nome@exemplo.com.";
    }
    if (!senha) novosErros.senha = "Informe a senha.";
    setErros(novosErros);
    setErroEnvio(undefined);
    if (novosErros.email || novosErros.senha) return;

    setEnviando(true);
    try {
      const resultado = await cliente.post("/auth/login", { corpo: { email, senha } });
      await aplicar(resultado);
    } catch (erro) {
      setErroEnvio(mensagemLogin(erro));
    } finally {
      setEnviando(false);
    }
  }

  if (estado.passo !== "credenciais") {
    return <PassosSeguintes {...fluxo} primeiro={PRIMEIRO_PASSO} />;
  }

  return (
    <>
      <IndicadorPassos passos={[PRIMEIRO_PASSO, "Código de verificação"]} atual={0} />
      <TituloPasso focar={Boolean(avisoRetorno)}>Entrar</TituloPasso>
      <p className="mb-3 text-texto-suave">Use o e-mail cadastrado pela sua clínica.</p>
      {sessao.estado === "anonimo" && sessao.motivo === "expirada" && !avisoRetorno ? (
        <Aviso variante="info" role="status">
          <p>Sua sessão expirou. Entre novamente para continuar.</p>
        </Aviso>
      ) : null}
      {avisoRetorno ? (
        <Aviso variante="info" role="status">
          <p>{avisoRetorno}</p>
        </Aviso>
      ) : null}
      <form noValidate onSubmit={enviar} className="grid gap-5">
        <Campo
          name="email"
          rotulo="E-mail"
          type="email"
          autoComplete="username"
          required
          erro={erros.email}
        />
        <div className="grid gap-2">
          <Campo
            name="senha"
            rotulo="Senha"
            type="password"
            autoComplete="current-password"
            required
            maxLength={128}
            erro={erros.senha}
          />
          <Link href="/esqueci-senha" className="w-fit text-pequeno">
            Esqueci minha senha
          </Link>
        </div>
        {erroEnvio ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroEnvio}</p>
          </Aviso>
        ) : null}
        <Botao type="submit" bloco disabled={enviando}>
          {enviando ? "Entrando…" : "Continuar"}
        </Botao>
      </form>
    </>
  );
}
