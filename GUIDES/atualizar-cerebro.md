# Atualizar um cérebro

O cérebro carrega a própria cópia das ferramentas. Baixar um kit novo não muda nada
nele até você rodar o upgrade.

1. Sincronize todas as máquinas (`bin/cosmos sync`) e baixe o kit novo.
2. Dentro da pasta do cérebro, veja o plano. Nada é alterado:
   `python "<kit>/TOOLING/bin/cosmos" upgrade`
3. Se `problems` vier vazio, aplique:
   `python "<kit>/TOOLING/bin/cosmos" upgrade --apply`
4. Publique com `bin/cosmos sync`. As outras máquinas recebem as ferramentas novas ao sincronizar.

- **O que você editou fica.** Se um comando ou skill do kit foi mudado por você, a versão
  nova aparece em `reports/upgrade-.../versao-do-kit/`, para comparar.
- **Para voltar atrás:** `python "<kit>/TOOLING/bin/cosmos" upgrade --undo`. O que você
  escreveu depois do upgrade continua.
- **Se o sync de outra máquina recusar** logo depois do upgrade, rode o upgrade também nela
  e sincronize de novo. Nada se perde na recusa.
- **Com chave de assinatura registrada,** o Git vai pedir a sua chave ao aplicar.
