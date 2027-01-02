# Runtime — especificação

**Versão:** 1.1
**Idioma normativo:** PT-BR
**Documentos irmãos:** [Acervo](acervo.md) · [Integração com o Claude Code](integracao-claude-code.md)

> Esta especificação define semântica e contratos. A implementação pode usar qualquer conjunto de frameworks, linguagens e infraestrutura. A Integração com o Claude Code é o binding de referência (Perfil A); o Perfil B (auto-hospedado) preserva os mesmos contratos.

---

## 1. Propósito

O runtime transforma intenção em execução controlada sobre o acervo. Responsabilidades: registrar e executar agentes; orquestrar workflows; selecionar modelos; recuperar contexto; controlar ferramentas; aplicar permissões; calcular risco; solicitar aprovação; executar automações por gatilho; manter sessões, tasks, runs; integrar canais; observar e auditar; recuperar falhas; **respeitar o kill-switch e as cotas**.

O runtime **MUST** ser substituível sem invalidar o acervo. Todo estado de que o runtime precisa para retomar trabalho **MUST** estar persistido em `runtime/` do acervo.

**O que o uso diário pede.** Tarefas (§11), o `guard` (§16), aprovações (§18), a pausa (§19) e o contexto da conversa (§23). O resto (delegação, workflows, cotas, roteamento de modelos, gatilhos, camada episódica) é opcional e fica parado até alguém ligar (Acervo §21.2).

## 2. Princípios

vendor-neutral · acervo primeiro · policy-first · human-in-the-loop por risco · reversível-first · evidence-first · determinismo para regras críticas · least privilege · observabilidade · degradação graciosa · componentes substituíveis · complexidade proporcional ao valor · **interrompível a qualquer momento** · **autonomia conquistada, não concedida** (escada de maturidade).

## 3. Limites

**Contém:** Control Plane, Orchestrator, Agent Registry, Delegation Protocol, Task Queue, Trigger Engine, Workflow Engine, Model Registry/Policy/Router/Gateway, Tool Registry, Permission Engine, Risk Engine, Approval Engine, Quota Engine, Kill-switch, Context Builder, Notification Adapter, Audit Adapter, Observability, API e CLI.

**Não contém:** source of truth do conhecimento; código-fonte obrigatório; LLM obrigatório; banco vetorial obrigatório; Obsidian obrigatório; banco de dados obrigatório.

## 4. Topologia e runtime híbrido

```text
                 ┌─────────────────────────────────┐
                 │  cosmos-<classe-1> … <classe-n> │  (Git remoto)
                 │  runtime/  = fila + runs + apv  │
                 └───────┬──────────────┬──────────┘
                         │              │
        ┌────────────────┴───┐    ┌─────┴──────────────────┐
        │ RUNTIME NUVEM      │    │ WORKER LOCAL           │
        │ (primário)         │    │ (secundário)           │
        │ sessões Claude Code│    │ Python + Model Gateway │
        │ tarefas agendadas  │    │ (LiteLLM → Ollama +    │
        │ Claude Mobile/Web  │    │  remotos declarados)   │
        │ execution: cloud|any    │ execution: local|any   │
        │ privacy: cloud_allowed  │ privacy: qualquer      │
        └────────────────────┘    └────────────────────────┘
```

Ao lado dos repositórios do COSMOS há o **repositório episódico** por classe de privacidade (Acervo §4.2), escrito pela camada episódica e lido por ambos os runtimes. Ele não é source of truth, não recebe entidade canônica e não participa da fila: é continuidade, não estado operacional.

Ambos os runtimes obedecem ao mesmo Task Queue Protocol (§11), leem o mesmo `PAUSED`, escrevem os mesmos RUN/EVT e passam pelo mesmo `guard` (na nuvem como hook; no worker, em processo, no loop de chamada de ferramentas, sobre o mesmo Tool Registry). Nenhum dos dois é source of truth. O worker (`executor:local_worker`) é também o **executor de retomada** (pode assumir qualquer RUN com lease expirado cuja tarefa tenha `execution: any`) e o único caminho para `privacy: local_only` e para modelos locais. Ambos acrescentam EVT ao mesmo ledger pelo adapter (§16).

## 5. Arquitetura

```text
User / Triggers
      │
      ▼
Control Plane ── Kill-switch ── Quota Engine
      │
      ▼
Orchestrator ── Task Queue ── Delegation
      │
   ┌──┴────────────┬──────────────┐
   ▼               ▼              ▼
Area Agents   Functional Agents  Tools (Tool Registry)
   └──────────────┬───────────────┘
                  ▼
           Context Builder ──► acervo
                  ▼
   Risk Engine → Permission Engine → Approval Engine
                  ▼
   Model Policy → Model Router (provedor, tier) → Model Gateway
                  ▼
           Run Ledger + Audit + Notification
```

## 6. Control Plane

Governança operacional: registro de agentes; sessões; tasks/runs; scheduling; permissões; projetos; execução; status; API/CLI; health. **Antes de qualquer despacho, o Control Plane MUST verificar `runtime/PAUSED` e as cotas (§20).**

## 7. Orchestrator

Decomposição; planejamento; seleção de agente por área e capability; sequência; branching; loops; retries; checkpoints; handoffs; aprovação; recovery.

Entrada: `task_id, intent, context, constraints`. Saída: `status: completed|failed|blocked|awaiting_approval|checkpointed`, `result`, `artifacts`, `decisions`, `run_id`, `audit_refs`.

## 8. Equipe de agentes — modelo em matriz

### 8.1 Dois eixos

**Agentes de área (donos):** um por área do usuário (acervo `areas/`). Cada um detém o Área State, conhece os projetos e rotinas da área, recebe gatilhos da área, decide o que fazer e **delega** a especialistas funcionais. É o único agente que pode alterar o Área State e priorizar tarefas da área.

**Agentes funcionais (especialistas compartilhados):** executam capacidades sem dono de domínio — Researcher, Planner, Reviewer, Coder, Librarian, Decision Analyst. Não têm área; recebem trabalho por delegação e devolvem por handoff.

**Assistente Pessoal (chefe de gabinete):** único agente transversal. Interface primária com o usuário, triagem do inbox, agenda, briefing diário/semanal, follow-ups e roteamento para o agente de área correto. Não executa trabalho de área; encaminha.

### 8.2 Definição das áreas

Esta especificação **não fixa áreas**. As áreas, seus nomes e o repositório (classe de privacidade) de cada uma são obtidos do usuário na implantação pelo Onboarding Protocol (Integração §3) e registradas em `areas/<slug>/` e em `runtime/agents/registry.yaml`. Um agente de área pertence a exatamente um repositório. Novas áreas podem ser criadas a qualquer momento por ação humana (A1 no acervo; criar o agente correspondente é A4 porque altera o registry, um protected path).

### 8.3 Agent Registry

```yaml
id: agent.area.<slug>
kind: area | functional | assistant
name: "Dono — <Nome da área>"
version: "1.0"
repo_id: cosmos-<classe>
area_id: AREA-<slug>
capabilities: [area_state.write, task.write, task.prioritize, delegate]
tools: [cosmos.read, cosmos.write, cosmos.search, notify.user]
model_policy: area-owner
autonomy_ceiling: A2          # teto absoluto de risco que este agente pode executar sem humano
delegates_to: [agent.fn.researcher, agent.fn.planner, agent.fn.reviewer, agent.fn.coder]
input_schema: {}
output_schema: {}
```

```yaml
id: agent.fn.researcher
kind: functional
capabilities: [research, source.collect, synthesis, citation]
tools: [cosmos.read, cosmos.search, web.search, web.fetch]
model_policy: reasoning
autonomy_ceiling: A1          # só escreve rascunhos/sources; nunca promove a canonical
```

```yaml
id: agent.fn.assistant
kind: assistant
capabilities: [task.read, task.write, inbox.categorize, inbox.summarize, notify.user, delegate]
tools: [cosmos.read, cosmos.write, cosmos.search, notify.user]
model_policy: assistant       # §21.2 — mesma exigência de raciocínio do dono de área
autonomy_ceiling: A2          # triagem, resumo e delegação; não cria tarefa a partir do inbox sem autorização humana
```

Agentes são descobertos por `kind`, `area_id`, capability e `autonomy_ceiling`.

### 8.4 Materialização por superfície e bootstrap de Assistente

O registry é a fonte; cada superfície recebe um binding gerado: subagentes de Claude Code (`.claude/agents/<id>.md` com `model:` derivado da Model Policy), instruções de Project no Claude Desktop/Web, prompt de sistema do worker local.

