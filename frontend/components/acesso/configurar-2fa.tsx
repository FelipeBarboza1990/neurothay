"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { CodigoQr } from "@/components/acesso/codigo-qr";
import { TituloPasso } from "@/components/acesso/estrutura";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Icone } from "@/components/ui/icone";
import { ErroApi, mensagemDeErro } from "@/lib/api/erros";
import type { ResultadoLogin } from "@/lib/api/tipos";
import { useSessao } from "@/lib/autenticacao/sessao";

type Fase =
  | { fase: "gerando" }
  | { fase: "erro"; mensagem: string }
  | { fase: "qr"; uri: string; segredo: string }
  | { fase: "codigos"; codigos: readonly string[]; sessao: ResultadoLogin | undefined };

/** Segredo base32 da URI `otpauth://`, em grupos de 4 para digitar sem errar. */
function segredoDaUri(uri: string): string {
  const segredo = new URL(uri).searchParams.get("secret") ?? "";
  return segredo.match(/.{1,4}/g)?.join(" ") ?? segredo;
}

type PropsConfigurar2fa = {
  /** Token de configuração devolvido pelo login (ou pelo convite) de quem ainda não tem 2FA. */
  tokenConfiguracao: string;
  /** Recebe o restante do login (`sessao` da ativação), depois que os códigos foram guardados. */
  aoConcluir: (sessao: ResultadoLogin | undefined) => Promise<void>;
};

/**
 * Configuração do 2FA no primeiro acesso: QR code (gerado no navegador) e segredo para
 * digitação manual, confirmação do primeiro código e os 10 códigos de recuperação,
 * mostrados uma única vez.
 */
export function Configurar2fa({ tokenConfiguracao, aoConcluir }: PropsConfigurar2fa) {
  const { cliente } = useSessao();
  const [fase, setFase] = useState<Fase>({ fase: "gerando" });
  const iniciado = useRef(false);

  useEffect(() => {
    // Uma chamada só: cada `configurar` gera um segredo novo e invalida o anterior.
    if (iniciado.current) return;
    iniciado.current = true;
    cliente.definirToken(tokenConfiguracao);
    cliente
      .post("/auth/2fa/configurar")
      .then(({ otpauth_uri }) =>
        setFase({ fase: "qr", uri: otpauth_uri, segredo: segredoDaUri(otpauth_uri) }),
      )
      .catch((erro: unknown) => setFase({ fase: "erro", mensagem: mensagemDeErro(erro) }));
  }, [cliente, tokenConfiguracao]);

  if (fase.fase === "codigos") {
    return (
      <CodigosRecuperacao codigos={fase.codigos} aoContinuar={() => aoConcluir(fase.sessao)} />
    );
  }

  return (
    <>
      <TituloPasso focar>Configure a verificação em duas etapas</TituloPasso>
      <p className="mb-3 text-texto-suave">
        Para proteger os dados das crianças, a equipe da clínica entra sempre com senha e um código
        do aplicativo autenticador do celular (Google Authenticator, Microsoft Authenticator ou
        outro).
      </p>
      {fase.fase === "gerando" ? (
        <Aviso variante="neutro" icone="relogio" role="status">
          <p>Gerando o QR code…</p>
        </Aviso>
      ) : null}
      {fase.fase === "erro" ? (
        <Aviso variante="atencao" role="alert">
          <p>{fase.mensagem}</p>
        </Aviso>
      ) : null}
      {fase.fase === "qr" ? (
        <AtivarCodigo
          uri={fase.uri}
          segredo={fase.segredo}
          aoAtivar={(codigos, sessao) => setFase({ fase: "codigos", codigos, sessao })}
        />
      ) : null}
    </>
  );
}

