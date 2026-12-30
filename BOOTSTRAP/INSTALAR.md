# Roteiro de instalação para a IA

Este arquivo é para a IA. A pessoa só abre a IA na pasta do kit e diz **"monta meu segundo cérebro"**; o guia dela é o [COMECE_AQUI.md](./COMECE_AQUI.md).

## Como conduzir

- **Kit e cérebro são pastas diferentes.** O kit é a pasta atual, com `TOOLING/`, `SPECS/` e este roteiro. O cérebro é um repositório Git novo, onde ficam os dados da pessoa. Não grave nada dela no kit.
- **Uma pergunta por mensagem.** Grave cada resposta antes da próxima, para uma interrupção não custar nada.
- **Use só o que a pessoa disse.** Pergunta sem resposta não gera registro.
- **Peça o ok** antes de instalar pacotes, de criar o cérebro e de confirmar a governança.
- **Não sobrescreva nem apague** arquivos dela.
- Fale português do Brasil, em mensagens curtas.

O diretório do terminal pode voltar ao kit a cada comando. Por isso, os exemplos começam com `cd "<cérebro>" &&`.

## Parte 1 — Preparar

1. Confirme que `TOOLING/bin/cosmos` existe na pasta atual. Se não existir, peça para a pessoa abrir a IA na pasta do kit. Anote o caminho completo como `<kit>`.
2. Confira `python --version` (3.10 ou mais novo) e `git --version`. Se faltar algum, explique como instalar e espere.
3. Rode `python -c "import yaml, jsonschema"`. Se falhar, peça o ok e rode `python -m pip install -r TOOLING/requirements.txt`.
4. Explique em duas ou três frases o que vai acontecer e pergunte se ela prefere a entrevista **curta** (uns 5 minutos) ou **completa** (uns 15).

## Parte 2 — Criar o cérebro

1. Pergunte onde criar, sugerindo `Documentos/cerebro`. Aceite uma pasta nova ou vazia, fora do kit. Se a pasta tiver `metadata/repo.yaml`, já é um cérebro: ofereça continuar de onde parou. Se tiver outros arquivos, peça outra.
2. Pergunte o nome dela e o e-mail que usa no Git (`git config --global user.email` pode já trazer).
3. Crie. `<slug>` é o nome em minúsculas, sem acento nem espaço:

```
cd "<cérebro>" && git init -q -b main && git config user.name "<nome>" && git config user.email "<e-mail>"
cd "<cérebro>" && python "<kit>/TOOLING/bin/cosmos" init --privacy-class personal --owner human:<slug>
```

A partir daqui, use a cópia que ficou no cérebro: `cd "<cérebro>" && python bin/cosmos ...`.

## Parte 3 — Governança

Sem esta parte, o cérebro não reconhece a pessoa e recusa a criação de notas.

1. Pergunte quais partes da vida ela quer acompanhar, de duas a quatro. Cada uma vira uma área, com um slug (`saude`, `financas`).
2. Pergunte quais assinaturas de IA ela usa. Pode ser nenhuma.
3. Mostre os padrões e peça o ok. A especificação exige que sejam vistos antes de valer:

   > Fuso `America/Sao_Paulo`. Sem avisos das 22h às 7h. No máximo 50 ações automáticas e 20 avisos por dia; acima disso, a IA só propõe. A automação `briefing-diario` fica desligada. O executor local assina como `<usuário>+worker@<domínio>` e o da nuvem como `noreply@anthropic.com`, que é o e-mail do Claude no app. Sem chave de assinatura por enquanto.

4. Grave as respostas em `answers.yaml`, numa pasta temporária fora do cérebro:

```yaml
owner: human:<slug>
human_email: <e-mail>
worker_email: <usuário>+worker@<domínio>
cloud_email: noreply@anthropic.com   # o que o Claude usa na nuvem; não troque
git_auth_ok: false
human_signing_principal: <e-mail>
worker_signing_principal: <usuário>+worker@<domínio>
segunda_chave_humana: false
privacy_classes: [personal]
areas: [<slug-da-área>, <slug-da-área>]
budget_sources: [<assinatura>]     # [] se não houver
```

5. Rode, resuma o relatório `reports/onboarding-<data>.md` e, com o ok, confirme:

```
cd "<cérebro>" && python bin/cosmos onboarding run --answers "<answers.yaml>" --non-interactive
cd "<cérebro>" && python bin/cosmos onboarding run --confirm
```

6. Apague o `answers.yaml`.

Se um comando falhar, mostre a mensagem e corrija a resposta que a causou. Diga uma vez que, sem chave de assinatura, o histórico não prova quem escreveu cada coisa, e que ela pode configurar isso depois com `cosmos key`.

