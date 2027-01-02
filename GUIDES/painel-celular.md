# Ver o cérebro no celular

O painel do computador também abre no celular, com as mesmas telas: concluir, adiar, capturar, fazer a triagem. Os arquivos continuam só no computador, então ele precisa estar ligado, com o painel aberto.

Vem desligado. Para ligar, é preciso uma **rede privada**: um programa que junta os seus aparelhos numa rede só deles, sem nada público na internet. Este guia usa o [Tailscale](https://tailscale.com/download); serve qualquer outra que entregue um endereço `https://` do computador em `127.0.0.1:5219`.

## Ligar

1. Instale o Tailscale no computador e no celular e entre com a mesma conta pessoal nos dois.
2. No site do Tailscale, na página DNS, ative **MagicDNS** e **HTTPS Certificates**. Ativar o HTTPS publica o nome do computador numa lista aberta de certificados: se o nome dele disser algo seu, troque antes.
3. No terminal do computador:

   ```bash
   tailscale serve --bg 5219
   ```

   O comando mostra um endereço como `https://meu-pc.minha-rede.ts.net`. Ele continua valendo depois de reiniciar.
4. Na pasta do cérebro, abra o painel com esse nome. No Windows, `bin\cosmos.cmd`:

   ```bash
   bin/cosmos panel --phone meu-pc.minha-rede.ts.net
   ```

   Das próximas vezes basta `bin/cosmos panel --phone`.
5. No painel do computador, abra **Ajustes** e toque em **Autorizar um aparelho**. Aparece um código.
6. No celular, abra o endereço e digite o código. Depois, adicione a página à tela inicial pelo menu do navegador.

## O que protege

- Só entra na porta do celular quem está na sua rede privada e, além disso, tem a chave do aparelho. Sem ela, a página só pede o código.
- O código vale uma vez, por cinco minutos, e cai depois de cinco erros.
- Perdeu o celular? Em Ajustes, **Retirar** corta o acesso na hora. Aparelho sem uso por noventa dias também sai.
- Item marcado para ficar só no computador (`local_only`) não aparece no celular.
- O celular não autoriza outros aparelhos nem abre programas no computador.
- O painel sem `--phone` continua fechado para fora.

Nunca use `tailscale funnel`, que abre o endereço para a internet inteira.

## Desligar

Abra o painel sem `--phone`. Para tirar também o endereço da rede, `tailscale serve reset`, que apaga tudo o que o computador entrega por ela.

## Não abriu

| No celular | O que fazer |
|---|---|
| A página não carrega | Veja se o Tailscale está ligado nos dois e se o computador não dormiu |
| `502` ou "não respondeu" | O painel não está aberto, ou foi aberto sem `--phone` |
| "endereço não permitido" | O nome dado em `--phone` não é o do endereço; rode de novo com o certo |
| "este código não vale" | Ele venceu ou já foi usado; gere outro |
