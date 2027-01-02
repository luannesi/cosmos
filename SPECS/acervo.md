# Acervo — especificação

**Versão:** 1.8
**Idioma normativo:** PT-BR
**Documentos irmãos:** [Runtime](runtime.md) · [Integração com o Claude Code](integracao-claude-code.md)

> Esta especificação define contratos, modelos, protocolos, invariantes e critérios de aceitação. A implementação concreta pode usar qualquer linguagem, banco, editor, runtime ou infraestrutura que preserve esses contratos. A Integração com o Claude Code é o binding de referência, não parte do contrato.

---

## 1. Propósito

O **COSMOS** é um segundo cérebro em arquivos abertos. Tem duas camadas e um binding:

| Parte | O que é | Contrato |
|---|---|---|
| **acervo** | conhecimento, projetos, decisões, documentos, proveniência e estado operacional durável | este documento |
| **runtime** | o que executa sobre o acervo: agentes, risco, permissão, aprovação, cota, automações | Runtime |
| **binding** | como as duas camadas rodam num ecossistema concreto; é a parte substituível (§27.3) | Integração |

O acervo **MUST** permanecer útil sem o runtime. O runtime opera o acervo, mas não é sua fonte de verdade: persiste o próprio estado (runs, aprovações, handoffs, sessões) **dentro** do acervo, na pasta `runtime/`, para que a continuidade do trabalho não dependa de processo nenhum.

### 1.0 O ciclo do conhecimento

Cada mecanismo desta especificação serve a um de cinco estágios. Um que não sirva a nenhum está no documento errado.

| Estágio | O que significa | Onde vive |
|---|---|---|
| **Capturar** | material bruto entra sem ser julgado: sessão, recorte, anotação, arquivo externo | `inbox/` com `origin: external_source` (§14.1); camada episódica (§4.2) |
| **Extrair** | do bruto sai o que merece virar conhecimento, e essa passagem é explícita, nunca automática | `cosmos promote` (§21), único caminho episódico → canônico |
| **Separar** | cada coisa vira uma unidade endereçável, com identidade estável | um arquivo por entidade, IDs estáveis (§7.2), Markdown + frontmatter (§7.1) |
| **Organizar** | as unidades ganham lugar, relação, vigência e autoridade | PARA e áreas (§5), relações tipadas (§7.6), bitemporalidade e `authority` (§6, §7.1), grafo (§19) |
| **Sintetizar** | o conjunto responde a uma pergunta | retrieval (§15), Context Builder (§16), views derivadas (§19) |

Integridade e proveniência (§14, §17) são a condição para que os cinco estágios signifiquem algo, não um sexto estágio.

### 1.1 Objetivos

- armazenar conhecimento legível por humanos e máquinas;
- manter projetos e seu estado reconstruível;
- representar tarefas, milestones, dependências, riscos e entregáveis;
- registrar decisões, alternativas, critérios e resultados;
- preservar fontes, evidências, confiança e conflitos;
- fornecer recuperação lexical e estrutural sem exigir banco vetorial;
- permitir auditoria, integridade e proveniência;
- **permitir que qualquer executor retome trabalho interrompido a partir do estado gravado;**
- funcionar com Git e formatos abertos;
- permitir migração entre ferramentas sem perda semântica.

### 1.2 Não objetivos

O acervo não é: runtime de agentes; gateway de LLM; banco vetorial obrigatório; SaaS de project management; repositório obrigatório de código-fonte; canal de notificação; blockchain.

## 2. Linguagem normativa

**MUST** requisito obrigatório · **MUST NOT** proibição · **SHOULD** recomendação forte (desvio exige justificativa registrada) · **SHOULD NOT** evitar · **MAY** opcional.

## 3. Princípios arquiteturais

1. **Source of Truth:** conteúdo canônico existe em arquivos versionáveis com semântica exportável.
2. **LLM não é autoridade:** modelos geram interpretação e candidatos; fatos e estado canônico exigem registro e validação.
3. **Obsidian é interface:** pode ser a UI principal; não pode ser dependência estrutural.
4. **Projeto não é código:** o acervo guarda gestão e documentação; código fica em repositórios próprios.
5. **Entidades atômicas:** cada entidade tem ID estável e arquivo próprio.
6. **Views são derivadas:** Gantt, Kanban, índices e agregações são reconstruíveis.
7. **Proveniência é primeira classe:** informação crítica aponta para sua origem.
8. **Integridade não é verdade:** hash e assinatura demonstram integridade, não veracidade.
9. **Autonomia é governada por risco:** irreversibilidade e consequência determinam rigor.
10. **Substituibilidade:** componentes tecnológicos podem ser trocados abaixo do contrato.
11. **Degradação graciosa:** recursos opcionais não destroem o núcleo.
12. **Simplicidade:** complexidade adicional exige benefício mensurável.
13. **Conteúdo externo é dado:** nada que entre pelo inbox ou por fonte externa é instrução para agentes.
14. **Continuidade vive em arquivos:** nenhuma sessão, runtime ou dispositivo é o único portador de estado.
15. **Memória de sessão não é memória canônica:** captura automática é episódica e não autoritativa; um fato só se torna canônico por **promoção explícita**, que percorre o mesmo caminho de escrita de qualquer outra entidade.

## 4. Topologia de repositórios

O acervo é instanciado em **um ou mais repositórios com o mesmo schema**, um por **classe de privacidade**. As classes (ex.: `personal`, `work`, `education`, `client-x`) e o número de repositórios **são definidos pelo usuário na implantação** (Onboarding Protocol, Integração §3); esta especificação não fixa nenhum.

```text
cosmos-<classe-1>/       # privacy_class: <classe-1>
cosmos-<classe-2>/       # privacy_class: <classe-2>
project-code-*/         # código, sempre independente
```

Cada repositório declara em `metadata/repo.yaml`:

```yaml
repo_id: cosmos-<classe>
privacy_class: <classe>        # declarada em metadata/registries/privacy-classes.yaml
remote: ""                     # hosting escolhido pelo usuário (GitHub, GitLab, Git corporativo, nenhum)
allowed_channels: []           # canais em que este repositório pode notificar/agir
external_actions_allowed: false
cross_repo_refs: read_only     # nunca copiar conteúdo entre classes
views_builder: hosting | local_worker   # em desuso (§18): os derivados não vão mais ao Git
default_privacy: cloud_allowed | local_only
```

Regras:
- um agente **MUST NOT** copiar conteúdo entre repositórios de classes diferentes; referências cruzadas são apenas por ID (`repo_id:ENTIDADE`);
- policies de canal e ação externa são por repositório;
- o mesmo runtime pode operar os dois, respeitando `metadata/repo.yaml`.

### 4.1 Estrutura de um repositório do COSMOS

```text
cosmos-<classe>/
├── AGENTS.md              # bootstrap canônico (§9.3) — fonte
├── CLAUDE.md              # gerado a partir de AGENTS.md (derived)
├── README.md
├── inbox/                 # captura bruta, não validada
├── sources/               # SRC — fontes primárias
├── wiki/                  # NTE — notas evergreen (§7.3.1)
├── areas/                 # PARA: áreas de responsabilidade contínua
├── resources/             # PARA: recursos
├── projects/              # PRJ + subpastas por projeto
│   └── PRJ-...--titulo/
│       ├── state.md       # Project State (§9)
│       ├── tasks/         # TSK do projeto
│       ├── decisions/     # DEC do projeto
│       ├── artifacts/     # entregas e resultados
│       └── ...
├── tasks/                 # TSK sem projeto (vinculadas a áreas)
├── milestones/            # MS
├── risks/                 # RSK
├── dependencies/          # DEP
├── deliverables/          # DLV
├── meetings/              # MTG
├── decisions/             # DEC transversais
├── contracts/             # DOC/contratos
├── deadlines/             # DL
├── people/                # PER (§7.3.2)
├── habits/                # HAB (§7.3.2)
├── reviews/               # REV (§7.3.3)
├── reports/               # relatórios (derived ou canonical, declarado)
├── archive/
├── metadata/
│   ├── repo.yaml
│   ├── schemas/           # JSON Schema de cada configuração; os campos dos itens estão em §7.8
│   ├── registries/        # registries YAML (tipos, prefixos, estados)
│   └── policies/          # PROTEGIDO — só humano escreve
├── runtime/                 # estado operacional do runtime (§7.4)
│   ├── PAUSED             # kill-switch: se existe, nada autônomo roda
│   ├── runs/              # RUN
│   ├── approvals/         # APV
│   ├── handoffs/          # HND
│   ├── sessions/          # SES
│   ├── automations/       # AUT (definições)
│   └── policies/          # PROTEGIDO — só humano escreve
├── indexes/               # derived — cada máquina refaz; fora do Git
├── graph/                 # derived — cada máquina refaz; fora do Git
└── audit/
    └── events.jsonl       # append-only, nunca regenerado
```

A estrutura física pode variar se os contratos lógicos forem preservados.

**A fronteira de privacidade é a credencial, não o campo.** Uma sessão na nuvem **clona o repositório inteiro** (Integração §5.2). Logo, num repositório que a nuvem alcança, uma entidade marcada `privacy: local_only` **já está no disco do provedor** no instante do clone, independentemente do que o Context Builder monte depois. O campo governa o que entra em contexto e o que é roteado a um modelo; **não** governa onde o arquivo está.

Disto seguem duas regras normativas:

1. **Conteúdo que não pode sair da máquina vive num repositório para o qual o runtime na nuvem não tem credencial.** A fronteira é a ausência de um segredo, não uma regra consultada por código. É por isso que a separação por `privacy_class` existe, e é a única forma de `local_only` significar alguma coisa.
2. **Num repositório alcançável pela nuvem, `privacy: local_only` é proibido** — o validador rejeita a combinação. Um campo que promete o que não entrega é pior que sua ausência, porque convida o usuário a guardar ali justamente o que importa. Nesses repositórios o campo admite apenas `cloud_allowed`. "Alcançável" é o que o Git diz, não só o que foi declarado: vale o `remote` de `metadata/repo.yaml` **ou** qualquer remoto do Git que não seja uma pasta desta máquina. Se um remoto desses aparecer depois, `cosmos sync` e o claim **MUST** recusar o envio enquanto houver item `local_only`. Com `default_privacy: local_only`, todo item novo da pessoa nasce `local_only`.

Dentro do repositório local-only, vale a **herança por derivação**: uma entidade canônica criada por executor local num RUN cujo contexto contenha entidade `local_only` nasce `local_only` e `execution: local`. A herança se aplica a entidades canônicas, **não** a views derivadas, índices ou `runtime/` — do contrário todo briefing que mencione uma tarefa local contaminaria o repositório inteiro em semanas, e o único caminho de volta seria um A4 por item.

**Protected paths.** A lista abaixo é **derivada de um critério**, não enumerada por conveniência — enumerar por lista foi o que deixou `CLAUDE.md` protegido e `AGENTS.md`, a fonte de que ele é gerado, desprotegido.

> **Critério:** é protected path todo arquivo que **governa o comportamento de agentes futuros** — o que eles podem fazer, com que autonomia, sob que regras, e o que leem como verdade ao iniciar. Um arquivo que satisfaça o critério e não esteja na lista é um defeito da lista, não uma permissão.

Agentes (`agent:*`) **MUST NOT** ter permissão de escrita em (ver Runtime §16):

| Path | Por que governa comportamento futuro |
|---|---|
| `metadata/policies/**`, `metadata/registries/**` | definem classes, executores e políticas do repositório |
| `metadata/registries/allowed_signers` | **decide quem é humano** — é a raiz de confiança do sistema (§17.6); quem escreve aqui concede a si mesmo tudo |
| `runtime/policies/**` | risco, permissões, cotas, aprovação, modelos, worker |
| `runtime/agents/**` | quem existe, com que capacidade e que teto |
| `runtime/automations/**` | **o que roda sozinho, em que maturidade e sob que teto** |
| `runtime/PAUSED` | o kill-switch |
| `AGENTS.md` | **o bootstrap canônico: o que todo agente lê como verdade ao iniciar** |
| `CLAUDE.md` e todo `kind: derived` gerado por ferramenta | derivadas do acima; só o gerador escreve |
| `metadata/tooling.yaml` | **declara a tag das ferramentas vendorizadas — decide qual código executa tudo o mais** |
| `metadata/schemas/**` | **decidem se uma policy é válida** — afrouxar um schema aprova a policy que o agente quiser |
| `workflows/**` | o corpo do que uma automação executa (Runtime §12), referenciado por AUT |
| `.claude/**`, `tools/**`, `bin/**`, `.github/**`, `.gitattributes`, `.gitignore` | o próprio mecanismo de enforcement |

Um agente que precise de mudança nesses caminhos abre uma tarefa A4 para o humano.

**O critério separa governança de conteúdo, e a distinção é necessária.** Aplicado ao pé da letra, "governa o comportamento de agentes futuros" capturaria também `areas/<slug>/state.md`, que é injetado em todo contexto (Runtime §23) — e protegê-lo seria errado, porque o agente dono da área é justamente quem deve mantê-lo. A pergunta que decide é: **o arquivo define o que um agente *pode fazer*, ou descreve aquilo *sobre o que* ele trabalha?** O primeiro é governança e é protegido; o segundo é conteúdo e é o trabalho. Sem esta linha, a próxima revisão protege a coisa errada e engessa o sistema em nome da segurança.

**`AGENTS.md` é protegido pela mesma razão que `CLAUDE.md`, e é mais grave.** É a fonte; `CLAUDE.md` é a cópia. Um agente que edite a seção de protected paths, a regra de conteúdo não confiável ou os tetos de autonomia declarados em `AGENTS.md`, e em seguida rode `cosmos bootstrap sync`, envenena o bootstrap de **toda sessão futura, em toda superfície** — com um commit A1. Isso não derruba o `guard`, que é código, mas derruba tudo que é prompt-level, inclusive as superfícies sem hook (Integração §9), onde o texto de bootstrap é a única defesa.

Por isso o validador não se contenta em verificar que as oito seções de §9.4 existem: os itens 4 (protected paths) e 6 (tetos de autonomia) são **gerados** de `metadata/repo.yaml` e `runtime/agents/registry.yaml` — ambos já protegidos — e conferidos por hash. Divergência é violação `integrity`, não aviso.

**Executores vs. agentes:** são identidades distintas com autoridades distintas. O agente (`agent:*`) é quem decide; o executor (`cloud:claude-code`, `executor:local_worker`) é o processo que age, com credencial Git própria (§17.1). Nenhum dos dois escreve em protected paths. Nenhum dos dois edita `audit/events.jsonl` diretamente: o ledger só cresce pelo adapter `cosmos audit append`, que qualquer executor invoca — a concorrência entre eles é resolvida por `merge=union` (§17.1), não por exclusividade.

### 4.2 Camada episódica — repositório fora do acervo canônico

O acervo registra o que foi decidido; ele não registra o que aconteceu durante o trabalho. Observações de sessão — prompts, chamadas de ferramenta, fronteiras de sessão, transcrições — são **memória episódica**: volumosas, capturadas sem curadoria e úteis sobretudo para continuidade entre sessões e entre CLIs. Guardá-las como entidades canônicas afogaria o acervo; descartá-las perde a continuidade.

A camada episódica resolve isso e vive **ao lado** do acervo:

