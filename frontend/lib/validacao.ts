/** Validações de formulário que espelham o contrato (docs/api/openapi.yaml). */

export type Erros<C extends string> = Partial<Record<C, string>>;

/** Texto do campo do formulário, sem espaços nas pontas. */
export function textoDe(dados: FormData, nome: string): string {
  return String(dados.get(nome) ?? "").trim();
}

/** Só os dígitos (para CPF e telefone digitados com máscara). */
export function digitos(valor: string): string {
  return valor.replace(/\D/g, "");
}

export function validarObrigatorio(valor: string, mensagem: string): string | undefined {
  return valor ? undefined : mensagem;
}

export function validarNome(valor: string, rotulo = "o nome"): string | undefined {
  if (!valor) return `Informe ${rotulo}.`;
  if (valor.length < 2) return "Use pelo menos 2 caracteres.";
  if (valor.length > 200) return "Use no máximo 200 caracteres.";
  return undefined;
}

/** CPF opcional: vazio passa; senão, 11 dígitos. */
export function validarCpf(valor: string): string | undefined {
  if (!valor) return undefined;
  return digitos(valor).length === 11 ? undefined : "O CPF tem 11 dígitos.";
}

export function validarEmail(valor: string, obrigatorio = false): string | undefined {
  if (!valor) return obrigatorio ? "Informe o e-mail." : undefined;
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(valor)
    ? undefined
    : "Informe um e-mail válido, como nome@exemplo.com.";
}

/** Telefone opcional: 10 a 15 dígitos, com ou sem + (DDD incluído). */
export function validarTelefone(valor: string): string | undefined {
  if (!valor) return undefined;
  const n = digitos(valor).length;
  return n >= 10 && n <= 15 ? undefined : "Informe o telefone com DDD, como (11) 91234-5678.";
}

/** Data `AAAA-MM-DD` obrigatória e não futura (`hoje` no mesmo formato). */
export function validarDataPassada(
  valor: string,
  hoje: string,
  mensagemVazio: string,
): string | undefined {
  if (!valor) return mensagemVazio;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(valor)) return "Informe a data no formato dd/mm/aaaa.";
  return valor > hoje ? "A data não pode estar no futuro." : undefined;
}

/** Tira os vazios, para não mandar campos opcionais em branco à API. */
export function semVazios<T extends Record<string, unknown>>(objeto: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(objeto).filter(([, valor]) => valor !== "" && valor !== undefined),
  ) as Partial<T>;
}

/** Foca o primeiro campo inválido do formulário (depois de mostrar os erros). */
export function focarPrimeiroErro(formulario: HTMLFormElement | null): void {
  requestAnimationFrame(() => {
    formulario?.querySelector<HTMLElement>("[aria-invalid='true']")?.focus();
  });
}
