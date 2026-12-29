# 6. Banco de dados

Este documento explica o modelo de dados do MVP. O DDL completo está em [`banco/schema.sql`](banco/schema.sql), referência do desenho que a migração inicial do Alembic aplica literalmente (desde a etapa 2, as migrações em `backend/migrations` são a fonte da verdade; seção 6.13), e o teste de isolamento entre clínicas em [`banco/teste_rls.sql`](banco/teste_rls.sql). As decisões de arquitetura que levam a este modelo estão em [`05_arquitetura.md`](05_arquitetura.md); as de segurança e LGPD, em [`09_seguranca_lgpd.md`](09_seguranca_lgpd.md).

## 6.1 Resumo

| Item | Valor |
|---|---|
| Banco | PostgreSQL 16, um banco, um schema (`neurothay`) |
| Tabelas | 47: 46 do MVP (com `comunicado_criancas`, da migração 0003) + `ia_sugestoes` (fase 2, criada desde já e sem uso no MVP) |
| Tabelas de clínica (com `clinica_id` obrigatório e RLS de isolamento) | 40 |
| Tabelas globais | 7: `clinicas`, `usuarios`, `credenciais_usuario`, `operadores_plataforma`, `sessoes_autenticacao`, `tokens_redefinicao_senha`, `auditoria` |
| Políticas de RLS | 61, e todas as 47 tabelas com RLS ativada **e forçada** |
| Chaves estrangeiras | 132, quase todas compostas com `clinica_id` |
| Restrições CHECK | 166 |
| Índices | 165, incluindo chaves primárias e únicas |
| Extensões obrigatórias | nenhuma (`gen_random_uuid()` é nativo desde o PostgreSQL 13). `btree_gist` é opcional e, se existir, ativa as restrições de conflito de agenda |
| Verificação | `schema.sql` executado no PostgreSQL 16.2 real; teste de RLS com 14 verificações aprovadas (saída na seção 6.14); na etapa 2, o mesmo teste no banco criado pelas migrações e um teste pytest por tabela (seção 6.13) |

## 6.2 Decisões de modelagem

| Decisão | Escolha | Por quê, em uma frase |
|---|---|---|
| Multi-tenant | Um banco, tabelas compartilhadas, `clinica_id` em toda tabela de clínica, Row-Level Security | O isolamento fica garantido pelo próprio banco, não só pelo código; comparação completa em `05_arquitetura.md` |
| Chave primária | `uuid` (`gen_random_uuid()`; a aplicação pode enviar UUIDv7) | Não revela volume nem sequência, pode ser gerado no cliente (útil para idempotência) e não colide entre clínicas |
| Referências entre tabelas | FK **composta** `(clinica_id, x_id)` apontando para `UNIQUE (clinica_id, id)` | Mesmo com um bug na API, uma linha da clínica A não consegue apontar para um registro da clínica B (verificado no teste 6) |
| Coerência entre filhos | FKs compostas incluindo `crianca_id` (ex.: medida da sessão → objetivo) | O banco garante que a medida registrada numa sessão é de um objetivo **da mesma criança** |
| Listas de valores | `text` + `CHECK (... IN (...))` em vez de `ENUM` | Incluir um valor vira uma migração simples; `ALTER TYPE ... ADD VALUE` tem restrições dentro de transações |
| Datas e horas | `timestamptz` para instantes, `date` para datas de calendário | Agenda e auditoria precisam de instantes absolutos; o fuso da clínica fica em `clinicas.fuso_horario` |
| Dados semiestruturados | `jsonb` só onde o conteúdo é lido inteiro e não é filtrado (configurações, rótulos de escala, detalhes de auditoria) | Ver seção 6.5 |
| Texto clínico livre | Cifrado pela aplicação (`bytea`, sufixo `_cifrado`) | Ver seção 6.10 |
| Exclusão | Sem `DELETE` físico em dado clínico; status, `invalidada_em` ou `arquivada_em` | Prontuário tem retenção mínima de 20 anos (seção 6.11) |
| Histórico | Gatilho genérico grava cada alteração campo a campo; plano terapêutico tem versões explícitas | Ver seção 6.8 |

### Colunas presentes em quase todas as tabelas

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | `uuid` | Chave primária, `DEFAULT gen_random_uuid()` |
| `clinica_id` | `uuid` | `NOT NULL DEFAULT app_clinica_id()`, FK para `clinicas`. O padrão preenche a clínica da transação; a política de RLS confere |
| `criado_em` | `timestamptz` | `DEFAULT now()` |
| `atualizado_em` | `timestamptz` | Atualizada pelo gatilho `definir_atualizado_em` |

Essas colunas não se repetem no dicionário da seção 6.7.

## 6.3 Como o isolamento funciona

```mermaid
sequenceDiagram
    participant API as API (papel neurothay_app)
    participant PG as PostgreSQL
    API->>PG: BEGIN
    API->>PG: SELECT set_config('app.clinica_id', clínica do token, true)
    API->>PG: SELECT set_config('app.usuario_id', usuário, true)
    API->>PG: SELECT * FROM criancas WHERE id = $1
    Note over PG: política: clinica_id = app_clinica_id()<br>linha de outra clínica = invisível
    PG-->>API: 0 ou 1 linha
    API->>PG: COMMIT (as variáveis somem junto com a transação)
```

- `set_config(nome, valor, true)` é o equivalente parametrizável de `SET LOCAL`: vale só até o fim da transação. Isso torna o esquema seguro com pool de conexões (inclusive PgBouncer em modo *transaction*), porque nenhuma conexão "lembra" a clínica do pedido anterior.
- Sem a variável, `app_clinica_id()` devolve `NULL`, e `clinica_id = NULL` nunca é verdadeiro: a consulta devolve zero linhas. O sistema **falha fechado** (teste 12).
- `FORCE ROW LEVEL SECURITY` faz a regra valer até para o dono das tabelas. Só um superusuário ou um papel com `BYPASSRLS` passaria por cima, e nenhum papel da aplicação tem esses atributos (teste 1).
- A RLS cuida do limite entre clínicas. A regra "profissional só vê crianças da sua equipe" fica na API (seções 5.6 e 5.8 de `05_arquitetura.md`), porque depende do perfil e muda com o produto; ela é coberta pelos testes da matriz de permissões de `07_api.md`.

### Papéis do banco

| Papel | Usado por | Pode | Não pode |
|---|---|---|---|
| `neurothay_owner` | Migrações (Alembic) | Criar e alterar objetos | Ler dados de clínica (RLS forçada e nenhuma política para ele) |
| `neurothay_app` | API e worker, sempre com uma clínica na transação | Ler e gravar as 40 tabelas de clínica da própria clínica; `DELETE` só em itens de lista editáveis | Ver outra clínica; ler `credenciais_usuario`; apagar dado clínico; alterar auditoria |
| `neurothay_auth` | Módulo de identidade (login, refresh, convites, senha) | Ler e gravar identidade; ler os vínculos **do usuário já autenticado** (`app.usuario_id`); localizar convite pelo hash do token | Ler qualquer dado de criança |
| `neurothay_plataforma` | Painel do operador NeuroThay | Criar e suspender clínicas; convidar o primeiro gestor; gravar a própria auditoria | Ler qualquer tabela clínica (teste 14) |

Cada serviço conecta com um usuário de login próprio, membro de um desses papéis. Correções de dados que precisem atravessar clínicas usam um papel de manutenção com `BYPASSRLS`, sem login permanente, ativado só durante a janela de manutenção e com registro em auditoria (ver `09_seguranca_lgpd.md`).

## 6.4 Diagramas entidade-relacionamento

Os diagramas estão divididos por domínio. `clinicas` e `clinica_id` foram omitidos dos diagramas 2 a 6 para facilitar a leitura: toda tabela ali pertence a uma clínica.

### 6.4.1 Identidade e acesso