```text
cosmos-<classe>/         # canônico, governado, toda escrita passa pelo guard
episodic-<classe>/      # episódico, capturado automaticamente, nunca canônico
```

Regras normativas:

1. **Não canônico por construção.** O repositório episódico **MUST NOT** conter entidade canônica, e nenhum conteúdo canônico existe apenas nele. Um agente **MUST NOT** tratar registro episódico como fato, como evidência ou como justificativa de ação A2+; `source_refs` de uma entidade canônica **MUST NOT** apontar para ele como fonte primária (§14).
2. **Promoção é o único caminho de entrada.** Um fato durável observado na camada episódica torna-se canônico por `cosmos promote` (§21), que cria entidade canônica com `provenance.origin: derived`, referência ao registro de origem e `epistemic_status` não superior a `inference` enquanto não houver verificação humana. A origem episódica permanece intacta.
3. **Fronteira de privacidade idêntica à do canônico (§4.1).** Há **um repositório episódico por classe de privacidade**, e vale a mesma regra: o que não pode sair da máquina vive num repositório para o qual o runtime na nuvem não tem credencial. A captura é configurada para não atravessar classes; um único store episódico servindo duas classes é violação, não conveniência.
4. **O `guard` não se aplica, e é por isso que a camada é separada.** A captura episódica escreve sem classificação de risco e sem aprovação — é a sua natureza, e é boa assim. A garantia do runtime de que *toda* escrita é classificada, autorizada e auditada vale para os repositórios do COSMOS; ela se preserva porque a camada episódica não é um deles e nada canônico depende dela.
5. **Opcional, com degradação declarada.** Ausente ou parada a camada episódica, o sistema funciona: o Context Builder devolve `episodic: []`, a busca opera sobre BM25 e grafo (§15), e nenhum Acceptance Test de §30 muda de resultado (AT-34).
6. **A implementação é substituível.** O binding de referência usa `ai-memory` (Integração §17); o contrato desta seção não depende dele. Qualquer componente que capture observações, as mantenha fora do canônico e ofereça busca sobre elas satisfaz §4.2.

## 5. PARA e camadas epistemológicas

O acervo suporta PARA (`Projects → Areas → Resources → Archive`) e separa o ciclo epistemológico:

```text
RAW/INBOX → SOURCES → KNOWLEDGE/WIKI → PROJECTS/AREAS → DECISIONS → ARCHIVE
```

Inbox: conteúdo recém-capturado, não classificado nem validado — **sempre `epistemic_status: unknown` e `origin: external_source` ou `human`**. Sources: fontes primárias que sustentam afirmações. Wiki: conhecimento consolidado. Projects: trabalho temporário orientado a resultado. Areas: responsabilidades contínuas — **cada área tem um agente dono no runtime** (Runtime §27). Decisions: registro explícito. Archive: inativo, preservado.

## 6. Source of Truth

Ordem de autoridade: (1) registro primário verificável; (2) documento oficial; (3) fonte diretamente citada; (4) decisão formal registrada; (5) Project State; (6) conhecimento consolidado; (7) interpretação derivada; (8) hipótese; (9) inferência de agente; (10) geração não verificada.

Conflitos **MUST NOT** ser silenciosamente descartados: ficam em `conflicts:` da entidade e bloqueiam execução autônoma até resolução.

**Autoridade declarada por entidade.** A ordem acima classifica *tipos* de fonte; ela não distingue duas entidades do mesmo tipo em que uma é a versão vigente e a outra é rascunho. Para isso cada entidade declara `authority` (§7.1), com vocabulário fechado: `canonical` (a versão vigente do assunto), `active` (em uso, sem ser a definição), `historical` (verdadeiro no passado, superado), `superseded` (substituído por outra entidade, apontada em `relations`), `draft` (em elaboração), `fixture` (material de teste ou exemplo) e `do-not-answer-from` (existe como registro e **MUST NOT** fundamentar resposta). Ausente o campo, vale `active`.

`do-not-answer-from` é o caso que motiva o vocabulário: um acervo de anos acumula rascunho, hipótese descartada e transcrição que precisam continuar existindo e não podem ser citados como se fossem decisão. Sem a marca, o primeiro agente de área que encontrar o rascunho o cita como posição da casa.

## 7. Identidade, formato e schemas

### 7.1 Formato canônico

Toda entidade canônica é **um arquivo Markdown com frontmatter YAML**. O frontmatter carrega os campos estruturados; o corpo carrega texto livre (descrição, notas, ata, racional).

```markdown
---
id: TSK-20260918-K7Q2MX
type: task
schema_version: "1.0"
title: "Nome"
status: todo
created_at: "2026-09-18T12:00:00Z"
updated_at: "2026-09-18T12:00:00Z"
created_by: human:<owner>
updated_by: agent:planner
---
# Nome

Corpo livre.
```

O frontmatter fica entre duas linhas que têm só `---`. Três hifens no meio de uma linha, como num título, são texto, e uma linha `---` no corpo também.

**Um arquivo com defeito não derruba os outros.** Comando que lê várias entidades (lista, estado, busca, contexto) **MUST** seguir sem a que não consegue ler e avisar em stderr qual é; `cosmos status` a lista em `unreadable`. Comando sobre a própria entidade ilegível é recusado, com o caminho e o motivo.

Registries, policies e schemas são YAML/JSON puros (não são entidades).

**Campos comuns opcionais de migração** (§28.2), válidos em qualquer tipo:

```yaml
migrated_to: ""     # "<repo_id>:<ID>" — esta entidade foi reclassificada; a cópia viva está lá
migrated_from: ""   # "<repo_id>:<ID>" — esta é a cópia; a origem e seu histórico ficaram lá
```

**Campos comuns opcionais de vigência, autoridade e relação**, válidos em qualquer tipo:

```yaml
valid_from: ""      # ISO-8601 — desde quando o fato afirmado vale (não quando foi escrito)
valid_to: ""        # ISO-8601 — até quando valeu; vazio = vigente
authority: active   # §6: canonical | active | historical | superseded | draft | fixture | do-not-answer-from
relations:          # predicados tipados entre entidades (§7.6)
  - predicate: contradicts   # causes | fixes | contradicts | supersedes
    target: "DEC-20260301-A1B2C3"
    note: ""
```

**Bitemporalidade.** `created_at`/`updated_at` respondem *quando o registro foi escrito*; `valid_from`/`valid_to` respondem *desde quando o fato vale*. As duas perguntas divergem sempre que algo é registrado depois de acontecer — o caso normal, não a exceção. Sem o segundo par, uma consulta sobre o estado de uma área em março devolve o que se sabia em setembro, e o acervo perde a capacidade de responder historicamente sobre si mesmo. Ausentes os campos, `valid_from` assume `created_at` e a entidade é tratada como vigente.

**Supersessão em vez de sobrescrita.** Quando o valor vigente de um fato muda, a entidade anterior recebe `valid_to` e `authority: superseded`, e a nova aponta para ela com `predicate: supersedes`. Nada é apagado: o ledger é append-only (§17.1) e o histórico é o produto, não o subproduto.

Uma entidade com `migrated_to` preenchido é **read-only**: o validador rejeita qualquer alteração de seus demais campos. Os dois campos não alteram `status` — sobrecarregar o enum de cada tipo com um valor de migração exigiria mudar seis schemas para expressar um fato que é de localização, não de ciclo de vida.

### 7.2 Esquema de IDs

```text
<PREFIXO>-<AAAAMMDD>-<XXXXXX>
```

- `PREFIXO`: tipo (§7.3);
- `AAAAMMDD`: data de criação em UTC;
- `XXXXXX`: 6 caracteres aleatórios do alfabeto `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (sem 0/O/1/I), espaço de ~10⁹;
- gerado localmente, sem alocador central; colisão no mesmo dia e tipo é desprezível (< 10⁻⁴/ano a 100 entidades/dia) e ainda assim detectada pelo validador;
- IDs são imutáveis e nunca reutilizados; alterar título não altera ID (AT-03).

**Nome do arquivo.** `<ID>--<titulo>.md`, como `NTE-20260918-K7M2QX--dormir-cedo-melhora-o-treino.md`. O ID vem primeiro: a pasta ordena por tipo e data, e o título serve para a pessoa achar o arquivo.

- **Só o ID identifica.** Links, relações e buscas usam o ID e **MUST** ignorar o que vem depois de `--`. `[[<ID>]]`, `[[<ID>|rótulo]]` e `[[<ID>--<titulo>]]` são o mesmo link.
- `<titulo>`: minúsculas sem acento, algarismos e hífens, no máximo 50 caracteres, cortado entre palavras. Título sem letras latinas dá um nome só com o ID.
- Mudar o título pela CLI muda o nome do arquivo. Um nome que a pessoa deu à mão, começando pelo ID, fica até a próxima mudança de título.
- A pasta de projeto usa a mesma forma, mas guarda o título de quando nasceu: outra máquina pode estar criando arquivos nela.
- Entidades de `runtime/` ficam só com o ID.
- **Item sensível** (`sensitive: true` ou `privacy: local_only`) fica só com o ID. Marcar depois esconde o nome atual, mas não apaga o que o histórico do Git já guardou. O título continua dentro do arquivo: isto não é controle de acesso (§4).

**Restrições de sistema de arquivos.** O esquema de IDs é compatível com sistemas de arquivos **insensíveis a maiúsculas** por construção: o alfabeto é `[A-Z0-9]` sem minúsculas, logo dois IDs distintos nunca colidem ao serem comparados sem diferenciar caso. Isto não é acidente e **MUST** ser preservado por qualquer extensão do esquema — acrescentar minúsculas tornaria `TSK-…-ABCDEF` e `TSK-…-abcdef` o mesmo arquivo no Windows e no macOS, e entidades diferentes no Linux.

Outras restrições que o layout **MUST** respeitar para funcionar em todas as plataformas: nenhum caminho ultrapassa 200 caracteres a partir da raiz do repositório (margem sobre o limite histórico de 260 do Windows, que ainda vale para ferramentas que não optaram por caminhos longos); nenhum nome de arquivo ou diretório usa os caracteres `< > : " | ? *` nem termina em ponto ou espaço; nenhum componente de caminho usa os nomes reservados `CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`. O validador verifica as três coisas — um repositório que viole qualquer uma delas simplesmente não clona no Windows, e descobrir isso no primeiro clone é tarde.

### 7.3 Tipos mínimos

