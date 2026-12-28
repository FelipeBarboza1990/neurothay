# 1. Viabilidade comercial, mercado e concorrentes

Etapas 1 a 3 do plano em `00_requisitos.md` (seção 7): viabilidade comercial, mercado e concorrentes, funcionalidades essenciais. Todas as fontes externas foram acessadas em **28/12/2026**. Valores marcados como **[estimativa]** são cálculos deste documento a partir de fontes citadas. Valores marcados como **[hipótese]** são suposições de trabalho, sem fonte, que precisam ser validadas com clínicas reais.

## Resumo executivo

- **A demanda existe e cresce.** O Censo 2022 contou 2,4 milhões de pessoas com diagnóstico de autismo (1,2% da população). Entre crianças de 5 a 9 anos, a proporção chega a 2,6% ([Agência Brasil/IBGE](https://agenciabrasil.ebc.com.br/direitos-humanos/noticia/2025-05/brasil-tem-144-milhoes-de-pessoas-com-deficiencia)).
- **O dinheiro existe.** Desde as RN 469/2021 e 539/2022 da ANS, os planos de saúde cobrem sessões ilimitadas para transtornos globais do desenvolvimento. Segundo a Abramge, as terapias para TEA passaram a custar mais aos planos que a oncologia: 9,13% contra 8,7% do custo médico ([Futuro da Saúde](https://futurodasaude.com.br/diretrizes-tratamento-de-autismo/)). A pressão por auditoria aumenta a necessidade de registros de evolução bem feitos.
- **O mercado de software já está ocupado.** Há pelo menos dez produtos brasileiros voltados a clínicas de TEA/ABA que já oferecem PEI, gráficos de evolução, portal da família e IA, entre eles BlueSmiles, Cliniconect, ClinicAba, NeuroFlow, BAVI e Terapia ABA. Portal dos pais e IA, sozinhos, **não diferenciam** o NeuroThay.
- **O diferencial possível é estreito, mas real:** plano por objetivo que sirva a qualquer profissão, e não só ao ABA; permissão pela equipe da criança; trilha de auditoria de leitura; e portal com conteúdo liberado pelo profissional. Isso ainda precisa ser validado com clínicas antes de crescer o produto.
- **Maior risco comercial:** o MVP não tem financeiro nem faturamento de convênio, que os concorrentes verticais já entregam. No piloto, o NeuroThay entra como complemento do sistema administrativo da clínica, não como substituto.
- **Risco regulatório controlado:** prontuário e gestão ficam fora da regulação de software como dispositivo médico (RDC 657/2022). O produto continua fora dela enquanto não gerar diagnóstico, prescrição ou recomendação clínica automática, regra que já está em `04_mvp.md`.
- **Preço proposto [hipótese]:** cobrança por clínica, em faixas pelo número de profissionais clínicos ativos, de R$ 390 a R$ 1.390 por mês. Recepção, gestor e responsáveis não pagam. Com cada faixa cheia, isso dá de R$ 46 a R$ 78 por profissional, abaixo dos sistemas genéricos (R$ 99 a R$ 299 por profissional), porque o MVP entrega menos módulos.
- **Economia unitária [hipótese]:** com ticket médio de R$ 690, margem bruta de cerca de 71%, churn de 3% ao mês e CAC de R$ 3.000, o LTV/CAC fica perto de 5,4. No cenário pessimista (ticket de R$ 390, churn de 5%), cai para cerca de 0,6. Tudo depende do ticket e do churn, que só o piloto vai medir.
- **Nome:** "NeuroCare" tem **risco alto** de conflito. Há registros em vigor no INPI (Aché), pedidos em classe de saúde de clínicas infantis ("Kids Neurocare", "NeuroCare consultórios integrados"), uma marca registrada para mentoria em autismo ("Neurocare em Pediatria") e um app francês homônimo para famílias de crianças autistas. As alternativas estão em "Pontos para decisão". **Decisão (28/12/2026): o produto passou a se chamar NeuroThay.**
- **Próximo passo:** 15 entrevistas (10 clínicas e 5 famílias) e 1 a 3 pilotos de 90 dias, com metas de adoção definidas antes de qualquer código além do MVP.

---

## 1. Tamanho do mercado no Brasil

### 1.1 Prevalência

| Dado | Valor | Natureza | Fonte |
|---|---|---|---|
| Pessoas com diagnóstico de TEA declarado no Censo 2022 | 2,4 milhões (1,2% da população) | Dado oficial, autodeclarado: "Já foi diagnosticado(a) com autismo por algum profissional de saúde?" | [IBGE Educa](https://educa.ibge.gov.br/jovens/materias-especiais/22700-censo-2022-contou-2-4-milhoes-de-pessoas-diagnosticadas-com-autismo-no-brasil.html) |
| Proporção por faixa etária | 0 a 4 anos: 2,1%; 5 a 9: 2,6%; 10 a 14: 1,9%; 15 a 19: 1,3% | Dado oficial | [Agência Brasil](https://agenciabrasil.ebc.com.br/direitos-humanos/noticia/2025-05/brasil-tem-144-milhoes-de-pessoas-com-deficiencia) |
| Domicílios com ao menos uma pessoa com diagnóstico de TEA | 2,9% | Dado oficial | [Agência Brasil](https://agenciabrasil.ebc.com.br/direitos-humanos/noticia/2025-05/brasil-tem-144-milhoes-de-pessoas-com-deficiencia) |
| Crianças e jovens de 0 a 14 anos | cerca de 40 milhões | Dado oficial, arredondado | [IBGE Educa (material para professores)](https://educa.ibge.gov.br/images/educa/professores/recursos/Criancas_no_Brasil_IBGEeduca_Recursos.pdf) |
| Crianças de 0 a 14 anos com diagnóstico de TEA | **cerca de 0,9 milhão** | **[estimativa]**: 40 milhões × média aproximada de 2,2% das três faixas | Cálculo deste documento |
| Prevalência nos EUA, como referência | 1 em 31 crianças de 8 anos (3,2%), dados de 2022 | Dado oficial dos EUA, com outra metodologia (revisão de registros), **não comparável** ao Censo | [CDC/MMWR](https://www.cdc.gov/mmwr/volumes/74/ss/ss7402a1.htm), [CDC ADDM](https://www.cdc.gov/autism/communication-resources/addm-network-factsheet.html) |

Leitura: o Censo mede **diagnóstico declarado**, não prevalência clínica. A diferença entre 2,6% (Censo, 5 a 9 anos) e 3,2% (CDC, 8 anos) sugere que ainda há subdiagnóstico, e portanto mais demanda futura **[inferência]**. O requisito também inclui outras condições do neurodesenvolvimento (TDAH, deficiência intelectual e outras). Não foi encontrado dado censitário brasileiro para elas, e este documento não estima esses números.

### 1.2 Profissionais (oferta e público-alvo dos usuários)

| Profissão | Quantidade | Referência | Fonte |
|---|---|---|---|
| Psicólogas(os) | 616.817 | Atualizado em 08/12/2026 | [CFP, "A psicologia em números"](https://www2.cfp.org.br/infografico/quantos-somos) |
| Fonoaudiólogas(os) | 61.054 | Agosto de 2026 | [CFFa, quantitativo por conselho regional](https://fonoaudiologia.org.br/Anexos/202608/CFFa_Quantitativo_Fonoaudiologos_no_Brasil_por_Conselho_Regional_202608.pdf) |
| Fisioterapeutas | cerca de 400 mil | Aproximado, citado pelo sistema COFFITO/CREFITOs em 12/2025 | [Metrópoles, conteúdo especial COFFITO](https://www.metropoles.com/conteudo-especial/sistema-coffito-crefitos-celebra-as-conquistas-em-50-anos-de-historia) |
| Terapeutas ocupacionais | cerca de 20 mil | Mesma fonte, aproximado | [Metrópoles, conteúdo especial COFFITO](https://www.metropoles.com/conteudo-especial/sistema-coffito-crefitos-celebra-as-conquistas-em-50-anos-de-historia) |
| Psicopedagogos, analistas do comportamento, acompanhantes terapêuticos | não informado | Não há conselho federal com contagem pública | — |

Nem todos esses profissionais atendem crianças atípicas. Os números servem como teto de ordem de grandeza, não como mercado endereçável.

### 1.3 Clínicas

Não foi encontrada contagem pública de clínicas multidisciplinares especializadas em crianças atípicas. Os indícios indiretos são:

- A Abramge relata um "boom de novas clínicas" depois da mudança de regras da ANS, e uma clínica do setor diz que antigas clínicas de fisioterapia "agora têm uma placa 'Clínica de ABA'" ([Futuro da Saúde](https://futurodasaude.com.br/diretrizes-tratamento-de-autismo/)).
- Um único fornecedor vertical, o Cliniconect, declara "mais de 5 mil usuários ativos" ([Cliniconect](https://www.cliniconect.com.br/sistema-para-clinica-de-autismo)). Esse número inclui outras especialidades.

**[hipótese]** Mercado endereçável de trabalho: de 3.000 a 8.000 clínicas com 5 ou mais profissionais que atendem crianças atípicas. Não há fonte para essa faixa. As entrevistas da seção 4.4 devem confirmá-la ou corrigi-la, por exemplo com o CNES por região.

### 1.4 Vetores de crescimento

| Vetor | O que diz | Efeito para o NeuroThay | Fonte |
|---|---|---|---|
| Lei 12.764/2012 (Política Nacional de Proteção dos Direitos da Pessoa com TEA) | Equipara a pessoa com TEA à pessoa com deficiência e garante atendimento multiprofissional | Base legal da demanda por equipe multidisciplinar | [Planalto](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/lei/l12764.htm) |
| ANS RN 469/2021 | Cobertura obrigatória ilimitada de sessões com psicólogos, fonoaudiólogos e terapeutas ocupacionais para TEA | Mais sessões por criança, logo mais registros | [Texto da RN 469](https://www.ans.gov.br/component/legislacao?format=raw&id=NDA2Mg==&task=textoLei&view=legislacao); [STJ, 2026](https://www.stj.jus.br/sites/portalp/Paginas/Comunicacao/Noticias/2026/13032026-Limitacao-de-sessoes-de-terapia-multidisciplinar-prescritas-a-paciente-com-TEA-e-abusiva.aspx) |
| ANS RN 539/2022 | A partir de 01/07/2022, cobertura de qualquer método ou técnica indicada pelo médico assistente para todo o CID F84, com sessões ilimitadas das quatro profissões | Amplia o público e os métodos (ABA, Denver, Integração Sensorial, CAA) | [ANS](https://www.gov.br/ans/pt-br/assuntos/noticias/beneficiario/ans-altera-regras-de-cobertura-para-tratamento-de-transtornos-globais-do-desenvolvimento); [DOU](https://www.in.gov.br/en/web/dou/-/resolucao-normativa-ans-n-539-de-23-de-junho-de-2022-410047154) |
| Custo para os planos | Levantamento da Abramge de nov/2023: TEA e TGD somam 9,13% do custo médico, contra 8,7% da oncologia, com crescimento de 74,38% | As operadoras auditam mais. Clínicas que comprovam evolução ficam em vantagem | [Futuro da Saúde](https://futurodasaude.com.br/diretrizes-tratamento-de-autismo/) |
| Despesa com terapias nos planos | R$ 24,8 bilhões em 2023 com sessões de fisioterapia, TO, nutrição, fono e psicologia, 67% a mais que cinco anos antes | Mercado pagador grande e em crescimento | [Valor Econômico](https://valor.globo.com/empresas/noticia/2024/07/29/despesa-com-tratamentos-para-tea-em-planos-de-saude-sobe-67percent-em-cinco-anos.ghtml) |
| Auditoria e evolução documentada | Clínicas fazem "avaliações periódicas para mostrar ao plano de saúde a evolução do paciente". A Abramge defende plano terapêutico individualizado "com objetivos a serem reavaliados periodicamente" | Coincide com os módulos 2 e 4 do requisito | [Futuro da Saúde](https://futurodasaude.com.br/diretrizes-tratamento-de-autismo/) |
| Judicialização | O STJ considera abusiva a limitação de sessões prescritas para TEA (2026) | A demanda por sessões tende a se manter | [STJ](https://www.stj.jus.br/sites/portalp/Paginas/Comunicacao/Noticias/2026/13032026-Limitacao-de-sessoes-de-terapia-multidisciplinar-prescritas-a-paciente-com-TEA-e-abusiva.aspx) |

O risco inverso também é real. A Abramge pressiona por diretrizes que limitem a carga horária ([Futuro da Saúde](https://futurodasaude.com.br/diretrizes-tratamento-de-autismo/)). Uma mudança regulatória pode reduzir o volume de sessões e a receita das clínicas.

---

## 2. Concorrentes

Critério: só entram produtos com página oficial consultada. "não informado" significa que a página consultada não diz. Não significa que o recurso não exista. Os preços são de tabela, por mês, na data de acesso.

### 2.1 Gestão de clínicas em geral (Brasil)

| Produto | Foco | Pontos fortes | Lacunas relevantes ao NeuroThay | Preço público | IA | Portal da família |
|---|---|---|---|---|---|---|
| [Afya iClinic](https://iclinic.com.br/precos) | Consultórios e clínicas, com foco médico | Marca forte, TISS a partir do Plus, teste grátis | Prontuário pensado para consulta médica, sem plano terapêutico por objetivo nem evolução multidisciplinar da criança | R$ 99 a R$ 299 por profissional ([preços](https://iclinic.com.br/precos)) | Sim, no Starter, segundo [Itaca](https://itaca.ai/prontuario-eletronico/iclinic) (fonte secundária) | não informado |
| [Feegow Clinic](https://feegowclinic.com.br/precos-e-planos) | Clínicas de todos os portes | TISS e gestão de glosas, financeiro, certificação SBIS | Mesmo modelo de consulta. Sem plano terapêutico individualizado | Practice R$ 175 por profissional; Pro R$ 399 e VIP R$ 499 com 2 profissionais incluídos, mais impostos ([preços](https://feegowclinic.com.br/precos-e-planos)) | Sim (Noa Notes, IA Patient Summary) | não informado |
| [Ninsaúde Clinic](https://www.ninsaude.com/pt-br/precos/) | Clínicas, cobrança por agenda | Desconto por volume; secretária e administrador não pagam | Sem foco em terapias infantis | R$ 199 por agenda sem fidelidade; de R$ 169 a R$ 45 com fidelidade de 12 meses ([preços](https://www.ninsaude.com/pt-br/precos/)) | Sim (secretária IA por R$ 999, copiloto médico por R$ 99) | não informado |
| [Amplimed](https://www.amplimed.com.br/planos-e-recursos/) | Consultórios e clínicas | Ecossistema com prescrição e carteira de saúde do paciente (AmpliSaúde) | Foco médico | A partir de R$ 89 por profissional (consultório); clínicas sob consulta, segundo [Doctor System](https://doctoriasystem.com.br/blog/quanto-custa-sistema-para-clinica) (fonte secundária) | Sim (Amélia IA) | Parcial: carteira de saúde do paciente (AmpliSaúde) |
| [GestãoDS](https://www.gestaods.com.br/planos-e-precos) | Médicos com pacientes recorrentes | Quatro planos, WhatsApp pela API oficial | Foco médico | Não publicado; cobrança por usuário ([planos](https://www.gestaods.com.br/planos-e-precos)) | Transcrição no plano Performance, segundo [Itaca](https://itaca.ai/prontuario-eletronico/gestaods) | não informado |
| [PsicoManager](https://www.psicomanager.com.br/planos) | Psicólogos e clínicas multiprofissionais | Preço baixo, app do paciente, financeiro | Foco em psicoterapia de adultos e no paciente como usuário; sem responsável legal nem plano por objetivo multidisciplinar **[inferência pela página]** | Individual R$ 89 a R$ 119; plano Clínica sob consulta ([planos](https://www.psicomanager.com.br/planos)) | Sim (créditos de IA) | App para pacientes (não para responsáveis) |

### 2.2 Verticais de TEA/ABA (Brasil)

| Produto | Foco | Pontos fortes | Lacunas relevantes ao NeuroThay | Preço público | IA | Portal da família |
|---|---|---|---|---|---|---|
| [BlueSmiles](https://bluesmiles.com.br/) | Clínicas ABA e equipes multidisciplinares | PEI, coleta comportamental, gráficos automáticos, TISS e prevenção de glosas, app BlueFamily | Centrado em ABA; não informa permissão por equipe da criança nem auditoria de leitura | De R$ 59,90 a R$ 79,90 de tabela (promoção anual de R$ 49,90 a R$ 69,90); a unidade de cobrança não aparece na página ([Black November](https://www.bluesmiles.com.br/black-november)) | Sim (gerador de PEI com IA, secretária de WhatsApp) | Sim (app BlueFamily) |
| [Cliniconect](https://www.cliniconect.com.br/sistema-para-clinica-de-autismo) | Clínicas de autismo, ABA e multidisciplinares | Protocolos (VB-MAPP e outros), PTS/PEI, coleta por tentativa, TISS, NFS-e, repasse, assinatura digital, "mais de 5 mil usuários ativos" | Muito completo. A lacuna seria apenas de UX e foco **[a validar]** | não informado | não informado | Gráficos para a família (segundo a página) |
| [ClinicAba](https://clinicaba.com.br/) | Clínicas de autismo e terapeutas autônomos | Registro por tentativa (ABC), protocolos, alertas de programas estagnados e revisões no prazo, convênios e repasse, PDF para pais e convênio, PWA | Concorrente direto com proposta muito parecida com o MVP | Há seção de planos, mas o valor não foi extraído na leitura; tratado como não informado | não informado | Sim (Portal dos Pais com a marca da clínica, PWA) |
| [NeuroFlow](https://somosneuroflow.com.br/) | Clínicas ABA e multidisciplinares, criado por uma clínica do RJ | Cobra por paciente ativo, com profissionais ilimitados; supervisão; convênios e liminares; agentes de IA | Portal só a partir do plano Pro | Starter R$ 497 (10 pacientes); Pro R$ 997 (20); Elite R$ 1.697 (40), mais R$ 12 a R$ 19 por paciente extra ([planos](https://somosneuroflow.com.br/)) | Sim. A página diz: "A IA sugere; a decisão clínica é sempre do profissional" | Sim (Pro em diante) |
| [BAVI](https://bavi.app/) | Clínicas ABA e equipes multidisciplinares | Sem taxa de implantação; acesso por papel com histórico de ações; IA que transcreve a evolução e só grava depois da revisão do profissional | Centrado em ABA | não informado (limites por número de pacientes) | Sim (evolução com IA revisada) | Sim |
| [Terapia ABA](https://terapiaaba.ia.br/) | Clínicas e profissionais de ABA | VB-MAPP e ABLLS-R, app de CAA offline, relatórios com IA (Gemini), declara auditoria e DPA | Sem gestão financeira, segundo o comparativo do próprio fornecedor ([comparar](https://terapiaaba.ia.br/comparar)) | R$ 149 (3 pacientes), R$ 399 (10), R$ 799 (50) ([planos](https://terapiaaba.ia.br/planos)) | Sim | Sim |
| [Tivita](https://tivita.com/clinicas-multidisciplinares) | Clínicas multidisciplinares, inclusive ABA | Agentes de IA (agendamento, autorização de guias, prontuário), conta digital, "mais de 1.000 clínicas" | Foco administrativo e financeiro | Plataforma a partir de R$ 599 por mês ([planos](https://tivita.com/planos/clinicas-e-redes)) | Sim (Júlia, Tais, Tom, Tom ABA) | Comunicação com a família (segundo a página) |
| [Clinibud](https://clinibud.com.br/software-clinica-autismo) | Clínicas de autismo e multidisciplinares | Preço por clínica com usuários ilimitados, agenda recorrente com vários terapeutas por criança, IA no WhatsApp | Prontuário por modelos, sem plano por objetivo explícito | De R$ 99,90 a R$ 249,90 (ou de R$ 89,90 a R$ 229,90 no anual) ([página](https://clinibud.com.br/software-clinica-autismo)) | Sim | Não; o contato é pelo WhatsApp |
| [CollectABA](https://www.collectaba.com/) | Coleta de dados ABA | App para aplicadores, relatórios para operadoras, foco em reduzir glosas | Centrado em ABA | não informado (sob demonstração) | não informado | "Comunicação direta com pais" |
| [Plataforma ABA](https://www.plataformaaba.com/) | Clínicas ABA | PEI, supervisão, faturamento, portal MyCare | Centrado em ABA | não informado | não informado | Sim (MyCare) |
| WayABA e ComportaTUDO | Coleta e protocolos ABA | Protocolos nativos | Centrados em ABA | WayABA: R$ 49,90 por aprendiz; ComportaTUDO: por paciente ativo, mínimo de 10 (fonte secundária, [ByDoctor](https://bydoctor.com.br/blog/software-para-clinica-aba-tea-melhores-opcoes)) | não informado | não informado |

### 2.3 Verticais de ABA (internacionais)

| Produto | Foco | Pontos fortes | Lacunas relevantes ao NeuroThay | Preço público | IA | Portal da família |
|---|---|---|---|---|---|---|
| [CentralReach](https://centralreach.com/platform) | ABA e IDD nos EUA, plataforma completa | Líder do segmento; IA (cari, NoteDraftAI, NoteGuardAI) ([system cards](https://centralreach.com/ai-system-cards)) | Faturamento e conformidade dos EUA (HIPAA); sem português, LGPD ou TISS **[inferência]** | Sob cotação, por usuário ativo ([política de preços](https://centralreach.com/legal/pricing-policy)) | Sim | Ferramentas para cuidadores ([platform](https://centralreach.com/platform)) |
| [Rethink Behavioral Health](https://www.rethinkbehavioralhealth.com/) | ABA e terapias pediátricas nos EUA | Mais de 1.500 protocolos com vídeo, treinamento de equipe e pais | Mesmo contexto dos EUA | Sob consulta ("varia conforme usuários, módulos e serviços") | Cita "AI tools" ([comparativo do fornecedor](https://www.rethinkbehavioralhealth.com/resources/rethinkbh-vs-alohaaba)) | Sim, Parent Portal ([página](http://rethinkbehavioralhealth.com/our-solutions/aba-data-collection)) |
| [Catalyst (DataFinch), hoje Ensora Data Collection](https://datafinch.com/aba-data-collection) | Coleta de dados ABA | Coleta configurável e muito difundida | Só coleta, sem gestão completa | Sob cotação; a página de preços foi retirada em 2026, segundo [Cadence](https://www.cadenceaba.com/compare/best-aba-data-collection-software) (fonte secundária) | não informado | não informado |
| [Motivity](https://www.motivity.net/pricing) | Coleta de dados e gestão ABA | Preço transparente por aprendiz, usuários ilimitados | Contexto dos EUA | US$ 24 (gestão), US$ 26 (coleta) ou US$ 50 (completo) por aprendiz ([preços](https://www.motivity.net/pricing)) | não informado | não informado |

### 2.4 O que a análise mostra

1. **Portal da família, PEI, gráficos de evolução e "IA revisada pelo profissional" já são padrão** entre os verticais brasileiros (BlueSmiles, ClinicAba, NeuroFlow, BAVI, Terapia ABA). Não servem como argumento de venda isolado.
2. **Os verticais nasceram do ABA.** O vocabulário é programa, tentativa, aprendiz e protocolo VB-MAPP. O requisito do NeuroThay é multidisciplinar e por objetivo, com medida definida pelo profissional (`04_mvp.md`, módulo 4). Isso pode atender melhor fono, TO, fisioterapia e psicopedagogia fora do ABA. É **a hipótese de diferenciação mais forte**, e ainda não foi validada.
3. **TISS, guias e repasse são o que paga a conta das clínicas conveniadas.** Quase todos os verticais têm. O MVP não tem.
4. **Faixas de preço observadas:**
   - genéricos: de R$ 89 a R$ 299 por profissional;
   - verticais por clínica ou por pacientes: de R$ 99 a R$ 1.697 por mês;
   - por aprendiz: de R$ 35 a R$ 50 no Brasil (ABAplay, segundo o [comparativo da Terapia ABA](https://terapiaaba.ia.br/comparar); WayABA) e de US$ 24 a US$ 50 nos EUA.
5. **Segurança e LGPD aparecem como frase de marketing** em quase todos ("Conformidade com LGPD"). Poucos detalham permissão por vínculo, trilha de auditoria de leitura ou exportação a pedido do responsável. BAVI e Terapia ABA citam histórico de acesso e DPA. Transformar isso em algo verificável (documentação pública, relatório de auditoria para o responsável) é um diferencial possível, mas de venda difícil. Pesa mais para gestores cautelosos e para as famílias.

---

## 3. Posicionamento e diferencial

### 3.1 Onde o NeuroThay se encaixa

```mermaid
quadrantChart
    title Posicionamento qualitativo
    x-axis Gestão administrativa --> Acompanhamento clínico
    y-axis Foco médico ou ABA --> Multidisciplinar por objetivo
    quadrant-1 Alvo do NeuroThay
    quadrant-2 Gestão multiprofissional
    quadrant-3 Gestão médica genérica
    quadrant-4 Verticais ABA
    iClinic Feegow Ninsaúde: [0.15, 0.15]
    PsicoManager: [0.3, 0.4]
    Tivita e Clinibud: [0.25, 0.6]
    BlueSmiles Cliniconect ClinicAba: [0.65, 0.45]
    NeuroFlow BAVI Terapia ABA: [0.75, 0.3]
    CentralReach e Rethink: [0.7, 0.2]
    NeuroThay MVP: [0.85, 0.8]
```

As posições são um juízo qualitativo, não uma medição. Proposta de posicionamento: **"o plano e a evolução de cada criança, construídos pela equipe inteira e compartilhados com a família na medida certa"**. Os quatro pilares, todos já no requisito:

| Pilar | Requisito de origem | Por que importa diante da concorrência |
|---|---|---|
| Multidisciplinar por objetivo | Módulos 2 e 4 | Verticais ABA tratam outras terapias como anexo **[a validar em entrevistas]** |
| Individualização (perfil sensorial, comunicação, interesses, adaptações) | Módulo 1 e seção 6 (Diferencial) | Poucos concorrentes mostram esse perfil como parte central do cadastro |
| Portal com conteúdo liberado pelo profissional | Módulo 6 | Concorrentes têm portal. A diferença está no controle do que é liberado e no registro de observações pelos pais |
| LGPD verificável | Seção 4 | Acesso por equipe da criança, auditoria de leitura, exportação a pedido do responsável, operador sem acesso clínico |

### 3.2 Riscos

| Risco | Gravidade | Comentário e mitigação |
|---|---|---|
| Mercado lotado de gestão de clínicas | Alta | Há mais de 10 verticais brasileiros de TEA/ABA e dezenas de genéricos. Mitigação: não competir em agenda e financeiro no início; vender acompanhamento clínico e portal como complemento, e validar se a clínica paga por isso |
| ABA domina a coleta de dados | Alta | Clínicas ABA precisam de registro por tentativa e protocolos (VB-MAPP etc.), o que **não está** no requisito. Sem isso, clínicas centradas em ABA dificilmente trocam de sistema. Ver "Pontos para decisão" |
| Ciclo de venda | Média | Trocar de sistema exige migrar dados e treinar a equipe; concorrentes oferecem migração e implantação grátis (NeuroFlow, BAVI). Venda consultiva, com o gestor e um coordenador clínico |
| Dependência de convênios | Média | Diretrizes da ANS podem reduzir a carga horária ([Futuro da Saúde](https://futurodasaude.com.br/diretrizes-tratamento-de-autismo/)), o que corta receita das clínicas e a disposição de pagar |
| Capacidade de execução | Alta | Projeto de uma pessoa contra empresas com equipes. Mitigação: escopo do MVP enxuto e pilotos pequenos |
| Regulatório (seção 3.3) | Média | Controlável por desenho do produto |

### 3.3 Regras regulatórias que afetam o produto

| Norma | O que exige | Impacto no NeuroThay |
|---|---|---|
| [Resolução CFP 01/2009](http://site.cfp.org.br/wp-content/uploads/2009/04/resolucao2009_01.pdf) | Registro documental obrigatório dos serviços psicológicos, sob responsabilidade do psicólogo | O registro de sessão precisa identificar o autor, ter data e ser imutável (correções viram nova versão) |
| [Manual Orientativo do CFP (2025)](https://site.cfp.org.br/wp-content/uploads/2025/11/Manual_Orientativo.pdf) | Guarda do registro documental por 5 anos; "os prontuários em saúde (psicológico ou multiprofissional) devem ser guardados por até 20 anos, conforme legislação vigente" | A política de retenção padrão deve ser de 20 anos para prontuário multiprofissional. Excluir conta de clínica não pode apagar prontuário sem o devido processo |
| [Resolução CFP 06/2019](https://www.in.gov.br/web/dou/-/resolucao-n-6-de-29-de-marco-de-2019-69440920) | Regras para documentos escritos (relatório, laudo, atestado, declaração, parecer) e sua guarda (art. 15) | O "relatório de evolução" em PDF é montado e assinado pelo profissional. O sistema não pode gerar laudo nem documento psicológico de forma automática. Na fase 2, a IA só faz rascunho |
| [Lei 13.787/2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13787.htm) | Prontuário digital com integridade, autenticidade e confidencialidade (art. 2º); eliminação só depois de pelo menos 20 anos do último registro (art. 6º) | Reforça o prazo de 20 anos, a trilha de auditoria e o histórico de alterações |
| [LGPD, Lei 13.709/2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm) | Dados de saúde são sensíveis (art. 11); dados de crianças exigem o melhor interesse e consentimento de um dos pais ou do responsável (art. 14) | Consentimento do responsável registrado, minimização de acesso, exportação a pedido, contrato de operador com a clínica |
| [Anvisa RDC 657/2022](https://www.in.gov.br/web/dou/-/resolucao-de-diretoria-colegiada-rdc-n-657-de-24-de-marco-de-2022-389603457) | Regula software como dispositivo médico (SaMD). Não se aplica a software "exclusivamente para gerenciamento administrativo e financeiro" (art. 1º, § 2º, III), entre outras exceções | Ver abaixo |

**Por que o NeuroThay fica fora da RDC 657/2022.** Nas Perguntas e Respostas da Anvisa, uma plataforma "que se limite a agenda, marcação, construção de prontuário eletrônico, registro de situação do paciente e comunicação" é descrita como fora das regras das RDC 185/2001 e 657/2022 ([Anvisa, P&R SaMD](https://www.gov.br/anvisa/pt-br/centraisdeconteudo/publicacoes/produtos-para-a-saude/manuais/software-como-dispositivo-medico-perguntas-e-respostas/@@display-file/file); nova versão de 2026 [anunciada aqui](https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/2026/anvisa-publica-nova-versao-de-perguntas-e-respostas-sobre-software-como-dispositivo-medico)). O enquadramento muda quando o software tem finalidade médica própria, como diagnosticar, triar ou indicar tratamento.

O NeuroThay evita isso por regra de produto, já registrada em `00_requisitos.md` e `04_mvp.md`:

- nenhum diagnóstico, triagem, prescrição ou recomendação de tratamento gerada automaticamente;
- os diagnósticos são **campos informados**, com a fonte registrada (responsável ou profissional);
- a IA da fase 2 só **organiza, resume e redige rascunhos**, e todo rascunho é aceito, editado ou descartado por um profissional, com registro.

**[inferência]** Funções como "sugerir a próxima meta" ou "classificar o nível de suporte" a partir dos dados aproximariam o produto de SaMD. Por isso ficam fora do escopo. A revisão jurídica antes da fase 2 está em "Pontos para decisão".

---

## 4. Viabilidade comercial

### 4.1 Hipótese de preço

Referências da seção 2:

- genéricos cobram de R$ 89 a R$ 299 **por profissional**;
- verticais TEA cobram de R$ 99 a R$ 1.697 **por clínica** (Clinibud, Terapia ABA, NeuroFlow, Tivita);
- ou de R$ 35 a R$ 50 **por paciente** (WayABA, ABAplay).

**[hipótese]** Cobrança por clínica, em faixas por **profissionais clínicos ativos no mês**. Gestor, recepção e responsáveis não pagam. O preço não depende do número de crianças, para não punir clínicas que crescem nem desestimular o cadastro de famílias.

| Faixa | Profissionais clínicos | Preço/mês [hipótese] | Equivalente por profissional |
|---|---|---|---|
| Essencial | até 5 | R$ 390 | a partir de R$ 78 |
| Clínica | 6 a 15 | R$ 790 | de R$ 53 a R$ 132 |
| Centro | 16 a 30 | R$ 1.390 | de R$ 46 a R$ 87 |
| Rede | acima de 30 | sob proposta | — |

Justificativa: o MVP não tem financeiro nem TISS (fase 2), então precisa custar menos que um genérico por profissional e ficar perto da faixa média dos verticais. Durante o piloto, o uso é gratuito por 90 dias e a cobrança é manual (`04_mvp.md`). Ao fim do piloto, a conversão é a métrica de disposição a pagar.

### 4.2 Economia unitária

Todas as linhas abaixo são **[hipótese]**, salvo indicação.

| Premissa | Base | Pessimista | Observação |
|---|---|---|---|
| Ticket médio (ARPA) | R$ 690 | R$ 390 | Mistura das faixas da seção 4.1 |
| Custo de infraestrutura por clínica | R$ 60 | R$ 120 | Custo fixo estimado entre R$ 2.000 e R$ 3.000 por mês em sa-east-1 (Postgres gerenciado com PITR, computação, armazenamento S3 e e-mail), dividido por 30 a 40 clínicas. Valores a recalcular em [preços do RDS](https://aws.amazon.com/rds/postgresql/pricing/) |
| Suporte e implantação diluída | R$ 60 | R$ 90 | Cerca de 1,5 h por clínica por mês |
| Impostos e meios de pagamento | 12% | 16% | Simples Nacional, mais boleto ou cartão. A alíquota real depende do enquadramento: confirmar com um contador |
| Margem bruta por clínica | **cerca de R$ 487 (71%)** | **cerca de R$ 118 (30%)** | ARPA menos infraestrutura, suporte e impostos |
| Churn mensal | 3% | 5% | Não há fonte pública no setor. É a premissa mais sensível |
| Vida média (1/churn) | 33 meses | 20 meses | — |
| LTV (margem × vida) | cerca de R$ 16.100 | cerca de R$ 2.400 | — |
| CAC | R$ 3.000 | R$ 4.000 | Venda feita pelo fundador: deslocamento, demonstrações, eventos |
| **LTV/CAC** | **cerca de 5,4** | **cerca de 0,6** | Referência comum de SaaS: maior que 3 |
| Payback do CAC | cerca de 6 meses | mais de 30 meses | — |

Leitura: o negócio só fecha a conta se o ticket ficar perto de R$ 700 **e** o churn ficar baixo. Ambos dependem de o acompanhamento clínico ser percebido como indispensável. Com o ticket da faixa mais barata, o modelo não para em pé.

**[estimativa]** Meta de 24 meses: 30 clínicas × R$ 690 × 12 = cerca de R$ 248 mil por ano de receita recorrente. É uma meta de projeto de portfólio com receita, não de empresa com capital de risco.

### 4.3 Entrada no mercado

```mermaid
flowchart LR
    A["Entrevistas<br/>10 clínicas + 5 famílias"] --> B["Pilotos<br/>1 a 3 clínicas, 90 dias"]
    B --> C{"Metas do piloto<br/>atingidas?"}
    C -- Sim --> D["Conversão paga<br/>e estudos de caso"]
    C -- Não --> E["Ajustar ou<br/>reposicionar"]
    D --> F["Indicação entre clínicas<br/>e associações de pais"]
    F --> G["Conteúdo técnico<br/>LinkedIn e GitHub"]
```

| Canal | Como | Observação |
|---|---|---|
| Rede pessoal do idealizador | Clínicas e profissionais que a família já conhece | Pilotos mais fáceis. **Conflito de interesse**: os dados do próprio filho não devem estar no piloto sem decisão explícita, e a clínica precisa se sentir livre para criticar |
| Associações de pais | AMAs regionais ([AMA](https://ama.org.br/)) e grupos de famílias | As famílias pedem o portal à clínica: tração de baixo para cima. Sem patrocínio nem uso de dados das associações |
| Indicação entre clínicas | Desconto por indicação **[hipótese]** | Clínicas do mesmo nicho conversam entre si |
| Conteúdo técnico | Posts da sequência já prevista em `00_requisitos.md` (LinkedIn e GitHub) | Gera credibilidade técnica, com dados só fictícios |
| Eventos do setor | Congressos de ABA, fono e TO | Fase posterior; custo de CAC alto |

### 4.4 Plano de validação (antes de qualquer código além do MVP)

**Entrevistas (N = 15):** 10 clínicas (gestor e um profissional de áreas diferentes) e 5 famílias. As perguntas cobrem:

1. Hoje, onde ficam o plano terapêutico e a evolução? Planilha, papel ou qual sistema?
2. Quanto tempo leva montar um relatório de evolução para a família ou para o convênio?
3. Profissionais de áreas diferentes enxergam os objetivos uns dos outros?
4. O que a família recebe hoje, e o que reclama?
5. Que sistema usam e quanto pagam? Trocariam, ou usariam em paralelo?
6. Qual preço inviabilizaria a adoção? (Van Westendorp simplificado)

**Critério para seguir:** pelo menos 6 das 10 clínicas relatam dor no acompanhamento multidisciplinar **e** pelo menos 3 aceitam o piloto.

**Métricas de sucesso do piloto (90 dias) [hipótese de meta]:**

| Métrica | Meta |
|---|---|
| Sessões realizadas com registro no sistema | ≥ 80% |
| Profissionais ativos por semana / cadastrados | ≥ 70% |
| Crianças com plano terapêutico ativo e revisão agendada | ≥ 90% das crianças do piloto |
| Responsáveis convidados que ativam o portal | ≥ 50% |
| Responsáveis que voltam ao portal no mês | ≥ 30% |
| Tempo para montar o relatório de evolução | redução ≥ 50% em relação ao método atual, segundo os profissionais |
| Incidentes de acesso indevido | zero |
| Clínicas do piloto que aceitam pagar ao fim | ≥ 2 de 3 (ou 1 de 1) |

---

## 5. Funcionalidades essenciais

A classificação usa só os itens de `00_requisitos.md` e se apoia na seção 2. A coluna "MVP" repete `04_mvp.md` para referência.

- **Essencial para vender**: sem isso, a clínica nem considera o produto, porque todos os concorrentes têm.
- **Diferencial**: é o que pode fazer a clínica escolher o NeuroThay.
- **Pode esperar**: o valor existe, mas não decide o piloto.

| Módulo / item | Classe | MVP | Justificativa |
|---|---|---|---|
| **1. Cadastro da criança:** dados pessoais, responsáveis legais, diagnósticos com fonte, histórico de atendimentos | Essencial | Sim | Básico de qualquer sistema |
| 1. Nível de suporte, comunicação, sensibilidades sensoriais, preferências, adaptações, histórico de desenvolvimento | Diferencial | Sim | Concorrentes focam protocolo e programa. Perfil individual rico é o pilar da seção 6 do requisito |
| **2. Plano terapêutico:** objetivos, metas de curto, médio e longo prazo, estratégias, adaptações, frequência | Essencial | Sim | Verticais têm PEI. Sem plano, não há venda para clínica de TEA |
| 2. Plano multidisciplinar por objetivo, com versões e revisão periódica por profissionais de áreas diferentes | Diferencial | Sim | Principal hipótese de diferenciação frente aos verticais ABA (seção 2.4) |
| 2. Registro de habilidades e atividades realizadas | Essencial | Sim | Evidência para família e convênio |
| **3. Gestão dos profissionais** com permissões específicas | Essencial | Sim | Todos têm perfis |
| 3. Permissão pelo vínculo com a equipe da criança | Diferencial | Sim | Poucos detalham. Reforça a LGPD |
| **4. Evolução:** registro de sessão, gráfico por objetivo e habilidade, frequência, objetivos alcançados | Essencial | Sim | Padrão entre os verticais. É o que o convênio pede |
| 4. Relatórios comparativos por período | Essencial | Sim | Exigido em auditorias ([Futuro da Saúde](https://futurodasaude.com.br/diretrizes-tratamento-de-autismo/)) |
| 4. Observações dos profissionais | Essencial | Sim | Registro documental (CFP 01/2009) |
| **5. IA:** resumir evoluções, rascunho de relatório | Pode esperar | Fase 2 | Já é comum nos concorrentes, então não diferencia; tem custo de DPA e avaliação. Sem ela no piloto, o produto ainda se sustenta |
| 5. IA: tendências, objetivos a reavaliar, consolidação multidisciplinar | Diferencial (fase 2) | Fase 2 | A consolidação **multidisciplinar** pode diferenciar se o plano multidisciplinar se provar valioso. Cuidado com a RDC 657 (seção 3.3) |
| **6. Portal dos responsáveis:** agenda, relatórios liberados, comunicados | Essencial | Sim | Os verticais já têm. Sem portal, o produto perde na comparação |
| 6. Atividades para casa e observações registradas pelos pais | Diferencial | Sim | Fecha o ciclo casa e clínica; poucos concorrentes destacam a observação dos pais |
| **7. Gestão:** agenda, agendamento, controle de faltas, pacientes, funcionários | Essencial | Sim | Básico. Sem agenda, o registro de sessão não tem âncora |
| 7. Indicadores de desempenho básicos | Essencial | Sim (básicos) | O gestor é quem compra |
| 7. Controle financeiro e relatórios administrativos completos | **Essencial para vender em escala; pode esperar no piloto** | Fase 2 | Os concorrentes verticais têm TISS, repasse e financeiro. No piloto, o NeuroThay convive com o sistema atual da clínica. Para competir sozinho, precisa disso (ver "Pontos para decisão") |
| **Segurança e LGPD:** isolamento, controle de acesso, criptografia, auditoria, histórico, backup, retenção | Essencial | Sim | Obrigação legal (LGPD, Lei 13.787/2018) |
| Segurança verificável (auditoria de leitura, exportação a pedido do responsável, operador sem acesso clínico) | Diferencial | Sim | Raro de ver documentado nos concorrentes |
| **Design e UX** simples, sem poluição visual | Diferencial | Sim | Na comparação com produtos que fazem tudo, a simplicidade pode decidir |
| App mobile nativo | Pode esperar | Fase 3 | ClinicAba e Terapia ABA mostram que PWA ou app simples bastam no início |

---

## 6. Nome: verificação de "NeuroCare"

Verificação feita em 28/12/2026 na [busca de marcas do INPI](https://servicos.busca.inpi.gov.br/marcas?q=neurocare), com 14 processos encontrados para "neurocare". Os 10 da primeira página foram analisados; os outros 4 não. Também foi feita busca na web.

| Achado | Situação | Classe ou ramo | Fonte |
|---|---|---|---|
| NEUROCARE, Aché Laboratórios | Registro em vigor | Medicamentos para o sistema nervoso e serviços de publicidade | [INPI](https://servicos.busca.inpi.gov.br/marcas/818471956) |
| NC NEUROCARE, Nestlé | Registro em vigor | Classe 31 (alimentos para animais) | [INPI](https://servicos.busca.inpi.gov.br/marcas/913303453) |
| NEUROCARE EM PEDIATRIA | **Registro em vigor (2026 a 2036)** | Classe 41: treinamentos e mentoria "para tratamento para crianças autistas" | [INPI](https://servicos.busca.inpi.gov.br/marcas/936351209) |
| Kids Neurocare (instituto de neuropediatria e desenvolvimento infantil) | Indeferido, aguardando recurso | Classe 44, saúde | [INPI](https://servicos.busca.inpi.gov.br/marcas/932297870) |
| NeuroCare consultórios integrados (psicologia, TO, psicopedagogia) | Indeferido, aguardando recurso | Classe 44 | [INPI](https://servicos.busca.inpi.gov.br/marcas/935337768) |
| NC Neuro Care, Neuro Care Serviços Médicos | Registro em vigor | Classe 44 | [busca "neuro care" no INPI](https://servicos.busca.inpi.gov.br/marcas?q=neuro%20care) |
| Clínicas em funcionamento com o nome | — | Neurologia em Aracaju (usa ®), clínica em Campo Grande (RJ), Neuro Care Med | [neurocare.com.br](https://www.neurocare.com.br/institucional), [clinicamedicaneurocare.com.br](https://www.clinicamedicaneurocare.com.br/) |
| App "NeuroCare" (França) para famílias de crianças com autismo e TDAH, publicado na Google Play em português | Ativo, atualizado em 29/11/2026 | Mesmo público | [Google Play](https://play.google.com/store/apps/details?id=com.neurocare.mobile&hl=pt_BR) |
| "NeuroFlow", concorrente brasileiro de software ABA | Ativo | Mesmo segmento; prefixo "Neuro" já saturado | [somosneuroflow.com.br](https://somosneuroflow.com.br/) |

**Conclusão: risco alto.** Não foi encontrado registro de "NeuroCare" nas classes de software (9 e 42) entre os processos analisados. Ainda assim:

- o nome é fraco em distintividade;
- já existe em saúde (classe 44) e em serviços para crianças autistas (classe 41);
- há um app homônimo para o mesmo público.

Um pedido no INPI tende a sofrer oposição ou indeferimento por colidência, e o nome confunde no Google e nas lojas de apps. Para um projeto de portfólio, o nome pode ficar como **codinome interno**. Para uso comercial, convém trocá-lo.

Alternativas: "Pontos para decisão", item 1.

**Decisão do idealizador (28/12/2026):** o produto passou a se chamar **NeuroThay**. Uma busca na web por "NeuroThay" não encontrou empresa, produto nem app com esse nome (os resultados mais próximos foram NeuroThera e NeuroThaw, empresas de biotecnologia e de dispositivos nos EUA). Antes de pedir o registro, ainda é preciso fazer uma busca de anterioridade no INPI nas classes 9, 42 e 44.

---

## Pontos para decisão

1. **Nome comercial.** *Decidido em 28/12/2026: NeuroThay.* As alternativas avaliadas antes da decisão tinham **zero resultados** na busca rápida do INPI em 28/12/2026, sem avaliação de anterioridade fonética nem de domínio:
   - **Plurivo** (plural + vivo: equipe múltipla, criança única), [INPI: 0 resultados](https://servicos.busca.inpi.gov.br/marcas?q=plurivo);
   - **Evolumi** (evolução), [INPI: 0 resultados](https://servicos.busca.inpi.gov.br/marcas?q=evolumi);
   - **Cuidaplano** (descritivo), [INPI: 0 resultados](https://servicos.busca.inpi.gov.br/marcas?q=cuidaplano).

   "Atipicus" foi descartado: já existe um estúdio de produtos digitais para saúde com esse nome no Chile ([LinkedIn](https://www.linkedin.com/company/atipicus)). Antes de registrar, é preciso fazer busca profissional de anterioridade nas classes 9, 42 e 44.
2. **Faturamento de convênio (TISS, guias, glosas).** O requisito fala em "controle financeiro", e `04_mvp.md` coloca "convênios" na fase 2, mas o padrão TISS não está explícito. A análise mostra que isso é básico para clínicas conveniadas. Ele entra no escopo da fase 2?
3. **Coleta de dados ABA por tentativa e protocolos padronizados (VB-MAPP, ABLLS-R, Portage).** Não estão no requisito. Sem eles, clínicas centradas em ABA dificilmente adotam o NeuroThay. Decidir entre: (a) incluir no futuro; (b) focar em clínicas multidisciplinares não centradas em ABA. Protocolos de terceiros podem ter questões de licença: a ClinicAba, por exemplo, usa itens próprios "nos moldes de" e não reproduz os manuais ([ClinicAba](https://clinicaba.com.br/)).
4. **Lembretes e confirmação por WhatsApp.** Não estão no requisito. Reduzem faltas e aparecem em quase todos os concorrentes. Avaliar para depois do piloto.
5. **Importação e migração de dados de outros sistemas.** Não está no requisito. Os concorrentes oferecem isso de graça (NeuroFlow, BAVI) ou cobram (Ninsaúde, R$ 1.200). Afeta o ciclo de venda.
6. **Modelo e valores de preço** da seção 4.1: aprovar a cobrança por clínica em faixas de profissionais ativos, ou testar a cobrança por criança ativa no piloto.
7. **Segmento-alvo inicial:** clínicas particulares, conveniadas ou ambas. Isso muda a prioridade do item 2.
8. **Piloto na rede pessoal do idealizador:** regras para evitar conflito de interesse e para manter os dados do próprio filho fora do piloto, salvo decisão explícita.
9. **Revisão jurídica antes da fase 2 (IA):** confirmar o enquadramento fora da RDC 657/2022 com a versão de 2026 das Perguntas e Respostas da Anvisa, e revisar contrato de operador (LGPD) e DPA com o fornecedor do modelo.
10. **Prazo de retenção padrão:** adotar 20 anos para todo o prontuário multiprofissional (Lei 13.787/2018 e Manual do CFP) e definir o que acontece com os dados quando uma clínica cancela a assinatura.