```mermaid
erDiagram
    clinicas ||--o{ vinculos : "tem"
    usuarios ||--o{ vinculos : "tem"
    usuarios ||--|| credenciais_usuario : "autentica com"
    usuarios ||--o{ sessoes_autenticacao : "abre"
    usuarios ||--o{ tokens_redefinicao_senha : "pede"
    usuarios ||--o| operadores_plataforma : "pode ser"
    clinicas ||--o{ convites : "emite"
    usuarios ||--o{ profissionais : "é"
    usuarios ||--o{ responsaveis : "é"

    clinicas {
        uuid id PK
        text nome
        text cnpj UK
        text status
        text fuso_horario
    }
    usuarios {
        uuid id PK
        text email UK
        text nome
        text status
    }
    credenciais_usuario {
        uuid usuario_id PK
        text senha_hash
        bytea totp_segredo_cifrado
        timestamptz totp_ativado_em
    }
    vinculos {
        uuid id PK
        uuid clinica_id FK
        uuid usuario_id FK
        text perfil
        text status
    }
    convites {
        uuid id PK
        text email
        text perfil
        bytea token_hash UK
        timestamptz expira_em
    }
    sessoes_autenticacao {
        uuid id PK
        uuid familia_id
        bytea token_hash UK
        timestamptz expira_em
        timestamptz revogado_em
    }
```

### 6.4.2 Pessoas e consentimento

```mermaid
erDiagram
    criancas ||--o{ crianca_responsavel : "tem"
    responsaveis ||--o{ crianca_responsavel : "cuida de"
    crianca_responsavel ||--o{ consentimentos : "concede"
    termos_consentimento ||--o{ consentimentos : "versão aceita"
    documentos |o--o{ consentimentos : "evidência"
    criancas ||--o{ equipe_crianca : "atendida por"
    profissionais ||--o{ equipe_crianca : "integra"
    criancas ||--o{ solicitacoes_titular : "objeto de"

    criancas {
        uuid id PK
        text nome
        date data_nascimento
        bytea cpf_cifrado
        bytea cpf_indice
        text status
        timestamptz arquivada_em
    }
    responsaveis {
        uuid id PK
        uuid usuario_id FK
        text nome
        bytea cpf_cifrado
    }
    crianca_responsavel {
        uuid id PK
        text parentesco
        boolean representante_legal
        boolean pode_acessar_portal
        date fim
    }
    consentimentos {
        uuid id PK
        text finalidade
        text meio
        timestamptz concedido_em
        timestamptz revogado_em
    }
    termos_consentimento {
        uuid id PK
        text finalidade
        text versao
        bytea texto_sha256
    }
    profissionais {
        uuid id PK
        text profissao
        text conselho_sigla
        text conselho_numero
    }
    equipe_crianca {
        uuid id PK
        date inicio
        date fim
    }
```

### 6.4.3 Perfil clínico

```mermaid
erDiagram
    criancas ||--o| perfil_crianca : "tem"
    criancas ||--o{ diagnosticos : "tem"
    criancas ||--o{ sensibilidades_sensoriais : "tem"
    criancas ||--o{ interesses : "tem"
    criancas ||--o{ necessidades_adaptacao : "tem"
    profissionais |o--o{ diagnosticos : "registra"
    crianca_responsavel |o--o{ diagnosticos : "informa"
    documentos |o--o{ diagnosticos : "laudo"

    perfil_crianca {
        uuid id PK
        smallint nivel_suporte
        text nivel_suporte_fonte
        text comunicacao_tipo
        text_array recursos_comunicacao
        bytea historico_desenvolvimento_cifrado
    }
    diagnosticos {
        uuid id PK
        text descricao
        text cid_versao
        text cid_codigo
        text fonte
        text status
    }
    sensibilidades_sensoriais {
        uuid id PK
        text sistema
        text tipo_resposta
        text descricao
        boolean destaque
    }
    interesses {
        uuid id PK
        text descricao
    }
    necessidades_adaptacao {
        uuid id PK
        text descricao
        text contexto
    }
```

### 6.4.4 Plano terapêutico

```mermaid
erDiagram
    criancas ||--o{ planos_terapeuticos : "tem versões"
    planos_terapeuticos |o--o| planos_terapeuticos : "versão anterior"
    planos_terapeuticos ||--o{ objetivos : "contém"
    planos_terapeuticos ||--o{ estrategias : "contém"
    planos_terapeuticos ||--o{ plano_adaptacoes : "contém"
    planos_terapeuticos ||--o{ plano_frequencias : "prevê"
    objetivos |o--o{ estrategias : "detalha"
    objetivos ||--o{ objetivo_habilidades : "trabalha"
    habilidades ||--o{ objetivo_habilidades : "aparece em"
    areas ||--o{ habilidades : "agrupa"
    areas ||--o{ objetivos : "classifica"
    objetivos |o--o{ objetivos : "objetivo_base"

    planos_terapeuticos {
        uuid id PK
        int versao
        text status
        date vigente_desde
        date data_proxima_revisao
        uuid revisado_por_profissional_id FK
    }
    objetivos {
        uuid id PK
        uuid objetivo_base_id FK
        text horizonte
        text descricao
        text criterio_alcance
        text tipo_medida
        numeric meta_valor
        text status
        boolean visivel_responsaveis
    }
    habilidades {
        uuid id PK
        text nome
        boolean ativa
    }
    plano_frequencias {
        uuid id PK
        text profissao
        numeric sessoes_por_semana
        smallint duracao_minutos
    }
```

### 6.4.5 Agenda, sessões e evolução

```mermaid
erDiagram
    salas |o--o{ agendamentos : "recebe"
    profissionais ||--o{ disponibilidades : "atende em"
    series_agendamento |o--o{ agendamentos : "gera"
    criancas ||--o{ agendamentos : "tem"
    profissionais ||--o{ agendamentos : "atende"
    agendamentos ||--o| sessoes : "registro clínico"
    sessoes ||--o{ sessao_objetivos : "mede"
    objetivos ||--o{ sessao_objetivos : "medido em"
    criancas ||--o{ observacoes_profissionais : "sobre"

    series_agendamento {
        uuid id PK
        smallint_array dias_semana
        time hora_inicio
        smallint intervalo_semanas
        date gerada_ate
    }
    agendamentos {
        uuid id PK
        timestamptz inicio
        timestamptz fim
        text status
        boolean falta_justificada
        text justificativa
    }
    sessoes {
        uuid id PK
        uuid agendamento_id UK
        timestamptz realizada_em
        text_array atividades
        bytea observacoes_cifrado
        text status
    }
    sessao_objetivos {
        uuid id PK
        numeric valor
        int acertos
        int tentativas
    }
    observacoes_profissionais {
        uuid id PK
        date data_referencia
        bytea texto_cifrado
        timestamptz invalidada_em
    }
```

### 6.4.6 Família, relatórios, documentos, auditoria e IA

```mermaid
erDiagram
    crianca_responsavel ||--o{ observacoes_responsaveis : "registra"
    criancas ||--o{ atividades_casa : "recebe"
    objetivos |o--o{ atividades_casa : "apoia"
    comunicados ||--o{ comunicado_destinatarios : "enviado a"
    responsaveis ||--o{ comunicado_destinatarios : "recebe"
    criancas ||--o{ relatorios : "tem"
    documentos |o--o| relatorios : "PDF"
    criancas ||--o{ documentos : "anexos"
    criancas ||--o{ ia_sugestoes : "fase 2"

    relatorios {
        uuid id PK
        date periodo_inicio
        date periodo_fim
        date comparacao_inicio
        bytea conteudo_cifrado
        text status
    }
    documentos {
        uuid id PK
        text categoria
        text chave_objeto UK
        text mime_tipo
        bigint tamanho_bytes
        bytea sha256
    }
    auditoria {
        bigint id PK
        timestamptz ocorrido_em
        uuid clinica_id
        uuid usuario_id
        text acao
        uuid crianca_id
        text resultado
    }
    historico_alteracoes {
        bigint id PK
        text tabela
        uuid registro_id
        text operacao
        jsonb alteracoes
    }
    ia_sugestoes {
        uuid id PK
        text tipo
        text status
        bytea conteudo_sugerido_cifrado
        uuid decidido_por_profissional_id
    }
```

## 6.5 Perfil clínico: estruturado ou JSONB?

A regra usada: **estruturado** quando o dado aparece em filtro, gráfico, indicador ou no topo do perfil; **documento** (JSON validado pela API) quando é lido inteiro, varia de clínica para clínica e nunca é consultado por partes.

