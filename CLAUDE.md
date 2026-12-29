# CLAUDE.md

Instruções para o Claude Code neste repositório.

## Instalação guiada

Se a pessoa disser **"monta meu segundo cérebro"**, pedir para instalar o COSMOS ou para continuar a instalação, leia `BOOTSTRAP/INSTALAR.md` e siga o roteiro. Responda em português do Brasil. O restante deste arquivo é para quem altera o kit.

## O projeto

COSMOS é um segundo cérebro em Markdown e Git: o acervo (conhecimento), o runtime (execução), a integração com o Claude Code e um comando só, `cosmos`. Este repositório é o **kit**. Cada cérebro é um repositório separado, criado por `cosmos init`, com a própria cópia das ferramentas.

```
BOOTSTRAP/   INSTALAR.md (roteiro da IA), COMECE_AQUI.md (guia da pessoa), onboarding.yaml (perguntas)
TOOLING/     bin/, tools/cosmos, tools/painel, hooks/, commands/, skills/, tests/
SPECS/       especificações e princípios
GUIDES/      guias de uso
at-suite/    testes de aceitação
```

## Rodar

```bash
pip install -r TOOLING/requirements.txt
python TOOLING/bin/cosmos --help        # Windows: TOOLING\bin\cosmos.cmd
```

A CLI age sobre o cérebro da pasta atual: a primeira pasta acima com `metadata/repo.yaml` ou `.git`.

## Testar

```bash
python -m pytest TOOLING/tests -q
KIT="$(pwd)"      # a suíte exige caminhos absolutos
(cd at-suite && python -m pytest -q --cosmos-bin="$KIT/TOOLING/bin/cosmos")
```

- No Windows, use `cosmos.cmd`.
- É preciso ter `ssh-keygen`. Os testes da camada episódica são pulados sem `--episodic-bin`.
- Se o Git assina commits com um programa próprio (`gpg.ssh.program`), aponte `GIT_CONFIG_GLOBAL` para um arquivo só com nome e e-mail. Caso contrário, os testes de assinatura falham.

## Regras

- `SPECS/acervo.md` e `SPECS/runtime.md` são normativas. `SPECS/integracao-claude-code.md` é a integração de referência.
- Para mudar um comportamento, altere a especificação, o código e o teste. Depois de editar `SPECS/`, rode `at-suite/tests/test_contract_consistency.py`.
- Mudança incompatível no formato do cérebro exige novo `layout.FORMATO`, uma migração em `migracao.py` e um cérebro do formato anterior em `at-suite/instancias/`. Migração publicada não se edita.
- Mudança em `TOOLING/` só chega aos cérebros existentes por `cosmos upgrade`.
- Agentes não escrevem em caminhos protegidos do cérebro (`TOOLING/tools/cosmos/repo.py`).
- Dependência nova precisa de licença permissiva. Material copiado de terceiros leva o aviso de licença junto.
- Não coloque dados pessoais em exemplos nem em testes. Use `pessoa@exemplo.com` e `example.invalid`.
