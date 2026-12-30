---
description: Registra uma reunião ou conversa
argument-hint: <com quem e sobre o quê>
---

Reunião: $ARGUMENTS

Peça o relato livre e pergunte o que faltar entre: quando foi, quem participou, o que ficou combinado e o que está em aberto.

Mostre o registro e, com o ok, grave:

`bin/cosmos meeting create --title "<assunto>" --body "<participantes, combinados e pendências>"`

Se alguém que participou tem ficha em `bin/cosmos person list`, cite `[[PER-...]]` no corpo e registre a conversa nela: `bin/cosmos person log <PER-...> --text "<uma linha> [[MTG-...]]"`.

Separe o que foi dito do que é interpretação. Ao final, ofereça registrar as decisões (`/decidi`) e as tarefas (`/tarefas`), com `--source-refs <MTG-...>`.