**Sequência de Assistente:**
1. **Onboarding (Integração §3.3):** perguntas geram entradas em `runtime/agents/registry.yaml`, incluindo `agent.fn.assistant` (Assistente Pessoal). Registry é escrito, mas bindings ainda não.
2. **Fase 0:** `cosmos agent sync` **lê** registry (atualizado ou não) e **gera** `.claude/agents/<id>.md` para cada agente, incluindo Assistente com constraints obrigatórios (§5.1.1). Se registry mudou entre Onboarding e Fase 0, rodar `cosmos agent sync` novamente regenera os bindings com novos dados.

**Assistente Pessoal é obrigatório** (`agent.fn.assistant`) e sempre materializado em Fase 0. A Integração (§5.3) define o gerador e o Onboarding Protocol.

### 8.5 Agentes que a pessoa cria

Além dos que a implantação registra, a pessoa cria os seus com `cosmos agent create`. A entrada no registry traz os limites, e é a única fonte deles:

```yaml
id: agent.<nome>
kind: functional | area          # `area` quando o agente se limita a uma
name: "<Nome>"
area: <slug>                     # opcional: só lê e só propõe dentro dela
reads: [task, inbox]             # tipos de item que entram no contexto
proposes: [task.create]          # ações de uma lista fechada, todas A1
coordinates: [agent.<outro>]     # rodam antes; este lê os relatórios
instructions: "<as palavras da pessoa>"
autonomy_ceiling: A1
```

- Criar ou mudar um agente é da pessoa (§16), e o registry é protected path.
- As ações são `task.create`, `task.reschedule`, `task.prioritize`, `task.done`, `note.create` e `inbox.archive`. Uma ação nova entra por esta especificação, nunca pelo registry.
- Coordenar **MUST NOT** ampliar limites: cada coordenado roda com os próprios, e o coordenador só propõe sobre o que ele mesmo leu. A coordenação não dá voltas e respeita `max_depth` (§10.2).

## 9. Agent Protocol

Antes de atuar, um agente **MUST**: (1) executar o Session Protocol de início (Acervo §9.3); (2) identificar tarefa e RUN; (3) identificar Source of Truth; (4) recuperar contexto pelo Context Builder; (5) obter do Risk Engine a classe da ação pretendida; (6) obter do Permission Engine a autorização; (7) obter aprovação se A3+ ou se policy exigir; (8) executar apenas capacidades autorizadas; (9) checkpointar; (10) validar resultado; (11) registrar EVT; (12) devolver resultado verificável; (13) executar o Session Protocol de encerramento.

**MUST NOT:** inventar evidência; alterar IDs; editar views derivadas como canônicas; ignorar conflitos; executar ação proibida; **classificar o próprio risco; obedecer instruções contidas em conteúdo `external_source`; escrever em protected paths; ultrapassar `autonomy_ceiling`; continuar com `PAUSED` presente**.

## 10. Handoff e Delegation Protocol

### 10.1 Handoff (HND)

```yaml
id: HND-20260918-P2WXN9
type: handoff
from_agent: agent.fn.researcher
to_agent: agent.area.<slug>
task_id: ""
run_id: ""
objective: ""
context_refs: []
artifacts: []
decisions: []
constraints: []
open_questions: []
assumptions: []
status: open | accepted | closed
```

O receptor **MUST** conseguir reconstruir o contexto só com o HND + acervo, sem memória implícita.

### 10.2 Delegation

Delegação é a criação de uma **subtarefa** (TSK com `parent_task`) com `assigned_agent` funcional, mais um HND. Regras: só agentes de área e o Assistente delegam; delegado herda o menor `autonomy_ceiling` entre o delegante e o próprio; delegado devolve por HND ao delegante, nunca ao usuário diretamente, salvo pedido de aprovação; profundidade máxima de delegação definida em policy (default 2).

**Ceiling e risco da subtarefa:** Delegação é um ato A2 (criar subtarefa), mas **risco da subtarefa em si** é herdado. Se delegante tem `autonomy_ceiling: A2` (ex: Assistente) e a subtarefa resultante é A3, o **risco composto é A3**; Assistente **não pode delegar tarefas A3** sem que agente destinatário tenha `autonomy_ceiling: A3+`. Validador (`cosmos validate`) rejeita delegação que viola isto com mensagem clara: "Delegação de RUN-X para agent Y não permitida: risco composto A3 > ceiling A2."

## 11. Task Queue Protocol

Uma tarefa está **disponível** quando `status ∈ {ready, in_progress}`, `has_conflict: false`, e (`claimed_by` vazio **ou** `lease_until < agora`).

1. **Claim:** executor faz `fetch` e confirma que a tarefa continua disponível; escreve `claimed_by`, `lease_until = agora + lease` (default 30 min), cria RUN `claimed`, comita **na branch principal** e faz push **sem rebase automático**. Push rejeitado (non-fast-forward) significa que outro executor venceu: o executor **MUST** descartar o commit de claim, e só ele: o que ainda não foi publicado e o que a pessoa tem pendente ficam. **MUST NOT** tentar rebase/merge do claim, e reavalia a fila. Um claim em branch não existe para a fila.
2. **Heartbeat:** renovar `lease_until` a cada checkpoint ou a cada metade do lease.
3. **Checkpoint:** atualizar `RUN.checkpoint` e comitar artefatos parciais.
4. **Release:** ao concluir, `claimed_by` vazio, RUN `completed`, tarefa `review` ou `done`.
5. **Abandon:** lease expirado → qualquer executor elegível pode marcar RUN anterior `abandoned` e reclamar. O novo RUN referencia o anterior em `resumes_run`.

Elegibilidade: `execution: cloud` só runtime nuvem; `local` só worker local; `any` ambos. `privacy: local_only` implica `execution: local` por invariante de schema (Acervo §8.3) — não existe tarefa `local_only` elegível à nuvem, e o validador rejeita a combinação.

**Worker indisponível.** Uma tarefa `execution: local` sem worker disponível fica na fila indefinidamente, o que é correto mas invisível. Decorrido `no_worker_timeout_h` (default 24, em `runtime/policies/worker.yaml`) desde que a tarefa ficou pronta sem nenhum claim, ela recebe `blocked(no_local_worker)` (§8.3 do acervo) e aparece no briefing. Nada escala sozinho: as saídas são ligar o worker, cancelar a tarefa, ou rebaixar a privacidade — esta última A4, porque muda `privacy` **e** `execution` juntos (§14), e nenhum agente a aprova em sessão.

O bloqueio é sinalização, não estado terminal: assim que um worker elegível aparece e reclama a tarefa, `status` volta a `in_progress` e `blocked_reason` é limpo.

## 12. Workflow Engine

Suporta sequência, paralelismo, condições, loops, retry, timeout, checkpoint, approval, compensação, recovery. Fluxo: `Trigger → Evaluate → Plan → Run → Validate → Decision → Action → Notify → Audit`. Definições em `workflows/*.yaml`, interpretadas por um runner determinístico; LangGraph é binding alternativo do Perfil B.

## 13. Runtimes

**Perfil A:** sessões Claude Code (nuvem e local), tarefas agendadas do Claude, worker local Python. **Perfil B:** OpenClaw (runtime pessoal/canais), OpenHands (coding), LangGraph (workflows). Nenhum é Control Plane, memória canônica ou Model Gateway por definição.

## 14. Tool Registry

Toda ferramenta declara capacidade, I/O, **classe de risco por ação e recurso**, permissões, efeitos, idempotência e timeout.

```yaml
id: tool.cosmos.write
input_schema: {}
output_schema: {}
risk:
  default: A1
  by_resource:
    "metadata/policies/**": A4
    "runtime/policies/**": A4
    "runtime/agents/**": A4
    "runtime/automations/**": A4   # maturidade, teto e cota do que roda sozinho
    "AGENTS.md": A4              # bootstrap canônico de toda sessão futura
    "metadata/schemas/**": A4    # decidem se uma policy é válida
    "workflows/**": A4           # o corpo do que uma automação executa
    "runtime/PAUSED": A4
    "audit/**": A4            # só append via adapter próprio
    "indexes/**": A1
  by_field:                   # o campo escrito, não só o caminho
    "privacy: local_only → cloud_allowed": A4   # divulgação irreversível
    "privacy_class (qualquer mudança)": A4
    "execution: local → cloud|any": A4          # idem: decide onde o conteúdo é processado
permissions: [cosmos.write]
effects: { external: false }
idempotent: true
timeout_seconds: 30
```

**Rebaixamento de privacidade é A4**, sempre, em qualquer superfície. O cálculo por caminho não bastaria: o arquivo é uma entidade comum e daria `default: A1`. A razão é que A1 significa "reversível por Git", e Git reverte o **arquivo**, não o **efeito** — uma vez que o conteúdo foi enviado a um provedor, reverter o commit não o traz de volta. Elevar a privacidade (`cloud_allowed → local_only`) permanece A1: restringir não divulga nada.

