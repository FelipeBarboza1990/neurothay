# 7. API REST v1

Este documento explica as convenções da API do NeuroThay. O contrato completo, com todos os endpoints e esquemas, está em [`api/openapi.yaml`](api/openapi.yaml) (OpenAPI 3.1). A arquitetura que a sustenta está em [`05_arquitetura.md`](05_arquitetura.md).

## 7.1 Resumo

| Item | Valor |
|---|---|
| Estilo | REST sobre HTTPS, JSON (UTF-8) |
| Base | `https://api.<domínio>/v1` (domínio definitivo a decidir) |
| Contrato | `docs/api/openapi.yaml`, OpenAPI 3.1.0 |
| Tamanho do MVP | 104 caminhos, **138 operações** (incluindo as 2 de saúde da etapa 1), 98 esquemas |
| Validação | `uvx openapi-spec-validator docs/api/openapi.yaml` → `openapi.yaml: OK` (executado), mais uma checagem própria: nenhum `operationId` duplicado, toda operação com `x-perfis` e nenhum esquema sem uso |
| Extensões no contrato | `x-perfis` (quem pode chamar), `x-regra-equipe` (exige equipe da criança para o profissional), `x-auditoria` (evento gravado) |

### Operações por grupo

| Grupo (tag) | Operações | Grupo (tag) | Operações |
|---|---|---|---|
| Autenticação | 13 | Sessões | 9 |
| Plataforma | 3 | Evolução | 1 |
| Clínica | 13 | Família | 7 |
| Equipe | 9 | Relatórios | 7 |
| Crianças | 7 | Documentos | 5 |
| Responsáveis e consentimento | 8 | Indicadores | 2 |
| Perfil clínico | 7 | Auditoria | 2 |
| Plano terapêutico | 12 | LGPD | 3 |
| Agenda | 10 | Portal | 18 |

## 7.2 Convenções de URL e de dados

| Regra | Exemplo | Por quê |
|---|---|---|
| Versão no caminho | `/v1/criancas` | Visível em logs e fácil de rotear; ver 7.9 |
| **Clínica vem do token, nunca da URL** | `GET /v1/criancas`, e não `/v1/clinicas/{id}/criancas` | O usuário não consegue trocar de clínica editando a URL; a clínica do token alimenta a RLS (ver 5.6) |
| Substantivos no plural, em português, sem acento | `/v1/agendamentos`, `/v1/series-agendamento` | Consistência com o modelo de dados |
| Hífen no caminho, `snake_case` no JSON | `/v1/atividades-casa`, `data_proxima_revisao` | Convenção comum em REST; o JSON espelha as colunas |
| Aninhamento de um nível, só sob a criança | `/v1/criancas/{id}/planos`; depois `/v1/planos/{id}` | A criança é o centro (regra de `08_mapa_navegacao.md`), mas URLs longas atrapalham; cada recurso também tem endereço próprio |
| Transições de estado como ação `POST` | `POST /v1/planos/{id}/publicar`, `/relatorios/{id}/liberar`, `/sessoes/{id}/invalidar` | Mudar status tem regras e efeitos (congelar a versão anterior, gerar PDF, avisar os pais); um `PATCH status` esconderia isso |
| Portal separado | `/v1/portal/...` | O responsável recebe só os campos liberados, com esquemas próprios (ex.: `AgendamentoPortal` não tem justificativa interna) |
| Identificadores | UUID em texto | Não revelam volume nem sequência |
| Datas | `date` = `AAAA-MM-DD`; instantes = ISO 8601 com fuso (`2027-02-02T14:00:00-03:00`) | Sem ambiguidade de fuso |
| Campos nulos | Presentes com `null` | O cliente gerado não precisa tratar ausência e nulo de formas diferentes |
| Dados sensíveis na resposta | CPF nunca volta inteiro (`cpf_final`); campos cifrados voltam decifrados só para quem tem permissão | Minimização (LGPD art. 6º, III) |

## 7.3 Autenticação

```mermaid
sequenceDiagram
    autonumber
    participant U as Usuário
    participant A as API
    U->>A: POST /v1/auth/login {email, senha}
    alt equipe da clínica com 2FA ativo
        A-->>U: 200 {etapa: segundo_fator, desafio_2fa}
        U->>A: POST /v1/auth/2fa/verificar {desafio_2fa, codigo}
    else primeiro acesso da equipe (2FA ainda não configurado)
        A-->>U: 200 {etapa: configurar_segundo_fator}
        U->>A: POST /v1/auth/2fa/configurar e /2fa/ativar
    end
    A-->>U: 200 {etapa: escolher_contexto, contextos[]} + cookie de refresh
    U->>A: POST /v1/auth/contexto {clinica_id, perfil}
    A-->>U: 200 {access_token (15 min)}
    Note over U,A: chamadas seguintes: Authorization: Bearer + access token
    U->>A: POST /v1/auth/refresh (cookie)
    A-->>U: 200 novo access token + novo cookie (o anterior deixa de valer)
```

