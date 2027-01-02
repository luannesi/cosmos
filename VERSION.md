# Versões

A versão do kit é a `TAG` de `TOOLING/tools/cosmos/layout.py`. O formato do cérebro é o número `FORMATO`, no mesmo arquivo, e só muda junto com uma migração.

## v0.16.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- A busca entende erro de digitação ("corida" acha corrida) e diz qual palavra usou
- `cosmos search` filtra por área, tipo e data, e o modo Pro do painel ganhou o filtro de período
- Com 3.000 itens, o painel abre e a busca responde em menos de um segundo: só o que mudou é lido de novo
- Com mais de 600 itens, o mapa mostra de longe a contagem por área e período, e cada item ao aproximar ou escolher uma área
- Por dentro, uma lista só de situações para a especificação, a validação e o painel, e os arquivos de comandos divididos por assunto
- Para receber num cérebro existente, `cosmos upgrade`

## v0.15.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- Crie os seus agentes, com `/agente`: cada um tem um horário, o que lê e o que pode propor. Ele deixa um relatório curto e propostas, e nada muda até você aceitar
- Um agente pode coordenar outros: lê os relatórios deles, e cada um continua nos próprios limites
- As propostas aparecem no painel e no `/dia`, com **Aceitar**, **Recusar** e **Desfazer**. O Cockpit mostra quando cada rotina rodou, a próxima vez e se alguma deixou de rodar
- O modelo roda sem ferramentas e sem acesso aos arquivos. Item só deste computador nunca entra
- Depois de cinco vezes com tudo aceito, você pode deixar uma rotina fazer sozinha. Ela volta a só propor no primeiro deslize
- Para receber num cérebro existente, `cosmos upgrade`

## v0.14.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- O painel também abre no celular, pela rede privada dos seus aparelhos: `/celular` mostra o passo a passo. Vem desligado, e nada fica público na internet
- Cada aparelho entra com um código que vale uma vez, e perde o acesso em Ajustes, na hora
- Item marcado para ficar só no computador não aparece no celular
- A IA não abre o painel para outros aparelhos sem a sua confirmação
- Para receber num cérebro existente, `cosmos upgrade`

## v0.13.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- Revisão da semana numa conversa, com `/semana`: o que andou, o que parou, a caixa de entrada e até três focos, que aparecem no começo das conversas e no painel
- Tarefa que se repete: `cosmos task create --title "..." --due-date 2027-01-10 --repeat monthly`. Ao concluir, a próxima nasce; adiar uma vez não muda o dia da série
- No painel: escolher a repetição, criar tarefa direto, primeiros passos num cérebro novo e um lembrete quando há dias sem cópia fora do computador
- O Cockpit começa pelo que pede ação, com o botão que resolve; o resto fica recolhido
- Para receber num cérebro existente, `cosmos upgrade`

## v0.12.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- Texto com cara de senha, chave de acesso ou número de cartão é recusado antes de entrar no histórico. Numa captura vinda de outro app, só o valor é retirado
- PDF, foto e planilha podem ter registro: `cosmos document create --title "..." --file resources/contrato.pdf`. `cosmos validate` avisa dos que ninguém registrou
- As ligações entre itens são sempre as de agora, sem precisar refazer índice
- Índice e grafo saíram do histórico do Git: cada máquina refaz os seus. A automação do GitHub que os gravava não existe mais
- `cosmos --help` explica os comandos do dia a dia e lista os avançados numa linha. Nenhum comando saiu
- Uma migração já publicada não muda mais de resultado quando o kit muda
- Para receber num cérebro existente, `cosmos upgrade`

