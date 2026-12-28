"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { Configurar2fa } from "@/components/acesso/configurar-2fa";
import { EscolherContexto } from "@/components/acesso/escolher-contexto";
import { IndicadorPassos } from "@/components/acesso/estrutura";
import { PassoCodigo } from "@/components/acesso/passo-codigo";
import { Aviso } from "@/components/ui/aviso";
import type { Perfil, ResultadoLogin } from "@/lib/api/tipos";
import { estadoAposResultado, type EstadoFluxo } from "@/lib/autenticacao/fluxo-login";
import { destinoAposLogin } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";

/**
 * Máquina de passos do acesso. `aplicar` recebe qualquer `ResultadoLogin` (login, 2FA,
 * ativação do 2FA, convite) e decide o próximo passo; ao concluir, guarda o token,
 * carrega o usuário e leva à página `volta` ou à inicial do perfil.
 */
/** Estado e ações do fluxo de acesso, compartilhados pelo login e pelo convite. */
export type FluxoAcesso = {
  estado: EstadoFluxo;
  setEstado: (estado: EstadoFluxo) => void;
  aplicar: (resultado: ResultadoLogin) => Promise<void>;
  escolher: (clinicaId: string, perfil: Perfil) => Promise<void>;
  voltar: (mensagem?: string) => void;
  avisoRetorno: string | undefined;
};

export function useFluxoAcesso(volta: string | null): FluxoAcesso {
  const { cliente, iniciar, escolherContexto } = useSessao();
  const router = useRouter();
  const [estado, setEstado] = useState<EstadoFluxo>({ passo: "credenciais" });
  const [avisoRetorno, setAvisoRetorno] = useState<string>();

  const aplicar = useCallback(
    async (resultado: ResultadoLogin) => {
      const proximo = estadoAposResultado(resultado);
      if (proximo.passo === "concluido") {
        const perfil = await iniciar(proximo.tokens);
        if (perfil) router.replace(destinoAposLogin(perfil, volta));
        return;
      }
      // O token sem contexto só serve para escolher a clínica (`POST /auth/contexto`) e para `/me`.
      if (proximo.passo === "contexto" && proximo.tokenSemContexto) {
        cliente.definirToken(proximo.tokenSemContexto);
      }
      setAvisoRetorno(undefined);
      setEstado(proximo);
    },
    [cliente, iniciar, router, volta],
  );

  const escolher = useCallback(
    async (clinicaId: string, perfil: Perfil) => {
      const perfilSessao = await escolherContexto(clinicaId, perfil);
      if (perfilSessao) router.replace(destinoAposLogin(perfilSessao, volta));
    },
    [escolherContexto, router, volta],
  );

  const voltar = useCallback(
    (mensagem?: string) => {
      cliente.definirToken(null);
      setAvisoRetorno(mensagem);
      setEstado({ passo: "credenciais" });
    },
    [cliente],
  );

  return { estado, setEstado, aplicar, escolher, voltar, avisoRetorno };
}

/** Rótulos do indicador de passos para o estado atual. */
export function passosDoIndicador(
  estado: EstadoFluxo,
  primeiro: string,
): { passos: string[]; atual: number } {
  switch (estado.passo) {
    case "configurar":
      return { passos: [primeiro, "Configurar verificação"], atual: 1 };
    case "contexto":
      return { passos: [primeiro, "Clínica e perfil"], atual: 1 };
    case "codigo":
    case "concluido":
      return { passos: [primeiro, "Código de verificação"], atual: 1 };
    case "credenciais":
      return { passos: [primeiro, "Código de verificação"], atual: 0 };
  }
}

type PropsPassosSeguintes = FluxoAcesso & { primeiro: string };

/** Passos depois do primeiro (código, configuração do 2FA, escolha de contexto). */
export function PassosSeguintes({
  estado,
  aplicar,
  escolher,
  voltar,
  primeiro,
}: PropsPassosSeguintes) {
  const { passos, atual } = passosDoIndicador(estado, primeiro);
  return (
    <>
      <IndicadorPassos passos={passos} atual={atual} />
      {estado.passo === "codigo" ? (
        <PassoCodigo desafio={estado.desafio} aoResultado={aplicar} aoVoltar={voltar} />
      ) : null}
      {estado.passo === "configurar" ? (
        <Configurar2fa
          tokenConfiguracao={estado.tokenConfiguracao}
          aoConcluir={async (sessao) => {
            if (!sessao) {
              voltar(
                "Verificação ativada. Entre com seu e-mail, sua senha e o código do aplicativo.",
              );
              return;
            }
            await aplicar(sessao);
          }}
        />
      ) : null}
      {estado.passo === "contexto" ? (
        <EscolherContexto contextos={estado.contextos} aoEscolher={escolher} />
      ) : null}
      {estado.passo === "concluido" ? (
        <Aviso variante="neutro" icone="relogio" role="status">
          <p>Entrando…</p>
        </Aviso>
      ) : null}
    </>
  );
}
