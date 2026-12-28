# 10. Protótipo visual

Protótipo navegável e estático das telas do [mapa de navegação](08_mapa_navegacao.md). Serve para validar o fluxo e o visual com o idealizador e com as clínicas piloto antes de escrever o frontend em Next.js. Não tem backend e não grava nada: formulários e botões mostram só um aviso do que aconteceria.

Todos os dados são **fictícios** (Lucas F., Mariana F., Clínica Exemplo, registros de conselho com zeros). A data simulada é **terça-feira, 10/03/2026, 10:50**, para que a agenda tenha sessões passadas, uma falta e sessões futuras na mesma semana.

## Como abrir

- **Online:** a demonstração está publicada no GitHub Pages: https://felipebarboza1990.github.io/neurothay/
- **No computador:** abra `prototipo/index.html` no navegador. Não precisa de servidor, internet, instalação nem build.

### Login de demonstração

O login é simulado no próprio navegador, sem servidor. Ele mostra o fluxo de acesso e as permissões por perfil, mas **não é um mecanismo de segurança**: as contas e a senha de demonstração estão no código (`assets/app.js`), e os dados são todos fictícios. No produto, a autenticação fica na API (ver `09_seguranca_lgpd.md`).

| Perfil | E-mail | Depois do login |
|---|---|---|
| Gestor da clínica | `gestor@demo.neurothay.com.br` | Código de 6 dígitos (2FA), depois o dashboard |
| Recepção | `recepcao@demo.neurothay.com.br` | Código de 6 dígitos, depois a agenda |
| Profissional | `profissional@demo.neurothay.com.br` | Código de 6 dígitos, depois "Meu dia" |
| Responsável | `familia@demo.neurothay.com.br` | Direto para o portal: o 2FA é opcional para responsáveis |

**Senha e código de verificação:** fornecidos junto com o link da demonstração.

**Regras do login:**
- **Duração:** a sessão vale por 8 horas neste navegador. **Sair** encerra a sessão.
- **Páginas de outro perfil:** abrir uma delas leva de volta à tela inicial do perfil logado. Por exemplo, a recepção não abre o perfil clínico da criança, e a equipe não abre o portal dos pais.
- **Portal no celular:** para ver o portal dos pais como num celular, entre como responsável e use o modo de dispositivo do navegador (F12, largura de 390 px).

Endereços úteis (com o perfil correspondente logado):

| Endereço | O que abre |
|---|---|
| `crianca.html#visao-geral`, `#plano`, `#evolucao`, `#sessoes`, `#relatorios`, `#familia`, `#equipe` | Cada aba do perfil da criança (profissional) |
| `agenda.html#novo-agendamento` | A agenda já com o diálogo de novo agendamento aberto (gestor ou recepção). A agenda da profissional é só leitura |

### Arquivos

| Arquivo | Conteúdo |
|---|---|
| `prototipo/index.html` | Login em dois passos e atalhos por perfil |
| `prototipo/dashboard.html` | Dashboard da clínica (Gestor) |
| `prototipo/meu-dia.html` | Meu dia (Profissional) |
| `prototipo/crianca.html` | Perfil da criança com 7 abas, incluindo o painel de evolução e os relatórios |
| `prototipo/registrar-sessao.html` | Registro rápido de sessão |
| `prototipo/agenda.html` | Agenda semanal por profissional ou por sala |
| `prototipo/portal/*.html` | Portal dos responsáveis: início, agenda, evolução, atividades, comunicados, observações, "mais" e privacidade |
| `prototipo/assets/estilo.css` | Uma folha de estilo para todas as telas |
| `prototipo/assets/app.js` | JavaScript mínimo e sem dependências: ícones, menu por perfil, abas, diálogos, avisos e gráficos em SVG |

As capturas em `docs/img/` foram geradas com Chromium headless: 1440 × 900 px para as telas da equipe e 390 × 844 px para o portal e para as versões de celular. Em todas as páginas, o console ficou sem erros. Nas páginas do portal, a 390 px, a largura do documento é igual à da janela, sem rolagem horizontal.

## Decisões de UX