| Item do requisito | Onde fica | Formato | Justificativa |
|---|---|---|---|
| Diagnósticos (com fonte e CID opcional) | `diagnosticos` | Estruturado, uma linha por diagnóstico | Precisa de fonte (`informado_por_responsavel` ou `registrado_por_profissional`), autor, laudo anexo e status próprios. CID separado em versão e código para não misturar CID-10 e CID-11 |
| Nível de suporte (opcional) | `perfil_crianca.nivel_suporte` | `smallint` 1 a 3 + fonte | Valor único, opcional, com a mesma regra de fonte do diagnóstico |
| Comunicação verbal ou não verbal | `perfil_crianca.comunicacao_*` | Tipo estruturado + descrição livre + lista de recursos (`text[]`) | O tipo aparece no topo do perfil; os recursos (CAA, gestos) são uma lista curta |
| Sensibilidades sensoriais | `sensibilidades_sensoriais` | Estruturado: sistema, tipo de resposta, descrição, o que ajuda, destaque | O resumo fixo no topo do perfil (`08_mapa_navegacao.md`) precisa filtrar por `destaque` e agrupar por sistema |
| Preferências e interesses | `interesses` | Estruturado simples | Lista editável; cada item tem histórico próprio |
| Necessidades de adaptação | `necessidades_adaptacao` | Estruturado simples | Idem. Adaptações ligadas a uma versão do plano ficam em `plano_adaptacoes` |
| Histórico de desenvolvimento | `perfil_crianca.historico_desenvolvimento_cifrado` | Documento JSON cifrado | É uma anamnese: varia por clínica, é lida inteira, não entra em filtro nem gráfico e é um dos textos mais sensíveis. O formato (gestação e nascimento, marcos com idade em meses, histórico escolar, atendimentos anteriores) é validado pelo schema Pydantic `HistoricoDesenvolvimento` (ver `api/openapi.yaml`) |
| Histórico de atendimentos | `agendamentos` + `sessoes` | Derivado | Não é um campo: é a lista de atendimentos já registrados |

Outros usos de `jsonb`: `clinicas.configuracoes`, `objetivos.escala_rotulos`, `auditoria.detalhes`, `chaves_idempotencia.corpo_resposta`, `historico_alteracoes.alteracoes` e `ia_sugestoes.referencias_entrada`. Todos são lidos inteiros e têm `CHECK (jsonb_typeof(...) = 'object')`.

## 6.6 Plano terapêutico versionado

```mermaid
stateDiagram-v2
    [*] --> rascunho: profissional cria (vazio ou cópia do vigente)
    rascunho --> vigente: publicar (revisado_por, vigente_desde, próxima revisão)
    vigente --> substituido: nova versão publicada
    vigente --> encerrado: alta ou fim do acompanhamento
    substituido --> [*]
    encerrado --> [*]
```

- Revisar o plano é criar um rascunho (copiando o vigente), editar e publicar. Ao publicar, a versão anterior passa a `substituido` com `vigente_ate` preenchido, e o rascunho vira `vigente`. Índices únicos parciais garantem **no máximo um vigente e um rascunho** por criança.
- O gatilho `impedir_alteracao_plano_fechado` congela versões `substituido` e `encerrado`. No plano vigente, os objetivos só podem mudar o que é acompanhamento (`status`, `alcancado_em`, `visivel_responsaveis`, `ordem`); o conteúdo (descrição, critério, medida, estratégias, adaptações, frequências) só muda em rascunho. Assim, o que estava combinado em cada período fica preservado.
- **`objetivo_base_id`** liga as versões de um mesmo objetivo. Na primeira versão ele aponta para o próprio objetivo (gatilho `definir_objetivo_base`); na cópia, aponta para o original. O gráfico de evolução agrupa as medidas por `objetivo_base_id`, então a linha do tempo não "quebra" quando o plano é revisado.
- **Medida:** o objetivo define `tipo_medida` (`escala` com mínimo, máximo e rótulos; `percentual`; `frequencia`) e `meta_valor`. O gatilho `validar_medida_sessao` recusa um valor fora do tipo (por exemplo, 9 numa escala de 0 a 4).
- **Habilidades:** catálogo por clínica (`habilidades`, agrupadas em `areas`) ligado aos objetivos por `objetivo_habilidades`. A evolução por habilidade é a média normalizada (0 a 100) das medidas dos objetivos ligados a ela.

## 6.7 Dicionário de dados

### 6.7.1 Visão geral de todas as tabelas

| Tabela | Domínio | Para que serve | Quem lê (perfil) | Retenção |
|---|---|---|---|---|
| `clinicas` | Plataforma | Cada cliente (tenant) | Todos da clínica; operador | Contrato + 5 anos |
| `usuarios` | Identidade | Identidade global (uma pessoa, várias clínicas) | Próprio usuário; colegas da mesma clínica | Enquanto houver vínculo; depois anonimização |
| `credenciais_usuario` | Identidade | Hash Argon2id, segredo TOTP cifrado, códigos de recuperação | Só o módulo de identidade | Enquanto a conta existir |
| `operadores_plataforma` | Identidade | Quem é operador NeuroThay | Identidade e plataforma | Enquanto ativo |
| `sessoes_autenticacao` | Identidade | Refresh tokens com rotação e detecção de reuso | Só identidade | 90 dias após expirar |
| `tokens_redefinicao_senha` | Identidade | Links de redefinição de senha (hash) | Só identidade | 30 dias |
| `vinculos` | Acesso | Usuário × clínica × perfil | Gestor; identidade (do próprio usuário) | Prontuário (prova de quem tinha acesso) |
| `convites` | Acesso | Convite por e-mail com token de uso único | Gestor, Recepção | 1 ano |
| `profissionais` | Pessoas | Profissão e registro no conselho | Equipe da clínica | Prontuário (autoria dos registros) |
| `criancas` | Pessoas | Dados administrativos | Gestor, Recepção, Profissional da equipe | Prontuário |
| `responsaveis` | Pessoas | Dados dos responsáveis | Gestor, Recepção, Profissional da equipe | Prontuário |
| `crianca_responsavel` | Pessoas | Parentesco, representante legal, acesso ao portal | Gestor, Recepção, Profissional da equipe | Prontuário |
| `documentos` | Arquivos | Metadados de arquivos no armazenamento de objetos | Conforme categoria (matriz da seção 7.11 de `07_api.md`) | Conforme categoria |
| `termos_consentimento` | LGPD | Texto e hash de cada versão do termo | Todos da clínica; responsáveis | Permanente enquanto houver consentimento ligado |
| `consentimentos` | LGPD | Quem consentiu, com que termo, quando, revogação | Gestor, Recepção, Profissional da equipe, o responsável | Prontuário |
| `perfil_crianca` | Clínico | Nível de suporte, comunicação, histórico de desenvolvimento | Profissional da equipe | Prontuário |
| `diagnosticos` | Clínico | Diagnósticos com fonte e CID opcional | Profissional da equipe | Prontuário |
| `sensibilidades_sensoriais`, `interesses`, `necessidades_adaptacao` | Clínico | Itens do perfil | Profissional da equipe | Prontuário |
| `equipe_crianca` | Acesso clínico | Profissional × criança com período; libera o acesso clínico | Gestor, Profissional | Prontuário |
| `areas`, `habilidades` | Catálogo | Áreas de desenvolvimento e habilidades da clínica | Gestor, Profissional | Enquanto a clínica existir |
| `planos_terapeuticos` | Clínico | Versões do plano | Profissional da equipe | Prontuário |
| `objetivos`, `objetivo_habilidades`, `estrategias`, `plano_adaptacoes`, `plano_frequencias` | Clínico | Conteúdo de cada versão do plano | Profissional da equipe | Prontuário |
| `salas`, `disponibilidades` | Agenda | Recursos e horários | Equipe da clínica | Enquanto a clínica existir |
| `series_agendamento` | Agenda | Regra de recorrência semanal | Gestor, Recepção, Profissional | Prontuário (frequência prevista) |
| `agendamentos` | Agenda | Cada ocorrência, com presença, falta e justificativa | Gestor, Recepção, Profissional; responsável (sem justificativa interna) | Prontuário (frequência é registro obrigatório em CFFa 777/2025, art. 14, h) |
| `sessoes` | Clínico | Registro clínico do atendimento | Profissional da equipe | Prontuário |
| `sessao_objetivos` | Clínico | Medida de cada objetivo trabalhado | Profissional da equipe; responsável (só objetivos liberados) | Prontuário |
| `observacoes_profissionais` | Clínico | Observações sobre a criança | Profissional da equipe | Prontuário |
| `observacoes_responsaveis` | Família | Observações registradas pelos pais | Profissional da equipe; o próprio responsável | Prontuário |
| `atividades_casa` | Família | Atividades para continuidade em casa | Profissional da equipe; responsáveis (publicadas) | Prontuário |
| `comunicados`, `comunicado_criancas`, `comunicado_destinatarios` | Família | Comunicados, crianças escolhidas e confirmação de leitura | Equipe; destinatários | 5 anos |
| `relatorios` | Clínico | Relatórios por período, liberação aos pais | Profissional da equipe; responsáveis (liberados) | Prontuário |
| `solicitacoes_titular` | LGPD | Pedidos de acesso, correção, portabilidade etc. | Gestor; o responsável | 5 anos após a conclusão |
| `chaves_idempotencia` | Técnica | Respostas de POST repetidos | API | 24 horas |
| `auditoria` | Segurança | Quem fez ou leu o quê | Gestor (da clínica); operador (só eventos da plataforma) | Prontuário para eventos clínicos; 5 anos para os demais |
| `historico_alteracoes` | Segurança | Diferença campo a campo de cada alteração | Gestor e Profissional, pela regra do recurso | Igual ao registro alterado |
| `ia_sugestoes` | Clínico (fase 2) | Sugestão da IA e decisão do profissional | Profissional da equipe | Prontuário |

