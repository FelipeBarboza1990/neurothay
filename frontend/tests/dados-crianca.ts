import type {
  Consentimento,
  Crianca,
  CriancaResponsavel,
  MembroEquipe,
  PerfilClinico,
  Termo,
} from "@/lib/api/tipos";

/** Dados fictícios do perfil da criança (como os seeds de demonstração). */
export const ID_CRIANCA = "c0000000-0000-4000-8000-000000000001";

export const CRIANCA: Crianca = {
  id: ID_CRIANCA,
  nome: "Lucas Ferreira",
  nome_preferido: "Lucas F.",
  data_nascimento: "2019-08-14",
  idade_anos: 7,
  sexo: "masculino",
  cpf_final: "***.***.***-45",
  status: "ativa",
  data_inicio_atendimento: "2024-08-01",
  data_encerramento: null,
  arquivada: false,
};

export const MAE: CriancaResponsavel = {
  id: "cr-mae",
  responsavel: {
    id: "r-mae",
    nome: "Mariana Ferreira",
    email: "mariana@familia.example",
    telefone: "11912345678",
    cpf_final: null,
    tem_acesso_portal: false,
  },
  parentesco: "mae",
  parentesco_descricao: null,
  representante_legal: true,
  pode_acessar_portal: true,
  inicio: "2024-08-01",
  fim: null,
};

export const PAI: CriancaResponsavel = {
  id: "cr-pai",
  responsavel: {
    id: "r-pai",
    nome: "Paulo Ferreira",
    email: null,
    telefone: null,
    cpf_final: null,
    tem_acesso_portal: false,
  },
  parentesco: "pai",
  parentesco_descricao: null,
  representante_legal: false,
  pode_acessar_portal: false,
  inicio: "2024-08-01",
  fim: null,
};

export const CONSENTIMENTO: Consentimento = {
  id: "cons-1",
  crianca_id: ID_CRIANCA,
  responsavel_id: "r-mae",
  termo: { id: "t1", finalidade: "atendimento_e_prontuario", versao: "1" },
  meio: "assinatura_digitalizada",
  concedido_em: "2026-01-12T13:00:00Z",
  revogado_em: null,
  motivo_revogacao: null,
};

export const TERMO: Termo = {
  id: "t1",
  finalidade: "atendimento_e_prontuario",
  versao: "1",
  texto: "Autorizo a clínica a realizar o atendimento e manter o prontuário da criança.",
  texto_sha256: "a".repeat(64),
  publicado_em: "2026-01-01T12:00:00Z",
  substituido_em: null,
};

export const MEMBRO: MembroEquipe = {
  id: "eq-1",
  profissional: {
    id: "a0000000-0000-4000-8000-00000000a0a0",
    nome: "Ana Souza",
    email: "ana@clinica.example",
    profissao: "fonoaudiologia",
    status: "ativo",
    conta_ativa: true,
  },
  funcao: "Fonoaudióloga de referência",
  inicio: "2024-08-01",
  fim: null,
};

export const PERFIL_CLINICO: PerfilClinico = {
  crianca: CRIANCA,
  nivel_suporte: 2,
  nivel_suporte_fonte: "informado_por_responsavel",
  comunicacao_tipo: "verbal",
  comunicacao_descricao: "Fala frases curtas, de 2 a 3 palavras.",
  recursos_comunicacao: ["Cartões com figuras"],
  historico_desenvolvimento: {
    marcos: [{ marco: "Andou", idade_meses: 15 }],
    historico_escolar: "1º ano, com mediadora.",
  },
  diagnosticos: [
    {
      id: "d1",
      descricao: "TEA",
      cid_versao: "CID-11",
      cid_codigo: "6A02",
      fonte: "informado_por_responsavel",
      criado_em: "2026-01-12T13:00:00Z",
      status: "ativo",
    },
  ],
  sensibilidades: [
    {
      id: "s1",
      tipo: "sensibilidade",
      descricao: "sons altos e repentinos",
      sistema: "auditivo",
      tipo_resposta: "hiper_responsivo",
      o_que_ajuda: "fone abafador",
      destaque: true,
    },
    {
      id: "s2",
      tipo: "sensibilidade",
      descricao: "luz forte",
      sistema: "visual",
      tipo_resposta: "hiper_responsivo",
      o_que_ajuda: "sala com luz reduzida",
      destaque: true,
    },
  ],
  interesses: [{ id: "i1", tipo: "interesse", descricao: "Dinossauros" }],
  necessidades_adaptacao: [
    { id: "a1", tipo: "necessidade_adaptacao", descricao: "Rotina visual no início" },
  ],
  atualizado_em: "2026-03-05T12:00:00Z",
};