- Se o usuário tem um único vínculo, o login já devolve `etapa: concluido` com o token daquele contexto. Com vários, `etapa: escolher_contexto` traz `contextos` e um access token **sem clínica**, que só serve para `GET /me` e `POST /auth/contexto` (rotas de clínica respondem 403 `sem_permissao`).
- Primeiro acesso da equipe: `etapa: configurar_segundo_fator` traz um token de configuração (claim `cfg`) aceito só por `/auth/2fa/configurar` e `/auth/2fa/ativar`; nas demais rotas, 401 `segundo_fator_necessario`. O `ativar` devolve os códigos de recuperação e, em `sessao`, o resultado do login (com o cookie de refresh).
- Cookie de refresh: `nc_refresh`, `HttpOnly; SameSite=Strict; Path=/v1/auth; Max-Age=604800`, com `Secure` fora do ambiente local. É definido quando nenhum fator está pendente (login, `2fa/verificar`, `2fa/ativar` do primeiro acesso, `contexto`, `refresh`, aceite de convite) e apagado no `logout`. O refresh mantém o contexto escolhido.
- O operador da plataforma entra com 2FA e recebe token `perfil=operador`, sem clínica.
- Mensagem de erro idêntica para e-mail inexistente, senha errada e conta bloqueada ou inativa (401 `nao_autenticado`); tempo de resposta equivalente (o hash é calculado mesmo sem usuário).
- Bloqueio progressivo: depois de 5 falhas (senha ou código TOTP), espera crescente por conta (1, 2, 4... até 60 minutos), com a mesma resposta 401; o limite por IP fica na tabela 7.10 (429).
- Detalhes de tokens, cookies e 2FA: `05_arquitetura.md`, seção 5.8.

## 7.4 Paginação

**Por cursor (keyset)**, não por `offset`:

```http
GET /v1/sessoes?crianca_id=7f0c...&limite=25
```

```json
{
  "dados": [ { "id": "...", "realizada_em": "2027-02-02T14:00:00-03:00" } ],
  "paginacao": { "proximo_cursor": "eyJyIjoiMjAyNy0wMi0wMlQxNzowMDowMFoiLCJpIjoiLi4uIn0" }
}
```

- `limite`: padrão 25, máximo 100. `proximo_cursor` é `null` na última página.
- O cursor é opaco (base64url de `{ordem, id}`, assinado com HMAC para não ser adulterado).
- **Por quê:** com `offset`, a página 2 repete ou pula itens quando alguém insere um registro no meio (comum na agenda e nas sessões), e o banco precisa ler e descartar todas as linhas anteriores. O cursor usa o índice e é estável.
- Listas naturalmente pequenas (salas, áreas, equipe da criança, versões do plano) não são paginadas. A agenda é limitada pelo intervalo pedido (até 31 dias).

## 7.5 Filtros e ordenação

- Filtros são parâmetros de consulta com o nome do campo: `?status=ativa&profissional_id=...`.
- Listas de valores: `?status=agendado,realizado`.
- Períodos: `de` e `ate`. Para `date`, os dois extremos entram; para instantes (`date-time`), o intervalo é `[de, ate)`.
- Busca textual só onde faz sentido: `?busca=` em crianças (trecho do nome a partir de 2 caracteres, ou CPF completo, buscado pelo índice cego).
- Ordenação fixa e documentada por recurso (ex.: sessões da mais recente para a mais antiga). Ordenação livre por qualquer campo não entra no MVP: cada ordem nova exige um índice.

## 7.6 Erros (RFC 9457)

Todo erro usa `Content-Type: application/problem+json`:

```json
{
  "type": "https://neurothay.example/problemas/validacao",
  "title": "Dados inválidos",
  "status": 422,
  "detail": "2 campos com problema",
  "instance": "/v1/sessoes",
  "codigo": "validacao",
  "request_id": "3f1c2b8e-8a8d-4b8e-9a51-0c6a2d9e7f10",
  "erros": [
    { "campo": "medidas[0].valor", "mensagem": "Valor 9 fora da escala 0..4 do objetivo" }
  ]
}
```

| Status | `codigo` | Quando |
|---|---|---|
| 400 | `requisicao_invalida` | JSON malformado, cabeçalho obrigatório ausente |
| 401 | `nao_autenticado` | Token ausente, inválido ou expirado |
| 401 | `segundo_fator_necessario` | Rota exige 2FA e o token não tem `otp` em `amr` |
| 403 | `sem_permissao` | O perfil não pode executar a ação |
| 403 | `fora_da_equipe` | Profissional sem vínculo ativo com a criança |
| 403 | `clinica_suspensa` | Clínica suspensa pela plataforma |
| 404 | `nao_encontrado` | Não existe **ou é de outra clínica**: as duas situações são indistinguíveis de propósito |
| 409 | `conflito_agenda` | Profissional ou sala ocupados no horário |
| 409 | `plano_nao_editavel` | Edição de conteúdo em plano vigente ou fechado |
| 409 | `idempotencia_em_andamento` | A mesma `Idempotency-Key` ainda está sendo processada |
| 409 | `conflito` | Outro conflito de estado (sessão já registrada para o agendamento, consentimento já ativo) |
| 412 | `precondicao_falhou` | `If-Match` não confere: alguém alterou o registro depois da leitura |
| 422 | `validacao` | Regra de dados (campo a campo em `erros`) |
| 422 | `idempotencia_divergente` | Mesma `Idempotency-Key` com corpo diferente |
| 429 | `limite_excedido` | Limite de requisições; vem com `Retry-After` |
| 500 | `erro_interno` | Erro inesperado; a resposta traz só o `request_id`, nunca detalhes internos |

