---
description: Cria um agente seu, com horário, o que ele lê e o que pode propor
---

Um agente lê uma parte do cérebro no horário combinado, escreve um relatório curto e deixa propostas. Nada muda até a pessoa aceitar.

Veja o que já existe com `bin/cosmos agent list` e `bin/cosmos automation list`. Se ela quer mudar um agente, use `bin/cosmos agent update <agent...>` com as mesmas opções; para desligar, `bin/cosmos automation disable <AUT-...>`.

Para criar, converse em poucas perguntas, uma por vez, e sugira a partir do que ela disse:

1. **Para que serve**, com as palavras dela. Vira `--instructions`.
2. **O que ele lê**: `task`, `inbox`, `project`, `note`, `decision`, `meeting`, `person`, `habit`, `review`, `source`. Só o necessário. Se for de uma área, `--area`, e ele não vê o resto.
3. **O que pode propor**: `task.create`, `task.reschedule`, `task.prioritize`, `task.done`, `note.create`, `inbox.archive`. Sem nenhum, só entrega o relatório.
4. **Quando**: `daily 08:00`, `mon-fri 08:00` ou `mon,thu 18:30`, no fuso dela.
5. **Se coordena outros**: `--coordinates agent.a,agent.b`. Eles rodam antes, cada um nos próprios limites, e ele lê os relatórios.

Mostre o resumo em português, sem os nomes em inglês, e só com o ok crie. O Claude Code vai pedir a confirmação dela:

`bin/cosmos agent create --name "..." --reads task,inbox --proposes task.create --schedule "mon-fri 08:00" --instructions "..."`

Ofereça experimentar na hora: `bin/cosmos automation run <AUT-...>`. Mostre o relatório e as propostas, e ajuste as instruções se for preciso. Cada execução gasta um pouco do plano do Claude dela.

Se for a primeira rotina deste computador, falta ligar o agendamento. Rode `bin/cosmos automation schedule`, mostre o comando (`command`) e diga onde colar (`where`). Quem cola é ela, num terminal próprio; não rode por ela. Explique em duas linhas: o computador confere as rotinas a cada 30 minutos enquanto estiver ligado, e o que perdeu por estar desligado roda depois, em até 12 horas. Agende em um computador só: dois rodariam a mesma rotina.

Nunca aceite uma proposta por conta própria.
