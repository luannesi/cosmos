---
description: Reúne o que o cérebro tem sobre uma pessoa ou assunto
argument-hint: <nome ou assunto>
---

Buscar: $ARGUMENTS

Se for uma pessoa, veja se ela está em `bin/cosmos person list`; a ficha traz os registros com data, e buscar pelo ID acha quem a cita. Rode também `bin/cosmos search "<termo>"` e abra os resultados úteis com `bin/cosmos <tipo> show <ID>`. Se o nome servir para mais de uma pessoa ou assunto, pergunte qual é.

Responda em até uma tela, citando o ID de cada informação:

- **Resumo:** quem é ou do que se trata.
- **Linha do tempo:** os registros mais recentes primeiro, com data.
- **Em aberto:** tarefas, prazos e combinados sem conclusão.

Se fizer uma dedução, diga que é dedução. Se não houver registro, diga isso e ofereça criar uma nota ou, para uma pessoa, a ficha: `bin/cosmos person create --title "<nome>" --relationship "<quem é>"`.