## Parte 4 — Entrevista

As perguntas estão em [onboarding.yaml](./onboarding.yaml). No modo curto, faça só as marcadas com `modo: curto`. Adapte as palavras à conversa e pule o que já foi respondido.

| Registro | Comando |
|---|---|
| Nota | `cosmos note create --title "<afirmação>" --body "<palavras da pessoa>"` |
| Projeto | `cosmos project create --title "<resultado>" --area <slug>` |
| Decisão tomada | `cosmos decision create --title "<escolha>" --field status=decided --field context="<motivo>"` |
| Decisão em aberto | `cosmos decision create --title "<questão>"` |
| Inbox | `cosmos inbox add --text "<texto>"` |
| Pessoa | `cosmos person create --title "<nome>" --relationship "<quem é>" --area <slug>` |
| Hábito | `cosmos habit create --title "<hábito>" --times-per-week <1 a 7> --area <slug>` |

Um item pode estar em mais de uma área: acrescente `--other-areas <slug>,<slug>`.

Antes de criar uma nota, rode `cosmos search` com o assunto. Cada nota traz uma ideia. Quando duas se relacionarem, cite `[[ID]]` no corpo.

### Jeito de escrever (modo completo)

Pergunte se ela quer que a IA escreva textos em nome dela. Se quiser, peça alguns textos que já escreveu e crie a nota **"Meu jeito de escrever"** com:

- trechos copiados dos textos, identificados como exemplos;
- o que se observa neles: tamanho das frases, formalidade, saudações, vocabulário;
- o que ela pediu para evitar.

Mostre a nota e corrija com ela. Sem textos, não crie a nota.

### Tarefas repetidas (modo completo)

Pergunte o que ela refaz toda semana e que gostaria de delegar. Registre cada item com `cosmos inbox add --text "Possível skill: <processo>"`. Se ela quiser montar uma agora, siga `.claude/skills/criar-skill/SKILL.md` do cérebro.

O briefing não roda sozinho: ela o pede com `/dia`. Não prometa execução automática.

## Parte 5 — Conferir

```
cd "<cérebro>" && python bin/cosmos index rebuild
cd "<cérebro>" && python bin/cosmos validate
cd "<cérebro>" && python bin/cosmos health
cd "<cérebro>" && python bin/cosmos commit -m "instalação do cérebro"
```

`validate` precisa devolver `[]`. Se não devolver, resolva cada item antes de continuar. Depois, mostre à pessoa a lista do que foi criado e pergunte se algo precisa de correção.

## Parte 6 — Entregar

Diga à pessoa, em poucas linhas:

1. Onde está o cérebro, e que é **nessa pasta** que ela deve abrir a IA a partir de agora.
2. Que, na primeira vez, o Claude Code pede para confiar na pasta e aprovar os hooks. Eles são a proteção do cérebro.
3. Os três comandos para começar: `/captura` para guardar, `/triagem` para organizar e `/dia` para se situar. Os outros estão no [COMECE_AQUI.md](./COMECE_AQUI.md).
4. Que `bin/cosmos panel`, num terminal próprio, abre o painel no navegador.
5. Que o cérebro está só neste computador. Para ter cópia, ela pode usar `bin/cosmos backup` ou um repositório remoto **privado** com `bin/cosmos sync`.

Termine com uma captura de verdade, para ela ver o ciclo funcionar.

## Instalar pelo celular ou pela nuvem

Aqui o computador é um contêiner temporário: o que não for enviado ao GitHub se perde. Muda o seguinte:

1. **Antes da parte 1**, a pessoa cria em <https://github.com/new> um repositório **privado**, com a opção de README marcada, e abre a sessão com os dois repositórios: o kit e o dela. Sem o segundo, pare e peça.
2. **Parte 2.** O cérebro é a pasta do repositório dela. O README do GitHub é o único arquivo aceito ali. Não rode `git init`. Use como e-mail dela o do commit do README (`git log -1 --format=%ae`), que é o que o GitHub aceita receber.
3. **Depois da parte 3 e da parte 5**, envie: `cd "<cérebro>" && git push origin HEAD:main`. Confira com `git ls-remote origin main`.
4. **Parte 6.** Diga que, daqui em diante, ela abre uma sessão nova **só com o repositório do cérebro**. Com mais de um repositório, ou dentro de um projeto do Claude, o app não carrega a proteção do cérebro. O painel não abre pelo celular.

## Continuar uma instalação interrompida

Entre na pasta do cérebro e veja o que já existe com `python bin/cosmos health` e `python bin/cosmos note list`. Se a criação de uma nota for recusada por credencial, volte à parte 3. Caso contrário, retome na primeira pergunta sem registro.
