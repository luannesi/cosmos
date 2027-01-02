# UX first — a filosofia de uso

Você já fala, já decide e já aprende. O trabalho do COSMOS é guardar isso sem pedir que você vire
operador de ferramenta.

## 1. Conversa antes de estrutura

Você joga a ideia no `inbox/` com `/captura`, do jeito que ela saiu. Categoria, área e ligação com
outras notas vêm depois, na `/triagem`, com a sua autorização.

## 2. Padrões sensatos

A instalação cria um cérebro pessoal, organizado pelo método PARA, com o inbox na entrada. Dá para
usar sem conhecer as especificações. Agentes, políticas de risco e worker existem, mas só aparecem
quando você precisar deles.

## 3. Transparência

- Tudo é arquivo Markdown em um repositório Git. Você abre e edita em qualquer editor.
- Notas nascem como `draft`. Só você promove uma nota a `canonical`.
- As ações ficam registradas em `audit/events.jsonl`.
- Ações de risco passam por aprovação, e `bin/cosmos pause` suspende o sistema.

## Um dia típico

| Momento | O que você faz | O que acontece |
|---|---|---|
| Manhã | `/dia` | a IA mostra onde você parou, o que tem prazo e o que está parado |
| Durante o dia | `/captura` | a ideia vai para o `inbox/`, sem organizar |
| Longe do computador | Klip ou Tawk, no celular | a captura [entra no inbox](./captura-celular.md) no próximo `/dia` ou `/triagem` |
| Quando quiser | `/triagem` | cada item vira nota, fonte, tarefa ou arquivo |
| Antes de uma conversa | `/quem` | contexto sobre a pessoa ou o tema |
| Noite | `/fim` | aprendizados viram notas; decisões e tarefas são gravadas |

Para lembrar de algo, pergunte à IA na pasta do cérebro ou use `bin/cosmos search "tema"`. A busca entende erro de digitação e aceita filtros: `--area saude`, `--type note`, `--since 2026-12-01`.

## Próximo

- Começar: [COMECE_AQUI.md](../BOOTSTRAP/COMECE_AQUI.md)
- Os 13 princípios: [SPECS/GOLDEN_RULES.md](../SPECS/GOLDEN_RULES.md)