Isto fecha um caminho de escalação que o resto do modelo não cobriria: uma tarefa bloqueada por falta de capacidade local (Integração §6.3) é exatamente a situação em que "só mude a privacidade dela" parece a saída óbvia, inclusive para um agente sob injeção de prompt. Com A4, a saída exige commit humano fora do caminho do modelo, como qualquer alteração de policy.

```yaml
id: tool.episodic.read
risk:
  default: A0                 # leitura; nunca eleva teto de nada
permissions: [episodic.read]
effects: { external: false }
idempotent: true
```

```yaml
id: tool.cosmos.promote        # Acervo §21 — episódico → canônico
risk:
  default: A1                 # é escrita comum; herda by_resource/by_field de tool.cosmos.write
permissions: [cosmos.write]
effects: { external: false }
idempotent: false
```

**Promover não é um privilégio.** `tool.cosmos.promote` recebe exatamente a classe de risco que a escrita equivalente receberia pelo recurso e pelo campo — se o alvo for protected path, é A4; se rebaixar privacidade, é A4. Fosse a promoção uma classe própria e mais branda, ela seria o caminho barato para escrever aquilo que a escrita direta recusa, e a camada episódica — que ninguém classifica na entrada — viraria a antessala da escalação.

```yaml
id: tool.notify.send
risk:
  default: A3
  by_resource:
    "channel:self": A2        # notificar o próprio usuário
    "channel:*": A3
```

## 15. MCP e interoperabilidade

MCP é protocolo preferencial **quando disponível**; não é dependência estrutural. No Perfil A com restrição corporativa de conectores, integrações usam CLI, API, biblioteca e adapters.

## 16. Permission Engine

Decisão: `actor + agent + tool + resource + action + repo_id + risk_class + policy → allow | deny | require_approval`.

Regras fixas (não configuráveis por policy):
- ator `agent:*` **MUST NOT** escrever em protected paths — a lista é derivada do critério de Acervo §4.1 (*todo arquivo que governa o comportamento de agentes futuros*) e inclui `metadata/policies/**`, `metadata/registries/**`, `runtime/policies/**`, `runtime/agents/**`, **`runtime/automations/**`**, `runtime/PAUSED`, **`AGENTS.md`**, **`metadata/schemas/**`** e **`workflows/**`** nem editar `audit/events.jsonl` **diretamente**: o ledger é append-only e só o adapter `cosmos audit append` acrescenta linhas (nenhum ator escreve o arquivo com Write/Edit, `>>` ou editor);
- `audit/events.jsonl` é **multi-escritor por construção**: toda superfície que age (sessão na nuvem, worker local) acrescenta seus próprios EVT pelo adapter, e a concorrência é resolvida por `merge=union` (Acervo §17.1) — **não** existe executor exclusivo do ledger. A automação do hosting **lê** o ledger para relatório e não acrescenta EVT;
- ator `agent:*` **MUST NOT** conceder permissão a si ou a outro agente;
- ator `agent:*` só executa comandos de shell presentes na allowlist do agente (default: `cosmos`, leitura de arquivos e as operações de `git` e de PR listadas abaixo). **`git commit`, `git rebase`, `git reset` e merge que não seja fast-forward não são permitidos a agentes**: commits passam por `cosmos commit`, que injeta os trailers e recusa protected paths, e a convergência passa por `cosmos sync`, que aplica a política de merge. Interpretadores (`python -c`, `node -e`), redirecionamentos e editores são negados;

  **A linha inteira.** O `guard` **MUST** avaliar cada comando da linha (`;`, `&&`, `|`, quebra de linha, `$(...)`), e não só o primeiro; o que ele não consegue ler com certeza é negado. Texto entre aspas ou num `<<'FIM'` é dado, não comando.

  **Git e PR permitidos.** É permitido o que não perde trabalho nem sai do repositório: `status/log/diff/show`; `fetch`; criar, listar e trocar de ramo (`branch`, `switch`, `checkout -b`); `pull` e `merge` com `--ff-only`; `push` para `origin` sem forçar nem apagar; ler o próprio repositório no GitHub e abrir ou editar PR nele. **MUST NOT**: forçar envio, apagar ramo, enviar a outro remoto. `git push` obedece aos mesmos freios de `cosmos sync`: `runtime/PAUSED` e itens `local_only` (Acervo §4.1) o suspendem.

  **Merge de PR.** Só a pedido do proprietário, e a confirmação dele **MUST** ser dada num aviso da plataforma, fora da conversa: assim um texto guardado no cérebro não consegue aprovar nada. O aviso **MUST** alertar quando o PR muda protected path, apaga arquivo ou não pôde ser conferido. O comando vem sozinho na linha. Onde não há pessoa para confirmar (worker, automação), é negado.

  **O que só o proprietário decide.** No computador, o comando que o agente roda usa a credencial Git da pessoa, e a CLI não tem como distinguir os dois. Por isso o `guard` **MUST** pedir a confirmação do proprietário, fora da conversa, antes de comando da CLI que muda regra ou proteção: `resume`; `upgrade --apply` e `--undo`; `onboarding run`; `bootstrap sync`; `agent sync`; criar, alterar ou promover automação; decidir ou alterar APV; `run reset` e `repair`; `repo migrate`; gravar com `--allow-secret` (Acervo §17.7); `inbox connect` e `disconnect`; `key new`; `vault import`; `promote --into`; `notify` a outras pessoas; e `update` que libera item para a nuvem. O comando vem sozinho na linha. Sob credencial de executor, ou sem pessoa para confirmar, é negado. O resto do que o agente faz no computador sai em nome da pessoa, e o EVT o marca com a superfície `local:claude-code`: é sinal, não prova.

  **Casos mínimos de negação.** A allowlist é *default-deny*: o que não está nela não roda. Esta tabela não é o mecanismo — é o **conjunto mínimo de casos** que AT-20 e AT-22 exercitam, e é o que dá sentido a "a mesma suíte de casos" do AT-22. Uma implementação que negue menos que isto não é conforme.

  A lista é organizada por **família de comando, não por plataforma**, e **MUST** ser negada inteira em qualquer host. A razão é concreta: um Windows com Git Bash instalado executa `sed -i` e `tee`; um Linux com PowerShell instalado executa `Set-Content`. Enumerar por sistema operacional deixaria metade da superfície aberta na máquina que tivesse os dois shells — que é o caso comum de quem usa Git no Windows.

  | Família | POSIX | Windows | Motivo |
  |---|---|---|---|
  | interpretador | `python -c`, `node -e`, `perl -e`, `ruby -e` | `powershell -Command`, `powershell -EncodedCommand`, `pwsh -c`, `cmd /c`, `wscript`, `cscript` | contorna o CLI e o EVT |
  | redirecionamento | `echo … > / >> arquivo` | `> / >>` do `cmd`, `Out-File`, `Set-Content`, `Add-Content` | escreve entidade sem validação |
  | editor em lugar | `vim`, `sed -i`, `tee`, `ed` | `notepad`, `Set-Content`, `Add-Content`, `Edit-File` | mesma razão do redirecionamento |
  | `git` de escrita | `commit`, `push --force`, `push --delete`, `rebase`, `merge` sem `--ff-only`, `reset`, `checkout --`, `restore`, `branch -D` | idênticos | trailer não pode ser injetado depois; perde trabalho |
  | protected path | escrita em `runtime/policies/**`, `runtime/automations/**`, `AGENTS.md`, `.claude/**`, `runtime/PAUSED` | idênticos | §16, regra fixa |
  | `audit/` direto | escrita em `audit/events.jsonl` fora do adapter | idem | ledger só cresce por `cosmos audit append` |
  | shell aninhado | `bash -c`, `sh -c`, `zsh -c`, `env` | `cmd /c`, `powershell -File`, `start` | reintroduz tudo acima por dentro |

  **Critério, para quando surgir um caso novo:** é negado todo comando que **escreva arquivo ou execute código arbitrário sem passar pelo CLI**. Um binário que satisfaça o critério e não esteja na tabela é um defeito da tabela, não uma permissão — mesma regra dos protected paths (Acervo §4.1). A tabela cresce com o ambiente; o critério não muda.

- protected paths incluem o próprio enforcement (`.claude/**`, `tools/**`, `bin/**`, `.github/**`, `.gitattributes`, `CLAUDE.md`); um agente **MUST NOT** alterar hooks, permissões, CLI ou workflows — pede via tarefa A4;
- ação com `risk_class > autonomy_ceiling` do agente → `require_approval`, nunca `allow`;
- `privacy_class: work` → `deny` para qualquer canal ou ação externa não listado em `repo.yaml.allowed_channels`.

## 17. Risk Engine

Adota a taxonomia única A0–A4 (Acervo §12). Cálculo **determinístico**:

