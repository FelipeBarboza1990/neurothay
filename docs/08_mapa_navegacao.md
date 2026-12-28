# 8. Mapa de navegação

Cada perfil entra no sistema já na sua tela inicial. O menu lateral mostra só o que aquele perfil pode usar. No celular, o menu vira uma barra inferior de 4 ou 5 itens.

```mermaid
flowchart TB
    L[Login<br>e-mail + senha + 2º fator para equipe] --> R{Perfil}

    R -->|Gestor| G0[Dashboard da clínica]
    G0 --> G1[Agenda da clínica]
    G0 --> G2[Pacientes]
    G0 --> G3[Equipe e permissões]
    G0 --> G4[Relatórios administrativos]
    G0 --> G5[Configurações da clínica<br>salas, horários, LGPD]

    R -->|Recepção| S0[Agenda da clínica]
    S0 --> S1[Novo agendamento / faltas]
    S0 --> S2[Pacientes: cadastro administrativo<br>e responsáveis]

    R -->|Profissional| T0[Meu dia<br>dashboard do terapeuta]
    T0 --> T1[Minha agenda]
    T0 --> T2[Minhas crianças]
    T2 --> C0[Perfil da criança]
    T0 --> T3[Registrar sessão]

    C0 --> C1[Visão geral<br>comunicação, sensorial, interesses, adaptações]
    C0 --> C2[Plano terapêutico<br>objetivos, metas, estratégias, revisão]
    C0 --> C3[Evolução<br>gráficos por objetivo e habilidade, frequência]
    C0 --> C4[Sessões<br>histórico de atendimentos]
    C0 --> C5[Relatórios<br>gerar, liberar aos pais]
    C0 --> C6[Família<br>observações dos pais, comunicados, atividades para casa]
    C0 --> C7[Equipe da criança]

    R -->|Responsável| P0[Início<br>próxima sessão, novidades]
    P0 --> P1[Agenda]
    P0 --> P2[Evolução liberada]
    P0 --> P3[Relatórios liberados]
    P0 --> P4[Atividades para casa]
    P0 --> P5[Comunicados]
    P0 --> P6[Minhas observações]
    P0 --> P7[Privacidade<br>consentimentos, exportar dados]
```

## Telas e para que servem

| Tela | Perfil | Pergunta que a tela responde |
|---|---|---|
| Dashboard da clínica | Gestor | Como está a clínica nesta semana? Sessões realizadas, faltas, ocupação da agenda, pacientes ativos e planos com revisão vencida |
| Agenda | Gestor, Recepção, Profissional | Quem atende quem, quando e em qual sala? |
| Meu dia | Profissional | Quem eu atendo hoje, o que preciso registrar e quais planos estão com revisão vencida? |
| Perfil da criança | Profissional (e Gestor ou Recepção só na parte administrativa) | Quem é essa criança, do que ela gosta, o que a desregula e como se comunica? É a primeira coisa que um profissional novo precisa ver |
| Plano terapêutico | Profissional | Quais objetivos estão ativos, com que estratégias, e quando é a próxima revisão? |
| Registrar sessão | Profissional | Em até 2 minutos: presença, objetivos trabalhados, medida e observação |
| Evolução | Profissional, Responsável (versão liberada) | A criança está avançando em cada objetivo? Comparação entre dois períodos |
| Relatórios | Profissional, Gestor (administrativos), Responsável (liberados) | Documento por período, em PDF |
| Portal: Início | Responsável | O que tem de novo e quando é a próxima sessão? |

## Regras de navegação
- Profundidade máxima de 3 cliques até qualquer tela.
- A criança é o centro: tudo o que é clínico fica dentro do perfil dela, em abas, para ninguém procurar a mesma informação em três lugares.
- O nome da criança e um resumo das sensibilidades sensoriais ficam fixos no topo do perfil.
- Ação principal de cada tela em um único botão primário.