| Decisão | Por quê |
|---|---|
| Paleta de neutros quentes (fundo `#f5f4f0`) com um único acento azul-petróleo (`#2b6776`) | Pouco estímulo visual. Tanto a equipe quanto as famílias passam muito tempo na tela, e várias famílias também são neurodivergentes |
| Âmbar para atenção, nunca vermelho saturado | Falta, revisão vencida e alerta sensorial são avisos, não erros. O vermelho (`#a12c2c`) fica reservado para erro real de formulário |
| Texto base de 17 px, altura de linha de 1,55 e alvos de toque de pelo menos 44 px | Leitura confortável e toque fácil no celular |
| Um botão primário por tela | Regra do mapa de navegação. No perfil da criança, o botão do topo ("Registrar sessão") é secundário, e cada aba tem no máximo um primário ("Revisar plano", "Gerar relatório", "Nova atividade") |
| Ícone sempre acompanhado de texto | Nenhuma ação depende de entender um ícone. Os status também têm ícone e texto, nunca só cor |
| A criança no centro | Tudo o que é clínico fica nas abas do perfil, abaixo de um cabeçalho fixo com o nome e o resumo sensorial |
| Linguagem diferente para a família | No portal: "Objetivo: 80%", "de 0 (com ajuda total) a 4 (sozinho)", texto das profissionais entre aspas. Sem siglas como "p.p." |
| Menu lateral que vira barra inferior | Abaixo de 960 px, o menu lateral vira uma barra inferior com 4 itens e um botão **Menu**, que abre o menu completo |

### Contraste (WCAG 2.1 AA)

Contrastes calculados para os pares de cores usados:

| Texto ou elemento | Fundo | Contraste |
|---|---|---|
| Texto secundário `#4f5b63` | Branco / fundo da página | 6,98:1 / 6,34:1 |
| Texto branco | Botão primário `#2b6776` | 6,36:1 |
| Etiqueta "Realizado" `#2a6448` | `#e3f1e8` | 5,97:1 |
| Etiqueta "Falta" e alertas `#85460a` | `#fcecd8` | 6,30:1 |
| Etiqueta "Agendado" `#35527c` | `#e6ecf5` | 6,67:1 |
| Aba e menu ativos `#1d4f5c` | `#e3eff0` | 7,69:1 |
| Anel de foco `#0b5cad` | Branco / fundo da página | 6,67:1 / 6,06:1 |
| Borda dos campos `#8f8a80` | Branco | 3,43:1 (mínimo de 3:1 para componentes) |
| Contorno das barras claras dos gráficos `#6f7f88` | Branco | 4,14:1 |

## Acessibilidade

- **Teclado:** link "Pular para o conteúdo" em todas as páginas e foco visível com anel de 3 px. As abas do perfil seguem o padrão WAI-ARIA: setas esquerda e direita, Home e End, `aria-selected` e endereço sincronizado com o `#`. Os diálogos usam `<dialog>` nativo, que prende o foco e fecha com Esc. O menu do celular também fecha com Esc.
- **Leitor de tela:** cada gráfico tem `role="img"` com uma descrição em texto dos valores e um botão **Ver dados em tabela** com a tabela completa. Os eventos da agenda são botões com rótulo completo (dia, hora, criança, sala e situação), e um resumo da semana é anunciado quando o filtro muda. Os avisos usam `role="status"`.
- **Formulários:** rótulo visível acima de cada campo, texto de ajuda ligado por `aria-describedby`, opções grandes em vez de botões de rádio pequenos e `autocomplete="one-time-code"` no código de verificação.
- **Movimento:** não há animação. A regra `prefers-reduced-motion` desliga qualquer transição.
- **Idioma:** `lang="pt-BR"` em todas as páginas, com datas e números no formato brasileiro (8,9%, 10/03).

## Telas

### Login com verificação em duas etapas

![Login](img/00_login.png)

![Código de verificação](img/00_login_verificacao_2fa.png)

E-mail e senha, depois o código de 6 dígitos do aplicativo autenticador. O texto explica por que a verificação é obrigatória para a equipe e opcional para os responsáveis. O painel da direita existe só no protótipo, para navegar entre os perfis.

### 1. Dashboard da clínica (Gestor)

![Dashboard da clínica](img/01_dashboard_gestor.png)

Responde "como está a clínica nesta semana?" com 5 indicadores: sessões realizadas, faltas (%), ocupação da agenda, pacientes ativos e planos com revisão vencida. Abaixo, há sessões por dia (realizadas, faltas e agendadas), ocupação por profissional, faltas nas últimas 8 semanas e a lista de planos vencidos. O gestor vê o nome da criança, quem deve revisar e a data, mas **não** o conteúdo do plano, conforme o perfil definido no MVP. A ação principal é **Novo agendamento**.

### 2. Meu dia (Profissional)

![Meu dia](img/02_meu_dia_profissional.png)

Responde às três perguntas da tela: quem eu atendo hoje (linha do tempo com a próxima sessão em destaque), o que preciso registrar (registros pendentes) e quais planos estão com revisão vencida ou perto de vencer. A ação principal é registrar a sessão pendente mais antiga do dia.

### 3. Perfil da criança

![Perfil da criança: visão geral](img/03_perfil_crianca_visao_geral.png)

