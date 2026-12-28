"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { ClienteApi, URL_API } from "@/lib/api/cliente";
import { ErroApi } from "@/lib/api/erros";
import type { Perfil, Tokens, UsuarioAtual } from "@/lib/api/tipos";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import { lerClaims } from "@/lib/autenticacao/token";

export type Sessao =
  | { estado: "carregando" }
  | { estado: "anonimo"; motivo?: "expirada" | "saiu" | "sem-conexao" }
  /** Login feito, mas a clínica e o perfil ainda não foram escolhidos. */
  | { estado: "sem-contexto"; usuario: UsuarioAtual }
  | {
      estado: "autenticado";
      perfil: PerfilSessao;
      clinicaId: string | null;
      usuario: UsuarioAtual;
    };

export type ValorSessao = {
  sessao: Sessao;
  cliente: ClienteApi;
  /** Guarda o token recebido (login, 2FA, convite) e carrega o usuário. Devolve o perfil. */
  iniciar: (tokens: Tokens) => Promise<PerfilSessao | null>;
  /** `POST /auth/contexto`: troca de clínica ou perfil sem novo login. */
  escolherContexto: (clinicaId: string, perfil: Perfil) => Promise<PerfilSessao | null>;
  /** `POST /auth/logout` e limpeza do token em memória. */
  sair: () => Promise<void>;
};

const ContextoSessao = createContext<ValorSessao | null>(null);

export function useSessao(): ValorSessao {
  const valor = useContext(ContextoSessao);
  if (!valor) throw new Error("useSessao precisa estar dentro de <ProvedorSessao>.");
  return valor;
}

/** Monta o estado da sessão a partir do token já guardado no cliente. */
async function carregarSessao(cliente: ClienteApi, token: string): Promise<Sessao> {
  const claims = lerClaims(token);
  const usuario = await cliente.get("/me");
  if (!claims?.perfil) return { estado: "sem-contexto", usuario };
  return {
    estado: "autenticado",
    perfil: claims.perfil,
    clinicaId: claims.clinicaId,
    usuario,
  };
}

type PropsProvedor = {
  children: ReactNode;
  /** Cliente da API; os testes passam um com `fetch` simulado. */
  cliente?: ClienteApi;
};

/**
 * Sessão do usuário. Ao abrir o app, tenta renovar pelo cookie de refresh (o access token
 * não sobrevive a um recarregamento, de propósito). Se uma renovação posterior falhar,
 * a sessão vira "expirada" e as guardas de rota mandam para o login.
 */
export function ProvedorSessao({ children, cliente: clienteInjetado }: PropsProvedor) {
  const [cliente] = useState(() => clienteInjetado ?? new ClienteApi(URL_API));
  const [sessao, setSessao] = useState<Sessao>({ estado: "carregando" });

  useEffect(() => {
    let ativo = true;
    (async () => {
      try {
        const token = await cliente.renovar();
        const proxima: Sessao = token
          ? await carregarSessao(cliente, token)
          : { estado: "anonimo" };
        if (ativo) setSessao((atual) => (atual.estado === "carregando" ? proxima : atual));
      } catch (erro) {
        const motivo = erro instanceof ErroApi ? undefined : "sem-conexao";
        if (ativo) {
          setSessao((atual) =>
            atual.estado === "carregando" ? { estado: "anonimo", motivo } : atual,
          );
        }
      }
    })();
    return () => {
      ativo = false;
    };
  }, [cliente]);

  useEffect(
    () =>
      cliente.aoMudarToken((token) => {
        if (token === null) {
          setSessao((atual) =>
            atual.estado === "autenticado" || atual.estado === "sem-contexto"
              ? { estado: "anonimo", motivo: "expirada" }
              : atual,
          );
        }
      }),
    [cliente],
  );

  const iniciar = useCallback(
    async (tokens: Tokens) => {
      cliente.definirToken(tokens.access_token);
      const proxima = await carregarSessao(cliente, tokens.access_token);
      setSessao(proxima);
      return proxima.estado === "autenticado" ? proxima.perfil : null;
    },
    [cliente],
  );

  const escolherContexto = useCallback(
    async (clinicaId: string, perfil: Perfil) => {
      const tokens = await cliente.post("/auth/contexto", {
        corpo: { clinica_id: clinicaId, perfil },
      });
      return iniciar(tokens);
    },
    [cliente, iniciar],
  );

  const sair = useCallback(async () => {
    try {
      await cliente.post("/auth/logout");
    } catch {
      // Mesmo sem resposta da API, a sessão local é encerrada.
    }
    cliente.definirToken(null);
    setSessao({ estado: "anonimo", motivo: "saiu" });
  }, [cliente]);

  const valor = useMemo(
    () => ({ sessao, cliente, iniciar, escolherContexto, sair }),
    [sessao, cliente, iniciar, escolherContexto, sair],
  );
  return <ContextoSessao value={valor}>{children}</ContextoSessao>;
}
