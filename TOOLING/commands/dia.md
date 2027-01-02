---
description: Resumo para começar o dia
---

Rode `bin/cosmos inbox pull`, que traz as capturas do celular. Se algum app vier com `error`, avise em uma linha e siga.

Depois consulte `bin/cosmos task list`, `bin/cosmos decision list`, `bin/cosmos inbox list`, `bin/cosmos habit list`, `bin/cosmos person list`, `bin/cosmos approval list`, `bin/cosmos status` e `git log -10 --format="%ad %s" --date=short --invert-grep --grep=guard`.

Escreva um resumo que caiba numa tela, omitindo as partes vazias:

- **Focos da semana:** os que a última revisão escolheu e continuam em aberto (`agenda.focus` de `bin/cosmos context`).
- **Hoje:** todas as tarefas com `due_date` vencido ou de hoje, das mais antigas para as mais novas. A lista já vem nessa ordem e só com as abertas.
- **Esperando você:** decisões em `proposed` e aprovações pendentes.
- **Rotinas:** o que `agenda.routines` mostra. Para cada uma, `bin/cosmos run show <RUN-...>`: o relatório em até três linhas e as propostas `pending`, numeradas. Pergunte quais aceitar e grave só o que a pessoa disser: `bin/cosmos run accept <RUN-...> 1 3`, `bin/cosmos run decline <RUN-...> 2 --reason "..."`.
- **Em andamento:** o que mudou por último e o próximo passo registrado.
- **Hábitos:** os ativos que ainda não chegaram à meta da semana (`this_week` e `times_per_week`).
- **Aniversários:** de hoje e dos próximos sete dias.
- **Inbox:** quantos itens esperam. Se forem muitos, lembre do `/triagem`.

Não crie prazos nem prioridades que não estejam registrados. Termine perguntando por onde a pessoa quer começar, e não altere mais nada.
