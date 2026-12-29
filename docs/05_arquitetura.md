# 5. Arquitetura

Este documento descreve como o NeuroThay é construído e, principalmente, **por que** cada escolha foi feita. Cada decisão importante tem uma entrada curta de ADR (*Architecture Decision Record*) na seção 5.17. O modelo de dados está em [`06_banco_de_dados.md`](06_banco_de_dados.md), a API em [`07_api.md`](07_api.md) e os controles de segurança e LGPD em [`09_seguranca_lgpd.md`](09_seguranca_lgpd.md).

## 5.1 Restrições que guiam as decisões

| Restrição | Efeito na arquitetura |
|---|---|
| Uma pessoa desenvolvendo, cerca de 20 h por semana | Poucas peças móveis, serviços gerenciados, uma linguagem no backend |
| 1 a 3 clínicas no piloto, crescimento gradual | Nada de microsserviços nem Kubernetes; um caminho de crescimento claro (seção 5.15) |
| Dados de saúde de crianças (dado sensível, LGPD art. 5º, II, e art. 14) | Isolamento entre clínicas garantido pelo banco, cifra de campos, auditoria de leitura, dados no Brasil |
| Python é a principal habilidade do idealizador | Backend em FastAPI, SQLAlchemy 2, Pydantic v2 e pytest |
| Repositório público de portfólio | Nenhum segredo nem dado real no repositório; decisões explicadas por escrito |

## 5.2 Diagrama de contexto (C4, nível 1)

Quem usa o sistema e com quais sistemas externos ele conversa.

```mermaid
flowchart LR
    gestor([Gestor da clínica])
    recepcao([Recepção])
    prof([Profissional])
    resp([Responsável])
    oper([Operador NeuroThay])

    nc[[NeuroThay<br>plataforma SaaS]]

    email[(Serviço de e-mail<br>Amazon SES, sa-east-1)]
    kms[(AWS KMS<br>chaves de cifra)]
    llm[(Provedor de LLM<br>fase 2, com contrato de tratamento)]

    gestor -->|agenda, equipe, indicadores| nc
    recepcao -->|agenda, cadastro, faltas| nc
    prof -->|perfil, plano, sessões, relatórios| nc
    resp -->|portal PWA| nc
    oper -->|cria clínicas, suporte sem dado clínico| nc
    nc -->|convites, avisos sem dado clínico| email
    nc -->|cifra e decifra chaves de dados| kms
    nc -. texto pseudonimizado .-> llm
```

## 5.3 Diagrama de containers (C4, nível 2)

```mermaid
flowchart TB
    subgraph usuarios[Usuários]
        nav[Navegador ou PWA instalada]
    end

    subgraph aws[AWS sa-east-1 - São Paulo]
        waf[WAF + Load Balancer<br>TLS 1.2+]
        web[Frontend Next.js<br>App Router, TypeScript<br>ECS Fargate]
        api[API FastAPI<br>monólito modular<br>ECS Fargate]
        worker[Worker Procrastinate<br>PDF, e-mail, recorrência, retenção<br>ECS Fargate]
        pg[(PostgreSQL 16<br>RDS, RLS, PITR)]
        redis[(Redis<br>limite de requisições)]
        s3[(S3 privado<br>SSE-KMS)]
        kms[(KMS)]
        logs[(CloudWatch<br>logs, métricas, alarmes)]
    end

    ses[(Amazon SES)]

    nav -->|HTTPS| waf
    waf --> web
    waf -->|/v1| api
    web -->|SSR chama /v1 com o token do usuário| api
    api --> pg
    api --> redis
    api -->|URLs assinadas| s3
    api --> kms
    worker --> pg
    worker --> s3
    worker --> kms
    worker --> ses
    nav -->|upload e download direto, URL assinada de 5 min| s3
    api --> logs
    worker --> logs
```

| Container | Tecnologia | Responsabilidade |
|---|---|---|
| Frontend | Next.js (App Router), TypeScript, Tailwind, shadcn/ui sobre Radix | Telas da clínica e portal dos responsáveis (PWA). Não acessa o banco: toda leitura passa pela API |
| API | Python 3.12, FastAPI, SQLAlchemy 2 (async), Pydantic v2 | Regras de negócio, autenticação, autorização, auditoria |
| Worker | Procrastinate (fila no próprio PostgreSQL) | Tarefas demoradas ou agendadas |
| Banco | PostgreSQL 16 gerenciado (RDS) | Dados, isolamento por RLS, fila de tarefas |
| Redis | ElastiCache (ou contêiner no ambiente local) | Contadores de limite de requisições compartilhados entre instâncias |
| Armazenamento | S3 (MinIO no ambiente local) | Laudos, termos digitalizados, PDFs, pacotes de exportação |

## 5.4 Monólito modular

**Decisão:** uma única aplicação FastAPI, dividida em módulos com fronteiras explícitas, implantada como um só serviço (mais o worker, que usa o mesmo código).