### 6.7.2 Tabelas centrais, coluna a coluna

**`criancas`** (parte administrativa; Recepção vê)

| Coluna | Tipo | Regra |
|---|---|---|
| `nome` | `text` | 2 a 200 caracteres |
| `nome_preferido` | `text` | Como a criança gosta de ser chamada; aparece no topo do perfil |
| `data_nascimento` | `date` | Obrigatória |
| `sexo` | `text` | `feminino`, `masculino`, `intersexo`, `nao_informado` (padrão) |
| `cpf_cifrado` / `cpf_indice` | `bytea` | AES-256-GCM e HMAC-SHA256 (32 bytes); os dois juntos ou nenhum; `UNIQUE (clinica_id, cpf_indice)` |
| `status` | `text` | `ativa` ou `inativa` |
| `data_inicio_atendimento`, `data_encerramento`, `motivo_encerramento` | `date`, `date`, `text` | Encerramento só com status `inativa` e data ≥ início |
| `arquivada_em` | `timestamptz` | Sai das listas; o prontuário continua retido |

**`crianca_responsavel`**

| Coluna | Tipo | Regra |
|---|---|---|
| `crianca_id`, `responsavel_id` | `uuid` | FKs compostas com `clinica_id`; par único |
| `parentesco` | `text` | `mae`, `pai`, `avo`, `irmao`, `tio`, `tutor_legal`, `guardiao`, `outro` (exige `parentesco_descricao`) |
| `representante_legal` | `boolean` | Só representante legal pode consentir (regra na API) |
| `pode_acessar_portal` | `boolean` | Controla o acesso ao portal |
| `inicio`, `fim` | `date` | Vínculo encerrado perde acesso ao portal |

**`consentimentos`**

| Coluna | Tipo | Regra |
|---|---|---|
| `crianca_id`, `responsavel_id` | `uuid` | FK composta para `crianca_responsavel`: só quem está vinculado à criança consente |
| `termo_id`, `finalidade` | `uuid`, `text` | FK composta para `termos_consentimento (clinica_id, id, finalidade)`; finalidades: `atendimento_e_prontuario`, `portal_responsaveis`, `ia_apoio_profissional` (fase 2) |
| `meio` | `text` | `assinatura_digitalizada` (exige `evidencia_documento_id`) ou `aceite_eletronico` (guarda `ip`) |
| `concedido_em`, `registrado_por_usuario_id` | | Quando e quem registrou |
| `revogado_em`, `revogado_por_responsavel_id`, `motivo_revogacao` | | Revogação nunca apaga o registro; índice único parcial: um consentimento ativo por criança, responsável e finalidade |

**`perfil_crianca`** (1:1 com a criança; só equipe)

| Coluna | Tipo | Regra |
|---|---|---|
| `nivel_suporte` | `smallint` | 1 a 3, opcional; exige `nivel_suporte_fonte` |
| `nivel_suporte_fonte`, `nivel_suporte_profissional_id` | `text`, `uuid` | Profissional obrigatório quando a fonte é `registrado_por_profissional` |
| `comunicacao_tipo` | `text` | `verbal` ou `nao_verbal` |
| `comunicacao_descricao`, `recursos_comunicacao` | `text`, `text[]` | Detalhes e recursos usados |
| `historico_desenvolvimento_cifrado` | `bytea` | Documento JSON cifrado |

**`diagnosticos`**

| Coluna | Tipo | Regra |
|---|---|---|
| `descricao` | `text` | 2 a 500 caracteres |
| `cid_versao`, `cid_codigo` | `text` | Juntos ou nenhum; `CID-10` ou `CID-11`; formato `^[0-9A-Z]{3,4}(\.[0-9A-Z]{1,4})?$` (ex.: F84.0, 6A02.0) |
| `fonte` | `text` | `informado_por_responsavel` ou `registrado_por_profissional` |
| `informado_por_responsavel_id` / `registrado_por_profissional_id` | `uuid` | Profissional obrigatório e exclusivo quando registrado por profissional |
| `laudo_documento_id` | `uuid` | Laudo anexado, opcional |
| `status` | `text` | `ativo` ou `inativo` (nunca apagado) |

**`equipe_crianca`**

| Coluna | Tipo | Regra |
|---|---|---|
| `crianca_id`, `profissional_id` | `uuid` | Único entre os vínculos abertos (`fim IS NULL`) |
| `funcao` | `text` | Livre, opcional |
| `inicio`, `fim` | `date` | Acesso clínico vale de `inicio` até `fim` |

**`planos_terapeuticos`**

| Coluna | Tipo | Regra |
|---|---|---|
| `versao` | `integer` | > 0, única por criança |
| `status` | `text` | `rascunho`, `vigente`, `substituido`, `encerrado` |
| `plano_anterior_id` | `uuid` | Versão anterior da **mesma criança** (FK composta) |
| `vigente_desde`, `vigente_ate` | `date` | `vigente_ate` obrigatório só em `substituido` e `encerrado` |
| `data_proxima_revisao` | `date` | Obrigatória fora do rascunho e posterior a `vigente_desde`; alimenta "planos com revisão vencida" |
| `revisado_por_profissional_id`, `revisado_em` | | Obrigatórios fora do rascunho |

**`objetivos`**

| Coluna | Tipo | Regra |
|---|---|---|
| `plano_id`, `crianca_id` | `uuid` | FK composta para o plano da mesma criança |
| `objetivo_base_id` | `uuid` | Liga as versões; ver 6.6 |
| `area_id` | `uuid` | Área do catálogo da clínica |
| `horizonte` | `text` | `curto`, `medio`, `longo` (metas de curto, médio e longo prazo) |
| `descricao`, `criterio_alcance` | `text` | Obrigatórios; o critério é definido pelo profissional |
| `tipo_medida` | `text` | `escala`, `percentual`, `frequencia` |
| `escala_min`, `escala_max`, `escala_rotulos` | `smallint`, `smallint`, `jsonb` | Obrigatórios e coerentes só para `escala` |
| `meta_valor` | `numeric(7,2)` | Dentro da escala; 0 a 100 no percentual |
| `status` | `text` | `em_andamento`, `alcancado` (exige `alcancado_em`), `suspenso`, `reavaliar` |
| `visivel_responsaveis` | `boolean` | O profissional decide se o gráfico aparece no portal |

**`agendamentos`**

| Coluna | Tipo | Regra |
|---|---|---|
| `crianca_id`, `profissional_id`, `sala_id`, `serie_id` | `uuid` | FKs compostas; `serie_id` nulo em agendamento avulso |
| `inicio`, `fim` | `timestamptz` | `fim > inicio`, até 8 horas |
| `status` | `text` | `agendado`, `realizado`, `falta`, `cancelado` |
| `falta_justificada` | `boolean` | Obrigatório se e somente se `status = 'falta'` |
| `justificativa` | `text` | Obrigatória no cancelamento e na falta justificada |
| `status_alterado_em`, `status_alterado_por_usuario_id` | | Quem registrou presença ou falta |

Índice único `(clinica_id, serie_id, inicio)` torna a geração de ocorrências idempotente.

**`sessoes`**

| Coluna | Tipo | Regra |
|---|---|---|
| `agendamento_id` | `uuid` | Único: uma sessão por agendamento (idempotência natural); FK composta garante a mesma criança |
| `profissional_id` | `uuid` | Quem atendeu (pode diferir do agendado em caso de substituição) |
| `realizada_em` | `timestamptz` | Cópia do início do agendamento, para os gráficos |
| `atividades` | `text[]` | Atividades realizadas |
| `observacoes_cifrado` | `bytea` | Texto clínico livre cifrado |
| `status` | `text` | `rascunho`, `finalizada` (exige `finalizada_em`), `invalidada` (exige motivo) |

