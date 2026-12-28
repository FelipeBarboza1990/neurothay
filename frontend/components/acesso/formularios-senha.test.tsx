import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  FormularioEsqueciSenha,
  FormularioRedefinirSenha,
} from "@/components/acesso/formularios-senha";
import { violacoesAxe } from "@/tests/acessibilidade";
import { criarApiFalsa, problema, renderComSessao } from "@/tests/api-falsa";

const navegacao = vi.hoisted(() => ({ busca: new URLSearchParams() }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => navegacao.busca,
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

const SEM_SESSAO = { "POST /auth/refresh": problema(401, "nao_autenticado") };

beforeEach(() => {
  navegacao.busca = new URLSearchParams("token=t".padEnd(40, "x"));
});

describe("FormularioEsqueciSenha", () => {
  it("responde igual exista ou não a conta", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa({ ...SEM_SESSAO, "POST /auth/senha/esqueci": { status: 202 } });
    const { container } = renderComSessao(<FormularioEsqueciSenha />, api.cliente);
    expect(await violacoesAxe(container)).toEqual([]);

    await usuario.type(screen.getByLabelText("E-mail"), "quem@x.example");
    await usuario.click(screen.getByRole("button", { name: "Enviar link" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Se o e-mail estiver cadastrado");
    expect(api.doCaminho("POST", "/auth/senha/esqueci")[0]?.corpo).toEqual({
      email: "quem@x.example",
    });
  });
});

describe("FormularioRedefinirSenha", () => {
  it("valida tamanho e confirmação antes de enviar", async () => {
    const usuario = userEvent.setup();
    const api = criarApiFalsa(SEM_SESSAO);
    renderComSessao(<FormularioRedefinirSenha />, api.cliente);

    await usuario.type(screen.getByLabelText("Nova senha"), "curta");
    await usuario.click(screen.getByRole("button", { name: "Salvar nova senha" }));
    expect(screen.getByLabelText("Nova senha")).toHaveAccessibleDescription(
      expect.stringContaining("Use pelo menos 12 caracteres."),
    );

    await usuario.clear(screen.getByLabelText("Nova senha"));
    await usuario.type(screen.getByLabelText("Nova senha"), "uma frase longa o bastante");
    await usuario.type(screen.getByLabelText("Repita a senha"), "outra frase longa demais");
    await usuario.click(screen.getByRole("button", { name: "Salvar nova senha" }));
    expect(screen.getByLabelText("Repita a senha")).toHaveAccessibleDescription(
      "As duas senhas não conferem.",
    );
    expect(api.doCaminho("POST", "/auth/senha/redefinir")).toHaveLength(0);
  });

  it("senha vazada recusada pela API aparece no campo; link vencido pede outro", async () => {
    const usuario = userEvent.setup();
    let resposta = problema(422, "validacao", {
      erros: [{ campo: "nova_senha", mensagem: "Esta senha apareceu em vazamentos conhecidos." }],
    });
    const api = criarApiFalsa({ ...SEM_SESSAO, "POST /auth/senha/redefinir": () => resposta });
    renderComSessao(<FormularioRedefinirSenha />, api.cliente);

    await usuario.type(screen.getByLabelText("Nova senha"), "senha vazada 123");
    await usuario.type(screen.getByLabelText("Repita a senha"), "senha vazada 123");
    await usuario.click(screen.getByRole("button", { name: "Salvar nova senha" }));
    expect(
      await screen.findByText("Esta senha apareceu em vazamentos conhecidos."),
    ).toBeInTheDocument();

    resposta = problema(404, "nao_encontrado");
    await usuario.click(screen.getByRole("button", { name: "Salvar nova senha" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Este link é inválido ou já expirou.",
    );
    expect(screen.getByRole("link", { name: "Pedir um novo link" })).toHaveAttribute(
      "href",
      "/esqueci-senha",
    );
  });

  it("sem token no link, orienta a pedir outro", () => {
    navegacao.busca = new URLSearchParams();
    renderComSessao(<FormularioRedefinirSenha />, criarApiFalsa(SEM_SESSAO).cliente);
    expect(screen.getByRole("heading", { name: "Link incompleto" })).toBeInTheDocument();
  });
});
