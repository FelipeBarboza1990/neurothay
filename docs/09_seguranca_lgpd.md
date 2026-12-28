# 9. Segurança e LGPD

Este documento mapeia o NeuroThay na Lei Geral de Proteção de Dados (LGPD, Lei nº 13.709/2018) e descreve as ameaças, os controles e os fluxos de direitos dos titulares. Ele complementa [`05_arquitetura.md`](05_arquitetura.md) (como os controles são construídos) e [`06_banco_de_dados.md`](06_banco_de_dados.md) (isolamento, cifra e retenção no banco).

> **Aviso.** Este é um documento técnico de planejamento, não um parecer jurídico. Os itens marcados com **[revisão jurídica]** precisam ser validados por advogado com experiência em proteção de dados e saúde **antes do piloto com dados reais**. A lista consolidada está na seção 9.12.

## 9.1 O que está em jogo

O NeuroThay trata **dados de saúde de crianças**: diagnósticos, nível de suporte, comportamento, evolução terapêutica. Isso é dado pessoal sensível (LGPD, art. 5º, II) de titulares que a lei protege de forma especial (art. 14). Um vazamento pode expor a criança a discriminação por toda a vida, e a família não tem como "trocar" um diagnóstico como troca uma senha. Por isso a segurança vem antes da conveniência em todas as decisões deste projeto.

## 9.2 Papéis na LGPD

| Papel (LGPD) | Quem | Fundamento | Consequência prática |
|---|---|---|---|
| **Controlador** | Cada clínica cliente | Art. 5º, VI: decide sobre o tratamento (quem atender, o que registrar, por quanto tempo) | Define as bases legais, atende os titulares, comunica incidentes à ANPD, indica o seu encarregado |
| **Operador** | NeuroThay | Art. 5º, VII, e art. 39: trata os dados em nome da clínica e segundo as instruções dela | Só trata os dados para prestar o serviço; responde solidariamente se descumprir a lei ou as instruções (art. 42, § 1º, I) |
| **Suboperadores** | AWS (infraestrutura em São Paulo), Amazon SES (e-mail); na fase 2, o provedor de LLM | Contratados pelo NeuroThay com autorização da clínica no contrato | Lista pública e atualizada; troca de suboperador avisada à clínica com antecedência |
| **Encarregado** | Um da clínica; um do NeuroThay | Art. 41 e Resolução CD/ANPD nº 18/2024 | Canal de contato com titulares e ANPD. A dispensa para agentes de pequeno porte (Resolução CD/ANPD nº 2/2022) não vale quando o tratamento é de alto risco, e tratar dados sensíveis de crianças é um dos critérios de alto risco da própria resolução **[revisão jurídica]** |
| **Titulares** | Crianças (representadas pelos responsáveis legais), responsáveis, profissionais e funcionários | Art. 5º, V | Direitos do art. 18 (seção 9.8) |

**Situação a confirmar [revisão jurídica]:** a identidade de login é global (uma pessoa pode ter vínculo com mais de uma clínica). Para os dados de conta e de segurança (e-mail, hash de senha, logs de acesso), o NeuroThay pode ser considerado **controlador**, e não operador. A proposta é tratar esse conjunto como controlado pelo NeuroThay, com política de privacidade própria da plataforma.

### Contrato de tratamento de dados (DPA) entre clínica e NeuroThay

Assinado antes de qualquer dado real entrar no sistema. Conteúdo mínimo proposto:

