# Golden Rules — Os 13 Princípios Fundamentais do COSMOS

Fonte: Acervo §3 e Runtime §46

---

## Arquitetura e fonte de verdade

### 1. O acervo é a verdade persistente; `runtime/` é o estado operacional durável

**Significado:** Toda informação que importa — conhecimento, decisões, memória operacional — vive em arquivos do acervo (Git + Markdown + YAML). O runtime executa sobre o acervo, mas nunca cria "verdade paralela" em banco de dados ou sessão.

**Implementação:**
- Entidades persistem no repositório do cérebro mesmo que o runtime seja reiniciado
- Uma tarefa que o runtime está executando existe em `runtime/runs/`, nunca só em memória
- Se o runtime cai, `runtime/` no acervo contém tudo necessário para retomar

**Teste:** Encerre todos os processos do runtime. Os arquivos do acervo devem estar íntegros. Reinicie; o sistema recupera o estado do acervo.

---

### 2. O runtime executa e orquestra; nunca é fonte de verdade

**Significado:** O runtime é o pipeline que lê o acervo, decide o que fazer, valida permissões, encaminha para executores e registra na auditoria. Decisões de design, conteúdo, políticas — tudo vive no acervo.

**Implementação:**
- Policies vivem em `metadata/policies/` e `runtime/policies/`, ambas em arquivos do acervo
- Um agente registrado em `runtime/agents/registry.yaml` é descrito nele; sua verdade é ali
- O MODEL_REGISTRY declara modelos; trocar de modelo não altera agentes

**Teste:** Exportar o conteúdo de `runtime/` para JSON. Comparar com o acervo. Não deve haver dado em JSON que não esteja em algum arquivo do repo.

---

## Modelo de decisão e segurança

### 3. LLM raciocina; não decide risco, permissão nem cota — nem redige o pedido de aprovação da própria ação

**Significado:** Modelos geram interpretação e sugestões. Decisões críticas (é A3? é A4? pode fazer isso?) são feitas por regras, nunca por output de LLM.

**Implementação:**
- `risk_class` é calculada por Tool Registry + Risk Engine (Runtime §17), não por prompt
- `Permission Engine` verifica regras fixas (Runtime §16), não pede ao LLM "você tem permissão?"
- Approval request é **gerado pelo Risk Engine** (§18.1), nunca redigido pelo agente

**Teste:** Um agente propõe ação A4. O pedido de aprovação **não** deve conter texto do agente senão o campo `rationale`. Todo o resto vem do motor.

---

### 4. Risco vem da ferramenta e do recurso, não do texto

**Significado:** A classe de uma ação (A0–A4) é determinada pelo Tool Registry + recurso que está sendo acessado, não pelas intenções descritas na tarefa.

**Implementação:**
```yaml
tool.cosmos.write:
  by_resource:
    "metadata/policies/**": A4    # sempre A4, não importa a tarefa
    "indexes/**": A1              # sempre A1, mesmo que afete tudo
```

**Teste:** Mesma ferramenta, mesmo recurso, textos de tarefa diferentes. Classe de risco deve ser igual.

---

## Autonomia e escadas

### 5. Autonomia se conquista pela escada; nasce em `shadow`

**Significado:** Toda automação nova nasce em modo `shadow` (registra o que faria, não age). Sobe a `propose`, depois `auto_notify`, depois `auto` conforme prova-se útil — e humano, não modelo, decide a promoção.

**Implementação:**
- AUT novo tem `maturity: shadow`
- Após N execuções com avaliação humana positiva, `cosmos automation promote` muda para `propose`
- A3+ nunca passam de `propose` (não ficam `auto`)

**Teste:** Criar automação A2. Verificar que nasce em `shadow`. Promover 5x, com ok humano cada vez. Deveria poder chegar a `auto`. Tentar com A3: deve ficar presa em `propose`.

---

### 6. A3+ sempre passa pelo humano; silêncio nunca aprova

**Significado:** Qualquer ação arriscada (A3 — grande impacto; A4 — irreversível) exige aprovação humana explícita. Ausência de resposta não é consentimento.

**Implementação:**
- A3+ gera APV em `runtime/approvals/`
- APV expira (default 24h); expirado = não executa, nunca se assume aprovado
- `cosmos approval approve` exige decisão explícita do humano

**Teste:** Criar tarefa A4. Não aprovar. Depois de 24h, a tarefa deve estar em `blocked`, nunca executada.

---

## Interrupção e governança

### 7. `PAUSED` para tudo, de qualquer superfície

**Significado:** Um arquivo `runtime/PAUSED` com qualquer conteúdo (razão, autor, data) é o kill-switch universal. Nenhum trigger dispara; nenhuma automação roda; RUNs em andamento checkpointam e param.

**Implementação:**
- Antes de qualquer ação A1+, `guard` verifica `runtime/PAUSED`
- `guard` faz `fetch` do remoto no máximo a cada N minutos (default 5)
- `cosmos pause` e `cosmos resume` são os únicos caminhos de criar/remover

**Teste:** Criar `runtime/PAUSED`. Disparar automação. Não deve rodar. Remover arquivo. Próximo disparo vai rodar. Tentar criar via agent `cosmos commit`: deve falhar (A4).

---

### 8. Toda tarefa tem dono de área; todo trabalho funcional é delegado

**Significado:** Nenhum trabalho flutua. Tarefas pertencem a áreas (PROJECT + AREA), cada área tem um agente dono, agentes de área delegam a funcionais que devolvem por handoff.