`title` e `detail` vêm em português para o usuário; o frontend decide a mensagem pelo `codigo`, que é estável.

**Por que 404 para outra clínica e 403 para fora da equipe:** responder 403 a um ID de outra clínica confirmaria que ele existe. Dentro da própria clínica, o 403 `fora_da_equipe` ajuda a tela a explicar o motivo e alimenta o alarme de tentativas de acesso indevido.

## 7.7 Idempotência

Redes de celular caem no meio do envio. Sem proteção, o profissional que toca "Salvar" duas vezes cria duas sessões. A API usa o cabeçalho `Idempotency-Key` (rascunho IETF *The Idempotency-Key HTTP Header Field*):

| Endpoint | `Idempotency-Key` |
|---|---|
| `POST /v1/sessoes` | **Obrigatória** |
| `POST /v1/criancas/{id}/exportacoes` | **Obrigatória** |
| `POST /v1/agendamentos`, `POST /v1/series-agendamento` | Opcional (recomendada) |

| Situação | Resposta |
|---|---|
| Primeira vez | Processa; guarda em `chaves_idempotencia` o hash SHA-256 do corpo, o status e a resposta, por 24 horas |
| Mesma chave e mesmo corpo, já concluída | Devolve o mesmo status e corpo, com `Idempotent-Replayed: true`; nada é gravado de novo |
| Mesma chave, ainda em processamento | 409 `idempotencia_em_andamento` |
| Mesma chave, corpo diferente | 422 `idempotencia_divergente` |

A chave vale por usuário e clínica (`UNIQUE (clinica_id, usuario_id, chave)`). Além dela, o banco tem uma proteção natural: **uma sessão por agendamento** (`UNIQUE (clinica_id, agendamento_id)`), então nem duas chaves diferentes criam duas sessões para o mesmo atendimento.

**Edição concorrente:** recursos editados por mais de uma pessoa (criança, perfil clínico, plano, sessão, relatório) devolvem `ETag` e aceitam `If-Match`. Se o registro mudou depois da leitura, a resposta é 412, e a tela mostra a versão nova em vez de sobrescrever o trabalho do colega.

**Cadastro da criança (decisões da etapa 4):** `GET` e `PATCH /criancas/{id}` e `GET`/`PUT /criancas/{id}/perfil-clinico` devolvem `ETag`; o perfil ainda não salvo tem `ETag: "0"` e `atualizado_em` nulo. `Crianca` só tem dados administrativos e é a mesma resposta para gestor, recepção e profissional da equipe; o CPF nunca volta (só `cpf_final`). A lista de crianças não mostra as arquivadas, e arquivar exige o atendimento encerrado (`status = inativa`). Registrar consentimento pela clínica exige responsável com vínculo ativo de representante legal e o termo assinado digitalizado (`evidencia_documento_id`, documento `termo_consentimento` disponível da criança), sempre com `meio = assinatura_digitalizada`; revogar exige `responsavel_id` de um representante legal. Termo substituído por versão mais nova não aceita consentimento novo.

**Agenda e equipe (decisões da etapa 5):** instantes (`DataHora`) entram com fuso explícito (sem fuso: 422) e saem no fuso da clínica (`2027-01-05T14:00:00-03:00`); horas de disponibilidade e de séries (`HH:MM`) e datas são do horário local da clínica, e "hoje" é calculado no fuso dela. `GET /agendamentos` devolve os que **começam** em `[de, ate)`, no máximo 31 dias, ordenados por início. Conflito: 409 `conflito_agenda` com a extensão `conflitos` (`agendamento_id`, `inicio`, `fim`, `motivo`: `profissional_ocupado` ou `sala_ocupada`), sem nomes, porque o agendamento conflitante pode ser de criança fora da equipe de quem pediu; só `agendado` e `realizado` ocupam a agenda e intervalos que só se encostam não conflitam. Status só a partir de `agendado` (senão 409 `conflito`); `realizado` e `falta` só depois do início; falta exige `falta_justificada`; cancelamento e falta justificada exigem justificativa; presença não leva justificativa; a auditoria guarda só de/para e `falta_justificada`, nunca o texto. A justificativa volta para todos os perfis que veem o agendamento (ponto 2 da seção 7.15 continua aberto). Profissional: vê a própria agenda e a das crianças da equipe; cria só para si e para criança da equipe (`fora_da_equipe`, ponto 3 da 7.15); remarca, registra status e mexe na disponibilidade só na própria (403 `sem_permissao`). Remarcar com corpo vazio é 422; só `inicio` desloca o `fim` com a mesma duração. Série: começa hoje ou depois, gera 12 semanas (o worker estende o horizonte todo dia, às 3h30) e pula as ocorrências em conflito, listadas na resposta; encerrar cancela as ainda `agendado` a partir da data (nunca as que já começaram). Disponibilidade fora do horário não bloqueia o agendamento (o contrato não tem aviso); a ocupação dos indicadores mostra a diferença. `PATCH /clinica` não altera o CNPJ (só a plataforma; o papel da API nem tem `UPDATE` na coluna) e o responsável recebe só nome, fuso e contato do encarregado. O e-mail do profissional é único na clínica (é o destino do convite). **Idempotência:** a chave é reservada na transação da operação, já com a resposta; uma segunda requisição com a mesma chave espera a primeira terminar (índice único) e repete a resposta, então o 409 `idempotencia_em_andamento` não aparece nesta implementação.

