---
description: Abre o painel também no celular, pela rede privada da pessoa
---

Conduza um passo por vez, esperando a pessoa confirmar. Quem instala, entra em contas e liga é ela: não rode por ela os comandos dos passos 3 e 4, mostre-os para colar num terminal próprio.

Explique antes, em duas linhas: os arquivos continuam no computador, que precisa ficar ligado com o painel aberto; nada fica público na internet.

1. Instalar o Tailscale no computador e no celular (https://tailscale.com/download) e entrar com a mesma conta pessoal nos dois. Se ela já usa outra rede privada que entregue `https://` em `127.0.0.1:5219`, serve.
2. No site do Tailscale, página DNS, ativar MagicDNS e HTTPS Certificates. Avise: isso publica o nome do computador numa lista aberta de certificados; se o nome disser algo dela, trocar antes.
3. `tailscale serve --bg 5219`, que mostra o endereço, como `https://meu-pc.minha-rede.ts.net`.
4. `bin/cosmos panel --phone <nome do endereço>`. No Windows, `bin\cosmos.cmd`. Das próximas vezes, só `--phone`.
5. No painel do computador, Ajustes, **Autorizar um aparelho**. No celular, abrir o endereço e digitar o código.

Nunca sugira `tailscale funnel`, que abre para a internet inteira. Para desligar, abrir o painel sem `--phone`. Celular perdido: Ajustes, **Retirar**.
