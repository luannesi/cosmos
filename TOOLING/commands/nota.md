---
description: Escreve ou melhora uma nota evergreen
argument-hint: <ideia ou assunto>
---

Assunto: $ARGUMENTS

1. Procure antes: `bin/cosmos search "<assunto>"`. Se já houver nota sobre a mesma ideia, proponha melhorá-la com `bin/cosmos note update <NTE-...> --body "..."`.
2. Para uma nota nova, mostre um rascunho com uma só ideia: título em forma de afirmação, corpo com as palavras da pessoa e `[[ID]]` das notas relacionadas.
3. Com o ok, grave: `bin/cosmos note create --title "..." --body "..."`. Se a ideia veio de uma fonte ou do inbox, acrescente `--source-refs <ID>`. Se for algo íntimo, `--sensitive yes` deixa o título fora do nome do arquivo e do histórico.
4. Confira com `bin/cosmos validate`.

A nota começa como `draft`. Passar para `active` ou `canonical` é decisão da pessoa (`--authority`), e `canonical` exige ao menos uma ligação.