**Plano, sessões e evolução (decisões da etapa 6):** o conteúdo do plano (objetivos, estratégias, adaptações e frequências) só muda em rascunho, e quem decide é o gatilho `impedir_alteracao_plano_fechado`: a API grava e traduz a recusa em 409 `plano_nao_editavel` (a única regra repetida na aplicação é a das habilidades do objetivo, porque `objetivo_habilidades` não tem o gatilho). Toda alteração no plano ou num item "toca" `planos_terapeuticos.atualizado_em`, que é o `ETag` do plano inteiro (`GET`/`PATCH /planos/{id}`). Rascunho novo = maior versão + 1, copiando o vigente por padrão (objetivos com o mesmo `objetivo_base_id`, status e habilidades); publicar exige pelo menos um objetivo, `vigente_desde` até hoje e depois do início do vigente, e quem publica fica como `revisado_por`. `PATCH /objetivos/{id}` é parcial (enviar o mesmo valor não conta como edição); `alcancado` sem data usa hoje e sair de `alcancado` limpa a data. **Sessão:** só para atendimento do próprio profissional, de criança da equipe, já iniciado e `agendado` ou `realizado` (falta e cancelamento ficam no agendamento, sem sessão); um `agendado` vira `realizado` com o evento `agendamento.status` (`origem: sessao`). Sem `Idempotency-Key`: 400. Medidas só de objetivos `em_andamento` ou `reavaliar` do plano vigente, uma por objetivo: escala com nível inteiro dentro da escala, percentual de 0 a 100 (com `acertos`/`tentativas` a API calcula o valor com 2 casas), frequência inteira; erro no campo `medidas[i].…`. Editar, finalizar e invalidar são do autor (403 `sem_permissao` para o colega da equipe); editar sessão finalizada exige `motivo_alteracao`, que vai para a auditoria (o histórico de alterações guarda os valores); `PATCH` com `medidas` troca o conjunto inteiro e aceita os objetivos já medidos na sessão mesmo depois de uma nova versão do plano; só sessão finalizada é invalidada e a sessão invalidada não muda mais (nem volta a ser pendência do Meu dia). `GET /sessoes` mostra só sessões de crianças da equipe e não decifra as observações (só o detalhe). **Evolução:** só sessões finalizadas, um ponto por sessão na data local, agrupado por `objetivo_base_id` com os dados da versão publicada mais recente; médias simples com 2 casas e `delta` = período − comparação; habilidades pela média normalizada de 0 a 100 (frequência relativa à meta, fora do cálculo sem meta); frequência pelos agendamentos que começam no período; período de até 3 anos. O cálculo é uma função pura (`modulos/sessoes/evolucao.py`) e não produz texto de interpretação.

**Relatórios e arquivos (decisões da etapa 7):** criar um relatório (profissional da equipe) grava um rascunho com as **seções sugeridas** (introdução, uma por objetivo com gráfico, frequência, habilidades quando há, considerações finais), todas com texto vazio: o sistema nunca escreve conclusão. `Relatorio.dados` traz os números do período no formato de `obterEvolucao` (período e comparação do relatório), recalculados a cada leitura enquanto rascunho e **congelados ao finalizar**, junto com as seções, no conteúdo cifrado (`conteudo_cifrado`); o PDF usa essa cópia. `PATCH` só no rascunho (409 `conflito` depois), com `ETag`/`If-Match` opcional como no plano (412), e seção `objetivo` só de objetivo com dados no período (422). Finalizar responde 202 e enfileira `gerar_pdf_relatorio` (fila `relatorios`, só `relatorio_id` e `clinica_id`) na mesma transação; o worker monta o HTML, gera o PDF com WeasyPrint (gráficos SVG do matplotlib), grava em `clinicas/<clinica_id>/<uuid>` e cria o documento (`categoria = relatorio`, SHA-256 e tamanho), com 4 tentativas; relatório que já tem PDF não gera outro. `pdf_disponivel` é verdadeiro quando o documento está `disponivel`. Liberar exige o PDF pronto (409 antes), é só do **autor** (403 `sem_permissao` auditado para o colega da equipe) e enfileira um aviso por e-mail para cada responsável com vínculo ativo e acesso ao portal (sem conteúdo clínico, só o link do portal). `GET /relatorios/{id}/pdf` e `GET /portal/relatorios/{id}/pdf` devolvem `UrlAssinada` de 5 minutos: no S3, URL assinada com `Content-Disposition: attachment`; com `NEUROTHAY_ARMAZENAMENTO=local` (Windows sem Docker), `GET /v1/arquivos/{token}` da própria API, com token HMAC-SHA256 que só abre aquele objeto e expira junto (token inválido ou vencido: 404). O nome do arquivo baixado tem só o período, nunca o nome da criança.

