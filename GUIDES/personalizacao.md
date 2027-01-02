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

Peça à IA com as suas palavras, ou use a CLI:

```bash
bin/cosmos area create saude --title "Saúde"
bin/cosmos area rename saude corpo --title "Corpo e mente"
bin/cosmos area archive curso-antigo
bin/cosmos task create --title "Rever o plano de saúde" --area corpo --other-areas familia,financas
```

- **Um assunto pode estar em várias áreas.** `--area` é a principal e `--other-areas`, as demais.
- **Renomear leva tudo junto.** O nome antigo continua a apontar para a área.
- **Arquivar não apaga.** As tarefas e notas só dessa área saem das listas, e a busca ainda as acha.
  `area unarchive` traz de volta.

## Pessoas e hábitos

```bash
bin/cosmos person create --title "Ana Exemplo" --relationship "irmã" --birthday 03-14 --area familia
bin/cosmos person log <PER-...> --text "Mudou de emprego"
bin/cosmos habit create --title "Caminhar" --times-per-week 3 --area corpo
bin/cosmos habit log <HAB-...>
```

No Claude Code, `/quem` reúne o que você sabe de alguém e `/habito` marca o que foi feito. Os
registros ficam em `## Registros`, no próprio arquivo, e você pode corrigi-los no editor.

O nome da pessoa aparece no nome do arquivo e, por isso, no histórico do Git. Para evitar, crie a
ficha com `--sensitive yes`.

## Tarefas que se repetem

```bash
bin/cosmos task create --title "Pagar o condomínio" --due-date 2026-03-10 --repeat monthly
```

Ao concluir, a próxima nasce com o prazo seguinte. Valem `daily`, `weekdays`, `weekly`, `biweekly`,
`monthly`, `quarterly` e `yearly`. Adiar mexe só na vez atual: a conta do dia 10 adiada para o dia 15
volta no dia 10 do mês seguinte. Cancelar a tarefa encerra a série.

## Revisão da semana

`/semana` mostra o que andou, o que parou e o que vem, e guarda até três focos para a semana seguinte.
Os focos aparecem no início da conversa, no `/dia` e no painel enquanto estiverem em aberto.

## Políticas e automações

Os arquivos em `metadata/policies/`, `runtime/policies/`, `runtime/agents/`, `runtime/automations/` e
`.claude/` definem como os agentes se comportam. Por isso são protegidos: só você os edita
([regra 11](../SPECS/GOLDEN_RULES.md)).

A automação `briefing-diario`, criada no onboarding, nasce desligada. O briefing roda quando você
digita `/dia`. Para criar as suas rotinas, veja [agentes-e-rotinas.md](./agentes-e-rotinas.md).

## Assinatura

Configurar chaves dá prova criptográfica de quem aprovou cada ação. É opcional para o uso pessoal:

```bash
bin/cosmos key --help
```
