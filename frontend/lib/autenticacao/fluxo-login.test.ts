import { describe, expect, it } from "vitest";

import { estadoAposResultado, RespostaForaDoContrato } from "@/lib/autenticacao/fluxo-login";

const tokens = { access_token: "a.b.c", token_type: "Bearer" as const, expires_in: 900 as const };
const contextos = [{ clinica_id: "c1", clinica_nome: "Clínica Alfa", perfis: ["gestor" as const] }];

describe("estadoAposResultado", () => {
  it("concluido leva os tokens", () => {
    expect(estadoAposResultado({ etapa: "concluido", tokens })).toEqual({
      passo: "concluido",
      tokens,
    });
  });

  it("segundo_fator pede o código do desafio", () => {
    expect(estadoAposResultado({ etapa: "segundo_fator", desafio_2fa: "d1" })).toEqual({
      passo: "codigo",
      desafio: "d1",
    });
  });

  it("configurar_segundo_fator usa o token de configuração", () => {
    expect(estadoAposResultado({ etapa: "configurar_segundo_fator", tokens })).toEqual({
      passo: "configurar",
      tokenConfiguracao: "a.b.c",
    });
  });

  it("escolher_contexto lista os contextos com o token sem contexto", () => {
    expect(estadoAposResultado({ etapa: "escolher_contexto", contextos, tokens })).toEqual({
      passo: "contexto",
      contextos,
      tokenSemContexto: "a.b.c",
    });
  });

  it.each([
    { etapa: "concluido" },
    { etapa: "segundo_fator" },
    { etapa: "configurar_segundo_fator" },
    { etapa: "escolher_contexto", contextos: [] },
    { etapa: "etapa_nova" },
  ])("recusa resposta incompleta ou desconhecida (%o)", (resultado) => {
    expect(() => estadoAposResultado(resultado as never)).toThrow(RespostaForaDoContrato);
  });
});