1. Objeto, finalidade e duração do tratamento; categorias de dados e de titulares (seção 9.4).
2. Tratamento só conforme as instruções documentadas da clínica (art. 39).
3. Confidencialidade da equipe NeuroThay e ausência de acesso ao conteúdo clínico (garantido tecnicamente, seção 9.6).
4. Medidas de segurança (este documento, seção 9.6) e direito de a clínica auditar ou receber relatórios.
5. Lista de suboperadores, localização dos dados (Brasil, região sa-east-1) e regra para trocar suboperador.
6. Comunicação de incidente à clínica **em até 24 horas** após a confirmação (para a clínica cumprir os 3 dias úteis da ANPD).
7. Apoio ao atendimento dos titulares (ferramentas de exportação, correção e revogação).
8. Fim do contrato: exportação completa entregue à clínica e eliminação em 90 dias, com certificado de eliminação; backups expiram no ciclo normal (seção 6.11).
9. Proibição de uso dos dados para outra finalidade, inclusive treino de modelos de IA, venda ou compartilhamento (ver também art. 11, § 4º).

## 9.3 Bases legais por finalidade

> **[revisão jurídica]** A escolha da base para os dados de saúde da criança é a decisão jurídica mais importante do projeto. A proposta abaixo é conservadora: usa as bases que não dependem de consentimento para o atendimento e para a guarda do prontuário, e **também** colhe o consentimento específico do responsável, como pedem os requisitos do projeto e o art. 14, § 1º.

| Finalidade | Dados | Base legal proposta | Observação |
|---|---|---|---|
| Atendimento terapêutico e registro clínico (perfil, plano, sessões, evolução, relatórios) | Saúde da criança (sensível) | Art. 11, II, *f*: tutela da saúde, em procedimento realizado por profissionais de saúde ou serviços de saúde | O art. 14 exige o melhor interesse da criança. O Enunciado CD/ANPD nº 1/2023 admite, para crianças, as bases dos arts. 7º e 11, desde que prevaleça o melhor interesse |
| Consentimento do responsável para o tratamento dos dados da criança | Idem | Art. 14, § 1º: consentimento específico e em destaque de pelo menos um dos pais ou do responsável legal | Registrado em `consentimentos` (finalidade `atendimento_e_prontuario`), com a versão e o hash do termo. A revogação **não** elimina o prontuário (ver próxima linha) |
| Guarda do prontuário pelo prazo legal | Idem | Art. 11, II, *a* (obrigação legal ou regulatória) e art. 16, I | Lei nº 13.787/2018, art. 6º; Resolução CFFa nº 777/2025, art. 8º; Resolução CFP nº 001/2009, art. 4º; Resoluções COFFITO nº 414/2012 e 415/2012, art. 6º |
| Portal dos responsáveis (contas, comunicados, relatórios liberados) | Contato do responsável; dados da criança liberados | Art. 7º, V (execução do contrato de prestação de serviços com a família) para o contato; consentimento específico (art. 14, § 1º) para a disponibilização dos dados da criança no portal | Finalidade `portal_responsaveis` |
| Cadastro de profissionais e funcionários | Nome, e-mail, profissão, registro no conselho | Art. 7º, V (contrato) e II (obrigação legal: exercício profissional regulamentado) | |
| Segurança, autenticação e auditoria | E-mail, IP, data e hora, ações | Art. 7º, II (Marco Civil da Internet, Lei nº 12.965/2014, art. 15: guarda dos registros de acesso a aplicações por 6 meses) e art. 11, II, *g* (prevenção à fraude e segurança do titular na autenticação) | |
| Indicadores administrativos da clínica | Contagens agregadas | Art. 7º, IX (legítimo interesse da clínica na gestão), sem dado clínico | Teste de balanceamento documentado no RIPD |
| IA de apoio (fase 2) | Texto clínico pseudonimizado | Art. 11, I, e art. 14, § 1º: consentimento específico do responsável | Finalidade `ia_apoio_profissional`; transferência internacional se o provedor processar fora do Brasil (art. 33; Resolução CD/ANPD nº 19/2024) |

### Regras específicas para crianças (art. 14)

