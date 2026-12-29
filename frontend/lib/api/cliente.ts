import type { paths } from "@/lib/api/esquema";
import { ErroApi, ErroRede, lerProblema } from "@/lib/api/erros";
import type {
  ArgsChamada,
  CaminhoCom,
  Metodo,
  Operacao,
  OpcoesChamada,
  RespostaDe,
  Tokens,
} from "@/lib/api/tipos";

/** Rotas de autenticação em que um 401 é a própria resposta, não um token vencido. */
const SEM_RENOVACAO: Record<string, true> = {
  "/auth/login": true,
  "/auth/2fa/verificar": true,
  "/auth/refresh": true,
  "/auth/logout": true,
};

/** Nome do Web Lock que serializa a renovação entre abas (o cookie de refresh é um só). */
const TRAVA_RENOVACAO = "neurothay:renovar-sessao";

type OuvinteToken = (token: string | null) => void;

type OpcoesBrutas = {
  caminho?: Record<string, string>;
  consulta?: Record<string, string | number | undefined>;
  corpo?: unknown;
  signal?: AbortSignal;
  versao?: string;
  cabecalhos?: Record<string, string>;
};

/**
 * Cliente HTTP tipado pelo contrato (docs/api/openapi.yaml).
 *
 * - O access token fica só em memória, neste objeto (nunca em localStorage, sessionStorage
 *   ou cookie legível); o refresh token é um cookie httpOnly que o navegador envia
 *   apenas para `/v1/auth/*` (por isso `credentials: "include"` só nessas rotas).
 * - Um 401 com token enviado dispara uma única renovação (single-flight: chamadas
 *   simultâneas esperam a mesma) e a chamada é repetida uma vez com o token novo.
 * - Erros viram `ErroApi` (problem+json) ou `ErroRede`.
 */
export class ClienteApi {
  readonly #urlBase: string;
  readonly #fetch: typeof fetch;
  #token: string | null = null;
  #renovando: Promise<string | null> | null = null;
  readonly #ouvintes = new Set<OuvinteToken>();

  constructor(urlBase: string, opcoes: { fetch?: typeof fetch } = {}) {
    this.#urlBase = `${urlBase.replace(/\/+$/, "")}/v1`;
    this.#fetch = opcoes.fetch ?? ((...args) => globalThis.fetch(...args));
  }

  get token(): string | null {
    return this.#token;
  }

  definirToken(token: string | null): void {
    if (token === this.#token) return;
    this.#token = token;
    for (const ouvinte of this.#ouvintes) ouvinte(token);
  }

  /** Avisa quando o token muda (renovação, troca de contexto, sessão encerrada). */
  aoMudarToken(ouvinte: OuvinteToken): () => void {
    this.#ouvintes.add(ouvinte);
    return () => this.#ouvintes.delete(ouvinte);
  }

  /**
   * Troca o cookie de refresh por um access token novo. Devolve `null` quando não há
   * sessão (401); falha de rede ou 5xx lançam erro sem derrubar a sessão atual.
   */
  renovar(): Promise<string | null> {
    this.#renovando ??= this.#renovarComTrava().finally(() => {
      this.#renovando = null;
    });
    return this.#renovando;
  }

  async #renovarComTrava(): Promise<string | null> {
    const locks = typeof navigator === "undefined" ? undefined : navigator.locks;
    return locks
      ? locks.request(TRAVA_RENOVACAO, () => this.#executarRenovacao())
      : this.#executarRenovacao();
  }

