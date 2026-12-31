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
| Zen | O próximo assunto e a captura |
| Minimal (padrão) | Busca e tudo o que está em aberto, por urgência; as tarefas, por prazo |
| Pro | Busca, filtros por área, tipo e situação, lista por dia, mapa e detalhes |

No mapa, cada área é um território e os itens dela ficam dentro. A área se lê pela posição e pelo
nome, não por cor. Atalhos: `/` busca, `c` captura, `m` mapa, `Esc` volta.

## O que lê

- As entidades (`.md` com ID) e `areas/*/state.md`. De `runtime/`, só aprovações e automações.
- Item sem área herda a do projeto. Item do inbox citado em `source_refs` conta como processado.
- Ligações vêm de `[[ID]]` e de IDs no texto, de `relations`, `source_refs`, `project` e `parent_task`.
- Arquivo com cabeçalho quebrado aparece em Saúde do cérebro, em vez de sumir.

Nada é guardado em disco, então o painel não tem dados próprios para migrar. Campo desconhecido é
ignorado e campo ausente tem padrão.

## O que grava

Só a captura, por `cosmos inbox add`. Para editar, use Abrir arquivo ou a CLI.

## Segurança

Escuta em `127.0.0.1`, recusa `Host` e `Origin` de fora e só abre arquivos que ele mesmo listou.
O texto das notas nunca é interpretado como HTML, e imagens remotas não são carregadas.

## Desenvolvimento

`python -m pytest TOOLING/tests/test_painel.py`, na raiz do kit. O `cosmos init` copia esta pasta
para `tools/painel` de cada cérebro.

## Licenças de terceiros

Ícones [Lucide](https://lucide.dev) 1.96, ISC e MIT: `pagina/licenca-lucide.txt`. Não há outra
dependência na página.
