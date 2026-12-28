import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FormularioConvite } from "@/components/acesso/formulario-convite";
import { violacoesAxe } from "@/tests/acessibilidade";
import {
  criarApiFalsa,
  json,
  problema,
  renderComSessao,
  tokenFalso,
  usuarioFalso,
} from "@/tests/api-falsa";

const TOKEN = "k".repeat(43);
const navegacao = vi.hoisted(() => ({
  roteador: { replace: vi.fn(), push: vi.fn() },
  busca: new URLSearchParams(),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => navegacao.roteador,
  useSearchParams: () => navegacao.busca,
}));

const SEM_SESSAO = { "POST /auth/refresh": problema(401, "nao_autenticado") };
const convite = (dados: Record<string, unknown> = {}) =>
  json({
    clinica_nome: "Clínica Alfa",
    perfil: "profissional",
    email_mascarado: "a***@clinica-alfa.example",
    expira_em: "2027-01-01T15:00:00Z",
    conta_existente: false,
    ...dados,
  });

beforeEach(() => {
  navegacao.busca = new URLSearchParams({ token: TOKEN });
  navegacao.roteador.replace.mockClear();
});

describe("FormularioConvite", () => {
  it("mostra a clínica e o perfil, cria a conta e segue para configurar o 2FA", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      [`GET /auth/convites/${TOKEN}`]: convite(),
      "POST /auth/convites/aceitar": json(
        {
          etapa: "configurar_segundo_fator",
          tokens: {
            access_token: tokenFalso({ cfg: true }),
            token_type: "Bearer",
            expires_in: 900,
          },
        },
        201,
      ),
      "POST /auth/2fa/configurar": json({
        otpauth_uri: "otpauth://totp/NeuroThay:ana?secret=JBSWY3DPEHPK3PXP",
      }),
    });
    const { container } = renderComSessao(<FormularioConvite />, api.cliente);

    expect(await screen.findByText("Clínica Alfa")).toBeInTheDocument();
    expect(screen.getByText(/convidou/)).toHaveTextContent(
      "Clínica Alfa convidou a***@clinica-alfa.example para entrar como Profissional.",
    );
    expect(screen.getByText(/Válido até/)).toHaveTextContent("1 de janeiro de 2027");
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.click(screen.getByRole("button", { name: "Aceitar convite" }));
    expect(screen.getByLabelText("Nome completo")).toHaveAttribute("aria-invalid", "true");
    expect(api.doCaminho("POST", "/auth/convites/aceitar")).toHaveLength(0);

    await usuario.type(screen.getByLabelText("Nome completo"), "Ana Psicóloga");
    await usuario.type(screen.getByLabelText("Senha"), "uma frase longa o bastante");
    await usuario.type(screen.getByLabelText("Repita a senha"), "uma frase longa o bastante");
    await usuario.click(screen.getByRole("button", { name: "Aceitar convite" }));

    expect(
      await screen.findByRole("heading", { name: "Configure a verificação em duas etapas" }),
    ).toBeInTheDocument();
    expect(api.doCaminho("POST", "/auth/convites/aceitar")[0]?.corpo).toEqual({
      token: TOKEN,
      nome: "Ana Psicóloga",
      senha: "uma frase longa o bastante",
    });
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("conta existente confirma só com a senha atual e entra", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      [`GET /auth/convites/${TOKEN}`]: convite({ perfil: "responsavel", conta_existente: true }),
      "POST /auth/convites/aceitar": json(
        {
          etapa: "concluido",
          tokens: {
            access_token: tokenFalso({ perfil: "responsavel", cid: "c1" }),
            token_type: "Bearer",
            expires_in: 900,
          },
        },
        201,
      ),
      "GET /me": json(usuarioFalso({ nome: "Mariana" })),
    });
    renderComSessao(<FormularioConvite />, api.cliente);

    await usuario.type(await screen.findByLabelText("Senha"), "minha senha atual");
    expect(screen.queryByLabelText("Nome completo")).not.toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Aceitar convite" }));

    await waitFor(() => expect(navegacao.roteador.replace).toHaveBeenCalledWith("/portal"));
    expect(api.doCaminho("POST", "/auth/convites/aceitar")[0]?.corpo).toEqual({
      token: TOKEN,
      senha: "minha senha atual",
    });
  });

  it("convite inválido, usado ou expirado mostra orientação", async () => {
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      [`GET /auth/convites/${TOKEN}`]: problema(404, "nao_encontrado"),
    });
    const { container } = renderComSessao(<FormularioConvite />, api.cliente);
    expect(
      await screen.findByRole("heading", { name: "Convite indisponível" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Peça um novo convite à clínica/)).toBeInTheDocument();
    expect(await violacoesAxe(container)).toEqual([]);
  });

  it("senha recusada pela API (vazada) aparece no campo", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa({
      ...SEM_SESSAO,
      [`GET /auth/convites/${TOKEN}`]: convite(),
      "POST /auth/convites/aceitar": problema(422, "validacao", {
        erros: [{ campo: "senha", mensagem: "Esta senha apareceu em vazamentos conhecidos." }],
      }),
    });
    renderComSessao(<FormularioConvite />, api.cliente);
    await usuario.type(await screen.findByLabelText("Nome completo"), "Ana");
    await usuario.type(screen.getByLabelText("Senha"), "senha vazada 123");
    await usuario.type(screen.getByLabelText("Repita a senha"), "senha vazada 123");
    await usuario.click(screen.getByRole("button", { name: "Aceitar convite" }));
    await waitFor(() =>
      expect(screen.getByLabelText("Senha")).toHaveAccessibleDescription(
        expect.stringContaining("Esta senha apareceu em vazamentos conhecidos."),
      ),
    );
  });
});
