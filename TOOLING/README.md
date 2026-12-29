# TOOLING

```
bin/          cosmos, cosmos-worker e episodic-ref (com .cmd para Windows)
tools/cosmos/ a CLI: entidades, validação, busca, migração, risco, guard, tarefas, worker
tools/painel/ painel no navegador
hooks/        integração com o Claude Code
commands/     comandos copiados para o cérebro (/dia, /captura...)
skills/       skills copiadas para o cérebro
tests/        testes de unidade
```

`cosmos init` copia tudo, menos os testes, para o cérebro. `cosmos upgrade` atualiza essa cópia.

## Testar

Na raiz do kit:

```bash
pip install -r TOOLING/requirements.txt
python -m pytest TOOLING/tests -q

KIT="$(pwd)"
(cd at-suite && python -m pytest -q --cosmos-bin="$KIT/TOOLING/bin/cosmos")
```

No Windows, use `cosmos.cmd`. A suíte de aceitação exige `git` e `ssh-keygen`.

## Referência dos comandos

`cosmos --help`, ou [Acervo §21](../SPECS/acervo.md) e [Runtime §38](../SPECS/runtime.md).

## Fora do escopo

- **Modelos.** O gateway roteia chamadas, mas depende de um provedor configurado em `runtime/policies/`.
- **Camada episódica.** `episodic-ref` é um adaptador de referência. O componente real é instalado à parte.
- **Worker automático.** O registro no Agendador de Tarefas, systemd ou LaunchAgent é feito por quem instala.
