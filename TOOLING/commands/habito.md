---
description: Marca um hábito feito, ou mostra como vão os hábitos
argument-hint: [hábito e dia]
---

Pedido: $ARGUMENTS

- **Sem pedido:** rode `bin/cosmos habit list` e mostre, para cada um, os dias feitos nesta semana (`this_week`) e a meta (`times_per_week`).
- **Marcar:** ache o hábito na lista e rode `bin/cosmos habit log <HAB-...>`. Para outro dia, `--date AAAA-MM-DD`; para guardar um detalhe, `--text "..."`. Repetir o mesmo dia não duplica.
- **Criar:** `bin/cosmos habit create --title "<hábito>" --times-per-week <1 a 7> --area <slug>`.
- **Pausar ou encerrar:** `bin/cosmos habit update <HAB-...> --field status=paused` (ou `archived`).

Hábito novo depende de pedido da pessoa. Mostre os números sem julgar nem dar sermão.