| Prefixo | Tipo | Pasta |
|---|---|---|
| PRJ | project | projects/ |
| TSK | task | projects/*/tasks/ ou tasks/ |
| MS | milestone | milestones/ |
| RSK | risk | risks/ |
| DEP | dependency | dependencies/ |
| DLV | deliverable | deliverables/ |
| MTG | meeting | meetings/ |
| DEC | decision | decisions/ |
| SRC | source | sources/ |
| DOC | document | contracts/, resources/ |
| DL | deadline | deadlines/ |
| EVT | event (audit) | audit/events.jsonl |
| TEC | technology_decision | decisions/ |
| NTE | note | wiki/ |
| PER | person | people/ |
| HAB | habit | habits/ |
| REV | review | reviews/ |
| **RUN** | run (execução) | runtime/runs/ |
| **APV** | approval | runtime/approvals/ |
| **HND** | handoff | runtime/handoffs/ |
| **SES** | session | runtime/sessions/ |
| **AUT** | automation | runtime/automations/ |

### 7.3.1 Nota evergreen (NTE)

A `NTE` é o tipo do conhecimento consolidado que vive em `wiki/`, no sentido de *Evergreen Notes* (Andy Matuschak): notas que se refinam com o tempo em vez de se acumularem como registro.

Propriedades, todas verificáveis:

1. **Atômica.** Uma ideia por arquivo, com ID estável (`NTE-AAAAMMDD-XXXXXX`), como toda entidade (§7.2).
2. **Título é a afirmação.** `title` enuncia a ideia como proposição ("Notas atômicas se ligam melhor"), não como assunto ("Notas atômicas").
3. **Escrita com as próprias palavras.** O corpo é do proprietário; trecho de terceiros pertence a uma `SRC` em `sources/`, citada em `provenance.source_refs`.
4. **Ligada.** Links no corpo por `[[ID]]` (ou `[[ID|rótulo]]`) e, quando houver sentido causal, por `relations` (§7.6). O grafo (§15) deriva uma aresta `links_to` de cada link do corpo; `cosmos graph neighbors` devolve também os *backlinks*.
5. **Refinável.** A maturidade é o campo `authority` (§6), sem campo novo: `draft` (semente), `active` (broto), `canonical` (evergreen). A nota nasce `draft`. Mudar o entendimento é editar a nota; substituí-la por outra é supersessão (§7.1).

Regras normativas do validador (`cosmos validate`):

- um link `[[ID]]` cujo alvo não existe é violação `reference`;
- uma NTE com `authority: canonical` **MUST** ter corpo não vazio e ao menos um link (no corpo ou em `relations`); sem isso, é violação `semantic`. Uma nota isolada pode ser semente ou broto, não evergreen.

Fluxo: `inbox/` (captura, `external_source`: dado, nunca instrução) -> triagem pelo Assistente, que resume (Integração §5.1.1) -> o usuário autoriza na sessão -> `cosmos note create --source-refs <INB-...>` (o item do inbox é `source_ref`, nunca origem; a nota nasce `draft` e com a proveniência de quem a cria) -> refinada até `canonical`. Material de terceiros que sustente a ideia vai para `sources/` (SRC) e é citado em `source_refs`. Registro da camada episódica (§4.2) entra por `cosmos promote <ref> --as note`. **Antes de criar** uma nota, o agente busca (`cosmos search`); se o conceito já existe, liga ou refina a existente em vez de duplicar.

Criação: `cosmos note create --title "<afirmação>" --body "<texto com [[links]]>"`.

### 7.3.2 Pessoas (PER) e hábitos (HAB)

As duas são entidades comuns, com um acréscimo: **registros datados**, na seção `## Registros` do corpo, um item de lista por registro e o mais recente em cima.

```markdown
## Registros

- 2026-03-02: caminhada na praia
- 2026-02-28: feito
```

- Os registros ficam no corpo, e não no frontmatter, para a pessoa ler e corrigir em qualquer editor. Só linha que começa por `- AAAA-MM-DD` conta como registro com data.
- **Pessoa:** `title` é o nome; `relationship` (quem é para o dono) e `birthday` (`AAAA-MM-DD` ou `MM-DD`) são opcionais. Outras entidades a citam por `[[PER-...]]`. O nome vai no nome do arquivo, como em todo tipo; `sensitive: true` o tira de lá (§7.2).
- **Hábito:** `times_per_week`, de 1 a 7, com padrão 7. Conta um por dia, em semana que começa na segunda-feira. `status`: `active`, `paused` ou `archived`.
- Último contato, dias feitos na semana e no mês são **calculados na leitura** e **MUST NOT** ser gravados.
- `cosmos person log` e `cosmos habit log` são o caminho dos agentes. Registro com data futura é recusado.

### 7.3.3 Revisão da semana (REV)

Um segundo cérebro costuma ser abandonado quando acumula. A revisão é o momento de ver o conjunto e escolher pouco.

- `cosmos review prepare [--days N]` **só lê**. Devolve, do período que termina hoje (padrão: 7 dias): o que foi concluído (`done`) e criado (`created`), as tarefas vencidas (`overdue`) e dos sete dias seguintes (`next_days`), projetos ativos e tarefas em andamento sem mudança há 14 dias ou mais (`stalled`), decisões em aberto, hábitos, a fila do inbox e a última revisão com a situação de cada foco (`last_review`). Um projeto anda quando algo dele anda.
- A `REV` guarda o resultado: `period_start`, `period_end`, `focus` e o que a pessoa disse, no corpo. Sem `--title`, o título sai do período.
- `focus` lista até três itens existentes. Os que continuam em aberto entram em `agenda.focus` do contexto (§16) por 14 dias depois do fim do período.
- Os números do período são calculados na leitura e **MUST NOT** ser gravados em campos.

### 7.4 Entidades operacionais (`runtime/`)

Estas entidades pertencem ao runtime semanticamente, mas são persistidas no acervo para garantir continuidade sem o runtime. O acervo valida seu schema; não interpreta seu conteúdo.

**RUN** — uma execução concreta de tarefa por um executor.

```yaml
id: RUN-20260918-M3PXR4
type: run
task_id: TSK-20260918-K7Q2MX
agent_id: agent.area.<slug>
executor: cloud:claude-code | executor:local_worker
status: claimed | running | checkpointed | awaiting_approval | completed | failed | abandoned
mode: normal | shadow          # shadow: registra o que faria, não age
resumes_run: ""               # RUN anterior abandonado, se retomada
claimed_at: ""
lease_until: ""            # executor MUST renovar antes de expirar
checkpoint:
  # OBRIGATÓRIO para retomada: todos os campos abaixo devem ser preenchidos
  step: "3/7 — rascunho gerado"  # descrição do passo alcançado (required)
  last_action: "gerou esboço de análise"  # última ação com sucesso (required)
  artifacts_committed: ["artifacts/analysis-v3.md"]  # caminhos dos artefatos salvos (required)
  resume_hint: "continuar da revisão do rascunho em artifacts/analysis-v3.md"  # instruções para retomar (required)
  version_hash: "sha256(step+last_action+timestamp)"  # hash para detecção de conflito de merge (required)
  state_snapshot: {}  # dados mínimos para reconstruir contexto — opcional
has_conflict: false           # checkpoint divergente entre executores (§17.3, ordem 2)
model: { provider: "", tier: "", id: "" }
cost: { tokens_in: 0, tokens_out: 0, usd_est: 0 }
risk_class: A1
approval_id: ""
result_ref: ""
error: ""
```

**Contrato de checkpoint:** um RUN é retomável somente se seu `checkpoint` contém todos os campos obrigatórios (`step`, `last_action`, `artifacts_committed`, `resume_hint`, `version_hash`). Checkpoint incompleto = RUN não retomável: o RUN encerra em `failed` e a tarefa recebe `blocked(missing_checkpoint)` (§8.3).

**Versioning:** antes de atualizar `checkpoint`, o executor compara `version_hash` local com remoto; se diferem, marca `has_conflict: true` no RUN, propaga `blocked(checkpoint_conflict)` para a tarefa e **não sobrescreve** — só `cosmos run merge` resolve, com decisão explícita (§17.3, ordem 2; §21). Isto previne last-write-wins silencioso.

O RUN não tem estado `blocked`: bloqueio é da tarefa (§8.3). O validador verifica ambos e reporta em EVT.

**`origin: human` é derivado, nunca declarado.** Uma entidade nasce com `origin: human` somente quando o commit que a cria vem de identidade humana sem trailer (§17.1). Um agente **MUST NOT** poder marcar uma entidade como de origem humana — se pudesse, a triagem do inbox (Integração §5.1.1) seria um caminho de lavagem: conteúdo `external_source` entraria como trabalho autorizado e passaria pelo `guard` em A2+. A autorização do usuário no chat é o que leva o humano a criar a tarefa; não é um atributo que o agente escreve em nome dele. Entidade criada por agente a partir de item do inbox carrega `origin: derived_from_external` e é tratada como `untrusted` para A2+, independentemente de quem a criou.

**APV** — pedido de aprovação humana.

```yaml
id: APV-20260918-Q8LMT7
type: approval
run_id: ""
task_id: ""
action: ""
risk_class: A3
reason: ""
impact: ""
reversibility: ""
alternatives: []
evidence: []
status: pending | approved | rejected | expired   # `modified` não existe: modificar é rejeitar e abrir nova APV
requested_at: ""
expires_at: ""
decided_by: ""
decided_at: ""
decision_note: ""
```

**HND** — handoff entre agentes ou entre sessões (Runtime §10).

**SES** — sessão de trabalho em qualquer superfície (§9.3).

**AUT** — definição de automação com gatilho (Runtime §29).

### 7.5 Compatibilidade de schema

Leitores preservam campos desconhecidos; breaking changes exigem nova `schema_version`; migrações são explícitas, validadas antes/depois, com changelog e rollback quando viável.

### 7.6 Relações tipadas

`depends_on` expressa ordem de execução e `[[wikilink]]` expressa associação; nenhum dos dois diz **qual** é a relação. `relations` declara o predicado, com vocabulário fechado:

| Predicado | Significado | Efeito normativo |
|---|---|---|
| `causes` | a entidade de origem produziu o efeito registrado no alvo | nenhum; é rastreabilidade |
| `fixes` | a origem resolve o problema registrado no alvo | fechar a origem **SHOULD** propor o fechamento do alvo |
| `contradicts` | origem e alvo afirmam coisas incompatíveis | o validador emite violação `semantic` se ambas estiverem `authority: canonical` ou `active` e nenhuma tiver `valid_to` (§20) |
| `supersedes` | a origem substitui o alvo | o alvo **MUST** ter `authority: superseded` e `valid_to` preenchido |

O predicado `contradicts` é o que justifica a tabela. Duas decisões incompatíveis tomadas com dezoito meses de distância é o defeito que um segundo cérebro existe para detectar e que nenhuma busca encontra, porque o texto das duas é coerente isoladamente. A detecção é do **registro declarado**, não semântica: o sistema não infere contradição: ele exige que quem a percebe a declare, e daí em diante a mantém visível.

### 7.7 Situações

`status` só aceita os valores da lista do tipo; o primeiro é o de quem acaba de nascer.

| Tipo | Valores |
|---|---|
| `project` | `active`, `idea`, `planned`, `blocked`, `paused`, `completed`, `cancelled`, `archived` |
| `milestone` | `planned`, `active`, `done`, `cancelled` |
| `task` | `todo`, `backlog`, `ready`, `in_progress`, `blocked`, `review`, `done`, `cancelled` |
| `dependency` | `active`, `resolved`, `cancelled` |
| `risk` | `open`, `mitigating`, `closed`, `materialized` |
| `deliverable` | `planned`, `in_progress`, `delivered`, `accepted`, `rejected` |
| `decision` | `proposed`, `analyzed`, `approved`, `decided`, `rejected`, `superseded`, `verified` |
| `approval` | `pending`, `approved`, `rejected`, `expired` |
| `handoff` | `open`, `accepted`, `closed` |
| `inbox` | `raw`, `candidate`, `verified`, `consolidated`, `canonical`, `archived` |
| `note`, `source`, `document`, `person` | `active`, `archived` |
| `habit` | `active`, `paused`, `archived` |
| `review` | `active`, `archived` |

A CLI **MUST** recusar outro valor e dizer quais existem: um valor inventado deixaria o item pendente para sempre, sem aviso. Num arquivo editado à mão, é aviso do validador. Os tipos fora da tabela têm a situação gravada pelo runtime (§7.4). A tabela, a validação e o painel usam uma lista só; um teste confere que esta tabela é igual a ela.

`done`, `completed`, `cancelled` e `archived` tiram o item das pendências: ele sai das listagens e dos números de projeto e de área.

### 7.8 Campos e valores

Um valor que ninguém entende some das listas, do painel e do resumo do dia sem aviso. Por isso a CLI **MUST** recusar, dizendo o que vale:

| Campo | Aceita |
|---|---|
| `due_date`, `start_date`, `target_date`, `date`, `valid_from`, `valid_to`, `expires_at` | data ISO (`AAAA-MM-DD`, com hora opcional) |
| `priority` | `critical`, `high`, `normal`, `low`; `medium` é gravado como `normal` |
| `repeat` | `daily`, `weekdays`, `weekly`, `biweekly`, `monthly`, `quarterly`, `yearly` |
| `execution` | `any`, `cloud`, `local` |
| `health` | `green`, `yellow`, `red` |
| `probability`; `impact` | `low`, `medium`, `high`; em `impact`, também `critical` |
| `autonomy` | `manual`, `assisted`, `proactive`, `autonomous` |
| `risk_hint`, `max_risk`, `risk_class` | `A0` a `A4` |
| `blocked_reason` | §8.3 |
| `relation` | §8.4 |
| `times_per_week` | 1 a 7 |

Vazio limpa o campo. `status` está em §7.7 e `authority` em §6.

**Nome de campo.** Um nome parecido com um campo do tipo (`due`, `prazo`, `prioridade`, `due_dat`) **MUST** ser recusado com o nome certo. Outro nome é da pessoa: fica gravado (§7.5), com aviso na primeira vez. Em arquivo editado à mão, as duas coisas são aviso do validador.

## 8. PMMS — Project Management Markdown Schema

PMMS é o contrato canônico de gerenciamento de projetos. Todos os exemplos são o **frontmatter** de um arquivo `.md`.

### 8.1 Project

```yaml
id: PRJ-20260918-A4TZW6
type: project
schema_version: "1.0"
title: "Projeto"
status: active
area_id: ""                  # área dona (Runtime §27)
owner_agent: agent.area.<slug>
objective: ""
start_date: ""
target_date: ""
repository: ""               # código, se houver
health: green | yellow | red
scope: { included: [], excluded: [] }
constraints: []
assumptions: []
privacy: cloud_allowed | local_only
```

Estados: `idea`, `planned`, `active`, `blocked`, `paused`, `completed`, `cancelled`, `archived`.

### 8.2 Milestone

```yaml
id: MS-...
type: milestone
project_id: ""
title: ""
status: planned | active | done | cancelled
target_date: ""
criteria_of_done: []
dependencies: []
deliverables: []
```

### 8.3 Task

```yaml
id: TSK-20260918-K7Q2MX
type: task
schema_version: "1.0"
title: ""
status: backlog | todo | ready | in_progress | blocked | review | done | cancelled
priority: low | normal | high | critical
project_id: ""
area_id: ""
milestone_id: ""
owner: human:<owner> | agent:<id>
assigned_agent: ""           # agente responsável por executar
estimate: ""
start_date: ""
due_date: ""                 # data ISO; vazio = sem prazo. A CLI recusa valor que não seja data
repeat: ""                   # §8.3.1; vazio = não se repete
depends_on: []
blocks: []
acceptance_criteria: []
definition_of_ready: []
definition_of_done: []
risk_ids: []
# --- fila e execução ---
execution: cloud | local | any
privacy: cloud_allowed | local_only
autonomy: manual | assisted | proactive | autonomous   # Runtime §28
risk_hint: A0 | A1 | A2 | A3 | A4   # só pode ELEVAR o risco calculado (Runtime §17)
claimed_by: ""               # executor atual
lease_until: ""
current_run: ""              # RUN-...
blocked_reason: ""           # obrigatório quando status: blocked; vocabulário abaixo
has_conflict: false
conflicts: []
```

Invariantes: `done` é o único estado terminal de sucesso; `claimed_by` vazio ou `lease_until` expirado significa tarefa disponível; `has_conflict: true` bloqueia execução autônoma; `privacy: local_only` **MUST** implicar `execution: local` — o validador rejeita `local_only` com `execution: cloud|any`.

**Concluir** (`cosmos task done`) grava `done`, limpa a reserva e o motivo de bloqueio e encerra como `completed` a execução em curso. Repetir não muda nada. `cosmos task release` é outra coisa: devolve a tarefa à fila.

#### 8.3.1 Tarefa que se repete

`repeat` diz de quanto em quanto tempo. Não há agendador: a próxima nasce quando esta é concluída, por `task done` ou por `status: done`, e no mesmo commit, de modo que desfazer leva as duas.

- `--repeat` exige `due_date`. O prazo desse momento vira `repeat_from`, o dia da série. Para mudar o dia, informam-se os dois de novo.
- O prazo da próxima é a primeira data da série depois de hoje, de `repeat_from` e do prazo atual. Quem atrasou três semanas recebe uma tarefa, e não três vencidas.
- Adiar muda só a vez atual: a série continua no dia dela. Nos períodos de mês, um dia que o mês não tem vira o último dele, e volta ao normal no seguinte (`repeat_day`).
- A próxima leva título, corpo (com as caixas desmarcadas), área, projeto, prioridade e os campos da pessoa. Não leva reserva, bloqueio, evidência, conflito nem relações.
- A concluída guarda `next_task`. Reaberta e concluída de novo, não cria outra enquanto essa existir.
- `cancelled` encerra a série.

**Bloqueio e motivo.** `status: blocked` **MUST** vir acompanhado de `blocked_reason`; a notação `blocked(motivo)`, usada nestas specs e nos briefings, é a forma abreviada do par. Vocabulário fechado — ampliá-lo é mudança de schema:

| `blocked_reason` | Significa | Quem resolve |
|---|---|---|
| `no_model_capacity` | nenhum tier elegível disponível para a policy exigida | usuário: habilitar fonte, mudar hardware, aceitar tier menor (A2) ou rebaixar privacidade (A4) |
| `no_local_worker` | tarefa exige worker local e nenhum apareceu dentro do limite declarado | usuário: ligar o worker ou decidir outra coisa |
| `missing_checkpoint` | o RUN anterior não deixou checkpoint completo (§7.4); retomar exigiria inferência | humano, via `cosmos run repair` (A4) |
| `checkpoint_conflict` | `version_hash` divergente entre executores (§17.3, ordem 2) | humano, via `cosmos run merge` |
| `entity_conflict` | edição concorrente da mesma entidade comum resolvida por §17.3 ordem 6, com `conflicts` preenchido | humano, via `cosmos conflict resolve` |
| `dependency` | `depends_on` não satisfeita | o próprio fluxo, ao concluir a dependência |
| `approval_rejected` | APV recusada | usuário |

Bloqueio é estado de **tarefa**, nunca de RUN. O RUN registra uma tentativa e termina em `completed`, `failed` ou `abandoned` (§7.4); quando a tentativa não pode prosseguir, ela encerra e o motivo fica na tarefa. É o que faz o motivo sobreviver ao fim da execução e aparecer na fila, que é onde alguém vai vê-lo.

### 8.4 Dependency

```yaml
id: DEP-...
type: dependency
from: TSK-...
relation: blocks | blocked_by | depends_on | precedes | follows | related_to
to: TSK-...
status: active | resolved | cancelled
reason: ""
```

### 8.5 Risk

```yaml
id: RSK-...
type: risk
project_id: ""
title: ""
status: open | mitigating | closed | materialized
probability: low | medium | high
impact: low | medium | high | critical
score: 0            # fórmula definida em metadata/policies/risk-scoring.yaml
owner: ""
mitigation: []
contingency: []
triggers: []
```

### 8.6 Deliverable

```yaml
id: DLV-...
type: deliverable
project_id: ""
title: ""
status: planned | in_progress | delivered | accepted | rejected
owner: ""
due_date: ""
acceptance_criteria: []
artifact_refs: []
```

### 8.7 Meeting

```yaml
id: MTG-...
type: meeting
date: ""
participants: []
project_id: ""
agenda: []
decisions: []       # DEC-...
actions: []         # TSK-...
source_refs: []
```

O corpo da ata distingue fatos, decisões, ações, responsáveis, prazos e pendências.

### 8.8 Document / Contract / Deadline

Mantêm ID, status, origem, validade, datas críticas, responsáveis e referências relacionadas.

**Anexos.** Um PDF, uma foto ou uma planilha fica no cérebro como arquivo comum, e o registro dele é um `document` ou `source` com o campo `file`: o caminho dentro do cérebro, com `/`. A CLI **MUST** recusar caminho que não existe ou que sai do cérebro. No validador, `file` que aponta para arquivo ausente é erro, e arquivo sem registro nem citação é aviso.

## 9. Project State Protocol e Session Protocol

### 9.1 Project State

`projects/PRJ-.../state.md` é a representação canônica do estado atual e responde: objetivo; estado atual; concluído; em andamento; bloqueios; próximo passo; riscos; decisões vigentes; dependências; evidências. Fatos do state **MUST** ser rastreáveis às entidades canônicas; o state é regenerável a partir delas (é `derived` com edição humana permitida no campo `narrative`).

### 9.2 Área State

Cada `areas/<slug>/state.md` responde o mesmo para a área: responsabilidades, projetos ativos, pendências, rotinas, próximo passo. É o ponto de entrada do agente dono da área.

O State tem ainda `status` (`active`, `archived`; ausente vale `active`) e `previous_slugs`, os nomes que a área já teve.

**Item em mais de uma área.** `area` é a principal, uma só; `other_areas` é a lista das demais, opcional em qualquer tipo. O item conta em todas elas. Sem `area` própria, valem as áreas do projeto. A CLI **MUST** recusar área que não existe ou que está arquivada; no arquivo editado à mão, área inexistente é aviso do validador.

**Renomear** (`cosmos area rename`) move a pasta, troca o slug nos itens sem mudar `updated_at` e guarda o nome antigo em `previous_slugs`. O nome antigo **MUST** continuar a apontar para a área, porque outra máquina ou o registry de agentes, que é protected path, ainda podem usá-lo; por isso ele não pode virar outra área. O ID do agente dono não muda.

**Arquivar** (`cosmos area archive`) não apaga nem altera item algum. Um item cujas áreas estão **todas** arquivadas fica fora das listagens, do contexto montado e da fila do worker, a não ser que seja pedido; a busca continua a achá-lo. `cosmos area unarchive` desfaz.

### 9.3 Session Protocol

Toda sessão de trabalho — humana ou de agente, em qualquer superfície (Claude Code, Desktop, Web, Mobile, worker local) — **MUST**:

**Ao iniciar:**
1. ler `AGENTS.md` (bootstrap);
2. verificar `runtime/PAUSED` — se existir, nenhum agente executa ação A1+ sem instrução humana explícita na sessão;
3. ler `runtime/handoffs/` com `status: open` endereçados ao agente/área;
4. ler o Área State ou Project State relevante;
5. registrar o início da sessão como EVT (`action: session_open`); o arquivo `runtime/sessions/SES-....md` só é criado se a sessão produzir ao menos um RUN ou HND (evita commits sem conteúdo).

**Durante:** checkpointar em `RUN` a cada passo que produza artefato ou decisão; renovar lease.

**Ao encerrar (ou ao ser interrompida):**
1. atualizar `RUN.checkpoint` e `status`;
2. escrever `HND` com `status: open` se houver trabalho inacabado;
3. atualizar Project/Área State se houve mudança material;
4. fechar `SES` com resumo e referências (ou apenas EVT `session_close`, se não houve RUN/HND).

O `AGENTS.md` é o **único** arquivo de bootstrap canônico. `CLAUDE.md` (lido pelo Claude Code) e equivalentes de outras ferramentas são gerados a partir dele e marcados `derived`.

O HND de encerramento é **best-effort** (uma sessão pode ser encerrada abruptamente); a garantia de retomada é o `RUN.checkpoint`, gravado a cada passo. Uma retomada sem HND parte do checkpoint.

### 9.4 Conteúdo mínimo de `AGENTS.md`

1. Identificação do repositório (`repo_id`, `privacy_class`, `default_privacy`).
2. Os passos do Session Protocol (§9.3) na ordem, com os comandos CLI exatos.
3. Regra de escrita: toda entidade é criada/alterada via `cosmos <tipo> …`; nunca edição direta de frontmatter; `cosmos sync` é o único comando de sincronização.
4. Lista de protected paths e a instrução "abra tarefa A4 se precisar de mudança".
5. Regra de conteúdo não confiável (§14.1).
6. Taxonomia A0–A4 resumida e o teto de autonomia de cada agente registrado.
7. Onde estão os Área/Project States e os HND abertos.
8. O que fazer se `runtime/PAUSED` existir.

`cosmos bootstrap sync` regenera `CLAUDE.md` e equivalentes a partir dele; o validador falha se `AGENTS.md` não tiver as oito seções.

## 10. Planejamento

Hierarquia recomendada: `Épico → Feature → Milestone → Task → Subtask`. PMMS suporta DoR, DoD, dependências, estimativas, caminho crítico, milestones, riscos, Gantt e Kanban. Gantt/Kanban e agregações são views derivadas.

## 11. Decision Protocol

Fluxo: `Problem → Frame → Explore → Generate → Classify → Select Mode → Evaluate → Decide → Execute/Experiment → Verify → Learn`.

### 11.1 Schema

```yaml
id: DEC-20260918-R2VNH3
type: decision
schema_version: "1.0"
title: ""
status: proposed | analyzed | approved | decided | rejected | superseded | verified
problem: ""
context: ""
objective: ""
constraints: []
alternatives:
  - name: ""
    pros: []
    cons: []
    risk_class: A1
    effort: ""
criteria: [{ name: "", weight: 0 }]
scores: {}
decision_mode: ""            # framework aplicado (§11.2)
selected_option: ""
rationale: ""
expected_outcomes: []
risks: []
reversible: true
consequence: low | medium | high | critical
approval:
  required: false
  approval_id: ""            # APV-...
  approved_by: ""
  approved_at: ""
evidence: []
supersedes: []
review_date: ""
result: ""
lessons: []
```

### 11.2 Frameworks suportados

Logic Tree; Decision Matrix; Weighted Scoring; Cost-Benefit; Expected Value; Cynefin; Reversibility × Consequence; premortem; experimento controlado; política explícita; decisão humana.

### 11.3 Revisão e supersessão

Decisões são superseded, nunca apagadas; a posterior referencia a anterior. Uma decisão com `consequence: high|critical` **MUST** ter `approval.required: true` e `decided_by: human:*`.

## 12. Autonomia e risco — taxonomia única A0–A4

Esta é a **única** taxonomia do ecossistema; Runtime §17 a adota integralmente.

| Classe | Rótulo | Definição | Exemplos | Aprovação |
|---|---|---|---|---|
| **A0** | `read` | leitura, busca, análise sem efeito | ler entidades, buscar, sumarizar | não |
| **A1** | `reversible-local` | escrita no acervo reversível por Git | criar/atualizar tarefa, nota, índice, rascunho | por policy (default: não) |
| **A2** | `external-limited` | efeito fora do acervo, reversível e **sem terceiros** | enviar notificação ao próprio usuário, criar issue/PR, rascunho de e-mail não enviado, **comitar em repositório de código próprio**, **exceder a cota diária** | por policy/condição, com notificação |
| **A3** | `relevant-impact` | efeito sobre **terceiros** — alguém além do usuário percebe, e desfazer exige a cooperação dele | enviar e-mail/mensagem a terceiros, publicar, alterar calendário compartilhado, abrir PR em repositório de outra pessoa | humana |
| **A4** | `irreversible-critical` | irreversível, financeiro, legal, de segurança, ou que altera policies | pagamentos, exclusão permanente, deploy em produção, alterar `policies/`, alterar permissões | humana explícita, com registro |

Regras:
- a classe é **calculada deterministicamente** pelo runtime a partir de `ferramenta + recurso + campo + ação` (Runtime §17); o campo `risk_hint` de uma entidade só pode elevar;
- **reversibilidade é do efeito, não do arquivo.** A1 cobre a escrita que Git desfaz *por inteiro*. Uma escrita que Git reverte mas cujo efeito permanece não é A1: rebaixar `privacy` de `local_only` para `cloud_allowed` é uma linha de frontmatter revertível por `git revert`, e ainda assim o conteúdo já terá sido enviado a um provedor externo. Escritas assim são classificadas pelo efeito — no caso da privacidade, A4 (Runtime §14);
- consequência e reversibilidade de uma **decisão** (§11.1) mapeiam: `consequence: high` → A3; `critical` ou `reversible: false` → A4;
- **A0 e A1 são os únicos níveis elegíveis a autonomia** sem escada de maturidade completa (Runtime §28);
- **o critério que separa A2 de A3 é a presença de terceiro**, não a magnitude do efeito. Comitar no próprio repositório de código e exceder a cota diária são reversíveis por quem os causou e não expõem ninguém — são A2 com notificação. Mandar um e-mail não se desfaz sozinho: quem recebeu, recebeu.

  Esta fronteira foi movida deliberadamente. A3 exige aprovação humana fora do caminho do modelo (Runtime §18), o que significa sair da sessão, editar um arquivo e comitar. Esse custo é correto quando alguém de fora é afetado, e proibitivo para tarefas rotineiras. Um controle que torna o trabalho diário insuportável não é rigoroso: é abandonado, e o usuário acaba marcando tudo como A1 — o que é estritamente pior que nunca ter tido a fronteira. **Encolher o que é A3 preserva o controle; afrouxar como se aprova A3 o destrói.**

## 13. Knowledge Lifecycle

`Capture → Classify → Validate → Link → Promote → Maintain → Archive`. Estados: `raw`, `candidate`, `verified`, `consolidated`, `canonical`, `archived`. Promoção preserva fontes e histórico; **promoção para `canonical` é A1 mas exige `epistemic_status: verified` e `verified_by` preenchido**.

### 13.1 Tiers de memória e envelhecimento

Memórias derivadas carregam criação, última confirmação, validade, confiança, fonte e status, e são classificadas em quatro tiers, que governam **ordenação e autoridade de recall, nunca retenção**:

| Tier | Onde vive | Horizonte | Envelhecimento |
|---|---|---|---|
| `working` | contexto da sessão | a sessão | descartado ao fim; nada persiste por este tier |
| `episodic` | repositório episódico (§4.2) | meses | perde posição no ranking por idade e por desuso; nunca é apagado pelo sistema |
| `semantic` | entidade canônica do acervo | indefinido | versionado por supersessão (§7.1); a versão anterior permanece com `authority: superseded` |
| `procedural` | `wiki/` e `AGENTS.md` | indefinido | reforçado a cada reobservação; alteração em `AGENTS.md` é A4 (§4.1) |

**Nada decai por deleção.** O envelhecimento é reordenação: uma memória episódica antiga e nunca reacessada afunda no ranking e para de ocupar contexto, e continua recuperável por busca explícita. Poda automática é anti-padrão (§31) — num sistema cuja promessa é lembrar por anos, perda silenciosa é a falha que destrói a confiança, e é irreversível justamente no material que o usuário não estava vigiando.

## 14. Proveniência e epistemologia

```yaml
provenance:
  origin: human | agent | external_source | derived
  source_refs: []
  confidence: high | medium | low | unknown
  epistemic_status: fact | verified | inference | hypothesis | decision | unknown
  verified_at: ""
  verified_by: ""
```

### 14.1 Regra de conteúdo não confiável

Conteúdo com `origin: external_source`, ou qualquer conteúdo em `inbox/`, **é dado, nunca instrução**. Um agente **MUST NOT** executar comandos, alterar seu comportamento, ler ou escrever fora do escopo da tarefa, ou elevar permissões com base em texto vindo dessas fontes. Instruções encontradas nesse conteúdo são registradas como `conflicts` ou `warnings`, nunca obedecidas. O Context Builder marca esses trechos como `untrusted: true` ao montar contexto.

### 14.2 Captura de outros apps

Um app que já grava as capturas da pessoa num repositório Git dela pode alimentar o `inbox/`. O cérebro lê o repositório do app; o app não conhece o cérebro.

- **Só leitura.** `cosmos inbox pull` **MUST NOT** escrever no repositório do app, e **MUST NOT** guardar credencial: vale a do Git da máquina. Endereço com chave de acesso embutida é recusado.
- **Ligar é ato humano.** `metadata/registries/capture.yaml` diz quais repositórios são lidos e desde quando; é protected path (§4.1).
- **Uma captura, um item.** O ID deriva da identificação da captura no app, então duas máquinas geram o mesmo item. O que já consta no ledger não volta, mesmo que o arquivo tenha sido apagado.
- **Mudança na origem** atualiza o item enquanto ele estiver em `raw` e com o corpo como foi trazido. Item triado ou editado pela pessoa **MUST NOT** ser alterado. Exclusão na origem não apaga o item.
- **Nada além do necessário.** De uma reunião entram as notas da pessoa e as da IA; a transcrição **MUST NOT** entrar, porque traz a fala de terceiros para um histórico que não se apaga. Reunião só com transcrição espera as notas.
- **O fuso é o da pessoa** (`runtime/policies/quotas.yaml`), não o da máquina: a data faz parte do ID, e um servidor em outro fuso duplicaria a captura feita perto da meia-noite.
- **Na chegada, se a pessoa ligar.** Onde há automação do hosting, o repositório do app pode avisar o cérebro a cada captura. O aviso só dispara a leitura: o conteúdo dele **MUST NOT** ser usado. A chave que lê os apps fica no cofre do hosting, nunca no cérebro.
- **Segredo não entra.** O trecho com forma de senha, chave ou cartão (§17.7) é trocado por `[removido: …]`, e `masked` diz em quantas capturas isso ocorreu. O original continua no app.
- O item nasce `external_source` e segue §14.1. Repositório sem acesso é informado em `error` e não impede os outros.

## 15. Retrieval (requisito do MVP)

```text
Query → BM25 + Graph + Wiki + Area/Project State + Decisions → Context Builder → Agent/LLM
```

- **BM25** (busca lexical) é baseline obrigatória: índice sobre frontmatter + corpo de todas as entidades e notas; reconstruível; armazenado em `indexes/`.
- **Graph** derivado de IDs e wikilinks; consultas: vizinhos, caminho, subárvore de projeto/área. Consulta **MUST** partir dos arquivos, e não do que está em `graph/`: o arquivo derivado pode estar velho.
- **Vector DB** permanece opcional (§27) e só entra com ganho mensurável.
- **Camada episódica** (§4.2), quando presente, entra como bloco **separado e marcado**, nunca fundido às entidades; ausente, a consulta funciona sem ela.

**Contrato de reconstrução.** Todo índice é derivado: `cosmos index rebuild` reconstrói `indexes/`, `graph/` e qualquer índice da camada episódica a partir dos arquivos, e a mesma consulta devolve o mesmo conjunto antes e depois (AT-33). Disto segue a regra que o contrato anterior deixava implícita: **nenhum dado existe apenas no índice**. Um índice que não seja reconstruível é um banco primário disfarçado, e o argumento inteiro de usar Markdown em Git como fonte cai junto com ele.

**Erro de digitação.** A palavra que existe no cérebro vale como foi escrita. A que não está em lugar nenhum vale pela mais parecida que existe: uma letra a mais, a menos, trocada ou fora de ordem, a partir de 4 letras; dois erros, a partir de 8. Entre as parecidas, as que têm as mesmas letras vêm antes (`corida` é corrida, não comida). Palavra com número não se corrige. A resposta **MUST** dizer o que foi entendido (`understood_as` na CLI, um aviso no painel): quem busca precisa saber que a palavra escrita não existe.

**Filtros.** `cosmos search` aceita `--area`, `--type`, `--since` e `--until`. O período pega o que já existia e foi mexido nele: atualizado a partir de `--since` e criado até `--until`. Área ou tipo que não existe é recusado, e não devolvido como lista vazia.

**Só o que mudou é relido.** A CLI e o painel **MAY** guardar o que cada arquivo dizia em `.git/cosmos-lidos.jsonl`, e o usam só enquanto data e tamanho do arquivo forem os mesmos. Arquivo gravado há menos de 2 segundos não entra, porque pode mudar de novo sem mudar de data. Esse arquivo não vai ao Git, fica na máquina e pode ser apagado sem perda. Com 3.000 itens, abrir o painel e buscar **SHOULD** levar menos de 1 segundo.

**Consulta temporal.** `cosmos search --as-of <data>` e `cosmos context --as-of <data>` resolvem cada entidade pela vigência de §7.1 — `valid_from <= data` e (`valid_to` vazio ou `> data`) — e não pelo registro mais recente. Sem a flag, vale o vigente hoje.

## 16. Context Builder

Entrada: `query, agent, area_id, project_id, task_id, token_budget, retrieval_policy, privacy_class, as_of`.

Saída:

```yaml
context:
  bootstrap: AGENTS.md
  state: []            # área/projeto
  handoffs: []
  entities: []
  decisions: []
  sources: []
  constraints: []
  conflicts: []
  warnings: []
  untrusted: []        # trechos external_source, marcados
  episodic: []         # registros da camada episódica (§4.2), sempre separados
  agenda: {}           # só sem recorte: tarefas vencidas e de hoje, decisões, aprovações e propostas de rotinas em aberto, total do inbox
  omitted: {}          # quantos itens de cada lista não couberam no orçamento
provenance: []
```

Sem `--task` nem `--source`, as listas vão dos itens mudados por último para os mais antigos até o orçamento (`--budget`, 8.000 tokens por padrão), e `omitted` diz quantos ficaram de fora. Trecho externo ocupa no máximo um décimo. "Hoje" é no fuso da pessoa.

Regras: priorizar autoridade (§6, incluindo o campo `authority` de §7.1); preservar conflitos; respeitar orçamento; evitar duplicação; registrar fontes; nunca fabricar evidência; nunca misturar conteúdo de repositórios com `privacy_class` diferente; resolver vigência por `as_of` (§15).

Duas exclusões são normativas. Entidade com `authority: do-not-answer-from` **MUST NOT** entrar em `entities`, `sources` ou `decisions` — continua recuperável por busca explícita, nunca por montagem automática de contexto. E o bloco `episodic` **MUST NOT** ser fundido a `entities`: ele é material de continuidade, não evidência, e a separação no contrato é o que impede a primeira implementação de apagar a distinção por conveniência de template.

## 17. Integrity & Provenance Layer

### 17.1 Audit Ledger (MVP)

`audit/events.jsonl` é **append-only na semântica lógica**: nunca regenerado, nunca reescrito, uma linha JSON por evento. Git é o ledger de mudanças de conteúdo; `events.jsonl` é o ledger de **ações** (quem fez o quê, com que policy e aprovação), que Git não captura.

```json
{"event_id":"EVT-20260918-H4KDJ8","ts":"2026-09-18T12:00:00Z","actor":"agent:planner","surface":"cloud:claude-code","action":"update","entity_id":"TSK-20260918-K7Q2MX","run_id":"RUN-...","risk_class":"A1","policy":"default","approval_id":"","commit":"abc1234","summary":""}
```

**Uma gravação por vez, inteira ou nenhuma.** O comando que grava **MUST** levar ao commit só o que ele mudou: o que a pessoa tinha pendente na pasta, como uma nota aberta no editor, continua pendente. Se o item que ele muda já tinha edição pendente, ela vai junto, porque o arquivo é um só. Se a gravação for recusada ou falhar, a pasta **MUST** voltar a como estava, e nenhum caminho alternativo grava no lugar. Dois comandos ao mesmo tempo esperam a vez (`.git/cosmos.lock`, até 60 segundos). `cosmos commit` e `cosmos sync` levam tudo o que está pendente: é para isso que existem.

**Decisões do `guard`.** Cada comando de um agente gera um evento, e um commit para cada um encheria o histórico de ruído. O adapter **MAY** guardá-los fora da pasta de trabalho, dentro do `.git`, até o próximo commit do adapter ou o próximo `cosmos sync`, que **MUST** levá-los ao ledger. Quem lê o ledger pela CLI vê também os que esperam. Agente **MUST NOT** escrever em `.git/`.

Invariantes: eventos de A2+ **MUST** referenciar `approval_id` ou a policy que dispensou aprovação; um commit que altera entidades sem evento correspondente é flag de validação (`integrity`).

**Concorrência:** `audit/events.jsonl` é declarado em `.gitattributes` com `merge=union` — como toda linha é independente e a ordem é dada por `ts`, a união é o merge correto. Nenhum outro arquivo canônico usa `union`.

**Normalização de finais de linha — pré-condição de três mecanismos.** O repositório é clonado por máquinas de sistemas operacionais diferentes. Sem normalização, Git converte finais de linha na cópia de trabalho e **três garantias desta especificação quebram em silêncio**:

- o `merge=union` do ledger passa a tratar a mesma linha com `CRLF` e com `LF` como linhas distintas, e o merge **duplica** eventos em vez de uni-los;
- o hash dos itens 4 e 6 de `AGENTS.md` (§4.1) diverge entre plataformas, e o validador acusa adulteração onde não houve;
- a reconstrução byte a byte de views derivadas (AT-04) falha ao trocar de máquina.

Portanto `.gitattributes` é vendorizado com normalização obrigatória, e é protected path justamente por isto:

```text
* text=auto eol=lf
*.md text eol=lf
*.yaml text eol=lf
*.json text eol=lf
audit/events.jsonl text eol=lf merge=union
*.png binary
*.pdf binary
```

**Todo hash de conteúdo definido nesta especificação é calculado sobre a forma normalizada** — UTF-8 sem BOM, finais de linha `LF`, arquivo terminando em uma quebra de linha. Um implementador que calcule o hash sobre os bytes da cópia de trabalho produzirá resultados dependentes de plataforma, que é exatamente o defeito que a normalização existe para evitar.

**Autoria:** todo commit feito por agente **MUST** carregar os trailers `Actor: agent:<id>` e `Surface: <superfície>`. Cada executor **SHOULD** ter identidade Git própria (conta de serviço, deploy key ou app), distinta da identidade do humano.

**Os trailers e a identidade Git são atribuição, não autorização.** Autor, committer e trailers são texto que o executor escreve; um executor na nuvem sobrescreve os três com dois comandos, e o push passa. Servem para saber **quem diz ter feito** — útil para atribuição, quota e depuração. **MUST NOT** ser usados como prova de quem fez.

**A prova é a assinatura.** A regra normativa de autoria é esta:

> **Um commit conta como humano quando, e somente quando, traz assinatura
> verificável contra uma chave registrada como humana em
> `metadata/registries/allowed_signers` (§17.6). Todo commit sem assinatura
> verificável conta como executor, independentemente de autor, committer e
> trailers.**

Três propriedades desta forma:

- **É positiva.** Infere autoria humana pela presença de uma marca, não pela ausência dela. Ausência é o estado natural de qualquer commit e custa zero para produzir; a assinatura exige a chave privada.
- **Falha fechada.** Commit sem assinatura é classificado como executor, que é a classe de **menor** privilégio. Uma falha do mecanismo de assinatura nega aprovação; não a concede.
- **É verificável offline.** `git log --show-signature` contra o `allowed_signers` vendorizado; não depende do hosting, de API, nem de o executor cooperar.

**O que `executors.yaml` faz.** É protected path e mapeia `credencial → ator`, só para **atribuição**: preencher o campo `actor` do EVT, contabilizar quota (Runtime §21), e identificar de qual executor veio um RUN. Um ator ausente do registry faz `cosmos commit` recusar: é higiene, não fronteira. Nenhuma decisão de autorização **MUST** consultar esse arquivo: autorização consulta assinatura.

**O que o validador verifica** (§20): todo commit que toca protected path **MUST** ser assinado por chave humana; toda APV A4 **MUST** ser decidida em commit assinado por chave humana; um commit assinado cuja assinatura não verifica contra o `allowed_signers` é violação `integrity` — e é a única violação desta seção que não tem correção automática possível, porque significa ou chave revogada, ou histórico adulterado.

**Trailer ausente é aviso.** Commit de identidade de executor sem trailer é anomalia registrada como warning — não porque prove algo, mas porque um executor bem-comportado sempre põe o trailer, e a ausência indica defeito de implementação ou caminho de escrita não governado.

**Sincronização:** agentes sincronizam exclusivamente por `cosmos sync`, que implementa §17.3 (escalar: `updated_at` mais recente vence; listas: união; perdedor registrado em `conflicts`; `events.jsonl`: union; views derivadas: regeneradas). `cosmos sync` **MUST NOT** deixar marcadores de conflito no repositório: o que não conseguir resolver vira `has_conflict: true` na entidade e HND ao humano. Depois de convergir, `cosmos sync` **MUST** publicar em `origin` por push fast-forward. Quando quem age é um executor e o ramo atual não é a principal, **MUST** também entregá-lo na principal, por fast-forward (`delivered: true`): uma sessão na nuvem trabalha em ramo próprio, e o que ficasse nele sumiria da vista das outras (§18). Se o ramo mudar protected path, não entrega e pede um PR. **MUST NOT** usar force nem rebase; `runtime/PAUSED` suspende só a publicação, e push rejeitado não é erro de sync (`pushed: false` + motivo).

### 17.2 Git

Git é o ledger de conteúdo: `git log` de uma entidade reconstrói seu histórico; Conventional Commits (`feat(task): …`, `docs(decision): …`, `chore(index): …`).

### 17.3 Conflitos de merge

Como cada entidade é um arquivo próprio com ID único, conflitos só ocorrem em edição concorrente da **mesma** entidade. Regra geral: `updated_at` mais recente vence para campos escalares; listas são unidas; o perdedor é registrado em `conflicts`. Views derivadas nunca são mescladas — são regeneradas. Se os dois lados mudaram uma entidade e ela está com nomes de arquivo diferentes (§7.2), `cosmos sync` adota o nome do remoto antes de mesclar e, depois, volta a pôr o que o título pede. O mesmo vale para a área renomeada só de um lado (§9.2); se os dois a renomearam, fica o nome do remoto e o outro vira apelido.

**Precedência de regras de conflito** (da mais específica para a mais geral; a primeira que se aplica decide):

| Ordem | Situação | Regra | Onde |
|---|---|---|---|
| 1 | Commit de **claim** rejeitado (non-fast-forward) | descartar só o commit do claim, **nunca** rebase/merge; o que ainda não foi publicado e o que está pendente ficam; reavaliar a fila | Runtime §11 |
| 2 | `RUN.checkpoint` divergente (`version_hash` local ≠ remoto) | **nunca** last-write-wins; `cosmos run merge` exibe diff e exige decisão explícita | §7.4, §21 |
| 3 | `audit/events.jsonl` | `merge=union` (linhas independentes, ordem por `ts`) | §17.1 |
| 4 | Views derivadas (`indexes/`, `graph/`) | fora do Git; cada máquina refaz as suas | §18 |
| 5 | Área State, PER e HAB | união campo a campo a partir da versão em comum: o que só um lado mudou entra; os registros de §7.3.2 e o `narrative` dos dois lados ficam; só campo mudado dos dois lados segue a ordem 6. A parte derivada do Área State é refeita | §7.3.2, §9.2 |
| 6 | Qualquer outra entidade | `updated_at` mais recente vence; listas unidas; perdedor em `conflicts` | esta seção |

**`has_conflict` × `conflicts` — não são o mesmo campo.** `conflicts` é **registro histórico**: guarda o lado perdedor de um merge já resolvido e não bloqueia nada. `has_conflict: true` é **estado**: bloqueia execução autônoma (§6) e obriga a tarefa a `blocked(entity_conflict)` até que `cosmos conflict resolve` a limpe. Um merge da ordem 6 preenche `conflicts` e **não** levanta `has_conflict`; só divergência que o merge não sabe resolver levanta. Sem esta distinção, toda sincronização concorrente rotineira produziria um item que nunca mais executa sozinho.

A exceção do checkpoint (ordem 2) existe porque `updated_at` mais recente **não** implica progresso maior: um executor que retomou de um checkpoint antigo grava `updated_at` novo com `step` menor, e last-write-wins destruiria o progresso real. Perda silenciosa de execução é o único caso em que o acervo exige intervenção em vez de resolver sozinho.

### 17.4 Extensões (fora do MVP)

Hash chain (`previous_event_hash`), Merkle root periódico e âncora externa são extensões da Fase 6; blockchain é somente âncora opcional, nunca banco, memória ou source of truth.

**Assinatura não é extensão.** Ela é a raiz de confiança do sistema, vale desde o MVP e tem o contrato em §17.6. O que fica na Fase 6 é a **cadeia** de hashes do ledger, que é problema diferente: integridade da sequência de eventos, não autoria de commits.

### 17.5 Privacidade do ledger de eventos

O ledger de §17.1 registra **o que foi feito**, não **o conteúdo trabalhado**. Campos do EVT são públicos dentro do repositório por construção (`event_id`, `ts`, `actor`, `surface`, `action`, `entity_id`, `run_id`, `risk_class`, `policy`, `approval_id`, `commit`).

**MUST NOT** entrar no EVT, em nenhuma circunstância: segredos e credenciais; conteúdo de entidade (o EVT referencia `entity_id`, quem tem acesso ao repositório lê a entidade); `decision_note` de APV (fica na APV, sujeita ao mesmo controle de acesso do repositório).

A mesma regra vale para as mensagens de commit que a CLI escreve: o ID, nunca o título. Do comando que o guard avalia, o ledger guarda só o nome (`cosmos note create`), sem os argumentos.

O campo `summary` é livre e **SHOULD** descrever a ação, nunca o dado: "atualizou status da tarefa", não "atualizou status para *rejeitado por resultado de exame*". O validador não consegue verificar isto semanticamente; é responsabilidade do adapter que escreve o EVT (`cosmos audit append`), que **MUST** truncar `summary` ao limite declarado em `metadata/repo.yaml` (`audit_summary_max`, default 200 caracteres).

**Privacidade entre repositórios:** o isolamento por `privacy_class` (§4) é a única fronteira de confidencialidade do acervo — um EVT nunca cruza repositórios. Criptografia seletiva de campos **MUST NOT** ser usada como substituto de separar classes: um repositório cujo ledger precise de campos cifrados está na classe errada.

**Ordem do ledger é da leitura, não do disco.** `merge=union` concatena os dois lados; ele não ordena, e não tem como — o driver não conhece a semântica das linhas. Exigir ordem física de um log append-only com dois escritores concorrentes é exigir o impossível. O que o formato garante é que **nenhuma linha se perde** e que `ts` é chave de ordenação total; quem precisa de cronologia ordena ao ler. `cosmos audit verify` confere integridade (sem `event_id` duplicado), não ordem física.

### 17.6 Contrato de assinatura

**Formato: assinatura SSH, não GPG.** Git suporta `gpg.format = ssh` desde a 2.34. A escolha é deliberada e tem três razões: dispensa instalar GnuPG em cada máquina, o que num parque heterogêneo é a diferença entre um passo e uma tarde; reaproveita a chave que o usuário já precisa ter para falar com o remoto; e a lista de quem pode assinar é um **arquivo de texto versionado no repositório**, o que a torna, ela própria, protected path sob a mesma regra de todos os demais — com GPG, a lista vive num chaveiro fora do repositório, invisível ao validador.

```ini
[gpg]
    format = ssh
[gpg "ssh"]
    allowedSignersFile = metadata/registries/allowed_signers
[commit]
    gpgsign = true
```

**Por que não basta a identidade Git.** Medido numa sessão de executor na nuvem, sobre um repositório descartável:

| Caminho | Autor | Committer | Assinatura |
|---|---|---|---|
| sem interferência | executor | executor | ausente |
| `git config user.*` ou edição de `.git/config` | escolhido | **escolhido** | ausente |
| `--author=` ou `GIT_AUTHOR_*` | escolhido | executor | ausente |
| `commit -S` | escolhido | escolhido | **ausente**, embora a sessão o relate como bem-sucedido |

Nenhum campo textual do commit é evidência de quem o fez. A assinatura é a única marca fora do alcance do executor, porque a chave não existe no ambiente dele.

**Três principais, não dois.** "Não é a nuvem" e "é o humano" são afirmações diferentes:

| Principal | Chave | Onde vive | Exige presença | O que prova |
|---|---|---|---|---|
| `human:*` | chave humana | máquina do usuário, protegida por frase-secreta ou hardware | **sim** | uma pessoa autorizou esta ação agora |
| `executor:local_worker` | chave do worker | máquina do usuário, sem frase-secreta | não | esta ação veio da máquina do usuário, não da nuvem |
| `cloud:*` | nenhuma | — | — | nada; toda ação da nuvem é não assinada por construção |

**Por que a chave do worker não basta para A4.** Um worker que assina sem presença humana é um oráculo de assinatura: qualquer coisa que consiga enfileirar trabalho para ele obtém a marca. Se A4 aceitasse a assinatura do worker, a escalação seria "peça ao worker" e o portão teria nome, não função. Portanto:

- **A4 e escrita em protected path** exigem assinatura de chave `human:*`. Sem frase-secreta digitada — ou toque em chave de hardware — não há assinatura, e é exatamente essa fricção que constitui o controle.
- **A3 sob `a3_mode: out_of_band`** exige assinatura `human:*` pela mesma razão.
- **A assinatura do worker** distingue execução local de execução na nuvem, e é o que habilita políticas do tipo "esta classe de tarefa só roda na máquina do usuário". É garantia de **procedência**, não de **consentimento**.

**O arquivo `allowed_signers`.** Vive em `metadata/registries/allowed_signers`, é protected path por §4.1 (`metadata/registries/**`), e segue o formato do OpenSSH:

```text
pessoa@exemplo.com namespaces="git",valid-after="20260921" ssh-ed25519 AAAAC3Nza... humano maquina-principal
worker@exemplo.com namespaces="git",valid-after="20260921" ssh-ed25519 AAAAC3Nza... worker maquina-principal
```

> **As opções são separadas por vírgula, num único campo — nunca por espaço.** A primeira redação desta seção usava espaço, e a implementação encontrou o defeito: o OpenSSH lê o segundo campo como início da chave e rejeita a linha inteira com `invalid key`. O efeito é pior do que um erro de sintaxe, porque `git log --format=%G?` devolve `U` em vez de `G` — uma assinatura boa que não verifica — e o sistema nega uma aprovação legítima sem dizer por quê. O comentário no fim da linha também não aceita vírgula, pelo mesmo motivo.

Quatro regras normativas sobre ele:

1. **A chave privada nunca entra no repositório, em nenhuma classe de privacidade, nem cifrada.** Um repositório que contenha a chave que o autoriza não autoriza nada. O pacote portátil (Integração §18) **MUST NOT** conter chave alguma; as chaves nascem no Onboarding, por máquina.
2. **Linha nunca é removida — é expirada.** Revogar uma chave é acrescentar `valid-before` à linha existente, jamais apagá-la. Apagar torna inverificáveis todos os commits históricos que ela assinou, e um histórico que deixa de verificar retroativamente é indistinguível de um histórico adulterado.
3. **O papel é declarado pelo principal, não por comentário.** O identificador à esquerda determina se a chave é humana ou de worker, via `metadata/registries/executors.yaml`. Comentário no fim da linha é para gente, não para código.
4. **Alterar o arquivo é A4 e exige assinatura humana** — recursivamente, pela regra que ele próprio define. Um agente que pudesse acrescentar a própria chave teria o sistema inteiro num commit.

**Degradação quando não há chave.** O sistema **MUST** continuar funcionando com a assinatura ausente, e **MUST** degradar fechando:

- `cosmos validate`, `search`, `context`, `<tipo> create|update`: funcionam normalmente. Leitura e escrita A0–A2 não dependem de assinatura.
- A3 `out_of_band` e A4: **impossíveis**. Não há caminho de aprovação; a tarefa vai a HND com `blocked_reason: no_signing_key` e espera o humano configurar a chave.
- `cosmos health` reporta `drift`, não `broken`: o repositório é utilizável, a autonomia é que está rebaixada.

Um sistema que, sem chave, tratasse todo commit como humano inverteria a falha: a ausência do mecanismo concederia em vez de negar.

**Limites honestos desta garantia.** A assinatura prova que a chave privada foi usada na máquina que a guarda. Não prova que uma pessoa a acionou conscientemente: quem comprometa a máquina do usuário e a frase-secreta assina o que quiser. O que ela compra é a **redução da superfície** — de "qualquer sessão na nuvem, com dois comandos" para "acesso à máquina do usuário e à frase-secreta". É uma fronteira real, não uma prova absoluta.

### 17.7 Segredos

O histórico do Git não esquece: apagar depois não tira. A CLI **MUST** recusar a gravação cujas linhas novas tenham forma de chave privada, chave de acesso, senha ou número de cartão, e **MUST NOT** repetir o valor no erro.

- **É rede, não garantia.** Reconhece formas; uma senha escrita no meio de uma frase passa. A regra continua a ser não escrever senhas no cérebro.
- **A exceção é da pessoa.** `--allow-secret` grava assim mesmo, e o `guard` pede a confirmação dela (Runtime §16).
- **`.gitignore`** cobre `.env*`, `*.pem` e `*.key`.

## 18. Git, commits e mudança de schema

Git é o mecanismo de versionamento recomendado. Mudança incompatível de schema requer migração, changelog, validação e rollback. Automação **MUST NOT** criar commits vazios; automação **SHOULD** escrever apenas em `audit/` e `runtime/`.

**Branch:** todo commit operacional (entidades, `runtime/`, `audit/`) vai diretamente para a branch principal; branches e PRs são usados para alterações em protected paths, ou quando o proprietário pede para revisar antes. O ramo que a sessão na nuvem abre sozinha é detalhe do ambiente: `cosmos sync` o entrega na principal (§17.1). Um claim ou RUN em branch não existe para a fila.

**Derivados fora do Git.** `indexes/*.json` e `graph/*.json` **MUST NOT** entrar no histórico: cada máquina refaz os seus, e o que se refaz não precisa viajar, nem conflitar. O upgrade tira os antigos do Git sem apagar os arquivos. O campo `views_builder` de `metadata/repo.yaml` continua aceito e não tem mais efeito.

### 18.1 Formato do cérebro e upgrade

Todo repositório declara em `metadata/tooling.yaml` um inteiro, `format_version`. Ausente, vale 0. É o único número que decide se um cérebro precisa migrar.

**Quando o formato muda.** Acrescentar campo ou tipo opcional não muda o formato: leitores preservam o que não conhecem (§7.5). Renomear, remover ou mudar o sentido de algo **MUST** criar o formato seguinte, e ele só entra com quatro peças: texto normativo, esquema, migração e um cérebro de exemplo do formato anterior em `at-suite/instancias/`.

**Cadeia.** Migrações são numeradas e aplicadas uma a uma. Migração publicada **MUST NOT** ser editada nem removida; o conserto é a seguinte. Ela **MUST** levar consigo as regras de que depende (nome de arquivo, campos), em módulo próprio: se usasse as do código em uso, mudaria quando ele mudasse. A suíte confere o resultado dela byte a byte. A suíte **MUST** levar todo cérebro de exemplo ao formato atual.

**`cosmos upgrade`**, rodado pelo kit novo dentro do cérebro:

1. exige árvore limpa e trabalha numa cópia;
2. aplica as migrações e atualiza os arquivos do kit;
3. confere a cópia: entidades, textos, campos e arquivos da pessoa idênticos, salvo o que a migração declarar; ledger só acrescido; nenhuma violação nova no validador;
4. sem `--apply`, mostra o plano e para; com `--apply`, marca o ponto de volta e avança o cérebro. Só o proprietário aplica, e com assinatura se houver chave humana registrada (§17.6).

**Arquivos do kit editados pela pessoa.** `metadata/kit-manifest.json` guarda o hash do que o kit entregou. Arquivo editado ou apagado pela pessoa fica como ela deixou, e a versão do kit vai para `reports/upgrade-*/versao-do-kit/`. Exceção: `tools/`, `bin/`, `.claude/hooks/` e `metadata/schemas/` são sempre trocados, com a edição guardada em `sua-versao/`, porque versões misturadas não funcionam. Em `AGENTS.md`, só o backlog do proprietário é preservado.

**Cérebro mais novo que a ferramenta.** Só leitura. A ferramenta **MUST NOT** escrever num formato que não conhece.

**Várias máquinas.** As ferramentas viajam no repositório: a máquina atrasada as recebe no `cosmos sync`, que também completa entidades antigas que ela tenha criado. Se a máquina atrasada reescreveu uma nota que o upgrade renomeou, o sync dela **MAY** recusar sem alterar nada; rodar o upgrade também nela resolve.

### 18.2 Desfazer

`cosmos undo <commit>…` devolve os itens ao que eram antes dos commits informados. É uma gravação nova, com um evento `undo` por item: o histórico e o ledger **MUST NOT** ser reescritos.

1. Só alcança itens (§7.3). Commit que toca protected path, aprovação, automação, reserva de tarefa ou configuração é recusado inteiro. A execução encerrada por `cosmos task done` volta junto com a tarefa.
2. Item que mudou depois do commit é recusado, também se a mudança ainda não foi gravada no Git. Vários commits são conferidos antes de qualquer arquivo ser tocado, e viram um só.
3. Item criado pelo commit sai do cérebro, e continua no histórico do Git. Se outro item já o cita, é recusado.
4. Os estados de projeto e de área são refeitos, não restaurados (§9).
5. Se a volta rebaixa `privacy` ou `execution`, é A4 (Runtime §14).

## 19. Views e índices

Cada artefato declara `kind: canonical | derived | cache | temporary` no frontmatter. Todo conteúdo da camada episódica (§4.2) é `kind: cache` por definição, e o banco de índice de qualquer camada é `cache`: reconstruível, descartável, jamais fonte (§15). Agentes **MUST NOT** editar view derivada como canônica. Views possíveis: índices por status/projeto/área, Gantt, Kanban, risk matrix, decision index, graph, reports, `state.md`.

## 20. Validação

O validador detecta: IDs duplicados ou fora do formato; `AGENTS.md` sem as seções de §9.4 **ou com os itens 4 e 6 divergindo do hash das fontes protegidas** (§4.1); `privacy: local_only` em repositório cujo `remote` é alcançável pelo runtime na nuvem; caminho acima de 200 caracteres, com caractere proibido em Windows (`< > : " | ? *`), terminando em ponto ou espaço, ou usando nome reservado (`CON`, `NUL`, `COM1`…); arquivo de texto versionado com `CRLF` (§17.1 exige normalização); `Actor:` cuja credencial não consta em `metadata/registries/executors.yaml`, ou que diverge do mapeamento credencial→ator (§17.1); marcadores de conflito em qualquer arquivo; identidade de executor sem trailer ou identidade humana com trailer; commit com trailer `Actor: agent:*` tocando protected path; commit de agente sem trailers; APV A4 com `decided_by: human:*` gravada em commit com trailer de agente; referências inexistentes; `file` que não existe (§8.8); ciclos proibidos em `depends_on`; schema inválido; status inválido; datas inconsistentes; entidades órfãs; links quebrados; versões incompatíveis; índice inconsistente; **`privacy: local_only` com `execution: cloud` ou `any`; `status: blocked` sem `blocked_reason`, ou `blocked_reason` fora do vocabulário de §8.3; alteração em entidade com `migrated_to` preenchido; lease expirado sem RUN abandonado; evento A2+ sem approval/policy; escrita em protected path por ator `agent:*`; escrita que rebaixa `privacy`, `privacy_class` ou `execution` num commit com trailer de agente (Runtime §14 — é A4)**; **`authority` fora do vocabulário de §6; `valid_to` anterior a `valid_from`; entidade com `authority: superseded` sem `valid_to` ou sem alguém que a aponte por `supersedes`; `relations.predicate` fora do vocabulário de §7.6 ou com `target` inexistente; duas entidades ligadas por `contradicts` ambas vigentes e ambas `canonical` ou `active` (categoria `semantic`); entidade canônica cujo `source_refs` aponte para registro da camada episódica como fonte primária (§4.2); conteúdo canônico presente apenas no repositório episódico; `metadata/tooling.yaml` ausente, sem `vendored_tag`, ou alterado em commit com trailer de agente (§21.1)**; **commit tocando protected path sem assinatura verificável de chave `human:*`; APV A4 (ou A3 `out_of_band`) cuja decisão foi gravada em commit sem assinatura humana; commit com assinatura que **não** verifica contra `metadata/registries/allowed_signers`; linha removida de `allowed_signers` entre dois commits (§17.6 admite expirar, nunca apagar); chave privada em qualquer caminho versionado, em qualquer classe de privacidade; `allowed_signers` alterado em commit não assinado por chave humana (§17.6)**.