## 7.8 Recursos

Lista completa, com parâmetros e esquemas, em `openapi.yaml`.

| Grupo | Endpoints principais |
|---|---|
| Autenticação | `POST /auth/login`, `/auth/2fa/verificar`, `/auth/2fa/configurar`, `/auth/2fa/ativar`, `/auth/contexto`, `/auth/refresh`, `/auth/logout`, `/auth/senha/esqueci`, `/auth/senha/redefinir`, `GET /auth/convites/{token}`, `POST /auth/convites/aceitar`, `GET`/`PATCH /me` |
| Plataforma | `GET`/`POST /plataforma/clinicas`, `PATCH /plataforma/clinicas/{id}` |
| Clínica | `GET`/`PATCH /clinica`; `salas`, `areas`, `habilidades` (listar, criar, editar); `termos-consentimento` (listar, publicar versão) |
| Equipe | `GET /funcionarios`, `PATCH /vinculos/{id}`, `convites` (listar, criar, revogar), `profissionais` (listar, criar, ver, editar), `profissionais/{id}/disponibilidades`, `DELETE /disponibilidades/{id}` |
| Crianças | `GET`/`POST /criancas`, `GET`/`PATCH /criancas/{id}`, `criancas/{id}/equipe`, `POST /equipe/{id}/encerrar` |
| Responsáveis e consentimento | `POST /responsaveis`, `PATCH /responsaveis/{id}`, `criancas/{id}/responsaveis`, `PATCH /crianca-responsaveis/{id}`, `criancas/{id}/consentimentos`, `POST /consentimentos/{id}/revogar` |
| Perfil clínico | `GET`/`PUT /criancas/{id}/perfil-clinico`, `POST /criancas/{id}/diagnosticos`, `PATCH /diagnosticos/{id}`, `POST /criancas/{id}/itens-perfil`, `PATCH`/`DELETE /itens-perfil/{tipo}/{id}` |
| Plano terapêutico | `GET`/`POST /criancas/{id}/planos`, `GET`/`PATCH /planos/{id}`, `POST /planos/{id}/publicar`, `/encerrar`, `POST /planos/{id}/objetivos`, `PATCH`/`DELETE /objetivos/{id}`, `POST /planos/{id}/itens`, `PATCH`/`DELETE /planos/{plano_id}/itens/{tipo}/{id}` |
| Agenda | `GET`/`POST /agendamentos`, `GET`/`PATCH /agendamentos/{id}`, `POST /agendamentos/{id}/status`, `POST /series-agendamento`, `POST /series-agendamento/{id}/encerrar` |
| Sessões | `GET`/`POST /sessoes`, `GET`/`PATCH /sessoes/{id}`, `POST /sessoes/{id}/finalizar`, `/invalidar`, `criancas/{id}/observacoes-profissionais`, `POST /observacoes-profissionais/{id}/invalidar` |
| Evolução | `GET /criancas/{id}/evolucao?de=&ate=&comparar_de=&comparar_ate=` |
| Família | `GET /criancas/{id}/observacoes-responsaveis`, `criancas/{id}/atividades-casa`, `PATCH /atividades-casa/{id}`, `comunicados`, `POST /comunicados/{id}/publicar` |
| Relatórios | `GET`/`POST /criancas/{id}/relatorios`, `GET`/`PATCH /relatorios/{id}`, `POST /relatorios/{id}/finalizar` (202), `/liberar`, `GET /relatorios/{id}/pdf` |
| Documentos | `POST /documentos` (URL de upload), `POST /documentos/{id}/confirmar`, `GET /documentos/{id}/download`, `GET /criancas/{id}/documentos`, `GET /arquivos/{token}` (download do armazenamento local) |
| Indicadores | `GET /indicadores`, `GET /painel/meu-dia` |
| Auditoria | `GET /auditoria`, `GET /historico/{recurso}/{id}` |
| LGPD | `GET /solicitacoes-titular`, `PATCH /solicitacoes-titular/{id}`, `POST /criancas/{id}/exportacoes` (202) |
| Portal | `GET /portal/criancas`, `/portal/criancas/{id}/inicio`, `/agenda`, `/evolucao`, `/relatorios`, `/atividades-casa`, `/observacoes` (listar e criar), `/consentimentos` (listar e conceder); `GET /portal/relatorios/{id}/pdf`, `GET /portal/comunicados`, `POST /portal/comunicados/{id}/lido`, `DELETE /portal/observacoes/{id}`, `POST /portal/consentimentos/{id}/revogar`, `GET`/`POST /portal/solicitacoes`, `GET /portal/solicitacoes/{id}/exportacao` |

### Exemplo: registrar uma sessão