| Exigência | Como o NeuroThay atende |
|---|---|
| Melhor interesse da criança (caput) | Minimização: a equipe só vê crianças que atende; o gestor e a recepção não veem conteúdo clínico; nenhum uso comercial dos dados |
| Consentimento específico e em destaque de um dos pais ou do responsável legal (§ 1º) | Termo por finalidade, em tela própria (não misturado a "aceito os termos de uso"), só para quem é `representante_legal` |
| Esforços razoáveis para verificar que quem consentiu é o responsável (§ 5º) | Recepção confere documento ao cadastrar o representante legal; o aceite eletrônico só aparece para a conta convidada pela clínica para aquela criança; registro de IP, data e versão do termo |
| Informação pública sobre os dados coletados e como exercer direitos (§ 2º) | Política de privacidade da clínica publicada e acessível no portal (`Privacidade`) |
| Linguagem simples, clara e acessível (§ 6º) | Termos revisados para leitura fácil, com resumo em tópicos antes do texto completo |

## 9.4 Inventário de dados (base do registro do art. 37)

| Categoria | Exemplos | Titular | Sensível? | Onde fica | Proteção extra |
|---|---|---|---|---|---|
| Identificação da criança | Nome, nome preferido, nascimento, sexo, CPF | Criança | Não (mas de criança) | `criancas` | CPF cifrado com índice cego |
| Saúde da criança | Diagnósticos, CID, nível de suporte, sensibilidades, comunicação, histórico de desenvolvimento | Criança | **Sim** | `perfil_crianca`, `diagnosticos` e itens do perfil | Regra de equipe; leitura auditada; histórico cifrado |
| Registro terapêutico | Plano, objetivos, medidas, sessões, observações, relatórios | Criança | **Sim** | Tabelas de plano e sessões, `relatorios`, S3 | Texto livre cifrado; PDFs com SSE-KMS |
| Responsáveis | Nome, CPF, e-mail, telefone, parentesco | Responsável | Não | `responsaveis`, `crianca_responsavel` | CPF cifrado |
| Observações da família | Texto sobre o desenvolvimento | Criança e responsável | **Sim** | `observacoes_responsaveis` | Cifrado |
| Profissionais e funcionários | Nome, e-mail, profissão, conselho | Profissional | Não | `usuarios`, `profissionais` | |
| Autenticação | Hash de senha, segredo TOTP, IP, dispositivo | Todos os usuários | Não | `credenciais_usuario`, `sessoes_autenticacao` | Papel de banco exclusivo; TOTP cifrado |
| Auditoria | Quem acessou o quê, quando, de onde | Todos | Não (aponta para dado sensível) | `auditoria` | Somente inclusão |
| Consentimentos | Termo aceito, data, revogação | Responsável e criança | Não | `consentimentos`, `termos_consentimento` | Somente inclusão na prática (revogação não apaga) |

## 9.5 Modelo de ameaças (STRIDE)

