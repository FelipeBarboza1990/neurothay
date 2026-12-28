import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FormularioLogin } from "@/components/acesso/formulario-login";
import { violacoesAxe } from "@/tests/acessibilidade";
import {
  criarApiFalsa,
  json,
  problema,
  renderComSessao,
  tokenFalso,
  usuarioFalso,
} from "@/tests/api-falsa";

const navegacao = vi.hoisted(() => {
  const roteador = { replace: vi.fn(), push: vi.fn() };
  return { roteador, busca: new URLSearchParams() };
});
vi.mock("next/navigation", () => ({
  useRouter: () => navegacao.roteador,
  useSearchParams: () => navegacao.busca,
  usePathname: () => "/login",
}));

const CLINICA = "00000000-0000-4000-8000-0000000000a1";
const SEM_SESSAO = { "POST /auth/refresh": problema(401, "nao_autenticado") };
const tokens = (claims: Record<string, unknown>) => ({
  access_token: tokenFalso(claims),
  token_type: "Bearer",
  expires_in: 900,
});
const OTPAUTH =
  "otpauth://totp/NeuroThay:renata%40clinica-alfa.example?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP&issuer=NeuroThay";
const CODIGOS = Array.from({ length: 10 }, (_, i) => `AB${i}C-D${i}EF`);

async function entrar(
  usuario: ReturnType<typeof userEvent.setup>,
  email = "renata@clinica-alfa.example",
) {
  await usuario.type(screen.getByLabelText("E-mail"), email);
  await usuario.type(screen.getByLabelText("Senha"), "uma senha qualquer");
  await usuario.click(screen.getByRole("button", { name: "Continuar" }));
}

function armazenamentoIntocado() {
  expect(localStorage.length).toBe(0);
  expect(sessionStorage.length).toBe(0);
  expect(document.cookie).toBe("");
}

beforeEach(() => {
  navegacao.roteador.replace.mockClear();
  navegacao.busca = new URLSearchParams();
  localStorage.clear();
  sessionStorage.clear();
});