```http
POST /v1/sessoes
Authorization: Bearer eyJ...
Idempotency-Key: 0b9d6c1e-3a4f-4c2e-9f1a-5d7e8b2c1a00
Content-Type: application/json

{
  "agendamento_id": "66666666-0000-4000-8000-000000000001",
  "atividades": ["Jogo de turnos", "Pareamento de figuras"],
  "medidas": [
    { "objetivo_id": "55555555-0000-4000-8000-000000000001", "valor": 3 },
    { "objetivo_id": "55555555-0000-4000-8000-000000000002", "valor": 70, "acertos": 7, "tentativas": 10 }
  ],
  "observacoes": "Texto fictício: chegou tranquila, aceitou a troca de atividade com apoio visual.",
  "finalizar": true
}
```

Resposta `201 Created`, com `Location: /v1/sessoes/77777777-...` e a sessão completa. Efeitos: o agendamento passa a `realizado`, as medidas são validadas contra o tipo de cada objetivo, a observação é cifrada antes de ir ao banco e o evento `sessao.registrar` entra na auditoria.

## 7.9 Versionamento

- **Mudanças compatíveis não mudam a versão:** novo endpoint, novo campo opcional na entrada, novo campo na resposta, novo valor de filtro. O cliente deve ignorar campos que não conhece.
- **Mudança incompatível** (remover ou renomear campo, mudar tipo, tornar obrigatório, mudar significado) exige `/v2` para os recursos afetados. A `/v1` continua por pelo menos 6 meses, respondendo com os cabeçalhos `Deprecation` (RFC 9745) e `Sunset` (RFC 8594).
- A CI roda `oasdiff breaking` entre o contrato do PR e o da `main`: quebra sem versão nova falha o build.
- Novos valores em listas fechadas (`enum`) são tratados como mudança compatível, e o frontend precisa ter um caso padrão para valores desconhecidos.

## 7.10 Limites de requisição

Contadores no Redis (janela deslizante), por chave indicada:

| Alvo | Limite | Chave |
|---|---|---|
| `POST /auth/login` | 5 por minuto e 20 por hora | IP + e-mail; e 100 por hora por IP |
| `POST /auth/2fa/verificar` | 5 tentativas por desafio | Desafio (depois disso, novo login) |
| `POST /auth/senha/esqueci` | 3 por hora | E-mail; e 10 por hora por IP |
| `GET /auth/convites/{token}`, `POST /auth/convites/aceitar` | 10 por hora | IP |
| API autenticada (equipe) | 300 por minuto | Usuário |
| Portal | 120 por minuto | Usuário |
| `POST /documentos` | 30 por hora | Usuário |
| `POST /criancas/{id}/exportacoes`, `POST /portal/solicitacoes` | 3 por dia | Criança |

As respostas trazem `RateLimit-Policy` e `RateLimit` (rascunho IETF *RateLimit header fields for HTTP*); ao exceder, 429 com `Retry-After`. O WAF na frente da API tem um limite grosso por IP, para conter abuso antes de chegar à aplicação.

**Implementado na etapa 3:** as linhas de autenticação da tabela (login, 2FA, senha e convites), com 429 `limite_excedido` e `Retry-After`; os cabeçalhos `RateLimit-*` e os limites por usuário da API autenticada, do portal, de documentos e de exportações entram com as etapas desses recursos. No 2FA, a sexta tentativa do mesmo desafio responde 401 (novo login), não 429. Os contadores ficam no Redis e **falham abertos**: sem Redis, a requisição segue (com aviso no log), e o bloqueio por conta, que fica no banco, continua valendo (`05_arquitetura.md`, seção 5.8).

## 7.11 Matriz de permissões

Legenda: **Sim** = permitido; **Equipe** = só crianças em que o profissional tem vínculo ativo em `equipe_crianca`; **Própria** = só os próprios registros (a própria agenda, as próprias observações, as crianças vinculadas ao responsável com `pode_acessar_portal`); **Autor** = só quem criou o registro; **—** = negado.