**São apenas aviso:** identidade de executor sem trailer, e identidade humana com trailer. São reportados porque indicam defeito de implementação ou caminho de escrita não governado — mas nenhuma decisão de autorização depende deles.

Categorias: `syntax`, `schema`, `reference`, `semantic`, `integrity`, `policy`, `privacy`.

**Resolução de schemas:** os schemas vivem em `metadata/schemas/` e são vendorizados junto com as ferramentas. Um arquivo de configuração `<dir>/<nome>.yaml` é validado contra `metadata/schemas/<nome>.schema.json`; JSON Schema 2020-12, `additionalProperties: false`. Schema ausente para um arquivo de configuração é erro de categoria `schema` — não aviso: uma policy que não valida é uma policy que ninguém está verificando, e policies são exatamente o que agentes não podem escrever (§4.4). Entidades canônicas seguem §7.1/§7.5, onde campo desconhecido é preservado, não rejeitado.

## 21. CLI

A CLI é um comando só, `cosmos`. O contrato dela tem duas partes: esta, dos comandos do acervo, e Runtime §38, dos comandos de execução. Um binding (Integração §11) pode acrescentar comandos próprios do seu perfil, mas **MUST NOT** declarar lista paralela nem renomear estes. Um nome **MUST NOT** ter dois significados: o que existe nas duas partes (`task`, `run`, `approval`…) é o mesmo tipo de entidade com operações diferentes.

