# NeuroThay

> O nome NeuroThay substituiu o provisório "NeuroCare", que tinha conflito de marca ([análise](docs/01_viabilidade_mercado.md#6-nome-verificação-de-neurocare)). Antes de registrar a marca, ainda falta a busca de anterioridade no INPI.

Plataforma SaaS para clínicas multidisciplinares que atendem crianças atípicas e neurodivergentes. Cada criança tem um perfil, um plano terapêutico e um acompanhamento próprios, compartilhados entre os profissionais da equipe e com a família.

O projeto nasce da experiência do idealizador como pai de uma criança autista. Cada criança tem necessidades, habilidades e ritmo de desenvolvimento diferentes, e o software precisa tratar cada uma assim.

![Protótipo do NeuroThay: dashboard da clínica, evolução da criança e portal dos pais](docs/img/capa_linkedin.png)

**Status:** as etapas 1 a 7 estão concluídas: fundação, banco de dados, identidade e acesso, cadastro da criança, profissionais e agenda, plano e evolução, e portal dos responsáveis e relatórios. Já funcionam o portal dos pais instalável no celular (sem guardar dados no aparelho), os relatórios em PDF liberados à família, as atividades para casa, os comunicados, o plano terapêutico versionado com objetivos e metas, o registro de sessão com uma medida por objetivo, o painel de evolução com comparação entre períodos, a agenda com sessões avulsas e séries semanais com checagem de conflito, as faltas com justificativa, o cadastro de profissionais e salas, o dashboard da clínica, o "Meu dia" do profissional, o login com verificação em duas etapas, os convites, a troca de clínica e de perfil, as permissões por perfil e pela equipe da criança, a auditoria, a gestão da equipe e das clínicas e o cadastro da criança, com perfil clínico, família, termos e consentimentos. Dados sensíveis como o CPF ficam cifrados no banco, que isola as clínicas e tem essa separação testada tabela por tabela. A próxima etapa é segurança e LGPD ([plano](docs/11_plano_desenvolvimento.md)). Todas as imagens e exemplos usam **dados fictícios**.

**Como usar:** veja o [tutorial](docs/13_tutorial.md). No Windows sem Docker, um comando liga tudo: `powershell -ExecutionPolicy Bypass -File infra\scripts\windows\iniciar-local.ps1`.

## O que o produto faz

| Módulo | Resumo | Fase |
|---|---|---|
| Cadastro da criança | Responsáveis legais, diagnósticos com a fonte, comunicação, sensibilidades sensoriais, interesses, adaptações, histórico | MVP |
| Plano terapêutico individualizado | Objetivos por área, metas de curto, médio e longo prazo, estratégias, adaptações, revisão periódica, com versões | MVP |
| Profissionais e permissões | Perfis por função e acesso clínico só para quem é da equipe da criança | MVP |
| Evolução | Registro de sessão com medida por objetivo, gráficos por objetivo e habilidade, frequência, comparação entre períodos | MVP |
| Gestão da clínica | Agenda, sessões recorrentes, faltas, pacientes, equipe e indicadores básicos | MVP (financeiro na fase 2) |
| Portal dos responsáveis | Agenda, evolução e relatórios liberados, comunicados, atividades para casa e observações dos pais (PWA) | MVP |
| IA de apoio | Resumos, tendências, rascunho de relatório e objetivos para reavaliar, sempre com revisão do profissional | Fase 2 |

O sistema **não** faz diagnóstico nem prescreve tratamento. A IA, quando chegar, apenas sugere, e o profissional decide.

## Stack

| Camada | Tecnologia | Por quê |
|---|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 | API tipada, documentação OpenAPI automática e testes simples com pytest |
| Banco | PostgreSQL 16 com Row-Level Security | Isolamento entre clínicas garantido pelo próprio banco, não só pelo código |
| Filas | Procrastinate (fila no PostgreSQL) | A tarefa entra na mesma transação do dado: um relatório finalizado sempre ganha o seu PDF |
| Frontend | Next.js, TypeScript, Tailwind, componentes acessíveis (Radix/shadcn) | Interface responsiva e componentes reutilizáveis; portal dos pais como PWA |
| Arquivos | Armazenamento compatível com S3, criptografado, com links temporários | Documentos clínicos nunca ficam públicos |
| Infraestrutura | Docker Compose no desenvolvimento; nuvem em região brasileira na produção | Dados de saúde de crianças armazenados no Brasil |

Detalhes e alternativas avaliadas: [`docs/05_arquitetura.md`](docs/05_arquitetura.md).

## Documentação do planejamento

| Etapa | Documento |
|---|---|
| Requisitos aprovados | [`00_requisitos.md`](docs/00_requisitos.md) |
| 1–3. Viabilidade, mercado, concorrentes e funcionalidades essenciais | [`01_viabilidade_mercado.md`](docs/01_viabilidade_mercado.md) |
| 4. MVP | [`04_mvp.md`](docs/04_mvp.md) |
| 5. Arquitetura | [`05_arquitetura.md`](docs/05_arquitetura.md) |
| 6. Banco de dados | [`06_banco_de_dados.md`](docs/06_banco_de_dados.md) · [`banco/schema.sql`](docs/banco/schema.sql) · [`banco/teste_rls.sql`](docs/banco/teste_rls.sql) |
| 7. API | [`07_api.md`](docs/07_api.md) · [`api/openapi.yaml`](docs/api/openapi.yaml) |
| 8. Mapa de navegação | [`08_mapa_navegacao.md`](docs/08_mapa_navegacao.md) |
| Segurança e LGPD | [`09_seguranca_lgpd.md`](docs/09_seguranca_lgpd.md) |
| 9. Protótipo visual | [`10_prototipo.md`](docs/10_prototipo.md) · [`prototipo/`](prototipo/) |
| 10. Plano de desenvolvimento | [`11_plano_desenvolvimento.md`](docs/11_plano_desenvolvimento.md) |
| Ambiente local e usuários de demonstração | [`12_ambiente_local.md`](docs/12_ambiente_local.md) |
| Tutorial de uso | [`13_tutorial.md`](docs/13_tutorial.md) |

## O que já foi verificado

- **Migração inicial (`backend/migrations/`):** cria o mesmo banco descrito em `docs/banco/schema.sql`. Comparei o esquema migrado com o do documento, e eles são idênticos: 46 tabelas, 60 políticas de RLS, 129 chaves estrangeiras e 75 gatilhos. O ciclo `upgrade` → `downgrade` → `upgrade` funciona, e o `alembic check` não encontra diferença entre os modelos e o banco.
- **Isolamento entre clínicas:** o `docs/banco/teste_rls.sql` passa nas 14 verificações sobre o banco migrado. Além disso, há um teste automático para **cada uma das 39 tabelas de clínica**. Conectada como clínica A, a API não lê, não altera e não insere dados da clínica B, e sem a clínica definida nada fica visível.
- **Contrato da API:** o `docs/api/openapi.yaml` é válido no `openapi-spec-validator`, com 137 operações, cada uma com os perfis autorizados.

### Como reproduzir

```bash
cd backend
export NEUROTHAY_BANCO_URL_MIGRACOES=postgresql+psycopg://<dono>@localhost:5432/neurothay
uv run alembic upgrade head && uv run alembic check
uv run python -m neurothay.seeds          # dados fictícios (2 clínicas)
cd .. && infra/scripts/verificar-migracoes.sh   # banco temporário: migração + 14 verificações de RLS
uvx openapi-spec-validator docs/api/openapi.yaml
```

## Protótipo navegável

**Demonstração online:** https://felipebarboza1990.github.io/neurothay/ (o acesso de demonstração é fornecido sob solicitação).

O protótipo é feito só com HTML, CSS e um pouco de JavaScript, sem instalação; localmente, basta abrir `prototipo/index.html`. Ele tem:
- login com 2FA e um perfil para cada tipo de usuário: gestor, recepção, profissional e responsável;
- dashboard da clínica;
- "Meu dia" do terapeuta;
- perfil da criança com abas e painel de evolução;
- registro de sessão, agenda e relatórios;
- o portal dos pais, pensado para celular.

O login da demonstração é simulado no navegador e não substitui a autenticação real da API. Mais detalhes em [`docs/10_prototipo.md`](docs/10_prototipo.md).

## Como executar

### Windows sem Docker

Com o PostgreSQL 16, o uv e o Node.js 24 instalados, um comando liga o banco, a API, o worker e o site; outro desliga tudo:

```powershell
powershell -ExecutionPolicy Bypass -File infra\scripts\windows\iniciar-local.ps1
powershell -ExecutionPolicy Bypass -File infra\scripts\windows\parar-local.ps1
```

O passo a passo, os usuários de demonstração e como obter o código de verificação estão no [tutorial](docs/13_tutorial.md).

### Tudo com Docker (recomendado)

```bash
cp infra/.env.example infra/.env
docker compose -f infra/docker-compose.yml up -d --build --wait     # aplica as migrações antes da API subir
docker compose -f infra/docker-compose.yml --profile seeds run --rm seeds   # opcional: dados fictícios
```

Se você subiu o ambiente antes da etapa 2, rode uma vez `docker compose -f infra/docker-compose.yml down --volumes`. Assim o banco é recriado com o login da API.

| Serviço | Endereço local |
|---|---|
| Frontend | http://localhost:3000 |
| API | http://localhost:8000/v1/saude · documentação em http://localhost:8000/v1/docs |
| E-mails capturados (Mailpit) | http://localhost:8025 |
| Armazenamento S3 (console) | http://localhost:9001 |
| PostgreSQL · Redis | localhost:5432 · localhost:6379 |

As portas só ficam acessíveis no próprio computador (127.0.0.1). Para parar e apagar os volumes: `docker compose -f infra/docker-compose.yml down -v`.

### Sem Docker

Para isso você precisa de Python 3.12 com [uv](https://docs.astral.sh/uv/), Node.js 24 e um PostgreSQL 16 rodando.

```bash
# API
cd backend
cp .env.example .env            # NEUROTHAY_BANCO_URL = login da API; NEUROTHAY_BANCO_URL_MIGRACOES = dono do esquema
uv sync
uv run alembic upgrade head     # usa a URL de migrações
uv run uvicorn neurothay.main:criar_app --factory --reload --env-file .env

# Frontend (outro terminal)
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

### Verificações (as mesmas da CI)

| Onde | Comandos |
|---|---|
| `backend/` | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` · `uv run lint-imports` · `uv run pytest` |
| `frontend/` | `npm run lint` · `npm run format:check` · `npm run typecheck` · `npm test` · `npm run build` |
| raiz | `uvx openapi-spec-validator docs/api/openapi.yaml` · `infra/scripts/verificar-migracoes.sh` |

A CI (`.github/workflows/ci.yml`) roda os jobs abaixo em todo pull request:
- **backend e frontend:** lint, tipos, testes e build;
- **migrações:** `alembic upgrade`, `check` e `downgrade` no `postgres:16`, mais as 14 verificações de isolamento sobre o banco migrado;
- **contrato:** validação da API;
- **segredos:** gitleaks em todo o histórico;
- **dependências:** pip-audit e npm audit;
- **compose:** sobe o ambiente inteiro e testa a API e o frontend.

## Estrutura do repositório

```
backend/     API FastAPI (src/neurothay: nucleo/, modulos/) e testes
frontend/    aplicação Next.js: app/ (rotas), components/ui (design system), components/casca
infra/       Docker Compose, Dockerfiles e scripts de verificação
docs/        planejamento, decisões, esquema do banco e contrato da API
prototipo/   protótipo visual navegável (publicado no GitHub Pages)
```

## Regras do repositório

- **Dados:** nenhum dado real de paciente, em nenhum lugar. Seeds, testes e imagens usam apenas dados fictícios.
- **Segredos:** nenhuma senha, token ou chave no Git. Configuração via `.env`, que fica fora do versionamento, e `.env.example`.
- **Branches:**
  - `feature/<modulo>` para funcionalidades;
  - `fix/<descricao>` para correções;
  - `docs/<assunto>` para documentação.
- **Commits:** Conventional Commits em português.
- **Escopo:** funcionalidades novas só entram depois de aprovadas em [`docs/00_requisitos.md`](docs/00_requisitos.md).

## Licença

Todos os direitos reservados. O código está público para fins de portfólio e avaliação; o uso, a cópia ou a distribuição exigem autorização do autor.

## Autor

**Felipe Barboza** · [LinkedIn](https://www.linkedin.com/in/felipe-barboza) · [GitHub](https://github.com/FelipeBarboza1990)
