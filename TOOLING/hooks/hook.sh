#!/bin/sh
# Acha o Python desta máquina e roda o hook pedido: `sh hook.sh guard.py`.
# No Windows, `python3` costuma ser o atalho da loja, que falha; por isso o teste.
for t in "import yaml" "pass"; do
  for p in python3 python "py -3"; do
    $p -c "$t" </dev/null >/dev/null 2>&1 && exec $p "$(dirname "$0")/$1"
  done
done
echo "Python 3 nao encontrado: instale-o para usar o COSMOS no Claude Code." >&2
# Saida 2 nega. Sem Python, so a protecao precisa negar.
[ "$1" = guard.py ] && exit 2
exit 0