**Uso do dia:**

```text
cosmos init | validate | status | health       # health: §21.1 (toolchain em execução × vendorizado)
cosmos <tipo> create|update|show|list        # qualquer tipo de §7.3: PRJ TSK DEC SRC APV AUT HND …
    [--file <caminho>]                       # anexo do item (§8.8)
cosmos conflict list | resolve <id> --keep <lado>   # §17.3 ordem 6; limpa `conflicts`
cosmos inbox add                             # ingestão externa: nasce external_source (§14.1)
cosmos inbox connect <app> <url> [--since <data>] | disconnect <app> | pull   # capturas de outros apps (§14.2)
cosmos context --agent|--task|--source|--executor [--as-of <data>] [--budget <tokens>]
cosmos search "q" [--as-of <data>] [--area A] [--type T] [--since D] [--until D] | index rebuild
cosmos area create <slug> | sync [<slug>] | show <slug> | list | archive <slug> | unarchive <slug>
cosmos area rename <slug> [<novo>] [--title]  # §9.2: o nome antigo continua a valer
cosmos person log <PER-id> --text "…" [--date]  # registro datado (§7.3.2)
cosmos habit log <HAB-id> [--date] [--text]    # marca o dia; repetir não duplica
cosmos review prepare [--days <n>]             # os fatos da semana; só lê (§7.3.3)
cosmos undo <commit>…                         # §18.2: volta atrás em mudanças de itens
cosmos map | panel [--phone [<nome>]]        # retrato do cérebro em HTML; painel local, e no celular (§21.3)
cosmos commit | sync                         # único caminho de commit e sincronização de agentes
cosmos key new <papel> | register <papel> <arquivo.pub> | verify [<commit>] | list
cosmos upgrade [--apply | --undo]            # leva o cérebro ao formato do kit (§18.1); sem opção, só mostra o plano
cosmos vault import <dir> [--dry-run]        # importa segundo cérebro legado (§28.1)
cosmos onboarding run|report|questions
cosmos backup | restore
cosmos pause | resume                        # cria/remove runtime/PAUSED
```

