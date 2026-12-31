# Capturar pelo celular

O [Klip](https://github.com/luannesi/klip-app) guarda links, prints, textos e notas de voz. O
[Tawk](https://github.com/luannesi/tawk-app) guarda notas de reunião. Os dois gravam em um
repositório privado seu, e o cérebro lê esse repositório.

## Ligar

1. No celular, ligue a gravação no GitHub. No Klip, em **Ajustes**, na sincronização. No Tawk, em
   **Ajustes → Cópia no GitHub**.
2. No computador, abra um terminal na pasta do cérebro. Este passo é seu: a IA não pode fazê-lo.

   ```
   bin/cosmos inbox connect klip https://github.com/SEU-USUARIO/klip-data
   bin/cosmos inbox connect tawk https://github.com/SEU-USUARIO/tawk-data
   ```

   No Windows, use `bin\cosmos.cmd`. Se o Git pedir login, entre com a conta dona do repositório.

Pronto. O `/dia` e o `/triagem` buscam o que é novo. Para buscar na hora, `bin/cosmos inbox pull`.

## Receber na hora, sem o computador

Opcional. O repositório do app avisa o cérebro a cada captura, e o GitHub Actions a traz em
instantes, em geral em um ou dois minutos. O cérebro precisa estar em um repositório **privado** do
GitHub, com o Klip ou o Tawk já ligado como acima e enviado por `bin/cosmos sync`.

1. Crie duas chaves em <https://github.com/settings/personal-access-tokens/new>, as duas com
   **Only select repositories**. Cada uma vale só para o que está na linha dela:

   | Chave | Repositórios | Permissão |
   |---|---|---|
   | leitura | `klip-data` e `tawk-data` | **Contents: Read-only** |
   | aviso | o do cérebro | **Contents: Read and write** |

2. No repositório do **cérebro**, em **Settings → Secrets and variables → Actions**:
   - em **Secrets**, crie `COSMOS_CAPTURE_TOKEN` com a chave de leitura;
   - em **Variables**, crie `COSMOS_CAPTURE` com o valor `on`.
3. Em **cada repositório de app**, na mesma tela:
   - em **Secrets**, crie `COSMOS_NOTIFY_TOKEN` com a chave de aviso;
   - em **Variables**, crie `COSMOS_BRAIN` com `SEU-USUARIO/nome-do-cerebro`.
4. Ainda em cada repositório de app, crie o arquivo `.github/workflows/notify-brain.yml`:

   ```yaml
   name: notify-brain
   on:
     push:
       paths: ['coletas/**', 'notas/**']
   permissions: {}
   concurrency:
     group: notify-brain
     cancel-in-progress: true
   jobs:
     notify:
       if: vars.COSMOS_BRAIN != ''
       runs-on: ubuntu-latest
       timeout-minutes: 5
       steps:
         - run: gh api "repos/$BRAIN/dispatches" -f event_type=cosmos-capture
           env:
             GH_TOKEN: ${{ secrets.COSMOS_NOTIFY_TOKEN }}
             BRAIN: ${{ vars.COSMOS_BRAIN }}
   ```

Para testar, abra **Actions → capture → Run workflow** no cérebro e, depois, grave uma nota no Klip.
Se um aviso se perder, a leitura diária traz o que faltou. Falha aparece em vermelho em **Actions**.

- As chaves têm validade. Quando vencerem, crie outras e troque os segredos.
- Cada captura gasta cerca de dois minutos do GitHub Actions, que em repositório privado tem cota mensal.
- O computador recebe o que entrou com `bin/cosmos sync`.
- Para desligar, apague a variável `COSMOS_CAPTURE`.

## O que entra

| App | Entra | Fica no app, com um link |
|---|---|---|
| Klip | link, título, nota, etiquetas, texto e o texto lido do print | a imagem |
| Tawk | as suas notas e as da IA | a transcrição |

- Só entra o que for capturado a partir do dia em que você ligou. Para trazer o que é mais antigo,
  acrescente `--since 2026-12-01`.
- Reunião que só tem transcrição espera até ter notas.
- Se você mudar a captura no celular, o item do inbox acompanha até ser triado ou editado no cérebro.
- Apagar no celular não apaga no cérebro, e o que você apagar no cérebro não volta.

## Privacidade

- O título aparece no nome do arquivo. Para evitar, ligue o app com `--sensitive yes`.
- Nenhuma chave de acesso é gravada no cérebro: vale o login do Git no computador ou, no recebimento
  automático, os segredos do GitHub. O endereço leva o
  nome da conta, para o Git não usar outra que esteja na mesma máquina.
- Reuniões de trabalho podem ter regras da empresa. Confira antes de ligar o Tawk.

Para desligar: `bin/cosmos inbox disconnect tawk`. O que já entrou continua no cérebro.