**Por quê, em linguagem de entrevista:** microsserviços resolvem problemas de equipes grandes que precisam implantar partes do sistema de forma independente. Aqui há uma pessoa e um domínio pequeno. Microsserviços trariam rede entre serviços, transações distribuídas, vários pipelines e observabilidade bem mais difícil, sem benefício. Um monólito **modular**, com regras de dependência entre módulos, mantém o código organizado e deixa aberta a porta para extrair um módulo depois (o candidato natural é a `ia`), se um dia fizer sentido.

### Módulos

| Módulo | Responsabilidade | Tabelas principais | Depende de |
|---|---|---|---|
| `identidade` | Login, 2FA, tokens, convites, senha, vínculos e perfis, matriz de permissões | `usuarios`, `credenciais_usuario`, `sessoes_autenticacao`, `vinculos`, `convites` | `nucleo` |
| `clinica` | Dados da clínica, salas, áreas, habilidades, termos de consentimento, painel do operador | `clinicas`, `salas`, `areas`, `habilidades`, `termos_consentimento` | `identidade` |
| `pessoas` | Crianças, responsáveis, profissionais, equipe da criança, consentimentos, perfil clínico | `criancas`, `responsaveis`, `crianca_responsavel`, `profissionais`, `equipe_crianca`, `consentimentos`, `perfil_crianca`, `diagnosticos` e itens do perfil | `identidade`, `clinica` |
| `plano` | Plano terapêutico versionado, objetivos, estratégias, adaptações, frequências | `planos_terapeuticos`, `objetivos`, `estrategias`, `plano_adaptacoes`, `plano_frequencias`, `objetivo_habilidades` | `pessoas`, `clinica` |
| `agenda` | Disponibilidade, agendamentos avulsos e recorrentes, faltas, indicadores de agenda | `disponibilidades`, `series_agendamento`, `agendamentos` | `pessoas` |
| `sessoes` | Registro de sessão, medidas, observações, cálculo da evolução | `sessoes`, `sessao_objetivos`, `observacoes_profissionais` | `agenda`, `plano`, `pessoas` |
| `portal` | Visão do responsável: agenda, evolução liberada, relatórios liberados, comunicados, atividades, observações, consentimentos e pedidos LGPD | `observacoes_responsaveis`, `atividades_casa`, `comunicados`, `comunicado_destinatarios` | `pessoas`, `agenda`, `sessoes`, `relatorios` |
| `relatorios` | Montagem do relatório, PDF, liberação; documentos e URLs assinadas | `relatorios`, `documentos` | `sessoes`, `plano`, `pessoas` |
| `auditoria` | Trilha de auditoria, histórico de alterações, solicitações do titular, exportação de dados | `auditoria`, `historico_alteracoes`, `solicitacoes_titular` | `nucleo` (todos os módulos o chamam) |
| `ia` (fase 2) | Sugestões com aceite humano | `ia_sugestoes` | `sessoes`, `plano`, `relatorios` |
| `nucleo` | Infraestrutura compartilhada: sessão do banco com contexto de RLS, cifra, armazenamento, e-mail, erros RFC 9457, paginação, idempotência, configuração | — | — |

**Regras de fronteira** (verificadas na CI com `import-linter`):
1. Um módulo só usa outro pela sua interface pública (`servico.py`), nunca importando modelos ou consultas internas do outro.
2. Não pode haver ciclo de dependência entre módulos.
3. Só o `nucleo` fala com KMS, S3 e SES.

## 5.5 Estrutura do monorepo

```text
neurothay/
├── backend/
│   ├── pyproject.toml            # dependências (uv), ruff, mypy, pytest, import-linter
│   ├── alembic.ini
│   ├── migrations/versions/      # migrações; a primeira nasce de docs/banco/schema.sql
│   ├── src/neurothay/
│   │   ├── main.py               # cria a aplicação e registra os routers
│   │   ├── config.py             # configuração por variáveis de ambiente (pydantic-settings)
│   │   ├── nucleo/
│   │   │   ├── banco.py          # engine, sessão, set_config da clínica por transação
│   │   │   ├── seguranca.py      # JWT, Argon2id, TOTP
│   │   │   ├── cifra.py          # envelope KMS + AES-256-GCM, índice cego de CPF
│   │   │   ├── armazenamento.py  # URLs assinadas do S3/MinIO
│   │   │   ├── erros.py          # respostas application/problem+json
│   │   │   ├── paginacao.py
│   │   │   └── idempotencia.py
│   │   ├── modulos/
│   │   │   ├── identidade/       # router.py, servico.py, modelos.py, esquemas.py, permissoes.py
│   │   │   ├── clinica/
│   │   │   ├── pessoas/
│   │   │   ├── plano/
│   │   │   ├── agenda/
│   │   │   ├── sessoes/
│   │   │   ├── portal/
│   │   │   ├── relatorios/       # inclui templates/ (HTML do PDF)
│   │   │   ├── auditoria/
│   │   │   └── ia/               # fase 2; vazio no MVP
│   │   └── worker/               # definição das tarefas do Procrastinate
│   └── tests/
│       ├── unidade/
│       ├── integracao/           # API + PostgreSQL real (contêiner)
│       ├── rls/                  # clínica A x clínica B para cada tabela
│       └── permissoes/           # matriz endpoint x perfil gerada do OpenAPI
├── frontend/
│   ├── package.json
│   ├── app/
│   │   ├── (publico)/login/
│   │   ├── (clinica)/            # dashboard, agenda, crianças, equipe, relatórios
│   │   └── (portal)/portal/      # portal dos responsáveis (PWA)
│   ├── components/ui/            # componentes reutilizáveis (shadcn/ui + Radix)
│   ├── lib/api/                  # cliente TypeScript gerado de docs/api/openapi.yaml
│   └── public/manifest.webmanifest
├── infra/
│   ├── docker-compose.yml        # postgres:16, minio, redis, mailpit, api, worker, web
│   ├── docker/                   # Dockerfiles
│   └── terraform/                # homologação e produção (sa-east-1)
├── docs/                         # estes documentos, openapi.yaml, schema.sql
└── .github/workflows/            # ci.yml, deploy.yml
```