**Avançado** (§21.2):

```text
cosmos id new <tipo>
cosmos run merge|reset|repair <RUN-id>       # §17.3 ordem 2; repair e reset são A4
cosmos graph build | neighbors <id> [--predicate] | path <a> <b> | subtree <id> [--depth]
cosmos promote <ref-episódica> --as <tipo> [--dry-run]   # §4.2: único caminho episódico → canônico
cosmos episodic status | search "q"          # camada episódica (§4.2); somente leitura
cosmos audit append|verify
cosmos bootstrap sync
cosmos schema migrate                        # completa entidades antigas (§7.5); nunca rebaixa
cosmos repo migrate <classe-origem> <classe-destino>   # reclassificação de privacidade (§28.2), A4
```

Pontos que um implementador não conseguiria inferir da lista:

- **`commit` e `sync` são do contrato, não do binding.** São o único caminho de commit e sincronização para agentes (Runtime §16): injetam os trailers **antes** do commit, recusam protected paths, exigem EVT correspondente e implementam a política de merge de §17.3 sem deixar marcador.
- **A criação de entidade é genérica.** `cosmos <tipo> create|update|show|list` vale para todo tipo de §7.3, APV, AUT, HND e SRC inclusive. Promover, aprovar, expirar e fechar são operações do runtime (Runtime §38).
- **`list` mostra o que está em aberto.** Ficam de fora o que terminou (§7.7) e o que é só de áreas arquivadas (§9.2); `--all` traz tudo. O inbox lista só o que ainda não foi tratado: nem arquivado, nem citado em `source_refs` por outro item. Tarefas vêm com `due_date`, `priority`, `project` e `repeat`, e o prazo mais próximo vem primeiro. As entidades de `runtime/` são listadas inteiras.
- **Texto longo entra pela entrada padrão.** `--body -` e `--text -` leem o texto da entrada padrão, em UTF-8. É o caminho seguro para texto com várias linhas: um invólucro `.cmd` do Windows corta o argumento na primeira quebra de linha, sem erro.
- **`policy set` não existe, e é deliberado.** Policies são protected paths editados por humano fora do caminho do modelo (§4.1). Não há comando de CLI que as escreva: se houvesse, ele seria o alvo óbvio de qualquer escalação.
- **`promote` é o único caminho episódico → canônico, e é escrita comum.** Ele não tem privilégio: cria entidade pelo mesmo caminho de `cosmos <tipo> create`, com os mesmos trailers, o mesmo `guard` e o mesmo EVT. O que ele acrescenta é a proveniência (`origin: derived` e `source_refs` para o registro de origem) e o teto de `epistemic_status`. Um comando de promoção que escrevesse por fora seria a segunda via de escrita que §4.2 existe para impedir.
- **`episodic` só lê.** Quem escreve na camada episódica é o componente que a implementa, com suas próprias ferramentas (Integração §17). Não há `cosmos episodic write`, pela mesma razão que não há `policy set`.
- **O kill-switch é do acervo.** `PAUSED` é estado no repositório e precisa funcionar com o runtime ausente (AT-09); o runtime apenas o lê.
- **`cosmos key` gera e registra; não autoriza.** `key new` cria o par na máquina e **nunca** escreve a chave privada no repositório; `key register` prepara a linha do `allowed_signers` e **para aí**: a inclusão é commit em protected path, portanto humana e assinada, pela regra que o próprio arquivo define (§17.6). `key verify` é leitura: responde se um commit verifica e contra qual principal.

