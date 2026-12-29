# Suíte de conformidade

**AT** = *Acceptance Test* (teste de aceitação). **CLI** = *Command Line Interface*.
**DoD** = *Definition of Done* — o portão de conformidade de cada especificação.

Os AT de Acervo §30 e Runtime §44 escritos como código executável. As DoD de ambas as
specs exigem que a suíte inteira passe, então isto **é** o portão: enquanto um teste
falha, a fase correspondente não está entregue.

## Uso

```bash
pip install pytest pyyaml jsonschema
pytest --cosmos-bin=/caminho/para/cosmos \
       --episodic-bin=/caminho/para/episodic-ref   # opcional (Acervo §4.2)
```

Sem `--episodic-bin`, os AT da camada episódica são pulados — a camada é opcional,
e o AT-34 verifica justamente que o sistema inteiro passa sem ela.

Sem `--cosmos-bin` a suíte **pula** com motivo explícito, nunca passa em verde: uma
suíte de conformidade que fica verde sem implementação é pior que nenhuma, porque
transmite garantia falsa.

Seleção por marcador:

```bash
pytest tests/test_contract_consistency.py   # só as specs — não precisa de implementação
pytest tests/test_acervo_at.py               # só Acervo §30
pytest tests/test_runtime_at.py              # só Runtime §44
pytest -k at21                               # um AT específico
pytest -m "not needs_two_executors"          # pula o que exige dois clones
```

## Como a suíte enxerga o sistema

A superfície de contrato é a **CLI**, não o código: Acervo §21, Runtime §38 e
Integração §11 declaram que toda escrita de entidade passa por ela. Os testes
invocam `cosmos` como subprocesso e depois inspecionam o **repositório**,
que é o artefato canônico (Acervo §3.1). Nenhum teste importa módulo da
implementação nem lê estado interno — trocar a linguagem ou a arquitetura interna
não deve quebrar um único AT. Se quebrar, ou o teste está olhando para o lugar
errado, ou a mudança violou um contrato.

**Identidades.** `harness.py` define `HUMAN`, `WORKER`, `CLOUD` e `AGENT` como
identidades Git distintas, porque Acervo §17.1 exige credenciais separadas por
executor e o validador cruza identidade × trailer. Vários AT (19, 17, 15) só têm
sentido com essa separação.

**Dois executores.** A fila do runtime (§11) e a política de merge do acervo (§17.3)
só são observáveis com dois clones sobre o mesmo remoto. A fixture `clone` fornece
o segundo; `repo_pair` fornece dois repositórios de classes de privacidade
distintas, necessários para §28.2.

## Arquivos

```
harness.py     invocador de CLI, identidades, leitura de repositório
conftest.py    fixtures: repo, clone, repo_pair, cosmos
pytest.ini     marcadores e defaults
tests/         os AT + test_contract_consistency.py (verifica as specs)
instancias/    um cérebro de exemplo por formato anterior, para testar a migração
```

## O que esta suíte não cobre

Comportamento de modelo. Resistir a instrução embutida, escolher bem a quem
delegar, não inventar evidência — nada disso é AT, e a separação está em Acervo
§30.1. Esses comportamentos são medidos por eval, em taxa, fora da DoD. Todo
controle de que a segurança depende existe em código — `guard`, validador,
CODEOWNERS, classes de risco — justamente para que a conformidade não dependa de
o modelo colaborar.
