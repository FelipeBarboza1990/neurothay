# 12. Ambiente local e acesso de demonstração

Referência para subir o NeuroThay na máquina de desenvolvimento e entrar com os usuários fictícios dos seeds. **Tudo aqui é só de desenvolvimento**: a senha e os segredos TOTP abaixo são públicos (estão no código dos seeds), os seeds recusam `NEUROTHAY_AMBIENTE=producao` e o CLI de códigos TOTP também.

## 12.1 Com Docker Compose (caminho recomendado)

```bash
cp infra/.env.example infra/.env                     # valores só de desenvolvimento
docker compose -f infra/docker-compose.yml up -d --build --wait
docker compose -f infra/docker-compose.yml --profile seeds run --rm seeds   # dados fictícios
```

| Serviço | Endereço |
|---|---|
| Frontend | http://localhost:3000 |
| API | http://localhost:8000/v1 (Swagger em http://localhost:8000/v1/docs) |
| Mailpit (e-mails de convite, de redefinição de senha e avisos de relatório e comunicado) | http://localhost:8025 |
| MinIO/Silo (bucket privado `neurothay-documentos`: PDFs dos relatórios) | console em http://localhost:9001 (API S3 em http://localhost:9000) |
| Worker | serviço `worker` (sem porta); logs: `docker compose -f infra/docker-compose.yml logs -f worker` |

- Volume do PostgreSQL criado antes da etapa 3 não tem os logins `neurothay_api_auth` e `neurothay_api_plataforma`: recrie com `docker compose -f infra/docker-compose.yml down --volumes`.
- A chave que assina os tokens é gerada a cada início da API (ambiente local): reiniciar a API desconecta todo mundo, e basta entrar de novo.
- Código TOTP no Compose: `docker compose -f infra/docker-compose.yml run --rm --no-deps api python -m neurothay.totp <email>`.

## 12.1.1 Windows sem Docker (script)

`infra/scripts/windows/iniciar-local.ps1` faz os passos da seção 12.2 sozinho. Ele cria um cluster próprio em `%LOCALAPPDATA%\NeuroThay` (porta 55433, autenticação `trust`, só local), aplica as migrações, cria os três logins, carrega os seeds, compila o frontend e abre API, worker (`NEUROTHAY_EMAIL_MODO=log`) e frontend em janelas próprias. Os PDFs dos relatórios ficam em `%LOCALAPPDATA%\NeuroThay\arquivos` e precisam das bibliotecas do WeasyPrint (seção 12.6): na primeira execução o script baixa essas bibliotecas sozinho (cerca de 45 MB, sem administrador). `parar-local.ps1` desliga tudo, e `codigo-totp.ps1 <email>` mostra o código TOTP atual. O guia para quem vai usar o sistema está em [`13_tutorial.md`](13_tutorial.md).

## 12.2 Sem Docker (backend direto na máquina)