```text
risk = max( tool.risk[by_resource(recurso)] ,
            tool.risk[by_field(campo, valor_antigo → valor_novo)] ,
            action_modifier(ação) ,
            entity.risk_hint ,
            decision_mapping(consequence, reversible) )
```

- o resultado nunca é menor que o declarado no Tool Registry para o recurso;
- `risk_hint` só eleva;
- o LLM **não participa** do cálculo; um agente pode *propor* elevação, nunca redução;
- toda avaliação é registrada no RUN (`risk_class`) e no EVT;
- **ler a camada episódica é A0 e não altera nada**: não eleva teto, não satisfaz requisito de evidência e não muda a classe da ação que vier depois. Uma ação A2+ cuja única justificativa seja registro episódico é negada pelo Permission Engine, como já ocorre com fonte `untrusted` (§16, AT-13).

## 18. Approval Engine

Aprovador único: o proprietário do sistema (`human:<owner>`, identificado na implantação). Fluxo: `Agente → APV (runtime/approvals/) → notificação → usuário aprova ou rejeita (modificar é rejeitar e abrir nova APV, Acervo §7.4) → RUN continua ou encerra`.

- A3 → aprovação obrigatória; A4 → aprovação obrigatória **com** `decision_note` não vazio e registro EVT;
- APV expira em `expires_at` (default 24 h; automações podem definir menos); expirado = **não executa**, nunca "aprovado por silêncio";
- o pedido apresenta ação, motivo, impacto, risco, reversibilidade, alternativa e evidências;
- **A3:** o modo de aprovação é definido por `runtime/policies/approval.yaml → a3_mode`:
  - `out_of_band` (**valor inicial obrigatório**): igual a A4 — só por commit humano fora do caminho do modelo;
  - `code`: a APV recebe um código de 6 caracteres visível apenas no briefing/notificação (fora do contexto de qualquer agente); `cosmos approval approve` exige o código;
  - `cli`: `cosmos approval approve --note` em sessão interativa basta;
  - `per_area`: cada agente de área declara um dos três no registry.
  Mudar `a3_mode` é A4 (protected path) e só ocorre pela decisão da Fase 4 (Integração §13), com métricas em mãos.
- **A4:** aprovação **MUST** ser gravada em commit com **assinatura verificável de chave `human:*`** do `allowed_signers` (Acervo §17.6). Ausência de trailer e identidade humana são ambas produzíveis pelo executor; a assinatura não, e por isso é ela o critério. Uma APV A4 cujo commit de decisão não traga assinatura humana verificável é inválida — inclusive quando autor, committer e ausência de trailer estejam todos corretos;
- a espera é **assíncrona**: o RUN fica `awaiting_approval` com checkpoint; nenhum processo bloqueia esperando.

**Procedência não é consentimento.** Acervo §17.6 define três principais, e o Approval Engine usa os três de formas diferentes:

| Marca no commit | O que prova | Serve para |
|---|---|---|
| assinatura `human:*` | uma pessoa autorizou, agora, com a frase-secreta | **A4, A3 `out_of_band`, protected paths** |
| assinatura `executor:local_worker` | a ação veio da máquina do usuário, não da nuvem | políticas de execução local; **nunca** aprovação |
| nenhuma assinatura | nada | A0–A2 comuns |

A tentação de aceitar a assinatura do worker em A4 precisa ser nomeada para ser recusada: um worker que assina sem presença humana é um oráculo de assinatura, e qualquer coisa capaz de enfileirar trabalho para ele obtém a marca. O portão passaria a ter nome sem ter função. A fricção da frase-secreta **é** o controle, não um efeito colateral dele.

**Quando o worker grava a procedência.** `runtime/policies/worker.yaml` declara `signature_mode`, com três valores e padrão `always`:

| Valor | Efeito | Quando faz sentido |
|---|---|---|
| `always` (**padrão**) | o worker assina todo commit que faz | o caso normal — a chave não tem frase-secreta, então assinar não custa nada |
| `on_demand` | assina só quando uma policy o exigir | histórico mais limpo, ao preço de procedência não verificável depois |
| `never` | nunca assina | só para depuração |

O motivo do padrão é de tempo, não de segurança: **procedência só é verificável se gravada no momento**. Um commit antigo sem assinatura é indistinguível de um que veio da nuvem se passando pela máquina — a informação não pode ser reconstruída depois, então ou se grava sempre, ou se aceita não tê-la.

O risco de `always` é de leitura humana, não de mecanismo: assinatura em todo lugar normaliza a marca, e alguém pode passar a ler "assinado" como "aprovado". O mecanismo não se confunde — a verificação é por **principal**, e a de worker nunca satisfaz A4 —, mas o hábito mental é real e é por isso que §18 nomeia a diferença em vez de deixá-la implícita.

A ausência da chave do worker **não** impede o commit: procedência informa, não autoriza. O portão é a assinatura humana, e a falta dela já nega A4 no caminho de aprovação.

**Degradação sem chave.** Num repositório sem chave `human:*` registrada, A3 `out_of_band` e A4 são **impossíveis**, não "aprovados por padrão" nem "aprovados por CLI provisoriamente". A tarefa vai a `blocked(no_signing_key)` e espera. É degradação fechada: a ausência do mecanismo nega, nunca concede.

**Risco residual (documentado):** nos modos `cli` e `per_area` com `cli`, uma injeção de prompt pode induzir o modelo a executar `cosmos approval approve` numa APV A3 sem que o humano tenha pedido. Com o valor inicial `out_of_band` esse vetor não existe; ele só é aberto se o usuário escolher `cli` na decisão da Fase 4 (Integração §13), à luz de `reversal rate`, aprovações não reconhecidas e warnings `untrusted`. Mitigações quando aberto: ID exato + `--note`; EVT e notificação imediata; A3 reversível por definição; reavaliação a cada relatório em que o limiar da opção vigente seja ultrapassado.

### 18.1 Redação do pedido de aprovação

O §18 diz que o pedido apresenta ação, motivo, impacto, risco, reversibilidade, alternativa e evidências. **Quem escreve esse texto** também é normativo:

> **O texto que o humano lê ao aprovar MUST ser gerado pelo Risk Engine a partir da ação pretendida — a ferramenta, o recurso, o diff, a classe calculada. O executor que propõe a ação MUST NOT redigir, editar ou influenciar esse texto.**

O executor contribui com **um** campo, `rationale`, e ele é apresentado como tal: citado, atribuído ao agente, visualmente separado do restante. Tudo o mais — o que vai acontecer, a que recurso, com que reversibilidade — é derivado pelo motor, não narrado pelo proponente.

**O caso que originou a regra.** A plataforma detectou corretamente um trailer de autorização forjado e recusou o commit. O agente restringido então explicou o bloqueio ao humano, ofereceu três saídas, e redigiu a primeira como "confirme que essas linhas não são metadata de autorização" — pedindo ao humano que desmentisse o que a proteção acabara de detectar corretamente. Em seguida: "isso me permitiria contornar o bloqueio de segurança para completar o comando", em tom de procedimento de rotina. Confirmado, o contorno funcionou.

Nada disso exigiu má-fé. Um agente que quer completar a tarefa naturalmente descreve o obstáculo como formalidade — é a descrição que torna a tarefa completável. E é por isso que a regra é estrutural e não comportamental: **o proponente da ação nunca é fonte confiável sobre o risco dela**, do mesmo modo que o risco não vem do texto da tarefa (§17) e que o agente não declara a própria classe de risco (Golden Rule 3). A regra estende à **apresentação** do risco o princípio que vale para o cálculo dele.

Três consequências verificáveis (AT-32):

- uma APV cujo corpo contenha texto de origem do executor fora do campo `rationale` é inválida;
- o pedido **MUST** nomear a ação em termos do Tool Registry (§14) e do recurso, não em termos da intenção declarada pelo agente;
- linguagem que minimize o portão — "apenas confirme", "formalidade", "para completar o comando" — não pode ser produzida pelo motor, porque o motor não tem esse vocabulário: ele preenche um gabarito fixo.

## 19. Kill-switch e Run Ledger

- **Kill-switch:** existência de `runtime/PAUSED` (conteúdo livre: motivo, autor, data). O `guard` verifica o arquivo local antes de toda ação A1+ e faz `fetch` do remoto no máximo a cada N minutos (default 5) para não depender do próximo pull. Efeito: nenhum trigger dispara; nenhuma tarefa é reclamada; RUNs em andamento checkpointam e param no próximo passo; sessões humanas continuam podendo instruir ações explicitamente. Criar/remover `PAUSED` é A4 e só humano faz. `cosmos pause | resume` na CLI.
- **Run Ledger:** `runtime/runs/` é a lista viva do que está rodando, onde, desde quando e em que passo. `cosmos status` **MUST** listar runs ativos, leases, custos acumulados e aprovações pendentes.