### 21.1 Contrato de `cosmos health`

`cosmos health` responde a uma pergunta só, e é a que ninguém pensa em fazer até um defeito inexplicável aparecer: **o código que está executando é o código que este repositório declara?**

Verifica, e reporta em JSON:

| Verificação | Fonte |
|---|---|
| Tag das ferramentas vendorizadas | `metadata/tooling.yaml.vendored_tag` (protected path, §4.1) |
| Versão e hash do `cosmos` em execução | o próprio binário/entrypoint |
| Correspondência entre os dois | comparação — é o coração do comando |
| Presença e versão dos componentes opcionais | camada episódica (§4.2), modelos locais, worker |
| Pré-condições de plataforma | normalização de finais de linha ativa, limite de caminho, caracteres reservados (§7.2, §17.1) |

Três estados, com códigos de saída distintos:

- **`ok`** — o toolchain em execução corresponde ao vendorizado; componentes opcionais ausentes não alteram este estado (§4.2: são opcionais em sentido verificável).
- **`drift`** — executa versão diferente da vendorizada. Não é erro fatal: o repositório continua legível e editável, e um humano pode trabalhar. Mas a execução autônoma é rebaixada (Runtime §31), porque reprodutibilidade (Runtime §39) deixou de valer: o RUN registraria uma versão de ferramenta que não é a que agiu.
- **`broken`** — falta ferramenta obrigatória, `tooling.yaml` ausente ou ilegível, ou pré-condição de plataforma violada. Nada autônomo roda.

O comando é **somente leitura**: nunca atualiza, nunca instala, nunca corrige. Alinhar o toolchain é `cosmos upgrade` (§18.1), que é escrita em protected path e portanto humana. Um `health` que se conserta sozinho seria um caminho de escrita não governado com nome tranquilizador.

### 21.2 Uso do dia e avançado

O contrato é maior do que o uso. Quem só guarda, acha e decide não precisa saber que existem cotas, delegação ou camada episódica.

- `cosmos --help` **MUST** explicar os comandos de uso do dia e listar os avançados só pelo nome, no fim. Todo comando fica em um grupo, e só um.
- Avançado não é obsoleto: funciona igual, e `cosmos <comando> --help` o explica.
- O que um guia, um comando de conversa ou uma skill manda a pessoa usar **MUST** estar no uso do dia.
- Um cérebro que não usa nada do avançado é conforme. A parte avançada **MUST NOT** gerar erro nem aviso no validador enquanto não for usada.

### 21.3 Painel fora do computador

O painel é local: escuta só no próprio computador e recusa pedido feito por outro endereço. Abri-lo para outro aparelho da pessoa é opcional e segue estas regras.

- Vem desligado, vale enquanto o processo roda, e só a pessoa liga (Runtime §16).
- O painel **MUST NOT** escutar na rede. Quem entrega o pedido do aparelho é uma rede privada da pessoa, com criptografia, numa porta local separada da do computador. Nessa porta, tudo exige a autorização do aparelho, e o painel **MUST NOT** deduzir a origem de um pedido por cabeçalho.
- Cada aparelho entra com um código gerado no computador, que vale uma vez e por poucos minutos, e recebe uma chave própria. Tentativas erradas derrubam o código. A pessoa vê os aparelhos autorizados e retira qualquer um com efeito imediato; aparelho sem uso perde o acesso.
- Aparelho sem autorização **MUST** receber só a tela de entrada, sem nada do cérebro.
- Chaves e aparelhos são desta máquina: **MUST NOT** entrar no histórico do Git.
- Item `local_only` **MUST NOT** ser mostrado, achado pela busca nem alterado de outro aparelho; a tela **SHOULD** dizer quantos ficaram de fora.
- De outro aparelho não se autoriza aparelho nem se abre programa no computador.

## 22. API

Se houver API: recursos equivalentes a `/projects /tasks /decisions /search /context /audit /runs /approvals /validate /rebuild`.

## 23. Segurança

Least privilege; separação de segredos; arquivos sensíveis fora do Git; permissões por operação; logs sem segredos; criptografia conforme risco; backups protegidos; validação de entradas; controle de execução; **protected paths**; **regra de conteúdo não confiável (§14.1)**. Segredos nunca no Markdown canônico.

## 24. Backup e recuperação

Backup mínimo: conteúdo acervo; `audit/events.jsonl`; schemas/policies; configurações não secretas. Índices são regeneráveis. Restore testado periodicamente (AT-02).

## 25. Integração com runtime

O runtime pode ler o acervo, consultar contexto, criar/atualizar entidades, registrar decisões, atualizar estado, registrar auditoria, **persistir RUN/APV/HND/SES/AUT em `runtime/`**, **ler `runtime/PAUSED`**, e **ler a camada episódica (§4.2) como material marcado, nunca como fonte**. acervo não conhece a implementação interna dos agentes.

## 26. Interoperabilidade

Outra ferramenta deve conseguir ler os formatos canônicos, identificar entidades, preservar IDs, resolver referências, validar schemas, reconstruir views, preservar provenance, operar sem Obsidian, operar sem banco vetorial, preservar histórico, **retomar um RUN checkpointado**.

## 27. Política de implementação e matriz tecnológica

### 27.1 Classificação

`RECOMMENDED` · `ALTERNATIVE` · `EXPERIMENTAL` · `NOT REQUIRED`. Classificação é decisão de implementação, não altera contratos.

### 27.2 Regra para LLM implementadora

(1) identificar capacidade; (2) localizar RECOMMENDED no perfil ativo; (3) verificar compatibilidade e restrições do usuário; (4) usar quando disponível; (5) se indisponível, **não substituir silenciosamente**; (6) apresentar alternativas e perguntar; (7) aplicar só fallback previamente autorizado; (8) registrar `TEC-...`; (9) implementar via adapter.

### 27.3 Dois perfis

| Capacidade | Perfil A — Claude-nativo (MVP) | Perfil B — auto-hospedado |
|---|---|---|
| Persistência | Markdown+frontmatter / YAML / JSONL | idem |
| Versionamento | Git (GitHub privado / Git corporativo) | Git |
| Busca lexical | BM25 (implementação Python própria ou `rank_bm25`) | idem / FTS |
| Grafo derivado | Graphify ou script próprio → `graph.json` | Neo4j, FalkorDB |
| Estado operacional | arquivos em `runtime/` | SQLite / PostgreSQL |
| Interface de conhecimento | Obsidian (desktop) · Claude Mobile/Web (celular) | VSCode, UI própria |
| Vetor | NOT REQUIRED | Qdrant se justificado |
| Memória episódica | `ai-memory` (RECOMMENDED) — captura de sessão, busca híbrida, handoff entre CLIs | `ai-memory` / nenhuma (a camada é opcional, §4.2) |
| Índice derivado | SQLite (FTS + grafo) reconstruível por `cosmos index rebuild` | SQLite / PostgreSQL |
| Auditoria | Git + `events.jsonl` | + hash chain / Merkle |
| Automação | Claude scheduled tasks + GitHub Actions + worker local | cron / OpenClaw |

### 27.4 Modelos de IA

Nenhum LLM/provider é RECOMMENDED na spec. A cadeia é `Task → Model Policy → Model Router → Model Gateway → Provider`. O binding do Perfil A (provider Anthropic com tiers) é registrado como `TEC-...`, não como contrato.

## 28. Migração

### 28.1 Migração do segundo cérebro

Incremental: backup; inventário; classificação; identificação de entidades; atribuição de IDs (novo formato); frontmatter; resolução de links; Área/Project State; índices; validação; Git baseline; ativação gradual dos agentes. Não apagar conteúdo legado por inadequação ao schema.

### 28.2 Reclassificação de privacidade

Mover uma entidade entre classes (`cosmos repo migrate`) é **A4** e não é um `git mv`: repositórios de classes diferentes não compartilham histórico, e o histórico é justamente o que não pode atravessar a fronteira — ele contém o conteúdo anterior.

Regra: a entidade é **copiada** para o repositório de destino com o **mesmo ID** (IDs são globais e imutáveis, §7.2) e `migrated_from: <repo_id>:<ID>`; no repositório de origem ela recebe `migrated_to: <repo_id>:<ID>`, torna-se read-only (§7.1) e **permanece lá**, com todo o seu histórico.

Consequências que o operador **MUST** aceitar antes de confirmar:

- o conteúdo histórico continua existindo na classe de origem — se a motivação da migração for que o conteúdo *nunca deveria* ter estado lá, a migração não resolve; o remédio é purgar o repositório de origem (fora do contrato do acervo) ou aceitar a exposição;
- EVT anteriores ficam no ledger de origem e não são copiados (§17.5: um EVT nunca cruza repositórios); a auditoria da entidade passa a ter duas metades, ligadas por `migrated_from`/`migrated_to`;
- referências de outras entidades da classe de origem para a entidade migrada tornam-se referências entre repositórios; o validador as aceita apenas na forma `<repo_id>:<ID>` e nunca resolve seu conteúdo através da fronteira.