O cabeçalho fixo mostra o nome, a idade, a responsável legal e o **resumo sensorial**: o que desregula e o que ajuda. Ele continua visível ao rolar a página e ao trocar de aba. A Visão geral responde "quem é essa criança?" e mostra comunicação (com "como falar com o Lucas"), sensibilidades em tabela (situação, reação e o que ajuda), interesses, adaptações e o cadastro: diagnóstico **com a fonte**, nível de suporte, responsáveis e consentimento.

![Plano terapêutico](img/04_perfil_crianca_plano.png)

**Plano terapêutico:** versão, vigência, próxima revisão, quem revisou e frequência prevista. Os objetivos ficam agrupados por área, com metas de curto, médio e longo prazo, a medida, o critério de alcance e as estratégias. Os objetivos alcançados aparecem com a data. Um aviso no rodapé lembra que o sistema não sugere diagnóstico nem tratamento.

![Sessões](img/06_perfil_crianca_sessoes.png)

**Sessões:** histórico de atendimentos com presença, objetivos trabalhados com a medida e a observação. Pode ser filtrado por profissional.

![Família](img/08_perfil_crianca_familia.png)

**Família:** observações enviadas pelos responsáveis no portal, atividades para casa (visíveis no portal) e comunicados enviados.

![Equipe](img/09_perfil_crianca_equipe.png)

**Equipe:** profissionais vinculados, com área, registro no conselho e frequência. Só quem está nesta lista acessa o conteúdo clínico.

### 4. Painel de evolução

![Painel de evolução](img/05_painel_evolucao.png)

Página inteira: [05_painel_evolucao_completo.png](img/05_painel_evolucao_completo.png).

Fica na aba **Evolução** do perfil e mostra:

- **frequência:** sessões previstas e realizadas por mês, com o percentual de presença no período;
- **objetivos:** quantos foram alcançados e quantos estão em andamento, com a lista dos alcançados;
- **evolução por objetivo:** um gráfico de linha por objetivo, agrupado por área (habilidade), com a linha tracejada do critério de alcance definido pela profissional. Percentual e escala de 0 a 4 aparecem cada um na sua unidade;
- **comparação entre dois períodos:** o usuário escolhe os períodos A e B, e a tabela mostra a média de cada objetivo e a variação, em pontos percentuais ou em níveis, incluindo a frequência.

O filtro **Área** esconde as áreas que não interessam no momento.

### 5. Registrar sessão

![Registrar sessão](img/10_registrar_sessao.png)

Pensada para levar até 2 minutos. Presença em três opções grandes: com "Falta justificada", o formulário pede só a justificativa; com "Presente", aparecem os objetivos ativos do plano na área da profissional, cada um com a medida definida no objetivo e a última medida como referência. Depois vêm as atividades realizadas e a observação. O resumo sensorial também aparece aqui. A ação principal é **Salvar registro**, e **Salvar rascunho** é secundária.

### 6. Agenda

![Agenda semanal](img/11_agenda_semana.png)

![Novo agendamento](img/11_agenda_novo_agendamento.png)

Visão semanal (segunda a sexta, das 8h às 18h) por profissional ou por sala, com a coluna de hoje e uma linha marcando a hora atual. As situações são **Realizado**, **Falta** e **Agendado**, cada uma com cor, ícone e texto. Ao clicar em uma sessão agendada, a recepção ou o gestor registram a falta, com ou sem justificativa. **Novo agendamento** cria uma sessão avulsa ou recorrente e confere se o profissional e a sala estão livres. Na versão da profissional (**Minha agenda**), a tela é só leitura.

### 7. Relatórios

![Relatórios](img/07_relatorios.png)

![Liberar aos responsáveis](img/07_relatorios_liberar.png)

Fica na aba **Relatórios** do perfil. A lista mostra o período, a autoria e a situação: "Só a equipe" ou "Liberado em…". **Gerar relatório** abre um diálogo com o período, as seções e as considerações da profissional, e o PDF é gerado em segundo plano. Gerar e liberar são passos **separados**. **Liberar aos responsáveis** pede confirmação, mostra quem passará a ver o relatório e avisa que a liberação fica registrada.

### 8. Portal dos responsáveis (390 px)

Barra inferior com Início, Agenda, Evolução, Atividades e Mais. "Mais" leva a Comunicados, Minhas observações, Relatórios liberados, Privacidade e Sair.

| Início | Agenda | Evolução liberada |
|---|---|---|
| ![Portal: início](img/12_portal_inicio.png) | ![Portal: agenda](img/13_portal_agenda.png) | ![Portal: evolução](img/14_portal_evolucao.png) |

| Atividades para casa | Comunicados | Minhas observações |
|---|---|---|
| ![Portal: atividades](img/15_portal_atividades.png) | ![Portal: comunicados](img/16_portal_comunicados.png) | ![Portal: observações](img/17_portal_observacoes.png) |