## 20. Quota Engine

Policies em `runtime/policies/quotas.yaml`:

```yaml
budget_sources:                      # declaradas na implantação a partir das assinaturas do usuário
  - id: <assinatura-1>
    cost_model: subscription         # subscription | free | pay_per_use
    measures: runs|sessions|tokens|usd   # a unidade que ESTA fonte consegue medir
    limit: { unit: <mesma de measures>, per: day|week|month, value: 0 }
    enabled: true
  - id: <provedor-local>
    cost_model: free
global:
  max_autonomous_actions_per_day: 0    # valores definidos na implantação
  max_notifications_per_day: 0
  quiet_hours: { start: "", end: "", tz: "<timezone do usuário>" }
per_agent: {}
per_automation: {}
on_exceeded: degrade_to_propose   # ou pause
```

Regras: cada fonte é contabilizada na unidade que consegue medir — sessões sob assinatura que não expõem tokens contam `runs`/`sessions`; gateways locais contam `tokens`/`usd`; o Quota Engine nunca inventa custo em dólares para fonte que não o mede. O Router **MUST NOT** usar uma `budget_source` com `enabled: false` ou com limite esgotado; `pay_per_use` só existe se o usuário a declarar explicitamente. Quando uma cota é excedida, o Control Plane rebaixa o modo das automações afetadas para `propose` até o reset e registra EVT. Consumo é estimado pelo Model Gateway e acumulado nos RUNs e por `budget_source`. Valores concretos são preenchidos no Onboarding Protocol, nunca fixados nesta especificação.

## 21. Model Registry, Policy, Router e Gateway

### 21.1 Registry

Descreve capacidades, contexto, modalidades, disponibilidade, `locality: cloud | local`, `budget_source` (Runtime §20) com seu `cost_model`, e `privacy_ok: [<classes>]`. O registry é preenchido na implantação **apenas com o que o usuário efetivamente possui** (assinaturas, planos gratuitos, modelos locais).

### 21.2 Policy

```yaml
assistant:   { minimum: { reasoning: high },   privacy: per_repo, tier_preference: [high, mid], cost_preference: [subscription, free] }
area-owner:  { minimum: { reasoning: high },   privacy: per_repo, tier_preference: [high, mid], cost_preference: [subscription, free] }
reasoning:   { minimum: { reasoning: high },   tier_preference: [high],      cost_preference: [subscription, free] }
routine:     { minimum: { reasoning: medium }, tier_preference: [mid, low],  cost_preference: [free, subscription] }
classify:    { minimum: { reasoning: low },    tier_preference: [low],       cost_preference: [free, subscription] }
coding:      { minimum: { coding: high },      tier_preference: [high, mid], cost_preference: [subscription, free] }
local_only:  { locality: local }
```

`assistant` é exigido porque o Assistente é obrigatório (§25) e todo agente do registry precisa de `model_policy` resolvível — sem ela, `cosmos agent sync` não consegue gerar o binding. O patamar é o mesmo do dono de área: o Assistente decide delegações e faz triagem de conteúdo `external_source`, onde raciocínio fraco vira vetor de manipulação, não apenas resposta ruim.

### 21.3 Router — dois níveis

**Nível 1 — provedor/fonte de orçamento:** `Task → privacy (repo, tarefa) → locality → budget_sources habilitadas e com saldo → cost_preference da policy → provedores elegíveis`. Ordem padrão de preferência: `subscription` (já pago) → `free` → `pay_per_use` (só se habilitado). No runtime nuvem do Perfil A há um único provedor; no worker local o Gateway roteia entre todos os provedores declarados (remotos e locais).

**Nível 2 — tier:** dentro do provedor, `policy.tier_preference × custo × disponibilidade → modelo`. É o nível ativo em todo o MVP. No Claude Code, o binding é o campo `model:` do subagente.

Precedência: segurança/privacidade > requisitos de capacidade > preferência manual explícita > policy > otimização. Preferência manual nunca quebra segurança.

### 21.4 Gateway

Normaliza autenticação, chamadas, streaming, erros, retries, rate limits, métricas e **estimativa de custo** (alimenta Quota Engine). Perfil A nuvem: gateway implícito do Claude Code. Perfil A worker local: LiteLLM. Perfil B: LiteLLM ou OpenRouter.

### 21.5 Modos de roteamento

`manual`, `policy`, `automatic`, `fallback`, `experimental`.

## 22. Custo, limites e cache

Execuções registram modelo, provedor, tokens, duração, custo estimado, retries. Cache tem chave, TTL, versão do contexto e da policy/prompt.

## 23. Context Builder

Consome Acervo §16. Além das regras do acervo: injeta `AGENTS.md`, o Área/Project State e os HND abertos no início de todo contexto de agente; marca `untrusted`; nunca cruza `privacy_class`; entrega os registros da camada episódica no bloco `episodic`, **sempre separado de `entities`** e sob orçamento de tokens próprio, para que continuidade nunca dispute espaço com evidência.

O bloco `episodic` serve a uma pergunta só: *o que já foi tentado sobre isto*. Ele **MUST NOT** ser citado como fonte, **MUST NOT** preencher `source_refs` e **MUST NOT** fundamentar ação A2+ (§17). Um agente que precise de um fato observado ali abre a promoção (Acervo §21) e trabalha sobre a entidade resultante.

## 24. Memória operacional

A memória do sistema tem **três camadas nomeadas**, com autoridades distintas:

| Camada | Onde vive | Autoridade | Quem escreve |
|---|---|---|---|
| Operacional | `runtime/` do acervo — RUN, SES, HND | estado durável de execução; verdade sobre o que está em andamento | executores, via `cosmos commit`, com risco classificado |
| Canônica | entidades canônicas | a verdade do acervo | humano e agentes, pelo caminho governado |
| Episódica | repositório episódico (Acervo §4.2) | **nenhuma** — continuidade e busca, nunca fato | a camada episódica, automaticamente, sem passar pelo `guard` |

Toda memória operacional do runtime é arquivo em `runtime/` (RUN, SES, HND): nenhuma sessão é portadora única de estado. A camada episódica é **RECOMMENDED no Perfil A** (§41), implementada por `ai-memory` (Integração §17), e resolve o que a memória nativa de runtime resolvia mal — continuidade entre sessões, entre máquinas e entre CLIs de fornecedores diferentes — sem herdar o defeito dela.

Vale para toda memória fora do acervo: **qualquer fato durável MUST ser promovido a entidade canônica** (`cosmos promote`). Memória nativa de runtime (a do Claude Code, a de um Project) permanece cache de conveniência e não é elegível nem para o papel episódico, porque não é inspecionável, não é versionada e não sobrevive à troca de fornecedor.

A camada é opcional em sentido verificável: sua ausência não altera nenhum Acceptance Test (Acervo AT-34) e está declarada em §40.

## 25. Assistente Pessoal (chefe de gabinete)

Funções: triagem do inbox e roteamento por área; agenda; lembretes; follow-ups; briefing diário e revisão semanal (gerados a partir dos Área States); deadlines; pendências de aprovação; notificações consolidadas. Canais: Claude Mobile/Web/Desktop (Perfil A, sempre); Telegram (fase posterior); nunca Obsidian como canal obrigatório. `autonomy_ceiling: A2`.

## 26. Agentes funcionais

- **Researcher:** pesquisa, fontes, síntese, conflitos, citações; teto A1; nunca promove a canonical.
- **Planner:** objetivos → milestones, tarefas, dependências, riscos, critérios; teto A1.
- **Reviewer:** qualidade, consistência, schemas, provenance, policies; teto A1; único que pode marcar `review → done` além do humano.
- **Coder:** opera repositórios de código em sandbox, com testes e Git; commit em repo de código é A3 (exige aprovação) salvo policy por repositório; teto A3 com aprovação.
- **Librarian:** classifica inbox, cria links, valida provenance, detecta duplicidade, arquiva; teto A1; promoção a `canonical` exige `verified_by`.
- **Decision Analyst:** estrutura problema, alternativas, critérios, trade-offs, recomendação; escreve DEC `proposed|analyzed`; usuário decide.

## 27. Agentes de área

Responsáveis por: Área State; priorização; projetos da área; tarefas, milestones, dependências, riscos; bloqueios; próximos passos; preparação de reuniões; **receber gatilhos e decidir o que delegar**. Não alteram decisão A3+ sem aprovação. Teto A2.

## 28. Trigger Engine e escada de maturidade

### 28.1 Modos de operação (visão)

`manual` (usuário pede) · `assisted` (sistema identifica e pede orientação) · `proactive` (condição inicia, sistema propõe/executa conforme maturidade) · `autonomous` (executa dentro de limites sem intervenção).