## 5.6 Ciclo de vida de uma requisição

Exemplo: um profissional abre o perfil clínico de uma criança (`GET /v1/criancas/{id}/perfil-clinico`).

```mermaid
sequenceDiagram
    autonumber
    participant N as Navegador
    participant A as API (FastAPI)
    participant P as PostgreSQL
    N->>A: GET /v1/criancas/{id}/perfil-clinico<br>Authorization: Bearer (JWT)
    A->>A: 1. Middleware: request_id, limite de requisições, cabeçalhos de segurança
    A->>A: 2. Autenticação: assinatura e validade do JWT, 2FA feito (amr contém otp)
    A->>P: BEGIN
    A->>P: 3. set_config app.clinica_id, app.usuario_id, app.request_id (locais à transação)
    A->>P: 4. Vínculo ativo do usuário nesta clínica e perfil? Clínica ativa?
    A->>A: 5. Permissão do perfil para "crianca.clinico.ler"
    A->>P: 6. Profissional está na equipe ativa da criança?
    alt negado
        A->>P: ROLLBACK
        A->>P: auditoria em transação própria (resultado = negado)
        A-->>N: 403 application/problem+json (codigo = fora_da_equipe)
    else permitido
        A->>P: 7. Consultas (RLS filtra pela clínica)
        A->>A: 8. Decifra campos *_cifrado com a chave da clínica
        A->>P: 9. INSERT auditoria (crianca.perfil_clinico.ler) na MESMA transação
        A->>P: COMMIT
        A-->>N: 200 + ETag
    end
```

Por que nessa ordem:

1. **Autenticação** responde "quem é você?". O access token dura 15 minutos e traz `sub` (usuário), `cid` (clínica), `perfil` e `amr` (métodos usados, que precisa conter `otp` para a equipe da clínica).
2. **Resolução da clínica (tenant)** vem do token, **nunca da URL**. Um usuário não consegue "trocar de clínica" mudando um parâmetro.
3. **Contexto de RLS** é aplicado antes de qualquer consulta. Daí em diante, até um bug que esqueça um `WHERE clinica_id = ...` devolve zero linhas de outras clínicas.
4. **Vínculo ativo** é conferido a cada requisição (uma consulta por índice). Se o gestor suspender alguém, o acesso cai na hora, sem esperar o token expirar.
5. **Permissão do perfil (RBAC)** responde "esse perfil pode fazer essa ação?". A matriz está em `07_api.md`.
6. **Regra da equipe da criança** responde "esse profissional pode ver *esta* criança?". Para o responsável, a regra equivalente é ter vínculo ativo com `pode_acessar_portal`.
7. **Auditoria na mesma transação** da leitura: se não for possível registrar o acesso, a leitura não acontece. Acessos negados também são registrados, em uma transação separada (a principal foi desfeita).

No código, os passos 2 a 6 são *dependencies* do FastAPI reutilizáveis, para que nenhum endpoint possa "esquecer" um passo:

```python
# Ilustração do desenho (não é código de produção)
@router.get("/criancas/{crianca_id}/perfil-clinico")
async def obter_perfil_clinico(
    crianca_id: UUID,
    ctx: Contexto = Depends(exigir_permissao("crianca.clinico.ler", escopo=EscopoCrianca.EQUIPE)),
) -> PerfilClinico:
    return await servico_pessoas.obter_perfil_clinico(ctx, crianca_id)  # audita dentro do serviço
```

## 5.7 Multi-tenancy: como separar os dados de cada clínica

| Critério | Banco por clínica | Schema por clínica | **Banco e tabelas compartilhados + RLS** (escolhido) |
|---|---|---|---|
| Isolamento | Máximo (bancos separados) | Alto, mas depende de `search_path` correto em toda conexão | Alto, garantido por política no banco e testado |
| Custo com 3 clínicas | Alto: 3 instâncias ou 3 bancos com backup e monitoramento próprios | Médio | Baixo: uma instância |
| Migrações | N migrações por versão, e falhas parciais deixam clínicas em versões diferentes | N schemas para migrar; mesmo problema | Uma migração |
| Indicadores da plataforma e suporte | Exige consultar N bancos | Exige `UNION` entre schemas | Uma consulta (feita por papel com permissão própria) |
| Pool de conexões | Um pool por banco | Troca de `search_path` por requisição (fácil de errar com pool) | Um pool; contexto por transação |
| Risco principal | Operação pesada para uma pessoa | Vazamento se o `search_path` ficar errado numa conexão reaproveitada | Esquecer RLS numa tabela nova: mitigado pela checagem automática na CI (seção 6.13) |
| Quando faria sentido | Cliente grande que exige banco dedicado por contrato | Centenas de clínicas com customização de esquema por cliente | Muitas clínicas pequenas e parecidas: o caso do NeuroThay |

