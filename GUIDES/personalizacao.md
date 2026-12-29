# Personalização — adaptar o cérebro ao seu jeito

Tudo aqui acontece na pasta do **cérebro**, não na do kit.

## Seu jeito de escrever

No modo completo, a instalação cria uma nota "Meu jeito de escrever", com amostras suas. Os
comandos que produzem texto leem essa nota. Para ajustar, peça à IA para refiná-la.

## Skills para o que você repete

Diga **"transforma isso em skill"**. A IA entrevista você sobre o processo, escreve a skill e testa.
Ela fica como proposta em `resources/skills-propostas/`, e é você quem a ativa em `.claude/`.

O cérebro já vem com `criar-skill`, `guardar-material` ("guarda esse documento") e `ver-mapa`
("mostra o mapa do meu cérebro").

## Áreas e projetos

Peça à IA para criar uma área ou um projeto, ou veja as opções:

```bash
bin/cosmos area --help
bin/cosmos project create --help
```

## Políticas e automações

Os arquivos em `metadata/policies/`, `runtime/policies/`, `runtime/agents/`, `runtime/automations/` e
`.claude/` definem como os agentes se comportam. Por isso são protegidos: só você os edita
([regra 11](../SPECS/GOLDEN_RULES.md)).

A automação `briefing-diario`, criada no onboarding, nasce desligada. O briefing roda quando você
digita `/dia`.

## Assinatura

Configurar chaves dá prova criptográfica de quem aprovou cada ação. É opcional para o uso pessoal:

```bash
bin/cosmos key --help
```