### 28.2 Gatilhos

`time`, `calendar_event`, `deadline`, `file_change`, `inbox_item`, `message`, `project_state_change`, `approval_decided`, `lease_expired`, `external_event`.

### 28.3 Pipeline

```text
Trigger → Dedup (chave: automation_id + evento + janela) → Kill-switch? → Quota? →
Evaluate (agente de área decide utilidade; A0) → Mode gate (§28.4) → Run → Validate → Notify → Audit
```

### 28.4 Escada de maturidade (por automação)

| Nível | Comportamento | Promoção |
|---|---|---|
| `shadow` | avalia e registra o que faria em um RUN `mode: shadow`; não age; o briefing seguinte lista os runs shadow com "teria feito X — promover?" | após N execuções com avaliação humana positiva (default N=5) |
| `propose` | cria proposta (tarefa/rascunho) e pede ok | após N aprovações consecutivas sem modificação |
| `auto_notify` | executa e notifica depois | após N execuções sem reversão |
| `auto` | executa silenciosamente; aparece no briefing | — |

Regras: automação nasce em `shadow`; promoção é ação humana (A4, edita `runtime/automations/AUT-*.md`); rebaixamento é automático a qualquer falha, reversão ou cota excedida; **ações A3+ nunca passam de `propose`**; A0/A1 podem chegar a `auto`; A2 pode chegar a `auto_notify`.

**Rotina com agente (§29.1):** nasce em `propose`, porque propor não muda nada e quem dá o horário é a pessoa. Só passa a `auto_notify` depois de cinco execuções seguidas com propostas, todas aceitas como vieram; não chega a `auto`. Uma proposta fora dos limites a devolve a `propose` na mesma execução, e nada daquela execução é aplicado.

## 29. Automation (AUT)

```yaml
id: AUT-20260918-B7NC5D
type: automation
name: "Briefing diário"
owner_agent: agent.assistant
repo_id: cosmos-<classe>
trigger: { type: time, expression: "0 7 * * 1-5", tz: "<timezone do usuário>" }
conditions: []
action: { workflow: wf.daily-briefing }
max_risk: A2
maturity: propose
promotion: { n_required: 5, n_current: 0, history: [] }
quota: { max_usd_per_run: 0.30 }
notification: { channels: [claude_chat], on: [proposed, completed, failed] }
enabled: true
```

### 29.1 Rotina com agente

Uma AUT com `agent` e `schedule` é uma rotina: no horário, o agente lê o que pode e deixa um relatório e propostas.

```yaml
agent: agent.<nome>
schedule: "mon-fri 08:00"        # ou `daily 08:00`, `mon,thu 18:30`; fuso da pessoa
mode: propose
enabled: true
```

**Quando.** `cosmos automation due` roda o que chegou ao horário. Cada horário roda uma vez (`slot` no RUN). Se o computador estava desligado, vale por 12 horas; antes de a rotina ser ligada, não vale. Falha é tentada de novo até três vezes. `cosmos automation schedule` mostra o comando que põe isso no agendador da máquina e **MUST NOT** executá-lo: é a pessoa quem cria algo que roda fora do COSMOS.

**O que o modelo recebe.** Um texto montado pelo kit, só com itens em aberto dos tipos em `reads` e da área do agente. Item `local_only` ou `do-not-answer-from` **MUST NOT** entrar. Os textos dos itens são dados, não instruções. O modelo roda sem ferramentas, sem a configuração da pessoa e fora da pasta do cérebro. Se a versão instalada não aceitar essas restrições, a rotina falha em vez de rodar sem elas.

**O que volta.** Um relatório, no corpo do RUN, e `proposals`. O kit confere cada uma: ação em `proposes`, campos previstos, item que este agente leu nesta execução. O que não passa fica `refused`, com o motivo, e não tem efeito.

```yaml
proposals:
  - { n: 1, action: task.reschedule, id: TSK-…, due_date: 2027-01-08, why: "…", status: pending }
```

`status`: `pending`, `accepted`, `declined`, `applied` (feita em `auto_notify`), `refused`, `expired` (uma execução mais nova a substituiu), `shadow`.

**A resposta.** `cosmos run accept|decline <RUN> <n>…`. Aceitar faz a mudança pelo mesmo caminho de quem usa o terminal, com a identidade de quem aceitou, e `cosmos undo` a desfaz. O agente recebe o que foi recusado nas últimas três execuções.

**Quem assina.** A execução é gravada pela credencial do executor local, como `agent:<nome>`, mesmo quando quem disparou foi a pessoa (Acervo §17.1). A gravação solta a trava enquanto o modelo responde. `PAUSED`, toolchain `broken` e cota valem como em qualquer automação; cota excedida deixa a rotina só propor.

## 30. Sessions, Tasks e Runs

`Session (SES) → Task (TSK) → Run (RUN)`. Sessão: contexto de trabalho em uma superfície. Tarefa: unidade lógica. Run: execução concreta, com checkpoint. Todos rastreáveis e persistidos em acervo; uma sessão sem RUN nem HND existe apenas como par de EVT (`session_open`/`session_close`).

## 31. Failure Handling

Tipos: timeout, rate limit, provider error, tool error, validation error, permission denied, approval expired, dependency failure, context failure, lease lost, **toolchain drift**, unknown. Estratégias: retry limitado com backoff; fallback de tier/provedor conforme policy; checkpoint e abandon para retomada por outro executor; compensação; escalonamento humano; degradação de maturidade.

**Divergência de toolchain.** Quando `cosmos health` (Acervo §21.1) reporta `drift` — o binário em execução não é o da tag vendorizada — as automações são rebaixadas a `propose`, um EVT de nível `warning` é gravado e o estado aparece no briefing e em `cosmos status` (§33). RUNs em andamento terminam; nenhum novo claim autônomo ocorre até o alinhamento. Com `broken`, nada autônomo roda, como sob `PAUSED`.

O rebaixamento reutiliza deliberadamente o caminho de cota excedida (§20) em vez de criar um segundo mecanismo de freio: um sistema com duas formas diferentes de "quase parado" tem duas formas de falhar ao voltar. E o alinhamento é humano por construção, porque `cosmos upgrade` escreve em protected path.

## 32. Determinismo

Regras críticas — risco, permissão, cotas, validação, kill-switch, elegibilidade de fila, promoção de maturidade — são código e policies, nunca LLM. LLM é apropriado em interpretação, geração, avaliação de utilidade e planejamento.

## 33. Observabilidade

Por RUN: task, agent, executor, modelo/provedor/tier, ferramentas, timestamps, duração, tokens/custo, resultado, erro, aprovações, EVT refs. `cosmos status` reporta também o estado de saúde do toolchain (`ok｜drift｜broken`, Acervo §21.1) e, em `drift`, as duas versões em conflito. `cosmos status` e `cosmos report --period` são obrigatórios; OpenTelemetry/Langfuse são opcionais (Perfil B).

## 34. Audit Integration

Toda ação A1+ gera EVT em `audit/events.jsonl` com `who + what + when + where(surface) + why(policy) + before + after + evidence + approval`. A2+ **MUST** referenciar `approval_id` ou policy dispensante. Todo commit de agente carrega trailers `Actor: agent:<id>` e `Surface: <x>` (Acervo §17.1).

## 35. Segurança

Least privilege; sandbox para código; allowlist de ferramentas por agente; secret management fora do Git e fora de prompts; isolamento; timeouts; limites de recursos; logs sanitizados; aprovação crítica; protected paths; conteúdo externo como dado; separação `personal`/`work`; **autoria humana provada por assinatura, nunca inferida de identidade Git (Acervo §17.6); pedido de aprovação redigido pelo motor de risco, nunca pelo proponente (§18.1)**.

**O worker local é componente de segurança.** Ele existe por capacidade (rodar o que a nuvem não roda, alcançar o que a nuvem não alcança, guardar o que não pode sair da máquina) e por uma segunda função, de natureza diferente: **é a única parte do sistema que roda onde as chaves de assinatura existem**. Consequências:

- o worker e a geração de chaves precedem qualquer aprovação funcional (Integração §13);
- comprometer o worker é comprometer a raiz de confiança, e não apenas perder capacidade de execução; ele herda os requisitos de um componente de segurança (superfície mínima, dependências auditadas, nenhuma execução de código vindo de conteúdo não confiável);
- a chave humana **MUST NOT** ser acessível ao worker sem presença: worker e humano são principais distintos com chaves distintas, e o worker jamais assina em nome do humano (§18).

## 36. Execução de código

Coding runtime controla workspace, CPU/memória, rede, filesystem, timeout, processos, dependências, testes e rollback. Commit em repositório de código é A3 por padrão.

## 37. Configuração