**Por que shared + RLS:** o NeuroThay terá muitas clínicas pequenas com o mesmo modelo de dados. RLS dá isolamento **no banco** (não depende de cada consulta do código lembrar o filtro) com o custo e a simplicidade de um banco só. A defesa é em camadas: o token define a clínica; a transação recebe a clínica; a política filtra; as FKs compostas impedem referência cruzada; o papel da aplicação não tem `BYPASSRLS`. Se um dia um cliente exigir banco dedicado, o mesmo código funciona apontando para outro banco, porque nada no código depende de "todas as clínicas estarem juntas".

## 5.8 Autenticação e autorização

| Tema | Decisão | Motivo |
|---|---|---|
| Provedor | Autenticação própria na API | Controle das regras (2FA obrigatório só para a equipe, troca de clínica e perfil, convites), dados no Brasil e custo zero por usuário. Risco: implementar errado; mitigação: só bibliotecas consolidadas (`argon2-cffi`, `pyotp`, `PyJWT`) e checklist OWASP ASVS nível 2 |
| Senha | Argon2id (parâmetros iniciais: `m=64 MiB, t=3, p=1`, ajustados para ~250 ms no servidor), mínimo de 12 caracteres, verificação contra senhas vazadas (k-anonimato da API Pwned Passwords) | Argon2id é o algoritmo recomendado pelo OWASP para senhas |
| Access token | JWT de 15 min assinado com Ed25519 (`kid` para rotação), guardado **só em memória** no navegador | Token curto limita o estrago de um vazamento; fora do `localStorage`, um XSS não o encontra depois de recarregar a página |
| Refresh token | Opaco (256 bits), em cookie `httpOnly; Secure; SameSite=Strict; Path=/v1/auth`, 7 dias, **rotação a cada uso** e família revogada se um token já usado aparecer de novo | Rotação com detecção de reuso é a recomendação atual para SPAs; o hash fica em `sessoes_autenticacao` |
| 2FA | TOTP (RFC 6238) obrigatório para gestor, recepção e profissional; opcional para responsável; 10 códigos de recuperação de uso único | Pedido explícito do projeto; TOTP funciona sem SMS (SMS é vulnerável a troca de chip) |
| Convites | Token de uso único, 72 horas, só o hash no banco | O e-mail é o canal de prova de identidade inicial |
| Autorização | RBAC por perfil (gestor, recepção, profissional, responsável, operador) + regra da equipe da criança | O requisito pede permissões por perfil, e o MVP acrescenta a equipe como regra de acesso clínico (minimização, LGPD art. 6º, III) |
| Onde fica a regra de equipe | Na API, centralizada em uma *dependency* e coberta por testes da matriz | Depende do perfil e muda com o produto. A RLS fica com o limite que nunca muda: a clínica. Ponto de reavaliação em `06_banco_de_dados.md`, seção 6.15 |

**Como ficou na implementação (etapa 3).**