## v0.11.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- Cada comando grava só o que ele mudou: a nota que você tem aberta no editor não vai junto. Se a gravação falhar, a pasta volta a como estava
- Dois comandos ao mesmo tempo esperam a vez, em vez de um deles falhar
- Um arquivo protegido com mudança pendente não entra mais numa gravação feita pela IA
- A conversa começa pelas tarefas vencidas e de hoje, com título, pelas decisões em aberto e pelas áreas. As capturas ocupam pouco espaço, no fim
- `cosmos validate` não fica mais lento a cada gravação: num cérebro fictício de 1.500 notas e 400 gravações, foi de 54 s para pouco mais de 1 s
- Prioridade, data ou outro valor que não existe é recusado, com a lista do que vale. Campo escrito errado, como `due` no lugar de `due_date`, também; um campo só seu continua aceito, com um aviso
- Item `local_only` não entra no início da conversa, nem com a sessão no computador: o texto vai para um modelo na nuvem
- Para receber num cérebro existente, `cosmos upgrade`

## v0.10.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- Três hifens no título ou numa captura não estragam mais o item
- Um arquivo com o cabeçalho quebrado vira aviso, com o nome dele, e as listas continuam a funcionar; `cosmos status` mostra quais são
- No computador, a IA precisa da sua confirmação para o que muda regra ou proteção: retirar a pausa, atualizar o kit, refazer a configuração, ligar um app, dar autonomia a uma automação
- Conector que envia, cria ou apaga algo fora do cérebro também pede a sua confirmação
- A proteção que quebra, demora ou não acha o Python nega, em vez de deixar passar. Para isso valer em todos os casos, use o Claude Code 2.1.295 ou mais novo
- Para receber num cérebro existente, `cosmos upgrade`

## v0.9.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- As capturas do Klip e do Tawk podem entrar no cérebro assim que chegam ao GitHub, com o computador desligado. Nasce desligado; para ligar, veja [GUIDES/captura-celular.md](GUIDES/captura-celular.md)
- A data da captura segue o fuso escolhido na instalação, e não o da máquina: antes, uma reunião da noite entraria duas vezes se outra máquina estivesse em UTC
- Para receber num cérebro existente, `cosmos upgrade`

## v0.8.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- O painel deixa agir: concluir e adiar tarefa, marcar hábito, trocar situação, prazo, prioridade e área
- Triagem no painel: uma captura por vez, que vira tarefa, nota ou fonte, ou é arquivada
- Toda ação do painel oferece Desfazer, e a falha ao salvar oferece tentar de novo
- No Zen, o que foi concluído hoje fica em verde na volta; no Minimal, lista longa começa com cinco itens
- `cosmos undo <commit>` desfaz mudanças em itens com uma gravação nova, e recusa o que mudou depois
- Para receber num cérebro existente, `cosmos upgrade`

## v0.7.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- As listas mostram só o que está em aberto; as tarefas vêm com prazo, prioridade e projeto, o prazo mais próximo primeiro (`--all` traz tudo)
- `cosmos task done <TSK-...>` conclui a tarefa e encerra a execução em curso; `/tarefas` passa a usá-lo
- Situação fora da especificação é recusada, com a lista das opções; a que já estiver gravada vira aviso no `cosmos validate`
- As decisões da proteção seguem no registro, sem um commit para cada comando
- O início da conversa recebe o estado das áreas, que vinha sempre vazio, no formato documentado do Claude Code
- O inbox pendente não conta o que já foi arquivado ou virou outra coisa; tarefa cancelada não conta como aberta no projeto
- Reservar uma tarefa registra também a execução criada, e o `cosmos validate` deixa de acusá-la
- Para receber num cérebro existente, `cosmos upgrade`

## v0.6.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- Painel redesenhado nos três modos, no computador e no celular
- Zen mostra uma pendência por vez, com a volta de hoje ao redor
- Minimal separa os assuntos em cartões, em duas colunas na tela larga
- O mapa virou um disco: fatia é a área, centro é o mais recente, cor e forma são a situação
- A tela Saúde do cérebro virou o Cockpit, com números do dia, hábitos e radar das áreas
- Filtro Para hoje, e botão para limpar a busca e os filtros quando nada aparece
- Para receber num cérebro existente, `cosmos upgrade`