**`sessao_objetivos`**

| Coluna | Tipo | Regra |
|---|---|---|
| `sessao_id`, `objetivo_id`, `crianca_id` | `uuid` | FKs compostas: sessão e objetivo da **mesma** criança; par sessão-objetivo único |
| `valor` | `numeric(7,2)` | Validado pelo gatilho conforme o tipo de medida |
| `acertos`, `tentativas` | `integer` | Só em percentual; juntos; `0 ≤ acertos ≤ tentativas` |

**`relatorios`**

| Coluna | Tipo | Regra |
|---|---|---|
| `periodo_inicio`, `periodo_fim` | `date` | Período do relatório |
| `comparacao_inicio`, `comparacao_fim` | `date` | Período de comparação, juntos ou nenhum |
| `conteudo_cifrado` | `bytea` | Documento JSON cifrado: as seções escritas pelo profissional e, ao finalizar, os dados do período (formato de `obterEvolucao`), congelados juntos |
| `status` | `text` | `rascunho` → `finalizado` → `liberado_responsaveis` (exige PDF e quem liberou) |
| `documento_id` | `uuid` | PDF gerado pelo worker |

**`auditoria`** (somente inclusão)

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | `bigint` identity | Exceção ao UUID: ordem natural e volume alto |
| `ocorrido_em` | `timestamptz` | Índice BRIN para varreduras por período |
| `clinica_id`, `usuario_id`, `perfil`, `operador_plataforma` | | Quem e em qual clínica; sem FK, para sobreviver à anonimização |
| `acao` | `text` | `dominio.recurso.verbo`, ex.: `sessao.ler` |
| `recurso_tipo`, `recurso_id`, `crianca_id` | | O quê; `crianca_id` responde "quem acessou os dados desta criança?" |
| `resultado` | `text` | `sucesso`, `negado`, `erro` (tentativas negadas também ficam registradas) |
| `ip`, `user_agent`, `request_id`, `detalhes` | | De onde; `request_id` cruza com logs e histórico |

**`historico_alteracoes`** (somente inclusão)

| Coluna | Tipo | Regra |
|---|---|---|
| `tabela`, `registro_id`, `operacao` | | Registro alterado e `INSERT`, `UPDATE` ou `DELETE` |
| `alteracoes` | `jsonb` | `{ "campo": { "antes": ..., "depois": ... } }`, só campos que mudaram |
| `alterado_por_usuario_id`, `request_id` | `uuid` | Lidos das variáveis da transação |

**`ia_sugestoes`** (fase 2)

| Coluna | Tipo | Regra |
|---|---|---|
| `tipo` | `text` | `resumo_evolucao`, `tendencia`, `rascunho_relatorio`, `objetivo_reavaliar`, `consolidacao_multidisciplinar` |
| `referencias_entrada` | `jsonb` | IDs dos registros usados (não o conteúdo) |
| `provedor`, `modelo`, `versao_prompt` | `text` | Rastreabilidade do que gerou a sugestão |
| `conteudo_sugerido_cifrado` | `bytea` | Texto da IA |
| `status` | `text` | `pendente` → `aceita`, `editada` (exige conteúdo final) ou `descartada` (exige motivo) |
| `decidido_por_profissional_id`, `decidido_em` | | Obrigatórios fora de `pendente` |
| `destino_tipo`, `destino_id` | | Onde o conteúdo aceito foi usado (ex.: relatório) |

## 6.8 Histórico de alterações

O requisito pede "histórico de alterações". Três alternativas foram comparadas:

| Alternativa | Como funciona | Vantagens | Desvantagens |
|---|---|---|---|
| Linhas versionadas em toda tabela (tabelas temporais) | Cada alteração cria uma nova linha com `valido_de`/`valido_ate` | Consulta "como estava em tal data" direta | Toda consulta precisa filtrar a versão atual; FKs ficam complexas; o PostgreSQL não tem tabelas temporais nativas |
| Eventos na aplicação (event sourcing) | A API grava eventos e reconstrói o estado | Histórico rico de intenção | Complexidade alta para um MVP; depende de nenhum caminho de código esquecer de gravar |
| **Gatilho genérico com diferença campo a campo** (escolhida) | `AFTER INSERT/UPDATE/DELETE` grava em `historico_alteracoes` só os campos que mudaram | Não depende da disciplina da API: qualquer `UPDATE`, até um script de correção, fica registrado. Uma tabela, um gatilho, consulta simples por registro | Guarda o "o quê", não o "porquê" (o motivo fica na auditoria e nos campos `motivo_*`); volume maior em tabelas muito alteradas |

**Combinação adotada:** gatilho em 28 tabelas de cadastro, clínicas e de agenda, mais versionamento explícito **só no plano terapêutico**, porque lá a versão é um conceito do domínio (o profissional "revisa o plano" e quer ver a versão anterior), e não só um detalhe técnico.

O gatilho roda com os privilégios de quem alterou (`SECURITY INVOKER`), então a linha de histórico também passa pela RLS e herda a clínica da transação. Campos cifrados aparecem no histórico como texto cifrado: o histórico não vaza o que a tabela protege.

## 6.9 Agenda: recorrência e conflitos

**Recorrência.** Alternativas: guardar uma regra RRULE (RFC 5545) e calcular as ocorrências na leitura, ou guardar a regra e **materializar** as ocorrências em `agendamentos`. Escolha: materializar, com recorrência semanal (`dias_semana`, `intervalo_semanas`), porque:

- cada ocorrência tem vida própria (presença, falta, justificativa, sessão, remarcação), e isso precisa de uma linha;
- indicadores (faltas, ocupação) viram `COUNT` simples;
- "toda terça e quinta às 14h" cobre a rotina das clínicas; RRULE completo seria complexidade sem uso no MVP.

A série gera as ocorrências até `gerada_ate` (padrão: 12 semanas) e um job diário do worker estende o horizonte. O índice único `(clinica_id, serie_id, inicio)` deixa esse job seguro para rodar mais de uma vez. Encerrar a série cancela as ocorrências futuras ainda `agendado`.

**Conflitos.** Dois agendamentos ativos do mesmo profissional ou da mesma sala não podem se sobrepor.

- Com a extensão `btree_gist` (disponível no Amazon RDS e na imagem `postgres:16`), o `schema.sql` cria restrições `EXCLUDE USING gist (clinica_id WITH =, profissional_id WITH =, tstzrange(inicio, fim) WITH &&)`. O banco recusa o conflito mesmo com duas requisições simultâneas.
- Sem a extensão, a API verifica na mesma transação, depois de `pg_advisory_xact_lock` por profissional e por sala.

A sintaxe das restrições foi conferida no PostgreSQL 16.2 com uma variante só de intervalo; o binário usado na verificação não traz `btree_gist`, então a versão completa roda no ambiente de desenvolvimento com Docker (ver seção 6.14).

**Implementação (etapa 5).** `backend/src/neurothay/modulos/agenda/servico.py`. O bloqueio é `pg_advisory_xact_lock` com chave de 64 bits derivada de `agenda:profissional:<id>` e `agenda:sala:<id>` (BLAKE2b), tomado em ordem crescente (sem deadlock entre pedidos que dividem profissional ou sala), antes da consulta de sobreposição `inicio < fim_novo AND fim > inicio_novo` com `status IN ('agendado', 'realizado')`; vale para criar, remarcar, gerar série e estender série. O bloqueio consultivo foi preferido a `SELECT ... FOR UPDATE` na linha do profissional ou da sala porque cobre agendamento sem sala e não disputa a linha com edições do cadastro. Com `btree_gist`, a violação da restrição `EXCLUDE` também vira 409 `conflito_agenda`. A série é semanal com semanas contadas a partir do domingo da semana de `data_inicio`; as ocorrências usam a hora de parede no fuso da clínica (Python `zoneinfo`, pacote `tzdata`), então não dependem da base de fusos do PostgreSQL. Ocorrências em conflito não são criadas e voltam na resposta (`conflitos`). O job diário do worker (`agenda.estender_series`, fila `agenda`, 3h30 de São Paulo) lista as clínicas ativas pelo papel da plataforma e, em uma transação por clínica com o papel da API, avança `gerada_ate` até hoje + 12 semanas. Nenhuma migração nova nesta etapa: o esquema da `0001` já tinha tabelas, CHECKs e índices da agenda.