| Tema | Decisão | Motivo |
|---|---|---|
| Chaves | `NEUROTHAY_JWT_CHAVE_PRIVADA` (PEM Ed25519; o `kid` é derivado da chave pública) e `NEUROTHAY_CHAVE_TOTP` (AES-256-GCM do segredo TOTP, com o `usuario_id` como dado associado; também é a chave HMAC dos códigos de recuperação). Obrigatórias em homologação e produção (a configuração recusa subir sem elas); em `local`/`teste`, chave JWT efêmera por processo e chave TOTP fixa de desenvolvimento, com aviso no log. `python -m neurothay.chaves` gera as duas | Nenhum segredo no repositório; o ambiente local funciona sem configuração |
| Etapas do login | `segundo_fator` devolve um `desafio_2fa` (JWT de 5 min, uso único, 5 tentativas). `configurar_segundo_fator` devolve um token de configuração (claim `cfg`), aceito só por `/auth/2fa/configurar` e `/auth/2fa/ativar`; o `ativar` conclui o login (`sessao` + cookie). `escolher_contexto` devolve um access token sem clínica, aceito só por `/me` e `/auth/contexto`; com um único vínculo, o login já conclui naquele contexto | O cookie de refresh só existe depois de todos os fatores; nenhum token intermediário abre dado de clínica |
| Contexto e refresh | A sessão de refresh guarda clínica, perfil e o instante do 2FA; `/auth/contexto` troca o refresh (mesma família) para o contexto escolhido e `/auth/refresh` mantém o contexto, conferindo de novo usuário, vínculo e clínica | Trocar de perfil é uma rotação, auditada; vínculo suspenso não renova |
| Operador da plataforma | Login com 2FA obrigatório; token `perfil=operador`, sem `cid`; não escolhe clínica | O operador não tem vínculo com clínica nem rota com dado de criança |
| Bloqueio por conta | A partir da 5ª falha (senha ou código TOTP), espera de 1, 2, 4... até 60 min em `credenciais_usuario.bloqueado_ate`; durante o bloqueio a resposta é a mesma de senha errada (401). Ativação de 2FA com o código errado é 422; com a conta bloqueada, 429 | Não revela quem tem conta; o bloqueio vale mesmo sem Redis |
| Limites de requisição | Redis (janela deslizante, script Lua) em Compose, CI e produção; memória em testes e no desenvolvimento sem Redis. **Falha aberta**: Redis fora do ar não derruba o login (aviso no log), porque o bloqueio por conta no banco continua segurando a força bruta | Disponibilidade do login sem abrir mão da proteção por conta |
| Senhas vazadas | Consulta k-anônima à Pwned Passwords ao definir senha (convite e redefinição), com `Add-Padding`; erro de rede não bloqueia (aviso no log). Desligável por `NEUROTHAY_VERIFICAR_SENHAS_VAZADAS` (testes) | Camada extra que não pode virar ponto único de falha |
| Autorização no código | `exigir_permissao(acao, escopo=EscopoCrianca.EQUIPE \| PROPRIA \| CLINICA)` em `nucleo/autorizacao.py` faz os passos 2 a 6 da seção 5.6; a matriz ação → perfis (`PERMISSOES`) espelha o `x-perfis` do contrato, e `tests/permissoes` confere as duas. Negativas, inclusive as de regra de negócio levantadas pelo serviço (`AcessoNegado`), são auditadas numa transação própria | Nenhum endpoint consegue pular um passo; a auditoria da negativa sobrevive ao ROLLBACK |
| E-mails com token | A API grava o convite (ou o pedido de senha) com o hash de um valor descartado e enfileira a tarefa com o identificador; o **worker** gera o token, grava o hash e envia o link. O token em claro nunca passa pelo banco nem pelos argumentos da tarefa | Argumentos de tarefa ficam em tabela e logs (regra do worker abaixo) |

## 5.9 Tarefas assíncronas (worker e fila)

| Tarefa | Gatilho |
|---|---|
| Gerar PDF do relatório | Relatório finalizado |
| Enviar e-mails (convite, redefinição de senha, aviso de novo relatório ou comunicado) | Evento de domínio |
| Estender as séries de agendamento recorrente | Diário, 02:00 |
| Gerar o pacote de exportação de dados da criança | Pedido de portabilidade |
| Expirar tokens, chaves de idempotência e uploads pendentes | De hora em hora |
| Listar prontuários que atingiram o prazo de retenção | Anual |