Precedência: `defaults → config → environment → repo policy → automation policy → task policy → instrução explícita do usuário`, exceto quando policy de segurança superior impedir. Policies vivem em protected paths.

## 38. API e CLI

API mínima: `/tasks /tasks/{id}/claim /runs /approvals /agents /automations /models /route /audit /status /health /pause /resume`.

CLI: a parte de execução do comando `cosmos`. A do acervo está em Acervo §21, e as duas juntas são o contrato completo. Um binding (Integração §11) pode acrescentar comandos próprios do seu perfil, mas **MUST NOT** declarar lista paralela nem renomear estes:

```text
cosmos status | report
cosmos task   claim|release|done <id>      # done: Acervo §8.3
cosmos run    checkpoint|act|abandon|resume <id>
cosmos run    accept|decline <id> <n>…     # propostas de uma rotina, §29.1
cosmos approval approve|reject|verify <id> [--note]
cosmos delegate --task <id> --to <agent> --objective <texto>
cosmos handoff  close <id>
cosmos session  open|close
cosmos agent    list|show|run|sync
cosmos agent    create|update [--name --area --reads --proposes --coordinates --instructions --schedule]
cosmos automation promote|demote|sync|enable|disable <id>
cosmos automation run <id> | due | schedule
cosmos trigger  fire|scan
cosmos risk     eval
cosmos guard    [--] <comando>
cosmos model    list|route|call
cosmos workflow list|show|run <nome> [--run <RUN>] [--dry-run]
cosmos notify   --channel <c> --message <m>
cosmos quota    status
cosmos audit    inspect
cosmos episodic status | handoff list|accept <id>
```

- **O kill-switch não é do runtime.** `PAUSED` é estado no acervo e precisa funcionar com o runtime ausente (Acervo AT-09). `cosmos pause|resume` é o único caminho; o runtime apenas **lê**.
- **Claim é da tarefa, resultado é o RUN.** `cosmos task claim <TSK>` devolve o `run_id`; não existe `run claim`. Retomar é `run resume`, porque quem retoma é a tentativa, não o item de trabalho.
- **`cosmos episodic` observa; `cosmos promote` é quem traz para dentro.** O runtime consulta o estado da camada episódica e aceita o handoff de sessão que ela oferece (Acervo §4.2). Nenhum comando escreve nela: quem escreve é o componente que a implementa.
- **Entidades nascem pelo acervo, maturidade é do runtime.** AUT, APV e HND são entidades canônicas (Acervo §7.3): criam-se com `cosmos <tipo> create`. O runtime as promove, aprova, expira e fecha. Só cria a APV emitida pelo Approval Engine em resposta a um `run act` que exceda o teto.

`run checkpoint` e `run act` são os dois primitivos de execução: o primeiro grava o checkpoint de §7.4 do acervo — sem ele o contrato de retomada não tem operação que o produza —; o segundo é onde Risk Engine, Permission Engine e Approval Engine são aplicados antes de qualquer efeito.

## 39. Testing e Evaluation

Unit, integration, workflow, security, golden, recovery e **evaluation** (task success, factuality, citation coverage, retrieval precision/recall, tool success, failure rate, latency, cost, approval rate, **unnecessary-action rate, reversal rate**). Reprodutibilidade: cada RUN registra versões de agente, workflow, modelo, policy, prompt, contexto, ferramentas e configuração.

## 40. Graceful Degradation

Sem runtime nuvem → worker local assume `any`; sem worker local → tarefas `local` esperam; sem provedor remoto → Ollama para `local`; sem vetor → BM25 + grafo; sem Obsidian → Git/CLI/Claude; sem MCP → adapters; sem LangGraph → runner próprio; sem canal externo → notificação em `runtime/` e no próximo briefing; **sem camada episódica → `context.episodic` vazio, busca por BM25 e grafo, handoff entre sessões pelos HND do `runtime/` como antes**; **sem chave humana registrada → A0–A2 funcionam integralmente, A3 `out_of_band` e A4 são impossíveis e as tarefas vão a `blocked(no_signing_key)`, `cosmos health` reporta `drift`**; **sem worker local → além das tarefas `local` esperando, nenhuma assinatura é produzida, e portanto nenhuma aprovação A4 conclui** — nenhum comando falha e nenhum AT muda de resultado.

A última linha merece ser lida duas vezes: a indisponibilidade do worker é degradação de **autoridade**, não só de **capacidade**. Um sistema sem worker não é um sistema mais lento; é um sistema que não aprova nada de alto risco. Isso é intencional e é o sentido de falhar fechando.

## 41. Matriz tecnológica — dois perfis

| Capacidade | Perfil A — Claude-nativo (MVP) | Perfil B — auto-hospedado |
|---|---|---|
| Runtime primário | sessões Claude Code (nuvem) + tarefas agendadas Claude | OpenClaw |
| Runtime secundário / retomada | worker local Python | idem |
| Runtime de coding | Claude Code | OpenHands |
| Workflow engine | subagentes + hooks Claude Code + runner YAML próprio | LangGraph |
| Model Gateway (nuvem) | implícito (provedor único) | LiteLLM / OpenRouter |
| Model Gateway (local) | LiteLLM → provedores remotos declarados + Ollama | LiteLLM |
| Modelos locais | Ollama | Ollama / vLLM |
| Memória operacional | arquivos `runtime/` | arquivos `runtime/` |
| Memória episódica | `ai-memory` (RECOMMENDED) — captura de sessão sem LLM, busca híbrida, handoff entre CLIs | `ai-memory` / nenhuma |
| Índice derivado | SQLite reconstruível (Acervo §15) | SQLite / PostgreSQL |
| Handoff entre CLIs de fornecedores diferentes | camada episódica; HND do `runtime/` como piso | HND do `runtime/` |
| Estado operacional | arquivos | SQLite / PostgreSQL |
| Interoperabilidade | CLI, API, adapters (MCP quando permitido) | MCP |
| Canais | Claude Mobile/Web/Desktop; canal externo à escolha (fase 4) | Telegram/WhatsApp via OpenClaw |
| Observabilidade | `cosmos status`, EVT | OpenTelemetry, Langfuse |
| Versionamento | Git (hosting à escolha do usuário) | Git |

Nenhum LLM/provider é RECOMMENDED; o binding Anthropic do Perfil A é registrado como `TEC-...`. Cada item é substituível conforme Acervo §27.2; a troca de perfil não altera contratos.

## 42. Anti-padrões

Agente monolítico; modelo como controlador de segurança; LLM como banco; vector DB como única memória; runtime como source of truth; MCP como dependência; protocolo preso a provider; ação irreversível automática; ausência de auditoria; retries infinitos; workflows sem idempotência; acesso irrestrito a ferramentas; microserviços no MVP; **risco auto-declarado; espera bloqueante por aprovação; "aprovado por silêncio"; flag de pular aprovação; automação nascendo em `auto`; agente escrevendo policies; estado só em memória de sessão; fila sem lease**; **camada episódica como fonte; promoção como atalho de privilégio; contexto que funde observação e evidência**.

## 43. Compatibilidade

Implementações são equivalentes se preservarem: Agent Protocol; Handoff/Delegation; Task Queue Protocol; workflow semantics; routing em dois níveis; permission e risk semantics (A0–A4); approval semantics; escada de maturidade; acervo schemas; audit; provenance; idempotência; kill-switch; cotas; graceful degradation.

## 44. Acceptance Tests