| Recurso e ação | Gestor | Recepção | Profissional | Responsável | Operador |
|---|---|---|---|---|---|
| Login, 2FA, refresh, `/me` | Sim | Sim | Sim | Sim | Sim |
| Clínicas da plataforma (criar, suspender) | — | — | — | — | Sim |
| Dados da clínica: ver | Sim | Sim | Sim | Sim (nome e contato) | — |
| Dados da clínica: editar, encarregado (LGPD) | Sim | — | — | — | — |
| Salas: ver / criar e editar | Sim / Sim | Sim / — | Sim / — | — | — |
| Áreas e habilidades: ver, criar, editar | Sim | — | Sim | — | — |
| Termos de consentimento: ver / publicar | Sim / Sim | Sim / — | Sim / — | Pelo portal | — |
| Funcionários e vínculos | Sim | — | — | — | — |
| Convites | Sim (qualquer perfil) | Só responsáveis | — | — | Só o 1º gestor |
| Profissionais: ver / criar e editar | Sim / Sim | Sim / — | Sim / — | — | — |
| Disponibilidade | Sim | Sim | Própria | — | — |
| Crianças: listar e ver dados administrativos | Sim | Sim | Equipe | Própria (portal) | — |
| Crianças: criar, editar, encerrar, arquivar | Sim | Sim | — | — | — |
| Equipe da criança: ver / incluir e encerrar | Sim / Sim | Sim / — | Equipe / — | — | — |
| Responsáveis e vínculos com a criança | Sim | Sim | Equipe (ver) | — | — |
| Consentimentos: ver / registrar e revogar | Sim / Sim | Sim / Sim | Equipe / — | Própria (portal) | — |
| **Perfil clínico, diagnósticos, itens do perfil** | — | — | Equipe | — | — |
| **Plano terapêutico** (ver, rascunho, publicar, objetivos) | — | — | Equipe | — | — |
| Agenda: ver | Sim | Sim | Própria + Equipe | Própria (portal) | — |
| Agenda: criar avulso, remarcar | Sim | Sim | Própria | — | — |
| Agenda: presença, falta, cancelamento | Sim | Sim | Própria | — | — |
| Agenda recorrente (séries) | Sim | Sim | — | — | — |
| **Sessões**: registrar, ver | — | — | Equipe | — | — |
| **Sessões**: editar finalizada, invalidar | — | — | Autor | — | — |
| **Observações dos profissionais** | — | — | Equipe (invalidar: Autor) | — | — |
| **Evolução** completa | — | — | Equipe | — | — |
| Evolução liberada (objetivos com `visivel_responsaveis`) | — | — | — | Própria | — |
| Observações dos responsáveis: ver / registrar | — | — | Equipe / — | Própria / Própria | — |
| Atividades para casa: criar e publicar / ver | — / — | — / — | Equipe / Equipe | — / Própria (publicadas) | — |
| Comunicados: criar e publicar | Sim (todos) | Sim (todos) | Equipe (crianças selecionadas) | — | — |
| Comunicados: receber, marcar como lido | — | — | — | Própria | — |
| **Relatórios**: criar, editar, finalizar, ver | — | — | Equipe | — | — |
| Relatórios: liberar aos responsáveis | — | — | Autor | — | — |
| Relatórios liberados (PDF) | — | — | — | Própria | — |
| Documentos administrativos (termo digitalizado) | Sim | Sim | Equipe (ver) | — | — |
| Documentos clínicos (laudo, material, relatório) | — | — | Equipe | Própria (só relatório liberado e material publicado) | — |
| Indicadores da clínica | Sim | — | — | — | — |
| Meu dia | — | — | Própria | — | — |
| Trilha de auditoria | Sim | — | — | — | Só eventos da plataforma |
| Histórico de alterações | Sim (registros administrativos) | — | Equipe (registros clínicos) | — | — |
| Solicitações LGPD: abrir | — | — | — | Própria (representante legal) | — |
| Solicitações LGPD: responder, gerar exportação | Sim | — | — | — | — |
| Sugestões da IA (fase 2) | — | — | Equipe | — | — |

Regras complementares:

1. **O gestor não lê conteúdo clínico** (decisão do MVP). Se o gestor também atende, ele tem um segundo vínculo `profissional` e troca de contexto em `POST /auth/contexto`; a auditoria registra o perfil usado em cada acesso.
2. **Equipe com período:** o acesso clínico vale de `equipe_crianca.inicio` até `fim`. Depois do fim, o profissional deixa de ver a criança, mas os registros que ele fez continuam com a autoria dele.
3. **Responsável:** precisa de vínculo ativo em `crianca_responsavel` com `pode_acessar_portal = true`. Consentir, revogar e abrir pedido LGPD exige também `representante_legal = true`.
4. **Recepção** vê o cadastro administrativo e a agenda, nunca o conteúdo clínico, nem o motivo clínico de uma falta.
5. **Operador da plataforma** não tem nenhuma rota que devolva dado de criança; o papel de banco dele não tem `GRANT` nessas tabelas (teste 14 de `06_banco_de_dados.md`).

**Como a matriz é testada:** a suíte `tests/permissoes` lê o `openapi.yaml`, gera um caso para cada operação × perfil e compara com `x-perfis` e `x-regra-equipe`: o perfil fora da lista recebe 403; o profissional fora da equipe recebe 403 `fora_da_equipe`; o recurso de outra clínica recebe 404. Endpoint novo sem `x-perfis` falha a CI.

## 7.12 Eventos de auditoria

Toda operação com `x-auditoria` grava um evento em `auditoria` (seção 6.7.2). Nomes no formato `dominio.recurso.verbo`. **Leituras de dado clínico também são registradas**, porque o requisito pede trilha de acesso e o responsável pode perguntar quem viu os dados da criança.

