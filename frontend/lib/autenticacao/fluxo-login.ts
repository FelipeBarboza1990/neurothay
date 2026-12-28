import type { ContextoDisponivel, ResultadoLogin, Tokens } from "@/lib/api/tipos";

/**
 * Passos do acesso (login, convite aceito), guiados pelo campo `etapa` da API
 * (docs/07_api.md, 7.3).
 */
export type EstadoFluxo =
  | { passo: "credenciais" }
  /** Código do app autenticador (ou de recuperação) para o desafio do login. */
  | { passo: "codigo"; desafio: string }
  /** Primeiro acesso da equipe: configurar o 2FA com o token de configuração. */
  | { passo: "configurar"; tokenConfiguracao: string }
  /** Mais de um vínculo: escolher clínica e perfil com o token sem contexto. */
  | { passo: "contexto"; contextos: readonly ContextoDisponivel[]; tokenSemContexto: string | null }
  | { passo: "concluido"; tokens: Tokens };

export class RespostaForaDoContrato extends Error {
  override readonly name = "RespostaForaDoContrato";
}

/** Próximo passo a partir da resposta de login, 2FA, ativação do 2FA ou convite. */
export function estadoAposResultado(resultado: ResultadoLogin): EstadoFluxo {
  switch (resultado.etapa) {
    case "concluido":
      if (resultado.tokens) return { passo: "concluido", tokens: resultado.tokens };
      break;
    case "segundo_fator":
      if (resultado.desafio_2fa) return { passo: "codigo", desafio: resultado.desafio_2fa };
      break;
    case "configurar_segundo_fator":
      if (resultado.tokens) {
        return { passo: "configurar", tokenConfiguracao: resultado.tokens.access_token };
      }
      break;
    case "escolher_contexto":
      if (resultado.contextos?.length) {
        return {
          passo: "contexto",
          contextos: resultado.contextos,
          tokenSemContexto: resultado.tokens?.access_token ?? null,
        };
      }
      break;
  }
  throw new RespostaForaDoContrato(`Etapa de acesso inesperada: ${String(resultado.etapa)}`);
}
