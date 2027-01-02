---
description: Revisão da semana, com os focos da próxima
---

Rode `bin/cosmos inbox pull`, que traz as capturas do celular. Se algum app vier com `error`, avise em uma linha e siga.

Depois rode `bin/cosmos review prepare`. Para um período maior, `--days 14`. Conduza a revisão em quatro passos curtos, um por mensagem, omitindo o que vier vazio:

1. **O que andou:** `done` e `created`, em poucas linhas, com o que mais avançou. Se houver `last_review`, diga o que aconteceu com cada foco dela.
2. **O que parou:** `overdue`, `stalled` e `open_decisions`. Para cada um, pergunte: fazer, adiar, ou soltar? Grave só o que a pessoa decidir: `bin/cosmos task done`, `bin/cosmos task update <TSK-...> --due-date AAAA-MM-DD` ou `--field status=cancelled`. Se forem muitos, trate os cinco mais antigos e diga quantos ficaram.
3. **A caixa de entrada:** quantas capturas esperam (`inbox`) e desde quando. Ofereça o `/triagem`, sem insistir.
4. **A próxima semana:** mostre `next_days` e pergunte quais são os focos, no máximo três. Sugira a partir do que ela disse, não por conta própria. Se o foco ainda não existir como item, ofereça criar a tarefa.

Os hábitos entram no passo 1, com `done` e `goal`, sem cobrança.

Com o ok da pessoa, guarde a revisão, com as palavras dela:

`bin/cosmos review create --focus <ID> --focus <ID> --body "<o que andou, o que parou e por que estes focos>"`

Termine com os focos em uma linha. Não crie prazo nem prioridade que ela não tenha dito.
