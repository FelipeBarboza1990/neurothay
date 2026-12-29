import type { components, paths } from "@/lib/api/esquema";

/** Esquemas do contrato (`components.schemas` de docs/api/openapi.yaml). */
export type Esquemas = components["schemas"];

export type Perfil = Esquemas["Perfil"];
export type Tokens = Esquemas["Tokens"];
export type ResultadoLogin = Esquemas["ResultadoLogin"];
export type ContextoDisponivel = Esquemas["ContextoDisponivel"];
export type UsuarioAtual = Esquemas["UsuarioAtual"];
export type Vinculo = Esquemas["Vinculo"];
export type Convite = Esquemas["Convite"];
export type Clinica = Esquemas["Clinica"];
export type Crianca = Esquemas["Crianca"];
export type Responsavel = Esquemas["Responsavel"];
export type CriancaResponsavel = Esquemas["CriancaResponsavel"];
export type Parentesco = Esquemas["Parentesco"];
export type Consentimento = Esquemas["Consentimento"];
export type Termo = Esquemas["Termo"];
export type MembroEquipe = Esquemas["MembroEquipe"];
export type Profissional = Esquemas["Profissional"];
export type PerfilClinico = Esquemas["PerfilClinico"];
export type Diagnostico = Esquemas["Diagnostico"];
export type ItemPerfil = Esquemas["ItemPerfil"];
export type TipoItemPerfil = ItemPerfil["tipo"];
export type FonteInformacao = Esquemas["FonteInformacao"];
export type ClinicaEntrada = Esquemas["ClinicaEntrada"];
export type Sala = Esquemas["Sala"];
export type ProfissionalEntrada = Esquemas["ProfissionalEntrada"];
export type Profissao = Esquemas["Profissao"];
export type Disponibilidade = Esquemas["Disponibilidade"];
export type Agendamento = Esquemas["Agendamento"];
export type StatusAgendamento = Esquemas["StatusAgendamento"];
export type SerieAgendamentoCriada = Esquemas["SerieAgendamentoCriada"];
export type Indicadores = Esquemas["Indicadores"];
export type MeuDia = Esquemas["MeuDia"];
export type Area = Esquemas["Area"];
export type Habilidade = Esquemas["Habilidade"];
export type PlanoResumo = Esquemas["PlanoResumo"];
export type Plano = Esquemas["Plano"];
export type Objetivo = Esquemas["Objetivo"];
export type ObjetivoEntrada = Esquemas["ObjetivoEntrada"];
export type ItemPlano = Esquemas["ItemPlano"];
export type ItemPlanoEntrada = Esquemas["ItemPlanoEntrada"];
export type TipoItemPlano = ItemPlanoEntrada["tipo"];
export type Medida = Esquemas["Medida"];
export type Sessao = Esquemas["Sessao"];
export type Observacao = Esquemas["Observacao"];
export type Evolucao = Esquemas["Evolucao"];
export type RelatorioResumo = Esquemas["RelatorioResumo"];
export type Relatorio = Esquemas["Relatorio"];
export type ConteudoRelatorio = Esquemas["ConteudoRelatorio"];
export type SecaoRelatorio = ConteudoRelatorio["secoes"][number];
export type AtividadeCasa = Esquemas["AtividadeCasa"];
export type Comunicado = Esquemas["Comunicado"];
export type ComunicadoEntrada = Esquemas["ComunicadoEntrada"];
export type TipoMedida = ObjetivoEntrada["tipo_medida"];
export type Horizonte = ObjetivoEntrada["horizonte"];
export type StatusObjetivo = Objetivo["status"];

export type Metodo = "get" | "post" | "put" | "patch" | "delete";

/** Caminhos do contrato que aceitam o método `M`. */
export type CaminhoCom<M extends Metodo> = {
  [C in keyof paths]: paths[C][M] extends { responses: unknown } ? C : never;
}[keyof paths];

export type Operacao<C extends keyof paths, M extends Metodo> = NonNullable<paths[C][M]>;

type ParametrosCaminho<Op> = Op extends { parameters: { path: infer P } } ? P : never;
type ParametrosConsulta<Op> = Op extends { parameters: { query?: infer Q } }
  ? NonNullable<Q>
  : never;
type CorpoDe<Op> = Op extends { requestBody: { content: { "application/json": infer B } } }
  ? B
  : Op extends { requestBody?: infer R }
    ? [NonNullable<R>] extends [never]
      ? never
      : NonNullable<R> extends { content: { "application/json": infer B } }
        ? B | undefined
        : never
    : never;

/** Corpo das respostas de sucesso (2xx); `undefined` para respostas sem corpo (204). */
export type RespostaDe<Op> = Op extends { responses: infer R }
  ? {
      [K in keyof R]: K extends 200 | 201 | 202 | 204
        ? R[K] extends { content: { "application/json": infer J } }
          ? J
          : undefined
        : never;
    }[keyof R]
  : never;

/** Opções da chamada, exigindo só o que a operação pede (caminho, consulta, corpo). */
export type OpcoesChamada<Op> = ([ParametrosCaminho<Op>] extends [never]
  ? { caminho?: never }
  : { caminho: ParametrosCaminho<Op> }) &
  ([ParametrosConsulta<Op>] extends [never]
    ? { consulta?: never }
    : { consulta?: ParametrosConsulta<Op> }) &
  ([CorpoDe<Op>] extends [never] ? { corpo?: never } : { corpo: CorpoDe<Op> }) & {
    signal?: AbortSignal;
    /** ETag lido antes da edição, enviado em `If-Match` (a API responde 412 se o recurso mudou). */
    versao?: string;
    /** Cabeçalhos extras da operação (ex.: `Idempotency-Key` em `POST /sessoes`). */
    cabecalhos?: Record<string, string>;
  };

/** Opções viram argumento opcional quando nada é obrigatório. */
export type ArgsChamada<Op> =
  Record<string, never> extends OpcoesChamada<Op>
    ? [opcoes?: OpcoesChamada<Op>]
    : [opcoes: OpcoesChamada<Op>];