function AtivarCodigo({
  uri,
  segredo,
  aoAtivar,
}: {
  uri: string;
  segredo: string;
  aoAtivar: (codigos: readonly string[], sessao: ResultadoLogin | undefined) => void;
}) {
  const { cliente } = useSessao();
  const [erroCampo, setErroCampo] = useState<string>();
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const codigo = String(new FormData(evento.currentTarget).get("codigo") ?? "").replace(
      /\s/g,
      "",
    );
    setErroEnvio(undefined);
    if (!/^\d{6}$/.test(codigo)) {
      setErroCampo("Digite os 6 dígitos que aparecem no aplicativo.");
      return;
    }
    setErroCampo(undefined);
    setEnviando(true);
    try {
      const resposta = await cliente.post("/auth/2fa/ativar", { corpo: { codigo } });
      aoAtivar(resposta.codigos_recuperacao, resposta.sessao);
    } catch (erro) {
      setErroEnvio(
        erro instanceof ErroApi && (erro.status === 400 || erro.status === 422)
          ? "Código incorreto. Confira se o horário do celular está automático e tente o código atual."
          : mensagemDeErro(erro),
      );
    } finally {
      setEnviando(false);
    }
  }

  return (
    <form noValidate onSubmit={enviar} className="grid gap-5">
      <ol className="grid gap-4 pl-5">
        <li className="list-decimal">
          <p>No aplicativo autenticador, adicione uma conta e leia o QR code:</p>
          <div className="mt-3">
            <CodigoQr
              valor={uri}
              rotulo="QR code da conta NeuroThay para o aplicativo autenticador"
            />
          </div>
          <p className="mt-3 text-pequeno text-texto-suave">
            Sem câmera? Digite este código no aplicativo:
          </p>
          <p className="mt-1 font-mono text-[1.05rem] font-semibold break-all" translate="no">
            {segredo}
          </p>
        </li>
        <li className="list-decimal">
          <p>Digite o código de 6 dígitos que o aplicativo mostra agora.</p>
        </li>
      </ol>
      <Campo
        name="codigo"
        rotulo="Código de 6 dígitos"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        required
        erro={erroCampo}
        className="text-[1.25rem] tracking-[0.3em]"
      />
      {erroEnvio ? (
        <Aviso variante="atencao" role="alert">
          <p>{erroEnvio}</p>
        </Aviso>
      ) : null}
      <Botao type="submit" bloco disabled={enviando}>
        {enviando ? "Ativando…" : "Ativar verificação"}
      </Botao>
    </form>
  );
}

function CodigosRecuperacao({
  codigos,
  aoContinuar,
}: {
  codigos: readonly string[];
  aoContinuar: () => Promise<void>;
}) {
  const idCaixa = useId();
  const [guardados, setGuardados] = useState(false);
  const [erro, setErro] = useState<string>();
  const [copiados, setCopiados] = useState(false);
  const [enviando, setEnviando] = useState(false);

  async function continuar() {
    if (!guardados) {
      setErro("Confirme que guardou os códigos antes de continuar.");
      return;
    }
    setEnviando(true);
    try {
      await aoContinuar();
    } catch (falha) {
      setErro(mensagemDeErro(falha));
      setEnviando(false);
    }
  }

  return (
    <>
      <TituloPasso focar>Guarde seus códigos de recuperação</TituloPasso>
      <Aviso variante="ok" role="status">
        <p>Verificação em duas etapas ativada.</p>
      </Aviso>
      <p className="text-texto-suave">
        Se perder o celular, use um destes códigos no lugar do código do aplicativo. Cada um vale
        uma única vez.{" "}
        <strong className="font-forte text-texto">Eles não serão mostrados de novo.</strong>
      </p>
      <ol
        aria-label="Códigos de recuperação"
        className="grid list-none grid-cols-2 gap-2 rounded-controle border border-borda bg-superficie-2 p-4 font-mono text-[1.05rem] font-semibold"
        translate="no"
      >
        {codigos.map((codigo) => (
          <li key={codigo}>{codigo}</li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center gap-3">
        <Botao
          variante="secundario"
          tamanho="pequeno"
          onClick={async () => {
            await navigator.clipboard.writeText(codigos.join("\n"));
            setCopiados(true);
          }}
        >
          <Icone nome="documento" />
          Copiar códigos
        </Botao>
        <p role="status" className="text-pequeno text-texto-suave">
          {copiados ? "Códigos copiados." : ""}
        </p>
      </div>
      <div className="grid gap-[0.4rem]">
        <div className="flex items-start gap-3">
          <input
            id={idCaixa}
            type="checkbox"
            checked={guardados}
            onChange={(evento) => {
              setGuardados(evento.target.checked);
              if (evento.target.checked) setErro(undefined);
            }}
            aria-invalid={erro && !guardados ? true : undefined}
            aria-describedby={erro ? `${idCaixa}-erro` : undefined}
            className="mt-[0.2rem] size-5 accent-acento"
          />
          <label htmlFor={idCaixa}>Guardei os códigos de recuperação em um lugar seguro.</label>
        </div>
        {erro ? (
          <p
            id={`${idCaixa}-erro`}
            role="alert"
            className="flex items-start gap-2 text-pequeno font-semibold text-erro"
          >
            <Icone nome="alerta" className="mt-[0.1rem]" />
            <span>{erro}</span>
          </p>
        ) : null}
      </div>
      <Botao bloco onClick={continuar} disabled={enviando}>
        {enviando ? "Entrando…" : "Continuar"}
      </Botao>
    </>
  );
}