describe("FormularioLogin", () => {
  it("valida os campos antes de chamar a API", async () => {
    const api = criarApiFalsa(SEM_SESSAO);
    const usuario = userEvent.setup();
    renderComSessao(<FormularioLogin />, api.cliente);

    await usuario.click(screen.getByRole("button", { name: "Continuar" }));
    expect(screen.getByLabelText("E-mail")).toHaveAccessibleDescription("Informe o e-mail.");
    expect(screen.getByLabelText("Senha")).toHaveAccessibleDescription("Informe a senha.");

    await usuario.type(screen.getByLabelText("E-mail"), "sem-arroba");
    await usuario.click(screen.getByRole("button", { name: "Continuar" }));
    expect(screen.getByLabelText("E-mail")).toHaveAttribute("aria-invalid", "true");
    expect(api.doCaminho("POST", "/auth/login")).toHaveLength(0);
  });

  it("mensagem genérica para credenciais erradas (igual com conta bloqueada)", async () => {
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": problema(401, "nao_autenticado"),
    });
    const usuario = userEvent.setup();
    renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /E-mail ou senha incorretos.*bloqueado por alguns minutos/,
    );
  });

  it("limite de tentativas mostra quanto esperar (Retry-After)", async () => {
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": problema(429, "limite_excedido", {}, { "retry-after": "120" }),
    });
    const usuario = userEvent.setup();
    renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario);
    expect(await screen.findByRole("alert")).toHaveTextContent("aguarde 2 minutos");
  });

  it("etapa concluido: guarda o token só em memória e vai para a página inicial do perfil", async () => {
    const usuarioMariana = usuarioFalso({ nome: "Mariana", contextos: [] });
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": json({
        etapa: "concluido",
        tokens: tokens({ perfil: "responsavel", cid: CLINICA }),
      }),
      "GET /me": json(usuarioMariana),
    });
    const gravacoes = vi.spyOn(Storage.prototype, "setItem");
    const usuario = userEvent.setup();
    renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario, "mariana@clinica-alfa.example");
    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/portal"));
    expect(api.chamadas.find((c) => c.caminho === "/me")?.autorizacao).toMatch(/^Bearer /);
    expect(gravacoes).not.toHaveBeenCalled();
    armazenamentoIntocado();
  });

  it("respeita o `volta` permitido ao perfil", async () => {
    navegacao.busca = new URLSearchParams("volta=/equipe");
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": json({
        etapa: "concluido",
        tokens: tokens({ perfil: "gestor", cid: CLINICA }),
      }),
      "GET /me": json(usuarioFalso()),
    });
    const usuario = userEvent.setup();
    renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario);
    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/equipe"));
  });

  it("segundo fator e escolha de contexto, até a página inicial do perfil escolhido", async () => {
    const semContexto = tokens({});
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": json({ etapa: "segundo_fator", desafio_2fa: "desafio-1" }),
      "POST /auth/2fa/verificar": ({ corpo }) =>
        JSON.stringify(corpo).includes('"codigo":"123456"')
          ? json({
              etapa: "escolher_contexto",
              tokens: semContexto,
              contextos: [
                {
                  clinica_id: CLINICA,
                  clinica_nome: "Clínica Alfa",
                  perfis: ["gestor", "recepcao"],
                },
              ],
            })
          : problema(401, "nao_autenticado"),
      "POST /auth/contexto": json(tokens({ perfil: "recepcao", cid: CLINICA })),
      "GET /me": json(usuarioFalso()),
    });
    const usuario = userEvent.setup();
    const { container } = renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario);
    const titulo = await screen.findByRole("heading", { name: "Código de verificação" });
    expect(titulo).toHaveFocus();
    expect(screen.getByRole("list", { name: "Etapas do acesso" })).toHaveTextContent(
      "Concluído: E-mail e senha",
    );
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.type(screen.getByLabelText("Código de 6 dígitos"), "12a");
    await usuario.click(screen.getByRole("button", { name: "Entrar" }));
    expect(screen.getByLabelText("Código de 6 dígitos")).toHaveAccessibleDescription(
      "Digite os 6 dígitos do aplicativo autenticador.",
    );

    await usuario.clear(screen.getByLabelText("Código de 6 dígitos"));
    await usuario.type(screen.getByLabelText("Código de 6 dígitos"), "000000");
    await usuario.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Código incorreto");

    await usuario.clear(screen.getByLabelText("Código de 6 dígitos"));
    await usuario.type(screen.getByLabelText("Código de 6 dígitos"), "123456");
    await usuario.click(screen.getByRole("button", { name: "Entrar" }));
    expect(api.doCaminho("POST", "/auth/2fa/verificar").at(-1)?.corpo).toEqual({
      desafio_2fa: "desafio-1",
      codigo: "123456",
    });

    await screen.findByRole("heading", { name: "Escolha onde entrar" });
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.click(screen.getByRole("radio", { name: "Recepção em Clínica Alfa" }));
    await usuario.click(screen.getByRole("button", { name: "Entrar" }));

    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/agenda"));
    const contexto = api.doCaminho("POST", "/auth/contexto")[0];
    expect(contexto?.corpo).toEqual({ clinica_id: CLINICA, perfil: "recepcao" });
    expect(contexto?.autorizacao).toBe(`Bearer ${semContexto.access_token}`);
    armazenamentoIntocado();
  });

  it("aceita código de recuperação no formato XXXX-XXXX", async () => {
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": json({ etapa: "segundo_fator", desafio_2fa: "d" }),
      "POST /auth/2fa/verificar": json({
        etapa: "concluido",
        tokens: tokens({ perfil: "gestor", cid: CLINICA }),
      }),
      "GET /me": json(usuarioFalso()),
    });
    const usuario = userEvent.setup();
    renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario);
    await usuario.click(
      await screen.findByRole("button", { name: "Usar um código de recuperação" }),
    );
    await usuario.type(screen.getByLabelText("Código de recuperação"), "ab1c-d2ef");
    await usuario.click(screen.getByRole("button", { name: "Entrar" }));

    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/"));
    expect(api.doCaminho("POST", "/auth/2fa/verificar")[0]?.corpo).toEqual({
      desafio_2fa: "d",
      codigo: "AB1C-D2EF",
    });
  });

  it("depois de 5 códigos errados, volta ao e-mail e senha", async () => {
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": json({ etapa: "segundo_fator", desafio_2fa: "d" }),
      "POST /auth/2fa/verificar": problema(401, "nao_autenticado"),
    });
    const usuario = userEvent.setup();
    renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario);
    const campo = await screen.findByLabelText("Código de 6 dígitos");
    for (let i = 0; i < 5; i += 1) {
      await usuario.clear(campo);
      await usuario.type(campo, "000000");
      await usuario.click(screen.getByRole("button", { name: "Entrar" }));
      if (i < 4) await screen.findByText(/Código incorreto/);
    }
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "entre de novo com seu e-mail e sua senha",
    );
  });

  it("primeiro acesso: configura o 2FA, mostra os 10 códigos uma vez e conclui o login", async () => {
    const configuracao = tokens({ cfg: true });
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": json({ etapa: "configurar_segundo_fator", tokens: configuracao }),
      "POST /auth/2fa/configurar": json({ otpauth_uri: OTPAUTH }),
      "POST /auth/2fa/ativar": json({
        codigos_recuperacao: CODIGOS,
        sessao: { etapa: "concluido", tokens: tokens({ perfil: "gestor", cid: CLINICA }) },
      }),
      "GET /me": json(usuarioFalso()),
    });
    const usuario = userEvent.setup();
    const { container } = renderComSessao(<FormularioLogin />, api.cliente);

    await entrar(usuario);
    expect(
      await screen.findByRole("img", { name: /QR code da conta NeuroThay/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("JBSW Y3DP EHPK 3PXP JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();
    expect(api.doCaminho("POST", "/auth/2fa/configurar")).toHaveLength(1);
    expect(api.doCaminho("POST", "/auth/2fa/configurar")[0]?.autorizacao).toBe(
      `Bearer ${configuracao.access_token}`,
    );
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.type(screen.getByLabelText("Código de 6 dígitos"), "654321");
    await usuario.click(screen.getByRole("button", { name: "Ativar verificação" }));

    const lista = await screen.findByRole("list", { name: "Códigos de recuperação" });
    expect(within(lista).getAllByRole("listitem")).toHaveLength(10);
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: "Continuar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Confirme que guardou os códigos");
    expect(navegacao.roteador.replace).not.toHaveBeenCalled();

    await usuario.click(screen.getByRole("checkbox", { name: /Guardei os códigos/ }));
    await usuario.click(screen.getByRole("button", { name: "Continuar" }));
    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/"));
    expect(api.cliente.token).not.toBe(configuracao.access_token);
    armazenamentoIntocado();
  });

  it("quem já tem sessão válida (cookie) vai direto para a página inicial", async () => {
    const api = criarApiFalsa({
      "POST /auth/refresh": json(tokens({ perfil: "profissional", cid: CLINICA })),
      "GET /me": json(usuarioFalso()),
    });
    renderComSessao(<FormularioLogin />, api.cliente);
    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/meu-dia"));
  });

  it("não tem violações de acessibilidade no passo de e-mail e senha, nem com erro", async () => {
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      "POST /auth/login": problema(401, "nao_autenticado"),
    });
    const usuario = userEvent.setup();
    const { container } = renderComSessao(<FormularioLogin />, api.cliente);
    expect(await violacoesAxe(container)).toEqual([]);
    await entrar(usuario);
    await screen.findByRole("alert");
    expect(await violacoesAxe(container)).toEqual([]);
  });
});
