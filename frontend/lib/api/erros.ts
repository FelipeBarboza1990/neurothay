import type { Esquemas } from "@/lib/api/tipos";

type ErroDeCampo = NonNullable<Esquemas["Problema"]["erros"]>[number];
/** Agendamento que ocupa o horário pedido (extensão `conflitos` do 409 `conflito_agenda`). */
export type ConflitoAgenda = NonNullable<Esquemas["Problema"]["conflitos"]>[number];

/** Códigos que o frontend sabe derivar só do status, quando a resposta não traz problem+json. */
const CODIGO_POR_STATUS: Record<number, string> = {
  400: "requisicao_invalida",
  401: "nao_autenticado",
  403: "sem_permissao",
  404: "nao_encontrado",
  409: "conflito",
  412: "precondicao_falhou",
  422: "validacao",
  429: "limite_excedido",
};

/**
 * Erro devolvido pela API no formato RFC 9457 (`application/problem+json`).
 * A tela decide a mensagem pelo `codigo`, que é estável (docs/07_api.md, 7.6).
 */
export class ErroApi extends Error {
  override readonly name = "ErroApi";
  readonly status: number;
  readonly codigo: string;
  readonly titulo: string;
  readonly detalhe: string | undefined;
  readonly erros: readonly ErroDeCampo[];
  readonly conflitos: readonly ConflitoAgenda[];
  readonly requestId: string | undefined;
  /** Segundos de espera indicados em `Retry-After` (respostas 429). */
  readonly tentarEmSegundos: number | undefined;

  constructor(dados: {
    status: number;
    codigo: string;
    titulo: string;
    detalhe?: string;
    erros?: readonly ErroDeCampo[];
    conflitos?: readonly ConflitoAgenda[];
    requestId?: string;
    tentarEmSegundos?: number;
  }) {
    super(dados.detalhe ?? dados.titulo);
    this.status = dados.status;
    this.codigo = dados.codigo;
    this.titulo = dados.titulo;
    this.detalhe = dados.detalhe;
    this.erros = dados.erros ?? [];
    this.conflitos = dados.conflitos ?? [];
    this.requestId = dados.requestId;
    this.tentarEmSegundos = dados.tentarEmSegundos;
  }
}

/** A API não respondeu (fora do ar, sem rede, CORS). */
export class ErroRede extends Error {
  override readonly name = "ErroRede";
  constructor() {
    super("Não foi possível falar com o servidor.");
  }
}

function texto(valor: unknown): string | undefined {
  return typeof valor === "string" ? valor : undefined;
}

function lerErrosDeCampo(valor: unknown): ErroDeCampo[] {
  if (!Array.isArray(valor)) return [];
  return valor.flatMap((item: unknown) => {
    if (typeof item !== "object" || item === null) return [];
    const campo = "campo" in item ? texto(item.campo) : undefined;
    const mensagem = "mensagem" in item ? texto(item.mensagem) : undefined;
    return campo !== undefined && mensagem !== undefined ? [{ campo, mensagem }] : [];
  });
}

function lerConflitos(valor: unknown): ConflitoAgenda[] {
  if (!Array.isArray(valor)) return [];
  return valor.flatMap((item: unknown) => {
    if (typeof item !== "object" || item === null) return [];
    const { agendamento_id, inicio, fim, motivo } = item as Record<string, unknown>;
    const id = texto(agendamento_id);
    const de = texto(inicio);
    const ate = texto(fim);
    if (!id || !de || !ate) return [];
    if (motivo !== "profissional_ocupado" && motivo !== "sala_ocupada") return [];
    return [{ agendamento_id: id, inicio: de, fim: ate, motivo }];
  });
}

function lerTentarEm(resposta: Response): number | undefined {
  const valor = resposta.headers.get("retry-after");
  if (valor === null) return undefined;
  const segundos = Number(valor);
  if (Number.isFinite(segundos)) return Math.max(0, segundos);
  const data = Date.parse(valor);
  return Number.isNaN(data) ? undefined : Math.max(0, Math.ceil((data - Date.now()) / 1000));
}

/** Converte uma resposta de erro em `ErroApi`, mesmo quando o corpo não segue o contrato. */
export async function lerProblema(resposta: Response): Promise<ErroApi> {
  const tipo = resposta.headers.get("content-type") ?? "";
  let corpo: Record<string, unknown> = {};
  if (tipo.includes("json")) {
    try {
      const lido: unknown = await resposta.json();
      if (typeof lido === "object" && lido !== null) corpo = lido as Record<string, unknown>;
    } catch {
      // Corpo malformado: segue só com o status.
    }
  }
  return new ErroApi({
    status: resposta.status,
    codigo: texto(corpo.codigo) ?? CODIGO_POR_STATUS[resposta.status] ?? "erro_interno",
    titulo: texto(corpo.title) ?? (resposta.statusText || "Erro"),
    detalhe: texto(corpo.detail),
    erros: lerErrosDeCampo(corpo.erros),
    conflitos: lerConflitos(corpo.conflitos),
    requestId: texto(corpo.request_id),
    tentarEmSegundos: lerTentarEm(resposta),
  });
}

/** Mensagens em português por `codigo`; o padrão cobre códigos novos (docs/07_api.md, 7.9). */
const MENSAGENS: Record<string, string> = {
  nao_autenticado: "Sua sessão expirou. Entre novamente.",
  segundo_fator_necessario: "Esta ação exige a verificação em duas etapas.",
  sem_permissao: "Seu perfil não tem permissão para esta ação.",
  clinica_suspensa: "O acesso a esta clínica está suspenso. Fale com a gestão da clínica.",
  nao_encontrado: "Não encontramos o que você procurou.",
  conflito_agenda: "O horário escolhido já está ocupado.",
  conflito: "Esta ação conflita com o estado atual. Atualize a página e tente de novo.",
  validacao: "Confira os campos destacados.",
  precondicao_falhou:
    "Outra pessoa alterou estes dados enquanto você editava. Recarregue a página e tente de novo.",
  fora_da_equipe: "Você não faz parte da equipe de atendimento desta criança.",
  limite_excedido: "Muitas tentativas seguidas. Aguarde um pouco e tente de novo.",
};

/** Mensagem curta para o usuário a partir de qualquer erro lançado pelo cliente da API. */
export function mensagemDeErro(erro: unknown): string {
  if (erro instanceof ErroRede) {
    return "Não foi possível falar com o servidor. Verifique sua conexão e tente de novo.";
  }
  if (erro instanceof ErroApi) {
    const mensagem = MENSAGENS[erro.codigo];
    if (mensagem) return mensagem;
    if (erro.status >= 500) {
      return `Erro inesperado no servidor. Tente de novo em instantes${
        erro.requestId ? ` (código ${erro.requestId})` : ""
      }.`;
    }
    return erro.detalhe ?? erro.titulo;
  }
  return "Algo deu errado. Tente de novo.";
}

/** Erros de validação por campo (`erros[].campo` → mensagem), para ligar aos campos do formulário. */
export function errosPorCampo(erro: unknown): Record<string, string> {
  if (!(erro instanceof ErroApi)) return {};
  return Object.fromEntries(erro.erros.map(({ campo, mensagem }) => [campo, mensagem]));
}

/** Minutos de espera de um 429, arredondados para cima (no mínimo 1). */
export function minutosDeEspera(erro: ErroApi): number | undefined {
  return erro.tentarEmSegundos === undefined
    ? undefined
    : Math.max(1, Math.ceil(erro.tentarEmSegundos / 60));
}