| Mais | Privacidade e dados |
|---|---|
| ![Portal: mais](img/18_portal_mais.png) | ![Portal: privacidade](img/19_portal_privacidade.png) |

- **Início:** responde "o que tem de novo e quando é a próxima sessão?". A ação principal é **Registrar uma observação**.
- **Agenda:** sessões desta semana e da próxima. A troca de sala aparece junto da sessão afetada.
- **Evolução liberada:** resumo, gráficos simplificados só dos meses liberados, comentário da profissional e relatórios liberados em PDF.
- **Atividades para casa:** para que serve, como fazer (passo a passo), quando fazer e uma dica.
- **Comunicados** e **Minhas observações:** a família envia a observação, e ela aparece na aba Família do perfil da criança.
- **Privacidade e dados:** consentimento registrado, quem acessa o portal, verificação em duas etapas opcional e o pedido de cópia dos dados (exportação a pedido do responsável, prevista no MVP).

### Telas da equipe no celular

| Meu dia | Perfil da criança |
|---|---|
| ![Meu dia no celular](img/20_responsivo_meu_dia_celular.png) | ![Perfil no celular](img/21_responsivo_perfil_crianca_celular.png) |

### Capa para o LinkedIn

![Capa para o LinkedIn](img/capa_linkedin.png)

`img/capa_linkedin.png`, com 1200 × 627 px, mostra o dashboard da clínica, o painel de evolução e o portal no celular.

## O que ficou de fora de propósito

| Item | Motivo |
|---|---|
| Inteligência artificial | Fase 2. Não há botão, menu, selo "em breve" nem texto sugerido por IA em nenhuma tela |
| Controle financeiro, convênios e cobrança da assinatura | Fase 2 |
| Aplicativo nativo | Fase 3. O portal é web responsivo e foi desenhado para virar PWA |
| Pacientes, Equipe e permissões, Relatórios administrativos, Configurações e lista "Minhas crianças" | Estão no mapa, mas não fazem parte das telas pedidas para este protótipo. Os itens aparecem no menu e mostram o aviso "Esta tela não faz parte do protótipo visual" |
| Edição do perfil, versões anteriores e revisão do plano, histórico de alterações, nova atividade para casa, "esqueci minha senha", ativação do 2FA e PDF real | Os botões existem para mostrar onde a ação fica, mas não abrem telas |
| Telas do Operador da plataforma | Não são telas da clínica |
| Persistência | Nada é salvo. Ao recarregar, a página volta aos dados fictícios |

## Compromissos do protótipo

- **Gráficos em SVG próprio em vez de Chart.js:** assim o protótipo abre direto do disco, sem internet e sem depender de CDN. A biblioteca de gráficos do frontend real será escolhida na fase de frontend.
- **Cabeçalho fixo do perfil no celular:** para não ocupar metade da tela, ele mantém só o nome, os alertas sensoriais e as abas. "O que ajuda" e a linha de dados ficam na aba Visão geral.
- **Agenda semanal no celular:** a grade rola na horizontal **dentro** do quadro da agenda, e a página não rola na horizontal. No produto, pode valer uma visão por dia no celular.
- **Barras claras nos gráficos** ("Agendadas", "Previstas"): o preenchimento claro tem contorno escuro (4,14:1) para cumprir o contraste de elementos gráficos.
- **Dados gerados:** na agenda, as semanas dos outros profissionais são geradas por um sorteio com semente fixa, então a tela é sempre igual. As sessões da Ana Souza e do Lucas F. são fixas e batem com as telas Meu dia, Perfil e Portal.
- **Fonte do sistema** (Segoe UI, Roboto ou equivalente), sem fonte externa, para funcionar sem internet.

## Pontos para decisão

1. **Quem agenda:** no protótipo, só o Gestor e a Recepção criam agendamentos, e a agenda da profissional é só leitura. O MVP não diz se a profissional pode agendar.
2. **Falta avisada pela família:** o portal só mostra a agenda e orienta a falar com a recepção. Avisar falta ou pedir remarcação pelo portal seria uma funcionalidade nova.
3. **Confirmação de leitura das observações dos pais:** não foi desenhada, porque não está nos requisitos.
4. **Comentário da profissional na evolução liberada:** o protótipo mostra um texto curto da profissional junto do gráfico liberado. Falta confirmar se esse texto é parte da "evolução resumida" do MVP ou se a família vê só os relatórios.
5. **Lista de revisões vencidas no dashboard do gestor:** mostra o nome da criança e o responsável pela revisão, sem conteúdo clínico. Falta confirmar com as clínicas piloto se o gestor pode ver esse nível de detalhe.
