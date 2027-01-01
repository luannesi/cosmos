# COSMOS

Um segundo cérebro em arquivos de texto, operado por conversa com a IA. Suas notas, decisões, tarefas e áreas da vida ficam em Markdown, num repositório Git seu. A IA lê e escreve nele dentro de limites que você controla.

**Para começar:** abra o Claude Code nesta pasta e diga **"monta meu segundo cérebro"**. O passo a passo está em [COMECE_AQUI.md](./BOOTSTRAP/COMECE_AQUI.md).

## O que ele faz

- **Captura sem organizar.** O que chega vai para o inbox. A organização vem depois, com a sua autorização.
- **Guarda o motivo.** Decisões têm contexto, e uma nota substituída continua no histórico.
- **Protege o cérebro.** Um guard avalia cada comando da IA, e na dúvida nega. O que muda regra ou proteção só passa com a sua confirmação, e `cosmos pause` suspende o sistema.
- **Evolui sem perder conteúdo.** `cosmos upgrade` leva o seu cérebro à versão nova do kit, mostra o plano antes e pode ser desfeito.
- **Mostra o conjunto.** `cosmos panel` abre um painel local no navegador, sem instalar nada a mais.

## Como é feito

| Parte | Papel |
|---|---|
| Acervo | o conhecimento: entidades, validação, busca e histórico |
| Runtime | a execução: tarefas, risco, aprovações e automações |
| Integração | hooks, comandos e skills para o Claude Code |

Tudo passa por um comando só, `cosmos`.

Este repositório é o **kit**. Cada cérebro é um repositório separado, criado por `cosmos init`, e leva a própria cópia das ferramentas.

```
BOOTSTRAP/   instalação guiada
TOOLING/     CLI, painel, hooks, comandos, skills e testes de unidade
SPECS/       especificações e princípios
GUIDES/      uso, personalização, atualização e solução de problemas
at-suite/    testes de aceitação
```

## Situação

Os testes cobrem a CLI, o painel e a atualização de cérebros. O COSMOS foi feito para uso pessoal e não oferece garantia. A automação agendada nasce desligada.

## Contribuir

Leia [TOOLING/README.md](./TOOLING/README.md) para rodar os testes e [SPECS/README.md](./SPECS/README.md) para saber qual especificação vale. Não envie o conteúdo do seu cérebro em issues.

## Licença

[MIT](./LICENSE). Os ícones do painel são do [Lucide](https://lucide.dev) e mantêm [a licença deles](./TOOLING/tools/painel/pagina/licenca-lucide.txt).