| Categoria | Ameaça | Exemplo concreto | Controles | Risco residual |
|---|---|---|---|---|
| **S**poofing (falsificação de identidade) | Roubo de senha da equipe (phishing, vazamento em outro site) | Atacante entra como fonoaudióloga | 2FA TOTP obrigatório para a equipe; verificação contra senhas vazadas; bloqueio progressivo; alerta de login em dispositivo novo | Baixo |
| S | Roubo do refresh token | Malware no navegador copia o cookie | `httpOnly`, `Secure`, `SameSite=Strict`, rotação a cada uso, reuso revoga a família inteira; logout em todos os dispositivos | Baixo |
| S | Interceptação do link de convite | E-mail encaminhado por engano | Token de uso único, 72 h, só hash no banco; o convidado ainda precisa criar senha e 2FA; o gestor vê quem aceitou | Médio |
| **T**ampering (adulteração) | Alteração indevida de registro clínico | Profissional muda uma sessão antiga para esconder uma falta de registro | Histórico campo a campo por gatilho; sessões finalizadas só editáveis pelo autor, com motivo; invalidação no lugar de exclusão | Baixo |
| T | Adulteração da trilha de auditoria | Operador com acesso ao banco apaga rastros | Sem `GRANT` de `UPDATE`/`DELETE`; gatilho bloqueia até o dono; exportação diária da auditoria para bucket com *Object Lock* (WORM) em outra conta | Baixo |
| T | Manipular `clinica_id` ou IDs na requisição | Trocar o ID na URL para outra clínica (IDOR) | Clínica só vem do token; RLS; FKs compostas; 404 indistinguível | Muito baixo |
| T | Arquivo malicioso no upload | PDF com conteúdo ativo | Tipos permitidos; verificação de tipo real e hash; download como anexo; varredura antivírus em avaliação (seção 5.18) | Médio |
| **R**epudiation (repúdio) | Profissional nega ter feito um registro | "Não fui eu que escrevi isso" | Autoria em cada registro; auditoria com IP e `request_id`; login com 2FA; assinatura eletrônica em avaliação **[revisão jurídica]** | Médio até decidir a assinatura |
| **I**nformation disclosure (vazamento) | Clínica A vê dados da clínica B | Bug de consulta sem filtro | RLS forçada; papel sem `BYPASSRLS`; teste automático por tabela na CI | Muito baixo |
| I | Profissional vê criança que não atende | Curiosidade sobre o filho de um conhecido | Regra de equipe; leitura auditada; alarme de tentativas `fora_da_equipe`; o responsável pode pedir a lista de acessos | Baixo |
| I | Dump ou backup copiado | Credencial do banco vazada | Cifra de campos com chave no KMS; backups cifrados; acesso ao banco só pela rede privada | Baixo |
| I | Dado pessoal em logs | Corpo da requisição logado com o nome da criança | Logs estruturados sem corpo; filtro de campos; teste que procura os dados fictícios nos logs | Baixo |
| I | URL assinada repassada | Responsável encaminha o link do relatório | Validade de 5 min; nova URL a cada download, gerada após checagem de permissão | Baixo |
| I | Celular compartilhado da família | Outra pessoa abre o portal | Service worker não guarda dado clínico; sessão expira; PWA pede login após inatividade | Médio |
| I | Conteúdo clínico por e-mail | E-mail "o relatório do Lucas está pronto: diagnóstico..." | E-mails só avisam que há novidade e levam ao portal | Muito baixo |
| I | Operador da plataforma lê dado clínico | Suporte curioso | Papel `neurothay_plataforma` sem acesso às tabelas clínicas; produção sem acesso humano direto ao banco (seção 9.10) | Baixo |
| **D**enial of service (negação de serviço) | Força bruta no login | Robô testando senhas | Limites por IP e por conta; WAF; bloqueio progressivo | Baixo |
| D | Requisições caras | Pedir a agenda de 5 anos ou exportações repetidas | Intervalo máximo de 31 dias; paginação; 3 exportações por dia; PDFs no worker | Baixo |
| **E**levation of privilege (elevação de privilégio) | Recepção acessa conteúdo clínico | Chamar a rota clínica direto pela API | Matriz de permissões no servidor, não só na tela; testes gerados do `openapi.yaml` | Baixo |
| E | Responsável vê outra criança | Trocar o `id` em `/portal/criancas/{id}` | Vínculo ativo com `pode_acessar_portal` conferido em toda rota do portal | Baixo |
| E | Injeção de SQL | Campo de busca | SQLAlchemy com parâmetros; nenhuma SQL montada por concatenação; ruff com regras de segurança (bandit) | Muito baixo |
| E | Confusão de algoritmo no JWT | Token com `alg: none` | Algoritmo fixo (Ed25519) na validação; `kid` conhecido | Muito baixo |
| E | Mass assignment | Enviar `"status": "liberado_responsaveis"` num PATCH | Esquemas de entrada explícitos (Pydantic estrito) | Muito baixo |

## 9.6 Controles

