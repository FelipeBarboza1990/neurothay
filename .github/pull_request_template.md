## O que muda

<!-- Resumo em 2 ou 3 frases. Link para a issue ou etapa do plano (docs/11_plano_desenvolvimento.md). -->

## Como foi verificado

<!-- Comandos executados e resultado (ex.: uv run pytest, npm test, docker compose up --wait). -->

## Checklist

- [ ] **Testes:** novos ou ajustados para o que mudou, e a CI está verde.
- [ ] **Migrações:** mudança de banco feita por migração Alembic, com teste de RLS para tabela nova (ou não se aplica).
- [ ] **Documentação:** `docs/` e `docs/api/openapi.yaml` atualizados quando o comportamento ou o contrato mudou.
- [ ] **Sem dados reais:** nenhum dado de criança, família ou clínica real em código, testes, seeds, logs, prints ou capturas de tela; só dados fictícios.
- [ ] **Sem segredos:** nenhuma senha, token ou chave versionada; só `.env.example` com valores de desenvolvimento.