| Opção | Prós | Contras |
|---|---|---|
| `BackgroundTasks` do FastAPI | Zero infraestrutura | A tarefa morre se o processo reiniciar; sem novas tentativas nem agendamento |
| Celery + Redis | Muito conhecido no mercado, maduro | Pesado para o volume do piloto; modelo síncrono; mais uma peça (broker) para operar e monitorar |
| arq + Redis | Simples e assíncrono | Em modo "só manutenção" desde outubro de 2025 (issue #510 do projeto): não é boa base para um projeto novo |
| SQS + Lambda | Gerenciado | Prende o código à AWS e complica o ambiente local |
| **Procrastinate (fila no PostgreSQL)** (escolhida) | Assíncrono, com novas tentativas, tarefas periódicas e bloqueio por fila. **A tarefa entra na fila na mesma transação que a mudança de dados**: se o relatório foi finalizado, o PDF com certeza será gerado; se a transação falhou, nenhuma tarefa fantasma é criada | O PostgreSQL recebe a carga da fila (irrelevante no volume do piloto); comunidade menor que a do Celery |

**Regras do worker:** a tarefa recebe **só identificadores** (`clinica_id`, `relatorio_id`), nunca conteúdo clínico, porque argumentos de tarefa ficam em tabela e logs. Ao começar, o worker define `app.clinica_id` como a API faz, então a RLS vale também para ele. Toda tarefa é idempotente (pode rodar duas vezes sem efeito duplicado).

**Implementação (etapa 3):** `python -m neurothay.worker`, mesma imagem da API (serviço `worker` do Compose), fila `emails` com as tarefas `enviar_email_convite` e `enviar_email_redefinicao_senha` (5 tentativas com espera exponencial; tarefas concluídas são apagadas). A API enfileira pela conexão da transação aberta (`nucleo/fila.py`), então a tarefa só existe se a transação confirmar. O schema `procrastinate` vem da migração Alembic `0002` (`06_banco_de_dados.md`, seção 6.13). E-mail por SMTP (Mailpit no Compose); em `local`/`teste`, `NEUROTHAY_EMAIL_MODO=log` escreve o e-mail no log em vez de enviar.

**Redis** continua no projeto só para os contadores de limite de requisições, que precisam ser compartilhados entre as instâncias da API.

## 5.10 Arquivos e PDFs

- **Bucket privado** com bloqueio de acesso público, criptografia SSE-KMS, versionamento ligado e regra de ciclo de vida para uploads pendentes.
- **Upload direto** do navegador ao S3 com URL assinada de `PUT` (5 minutos), presa ao `Content-Type`, ao tamanho e ao checksum SHA-256 declarados. A API cria o registro em `documentos` como `pendente` e só o marca `disponivel` depois de conferir, no S3, tamanho, tipo e hash. Assim o arquivo não passa pela API (economia de memória) e a API não aceita arquivos diferentes do declarado.
- **Chave do objeto** `clinicas/<clinica_id>/<uuid>`: nunca usa o nome original (que pode conter o nome da criança).
- **Download** por URL assinada de `GET` de 5 minutos, gerada só depois da checagem de permissão e com registro na auditoria, com `Content-Disposition: attachment`.
- **Tipos aceitos:** PDF, JPEG e PNG, até 25 MiB.
- **PDF de relatório:** gerado no worker com WeasyPrint (HTML e CSS para PDF, em Python, sem navegador headless). Gráficos são SVG gerados com matplotlib. O PDF é gravado no S3 e ligado ao relatório.
- **Ambiente local:** MinIO com a mesma API do S3. Desde a etapa 1 a imagem é `pgsty/silo`, fork mantido do MinIO, porque a imagem `minio/minio` deixou de ser publicada no Docker Hub.
- **Implementação (etapa 7):** `nucleo/armazenamento.py` tem dois drivers com a mesma interface: `s3` (boto3; Compose com MinIO, homologação e produção) e `local` (pasta em disco, só local/teste, para o Windows sem Docker), em que a URL de download é `GET /v1/arquivos/{token}` da própria API, com token HMAC-SHA256 de 5 minutos preso ao objeto. O worker atende a fila `relatorios` (`gerar_pdf_relatorio`, 4 tentativas): renderiza fora da transação (Jinja2 + WeasyPrint, gráficos SVG do matplotlib), grava o objeto e só então cria o documento e o liga ao relatório; os seeds geram o PDF do relatório de demonstração com o mesmo código. A API não importa o WeasyPrint (só o worker precisa das bibliotecas nativas: `apt` na imagem e na CI; no Windows, `infra/scripts/windows/instalar-gtk.ps1`, ver `12_ambiente_local.md`, seção 12.6).

## 5.11 Frontend e portal (PWA)

- Next.js com App Router, TypeScript, Tailwind e componentes shadcn/ui (sobre Radix, que já resolve foco, teclado e ARIA). Uma aplicação com dois grupos de rotas: `(clinica)` e `(portal)`.
- O frontend **não acessa o banco**: renderização no servidor chama a API com o token do usuário, e o cliente TypeScript é gerado do `openapi.yaml`.
- **PWA do portal:** manifesto, ícones e *service worker* que guarda em cache só os arquivos estáticos. **Nenhum dado clínico fica em cache offline**: um celular compartilhado pela família não pode expor relatórios.
- Cabeçalhos de segurança: CSP com `nonce`, `frame-ancestors 'none'`, HSTS, `Referrer-Policy: same-origin`.
- Frontend e API ficam em subdomínios do mesmo domínio (`app.` e `api.`), então o cookie `SameSite=Strict` funciona e o CORS aceita só a origem do frontend.

## 5.12 Ambientes

| Ambiente | Onde | Dados | Para quê |
|---|---|---|---|
| Local | Docker Compose: `postgres:16` (com `btree_gist`), MinIO, Redis, Mailpit, API, worker, web | Seeds 100% fictícios | Desenvolvimento |
| CI | GitHub Actions com contêiner `postgres:16` | Criados e destruídos em cada teste | Verificação de cada PR |
| Homologação | AWS sa-east-1, conta separada, tamanho mínimo | Fictícios; **nunca** cópia de produção | Demonstração e teste de aceite antes de cada versão |
| Produção | AWS sa-east-1, conta separada | Reais, das clínicas piloto | Uso real |

Contas AWS separadas (AWS Organizations) para homologação e produção: um erro em homologação não alcança dados reais. Segredos ficam no AWS Secrets Manager e entram como variáveis de ambiente nas tarefas do ECS; no ambiente local, um `.env` fora do Git com valores de desenvolvimento.

## 5.13 Integração contínua (GitHub Actions)

```mermaid
flowchart LR
    pr[Pull request] --> lint[Lint<br>ruff, ESLint, Prettier]
    pr --> tipos[Tipos<br>mypy estrito, tsc --noEmit]
    pr --> seg[Segurança<br>gitleaks, pip-audit, npm audit]
    pr --> testes[Testes<br>pytest com postgres:16<br>Vitest]
    pr --> mig[Migrações<br>upgrade, checagem de divergência,<br>downgrade -1, RLS em todas as tabelas]
    pr --> contrato[Contrato da API<br>openapi-spec-validator<br>oasdiff contra main]
    lint & tipos & seg & testes & mig & contrato --> img[Build das imagens<br>e varredura Trivy]
    img --> merge{Merge na main}
    merge --> homolog[Deploy automático<br>em homologação]
    homolog --> tag{Tag vX.Y.Z<br>aprovação manual}
    tag --> prod[Deploy em produção]
```

| Job | O que verifica | Falha o PR quando |
|---|---|---|
| Lint | `ruff check`, `ruff format --check`, ESLint, Prettier | Qualquer aviso |
| Tipos | `mypy --strict` nos módulos de domínio; `tsc --noEmit` | Erro de tipo |
| Testes | pytest (unidade, integração com PostgreSQL real, RLS, matriz de permissões); Vitest + Testing Library + axe | Teste falhando ou cobertura do domínio abaixo de 80% |
| Migrações | `alembic upgrade head` em banco vazio; `alembic check` (modelos e migrações em sincronia); `downgrade -1` e `upgrade` de novo; consulta de RLS da seção 6.13 | Migração quebrada, divergência ou tabela sem RLS |
| Contrato | `openapi-spec-validator`; OpenAPI gerado pelo FastAPI comparado ao `docs/api/openapi.yaml`; `oasdiff breaking` contra a `main` | Spec inválida, divergência, ou quebra de compatibilidade em `/v1` |
| Segredos | gitleaks no diff e no histórico; *push protection* do GitHub ligado | Qualquer segredo encontrado |
| Dependências | `pip-audit`, `npm audit --audit-level=high`, Dependabot semanal | Vulnerabilidade alta ou crítica sem exceção registrada |
| Imagens | Build multi-stage, usuário não root, Trivy | Vulnerabilidade crítica |

## 5.14 Observabilidade

- **Logs** estruturados em JSON (structlog), com `request_id`, `clinica_id`, `usuario_id`, rota, status e duração. **Nunca** corpo de requisição, nome de criança, CPF ou texto clínico: um filtro remove campos sensíveis conhecidos, e testes verificam que os logs de um fluxo completo não contêm os dados fictícios usados.
- **Métricas e traces** com OpenTelemetry, enviados ao CloudWatch e ao X-Ray **na própria região** sa-east-1. Ferramentas de erro em SaaS fora do Brasil ficam fora do MVP, para não criar transferência internacional sem necessidade.
- **Alarmes:** taxa de 5xx acima de 1% em 5 minutos; p95 acima de 800 ms; pico de logins falhos; aumento de respostas 403 `fora_da_equipe` (possível tentativa de acesso indevido); tarefas na fila de mortos; falha de backup; certificado perto de vencer.
- **Objetivos de serviço do piloto:** disponibilidade de 99,5% em horário comercial; p95 de leitura abaixo de 500 ms; registro de sessão confirmado em menos de 1 s.
- `GET /v1/saude` (vivo) e `GET /v1/saude/pronto` (banco acessível) para o balanceador. O Redis entra na verificação quando passar a ser usado.

## 5.15 Caminho de crescimento

| Fase | Sinal para mudar | O que muda |
|---|---|---|
| Piloto (1 a 3 clínicas) | — | 1 tarefa de API, 1 de worker, 1 de web; RDS pequena em uma zona, com PITR |
| Primeiras dezenas de clínicas | CPU da API acima de 60% ou p95 subindo | Auto scaling horizontal da API (sem estado, então basta subir tarefas); RDS Multi-AZ; PgBouncer/RDS Proxy |
| Centenas de clínicas | Leituras pesadas (painéis, indicadores) disputando com escrita | Réplica de leitura para painéis; particionar `auditoria` por mês; visões materializadas para indicadores |
| Cliente grande com exigência contratual | Pedido de banco dedicado | Mesmo código apontando para uma instância dedicada |
| Fila crescendo muito | Fila do Procrastinate afetando o banco | Migrar as tarefas para Celery ou SQS (a interface das tarefas fica no `nucleo`, então a troca é localizada) |

## 5.16 Aplicativo mobile

**Agora (MVP): PWA.** O portal dos responsáveis é instalável na tela inicial, funciona em qualquer celular, não depende de aprovação em lojas e não tem custo de conta de desenvolvedor. A web cobre os casos do MVP: ver agenda, evolução, relatórios e comunicados, e registrar observações. Notificações push na web funcionam no Android e, no iOS, para PWAs instaladas na tela inicial (iOS 16.4 ou superior).

**Depois (fase 3, se o piloto mostrar necessidade): React Native com Expo**, para responsáveis e profissionais. O que já fica pronto agora:

- a API é a mesma, versionada e documentada no `openapi.yaml`, e o cliente TypeScript gerado serve ao app;
- a autenticação aceita um modo para app nativo: refresh token guardado no Keychain (iOS) ou Keystore (Android), entregue no corpo da resposta em vez de cookie, com a mesma rotação;
- regras de negócio ficam na API, não no frontend, então nada precisa ser reescrito.

Sinais que justificariam o app nativo: responsáveis pedindo notificações confiáveis no iPhone; profissionais precisando registrar sessão sem conexão; baixa adesão ao PWA.

## 5.17 Registro de decisões (ADR)

Formato: contexto, decisão e consequências. Status de todas: **proposta**, aguardando aprovação do idealizador.

**ADR-001: Monólito modular em FastAPI.** *Contexto:* uma pessoa, domínio pequeno, Python como principal habilidade. *Decisão:* uma aplicação FastAPI com módulos e regras de dependência verificadas pelo `import-linter`. *Consequências:* implantação e depuração simples; um módulo pode ser extraído depois, se necessário.

**ADR-002: PostgreSQL compartilhado com Row-Level Security.** *Contexto:* muitas clínicas pequenas, dados sensíveis, uma pessoa operando. *Decisão:* `clinica_id` em toda tabela de clínica, RLS forçada, contexto por `set_config(..., true)`, FKs compostas. *Consequências:* isolamento no banco com custo de um banco só; exige checagem de RLS na CI para cada tabela nova.

**ADR-003: Autenticação própria.** *Contexto:* 2FA obrigatório só para a equipe, uma pessoa com vários vínculos, dados no Brasil. *Decisão:* Argon2id, JWT de 15 min, refresh com rotação em cookie `httpOnly`, TOTP. *Consequências:* controle total e custo zero; responsabilidade de seguir o ASVS e de usar bibliotecas consolidadas.

**ADR-004: Regra da equipe da criança na API.** *Contexto:* acesso clínico depende de perfil e de vínculo com a criança. *Decisão:* RLS isola a clínica; a regra de equipe fica numa *dependency* central, testada pela matriz de permissões. *Consequências:* regra fácil de evoluir; depende dos testes para não haver endpoint sem a checagem.

**ADR-005: Cifra de campos na aplicação.** *Contexto:* texto clínico livre e CPF são o que mais causaria dano num vazamento. *Decisão:* AES-256-GCM com chave por clínica protegida pelo KMS; índice cego para CPF. *Consequências:* dump do banco não revela o conteúdo; não há busca textual nesses campos.

**ADR-006: Histórico por gatilho e plano versionado.** *Contexto:* "histórico de alterações" sem depender da disciplina do código. *Decisão:* gatilho genérico com diferença campo a campo; versões explícitas só no plano terapêutico. *Consequências:* nenhuma alteração escapa do histórico; volume extra aceitável.

**ADR-007: Worker com Procrastinate.** *Contexto:* poucas tarefas, necessidade de consistência entre dado e tarefa; arq em modo de manutenção. *Decisão:* fila no PostgreSQL, tarefas com só identificadores, contexto de RLS no worker. *Consequências:* uma peça a menos para operar e tarefas transacionais; migração para Celery ou SQS prevista se o volume crescer.

**ADR-008: Upload e download direto com URL assinada.** *Decisão:* bucket privado, SSE-KMS, URLs de 5 minutos, verificação de hash antes de marcar o documento como disponível. *Consequências:* a API não trafega arquivos; todo acesso passa pela checagem de permissão e pela auditoria.

**ADR-009: PDF com WeasyPrint.** *Decisão:* HTML e CSS renderizados em Python no worker. *Consequências:* modelos de relatório fáceis de manter; sem navegador headless.

**ADR-010: Next.js com PWA agora, React Native depois.** *Decisão:* uma aplicação web responsiva com o portal instalável; app nativo só na fase 3, reaproveitando a API. *Consequências:* uma base de frontend no MVP; push no iOS só com a PWA instalada.

**ADR-011: AWS sa-east-1 com serviços gerenciados.** *Contexto:* dados de saúde de crianças, operação por uma pessoa. *Decisão:* ECS Fargate, RDS PostgreSQL com PITR, S3, KMS, SES, CloudWatch, todos em São Paulo; Terraform. *Consequências:* dados no Brasil, sem servidor para manter; custo maior que uma VM simples, compensado pelo tempo de operação poupado.

**ADR-012: Contrato REST com OpenAPI 3.1, erros RFC 9457 e paginação por cursor.** *Decisão:* `docs/api/openapi.yaml` é o contrato; a CI compara com o gerado pelo FastAPI. *Consequências:* frontend e futuro app usam um cliente gerado; quebras de contrato aparecem no PR.

**ADR-013: Recorrência semanal materializada.** *Decisão:* série com regra semanal; ocorrências gravadas em `agendamentos` e estendidas por tarefa diária. *Consequências:* cada ocorrência tem presença e falta próprias; indicadores simples.

**ADR-014: Observabilidade na região e sem dado pessoal em log.** *Decisão:* OpenTelemetry para CloudWatch e X-Ray em sa-east-1; filtro de campos sensíveis testado. *Consequências:* sem transferência internacional para monitoramento; ferramentas mais simples que um SaaS de erros.

**ADR-015: Monorepo.** *Decisão:* `backend/`, `frontend/`, `infra/` e `docs/` no mesmo repositório. *Consequências:* uma mudança de contrato vem com o backend e o frontend no mesmo PR; repositório único para o portfólio, como pede o requisito.

## 5.18 Pontos para decisão

| # | Ponto | Proposta |
|---|---|---|
| 1 | Hospedagem: ECS Fargate (proposto) ou uma VM com Docker Compose mais RDS, que é mais barata e mais simples para o piloto | Comparar custo mensal real na calculadora da AWS antes da etapa 1; a arquitetura funciona nos dois casos |
| 2 | Varredura de vírus nos uploads (laudos enviados por responsáveis ou digitalizados) | Avaliar uma tarefa no worker com ClamAV antes de marcar o documento como disponível |
| 3 | Ferramenta de erros (Sentry ou similar) | Só com hospedagem no Brasil ou análise de transferência internacional; no MVP, CloudWatch |
| 4 | Domínio e marca definitivos (`neurothay.example` nos documentos é ilustrativo) | Definir antes da homologação |