| Área | Controle |
|---|---|
| Criptografia em trânsito | TLS 1.2+ no balanceador e entre serviços; HSTS; conexão ao RDS com TLS obrigatório (`rds.force_ssl = 1`) |
| Criptografia em repouso | RDS e snapshots cifrados com KMS; S3 com SSE-KMS; chaves com rotação automática anual |
| Cifra de campos | AES-256-GCM com chave de dados por clínica (envelope KMS) para CPF, TOTP e texto clínico livre; índice cego (HMAC) para buscar CPF (seção 6.10) |
| Isolamento entre clínicas | RLS forçada em todas as tabelas; FKs compostas; papéis de banco sem `BYPASSRLS`; teste na CI |
| Controle de acesso | RBAC por perfil + equipe da criança + vínculo de portal; vínculo conferido a cada requisição; menor privilégio também no IAM da AWS |
| Autenticação | Argon2id; 2FA TOTP obrigatório para a equipe; refresh com rotação; bloqueio progressivo; senhas vazadas recusadas |
| Auditoria | Leitura e escrita de dado clínico, login, mudanças de permissão, exportações, negativas; somente inclusão; cópia diária em bucket WORM de outra conta |
| Histórico de alterações | Gatilho em 28 tabelas, diferença campo a campo (seção 6.8) |
| Backups | Ver 9.6.1 |
| Retenção e eliminação | Prazos da seção 6.11; eliminação com confirmação do gestor e registro |
| Segurança da aplicação | OWASP ASVS nível 2 como checklist da etapa 8; CSP com nonce; cabeçalhos de segurança; validação estrita; dependências auditadas na CI |
| Ambientes | Contas AWS separadas; homologação só com dados fictícios; nenhum acesso de desenvolvimento à produção sem registro |
| Gestão de vulnerabilidades | Dependabot, `pip-audit`, `npm audit`, Trivy nas imagens; correção de crítica em até 7 dias, alta em até 30 |

### 9.6.1 Backups (regra 3-2-1) e testes de restauração

| Cópia | Onde | Como | Retenção |
|---|---|---|---|
| 1. Produção | RDS sa-east-1 | Banco em uso | — |
| 2. PITR e snapshots automáticos | RDS sa-east-1 (outra mídia: snapshot no S3 gerenciado pela AWS) | Backup contínuo, restauração para qualquer segundo | 35 dias |
| 3. Cópia isolada | **Outra conta AWS**, sa-east-1, cofre do AWS Backup com *Vault Lock* (imutável) | Cópia diária de snapshot e do bucket de documentos | Diários por 35 dias; mensais por 12 meses |

- **Por que "fora do local" é outra conta, e não outra região:** a única região AWS no Brasil é sa-east-1. Copiar para outro país seria transferência internacional de dado de saúde de criança. A conta separada, com cofre imutável, protege contra o cenário mais provável (credencial de produção comprometida ou ransomware apagando backups). O risco de perda da região inteira fica registrado como risco aceito **[revisão jurídica e decisão do idealizador]**.
- **Objetivos:** perda máxima de dados (RPO) de 5 minutos; tempo máximo de recuperação (RTO) de 4 horas.
- **Teste de restauração mensal, automatizado:** restaura o snapshot mais recente numa conta isolada, aplica as migrações pendentes, roda o `teste_rls.sql`, confere contagens por tabela e a abertura de um PDF aleatório, mede o tempo gasto e destrói o ambiente. O resultado vai para o registro de operações; falha abre incidente.
- **Teste de PITR trimestral:** restaurar para um instante antes de uma alteração simulada.

## 9.7 Resposta a incidentes

```mermaid
flowchart LR
    det[Detecção<br>alarme, relato, auditoria] --> tri[Triagem em até 4 h<br>é incidente com dado pessoal?]
    tri -->|sim| cont[Contenção<br>revogar sessões e chaves,<br>isolar recurso]
    cont --> aval[Avaliação de risco<br>quais clínicas, titulares e dados]
    aval --> com1[Comunicar a clínica<br>em até 24 h]
    com1 --> com2[Clínica comunica ANPD e titulares<br>em 3 dias úteis, se houver<br>risco ou dano relevante]
    aval --> erra[Erradicação e recuperação]
    erra --> lic[Lições aprendidas<br>e registro do incidente]
    tri -->|não| reg[Registro como evento de segurança]
```