**Implementação (etapa 6).** `backend/src/neurothay/modulos/plano/servico.py` e `modulos/sessoes/`. Sem migração nova: o esquema da etapa 2 já tinha as regras. O gatilho do plano fechado (`RAISE` com `check_violation` e sem restrição nomeada) vira 409 `plano_nao_editavel`; `validar_medida_sessao` é a segunda barreira das medidas (a API valida antes, campo a campo). O modelo de `objetivos.escala_rotulos` usa `JSONB(none_as_null=True)`, para que "sem rótulos" seja `NULL` do SQL, como pede o `CHECK` da medida. As observações da sessão e dos profissionais são cifradas com AAD `sessoes.observacoes_cifrado:<id>` e `observacoes_profissionais.texto_cifrado:<id>`.

## 6.10 Criptografia em nível de campo

O banco inteiro já fica cifrado em repouso (volume e backups com AES-256 via KMS no serviço gerenciado) e o tráfego usa TLS. A pergunta é: **algum campo precisa de uma segunda camada**, cifrado pela aplicação antes de chegar ao banco?

| Opção | Protege contra | Custo |
|---|---|---|
| Só criptografia em repouso | Roubo do disco ou do snapshot | Nenhum; não protege contra quem consegue fazer `SELECT` (credencial vazada, dump, acesso indevido de operador) |
| `pgcrypto` no banco | Parte do acima | A chave precisa ir para o banco na consulta, e aparece em logs de consulta e em `pg_stat_statements`; não resolve o problema principal |
| **Cifra na aplicação com envelope (escolhida)** | Dump, backup ou réplica lidos por alguém sem acesso ao KMS; operador da plataforma com acesso ao banco | O banco não consegue buscar nem ordenar pelo conteúdo; código de cifra e rotação de chaves |

**Como funciona.** Cada clínica tem uma chave de dados (DEK) de 256 bits. A DEK é guardada cifrada por uma chave mestra no AWS KMS (envelope encryption) e fica em cache na memória da API por poucos minutos. Cada campo é cifrado com AES-256-GCM, com nonce aleatório por valor e a identificação da tabela, da coluna e do registro como dado autenticado (AAD), para que um valor cifrado não possa ser copiado para outra linha. O valor guardado leva um prefixo com a versão da chave, o que permite rotação gradual.

**Quais campos.** A regra: cifrar o que é **texto clínico livre ou identificador forte** e não entra em filtro nem gráfico; deixar em claro o que é estruturado e alimenta indicadores.

| Campo | Cifrado? | Motivo |
|---|---|---|
| CPF de criança e responsável | Sim, com índice cego (`cpf_indice` = HMAC-SHA256 com chave separada) | Identificador forte; a busca exata por CPF continua possível pelo índice, e a duplicidade é barrada por `UNIQUE (clinica_id, cpf_indice)` |
| Segredo TOTP | Sim | Com ele, qualquer um gera códigos de 2FA |
| Observações da sessão, observações dos profissionais e dos responsáveis, histórico de desenvolvimento, conteúdo de relatórios, texto das sugestões da IA | Sim | É o conteúdo mais sensível e não é buscado nem agregado no MVP |
| Nome da criança | Não | Usado em busca e ordenação em todas as telas; protegido por RLS, permissões e criptografia em repouso |
| Diagnóstico (descrição e CID), nível de suporte, objetivos, medidas, sensibilidades | Não | Estruturados, usados em telas, filtros e gráficos. Cifrar quebraria o painel de evolução. Protegidos por RLS, regra de equipe, auditoria de leitura e criptografia em repouso |

**Implementação (etapa 4).** `backend/src/neurothay/nucleo/cifra.py`. A DEK de cada clínica é derivada por HKDF-SHA256 da chave mestra (`NEUROTHAY_CHAVE_CAMPOS`, 32 bytes, do Secrets Manager; obrigatória fora de local/teste, que usam uma chave fixa de desenvolvimento) e do `clinica_id`, então nenhuma DEK é guardada no banco; trocar a derivação local pelo envelope no KMS (DEK cifrada guardada por clínica) muda só esse módulo. Valor gravado: `versão (1 byte) || nonce (12) || texto cifrado + tag`, com AAD `tabela.coluna:id`. O índice cego do CPF usa outra chave derivada por clínica (HMAC-SHA256, 32 bytes); a API valida os dígitos verificadores e devolve só `cpf_final` (`***.***.***-45`). Colunas cifradas nesta etapa: `criancas.cpf_cifrado`, `responsaveis.cpf_cifrado` e `perfil_crianca.historico_desenvolvimento_cifrado` (JSON da anamnese).

**Consequências aceitas.** Não há busca textual dentro das observações no MVP (não é requisito). Se for pedida, a alternativa é um índice de busca separado e também cifrado, decisão para depois. Na fase 2, a IA recebe o texto já decifrado pela API, pseudonimizado (seção 8 de `09_seguranca_lgpd.md`).

## 6.11 Retenção, eliminação e anonimização

> **Requer revisão jurídica.** Os prazos abaixo são a proposta técnica a ser validada por advogado e pelas clínicas piloto.

O prontuário pertence à clínica (controladora) e tem retenção mínima definida em lei e nas resoluções dos conselhos. Como a clínica é multidisciplinar e atende crianças, a proposta é usar **o maior prazo aplicável a todo o prontuário: 20 anos a partir do último registro**:

| Norma | O que diz |
|---|---|
| Lei nº 13.787/2018, art. 6º | Prontuários podem ser eliminados depois de no mínimo 20 anos a partir do último registro (o § 5º estende a regra aos prontuários em qualquer forma de armazenamento) |
| Resolução CFFa nº 777/2025, art. 8º, b | Prontuário eletrônico de fonoaudiologia: guarda permanente, podendo ser eliminado 20 anos após o último registro |
| Resolução CFP nº 001/2009, art. 4º, § 1º, e Resolução CFP nº 06/2019, art. 15 | Mínimo de 5 anos para o registro documental e os documentos psicológicos, ampliável. O Manual orientativo do CFP (2025) remete aos 20 anos da Lei 13.787/2018 para prontuário em serviço de saúde e recomenda não usar os 5 anos para crianças |
| Resoluções COFFITO nº 414/2012 e nº 415/2012, art. 6º, I | Fisioterapia e terapia ocupacional: mínimo de 5 anos a contar do último registro |
| LGPD, art. 16, I | Permite conservar dados após o fim do tratamento para cumprir obrigação legal ou regulatória |

| Categoria | Prazo proposto | Ao fim do prazo |
|---|---|---|
| Prontuário (perfil clínico, plano, sessões, observações, relatórios, consentimentos, documentos clínicos, `equipe_crianca`, agenda da criança, histórico e auditoria clínica) | 20 anos após o último registro da criança | Revisão pela clínica; eliminação definitiva ou anonimização |
| Cadastro administrativo da criança e dos responsáveis | Acompanha o prontuário | Idem |
| Contas de usuário sem nenhum vínculo ativo | 5 anos após o fim do último vínculo | Anonimização de `usuarios` (nome e e-mail substituídos); a autoria nos registros clínicos fica preservada por `profissionais` |
| Auditoria não clínica (login, configurações) | 5 anos | Eliminação |
| Sessões de autenticação, tokens, chaves de idempotência | 24 horas a 90 dias | Eliminação por job |
| Dados da clínica após o fim do contrato | Exportação completa entregue à clínica; 90 dias de carência | Eliminação no NeuroThay (a guarda do prontuário passa a ser da clínica) |
| Backups | 35 dias (PITR) + mensais por 12 meses | Expiram sozinhos; dados eliminados somem dos backups no fim desse ciclo |

**Como se elimina.** Um job anual lista as crianças cujo último registro passou do prazo e cria uma tarefa para o gestor confirmar. Confirmada, a eliminação roda em uma transação com o papel de manutenção, apaga os objetos no armazenamento e registra na auditoria só a contagem e os IDs (sem conteúdo). Pedido de eliminação feito pelo responsável **antes** do prazo é respondido com base no art. 16, I da LGPD: o prontuário é retido, e os dados tratados só com base em consentimento (por exemplo, uso de IA, na fase 2) são eliminados.

**Exclusão lógica só onde a retenção exige:** `criancas.arquivada_em`, `documentos.removido_em`, `sessoes`/`observacoes_profissionais` (`invalidada_em` + motivo), `observacoes_responsaveis.removida_em`, `diagnosticos.status = 'inativo'`. Itens de lista editáveis (interesses, sensibilidades, estratégias de rascunho) são apagados fisicamente, e a linha apagada fica no histórico.

