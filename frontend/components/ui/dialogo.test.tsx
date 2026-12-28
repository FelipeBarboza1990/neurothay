import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Dialogo } from "@/components/ui/dialogo";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { ErroApi } from "@/lib/api/erros";
import { violacoesAxe } from "@/tests/acessibilidade";

function Exemplo() {
  const [aberto, setAberto] = useState(false);
  return (
    <>
      <Botao onClick={() => setAberto(true)}>Abrir</Botao>
      <Dialogo aberto={aberto} titulo="Editar" aoFechar={() => setAberto(false)}>
        <Campo rotulo="Nome" />
        <Botao onClick={() => setAberto(false)}>Fechar</Botao>
      </Dialogo>
    </>
  );
}

describe("Dialogo", () => {
  it("foca o primeiro campo, prende o Tab, fecha no Esc e devolve o foco", async () => {
    const usuario = userEvent.setup();
    const { container } = render(<Exemplo />);
    await usuario.click(screen.getByRole("button", { name: "Abrir" }));
    const dialogo = screen.getByRole("dialog", { name: "Editar" });
    expect(dialogo).toHaveAttribute("aria-modal", "true");
    expect(screen.getByLabelText("Nome")).toHaveFocus();
    await usuario.tab();
    expect(screen.getByRole("button", { name: "Fechar" })).toHaveFocus();
    await usuario.tab();
    expect(screen.getByLabelText("Nome")).toHaveFocus();
    await usuario.tab({ shift: true });
    expect(screen.getByRole("button", { name: "Fechar" })).toHaveFocus();
    expect(await violacoesAxe(container)).toEqual([]);
    await usuario.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Abrir" })).toHaveFocus();
  });
});

describe("DialogoConfirmacao", () => {
  it("Cancelar recebe o foco; falha da ação aparece no diálogo, que continua aberto", async () => {
    const usuario = userEvent.setup();
    const aoConfirmar = vi
      .fn()
      .mockRejectedValue(new ErroApi({ status: 409, codigo: "conflito", titulo: "Conflito" }));
    render(
      <DialogoConfirmacao
        aberto
        titulo="Encerrar"
        descricao="Tem certeza?"
        rotuloConfirmar="Encerrar agora"
        aoConfirmar={aoConfirmar}
        aoFechar={vi.fn()}
      />,
    );
    const dialogo = screen.getByRole("alertdialog", { name: "Encerrar" });
    expect(dialogo).toHaveAccessibleDescription("Tem certeza?");
    expect(screen.getByRole("button", { name: "Cancelar" })).toHaveFocus();
    await usuario.click(screen.getByRole("button", { name: "Encerrar agora" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/conflita com o estado atual/);
    expect(dialogo).toBeInTheDocument();
  });
});