| Etapa | O que fazer | Base |
|---|---|---|
| Preparação | Plano escrito; contatos dos encarregados das clínicas; modelo de comunicação; simulação (*tabletop*) antes do piloto e uma vez por ano | Art. 46 e art. 50 |
| Contenção | Revogar todas as sessões da clínica ou do usuário afetado; girar segredos e chaves do KMS se houver suspeita; bloquear rotas afetadas | |
| Comunicação à clínica (controladora) | Em até 24 h após a confirmação, com o que se sabe até o momento | DPA (seção 9.2) |
| Comunicação à ANPD e aos titulares | Pela clínica, quando o incidente puder acarretar risco ou dano relevante: **3 dias úteis** a partir do conhecimento de que o incidente afetou dados pessoais. Conteúdo mínimo do art. 48, § 1º: natureza dos dados, titulares envolvidos, medidas técnicas de proteção, riscos, motivo de eventual demora e medidas adotadas | LGPD, art. 48; Resolução CD/ANPD nº 15/2024, arts. 6º e 9º (agentes de pequeno porte têm prazo em dobro) |
| Conselho profissional | Extravio, furto ou roubo de prontuário de fonoaudiologia: registrar ocorrência e informar o Conselho Regional | Resolução CFFa nº 777/2025, art. 18 |
| Registro | Todo incidente com dado pessoal, comunicado ou não, fica registrado por no mínimo 5 anos | Resolução CD/ANPD nº 15/2024, art. 10 |

O fato de dados sensíveis de crianças estarem envolvidos é, por si, um forte indicativo de risco relevante. A avaliação de cada caso cabe à clínica, com apoio do NeuroThay **[revisão jurídica]**.

## 9.8 Direitos dos titulares

Os direitos da criança são exercidos pelo representante legal. O pedido é feito no portal (`Privacidade`) ou diretamente à clínica, que é a controladora e responde. O NeuroThay fornece as ferramentas.

```mermaid
sequenceDiagram
    autonumber
    participant R as Responsável (portal)
    participant API as NeuroThay
    participant G as Gestor da clínica
    R->>API: POST /v1/portal/solicitacoes {tipo, crianca_id}
    API->>API: Confere vínculo e representante_legal e calcula o prazo
    API-->>G: Aviso no painel e por e-mail (sem dado clínico)
    G->>API: PATCH /v1/solicitacoes-titular/{id} (em andamento)
    alt portabilidade ou acesso completo
        G->>API: POST /v1/criancas/{id}/exportacoes
        API->>API: Worker gera pacote (JSON + PDFs) cifrado no S3
    end
    G->>API: PATCH (atendida ou negada, com resposta)
    API-->>R: Aviso: resposta disponível no portal
    R->>API: GET /v1/portal/solicitacoes/{id}/exportacao (URL de 5 min, auditada)
```

| Direito (art. 18) | Como o sistema atende | Prazo proposto |
|---|---|---|
| Confirmação e acesso (I, II) | Visão do portal (imediata, formato simplificado) e, se pedido, declaração completa com o pacote de exportação | Simplificado: imediato; completo: **até 15 dias** (art. 19, I e II) |
| Correção (III) | Gestor ou profissional corrige; a alteração fica no histórico com autoria | 15 dias **[revisão jurídica]** |
| Anonimização, bloqueio ou eliminação de dados desnecessários (IV) | Análise da clínica; prontuário é necessário enquanto durar a guarda legal | 15 dias |
| Portabilidade (V) | Pacote JSON estruturado (esquemas documentados) + PDFs dos relatórios; observa a regulamentação da ANPD | 15 dias **[revisão jurídica]** |
| Eliminação dos dados tratados com consentimento (VI) | Elimina o que dependia só de consentimento (ex.: dados usados pela IA na fase 2). O prontuário fica retido (art. 16, I), e a resposta explica o porquê e o prazo | 15 dias |
| Informação sobre compartilhamento (VII) | Lista de suboperadores e de compartilhamentos registrados | 15 dias |
| Informação sobre não consentir e as consequências (VIII) | Texto no próprio termo, antes do aceite | No momento do consentimento |
| Revogação do consentimento (IX; art. 8º, § 5º) | Botão no portal, efeito imediato: com `portal_responsaveis` revogado, o acesso daquele responsável ao portal é desligado; com `ia_apoio_profissional` revogado, a IA deixa de usar os dados da criança. O prontuário continua sob a base legal de guarda | Imediato |
| Saber quem acessou os dados da criança | Relatório da trilha de auditoria filtrado por `crianca_id`, entregue pela clínica | 15 dias |

