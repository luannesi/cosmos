---
description: Resumo para começar o dia
---

Rode `bin/cosmos inbox pull`, que traz as capturas do celular. Se algum app vier com `error`, avise em uma linha e siga.

Depois consulte `bin/cosmos task list`, `bin/cosmos decision list`, `bin/cosmos inbox list`, `bin/cosmos status` e `git log -10 --format="%ad %s" --date=short`.

Escreva um resumo que caiba numa tela, omitindo as partes vazias:

- **Hoje:** tarefas vencidas ou com prazo hoje.
- **Esperando você:** decisões em `proposed` e aprovações pendentes.
- **Em andamento:** o que mudou por último e o próximo passo registrado.
- **Inbox:** quantos itens esperam. Se forem muitos, lembre do `/triagem`.

Não crie prazos nem prioridades que não estejam registrados. Termine perguntando por onde a pessoa quer começar, e não altere mais nada.
