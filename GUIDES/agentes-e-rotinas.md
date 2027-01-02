# Agentes e rotinas

Um agente é uma ajuda que você cria: lê uma parte do cérebro no horário que você escolheu, escreve um relatório curto e deixa propostas. Nada muda até você aceitar.

O jeito mais fácil é pedir ao Claude com `/agente`. Ele faz as perguntas e mostra o resumo antes de criar. Direto no terminal:

```bash
bin/cosmos agent create --name "Organizador do dia" \
  --reads task,inbox --proposes task.create,task.reschedule \
  --schedule "mon-fri 08:00" --instructions "Comece pelo que venceu."
bin/cosmos automation run <AUT-...>      # experimenta agora
```

## O que ele pode

| Opção | O que limita |
|---|---|
| `--reads` | os tipos de item que ele lê, sempre só os que estão em aberto |
| `--area` | só os itens desta área, para ler e para propor |
| `--proposes` | as ações que pode propor: criar tarefa ou nota, mudar prazo ou prioridade, concluir tarefa, arquivar captura |
| `--coordinates` | outros agentes que rodam antes dele, cada um nos próprios limites, e cujo relatório ele lê |

O modelo não tem ferramentas: não abre arquivos, não roda comandos e não acessa a internet. Quem confere cada proposta contra esses limites, e quem grava, é o Cosmos. O que estiver fora fica registrado como recusado. Item marcado para ficar só no computador nunca entra.

## Responder

As propostas aparecem no painel, em **Propostas das rotinas**, e no `/dia`. Aceite ou recuse uma a uma, ou todas. O que você aceitar tem **Desfazer**. Quando a rotina roda de novo, as propostas sem resposta são substituídas pelas novas. O que você recusou, ela fica sabendo, para não insistir.

## Ligar o horário

`bin/cosmos automation schedule` mostra um comando para colar uma vez no PowerShell, ou no terminal do Mac e do Linux. Com ele, o computador confere a cada 30 minutos se há rotina na hora. No Windows, uma janela preta pode aparecer por um instante. O mesmo comando mostra como retirar.

- O computador precisa estar ligado. O que perdeu o horário roda depois, em até 12 horas, uma vez só.
- Agende em um computador só. Dois rodariam a mesma rotina.
- A rotina usa o Claude Code deste computador, já na sua conta, e cada execução gasta um pouco do seu plano.
- O Cockpit mostra quando cada rotina rodou, quando é a próxima e se alguma deixou de rodar.

Para parar uma, `bin/cosmos automation disable <AUT-...>`. Para parar tudo, `bin/cosmos pause`.

## Deixar fazer sozinha

Depois de cinco vezes seguidas com tudo aceito, `bin/cosmos automation promote <AUT-...>` deixa a rotina fazer o que antes propunha. O que ela fizer aparece no `/dia` e na execução, e dá para desfazer. Uma única proposta fora dos limites a devolve a só propor.
