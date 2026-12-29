---
description: Registra uma decisão e o motivo dela
argument-hint: <a decisão>
---

Decisão: $ARGUMENTS

O registro precisa responder o que foi escolhido, o motivo, as alternativas recusadas e o que muda. Pergunte só o que ainda não foi dito, uma coisa por vez, e aceite "não sei". Depois:

`bin/cosmos decision create --title "<escolha>" --field status=decided --field context="<motivo>" --field alternatives="<recusadas>" --field outcome="<o que muda>"`

Antes de gravar, rode `bin/cosmos search "<assunto>"`. Se a escolha substitui outra, mostre a antiga e inclua `--supersedes <DEC-...>`. Se ela ainda está em dúvida, deixe sem `status=decided`: a decisão fica como proposta.
