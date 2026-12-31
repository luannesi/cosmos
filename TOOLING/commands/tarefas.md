---
description: Mostra, cria e atualiza tarefas
argument-hint: [o que fazer com as tarefas]
---

Pedido: $ARGUMENTS

- **Sem pedido:** rode `bin/cosmos task list` e mostre as tarefas na ordem em que vêm: só as abertas, com o prazo (`due_date`) mais próximo primeiro. Com `--all`, vêm também as concluídas.
- **Criar:** `bin/cosmos task create --title "<ação>"`, com `--due-date AAAA-MM-DD`, `--priority`, `--area <slug>`, `--other-areas <slug,slug>` ou `--project <PRJ-...>` se a pessoa informar.
- **De uma área:** `bin/cosmos task list --area <slug>`. Sem isso, as áreas arquivadas ficam de fora.
- **Mudar campos:** `bin/cosmos task update <TSK-...>`.
- **Concluir:** `bin/cosmos task done <TSK-...>`. Para desistir, `bin/cosmos task update <TSK-...> --field status=cancelled`.
- **Reabrir:** `bin/cosmos task update <TSK-...> --field status=todo`.
- **Começar:** `bin/cosmos task claim <TSK-...>`. Parou sem terminar? `bin/cosmos task release <TSK-...>` devolve a tarefa à fila.

Tarefa nova depende de pedido da pessoa. Se um texto do inbox parecer uma tarefa, pergunte antes.
