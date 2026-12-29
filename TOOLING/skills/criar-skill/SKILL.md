---
name: criar-skill
description: Transforma em skill um processo que a pessoa já repete, com uma conversa curta, um rascunho e um teste real. Use quando ela disser "transforma isso em skill", "quero que isso seja sempre feito assim" ou "cria uma skill para isso".
---

# Criar uma skill

A skill nasce como **proposta** em `resources/skills-propostas/<nome>/SKILL.md`. Só a pessoa a ativa, porque uma skill vale para todas as conversas futuras e `.claude/` é protegido (Acervo §4.1).

## 1. Vale uma skill?

Procure ocorrências anteriores com `bin/cosmos search "<processo>"` e pergunte com que frequência acontece. Se for a primeira vez, sugira esperar: ainda não se sabe o que é fixo e o que varia. Registre com `bin/cosmos inbox add --text "Possível skill: <processo>"`. Se a pessoa quiser seguir mesmo assim, siga.

Veja também se uma skill em `.claude/skills/` já cobre o pedido. Nesse caso, proponha ajustá-la.

## 2. Entenda o processo

Peça um exemplo recente e pergunte, uma coisa por vez, só o que o exemplo não responder:

- O que dispara o processo, e o que ela tem em mãos nessa hora?
- Como é um resultado bom? Peça um, se existir.
- O que ela costuma corrigir no resultado?
- O que nunca pode acontecer, e o que exige o ok dela?

## 3. Escreva a proposta

```markdown
---
name: nome-curto-com-hifens
description: O que faz, em uma frase. Use quando a pessoa disser "<frase real>" ou "<outra frase real>".
---

# Nome

## Entrada
O que precisa existir antes de começar, e o que perguntar se faltar.

## Passos
1. Ação, com o sinal de que deu certo.

## Limites
O que não fazer e o que depende de aprovação.
```

- A `description` decide quando a skill é usada: escreva nela as palavras da pessoa.
- As correções que ela contou viram regras nos passos ou nos limites.
- Comandos do cérebro são sempre `bin/cosmos ...`; o guard recusa `python`.
- Se o resultado for um texto em nome dela, mande consultar a nota "Meu jeito de escrever".
- Não inclua senhas nem dados de terceiros.

## 4. Teste

Use um caso verdadeiro e siga apenas o que está no arquivo. Mostre o resultado, pergunte o que mudar, corrija o arquivo e repita até ela aprovar.

## 5. Entregue

Diga onde está a proposta e passe os comandos para **ela** rodar. O `!` executa no terminal dela:

```
! cp -r resources/skills-propostas/<nome> .claude/skills/<nome>
! bin/cosmos commit -m "ativa a skill <nome>"
```

No PowerShell, a cópia é `Copy-Item -Recurse resources\skills-propostas\<nome> .claude\skills\<nome>`.

A skill passa a valer na próxima sessão. Termine com a frase que a aciona.