## 9.9 Inteligência artificial (fase 2)

A IA só entra depois do piloto, cumpridas as quatro condições de `04_mvp.md` (dados de alguns meses, contrato com o fornecedor, consentimento específico e avaliação com profissionais). As salvaguardas já estão desenhadas:

| Salvaguarda | Como |
|---|---|
| Nunca decide | O produto não gera diagnóstico, prescrição nem recomendação de tratamento. Toda saída é uma `ia_sugestoes` com status `pendente` e só vira conteúdo clínico quando um profissional **aceita, edita ou descarta** (com motivo); tudo registrado |
| Consentimento específico | Finalidade `ia_apoio_profissional`, separada; sem ele, a função fica indisponível para aquela criança |
| Pseudonimização | Antes do envio: nome trocado por um marcador ("a criança"), nomes de responsáveis e profissionais removidos com a lista de nomes conhecidos do próprio banco, CPF e datas exatas retirados (datas viram "semana 1, semana 2..."). O mapeamento fica só na API |
| Mínimo necessário | Só os registros do período e do tipo pedido; `referencias_entrada` guarda os IDs usados, não o conteúdo |
| Contrato com o provedor | Sem uso dos dados para treino, retenção zero ou mínima, processamento preferencialmente no Brasil; se fora, transferência internacional com cláusulas-padrão (LGPD, art. 33; Resolução CD/ANPD nº 19/2024) **[revisão jurídica]** |
| Rastreabilidade | Provedor, modelo e versão do prompt gravados em cada sugestão |
| Transparência | Texto gerado por IA rotulado na tela até a decisão do profissional; a política de privacidade da clínica explica o uso |
| Avaliação | Antes de liberar: amostra avaliada por profissionais de cada área (precisão, omissões, linguagem inadequada); avaliação repetida a cada troca de modelo |
| Desligamento | Chave por clínica para desativar a IA na hora |
| Relatório de impacto | RIPD (art. 38) atualizado antes do lançamento da fase 2 |

## 9.10 Regras para o desenvolvimento

1. **Nenhum dado real fora de produção.** Desenvolvimento, CI e homologação usam seeds 100% fictícios, gerados com semente fixa (ex.: "Criança Exemplo", "Lucas F."). Cópia de produção para outro ambiente é proibida, inclusive "anonimizada".
2. **Capturas de tela e posts** (LinkedIn, README) só com dados fictícios do ambiente local ou de homologação.
3. **Segredos fora do Git.** `.env` no `.gitignore`; `.env.example` só com valores falsos; gitleaks no *pre-commit* e na CI; *push protection* do GitHub ligado. Segredo vazado é tratado como incidente: revogar primeiro, limpar o histórico depois.
4. **Acesso à produção.** Nenhum acesso humano rotineiro ao banco. Emergência (*break-glass*): papel temporário com MFA, liberado por tempo limitado, com registro e revisão posterior. O suporte não vê dado clínico: se precisar entender um problema, a clínica mostra a tela.
5. **Revisão de código** com checklist: nova tabela tem `clinica_id`, RLS e teste? Novo endpoint tem `x-perfis`, checagem de equipe e auditoria? Algum log novo pode conter dado pessoal?
6. **Dependências** atualizadas semanalmente (Dependabot), com correção de vulnerabilidade crítica em até 7 dias.
7. **Treinamento:** este documento e o plano de incidentes são lidos por qualquer pessoa que entre no projeto.