## 6.12 Índices e desempenho

- **Todo índice de tabela de clínica começa por `clinica_id`.** A política de RLS adiciona `clinica_id = app_clinica_id()` a toda consulta; com `clinica_id` à esquerda, o índice atende o filtro da política e o da tela ao mesmo tempo. `app_clinica_id()` é `STABLE`, então o planejador a calcula uma vez por consulta.
- Índices parciais para o que as telas pedem: crianças ativas não arquivadas, equipe ativa (`fim IS NULL`), planos vigentes por data de revisão, sessões finalizadas por criança e data, documentos disponíveis.
- `auditoria` e `historico_alteracoes` usam BRIN em `ocorrido_em`/`alterado_em` (índice minúsculo para tabelas que só crescem em ordem de tempo).
- **Volume estimado por clínica piloto** (100 crianças, 15 profissionais): ~1.600 agendamentos/mês, ~1.300 sessões/mês, ~4.000 medidas/mês, ~60.000 eventos de auditoria/mês. Em um ano, menos de 1 milhão de linhas por tabela por clínica: confortável para uma instância pequena. O primeiro gargalo esperado é a `auditoria`; o caminho é particionar por mês (`PARTITION BY RANGE (ocorrido_em)`), sem mudar a API.

## 6.13 Migrações e testes

- **As migrações Alembic são a fonte da verdade** (desde a etapa 2). Ficam em `backend/migrations/versions/`; cada mudança no esquema é uma migração nova, revisada no PR. O `schema.sql` continua como **referência do desenho** e descreve exatamente o banco da migração `0001`: ela executa trechos literais dele, guardados em `backend/migrations/sql/0001/` (papéis, extensão, schema, funções, tabelas, gatilhos, RLS, privilégios e restrições de agenda). O `schema.sql` não é editado depois disso; quem quiser o esquema atual roda as migrações.
- **Modelos SQLAlchemy** (`Mapped[...]`) espelham o banco em `src/neurothay/modulos/<modulo>/modelos.py`, um arquivo por módulo da seção 5.4 de `05_arquitetura.md`, com a `Base` e os tipos comuns (`UuidPk`, `ClinicaId`, `Agora`) em `nucleo/modelos.py` (onde também fica `chaves_idempotencia`). A convenção de nomes reproduz os nomes que o PostgreSQL dá às restrições (`<tabela>_pkey`, `<tabela>_<colunas>_key`, `<tabela>_<colunas>_fkey`); CHECKs têm nome explícito. `alembic check` compara modelos e banco migrado (tabelas, colunas, tipos, nulidade, chaves, únicas e índices) e falha a CI se divergirem. As restrições de exclusão de agenda (`btree_gist`) existem só no banco.
- **Como criar uma migração:** altere os modelos; rode `uv run alembic revision --rev-id 0002 -m "descricao curta"` (numeração sequencial) ou `--autogenerate` para um rascunho; complete com o que o Alembic não gera (políticas, gatilhos, privilégios: `op.execute` ou arquivos em `migrations/sql/<revisão>/`); confira com `uv run alembic upgrade head`, `uv run alembic check` e `uv run alembic downgrade -1`. Tabela nova com `clinica_id` precisa de RLS ativada e forçada, política para `neurothay_app` e `GRANT`; a consulta abaixo e o teste pytest parametrizado acusam o esquecimento.
- Migrações em produção seguem o padrão *expandir e contrair*: adicionar coluna anulável, preencher, depois tornar obrigatória, para não travar tabelas grandes.
- **Papéis e logins.** Os quatro papéis de grupo (`neurothay_owner`, `neurothay_app`, `neurothay_auth`, `neurothay_plataforma`) são objetos do cluster, não do banco. A migração `0001` cria cada um **só se ainda não existir**, o que basta em desenvolvimento e na CI (migração com superusuário). Em homologação e produção, a infraestrutura cria os papéis e os logins antes (um login por papel, como na seção 6.3); a migração apenas os encontra e roda com um login membro de `neurothay_owner` com `CREATE` no banco. O `downgrade` apaga o schema `neurothay` inteiro e mantém papéis e a extensão `btree_gist`, que são compartilhados. O `alembic_version` fica no schema `public`, para sobreviver ao `downgrade base`. No Docker Compose, `infra/postgres/01-papeis-e-logins.sh` faz o papel da infraestrutura: na criação do volume, cria os papéis e os três logins da aplicação: `neurothay_api` (membro só de `neurothay_app`), `neurothay_api_auth` (só de `neurothay_auth`) e `neurothay_api_plataforma` (só de `neurothay_plataforma`).
- **Conexões (etapa 3).** A aplicação usa **um login por papel**, cada um numa engine própria (`nucleo/banco.py`): `NEUROTHAY_BANCO_URL` (`neurothay_app`: todo dado de clínica, sempre com `app.clinica_id`), `NEUROTHAY_BANCO_URL_AUTH` (`neurothay_auth`: login, 2FA, refresh, senha, localizar convite pelo hash) e `NEUROTHAY_BANCO_URL_PLATAFORMA` (`neurothay_plataforma`: criar e suspender clínicas e convidar o primeiro gestor). Por que não um login só com os três papéis: as políticas de RLS se somam para quem é membro de vários papéis, e a política `identidade_auth` de `usuarios` é `USING (true)`; o login da API passaria a ler todos os usuários. Trocar de papel com `SET ROLE` a partir de um login privilegiado foi descartado (etapa 2): um `RESET ROLE` injetado sairia da RLS. O login dono fica só com o Alembic (`NEUROTHAY_BANCO_URL_MIGRACOES`). Cada transação passa por `sessao_clinica` (papel da API) ou `sessao_global` (identidade e plataforma), que definem com `set_config(..., true)` o `app.clinica_id`, o `app.usuario_id`, o `app.request_id` e o `search_path` (`neurothay, procrastinate`, porque funções e gatilhos do esquema e as funções da fila usam nomes sem schema); tudo some no fim da transação. Nenhum `GRANT` novo foi preciso para os fluxos da etapa 3: o aceite de convite cria o usuário e a credencial com `neurothay_auth` e, numa transação da clínica do convite com `neurothay_app`, trava o convite pendente, cria o vínculo, liga o cadastro de profissional ou responsável e marca o aceite (a coluna `aceito_em` também é atualizável pelo papel da API).
- **Migração `0002` (fila do worker).** Cria o schema `procrastinate` (dono `neurothay_owner`) com o `schema.sql` do Procrastinate 3.12.0 copiado e congelado em `backend/migrations/sql/0002/`, e os privilégios: `neurothay_app` lê e grava a fila (a API enfileira e o worker, que conecta com o mesmo papel, busca e conclui tarefas); `neurothay_auth` e `neurothay_plataforma` só incluem tarefas (`SELECT, INSERT` em `procrastinate_jobs`/`procrastinate_events` e `EXECUTE` nas funções). A fila fica fora do schema `neurothay`, então `alembic check` e a consulta abaixo não a enxergam; ela guarda só identificadores (`convite_id`, `clinica_id`, `token_id`). Atualizar o Procrastinate exige uma migração nova com os arquivos de `procrastinate/sql/migrations/` da versão nova; `procrastinate schema --apply` não é usado.
- **Dados fictícios** (`uv run python -m neurothay.seeds`, ou `docker compose --profile seeds run --rm seeds`): duas clínicas ("Clínica Exemplo Alfa" e "Clínica Exemplo Beta") com profissionais de várias profissões, responsáveis, crianças com os nomes do protótipo (Lucas F., Mariana F., ...), consentimento, equipe, plano em duas versões com objetivos e estratégias, agenda (realizado, falta e agendado), sessões com medidas, atividades para casa, comunicados e um relatório liberado (com o PDF gerado de verdade quando os seeds rodam com armazenamento) e um rascunho. Nada real: e-mails no domínio reservado `.example`, sem CPF, colunas `*_cifrado` cifradas de verdade com a chave de campos (seção 6.10; sem `NEUROTHAY_CHAVE_CAMPOS`, a de desenvolvimento); rodar a carga de novo num banco antigo troca o marcador legível das versões anteriores pelo texto cifrado. Cada criança tem responsável representante legal, consentimento `atendimento_e_prontuario` registrado com termo digitalizado fictício (documento sem arquivo) e perfil clínico; Lucas F. tem o perfil completo do protótipo. Cada clínica publica os termos `atendimento_e_prontuario` e `portal_responsaveis` (versão 1.0). Clínicas e usuários entram pelos papéis `neurothay_plataforma` e `neurothay_auth`; todo o resto entra pela engine da API, sob RLS. A carga é determinística e idempotente (rodar de novo não muda nada) e recusa `NEUROTHAY_AMBIENTE=producao`. Desde a etapa 3, os usuários fictícios (gestão, recepção, profissionais, responsáveis e uma operadora da plataforma) entram no sistema com uma senha de desenvolvimento e TOTP determinístico: lista e instruções em [`12_ambiente_local.md`](12_ambiente_local.md).
- **Testes automáticos** (pytest com PostgreSQL real, `NEUROTHAY_BANCO_URL` com permissão para criar bancos e papéis): upgrade em banco vazio, `alembic check`, `downgrade -1`, `downgrade base` e upgrade de novo; as contagens da seção 6.1; a consulta abaixo; e, para **cada uma das 40 tabelas com `clinica_id`** (lista tirada dos modelos, então tabela nova entra sozinha), com os seeds carregados e um login comum membro de `neurothay_app`: cada clínica vê só as próprias linhas, não altera nem apaga linha da outra (0 linhas, ou "permission denied" onde não há `GRANT`), não insere linha com o `clinica_id` da outra e, sem contexto, não vê nada. As tabelas globais têm a visibilidade da seção 6.3 conferida à parte. Na CI, o job "Migrações" roda o ciclo do Alembic e a consulta num banco com `btree_gist` e executa o `teste_rls.sql` no banco **migrado**, o que prova que a migração produz o banco documentado (`infra/scripts/verificar-migracoes.sh`).

