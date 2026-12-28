import { Campo } from "@/components/ui/campo";

export type ErrosNovaSenha = { senha?: string; confirmacao?: string };

/** Regras do contrato (`Senha`): de 12 a 128 caracteres. Senhas vazadas a API recusa (422). */
export function validarNovaSenha(senha: string, confirmacao: string): ErrosNovaSenha {
  const erros: ErrosNovaSenha = {};
  if (senha.length < 12) erros.senha = "Use pelo menos 12 caracteres.";
  else if (senha.length > 128) erros.senha = "Use no máximo 128 caracteres.";
  if (!erros.senha && confirmacao !== senha) erros.confirmacao = "As duas senhas não conferem.";
  return erros;
}

/** Nova senha + confirmação, com a regra explicada antes do erro. */
export function CamposNovaSenha({
  erros,
  rotulo = "Nova senha",
}: {
  erros: ErrosNovaSenha;
  rotulo?: string;
}) {
  return (
    <>
      <Campo
        name="senha"
        rotulo={rotulo}
        type="password"
        autoComplete="new-password"
        required
        minLength={12}
        maxLength={128}
        ajuda="Pelo menos 12 caracteres. Uma frase fácil de lembrar funciona bem. Senhas que já vazaram na internet não são aceitas."
        erro={erros.senha}
      />
      <Campo
        name="confirmacao"
        rotulo="Repita a senha"
        type="password"
        autoComplete="new-password"
        required
        erro={erros.confirmacao}
      />
    </>
  );
}
