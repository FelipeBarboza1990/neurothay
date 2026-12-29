# 11. Plano de desenvolvimento

O desenvolvimento é feito **um módulo por vez**. Cada etapa só termina quando cumpre os quatro critérios:
1. código com testes passando;
2. documentação atualizada;
3. versionamento verificado: commit, branch e pull request integrados à `main`;
4. rascunho do post do LinkedIn pronto para aprovação.

As estimativas assumem uma pessoa trabalhando cerca de 20 horas por semana. São hipóteses, e cada etapa é revista ao final da anterior.

## Fluxo de trabalho no Git

```mermaid
gitGraph
    commit id: "docs: planejamento"
    branch feature/fundacao
    commit id: "estrutura do monorepo"
    commit id: "CI"
    checkout main
    merge feature/fundacao
    branch feature/identidade-acesso
    commit id: "login + 2FA"
    commit id: "RLS + permissões"
    checkout main
    merge feature/identidade-acesso
```

- **`main`:** sempre estável e com a CI verde. Não recebe commits diretos depois da etapa 0.
- **Branches:**
  - `feature/<modulo>` para cada funcionalidade;
  - `fix/<descricao>` para cada correção;
  - `docs/<assunto>` para documentação.
- **Commits:** seguem o Conventional Commits em português, por exemplo `feat(plano): versiona o plano terapêutico` ou `fix(agenda): corrige conflito de sala em sessão recorrente`.
- **Pull requests:** cada branch entra na `main` por um PR, com checklist de testes, migrações, documentação e ausência de dados reais.
- **Tags:** `v0.1.0` para a fundação, `v0.5.0` para o MVP interno e `v1.0.0` para o piloto.

## Etapas

| # | Etapa | Entregas | Testes e critério de pronto | Post do LinkedIn | Estimativa |
|---|---|---|---|---|---|
| 0 | Planejamento | Documentos 00 a 11, protótipo visual, README | Revisão e aprovação do idealizador | Apresentação da ideia | concluída nesta etapa |
| 1 | Fundação (concluída) | Monorepo (`backend/`, `frontend/`, `infra/`); Docker Compose com Postgres, MinIO e Redis; FastAPI com health check; Next.js com o layout base e o design system do protótipo; CI no GitHub Actions (lint, tipos, testes, varredura de segredos) | CI verde; `docker compose up` sobe tudo | Planejamento e arquitetura | 2 semanas |
| 2 | Banco de dados (concluída) | Migrações Alembic do esquema do MVP, RLS e seeds fictícios | Testes automáticos de isolamento: a clínica A nunca vê dados da B | Desenvolvimento do banco de dados | 2 semanas |
| 3 | Identidade e acesso (concluída) | Login, 2FA TOTP, refresh token, convites, perfis, vínculo com a equipe da criança, auditoria | Testes da matriz de permissões (endpoint × perfil) | Construção da API | 2–3 semanas |
| 4 | Cadastro da criança (módulo 1) (concluída) | API e telas do perfil, responsáveis, consentimento | Testes de API e de componentes; acessibilidade verificada com axe | Desenvolvimento do frontend | 2–3 semanas |
| 5 | Profissionais e gestão (módulos 3 e 7, parte) (concluída) | Equipe, agenda, agendamentos recorrentes, faltas, dashboard da clínica | Testes de conflito de agenda e de recorrência | Dashboard administrativo | 3 semanas |
| 6 | Plano e evolução (módulos 2 e 4) (concluída) | Plano versionado, objetivos e metas, registro de sessão, painel de evolução, comparação entre períodos | Testes de cálculo de evolução e de versionamento | Cadastro e acompanhamento individual | 3–4 semanas |
| 7 | Portal dos responsáveis e relatórios (módulo 6) (concluída) | PWA dos pais, relatórios em PDF, liberação aos responsáveis, comunicados, atividades para casa | Testes de que o responsável só vê o que foi liberado | (entra no post de segurança) | 3 semanas |
| 8 | Segurança e LGPD | Exportação dos dados da criança, revogação de consentimento, retenção, backup com teste de restauração, revisão de segurança (OWASP ASVS nível 2) | Checklist ASVS; restauração testada | Segurança e LGPD | 2 semanas |
| 9 | MVP para piloto | Ambiente de homologação, guia de uso, demonstração com dados fictícios | Teste ponta a ponta dos fluxos principais (Playwright) | Apresentação do MVP | 1–2 semanas |
| 10 | IA de apoio (fase 2, módulo 5) | Resumo de evolução e objetivos para reavaliar, com aceite do profissional | Avaliação com profissionais; nenhum dado identificável enviado ao modelo | Integração com inteligência artificial | após o piloto |

O total até o MVP fica entre 20 e 25 semanas no ritmo assumido. Sequência dos posts: a etapa 7 não ganha post próprio porque os 10 posts pedidos já cobrem as outras etapas. A IA sai depois do MVP, conforme `04_mvp.md`.

## Padrões de qualidade, aplicados a partir da etapa 1

| Área | Ferramenta ou regra |
|---|---|
| Python | ruff (lint e formatação), mypy em modo estrito nos módulos de domínio, pytest com cobertura mínima de 80% no domínio |
| TypeScript | ESLint, Prettier, `tsc --noEmit`, Vitest com Testing Library, axe para acessibilidade |
| API | OpenAPI gerada pelo FastAPI e comparada ao contrato de `docs/api/openapi.yaml` |
| Banco | Toda mudança por migração Alembic; teste de RLS em cada tabela nova |
| Segurança | gitleaks na CI; dependabot; nenhum dado real fora de produção |
| Componentes | Componentes reutilizáveis no frontend (`frontend/components/ui`) seguindo o protótipo; nada de estilo inline solto |

## Riscos do plano

| Risco | Mitigação |
|---|---|
| Escopo crescer durante o desenvolvimento | Nada entra sem estar em `00_requisitos.md` ou sem aprovação registrada |
| Usar dados reais antes de a segurança estar pronta | O piloto só começa depois da etapa 8, com contrato de tratamento de dados assinado com a clínica |
| Pouco retorno de clínicas reais | Entrevistar clínicas durante as etapas 1 a 3 (ver `01_viabilidade_mercado.md`) |
| Regras de conselhos profissionais (CFP, CFFa, COFFITO) sobre prontuário | Revisão por advogado e por profissionais antes do piloto |