```sql
-- Consulta usada pela CI: deve devolver zero linhas
SELECT c.relname
  FROM pg_class c
 WHERE c.relnamespace = 'neurothay'::regnamespace AND c.relkind = 'r'
   AND (NOT c.relrowsecurity OR NOT c.relforcerowsecurity
        OR (EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attname = 'clinica_id' AND a.attnotnull)
            AND NOT EXISTS (SELECT 1 FROM pg_policies p
                             WHERE p.schemaname = 'neurothay' AND p.tablename = c.relname
                               AND 'neurothay_app' = ANY (p.roles))));
```

## 6.14 Verificação executada

**Ambiente:** PostgreSQL 16.2 (x86_64, Windows; binários do pacote Python `pgserver` 0.1.4), banco vazio, `initdb` padrão. O Docker não estava disponível na máquina; o binário usado não traz as extensões contrib, o que exercitou o caminho "sem `btree_gist`" do script.

**1. Criação do esquema:** `psql -v ON_ERROR_STOP=1 -d neurothay -f docs/banco/schema.sql` terminou com `COMMIT` e o aviso esperado:

```text
NOTICE:  btree_gist ausente: conflito de agenda verificado na aplicação
COMMIT
```

Conferência no catálogo: 47 tabelas, 47 com RLS ativada e forçada, 61 políticas, 165 índices, 132 FKs, 166 CHECKs, 75 gatilhos.

**2. Teste de isolamento:** `psql -X -v ON_ERROR_STOP=1 -d neurothay -f docs/banco/teste_rls.sql` (papéis de login comuns, sem superusuário e sem `BYPASSRLS`):

```text
NOTICE:  OK 1: papel atual = teste_api, sem SUPERUSER e sem BYPASSRLS
NOTICE:  OK 2: clínica A lista 1 criança (Criança Exemplo Alfa)
NOTICE:  OK 3: SELECT por id da clínica B retorna 0 linhas
NOTICE:  OK 4: UPDATE na criança da clínica B alterou 0 linhas
NOTICE:  OK 5: INSERT com clinica_id da clínica B recusado (new row violates row-level security policy for table "criancas")
NOTICE:  OK 6: referência cruzada entre clínicas recusada pela FK composta
NOTICE:  OK 7: row_security=off recusado (query would be affected by row-level security policy for table "criancas")
NOTICE:  OK 8: credenciais_usuario inacessível para a API (permission denied for table credenciais_usuario)
NOTICE:  OK 9: DELETE em criancas recusado (permission denied for table criancas)
NOTICE:  OK 10: auditoria grava só na própria clínica e é somente inclusão
NOTICE:  OK 11: 2 registro(s) de histórico visíveis, todos da clínica A
NOTICE:  OK 12: sem app.clinica_id, 0 crianças e 0 clínicas visíveis
NOTICE:  OK 13: clínica B vê 1 clínica e só a própria criança (Lucas F. (fictício))
NOTICE:  OK 14: operador da plataforma sem acesso a criancas (permission denied for table criancas)
--- Contraprova como superusuário (não usado pela aplicação) ---
       clinica        | criancas
----------------------+----------
 Clínica Exemplo Alfa |        1
 Clínica Exemplo Beta |        1
--- Todas as verificações passaram; desfazendo os dados de teste ---
```

**3. Regras de domínio** (roteiro descartável, mesmo banco, papel `neurothay_app`): `objetivo_base_id` preenchido na primeira versão; objetivo de plano vigente recusa mudança de descrição e aceita mudança de status; estratégia nova em plano vigente recusada; plano substituído imutável; cancelamento sem justificativa recusado; medida 9 numa escala 0 a 4 recusada; segunda sessão para o mesmo agendamento recusada; histórico da sessão finalizada registrou só `status`, `finalizada_em` e `observacoes_cifrado`; segundo consentimento ativo para a mesma finalidade recusado. Um erro encontrado nessa etapa foi corrigido: as regras "justificativa obrigatória" usavam `length(btrim(x)) > 0`, que passa quando `x` é nulo (o `CHECK` aceita `NULL`); passaram a usar `coalesce(..., 0) > 0`.

**4. Migrações (etapa 2)**, no mesmo PostgreSQL 16.2 sem `btree_gist`: `alembic upgrade head` num banco vazio; `alembic check` sem divergência; `downgrade -1`, `upgrade head`, `downgrade base` e `upgrade head` de novo. O `pg_dump --schema-only -n neurothay` do banco migrado é idêntico ao de um banco criado com o `schema.sql`, e o `teste_rls.sql` no banco migrado passa nas 14 verificações. Os seeds gravam linhas nas 39 tabelas de clínica das duas clínicas, e a segunda execução não muda nenhuma contagem. O caminho com `btree_gist` (restrições de conflito de agenda) roda no job "Migrações" da CI, na imagem `postgres:16`.

## 6.15 Pontos para decisão

| # | Ponto | Proposta |
|---|---|---|
| 1 | **Dados pessoais da criança.** O requisito diz "dados pessoais" sem lista. A Resolução CFFa nº 777/2025, art. 12, pede na abertura do prontuário nome civil e social, CPF, nascimento, sexo, filiação, responsável legal, nacionalidade, naturalidade, endereço e telefone | Validar com as clínicas piloto e com o advogado quais campos entram (endereço, naturalidade, nome social) antes da etapa 4; hoje o modelo tem o mínimo |
| 2 | **Assinatura eletrônica dos registros clínicos.** A Resolução CFFa nº 777/2025, art. 6º, exige assinatura eletrônica avançada ou qualificada para validade do prontuário eletrônico (Lei nº 14.063/2020) | Avaliar com advogado se login com 2FA + hash do conteúdo gravado ao finalizar a sessão atende como assinatura avançada, ou se é preciso integrar certificado ICP-Brasil. Pode exigir as colunas `hash_conteudo` e `assinado_em` em `sessoes` e `relatorios` |
| 3 | **Regra de equipe também na RLS.** Hoje a RLS isola clínicas e a regra de equipe fica na API | Manter assim no MVP; reavaliar após o piloto se a auditoria mostrar risco (a política ficaria `clinica_id = ... AND crianca_id IN (equipe do usuário)`) |
| 4 | **Evolução no portal.** O MVP pede "evolução resumida" liberada pelo profissional; o modelo usa `objetivos.visivel_responsaveis` por objetivo | Confirmar com as clínicas se a liberação por objetivo é o nível certo |
| 5 | **Prazo único de 20 anos** para todo o prontuário multidisciplinar | Confirmar com advogado (seção 6.11) |
| 6 | **Parentesco** como lista fechada | Confirmar a lista com as clínicas |
| 7 | **Agendamento de grupo** (uma sessão com várias crianças) não está no requisito; o modelo é uma criança por agendamento | Fora do MVP, salvo pedido explícito |
