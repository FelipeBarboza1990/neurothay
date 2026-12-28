# NeuroThay: requisitos do produto

Este é o pedido original do idealizador, Felipe Barboza, registrado em 28/12/2026. É a fonte das funcionalidades aprovadas: o que não está aqui só entra no produto com aprovação explícita.

## Motivação
O projeto nasce da experiência do idealizador como pai de uma criança autista. Cada criança tem necessidades, características, dificuldades, habilidades e ritmo de desenvolvimento próprios.

## 1. Objetivo
Plataforma SaaS para clínicas multidisciplinares que atendem crianças atípicas e neurodivergentes, comercializada por assinatura mensal. Cada clínica tem seu próprio ambiente: profissionais, pacientes, prontuários, agendas e relatórios. O acompanhamento é individualizado por criança.

## 2. Módulos
1. **Cadastro da criança:** dados pessoais; responsáveis legais; diagnósticos informados pelos responsáveis e profissionais; nível de suporte, quando aplicável; histórico de desenvolvimento; comunicação verbal ou não verbal; sensibilidades sensoriais; preferências e interesses; necessidades de adaptação; histórico de atendimentos.
2. **Plano terapêutico individualizado:** objetivos terapêuticos; metas de curto, médio e longo prazo; registro de habilidades; atividades realizadas; frequência dos atendimentos; estratégias; adaptações individuais; revisão periódica pelos profissionais. O sistema **não** estabelece diagnósticos nem prescreve tratamentos automaticamente.
3. **Gestão dos profissionais:** psicólogos, fonoaudiólogos, terapeutas ocupacionais, fisioterapeutas, psicopedagogos, analistas do comportamento e outros profissionais habilitados, cada um com permissões específicas.
4. **Evolução da criança:** painel individual com evolução por habilidade, histórico de atividades, frequência, objetivos alcançados e em desenvolvimento, observações dos profissionais e relatórios comparativos por período.
5. **Inteligência artificial (apoio, nunca substitui o profissional):** organizar informações clínicas, resumir evoluções, identificar tendências nos registros, auxiliar na elaboração de relatórios, identificar objetivos que precisam ser reavaliados e organizar informações multidisciplinares.
6. **Portal dos responsáveis:** acompanhar a evolução, consultar relatórios autorizados, visualizar a agenda, receber comunicados, consultar atividades para continuidade em casa e registrar observações sobre o desenvolvimento.
7. **Gestão da clínica:** agenda dos profissionais, agendamento de sessões, controle de faltas, gestão de pacientes, controle financeiro, relatórios administrativos, gestão de funcionários e indicadores de desempenho.

## 3. Arquitetura (a avaliar)
Frontend web responsivo (React ou Next.js); backend em Node.js ou Python; API REST documentada; PostgreSQL; autenticação segura; permissões por perfil; armazenamento seguro de documentos; multi-tenant. Avaliar um app mobile para responsáveis e profissionais.

## 4. Segurança e privacidade
LGPD; consentimento e representação legal; controle de acesso; criptografia; logs de auditoria; histórico de alterações; backup; política de retenção; isolamento dos dados de cada clínica; proteção contra acessos indevidos.

## 5. Design e UX
Moderno, intuitivo, profissional e simples para quem não é técnico. Telas: dashboard administrativo, dashboard dos terapeutas, perfil da criança, painel de evolução, agenda, relatórios e portal dos pais. Gráficos intuitivos, indicadores visuais, navegação simples e sem poluição visual.

## 6. Diferencial
Personalização: cada criança tem perfil, objetivos, necessidades, estratégias e acompanhamento próprios, configuráveis e ajustáveis pelos profissionais conforme a avaliação e a evolução.

## 7. Forma de trabalho
Planejar antes de programar, nesta ordem: viabilidade comercial, mercado e concorrentes, funcionalidades essenciais, MVP, arquitetura, banco de dados, API, mapa de navegação, protótipo visual e plano de desenvolvimento. Depois, desenvolver um módulo por vez, com código organizado, documentação, componentes reutilizáveis, testes e arquitetura pronta para produção. Explicar as decisões técnicas e não inventar funcionalidades não aprovadas.

## 8. GitHub e LinkedIn
- **GitHub:** um repositório exclusivo, com frontend, backend, API e documentação organizados.
  - README profissional, instruções de instalação, configuração e execução.
  - Commits descritivos e branches por funcionalidade e por correção.
  - `.gitignore` adequado.
  - Nunca enviar segredos nem dados reais de pacientes.
  - Uma etapa só termina depois de verificar o versionamento.
- **LinkedIn:** ao fim de cada etapa importante, preparar uma publicação com:
  - o que foi feito e as tecnologias usadas;
  - capturas de tela sem dados reais;
  - os desafios e as soluções;
  - hashtags.
- **Sequência de posts:** ideia → planejamento e arquitetura → banco de dados → API → frontend → dashboard administrativo → cadastro e acompanhamento individual → IA → segurança e LGPD → MVP.
- **Ao fim de cada etapa, apresentar:** o que foi feito, o que falta, o status do GitHub, o próximo commit recomendado e o rascunho do post.
- **Autorização:** nada é publicado no LinkedIn nem alterado remotamente sem autorização explícita.