| Grupo | Eventos | Leitura? |
|---|---|---|
| Autenticação | `auth.login` (sucesso e falha), `auth.segundo_fator`, `auth.segundo_fator.configurar`, `auth.segundo_fator.ativar` (o `CHECK` de `auditoria.acao` só aceita letras e `_`, por isso não `auth.2fa.*`), `auth.contexto`, `auth.refresh` (inclusive reuso detectado), `auth.logout`, `auth.senha.solicitar`, `auth.senha.redefinir`, `auth.convite.aceitar` | — |
| Plataforma | `plataforma.clinica.criar`, `plataforma.clinica.status` | — |
| Clínica e equipe | `clinica.atualizar`, `sala.*`, `area.*`, `habilidade.*`, `termo.publicar`, `convite.criar`, `convite.revogar`, `vinculo.alterar`, `profissional.*`, `disponibilidade.*`, `usuario.atualizar` | — |
| Cadastro | `crianca.criar`, `crianca.ler`, `crianca.atualizar`, `responsavel.*`, `crianca.responsavel.*`, `equipe.incluir`, `equipe.encerrar`, `consentimento.registrar`, `consentimento.revogar` | `crianca.ler` |
| Clínico | `crianca.perfil_clinico.ler`, `crianca.perfil_clinico.salvar`, `diagnostico.*`, `crianca.item_perfil.*`, `plano.listar`, `plano.ler`, `plano.criar_rascunho`, `plano.atualizar`, `plano.publicar`, `plano.encerrar`, `objetivo.*`, `plano.item.*`, `sessao.listar`, `sessao.ler`, `sessao.registrar`, `sessao.atualizar`, `sessao.finalizar`, `sessao.invalidar`, `observacao_profissional.*`, `evolucao.ler` | Sim, todas as `.ler` e `.listar` |
| Agenda | `agendamento.criar`, `agendamento.remarcar`, `agendamento.status`, `serie_agendamento.criar`, `serie_agendamento.encerrar` | — |
| Família | `observacao_responsavel.listar`, `atividade_casa.*`, `comunicado.criar`, `comunicado.publicar` | `observacao_responsavel.listar` |
| Relatórios e documentos | `relatorio.criar`, `relatorio.ler`, `relatorio.editar`, `relatorio.finalizar`, `relatorio.liberar`, `relatorio.baixar`, `documento.iniciar_upload`, `documento.confirmar`, `documento.baixar` | `relatorio.ler`, `relatorio.baixar`, `documento.baixar` |
| Portal | `portal.inicio`, `portal.evolucao.ler`, `portal.relatorio.baixar`, `portal.observacao.criar`, `portal.observacao.retirar`, `portal.consentimento.conceder`, `portal.consentimento.revogar`, `portal.solicitacao.criar`, `portal.exportacao.baixar` | Sim |
| Auditoria e LGPD | `auditoria.consultar`, `historico.consultar`, `lgpd.solicitacao.responder`, `lgpd.exportacao.gerar` | Sim |
| Negativas | Qualquer ação negada é registrada com `resultado = negado` e o `codigo` do erro em `detalhes` | — |

O evento leva usuário, perfil, clínica, recurso, `crianca_id`, IP, `user_agent` e `request_id`; **nunca** o conteúdo lido ou escrito (o histórico de alterações cuida do "o que mudou").

## 7.13 Segurança na borda da API

- Só HTTPS (TLS 1.2 ou superior), HSTS.
- CORS restrito à origem do frontend; `credentials` só para `/v1/auth/*`.
- Corpo de requisição até 1 MiB (arquivos vão direto ao S3).
- Pydantic em modo estrito; esquemas de entrada separados dos de saída (o cliente não consegue enviar `clinica_id`, `status` de auditoria ou campos de sistema: proteção contra *mass assignment*).
- Cabeçalhos: `Cache-Control: no-store` em toda resposta com dado pessoal; `X-Content-Type-Options: nosniff`.
- A documentação interativa (`/docs`) fica desligada em produção; o contrato público é o `openapi.yaml` do repositório.

## 7.14 Fase 2: IA (fora do contrato do MVP)

Endpoints planejados, que só entram no `openapi.yaml` quando a fase 2 for aprovada:

| Endpoint | Função |
|---|---|
| `POST /v1/criancas/{id}/ia/sugestoes` | Pede uma sugestão (`tipo`: resumo de evolução, tendência, rascunho de relatório, objetivos para reavaliar, consolidação multidisciplinar). Exige consentimento ativo com finalidade `ia_apoio_profissional`. Responde 202 |
| `GET /v1/ia/sugestoes/{id}` | Consulta a sugestão (pendente, aceita, editada, descartada) |
| `POST /v1/ia/sugestoes/{id}/aceitar` | Aceita sem mudanças e indica o destino (ex.: um relatório em rascunho) |
| `POST /v1/ia/sugestoes/{id}/editar` | Aceita com o texto editado pelo profissional |
| `POST /v1/ia/sugestoes/{id}/descartar` | Descarta, com motivo obrigatório |

Nenhuma sugestão altera dado clínico sem uma dessas ações do profissional.

## 7.15 Pontos para decisão

| # | Ponto | Proposta |
|---|---|---|
| 1 | Quem libera o relatório: só o autor (proposto) ou qualquer profissional da equipe | Confirmar com as clínicas piloto |
| 2 | Recepção pode ver o motivo de uma falta justificada? | Hoje vê, porque registra a falta; confirmar se o motivo pode conter informação de saúde e, nesse caso, restringir |
| 3 | Profissional pode criar agendamento avulso para criança fora da sua equipe (avaliação inicial)? | Hoje não; a recepção agenda e o gestor inclui o profissional na equipe |
| 4 | Gestor deve ver contagens clínicas (objetivos alcançados por criança) no dashboard? | Hoje vê só indicadores administrativos e "planos com revisão vencida" (contagem, sem conteúdo) |
| 5 | Domínio definitivo da API e do frontend | Ver `05_arquitetura.md`, seção 5.18 |