## v0.5.1

Formato do cérebro: 2, o mesmo da v0.2.0.

- `--due-date` vale também ao criar: antes, `cosmos task create --due-date` perdia o prazo sem avisar. Confira o prazo das tarefas criadas até a v0.5.0
- Prazo que não é data é recusado
- No painel, as tarefas do modo Minimal vêm separadas por prazo
- No celular, a legenda e os botões de zoom não cobrem mais o mapa
- Capturar durante uma busca limpa a busca, e a captura aparece na lista
- Para receber num cérebro existente, `cosmos upgrade`

## v0.5.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- O agente cria e troca de ramo, envia sem forçar e abre PR; forçar, apagar ramo e reescrever histórico seguem negados
- O agente faz merge de PR quando você pede, depois de um aviso que você confirma; o aviso alerta se o PR muda as proteções ou apaga arquivos
- `cosmos sync` entrega na branch principal o que a sessão na nuvem salvou no ramo dela
- A instalação registra o e-mail que o Claude usa na nuvem; antes, criar nota pelo app falhava
- A proteção confere todos os comandos da linha: antes, `ls; rm -rf inbox` passava
- `bin/` agora é protected path
- Texto de nota com `>` não é mais confundido com gravação de arquivo
- Roteiro de instalação pelo celular
- Para receber num cérebro existente, `cosmos upgrade`; confira também o e-mail da nuvem em `GUIDES/troubleshooting.md`

## v0.4.0

Formato do cérebro: 2, o mesmo da v0.2.0. Acervo 1.3.

- Um item pode estar em mais de uma área: `--other-areas familia,financas`
- `cosmos area rename` troca o nome da área e o nome antigo continua a valer; `cosmos area archive` a tira das listas sem apagar nada
- Pessoas (`cosmos person`) e hábitos (`cosmos habit`), com registros por dia, e o comando `/habito`
- Duas máquinas que mexem na mesma área, pessoa ou hábito não geram mais conflito quando mudaram coisas diferentes
- O painel mostra as várias áreas, os hábitos que faltam na semana e o último registro de cada pessoa
- `--area` recusa área que não existe
- Cérebros da v0.2.0 recebem tudo isso com `cosmos upgrade`; nenhum arquivo seu muda

## v0.3.0

Formato do cérebro: 2, sem migração. Acervo 1.2.

- `cosmos inbox pull` traz para o inbox as capturas do Klip e as notas de reunião do Tawk, lidas do repositório de cada app. A transcrição das reuniões não entra. Veja [GUIDES/captura-celular.md](GUIDES/captura-celular.md)
- `/dia` e `/triagem` buscam as capturas novas antes de começar

## v0.2.0

Formato do cérebro: 2. Acervo 1.1.

- O nome do arquivo passa a ter o título depois do código: `NTE-20261229-K7M2QX--dormir-cedo-melhora-o-treino.md`. Os links continuam pelo código
- `--sensitive yes` deixa o título fora do nome do arquivo
- Títulos não entram mais nas mensagens de commit nem no registro de eventos, que também deixa de guardar os argumentos dos comandos
- `local_only` passa a olhar os remotos do Git, e o sync não envia um cérebro que tenha itens assim. A privacidade padrão escolhida na instalação passa a valer
- Cérebros da v0.1.0 mudam com `cosmos upgrade`; as pastas de projeto antigas mantêm o nome

## v0.1.0

Primeira versão. Formato do cérebro: 1. Especificações: Acervo 1.0, Runtime 1.0 e Integração com o Claude Code 1.0.

- Comando `cosmos`, com hooks, comandos e skills para o Claude Code
- Instalação guiada por conversa
- `cosmos panel`: painel local no navegador
- `cosmos map`: retrato do cérebro em um arquivo HTML
- `cosmos upgrade`: atualização do cérebro, com plano, conferência e volta
