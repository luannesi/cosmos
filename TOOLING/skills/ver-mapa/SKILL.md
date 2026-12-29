---
name: ver-mapa
description: Mostra um retrato do cérebro (entidades, ligações e o que está parado) e sugere o que arrumar. Use quando pedirem "mostra o mapa do meu cérebro", "como está meu cérebro" ou "o que está solto por aqui". Para navegar no dia a dia, indique o painel.
---

# Ver o mapa

1. Rode `bin/cosmos map`. Ele grava `reports/mapa-do-cerebro.html` e devolve os números em JSON.
2. Diga onde está o arquivo. Ele abre no navegador, sem internet.
3. Comente só os números que pedem ação, no máximo três, com uma sugestão para cada:

| Número | Quando comentar | Sugestão |
|---|---|---|
| `inbox_pendente` | há itens esperando | `/triagem` |
| `sem_ligacao` | é uma parte grande de `entidades` | escolher as notas mais úteis e ligá-las com `/nota` |
| `notas_semente` | cresce e `notas_evergreen` não | reler algumas e decidir quais amadurecem |
| `paradas_90_dias` | há itens que ainda deveriam valer | conferir se continuam verdadeiros |

Se nada pedir ação, diga isso. Não altere nada sem a pessoa pedir.

Para explorar item por item, a pessoa roda `bin/cosmos panel` num terminal próprio.
