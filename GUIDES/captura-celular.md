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
- Nenhuma chave de acesso é gravada no cérebro: vale o login do Git no computador. O endereço leva o
  nome da conta, para o Git não usar outra que esteja na mesma máquina.
- Reuniões de trabalho podem ter regras da empresa. Confira antes de ligar o Tawk.

Para desligar: `bin/cosmos inbox disconnect tawk`. O que já entrou continua no cérebro.