  async #executarRenovacao(): Promise<string | null> {
    try {
      const tokens = await this.#enviar("post", "/auth/refresh", {}, false);
      this.definirToken((tokens as Tokens).access_token);
      return (tokens as Tokens).access_token;
    } catch (erro) {
      if (erro instanceof ErroApi && erro.status === 401) {
        this.definirToken(null);
        return null;
      }
      throw erro;
    }
  }

  get<C extends CaminhoCom<"get">>(caminho: C, ...[opcoes]: ArgsChamada<Operacao<C, "get">>) {
    return this.#chamar<C, "get">("get", caminho, opcoes);
  }

  post<C extends CaminhoCom<"post">>(caminho: C, ...[opcoes]: ArgsChamada<Operacao<C, "post">>) {
    return this.#chamar<C, "post">("post", caminho, opcoes);
  }

  patch<C extends CaminhoCom<"patch">>(caminho: C, ...[opcoes]: ArgsChamada<Operacao<C, "patch">>) {
    return this.#chamar<C, "patch">("patch", caminho, opcoes);
  }

  put<C extends CaminhoCom<"put">>(caminho: C, ...[opcoes]: ArgsChamada<Operacao<C, "put">>) {
    return this.#chamar<C, "put">("put", caminho, opcoes);
  }

  delete<C extends CaminhoCom<"delete">>(
    caminho: C,
    ...[opcoes]: ArgsChamada<Operacao<C, "delete">>
  ) {
    return this.#chamar<C, "delete">("delete", caminho, opcoes);
  }

  /**
   * Como `get`/`patch`/`put`, mas devolve também o `ETag` da resposta (versão do recurso),
   * para mandar de volta em `versao` (`If-Match`) na próxima edição.
   */
  async comVersao<M extends Metodo, C extends CaminhoCom<M>>(
    metodo: M,
    caminho: C,
    opcoes: OpcoesChamada<Operacao<C, M>>,
  ): Promise<{ dados: RespostaDe<Operacao<C, M>>; versao: string | undefined }> {
    const resposta = await this.#enviar(metodo, caminho, opcoes, true, true);
    return resposta as { dados: RespostaDe<Operacao<C, M>>; versao: string | undefined };
  }

  async #chamar<C extends keyof paths, M extends Metodo>(
    metodo: M,
    caminho: C,
    opcoes: OpcoesChamada<Operacao<C, M>> | undefined,
  ): Promise<RespostaDe<Operacao<C, M>>> {
    return (await this.#enviar(metodo, caminho, opcoes ?? {}, true)) as RespostaDe<Operacao<C, M>>;
  }

  async #enviar(
    metodo: Metodo,
    caminho: string,
    opcoes: OpcoesBrutas,
    podeRenovar: boolean,
    comVersao = false,
  ): Promise<unknown> {
    const tokenEnviado = this.#token;
    const resposta = await this.#requisicao(metodo, caminho, opcoes, tokenEnviado);

    if (resposta.status === 401 && podeRenovar && tokenEnviado && !SEM_RENOVACAO[caminho]) {
      const problema = await lerProblema(resposta);
      // Token de configuração do 2FA ou sem `otp`: renovar não resolve.
      if (problema.codigo === "segundo_fator_necessario") throw problema;
      // Outra chamada pode já ter renovado enquanto esta esperava.
      const novo = this.#token !== tokenEnviado ? this.#token : await this.renovar();
      if (!novo) throw problema;
      return this.#enviar(metodo, caminho, opcoes, false, comVersao);
    }
    if (!resposta.ok) throw await lerProblema(resposta);
    const dados: unknown = resposta.status === 204 ? undefined : await resposta.json();
    return comVersao ? { dados, versao: resposta.headers.get("etag") ?? undefined } : dados;
  }

  async #requisicao(
    metodo: Metodo,
    caminho: string,
    { caminho: parametros, consulta, corpo, signal, versao, cabecalhos: extras }: OpcoesBrutas,
    token: string | null,
  ): Promise<Response> {
    const trecho = caminho.replace(/\{(\w+)\}/g, (_, nome: string) =>
      encodeURIComponent(parametros?.[nome] ?? ""),
    );
    const url = new URL(`${this.#urlBase}${trecho}`);
    for (const [nome, valor] of Object.entries(consulta ?? {})) {
      if (valor !== undefined) url.searchParams.set(nome, String(valor));
    }
    const cabecalhos: Record<string, string> = {
      ...extras,
      accept: "application/json, application/problem+json",
    };
    if (corpo !== undefined) cabecalhos["content-type"] = "application/json";
    if (token) cabecalhos.authorization = `Bearer ${token}`;
    if (versao) cabecalhos["if-match"] = versao;

    try {
      return await this.#fetch(url, {
        method: metodo.toUpperCase(),
        headers: cabecalhos,
        body: corpo === undefined ? undefined : JSON.stringify(corpo),
        credentials: caminho.startsWith("/auth/") ? "include" : "omit",
        cache: "no-store",
        signal,
      });
    } catch (erro) {
      if (erro instanceof DOMException && erro.name === "AbortError") throw erro;
      throw new ErroRede();
    }
  }
}

/** URL da API para o navegador (embutida no build pelo Next). */
export const URL_API = process.env.NEXT_PUBLIC_NEUROTHAY_API_URL ?? "http://localhost:8000";