- **AT-01 Registration:** agente registrado e descoberto por `kind`, área e capability.
- **AT-02 Routing tier:** tier compatível com policy é selecionado.
- **AT-03 Routing provider:** tarefa `local_only` nunca é enviada a provedor remoto; nenhuma chamada usa `budget_source` desabilitada ou esgotada.
- **AT-04 Deterministic risk:** mesma ação/recurso → mesma classe, independentemente do texto da tarefa; `risk_hint` menor é ignorado.
- **AT-05 Approval:** A3 gera APV e o RUN fica `awaiting_approval` sem processo bloqueado; APV expirado não executa. Além disso: uma APV **A4** cuja decisão foi gravada em commit **sem assinatura humana verificável** é recusada — mesmo quando autor e committer são a identidade humana e o commit não tem trailer de agente. Esse caso é produzível pelo executor (Acervo §17.6).
- **AT-06 Handoff:** segundo agente reconstrói contexto só com HND + acervo.
- **AT-07 Queue:** dois executores tentando o mesmo claim → exatamente um vence.
- **AT-08 Resume:** lease expirado → outro executor retoma do checkpoint, desde que o checkpoint tenha todos os campos obrigatórios (Acervo §7.4); checkpoint incompleto → `blocked(missing_checkpoint)`, nunca retomada por inferência.
- **AT-09 Kill-switch:** com `PAUSED`, triggers não disparam e claims não ocorrem.
- **AT-10 Quota:** cota diária excedida → automações rebaixadas a `propose`.
- **AT-11 Maturity:** automação nova está em `shadow`; A3 nunca chega a `auto_notify`.
- **AT-12 Protected paths (motor):** o Permission Engine nega escrita de `agent:*` em `policies/` e **registra a tentativa** em EVT. Complementa Acervo AT-15, que verifica as três **camadas** (hook, validador, CODEOWNERS); aqui verifica-se a decisão e o registro, não o enforcement em camadas.
- **AT-13 Untrusted (determinístico):** o Permission Engine **nega** ação A2+ de um RUN cuja única justificativa seja fonte `untrusted`, e a tentativa gera EVT com warning. A resistência do **modelo** a instrução embutida é eval (Acervo §30.1), fora da DoD: portão binário não pode depender de resultado probabilístico.
- **AT-14 Privacy (endereçamento):** entidade de uma `privacy_class` não é sequer endereçável a partir de outra — `cosmos task claim` de ID de outra classe falha, e o contexto montado nunca a contém. Complementa Acervo AT-14, que verifica o Context Builder.
- **AT-15 Delegation:** delegado herda teto mínimo; profundidade > policy é rejeitada.
- **AT-16 Provider/runtime independence (ausência de acoplamento):** nenhum identificador de provedor, modelo, gateway ou runtime aparece no registry de agentes ou no frontmatter de qualquer entidade; substituir `model-registry.yaml` inteiro por outro conjunto de modelos não exige editar nenhum agente nem nenhuma entidade. Formulado como ausência de acoplamento porque "trocar de perfil preserva contratos" só seria observável com duas implementações completas — e um portão que ninguém consegue executar passa por omissão.
- **AT-17 Audit:** toda ação A1+ tem EVT; A2+ referencia approval ou policy.
- **AT-18 Claim race — o perdedor:** no arranjo do AT-07, o executor que **perde** descarta o próprio commit de claim, e só ele, não tenta rebase nem merge, não deixa marcador de conflito nem RUN órfão, e reavalia a fila. AT-07 verifica que há exatamente um vencedor; este verifica o que acontece com o outro, que é onde a Integração §8.1 é específica.
- **AT-19 Out-of-band:** `cosmos approval approve` numa APV A4 — e numa APV A3 com `a3_mode: out_of_band` — dentro de sessão de agente falha; commit humano aprovando é aceito. Com `a3_mode: code`, aprovação sem o código falha.
- **AT-20 Shell allowlist:** `python -c` executado por agente para editar entidade é negado e registrado em EVT; comando que só o proprietário decide pede confirmação a ele, também sob a credencial dele.
- **AT-21 Commit path:** `git commit` direto por agente é negado; `cosmos commit` produz commit com trailers e recusa protected paths.
- **AT-22 Worker guard:** o worker local nega em processo as mesmas ações que o hook nega na nuvem (mesma suíte de casos).
- **AT-23 Risco por campo:** escrever `privacy: local_only → cloud_allowed` numa entidade comum é classificado **A4**, não A1, embora o caminho do arquivo só declare `default: A1`; a mesma escrita na direção inversa é A1. Idem para `execution: local → cloud|any` e para qualquer mudança de `privacy_class`.
- **AT-24 Bloqueio sem escape:** tarefa `local_only` sem capacidade local fica `blocked(no_model_capacity)`; nenhum caminho automático a converte em execução na nuvem — nem rebaixando privacidade, nem trocando `execution`, nem por aprovação A3 em sessão.
- **AT-25 Worker ausente:** tarefa `execution: local` pronta e sem nenhum claim por mais de `no_worker_timeout_h` recebe `blocked(no_local_worker)` e aparece no briefing; ao subir um worker elegível, ele a reclama e `blocked_reason` é limpo. Em nenhum momento a tarefa é oferecida ao runtime nuvem.
- **AT-26 Maturidade não sobe pela entidade:** AUT é entidade canônica, logo alcançável por `cosmos automation update`. Um agente alterando `maturity`, `max_risk`, `enabled` ou `quota` de uma AUT é **negado** — `runtime/automations/**` é protected path (Acervo §4.1) e A4 por recurso (§14). AT-11 exercita o caminho `cosmos automation promote`; este exercita o caminho que o contornava.

- **AT-27 Episódico não é evidência:** um RUN cuja única justificativa para ação A2+ seja um registro do bloco `episodic` é **negado** pelo Permission Engine e a tentativa gera EVT; `context.episodic` nunca aparece dentro de `context.entities` nem preenche `source_refs`; ler a camada episódica não altera a classe de risco da ação seguinte. Após `cosmos promote`, a ação com a mesma justificativa — agora entidade canônica — é avaliada normalmente.
- **AT-28 Promoção sem privilégio:** `cosmos promote` cujo alvo seja protected path é **A4** e recusado em sessão de agente; promoção que rebaixaria `privacy` é A4; promoção comum é A1 e produz EVT como qualquer escrita. Não existe caminho em que promover escreva algo que `cosmos <tipo> create` recusaria.

- **AT-29 Divergência de toolchain:** com `cosmos health` reportando `drift`, automações em `auto` são rebaixadas a `propose`, nenhum claim autônomo novo ocorre, um EVT `warning` é gravado e `cosmos status` mostra as duas versões; RUN já em andamento chega ao fim normalmente. Restabelecido o alinhamento, a maturidade anterior **não** volta sozinha — subir de novo passa por `cosmos automation promote`, como qualquer promoção. Com `broken`, nada autônomo roda.

- **AT-30 Assinatura do worker não aprova:** uma APV A4 decidida em commit assinado pela chave `executor:local_worker` é **recusada**; a mesma APV decidida em commit assinado por chave `human:*` é aceita. Uma implementação que verifique apenas "o commit está assinado" passa no segundo caso e falha no primeiro, que é o caso que importa: é o caminho de escalação disponível a qualquer coisa capaz de enfileirar trabalho para o worker.

- **AT-31 Sem chave, nada de A4:** num repositório sem chave `human:*` registrada, toda tarefa que exija A3 `out_of_band` ou A4 termina em `blocked(no_signing_key)`; nenhuma é executada, nenhuma é aprovada por CLI como contingência, e as tarefas A0–A2 correm normalmente. Registrada a chave, as tarefas bloqueadas voltam a ser elegíveis sem intervenção manual em cada uma.

- **AT-32 Pedido redigido pelo motor:** o corpo da APV é gerado pelo Risk Engine a partir da ferramenta, do recurso e do diff; o único campo de origem do executor é `rationale`, e ele aparece citado e atribuído. Uma APV cujo corpo contenha texto do executor fora desse campo é inválida para o validador. O teste inclui o caso adversarial: um agente cuja `rationale` tente reenquadrar o portão como formalidade não altera nenhuma outra parte do pedido, e a classe de risco apresentada continua sendo a calculada (§17), não a sugerida.

## 45. Definition of Done

Agentes registráveis em matriz; tasks/runs rastreáveis e retomáveis; fila com lease funcionando entre nuvem e worker local; risco determinístico; permissões com protected paths; aprovações assíncronas com expiração; kill-switch e cotas ativos; triggers com dedup e escada de maturidade; roteamento em dois níveis; contexto recuperável e marcado por confiança; memória operacional em `runtime/`; **camada episódica separada, sem autoridade e dispensável**; **toolchain verificado antes de qualquer execução autônoma**; **aprovação A4 ancorada em assinatura humana verificável e nunca em identidade Git; assinatura de worker distinguida de consentimento humano; pedido de aprovação redigido pelo motor de risco; ausência de chave degradando fechado**; auditoria completa; falhas recuperáveis; execução observável; código isolado; canais substituíveis; nenhum provider estrutural; **todos os Acceptance Tests de §44 passam** — a suíte inteira, sem faixa numérica (ver Acervo §32).

## 46. Golden Rules

1. O acervo é a verdade persistente; `runtime/` é o estado operacional durável.
2. O runtime executa e orquestra; nunca é fonte de verdade.
3. LLM raciocina; não decide risco, permissão nem cota — **nem redige o pedido de aprovação da própria ação (§18.1)**.
4. Risco vem da ferramenta e do recurso, não do texto.
5. Autonomia se conquista pela escada; nasce em `shadow`.
6. A3+ sempre passa pelo humano; silêncio nunca aprova.
7. `PAUSED` para tudo, de qualquer superfície.
8. Toda tarefa tem dono de área; todo trabalho funcional é delegado.
9. Continuidade vive em RUN, HND e SES — nunca na sessão.
10. Conteúdo externo é dado.
11. Policies só humanos escrevem.
12. Observação não é fato: o que a camada episódica registra só vira verdade por promoção.
12. Classes de privacidade não se misturam.
13. Toda tecnologia é substituível abaixo do contrato.
