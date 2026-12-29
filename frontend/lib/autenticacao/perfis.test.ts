import { describe, expect, it } from "vitest";

import { destinoAposLogin, podeAcessar } from "@/lib/autenticacao/perfis";

describe("podeAcessar", () => {
  it.each([
    ["gestor", "/", true],
    ["gestor", "/equipe", true],
    ["gestor", "/comunicados", true],
    ["recepcao", "/comunicados", true],
    ["profissional", "/comunicados", false],
    ["responsavel", "/comunicados", false],
    ["gestor", "/agenda", true],
    ["gestor", "/portal", false],
    ["gestor", "/plataforma", false],
    ["recepcao", "/", false],
    ["recepcao", "/equipe", false],
    ["recepcao", "/agenda", true],
    ["recepcao", "/profissionais", true],
    ["recepcao", "/configuracoes/salas", false],
    ["gestor", "/configuracoes/salas", true],
    ["profissional", "/meu-dia", true],
    ["profissional", "/equipe", false],
    ["profissional", "/registrar-sessao", true],
    ["gestor", "/registrar-sessao", false],
    ["recepcao", "/registrar-sessao", false],
    ["profissional", "/configuracoes/areas-habilidades", true],
    ["gestor", "/configuracoes/areas-habilidades", true],
    ["recepcao", "/configuracoes/areas-habilidades", false],
    ["profissional", "/configuracoes/salas", false],
    ["responsavel", "/portal", true],
    ["responsavel", "/portal/agenda", true],
    ["responsavel", "/agenda", false],
    ["operador", "/plataforma", true],
    ["operador", "/", false],
    ["gestor", "/equipe-falsa", false],
    ["gestor", "/rota-desconhecida", false],
  ] as const)("%s em %s → %s", (perfil, caminho, esperado) => {
    expect(podeAcessar(perfil, caminho)).toBe(esperado);
  });
});

describe("destinoAposLogin", () => {
  it("usa o `volta` interno que o perfil pode abrir", () => {
    expect(destinoAposLogin("gestor", "/equipe?aba=convites")).toBe("/equipe?aba=convites");
  });

  it("ignora `volta` de outro perfil e vai para a página inicial", () => {
    expect(destinoAposLogin("recepcao", "/equipe")).toBe("/agenda");
    expect(destinoAposLogin("responsavel", null)).toBe("/portal");
    expect(destinoAposLogin("operador", "/")).toBe("/plataforma");
    expect(destinoAposLogin("profissional", undefined)).toBe("/meu-dia");
  });

  it.each(["https://malicioso.example/", "//malicioso.example", "/\\malicioso.example", "equipe"])(
    "recusa redirecionamento para fora do app (%s)",
    (volta) => {
      expect(destinoAposLogin("gestor", volta)).toBe("/");
    },
  );
});
