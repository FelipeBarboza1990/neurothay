# 13. Tutorial: como usar o NeuroThay

Este guia mostra como ligar o NeuroThay no seu computador e usar tudo o que já está pronto:
- o login com verificação em duas etapas e os perfis de acesso;
- a gestão da equipe e das clínicas;
- o cadastro da criança, com perfil, família, consentimentos e equipe;
- profissionais, agenda, dashboard da clínica e "Meu dia";
- plano terapêutico, registro de sessão e painel de evolução da criança;
- relatórios em PDF, atividades para casa, comunicados e o portal dos pais (instalável no celular).

**Todos os dados são fictícios.**

> **Duas coisas diferentes com o mesmo nome:**
> - O **protótipo online** (https://felipebarboza1990.github.io/neurothay/) mostra todas as telas planejadas, com dados de mentira e um login simulado. Serve para apresentar a ideia.
> - O **sistema de verdade** (este tutorial) roda no seu computador. Ele tem banco de dados, API e login real, mas só as partes já construídas (etapas 1 a 7). As telas que ainda não existem aparecem como "em breve".

## 1. Ligar o sistema

### No Windows, sem Docker (um comando)

Você precisa de três programas instalados:

| Programa | Para quê | Onde obter |
|---|---|---|
| PostgreSQL 16 | Banco de dados | https://www.postgresql.org/download/windows/ (o instalador cria `C:\Program Files\PostgreSQL\16\bin`) |
| uv | Roda o Python da API | https://docs.astral.sh/uv/ |
| Node.js 24 | Roda o site | https://nodejs.org/ |

Na pasta do projeto, abra o PowerShell e rode:

```powershell
powershell -ExecutionPolicy Bypass -File infra\scripts\windows\iniciar-local.ps1
```

- Se o PostgreSQL estiver em outra pasta, acrescente `-PgBin "C:\caminho\para\bin"`.
- **Na primeira vez** o comando leva alguns minutos: ele cria um banco próprio em `%LOCALAPPDATA%\NeuroThay`, instala as dependências, aplica as migrações e carrega os dados fictícios. Nas vezes seguintes, só religa tudo.
- **Bibliotecas do PDF:** se ainda não estiverem instaladas, ele baixa sozinho, sem pedir permissão de administrador, as bibliotecas usadas para gerar os PDFs (cerca de 44 MB, para `%LOCALAPPDATA%\NeuroThay\gtk`). Se você já tem o MSYS2, ele usa `C:\msys64\ucrt64\bin`. Para outra pasta, use `-GtkBin "C:\...\bin"`.
- Os arquivos gerados (PDFs dos relatórios) ficam em `%LOCALAPPDATA%\NeuroThay\arquivos`.
- **Três janelas** se abrem: **API**, **worker** (e-mails e PDFs) e **frontend**. Deixe-as abertas enquanto usa o sistema. O navegador abre sozinho em http://localhost:3000/login.

Para desligar:

```powershell
powershell -ExecutionPolicy Bypass -File infra\scripts\windows\parar-local.ps1
```

Os dados continuam guardados. Para recomeçar do zero, desligue e apague a pasta `%LOCALAPPDATA%\NeuroThay`.

### Com Docker (qualquer sistema)

```bash
cp infra/.env.example infra/.env
docker compose -f infra/docker-compose.yml up -d --build --wait
docker compose -f infra/docker-compose.yml --profile seeds run --rm seeds
```

O site fica em http://localhost:3000 e os e-mails aparecem no Mailpit, em http://localhost:8025. Mais detalhes em [`12_ambiente_local.md`](12_ambiente_local.md).

## 2. Usuários de demonstração

A senha de todos é **`NeuroThay-dev-2026!`**.

| Quem | E-mail | O que vê ao entrar |
|---|---|---|
| Renata, **gestora** da Clínica Alfa | `renata@clinica-alfa.example` | Dashboard e **Equipe** |
| Lia, **recepção** | `lia@clinica-alfa.example` | Agenda |
| Ana, **fonoaudióloga** | `ana@clinica-alfa.example` | Meu dia |
| Carla, profissional **no primeiro acesso** | `carla@clinica-alfa.example` | Configuração do autenticador |
| Fábio, profissional **em duas clínicas** | `fabio@clinica-alfa.example` | Escolha entre a Clínica Alfa e a Beta |
| Mariana, **mãe** do Lucas F. (responsável) | `mariana@clinica-alfa.example` | Portal dos pais, **sem código** |
| Julia, **gestora** da Clínica Beta | `julia@clinica-beta.example` | Dashboard e Equipe da Beta |
| **Operadora da plataforma** | `operador@neurothay.example` | Clínicas clientes |

A lista completa está em [`12_ambiente_local.md`](12_ambiente_local.md), seção 12.3.

## 3. O código de verificação (2FA)

Gestor, recepção, profissional e operadora precisam de um **código de 6 dígitos** depois da senha. Responsáveis não precisam. Há duas formas de obter o código:

1. **Pelo script, o jeito mais rápido.** Em outro PowerShell, na pasta do projeto, rode:

   ```powershell
   powershell -ExecutionPolicy Bypass -File infra\scripts\windows\codigo-totp.ps1 renata@clinica-alfa.example
   ```

   A primeira linha mostra o código, que vale por 30 segundos.
2. **Pelo celular, como seria na clínica.** No Google Authenticator, Microsoft Authenticator ou Aegis, escolha "inserir chave de configuração". Digite o segredo que o mesmo script mostra na segunda linha (`segredo XXXX...`). O app passa a gerar os códigos da conta.

Cada código só vale **uma vez**. Para entrar de novo com o mesmo usuário no mesmo intervalo de 30 segundos, espere o próximo código.

## 4. Roteiro de uso

### 4.1 Entrar como gestora e cuidar da equipe
1. Entre com `renata@clinica-alfa.example`, a senha e o código.
2. Clique em **Equipe** no menu.
3. **Convidar:** informe o e-mail e o perfil e clique em **Enviar convite**. Para convidar um profissional, escolha o nome dele na lista: o cadastro do profissional na clínica precisa existir antes. Para convidar um responsável, use a aba **Família** do perfil da criança (seção 4.8). O convite aparece em **Convites pendentes**, onde também pode ser **revogado**.
4. **Suspender** um funcionário corta o acesso dele **na hora**, mesmo que ele esteja com o sistema aberto. **Reativar** devolve o acesso.

### 4.2 Aceitar um convite
1. A janela **worker** mostra o e-mail do convite com o link. No Docker, o e-mail aparece no Mailpit.
2. Abra o link `http://localhost:3000/convite?token=...`.
3. Crie a senha, com no mínimo 12 caracteres. Para a equipe da clínica, configure o autenticador lendo o QR code com o celular.
4. Guarde os **10 códigos de recuperação**. Cada um substitui o código do celular uma vez, se o aparelho for perdido.

### 4.3 Primeiro acesso de um profissional (Carla)
Entre com `carla@clinica-alfa.example`. Como ela ainda não tem autenticador, o sistema mostra o QR code. Leia com o celular, digite o código gerado, confirme que guardou os códigos de recuperação e pronto: ela cai em "Meu dia".

### 4.4 Profissional em duas clínicas (Fábio)
Depois do código, o Fábio escolhe em qual clínica e com qual perfil vai trabalhar. Para trocar depois, use o seletor no menu lateral, sem precisar sair. Os dados de uma clínica **nunca** aparecem na outra.

### 4.5 Portal dos pais (Mariana)
1. Entre com `mariana@clinica-alfa.example` e a senha, sem código. Ela vê só os próprios filhos (Lucas F.). Se tiver mais de um, aparece um seletor.
2. As telas do portal:
   - **Início:** próximas sessões, comunicados e novidades;
   - **Agenda:** as sessões da criança;
   - **Evolução:** só os objetivos que a equipe marcou como visíveis para a família;
   - **Relatórios:** só os relatórios liberados, para baixar em PDF;
   - **Atividades para casa**;
   - **Comunicados:** podem ser marcados como lidos;
   - **Observações para a equipe:** dá para retirar uma observação enviada.
3. **Instalar no celular:** no navegador do celular, use "Adicionar à tela inicial". O portal **não guarda dados da criança no aparelho**: sem internet, aparece só um aviso. Isso protege a família que divide o celular.
4. Para sair, clique em **Mais** e depois em **Sair**.

### 4.6 Operadora da plataforma
1. Entre com `operador@neurothay.example`.
2. Em **Nova clínica**, informe o nome e o e-mail do primeiro gestor e clique em **Criar clínica e convidar gestor**. O link do convite aparece na janela **worker**.
3. **Alterar situação** suspende ou reativa uma clínica. A operadora **não tem acesso** a nenhum dado de criança: isso é garantido pelo próprio banco.

### 4.7 Esqueci minha senha
Na tela de login, clique em **Esqueci minha senha** e informe o e-mail. O link de redefinição aparece na janela **worker** (ou no Mailpit). A resposta na tela é sempre a mesma, exista ou não o e-mail; isso impede alguém de descobrir quem tem conta.

### 4.8 Cadastrar uma criança (recepção ou gestora)
1. Entre como `lia@clinica-alfa.example` (recepção) e clique em **Pacientes**.
2. **Nova criança:** preencha os dados pessoais e salve. O perfil dela abre em seguida.
3. Na aba **Família**:
   - **Inclua um responsável** e marque se ele é o **representante legal** e se pode acessar o **portal**.
   - Com o responsável cadastrado, use **Convidar para o portal**. O link aparece na janela **worker**.
4. Na aba **Equipe** (gestora), clique em **Incluir profissional**, busque pelo nome ou pela profissão e escolha da lista.
5. A recepção e a gestora veem **só os dados administrativos**. Nenhuma informação clínica aparece para elas, nem por trás da tela.

### 4.9 Perfil clínico (profissional da equipe)
1. Entre como `bruno@clinica-alfa.example` e abra **Pacientes** e depois **Lucas F.**
2. No topo fica fixo o **alerta sensorial** e o "**O que ajuda**", como no protótipo.
3. Em **Visão geral**, edite o perfil clínico:
   - diagnósticos, com a fonte (informado pelo responsável ou registrado por profissional);
   - nível de suporte, comunicação, sensibilidades sensoriais, interesses, adaptações e histórico de desenvolvimento.
4. Se outra pessoa salvou o perfil enquanto você editava, o sistema avisa em vez de apagar a mudança dela.
5. **Teste de bloqueio:** com um profissional **fora da equipe** de uma criança, o perfil mostra "Sem acesso a esta criança".

### 4.10 Termos e consentimentos
1. **Termos (gestora):** em **Configurações** e depois **Termos**, publique uma nova versão de um termo de consentimento. A versão anterior passa a aparecer como substituída.
2. **Consentimentos (aba da criança):** mostra quais termos cada responsável aceitou. É possível **revogar** em nome do representante legal, informando o motivo.
3. **Registrar um consentimento novo ainda está desabilitado.** A lei pede o **termo assinado digitalizado** como prova. O envio de documentos e o aceite eletrônico pelos pais no portal chegam na etapa 8. As crianças de demonstração já têm consentimento registrado.

Dados como o CPF e o histórico de desenvolvimento ficam **cifrados no banco**: quem tiver acesso direto ao banco não consegue lê-los. As telas mostram só os últimos dígitos do CPF.

### 4.11 Profissionais (gestora)
1. Entre como `renata@clinica-alfa.example` e clique em **Profissionais**.
2. **Novo profissional:** informe a profissão, o conselho e o número de registro. Depois de salvar, o sistema oferece **Convidar para o sistema**.
3. **Horários:** defina os dias e as faixas de atendimento de cada profissional. Recepção e gestora editam os de todos; o profissional, só os próprios.

### 4.12 Agenda (recepção e gestora)
1. Entre como `lia@clinica-alfa.example` e abra a **Agenda**. A semana aparece por **profissional** ou por **sala**. No celular, a visão abre por dia.
2. **Novo agendamento:**
   - **Avulso:** uma sessão única.
   - **Série semanal:** a mesma sessão toda semana. O sistema cria 12 semanas à frente e lista as datas que ficaram de fora por conflito.
3. **Conflito:** tente marcar uma sessão numa sala ou com um profissional já ocupados no mesmo horário. O sistema recusa e mostra qual horário está ocupado. Horários que só se encostam (uma sessão termina às 9h e outra começa às 9h) não são conflito.
4. Clique numa sessão para:
   - **registrar presença:** só depois do horário de início;
   - **registrar falta:** justificada ou não; a justificada pede o motivo;
   - **cancelar:** pede o motivo;
   - **remarcar** a sessão;
   - **encerrar a série:** cancela só as sessões futuras.
5. Todos os horários aparecem no fuso da clínica, mesmo que o computador esteja em outro fuso.

### 4.13 Agenda e "Meu dia" (profissional)
1. Entre como `ana@clinica-alfa.example`. O **Meu dia** mostra:
   - as sessões de hoje;
   - os **registros pendentes**, ou seja, sessões realizadas que ainda não têm registro. Cada pendência tem um atalho para **Registrar sessão** (seção 4.16);
   - os **planos com revisão vencida**.
2. Na **Agenda**, o profissional vê a própria agenda e as crianças da sua equipe. Ele pode marcar sessões só para si e só com crianças da equipe, e não cria séries.

### 4.14 Dashboard e configurações (gestora)
1. **Dashboard** (tela inicial da gestora):
   - mostra sessões realizadas, faltas, ocupação da agenda, pacientes ativos e planos com revisão vencida;
   - o período e o profissional podem ser escolhidos;
   - os gráficos têm o botão **Ver dados em tabela**.
2. **Configurações:**
   - **Dados da clínica:** encarregado de dados (LGPD), duração padrão da sessão e dias de funcionamento.
   - **Salas.**
   - **Termos.**

### 4.15 Plano terapêutico (profissional da equipe)
1. Entre como `ana@clinica-alfa.example`, abra **Pacientes → Lucas F.** e a aba **Plano terapêutico**. Você vê o plano vigente (versão 2) e a lista das versões anteriores, só para leitura.
2. **Nova versão:** cria um rascunho copiando o plano vigente. Só o rascunho pode ser editado:
   - **objetivos por área**, com prazo (curto, médio ou longo), critério de alcance e tipo de medida: escala de níveis, percentual de acertos ou contagem;
   - **habilidades** ligadas a cada objetivo;
   - **estratégias**, **adaptações** e **frequência prevista**.
3. **Publicar** pede a data da próxima revisão. A versão anterior passa a "substituída" e continua no histórico.
4. No plano vigente, dá para mudar a situação de um objetivo (por exemplo, "alcançado") e a data da próxima revisão.
5. As áreas e habilidades da clínica ficam em **Configurações → Áreas e habilidades**. A aba do plano tem um atalho para lá.
6. O sistema **não sugere objetivos nem interpreta resultados**: o plano é decisão do profissional.

### 4.16 Registrar sessão (profissional)
1. Clique em **Registrar sessão** no menu ou no atalho do **Meu dia** e escolha o atendimento.
2. Marque **presença** ou **falta**. A falta fica registrada no agendamento e esconde os objetivos.
3. Os objetivos do plano vigente aparecem com o campo certo para cada tipo de medida: botões de nível, percentual ou contador de acertos e tentativas.
4. Descreva as atividades e a observação, e escolha **Salvar rascunho** ou **Finalizar**. Um clique duplo não cria duas sessões.
5. Depois de finalizada, a sessão só pode ser editada por quem a registrou, informando o motivo. Também pode ser **invalidada**, com motivo. A aba **Sessões** da criança lista todas.

### 4.17 Evolução (profissional da equipe)
1. Na aba **Evolução** da criança:
   - um gráfico por objetivo, com a linha da meta;
   - a visão por habilidade e a frequência (sessões previstas e realizadas);
   - os objetivos alcançados e em andamento;
   - um filtro por área.
2. **Comparar períodos:** escolha dois períodos para ver, por objetivo, a média de cada um e a diferença entre eles.
3. Todos os gráficos têm **Ver dados em tabela**.
4. As **observações dos profissionais** ficam na mesma aba. Quem escreveu pode invalidar a própria observação.
5. Gestora e recepção não veem as abas clínicas (plano, sessões e evolução): esse conteúdo é só da equipe da criança.

### 4.18 Relatórios (profissional da equipe)
1. Como `ana@clinica-alfa.example`, abra **Lucas F. → Relatórios** e clique em **Novo relatório**. Escolha o período e, se quiser, um período de comparação.
2. O sistema reúne **só os dados**: frequência, objetivos, gráficos e habilidades. **O texto é escrito pelo profissional**: o sistema não escreve conclusões.
3. **Finalizar** trava o conteúdo, e o PDF é gerado em segundo plano. A tela se atualiza sozinha quando o PDF fica pronto.
4. **Liberar aos responsáveis:** só quem escreveu o relatório pode liberar. A janela mostra quais responsáveis vão recebê-lo. A família recebe um e-mail só com o link do portal, sem conteúdo clínico, e o relatório aparece no portal.

### 4.19 Família: atividades para casa e observações dos pais (profissional da equipe)
Na aba **Família** da criança:
- **Observações dos responsáveis:** o que os pais enviaram pelo portal.
- **Atividades para casa:** título, instruções, frequência sugerida e, se quiser, o objetivo do plano. Marque **Publicar no portal** para a família ver a atividade, e use **Encerrar** quando ela não fizer mais sentido.

### 4.20 Comunicados (gestora e recepção)
1. Como `lia@clinica-alfa.example`, abra **Comunicados** e crie um rascunho para todos os responsáveis ou para as famílias de crianças escolhidas.
2. **Publicar** envia um e-mail a cada família (só com o link do portal). A lista mostra "lido por X de Y".

## 5. Regras de segurança que você vai perceber

| Situação | O que acontece |
|---|---|
| Página de outro perfil (por exemplo, a mãe abrindo **Equipe**) | O sistema volta para a tela inicial do perfil |
| Recarregar a página | A sessão continua, sem pedir login de novo |
| 7 dias sem usar o sistema | A sessão vence e é preciso entrar de novo |
| 5 senhas ou códigos errados | A conta é bloqueada por alguns minutos. A mensagem é a mesma de senha errada, para não ajudar quem tenta adivinhar |
| Muitas tentativas seguidas | "Muitas tentativas", com o tempo de espera |
| Reiniciar a API no computador local | Quem estava conectado continua: a sessão é renovada com a nova chave |

## 6. O que ainda não existe

Os itens marcados "em breve" chegam nas próximas etapas:
- **Etapa 8 (segurança e LGPD):** envio de documentos (termo assinado digitalizado), aceite e revogação de consentimento pelo portal, pedidos do titular, exportação dos dados da criança, histórico de alterações e auditoria.
- **Relatórios administrativos da gestora** (menu **Relatórios**).
- **Controle financeiro:** fase 2.

## 7. Problemas comuns

| Problema | Solução |
|---|---|
| "PostgreSQL 16 não encontrado" | Informe a pasta com `-PgBin "C:\...\bin"` |
| O código não é aceito | Confira se é o código do e-mail certo e se ainda está dentro dos 30 segundos. Se já usou esse código, espere o próximo |
| "Muitas tentativas" | Espere o tempo indicado |
| A porta 3000 ou 8000 já está em uso | Rode `parar-local.ps1`, ou feche o programa que usa essas portas |
| Quero refazer o primeiro acesso da Carla | Desligue, apague `%LOCALAPPDATA%\NeuroThay` e ligue de novo |
| O PDF do relatório fica em "Gerando PDF…" | Confira se a janela **worker** está aberta. Se as bibliotecas do PDF não foram instaladas, rode `infra\scripts\windows\instalar-gtk.ps1` e ligue de novo |
