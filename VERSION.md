# Versões

A versão do kit é a `TAG` de `TOOLING/tools/cosmos/layout.py`. O formato do cérebro é o número `FORMATO`, no mesmo arquivo, e só muda junto com uma migração.

## v0.5.0

Formato do cérebro: 2, o mesmo da v0.2.0.

- O agente cria e troca de ramo, envia sem forçar e abre PR; forçar, apagar ramo, e reescrever histórico seguem negados
- O agente faz merge de PR quando você pede, depois de um aviso que você confirma; o aviso alerta se o PR muda as proteções ou apaga arquivos
- `cosmos sync` entrega na branch principal o que a sessão na nuvem salvou no ramo dela
- A instalação registra o e-mail que o Claude usa na nuvem; antes, criar nota pelo app falhava
- A proteção confere todos os comandos da linha: antes, `ls; rm -rf inbox` passava
- `bin/` agora é protected path
- Texto de nota com `>` não é mais confundido com gravação de arquivo
- Roteiro de instalação pelo celular
- Para receber num cérebro existente, `cosmos upgrade`; confira também o e-mail da nuvem em `GUIDES/troubleshooting.md`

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