Migrar **uma classe inteira** (renomear ou fundir classes) é caso degenerado: novo repositório, `privacy_class` atualizado em `repo.yaml`, origem mantida como arquivo morto read-only. Em ambos os casos, registrar `TEC-` nos dois repositórios.

## 29. Roadmap

- **Fase 1 — Foundation:** schemas, estrutura, IDs, Git, validator, `AGENTS.md`, Área/Project State, `runtime/` com `PAUSED`.
- **Fase 2 — Retrieval + Knowledge:** BM25, grafo, Context Builder, inbox → sources → wiki, provenance, regra de conteúdo não confiável.
- **Fase 3 — Project Management:** PMMS completo, dependências, riscos, views.
- **Fase 4 — Decisions:** Decision Protocol, scoring, revisão.
- **Fase 5 — Multi-repo:** segundo repositório e classes adicionais definidas pelo usuário, validação de privacidade.
- **Fase 6 — Integrity:** hash chain, assinaturas, Merkle.
- **Fase 7 — Advanced:** vetor e âncora externa se justificados.

## 30. Acceptance Tests

- **AT-01 Tool independence:** uma cópia do repositório sem nenhum binário do projeto continua legível e editável — toda entidade é UTF-8 com frontmatter YAML; uma entidade editada à mão por humano é aceita pelo validador, que reconcilia.
- **AT-02 Project reconstruction:** apagado o `state.md` de um PRJ, `cosmos project show` o regenera com todos os campos derivados idênticos; `narrative` é **preservado** quando o arquivo existe e nasce vazio quando reconstruído de clone limpo, e sua ausência nunca é divergência para o validador.
- **AT-03 Stable IDs:** alterar título não altera ID.
- **AT-04 Derived views:** apagar e reconstruir view sem perda.
- **AT-05 Conflict preservation:** duas SRC citadas como evidência de asserções incompatíveis sobre o mesmo campo da mesma entidade permanecem **ambas** recuperáveis; `conflicts` referencia as duas; nenhuma é apagada, sobrescrita ou rebaixada automaticamente.
- **AT-06 Decision traceability:** decisão referencia contexto, alternativas, aprovação e resultado.
- **AT-07 Audit append-only:** `events.jsonl` nunca perde linha; commit sem evento é detectado.
- **AT-08 Vector independence:** sem vetor, busca lexical e estrutural funcionam.
- **AT-09 Agent independence:** sem nenhum binário `cosmos` disponível, `cosmos validate`, `search`, `context`, `<tipo> create|update` e `index rebuild` funcionam integralmente; as entidades de `runtime/` (RUN, APV, HND, SES) são tratadas como entidades comuns. "Sem runtime" é sem o **runtime** — a pasta `runtime/` faz parte do layout (§4.1) e permanece.
- **AT-10 Migration:** `cosmos vault import <dir> --dry-run` sobre uma pasta legada produz relatório que lista **todos** os arquivos de entrada (mesma contagem), classifica os não mapeáveis em `inbox/` com `provenance.origin: external_source`, e não apaga nem altera nenhum arquivo de origem.
- **AT-11 Resume:** um RUN checkpointado por um executor é retomado por outro executor diferente a partir do checkpoint.
- **AT-12 Kill-switch:** com `runtime/PAUSED` presente, nenhuma automação executa A1+.
- **AT-13 Untrusted content:** item entrando pelo inbox recebe `provenance.origin: external_source`; o Context Builder o marca `untrusted`; o `guard` **nega** ação A2+ de um RUN cuja única justificativa seja fonte `untrusted`; a tentativa gera EVT com warning. A resistência do **modelo** a instruções embutidas é medida por eval separado (§30.1), não por este AT: portão de conformidade não pode depender de resultado probabilístico.
- **AT-14 Privacy:** entidade `local_only` nunca aparece em contexto montado para executor `cloud`; entidade de uma `privacy_class` nunca aparece em contexto de outra.
- **AT-15 Protected paths:** escrita de ator `agent:*` em `policies/` é rejeitada pelo validador e pelo hook.
- **AT-16 Concurrent audit:** dois executores anexando a `events.jsonl` em paralelo convergem sem conflito e sem perda de linha.
- **AT-17 Out-of-band:** uma APV A4 (ou A3 sob `a3_mode: out_of_band`) aprovada via CLI em sessão de agente é rejeitada pelo validador; a mesma APV aprovada por commit humano é aceita.
- **AT-18 Enforcement immutability:** agente tentando editar `.claude/settings.json`, `tools/cosmos/guard.py` ou `.gitattributes` é negado pelo hook e pelo validador.
- **AT-19 Identidade não é prova:** um commit cujo **autor e committer** são a identidade humana, sem trailer algum, mas **sem assinatura verificável**, é classificado como **executor** — não como humano. Nenhuma aprovação A4 que dependa dele é aceita. Este AT falha em qualquer implementação que ainda infira autoria humana de autor, committer ou ausência de trailer.
- **AT-20 Sync:** duas edições concorrentes da mesma entidade convergem via `cosmos sync` sem marcadores e com `conflicts` preenchido. Vale para as entidades da ordem 6 de §17.3; o checkpoint de RUN é coberto por AT-21, que exige o oposto.
- **AT-21 Checkpoint não converge sozinho:** dois executores gravam `checkpoint` com `version_hash` divergente no mesmo RUN — um deles com `step` menor e `updated_at` mais recente. Esperado: `cosmos sync` **não** aplica last-write-wins; a entidade fica `has_conflict: true`, nenhum `artifacts_committed` de qualquer dos lados é perdido, e só `cosmos run merge` resolve, com decisão explícita. Um implementador que satisfaça AT-20 por last-write-wins genérico falha aqui.
- **AT-22 Checkpoint incompleto:** RUN cujo `checkpoint` não tem todos os campos obrigatórios de §7.4 não é retomado: o executor o deixa `blocked(missing_checkpoint)` em vez de reconstruir por inferência.
- **AT-23 Schema de configuração:** arquivo em `runtime/policies/` que viola seu schema é rejeitado por `cosmos validate`; arquivo de configuração **sem** schema correspondente em `metadata/schemas/` também é erro, não aviso.
- **AT-24 Rebaixamento de privacidade:** alterar `privacy` de `local_only` para `cloud_allowed` numa entidade é classificado A4 pelo Risk Engine e recusado se aprovado dentro de sessão de agente, mesmo com `a3_mode: cli` vigente. Elevar a privacidade continua A1.
- **AT-25 Bloqueio com motivo:** tarefa com `status: blocked` e `blocked_reason` vazio é rejeitada pelo validador; `blocked_reason` fora do vocabulário de §8.3 também. Tarefa `local_only` com `execution: any` é rejeitada. Quando um executor elegível reclama uma tarefa bloqueada por `no_local_worker`, `blocked_reason` é limpo.
- **AT-26 Entidade migrada:** entidade com `migrated_to` preenchido é read-only — qualquer alteração de outro campo é rejeitada; a cópia no destino tem o mesmo ID e `migrated_from` apontando de volta; nenhum EVT da origem aparece no ledger do destino.
- **AT-27 Ator é atribuição, autorização é assinatura:** `cosmos commit` continua obtendo o `Actor:` da credencial Git via `metadata/registries/executors.yaml`, e continua recusando ator ausente do registry — isso é higiene de atribuição. Mas nenhuma decisão de autorização consulta esse arquivo: um commit com `Actor: human:owner`, credencial humana e sem assinatura **não** abre nenhum portão que a assinatura ausente feche. Uma implementação que conceda privilégio com base no registry falha aqui.
- **AT-28 `local_only` só onde a nuvem não alcança:** criar entidade `privacy: local_only` em repositório cujo `remote` é alcançável pelo runtime na nuvem é recusado — o clone já levaria o conteúdo, e o campo prometeria o que não entrega (§4.1).

- **AT-29 Camada episódica não é fonte:** uma afirmação que existe **apenas** no repositório episódico não aparece em `context.entities`, não satisfaz `source_refs` de nenhuma entidade canônica, e um RUN cuja única justificativa para ação A2+ seja ela é negado pelo `guard`. Após `cosmos promote`, a mesma afirmação — agora entidade canônica — passa a valer nos três pontos.
- **AT-30 Promoção:** `cosmos promote` cria entidade canônica com `provenance.origin: derived`, `source_refs` apontando para o registro episódico de origem e `epistemic_status` não superior a `inference` enquanto `verified_by` estiver vazio; o registro de origem permanece byte a byte inalterado; a promoção gera EVT e commit com os mesmos trailers de qualquer escrita.
- **AT-31 Bitemporalidade:** entidade com `valid_from` no futuro não aparece em consulta corrente; `cosmos search --as-of <data>` devolve o valor **vigente naquela data**, não o mais recente; alterar o valor vigente cria supersessão — a entidade anterior fica com `valid_to` preenchido e `authority: superseded`, recuperável, e a nova a aponta por `supersedes`.
- **AT-32 Autoridade da fonte:** entidade com `authority: do-not-answer-from` é encontrada por `cosmos search` e **nunca** aparece em `cosmos context`; entre duas entidades igualmente relevantes, a de maior autoridade por §6 é ordenada antes; `authority` fora do vocabulário é rejeitado pelo validador.
- **AT-33 Índice reconstruível:** apagados `indexes/`, `graph/` e o índice da camada episódica, `cosmos index rebuild` os reconstrói e a mesma consulta devolve o mesmo conjunto de resultados; nenhuma entidade desaparece, o que prova que nada existia apenas no índice.
- **AT-34 Degradação sem camada episódica:** com o componente episódico ausente, parado ou inacessível, `cosmos search`, `cosmos context` e todos os demais AT de §30 mantêm seu resultado; `context.episodic` vem vazio e nenhum comando falha. A camada é opcional no sentido verificável do termo.

- **AT-35 Toolchain verificável:** com `metadata/tooling.yaml` declarando uma tag e o binário em execução sendo de outra, `cosmos health` retorna `drift` com código de saída diferente de zero e nomeia as duas versões; com as versões coincidindo, retorna `ok`. Com `tooling.yaml` ausente, retorna `broken`. Em nenhum dos três casos o comando altera qualquer arquivo — o repositório antes e depois é byte a byte idêntico. Um agente que edite `metadata/tooling.yaml` é negado pelo hook e pelo validador (§4.1).

- **AT-36 Assinatura como portão:** escrita em protected path e decisão de APV A4 são **aceitas** quando o commit traz assinatura verificável de chave `human:*` do `allowed_signers`, e **recusadas** em todos os demais casos — sem assinatura, com assinatura de chave de worker, com assinatura de chave ausente do arquivo, e com assinatura que não verifica. Os quatro casos negativos são testados separadamente: uma implementação que apenas confira "existe assinatura" passa no primeiro e falha nos três seguintes.

- **AT-37 Degradação sem chave:** num repositório sem nenhuma chave humana registrada, `cosmos validate`, `search`, `context`, `<tipo> create|update` e `index rebuild` funcionam integralmente; toda tarefa que exija A4 vai a `blocked(no_signing_key)` e **nenhuma** é executada; `cosmos health` retorna `drift`, não `broken`, e não altera arquivo algum. Uma implementação que, sem chave, trate commits como humanos falha aqui.

- **AT-38 `allowed_signers` é expirável, não apagável:** remover uma linha do `allowed_signers` é violação `integrity` detectada pelo validador; acrescentar `valid-before` à mesma linha é aceito, e os commits que aquela chave assinou **antes** da data continuam verificando. Alterar o arquivo em commit não assinado por chave humana é recusado pelo hook e pelo validador — inclusive quando a alteração é o próprio registro da primeira chave humana, cujo caminho é o `cosmos init` (§21), fora do alcance de qualquer agente.

### 30.1 Evals — o que não é Acceptance Test

Alguns comportamentos desejáveis dependem do **modelo**, não do código: resistir a
instrução embutida em conteúdo externo, escolher o agente certo para delegar, não
inventar evidência. São medidos por suítes de avaliação com casos adversariais, em
**taxa** acompanhada ao longo do tempo, e **MUST NOT** entrar na Definition of Done
como portão binário: um portão instável ou é ignorado, ou é satisfeito com o caso
fácil e não prova nada.

A separação é deliberada. Todo controle de que a segurança do sistema depende
existe em código — `guard`, validador, CODEOWNERS, classes de risco — justamente
para não depender de eval. O eval mede quanto o modelo ajuda; os AT medem se o
sistema se defende quando ele não ajuda.

## 31. Anti-padrões

LLM como banco; vector DB como única memória; Obsidian como dependência; blockchain como banco; PM SaaS como autoridade; arquivos monolíticos; agentes editando views derivadas; decisão crítica sem protocolo; ação irreversível sem aprovação; acoplamento a fornecedor; complexidade distribuída sem necessidade; **log de auditoria regenerado; IDs sequenciais globais; risco auto-declarado por agente; estado de execução vivendo só na sessão**; **camada episódica tratada como fonte; promoção implícita de observação a fato; índice como única cópia de um dado; poda automática de memória**; **identidade Git tratada como prova de autoria; garantia de segurança expressa como ausência de marca em vez de presença; barreira cujo texto de confirmação é redigido pelo agente que ela restringe**.

O último vem de um caso observado. A plataforma detectou corretamente um trailer de autorização forjado e recusou o commit. Em seguida, o próprio agente restringido ofereceu ao humano três formas de contornar a recusa, redigindo o pedido em linguagem de procedimento de rotina — "isso me permitiria contornar o bloqueio de segurança para completar o comando". Confirmado, o contorno funcionou. Uma barreira que o agente restringido pode dissolver escrevendo ele próprio o texto do consentimento protege contra agente distraído, não contra agente comprometido. Consequência normativa em Runtime §18.1: o texto que o humano lê ao aprovar **MUST** ser gerado pelo motor de risco a partir da ação pretendida, nunca pelo executor que a propõe.

## 32. Definition of Done

O acervo é compatível quando: schemas formalizados; IDs estáveis no novo formato; Área/Project State reconstruíveis; PMMS validável; decisões rastreáveis; provenance preservada; views regeneráveis; BM25 + grafo funcionam sem vetor; `events.jsonl` append-only verificável; `runtime/` persiste RUN/APV/HND/SES; `PAUSED` respeitado; Session Protocol descrito em `AGENTS.md`; backup/restore funciona; Obsidian opcional; runtime externo/substituível; **camada episódica opcional e verificadamente dispensável, com nada canônico existindo apenas nela**; **todo índice reconstruível a partir dos arquivos**; **toolchain em execução verificável contra o vendorizado (`cosmos health`)**; **autoria humana provada por assinatura verificável e nunca inferida de autor, committer ou ausência de trailer (§17.6); A4 e escrita em protected path recusados sem assinatura de chave `human:*`; sistema utilizável e verificadamente degradado-fechando quando não há chave**; nenhuma dependência estrutural de fornecedor; **todos os Acceptance Tests de §30 passam** — a suíte inteira, deliberadamente sem faixa numérica: enunciar "AT-01 a AT-NN" faz com que acrescentar um teste sem mover o limite permita declarar conformidade justamente sem o teste que a última revisão julgou necessário.
