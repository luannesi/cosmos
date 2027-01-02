# Painel do COSMOS

Mostra o cérebro no navegador: o que está em aberto, o mapa das áreas da vida, os detalhes de cada
item e a saúde do conjunto. Roda só neste computador e não instala nada além do que a CLI já usa.

```
bin/cosmos panel
```

Abre `http://127.0.0.1:5220`, ou a próxima porta livre. `--port N` fixa a porta, `--no-open` não
abre o navegador. Ctrl+C encerra.

## Modos

A troca fica em Ajustes e não apaga nada.

| Modo | Tela inicial |
|---|---|
| Zen | Um assunto no centro, para concluir ou adiar, e em volta um traço por pendência de hoje; o que foi concluído fica em verde |
| Minimal (padrão) | Busca e tudo o que está em aberto, por urgência; as tarefas, por prazo. Lista longa começa com cinco. Em tela larga, em duas colunas |
| Pro | Busca, filtros por situação, tipo e área, lista, mapa e detalhes, e o Cockpit |

Em todos, o círculo ao lado de uma tarefa a conclui, e o de um hábito marca o dia. Os detalhes de uma
tarefa deixam trocar situação, prazo, prioridade e área. A Triagem mostra uma captura por vez, que vira
tarefa, nota ou fonte, ou é arquivada. Toda ação oferece Desfazer.

No mapa, cada área é uma fatia do disco, e quanto mais perto do centro, mais recente o último
movimento. A cor e a forma dizem a situação, nunca a área: triângulo vermelho é atrasado, losango
âmbar é para hoje, azul é em aberto. No celular, com o disco inteiro na tela, o toque escolhe a
área; depois de aproximar, escolhe o item.

O Cockpit começa pelo que pede ação, cada aviso com o botão que o resolve; depois vêm o dia, os focos da
semana, as rotinas e os hábitos. Áreas da vida, reuniões, decisões e verificações em ordem ficam recolhidas no fim.
Abre pelo ícone do Pro ou por Ajustes.

Uma tarefa com prazo pode se repetir: ao concluir, a próxima já nasce. Os focos saem da última revisão,
feita com `/semana`. Num cérebro novo, três primeiros passos aparecem até serem feitos. No Zen e no
Minimal, um lembrete avisa quando há mais de três dias sem cópia fora do computador.

Atalhos: `/` busca, `c` captura, `m` mapa, `Esc` volta.

## O que lê

- As entidades (`.md` com ID) e `areas/*/state.md`. De `runtime/`, só aprovações e automações.
- Item sem área herda a do projeto. Item do inbox citado em `source_refs` conta como processado.
- Ligações vêm de `[[ID]]` e de IDs no texto, de `relations`, `source_refs`, `project` e `parent_task`.
- Arquivo com cabeçalho quebrado aparece em Saúde do cérebro, no Cockpit, em vez de sumir.

Nada é guardado em disco, então o painel não tem dados próprios para migrar. Campo desconhecido é
ignorado e campo ausente tem padrão.

## O que grava

Tudo passa pela CLI do cérebro, com o mesmo registro e o mesmo histórico de sempre:

| Na página | Comando |
|---|---|
| Capturar | `cosmos inbox add` |
| Criar tarefa | `cosmos task create` |
| Concluir | `cosmos task done` |
| Trocar prazo, repetição, situação, prioridade ou área | `cosmos <tipo> update` |
| Marcar hábito | `cosmos habit log` |
| Aceitar ou recusar o que uma rotina propôs | `cosmos run accept`, `cosmos run decline` |
| Triagem | `cosmos <tipo> create --source-refs`, e a captura é arquivada |
| Gravar agora | `cosmos commit` |
| Sincronizar | `cosmos sync` |
| Desfazer | `cosmos undo` |

Edições feitas num editor e ainda não gravadas no Git vão antes, num commit próprio, para que Desfazer
não as leve junto. Se o item mudou depois da ação, Desfazer recusa. Para mudar o texto, use Abrir
arquivo ou a CLI.

## Segurança

Escuta em `127.0.0.1`, recusa `Host` e `Origin` de fora e só abre arquivos que ele mesmo listou.
A página pede ações pelo nome, nunca um comando, e só desfaz o que este painel fez desde que abriu.
O texto das notas nunca é interpretado como HTML, e imagens remotas não são carregadas.

### No celular

Com `--phone`, uma segunda porta, 5219, também só em `127.0.0.1`, recebe o que a rede privada da pessoa
entrega. Nela, sem a chave do aparelho só existe a tela que pede o código (`acesso.py`). Aparelhos ficam em
`.git/cosmos-celular.json`, só com o resumo da chave. Item `local_only` não sai do computador. O passo a passo
está em `/celular` e em `GUIDES/painel-celular.md`; as regras, em Acervo §21.3.

## Desenvolvimento

`python -m pytest TOOLING/tests -k painel`, na raiz do kit. O `cosmos init` copia esta pasta
para `tools/painel` de cada cérebro.

## Licenças de terceiros

Ícones [Lucide](https://lucide.dev) 1.96, ISC e MIT: `pagina/licenca-lucide.txt`. Não há outra
dependência na página.