## 9.11 Condições para começar o piloto com dados reais

| # | Condição |
|---|---|
| 1 | DPA assinado com cada clínica piloto (seção 9.2) |
| 2 | Termos de consentimento e política de privacidade da clínica revisados por advogado |
| 3 | Encarregado da clínica e do NeuroThay indicados e publicados |
| 4 | RIPD (art. 38) elaborado para o tratamento de dados de saúde de crianças |
| 5 | Checklist OWASP ASVS nível 2 concluído (etapa 8 de `11_plano_desenvolvimento.md`) e teste de intrusão externo, se o orçamento permitir |
| 6 | Teste de restauração aprovado e plano de incidentes simulado |
| 7 | Decisão sobre assinatura eletrônica dos registros clínicos (seção 9.12, item 5) |

## 9.12 Pontos que exigem revisão jurídica

| # | Ponto | Proposta técnica atual |
|---|---|---|
| 1 | Base legal principal para os dados de saúde da criança (tutela da saúde, consentimento do art. 14, § 1º, ou ambos) e efeito da revogação | Tutela da saúde para o atendimento, obrigação regulatória para a guarda, e consentimento específico registrado (seção 9.3) |
| 2 | NeuroThay como controlador dos dados de conta e segurança (identidade global) | Sim, com política de privacidade própria |
| 3 | Dispensa de encarregado para clínicas pequenas diante do alto risco (dados sensíveis de crianças) | Recomendar que toda clínica indique encarregado |
| 4 | Prazo único de 20 anos para todo o prontuário multidisciplinar | Adotar o maior prazo aplicável (seção 6.11) |
| 5 | Validade do registro eletrônico: assinatura eletrônica avançada ou qualificada (Resolução CFFa nº 777/2025, art. 6º; Lei nº 14.063/2020) | Avaliar se 2FA + hash do conteúdo ao finalizar atende; senão, integrar certificado ICP-Brasil |
| 6 | Campos mínimos de identificação do prontuário (Resolução CFFa nº 777/2025, art. 12) | Validar o cadastro da criança antes da etapa 4 |
| 7 | Prazos internos de resposta aos direitos além do art. 19 | 15 dias para todos |
| 8 | Backup só no Brasil (sem cópia em outra região) | Conta separada com cofre imutável na mesma região; risco de perda da região aceito |
| 9 | Transferência internacional para o provedor de LLM (fase 2) | Preferir provedor com processamento no Brasil; senão, cláusulas-padrão da Resolução CD/ANPD nº 19/2024 |
| 10 | Avaliação de "risco ou dano relevante" em incidentes com dados de crianças | Tratar como relevante por padrão |

## 9.13 Referências

- Lei nº 13.709/2018 (LGPD), especialmente arts. 5º, 6º, 7º, 8º, 11, 14, 16, 18, 19, 33, 37, 38, 39, 41, 42, 46, 48 e 50.
- Lei nº 12.965/2014 (Marco Civil da Internet), art. 15.
- Lei nº 13.787/2018 (digitalização e guarda de prontuário), art. 6º.
- Lei nº 14.063/2020 (assinaturas eletrônicas).
- ANPD: Enunciado CD/ANPD nº 1/2023 (dados de crianças e adolescentes); Resoluções CD/ANPD nº 2/2022 (agentes de pequeno porte), nº 15/2024 (comunicação de incidente), nº 18/2024 (encarregado) e nº 19/2024 (transferência internacional).
- Conselhos profissionais: Resolução CFP nº 001/2009 e nº 06/2019; Resolução CFFa nº 777/2025; Resoluções COFFITO nº 414/2012 e nº 415/2012.
- OWASP Application Security Verification Standard (ASVS) 5.0, nível 2; OWASP Password Storage Cheat Sheet.
