"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { CamposNovaSenha, validarNovaSenha } from "@/components/acesso/campos-senha";
import { IndicadorPassos, TituloPasso } from "@/components/acesso/estrutura";
import { PassosSeguintes, useFluxoAcesso } from "@/components/acesso/fluxo-acesso";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { ErroApi, errosPorCampo, mensagemDeErro } from "@/lib/api/erros";
import type { Esquemas } from "@/lib/api/tipos";
import { NOME_PERFIL } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import type { paths } from "@/lib/api/esquema";

type DadosConvite =
  paths["/auth/convites/{token}"]["get"]["responses"][200]["content"]["application/json"];

type Carga =
  | { estado: "carregando" }
  | { estado: "invalido"; mensagem: string }
  | { estado: "pronto"; convite: DadosConvite };

type ErrosConvite = { nome?: string; senha?: string; confirmacao?: string };

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "America/Sao_Paulo",
});

const PERFIS_COM_2FA: readonly Esquemas["Perfil"][] = ["gestor", "recepcao", "profissional"];

/** Aceite do convite (`/convite?token=`): mostra quem convidou, cria a senha e segue o acesso. */
export function FormularioConvite() {
  const token = useSearchParams().get("token");
  const { cliente } = useSessao();
  const fluxo = useFluxoAcesso(null);
  const [carga, setCarga] = useState<Carga>(
    token ? { estado: "carregando" } : { estado: "invalido", mensagem: "" },
  );
  const [erros, setErros] = useState<ErrosConvite>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (!token) return;
    const controle = new AbortController();
    cliente
      .get("/auth/convites/{token}", { caminho: { token }, signal: controle.signal })
      .then((convite) => setCarga({ estado: "pronto", convite }))
      .catch((erro: unknown) => {
        if (controle.signal.aborted) return;
        setCarga({
          estado: "invalido",
          mensagem: erro instanceof ErroApi && erro.status === 404 ? "" : mensagemDeErro(erro),
        });
      });
    return () => controle.abort();
  }, [cliente, token]);

  if (fluxo.estado.passo !== "credenciais") {
    return <PassosSeguintes {...fluxo} primeiro="Criar acesso" />;
  }

  if (carga.estado === "carregando") {
    return (
      <Aviso variante="neutro" icone="relogio" role="status">
        <p>Conferindo o convite…</p>
      </Aviso>
    );
  }

  if (carga.estado === "invalido") {
    return (
      <>
        <TituloPasso>Convite indisponível</TituloPasso>
        <Aviso variante="atencao">
          <p>
            {carga.mensagem ||
              "Este convite é inválido, já foi usado ou expirou. Peça um novo convite à clínica."}
          </p>
        </Aviso>
        <Link href="/login">Ir para o login</Link>
      </>
    );
  }

  const { convite } = carga;
  const contaExistente = convite.conta_existente;

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const nome = String(dados.get("nome") ?? "").trim();
    const senha = String(dados.get("senha") ?? "");
    const novosErros: ErrosConvite = contaExistente
      ? { senha: senha ? undefined : "Informe sua senha." }
      : {
          nome: nome.length >= 2 ? undefined : "Informe seu nome completo.",
          ...validarNovaSenha(senha, String(dados.get("confirmacao") ?? "")),
        };
    setErros(novosErros);
    setErroEnvio(undefined);
    if (novosErros.nome || novosErros.senha || novosErros.confirmacao) return;

    setEnviando(true);
    try {
      const resultado = await cliente.post("/auth/convites/aceitar", {
        corpo: contaExistente ? { token: token ?? "", senha } : { token: token ?? "", nome, senha },
      });
      await fluxo.aplicar(resultado);
    } catch (erro) {
      const porCampo = errosPorCampo(erro);
      if (porCampo.nome || porCampo.senha) {
        setErros({ nome: porCampo.nome, senha: porCampo.senha });
      } else if (erro instanceof ErroApi && erro.status === 401) {
        setErroEnvio("Senha incorreta. Use a senha com que você já entra no NeuroThay.");
      } else if (erro instanceof ErroApi && erro.status === 404) {
        setCarga({ estado: "invalido", mensagem: "" });
      } else {
        setErroEnvio(mensagemDeErro(erro));
      }
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <IndicadorPassos
        passos={
          PERFIS_COM_2FA.includes(convite.perfil)
            ? ["Criar acesso", "Configurar verificação"]
            : ["Criar acesso"]
        }
        atual={0}
      />
      <TituloPasso>Convite para o NeuroThay</TituloPasso>
      <Aviso variante="info">
        <p>
          <strong className="font-forte">{convite.clinica_nome}</strong> convidou{" "}
          <span translate="no">{convite.email_mascarado}</span> para entrar como{" "}
          <strong className="font-forte">{NOME_PERFIL[convite.perfil]}</strong>.
        </p>
        <p className="text-pequeno text-texto-suave">
          Válido até {FORMATO_DATA.format(new Date(convite.expira_em))}.
        </p>
      </Aviso>
      <p className="text-texto-suave">
        {contaExistente
          ? "Você já tem conta no NeuroThay. Confirme com a sua senha para aceitar o convite."
          : "Crie sua senha de acesso. Ela é só sua: a clínica não a conhece."}
      </p>
      <form noValidate onSubmit={enviar} className="grid gap-5">
        {contaExistente ? (
          <Campo
            name="senha"
            rotulo="Senha"
            type="password"
            autoComplete="current-password"
            required
            erro={erros.senha}
          />
        ) : (
          <>
            <Campo
              name="nome"
              rotulo="Nome completo"
              autoComplete="name"
              required
              maxLength={200}
              erro={erros.nome}
            />
            <CamposNovaSenha erros={erros} rotulo="Senha" />
          </>
        )}
        {erroEnvio ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroEnvio}</p>
          </Aviso>
        ) : null}
        <Botao type="submit" bloco disabled={enviando}>
          {enviando ? "Aceitando…" : "Aceitar convite"}
        </Botao>
      </form>
    </>
  );
}