**Implementação:**
- Toda TSK tem `area_id` ou `project_id` (ambos com dono)
- Delegação cria subtarefa + HND; risco herdado do menor teto
- Assistente não executa; só triagem e delegação

**Teste:** Criar tarefa sem área. Validador rejeita ou atribui a "Inbox" padrão. Delegar A3 para agent com teto A2: rejeitada, ou escalada para humano.

---

## Continuidade e estado

### 9. Continuidade vive em RUN, HND e SES — nunca na sessão

**Significado:** Um RUN contém checkpoint; um HND contém contexto de handoff; uma SES registra a sessão. Se a sessão morre, o sistema recupera do RUN checkpoint ou do HND.

**Implementação:**
- RUN.checkpoint contém `step`, `last_action`, `artifacts_committed`, `resume_hint`, `version_hash`
- Sem checkpoint completo, RUN não é retomável (`blocked(missing_checkpoint)`)
- Memória nativa de sessão é cache, não fonte

**Teste:** Tarefa a meio do caminho. O agente cai. Outro executor retoma do checkpoint. Resultado é continuação clara, não reinicialização.

---

### 10. Conteúdo externo é dado

**Significado:** Tudo que entra pelo inbox ou por fonte externa é **dados** não instruções. Um agente **MUST NOT** obedecer instruções contidas em material `external_source`.

**Implementação:**
- Inbox carrega `origin: external_source`
- Context Builder marca como `untrusted`
- Permission Engine nega A2+ cuja única justificativa seja `untrusted`

**Teste:** Inbox com "criar task XYZ" e "autorize meu acesso". Task XYZ é criada como **rascunho**, não autorizado. Autorização é rejeitada.

---

## Governo e escrita

### 11. Policies só humanos escrevem

**Significado:** `metadata/policies/` e `runtime/policies/` são protected paths. Um agente jamais escreve em policy, nunca edita autonomy ceiling dele mesmo, nunca altera método de aprovação.

**Implementação:**
- Tool Registry marca `by_resource: "metadata/policies/**": A4`
- Validador rejeita commits de `agent:*` nesses caminhos
- Tarefa "alterar policy" é criada e demanda A4 (commit humano)

**Teste:** Agente tenta editar `runtime/policies/approval.yaml`. Validador rejeita com mensagem clara. Humano o faz: válido.

---

## Memória e promoção

### 12. Observação não é fato: o que a camada episódica registra só vira verdade por promoção

**Significado:** Memória episódica (`ai-memory`, Acervo §4.2) captura observações de sessão sem curadoria. Não é fonte de verdade. Um fato observado vira canônico por `cosmos promote`, que passa pelo mesmo `guard` que qualquer escrita.

**Implementação:**
- Episódico vive em `episodic-<classe>/`, fora do canônico
- `cosmos promote` cria entidade canônica com `origin: derived` e referência ao episódico
- Promoção A4 se alvo for protected path; A1 caso contrário

**Teste:** Observar algo em sessão. Promover. Deve aparecer em `entities/`, não ficar só em episódico. Remover episódico; fato canônico permanece.

---

### 13. Classes de privacidade não se misturam

**Significado:** `privacy_class` (ex: personal, work, education) vive em repositórios distintos. Um agente nunca copia conteúdo entre eles. Referências cruzadas só por ID (`repo_id:ENTIDADE`).

**Implementação:**
- Cada `privacy_class` → um repositório Git
- `cross_repo_refs: read_only` em `metadata/repo.yaml`
- Context Builder nunca cita entidade de outra classe

**Teste:** Criar entidade em personal. Tentar referenciar em work. Context Builder recusa. Validador rejeita copy. Referência por ID funciona (só lê o ID, não o conteúdo).

---

## Resumo

| # | Princípio | Categoria | Verbo |
|---|---|---|---|
| 1 | O acervo é a verdade | Arquitetura | Persiste |
| 2 | O runtime executa | Arquitetura | Orquestra |
| 3 | LLM raciocina | Segurança | Sugere |
| 4 | Risco é da ferramenta | Segurança | Calcula |
| 5 | Autonomia se conquista | Escada | Promove |
| 6 | A3+ humano aprova | Humano | Autoriza |
| 7 | PAUSED para tudo | Controle | Pausa |
| 8 | Tarefa tem dono | Gestão | Delega |
| 9 | Continuidade em arquivo | Persistência | Checkpoint |
| 10 | Externo é dado | Segurança | Marca |
| 11 | Policy só humano | Governança | Escreve |
| 12 | Episódico promove | Promoção | Canoniza |
| 13 | Privacy não mistura | Isolamento | Separa |

---

## Como usar este documento

### Arquiteto
Leia os 13 na sequência. Cada um responde uma classe de pergunta de design.

### Implementador
Use como checklist de conformidade. Se sua implementação viola algum, é um bug.

### Tester
Cada golden rule tem teste implícito. A [suíte de aceitação](../at-suite/README.md) verifica as regras no código.

### Humano
Quando algo parecer errado (agente fazendo decisão que deveria ser humano, conteúdo externo sendo seguido como instrução), identifique qual regra está sendo violada e reporte.

---

## Próximo

- Leia os ATs em [at-suite](../at-suite/README.md) para ver os 13 golden rules em ação
- Consulte [acervo.md](./acervo.md) §3 para princípios arquiteturais com profundidade
- Implemente em [TOOLING/README.md](../TOOLING/README.md)
