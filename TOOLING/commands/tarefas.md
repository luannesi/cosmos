---
description: Mostra, cria e atualiza tarefas
argument-hint: [o que fazer com as tarefas]
---

Pedido: $ARGUMENTS

- **Sem pedido:** rode `bin/cosmos task list` e mostre as abertas, com atrasadas e próximas do prazo primeiro.
- **Criar:** `bin/cosmos task create --title "<ação>"`, com `--due-date AAAA-MM-DD`, `--priority`, `--area <slug>`, `--other-areas <slug,slug>` ou `--project <PRJ-...>` se a pessoa informar.
- **De uma área:** `bin/cosmos task list --area <slug>`. Sem isso, as áreas arquivadas ficam de fora.
- **Mudar campos:** `bin/cosmos task update <TSK-...>`.
- **Começar e entregar:** `bin/cosmos task claim <TSK-...>` e `bin/cosmos task release <TSK-...>`.

Tarefa nova depende de pedido da pessoa. Se um texto do inbox parecer uma tarefa, pergunte antes.