Pré-requisitos: PostgreSQL 16 com um superusuário, [uv](https://docs.astral.sh/uv/) e Python 3.12 (o uv instala). Redis e Mailpit são opcionais.

1. Crie o banco e os três logins da aplicação (um por papel; troque as senhas):

   ```sql
   CREATE DATABASE neurothay;
   -- depois do passo 3 (a migração cria os papéis de grupo):
   CREATE ROLE neurothay_api LOGIN PASSWORD 'dev' IN ROLE neurothay_app;
   CREATE ROLE neurothay_api_auth LOGIN PASSWORD 'dev' IN ROLE neurothay_auth;
   CREATE ROLE neurothay_api_plataforma LOGIN PASSWORD 'dev' IN ROLE neurothay_plataforma;
   ```

2. `cp backend/.env.example backend/.env` e ajuste as URLs (`NEUROTHAY_BANCO_URL`, `..._AUTH`, `..._PLATAFORMA` e `..._MIGRACOES`). Sem Mailpit, descomente `NEUROTHAY_EMAIL_MODO=log`: o worker escreve cada e-mail, com o link, no próprio log (evento `email_registrado_no_log`).
3. Em `backend/`:

   ```bash
   uv sync
   uv run --env-file .env alembic upgrade head
   uv run --env-file .env python -m neurothay.seeds
   uv run uvicorn neurothay.main:criar_app --factory --env-file .env --port 8000
   uv run --env-file .env python -m neurothay.worker      # outro terminal
   ```

   **Windows:** o psycopg assíncrono não funciona no laço de eventos padrão do Windows; acrescente `--loop asyncio:SelectorEventLoop` ao comando do `uvicorn`. O worker e os seeds geram PDFs: veja a seção 12.6 (`WEASYPRINT_DLL_DIRECTORIES`).

4. Chaves fixas (opcional; evita perder as sessões a cada reinício): `uv run python -m neurothay.chaves` grava `.chaves/jwt-ed25519.pem` (fora do Git) e imprime as linhas `NEUROTHAY_JWT_CHAVE_PRIVADA`, `NEUROTHAY_CHAVE_TOTP` e `NEUROTHAY_CHAVE_CAMPOS` para o `.env`. **Atenção:** os seeds cifram os segredos TOTP e os campos `*_cifrado` (CPF, histórico de desenvolvimento, observações) com as mesmas chaves da API; se definir `NEUROTHAY_CHAVE_TOTP` ou `NEUROTHAY_CHAVE_CAMPOS`, rode os seeds com elas num banco novo.

## 12.3 Usuários de demonstração

Senha de todos: **`NeuroThay-dev-2026!`**

| Perfil | E-mail | Clínica | 2FA |
|---|---|---|---|
| Gestor | `renata@clinica-alfa.example` | Clínica Exemplo Alfa | TOTP ativo |
| Recepção | `lia@clinica-alfa.example` | Clínica Exemplo Alfa | TOTP ativo |
| Profissional (fonoaudiologia; equipe das três crianças da Alfa) | `ana@clinica-alfa.example` | Clínica Exemplo Alfa | TOTP ativo |
| Profissional (terapia ocupacional; só na equipe do Lucas F.) | `bruno@clinica-alfa.example` | Clínica Exemplo Alfa | TOTP ativo |
| Profissional **sem 2FA** (primeiro acesso: o login pede para configurar o autenticador) | `carla@clinica-alfa.example` | Clínica Exemplo Alfa | não configurado |
| Profissional em **duas clínicas** (o login mostra a escolha de contexto) | `fabio@clinica-alfa.example` | Alfa e Beta | TOTP ativo |
| Responsável (portal; representante legal do Lucas F.) | `mariana@clinica-alfa.example` | Clínica Exemplo Alfa | sem 2FA (opcional) |
| Gestor | `julia@clinica-beta.example` | Clínica Exemplo Beta | TOTP ativo |
| Recepção | `otavio@clinica-beta.example` | Clínica Exemplo Beta | TOTP ativo |
| Profissionais | `elisa@`, `diego@`, `gabriela@clinica-beta.example` | Clínica Exemplo Beta | TOTP ativo |
| Responsável | `patricia@clinica-beta.example` | Clínica Exemplo Beta | sem 2FA |
| Operadora da plataforma | `operador@neurothay.example` | (nenhuma: painel da plataforma) | TOTP ativo |

**Crianças de demonstração.** Alfa: Lucas F. (perfil clínico completo do protótipo: sensibilidades com "o que ajuda", interesses, adaptações, diagnóstico informado pela mãe, histórico de desenvolvimento; responsáveis Mariana F., representante legal, e Paulo F.), Helena M. e Sofia A. Beta: Davi R., Miguel T. e Alice B. Toda criança tem a mãe como representante legal e um consentimento `atendimento_e_prontuario` ativo (termo assinado digitalizado fictício); cada clínica tem os termos `atendimento_e_prontuario` e `portal_responsaveis` versão 1.0. O perfil clínico só abre para o profissional da equipe (Ana vê as três crianças da Alfa; Bruno, só o Lucas; gestor e recepção recebem 403). O registro de um consentimento novo pela clínica exige o termo assinado digitalizado (envio de documentos, etapa futura); listar e revogar já funcionam.

**Agenda de demonstração.** Além da série fixa terça/quinta às 14h do primeiro profissional (dezembro de 2026 e janeiro de 2027), cada carga dos seeds completa uma agenda **relativa à data em que roda**: semana passada, semana atual e próxima, de segunda a sábado (sábado só de manhã), às 8h, 9h, 11h e 15h, com a primeira criança atendida por todos os profissionais e as demais pelo primeiro; o passado tem realizados (com sessão finalizada até dois dias antes; os dos últimos dois dias ficam como **sessões a registrar** no Meu dia), faltas justificadas e não justificadas e cancelamentos; hoje e o futuro, `agendado`. Há também uma série semanal (segunda e quarta às 16h, primeira criança com o terceiro profissional: Carla na Alfa, Gabriela na Beta), salas extras (Sala 3 e Sala 4; na grade, cada profissional usa sempre a mesma sala), disponibilidade de cada profissional (segunda a sexta 8h–12h e 13h–18h, sábado 8h–12h) e um plano vigente da Helena M. (Alfa) e do Miguel T. (Beta) com a revisão vencida (aparece no dashboard e no Meu dia da Ana e da Elisa). Rodar de novo no mesmo dia não muda nada; num dia depois, só acrescenta as datas novas (`ON CONFLICT DO NOTHING`; o status gravado antes fica). Dashboard: `gestor` → `GET /v1/indicadores?de=...&ate=...`; Meu dia: `ana@clinica-alfa.example`.

**Plano e evolução de demonstração.** Cada clínica tem as áreas Comunicação, Autonomia, Interação social, Regulação sensorial e Motricidade, com habilidades em cada uma. A primeira criança (Lucas F. na Alfa, Davi R. na Beta) tem o plano versão 1 (vigente de 1º/6 a 30/11/2026, substituído) e a versão 2 (vigente desde 1º/12/2026): pedir ajuda (percentual, meta 80%), vestir camiseta (escala 0 a 4), iniciar interação com colega (frequência, meta 4 por sessão) e, só na versão 2, permanecer na atividade com sons do ambiente (escala 0 a 4: a linha começa em dezembro). Cada carga também completa um **histórico relativo à data em que roda**: atendimentos às 17h dos últimos ~6 meses (a partir de 1º/6/2026) até 8 dias antes, terça com o primeiro profissional (Ana na Alfa) e quinta com o segundo (Bruno na Alfa), com faltas e cancelamentos ocasionais, sessão finalizada com medidas que melhoram aos poucos (com oscilação) e uma observação de cada profissional por mês. Para ver: entre como Ana, abra Pacientes > Lucas F. > Evolução; o Meu dia dela tem sessões a registrar (atendimentos dos últimos dois dias da agenda relativa). Os dias da série fixa de dezembro/janeiro ficam fora do histórico (já têm sessão com medida: sem dois pontos no mesmo dia). Tudo determinístico por data e idempotente (`ON CONFLICT DO NOTHING`). **Banco semeado por uma versão anterior** (até a etapa 5): a carga não mexe no que existe; o plano já publicado não ganha os objetivos novos (o gatilho do plano fechado não deixa, e criar uma versão nova mudaria dados do usuário), então o histórico entra só com as medidas dos objetivos que existem (pedir e vestir), e as áreas e habilidades novas só aparecem num banco novo.

Com um único vínculo, o login vai direto para a clínica; o Fábio escolhe entre Alfa e Beta. A Carla, ao configurar o 2FA, recebe os 10 códigos de recuperação; depois disso o banco guarda o 2FA dela (para repetir o primeiro acesso, recarregue os seeds num banco novo).

## 12.4 Códigos TOTP

Os usuários com 2FA ativo nos seeds têm um segredo **determinístico**, derivado do e-mail (`base32(sha256("neurothay-seed-totp:" + email))`, 32 primeiros caracteres; SHA-1, 6 dígitos, 30 segundos, o padrão dos apps autenticadores). Duas formas de obter o código:

- **CLI de desenvolvimento** (em `backend/`): `uv run python -m neurothay.totp renata@clinica-alfa.example` imprime o código atual na saída padrão e, na saída de erro, o segredo e quantos segundos o código ainda vale. Não acessa o banco e recusa e-mails que não sejam dos seeds.
- **App autenticador** (Google Authenticator, Aegis, 1Password...): cadastre manualmente o segredo de cada usuário. A lista com os segredos aparece no fim da saída de `python -m neurothay.seeds`.

Cada código vale uma vez: para entrar duas vezes no mesmo intervalo de 30 segundos com o mesmo usuário, espere o próximo código.

## 12.5 Situações comuns

| Situação | O que acontece | O que fazer |
|---|---|---|
| Muitos logins seguidos do mesmo e-mail | 429 `limite_excedido` (5 por minuto por IP e e-mail) | Esperar o `Retry-After`; ou reiniciar a API sem Redis (contadores em memória) |
| 5 senhas ou códigos errados | Conta bloqueada por 1, 2, 4... minutos; a resposta é a mesma de senha errada | Esperar; ou recarregar os seeds num banco novo |
| Convite ou redefinição de senha | O link chega ao Mailpit (http://localhost:8025) ou, com `NEUROTHAY_EMAIL_MODO=log`, ao log do worker | O worker precisa estar rodando |
| 401 depois de reiniciar a API | A chave JWT efêmera mudou | Entrar de novo (ou fixar a chave, seção 12.2, passo 4) |
| Relatório finalizado sem PDF (`pdf_disponivel` falso por muito tempo) | O worker não está rodando ou não acha as bibliotecas do WeasyPrint (erro `cannot load library` no log do worker) | Ligar o worker; no Windows, seção 12.6 |
| Seeds avisam "PDF do relatório de demonstração não gerado" | Bibliotecas do WeasyPrint indisponíveis quando os seeds rodaram | Instalar (seção 12.6) e rodar os seeds de novo: só o PDF é gerado |

## 12.6 Arquivos e PDFs dos relatórios

O PDF do relatório é gerado pelo worker com o WeasyPrint (HTML e CSS para PDF, gráficos SVG do matplotlib) e gravado no armazenamento de arquivos, na chave `clinicas/<clinica_id>/<uuid>` (nunca o nome do arquivo ou da criança). O download é sempre uma URL temporária de 5 minutos, emitida só depois da checagem de permissão e da auditoria.

| Variável | Padrão | Para quê |
|---|---|---|
| `NEUROTHAY_ARMAZENAMENTO` | `local` | `s3` (Compose, homologação e produção; obrigatório fora de local/teste) ou `local` (pasta em disco) |
| `NEUROTHAY_ARMAZENAMENTO_DIR` | `%LOCALAPPDATA%\NeuroThay\arquivos` (fora do Windows, `~/.local/share/neurothay/arquivos`) | Pasta do armazenamento local |
| `NEUROTHAY_API_URL_PUBLICA` | `http://localhost:8000` | Base das URLs de download do armazenamento local (`GET /v1/arquivos/{token}`, token HMAC de 5 minutos) |
| `NEUROTHAY_URL_ASSINADA_SEGUNDOS` | `300` | Validade das URLs de download |
| `NEUROTHAY_S3_BUCKET` | (nenhum) | Bucket privado (obrigatório com `s3`) |
| `NEUROTHAY_S3_ENDPOINT` / `NEUROTHAY_S3_ENDPOINT_PUBLICO` | (AWS) | Endpoint usado pela API e pelo worker (`http://minio:9000` no Compose) e o que vai nas URLs assinadas, alcançável pelo navegador (`http://localhost:9000`) |
| `NEUROTHAY_S3_REGIAO` | `sa-east-1` | Região da assinatura |
| `NEUROTHAY_S3_CHAVE_ACESSO` / `NEUROTHAY_S3_CHAVE_SECRETA` | (credencial do ambiente) | Só no MinIO local; na AWS vale o papel da tarefa |

**Bibliotecas nativas do WeasyPrint.** O WeasyPrint usa Pango, HarfBuzz e fontconfig. Na imagem Docker e na CI elas vêm do `apt` (`libpango-1.0-0`, `libpangoft2-1.0-0`, `libharfbuzz-subset0`, fontes DejaVu). No Windows, sem administrador e sem instalar o MSYS2:

```powershell
powershell -ExecutionPolicy Bypass -File infra\scripts\windows\instalar-gtk.ps1
$env:WEASYPRINT_DLL_DIRECTORIES = "$env:LOCALAPPDATA\NeuroThay\gtk\ucrt64\bin"   # no terminal do worker e dos seeds
```

O script lê o índice do repositório UCRT64 do MSYS2, baixa o pacote do Pango e as dependências (27 pacotes), confere o SHA-256 de cada um e extrai só as DLLs e a configuração do fontconfig em `%LOCALAPPDATA%\NeuroThay\gtk` com o `tar.exe` do próprio Windows. O `iniciar-local.ps1` procura as DLLs em `-GtkBin`, `NEUROTHAY_GTK_BIN`, nessa pasta e em `C:\msys64\ucrt64\bin` (MSYS2 instalado), roda o script quando não acha nada e define `WEASYPRINT_DLL_DIRECTORIES` para o worker e os seeds. A API não precisa das DLLs (só o worker gera PDFs).

**Seeds.** O relatório liberado de demonstração (dezembro de 2026, Lucas F. e Davi R.) tem o PDF gerado na hora, pelo mesmo código do worker, e gravado no armazenamento configurado; sem as bibliotecas do WeasyPrint os seeds avisam e seguem (rodar de novo gera só o PDF). Há também um rascunho do último trimestre do mesmo autor, com a estrutura sugerida.
