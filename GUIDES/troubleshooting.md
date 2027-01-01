# Solução de problemas

Os comandos `bin/...` rodam na pasta do **cérebro**. No Windows, use `bin\cosmos.cmd`.

## Na instalação

| Situação | Diga à IA |
|---|---|
| Despejou várias perguntas | `uma pergunta por vez, como está no INSTALAR.md` |
| Parece travado | `qual é a próxima pergunta?` |
| Parou no meio | `continua a montagem de onde parou` |
| A frase não foi reconhecida | `Leia CLAUDE.md e BOOTSTRAP/INSTALAR.md desta pasta e monte meu segundo cérebro` |

## "nenhum repositório do COSMOS encontrado"

Você está fora do cérebro. Entre na pasta dele e rode o comando de novo.

## "credencial não consta em executors.yaml"

O onboarding de governança não terminou, ou o e-mail do Git mudou desde então. Compare
`git config user.email` com o e-mail registrado. Se a instalação parou no meio, diga à IA, na pasta do
kit: `continua a montagem de onde parou`.

## Pelo app, criar nota falha com "credencial `noreply@anthropic.com`"

O cérebro foi criado com outro e-mail para a nuvem. Em `metadata/registries/executors.yaml`, troque o
`git_identity` de `cloud:claude-code` para `noreply@anthropic.com`. O arquivo é protegido: faça a troca
você, no site do GitHub ou no computador.

## O que salvei pelo app não aparece no computador

Peça `bin/cosmos sync` na sessão do app: ele envia o ramo e o entrega na principal. Se a resposta trouxer
`"delivered": false`, o motivo vem junto. Depois, rode `bin/cosmos sync` no computador.

## Falta um módulo Python (`yaml`, `jsonschema`)

Na pasta do kit:

```bash
pip install -r TOOLING/requirements.txt
```

## A IA diz que o comando foi negado

Dentro do cérebro, o guard aceita `bin/cosmos ...`, leitura de arquivos e o Git do dia a dia: criar e
trocar de ramo, enviar sem forçar, abrir PR. `python bin/cosmos`, `git commit` direto, envio forçado,
apagar ramo e gravar arquivo com `>` são negados. Para o merge
de um PR, peça: o Claude Code mostra um aviso, com alerta se o PR mudar as proteções ou apagar arquivos, e
só segue com o seu sim.
Na primeira abertura, o Claude Code pede para confiar na pasta e aprovar os hooks: aprove.

## No Windows, só a primeira linha do texto foi gravada

No PowerShell e no Prompt de Comando, um argumento com várias linhas é cortado na primeira. Envie o texto
pela entrada padrão, com `-` no lugar dele:

```powershell
$OutputEncoding = [Text.UTF8Encoding]::new()
Get-Content -Raw -Encoding utf8 texto.md | bin\cosmos.cmd note create --title "Título" --body -
```

No Git Bash, usado pelo Claude Code, isso não acontece.

## O sistema está pausado

`runtime/PAUSED` é o freio de emergência. Leia o motivo no arquivo e, se estiver tudo certo, retome:

```bash
bin/cosmos resume
```

## O Claude Code nega tudo

A proteção nega quando não consegue rodar. Num terminal, na pasta do cérebro:

```bash
sh .claude/hooks/hook.sh guard.py < /dev/null
```

Se aparecer "Python 3 nao encontrado", instale o Python 3.10 ou mais novo. No Windows, use o Git Bash, que vem com o Git. Se a resposta for um JSON com "a proteção não entendeu o pedido", ela está rodando; rode `bin/cosmos health` e siga o que ele disser.

## Um aviso diz que não conseguiu ler um arquivo

O cabeçalho desse arquivo, entre as duas linhas `---`, não está em YAML válido. O resto do cérebro continua a funcionar. Corrija o cabeçalho, ou peça ao Claude: "conserte o cabeçalho de <arquivo>".

## "Outro comando do cosmos está gravando"

Os comandos gravam um de cada vez. Espere o outro terminar e repita. Se nenhum outro estiver rodando, feche as janelas do terminal e do painel que usam o cérebro: a trava some com o processo que a criou.

## "parece ter" uma senha, chave ou cartão

O cérebro não grava senhas: o histórico do Git guarda tudo, mesmo o que você apaga depois. Tire o valor do texto e anote só onde ele está, como "a senha do banco está no gerenciador". Se não for segredo, repita o comando com `--allow-secret`.

Numa captura vinda de outro app, o valor é trocado por `[removido: senha]`, e o original continua no app.

## "arquivo sem registro"

Um PDF, uma foto ou uma planilha está numa pasta do cérebro, e nenhum item fala dele. É só um aviso. Para achá-lo depois pela busca, crie o registro com o comando que o aviso mostra.

## `cosmos validate` não devolve `[]`

Cada item da lista diz a categoria, a mensagem e o arquivo. Mostre a saída à IA e peça a correção.
Se a categoria for `integrity` com "assinatura INVÁLIDA", não corrija no automático: confira antes se
o programa de assinatura do Git consegue verificar (`git log --show-signature -1`).

## O painel não abre

`bin/cosmos panel` usa a primeira porta livre a partir da 5220 e mostra o endereço no terminal. Para
escolher outra:

```bash
bin/cosmos panel --port 4600
```

O terminal precisa continuar aberto. Ctrl+C encerra o painel.

## Cópia de segurança

`bin/cosmos backup` gera um arquivo `.bundle` ao lado da pasta do cérebro. Para saber como voltar a
partir dele, rode `bin/cosmos restore <arquivo.bundle>`: o comando mostra o passo a passo.

## Ainda não resolveu?

Rode `bin/cosmos health` e `bin/cosmos validate`, e leve as duas saídas, com o sistema operacional e a
versão do Python, para a IA ou para uma issue no repositório.
