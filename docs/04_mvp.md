# 4. MVP: escopo proposto (aguarda aprovação)

O MVP serve para validar o produto com **1 a 3 clínicas piloto**, com dados reais tratados conforme a LGPD. A regra para entrar no MVP é ser indispensável para que a clínica deixe de usar papel e planilha no acompanhamento individual. Tudo aqui vem de `00_requisitos.md`. O que fica para depois está nas fases 2 e 3, e nenhuma funcionalidade nova foi criada.

## Perfis de acesso

| Perfil | Quem é | O que acessa |
|---|---|---|
| Gestor da clínica | Dono ou administrador | Tudo da sua clínica: cadastros, agenda, equipe, indicadores e configurações. **Não** lê o conteúdo clínico, a menos que também seja profissional da equipe da criança |
| Recepção | Secretaria | Agenda, cadastro administrativo da criança e dos responsáveis, controle de faltas. Sem acesso ao conteúdo clínico |
| Profissional | Psicólogo, fonoaudiólogo, TO, fisioterapeuta, psicopedagogo, analista do comportamento ou outro profissional habilitado | Só as crianças de cuja equipe faz parte: perfil, plano, sessões, evolução e relatórios |
| Responsável | Pai, mãe ou representante legal | Portal da sua criança: o que a clínica liberou, mais as próprias observações |
| Operador da plataforma | Equipe NeuroThay | Cria clínicas e dá suporte. **Sem** acesso aos dados clínicos (requisito técnico de um SaaS, não é uma funcionalidade para a clínica) |

O acesso clínico depende do vínculo do profissional com a **equipe da criança**, e não só do perfil. Isso atende ao "cada profissional com permissões específicas" e à minimização de acesso da LGPD.

## Dentro do MVP

| Módulo | O que entra |
|---|---|
| 1. Cadastro da criança | Todos os itens do requisito: dados pessoais; responsáveis legais e quem é o representante; diagnósticos com a fonte (informado pelo responsável ou registrado por um profissional); nível de suporte opcional; histórico de desenvolvimento; comunicação; sensibilidades sensoriais; preferências e interesses; adaptações; histórico de atendimentos. Registro do consentimento do responsável |
| 2. Plano terapêutico | Plano por criança, com versões. Objetivos por área (por exemplo, comunicação, motor ou autonomia), metas de curto, médio e longo prazo e critério de alcance definido pelo profissional. Estratégias e adaptações, frequência prevista, data da próxima revisão e quem revisou |
| 3. Profissionais | Cadastro com profissão e registro no conselho (CRP, CRFa, CREFITO e outros). Convite por e-mail, perfis e vínculo com a equipe de cada criança |
| 4. Evolução | Registro de sessão: presença, atividades, objetivos trabalhados com uma medida por objetivo (escala ou percentual definidos no objetivo) e observações. Painel com gráfico por objetivo e por habilidade, frequência, objetivos alcançados ou em andamento e comparação entre dois períodos |
| 7. Gestão (parte) | Agenda dos profissionais (dia e semana), agendamento de sessões avulsas e recorrentes, controle de faltas com justificativa, lista de pacientes e de funcionários. Indicadores básicos: sessões realizadas, faltas, ocupação da agenda e pacientes ativos |
| 6. Portal dos responsáveis | Versão web responsiva (PWA), sem app de loja. Agenda da criança; evolução resumida e relatórios **liberados** pelo profissional; comunicados da clínica; atividades para casa; registro de observações pelos pais |
| Relatórios | Relatório de evolução por período, em PDF, montado pelo profissional, que decide o que é liberado aos pais |
| Segurança e LGPD | Isolamento por clínica, permissões, trilha de auditoria de leitura e escrita dos dados clínicos, histórico de alterações, criptografia, backup e exportação dos dados de uma criança a pedido do responsável |

## Fase 2 (depois do piloto)
- **5. Inteligência artificial:** resumos de evolução, tendências, rascunho de relatório, objetivos para reavaliar e consolidação multidisciplinar. Fica fora do MVP porque precisa de quatro coisas antes:
  1. dados estruturados de alguns meses de uso, para que as sugestões tenham base;
  2. um contrato de tratamento de dados com o fornecedor do modelo;
  3. um consentimento específico;
  4. uma avaliação de qualidade com profissionais.

  O banco já nasce preparado para isso, com a tabela de sugestões e o aceite registrado pelo profissional.
- **7. Controle financeiro e relatórios administrativos completos:** mensalidades, pagamentos, convênios e repasse aos profissionais.
- **Cobrança da assinatura do SaaS dentro da plataforma:** durante o piloto, a cobrança é manual.

## Fase 3
- Aplicativo mobile nativo (React Native) para responsáveis e profissionais, se o PWA não for suficiente no piloto.

## Fora do produto (regras)
- Nenhum diagnóstico, prescrição ou recomendação de tratamento gerado automaticamente.
- Nenhuma decisão clínica tomada pela IA. Toda sugestão precisa ser aceita, editada ou descartada por um profissional, e essa ação fica registrada.
