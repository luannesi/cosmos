"""Guard: a linha inteira, o Git do dia a dia e os PRs (Runtime §16)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.cosmos.guarda import avaliar_comando, caminho_do_git_bash, a_confirmar, envia, resumo  # noqa: E402

RAIZ = Path(__file__).resolve().parent


def passa(linha: str, **kw) -> bool:
    return avaliar_comando([linha], raiz=RAIZ, repositorio="dona/cerebro", **kw)[0]


@pytest.mark.parametrize("linha", [
    "git switch -c claude/nota", "git switch main", "git switch -", "git checkout -b x origin/main",
    "git branch", "git branch -a", "git branch nova", "git fetch origin main", "git pull --ff-only",
    "git merge --ff-only origin/main", "git push", "git push -u origin claude/nota",
    "git push origin HEAD:main", "git --no-pager log -3", "git diff -- wiki",
    'gh pr create --title "Nova área" --body "a > b; c"', "gh pr view 3", "gh pr list --state open",
    "gh api repos/dona/cerebro/pulls -f title=x -f head=claude/nota -f base=main",
    "gh api repos/{owner}/{repo}/pulls/3 --jq '.title'",
    "gh api 'repos/dona/cerebro/pulls?state=open&per_page=5'",
    "gh api -X PATCH repos/dona/cerebro/pulls/3 -f title=y",
    "gh pr create -t x -b \"$(cat <<'FIM'\numa > outra; `x`\nFIM\n)\"",
    f"cd '{RAIZ.as_posix()}' && bin/cosmos sync", f'cd "{RAIZ}" && bin/cosmos commit -m x && git push',
    'bin/cosmos note create --title "a > b; rm -rf x && y" --body \'$(z)\'',
    "bin/cosmos note list 2>&1 | head -5", "bin/cosmos status 2>/dev/null",
    "bin/cosmos note create --title x --body - <<'FIM'\nlinha; rm -rf x\n`crase` > $(y)\nFIM",
    "bin/cosmos note create \\\n  --title x", "ls # comentário; rm x", "pwd",
])
def test_permite(linha):
    permitido, motivo = avaliar_comando([linha], raiz=RAIZ, repositorio="dona/cerebro")
    assert permitido, motivo


@pytest.mark.parametrize("linha", [
    # o começo da linha não abre caminho para o resto
    "ls; rm -rf inbox", "ls && rm x", "ls\nrm x", "ls & rm x", "cat a | python x.py", "ls || rm x",
    'echo "$(rm x)"', "echo `rm x`", "ls $(rm x)", "echo <(rm x)", "(rm x)", "{ rm x; }",
    "echo $(ls; rm x)", "bin/cosmos sync; X=1 rm x", "ls 'a' \"b\"; rm x", "$X y", "r''m x",
    "bin/cosmos note create --body - <<'FIM'\nx\nFIM\nrm x",
    "bin/cosmos note create --body - <<FIM\n$(rm x)\nFIM",
    "echo \"a\\\"; rm x", "ls 'sem fim", "echo $'a\\'; rm x'", "",
    # escrita e execução
    "ls > a.md", "ls >> a.md", "ls &> a.md", "ls 2> a.md", "ls >| a", "ls <> a", "ls >& a",
    "find . -delete", "find . -exec rm {} +", "rg --pre x y", "git log --output=a", "git diff --outp=a",
    "git -c core.pager=x log", "git -C /tmp log", "cd /tmp && bin/cosmos sync", "cd inbox && bin/cosmos x",
    "/tmp/bin/cosmos sync", "tools/bin/cosmos sync",
    # Git que perde trabalho ou sai do repositório
    "git push -f", "git push --force-with-lease", "git push --forc origin x", "git push origin +main",
    "git push origin :main", "git push origin --delete x", "git push -d origin x", "git push --mirror",
    "git push -uf origin x", "git push outro main", "git push https://example.invalid/a main",
    'git push origin "$X"', "git push {origin,--force}", "git push --receive-pack=x origin",
    "git fetch origin main:main", "git fetch --upload-pack=x origin", "git fetch https://example.invalid/a",
    "git pull", "git merge origin/main", "git checkout wiki", "git checkout -- a", "git switch -f main",
    "git switch -C main", "git switch --discard-changes main", "git branch -D x", "git branch -f x y",
    "git branch -m x", "git reset --hard", "git stash", "git tag x", "git config a b", "git commit -m x",
    "git remote add x y", "git worktree add x", "git",
    # GitHub: só o próprio repositório, sem merge
    "gh pr merge 1", "gh pr close 1", "gh repo delete", "gh auth token", "gh",
    "gh pr create -R outra/coisa -t x", "gh pr create --repo=outra/coisa", "gh pr create -dR outra/x",
    'gh pr create -t --body "$(echo --repo=outra/x)"', "gh pr create -t $X",
    "gh api user", "gh api graphql -f query=x", "gh api repos/outra/coisa/pulls",
    "gh api -X PUT repos/dona/cerebro/pulls/1/merge", "gh api -XDELETE repos/dona/cerebro/git/refs/heads/x",
    "gh api repos/dona/cerebro/contents/AGENTS.md -f content=x", "gh api repos/dona/cerebro/pulls/1/../../merges -f a=b",
    "gh api repos/dona/cerebro/pulls -H 'X-HTTP-Method-Override: DELETE'",
    "gh api --hostname example.invalid repos/dona/cerebro/pulls",
])
def test_nega(linha):
    permitido, motivo = avaliar_comando([linha], raiz=RAIZ, repositorio="dona/cerebro")
    assert not permitido and motivo.startswith("fora da allowlist")


@pytest.mark.parametrize("linha,pr", [
    ("gh pr merge 7", 7), ("gh pr merge 7 --squash -t 'x'", 7),
    ("gh api -X PUT repos/dona/cerebro/pulls/7/merge -f merge_method=squash", 7),
    ("gh api --method=PUT repos/{owner}/{repo}/pulls/7/merge", 7),
    # acompanhado, sem número, em outro repositório ou pulando a revisão: nem pergunta
    ("ls; gh pr merge 7", None), ("gh pr merge 7 && gh pr merge 8", None), ("gh pr merge", None),
    ("gh pr merge ramo", None), ("gh pr merge 7 --admin", None), ("gh pr merge 7 --auto", None),
    ("gh pr merge 7 -d", None), ("gh pr merge 7 -R outra/coisa", None), ("gh pr merge $X", None),
    ("gh api -X PUT repos/outra/coisa/pulls/7/merge", None), ("gh pr view 7", None),
])
def test_merge_depende_de_uma_pessoa(linha, pr):
    pedido = a_confirmar([linha], "dona/cerebro")
    assert (int(str(pedido)) if pedido else None) == pr
    if pr or "merge" in linha:
        assert not passa(linha), "sem pessoa para confirmar, é negado"


def test_powershell_tem_as_proprias_aspas():
    assert passa(r"bin\cosmos.cmd note list 2>$null", powershell=True)
    assert passa("bin/cosmos note create --title 'a > b'", powershell=True)
    for linha in ('echo "a\\"; rm x', "ls “a”; rm x", 'echo "a”; rm x; “b"', "ls --% ' | rm x '",
                  'ls <# " #>; rm x #"', "ls `; rm x", "ls | % { rm x }", "ls > a"):
        assert not passa(linha, powershell=True), linha


def test_lista_do_worker_preserva_os_argumentos():
    assert avaliar_comando(["cosmos", "note", "create", "--title", "a > b; rm x"])[0]
    assert not avaliar_comando(["ls", "&&", "rm", "x"])[0]


def test_envia_e_resumo():
    assert envia(["ls && git push origin x"]) and envia(["git", "push"])
    assert not envia(["git status"]) and not envia(['echo "git push"'])
    assert resumo(["bin/cosmos note create --title segredo"]) == "cosmos note create"
    assert resumo(["gh pr create --title segredo"]) == "gh pr create"


def test_cd_no_git_bash_do_windows():
    assert caminho_do_git_bash("/d/meu/cerebro") == "d:/meu/cerebro"
    assert caminho_do_git_bash("/dados/cerebro") == "/dados/cerebro"
    if sys.platform == "win32":
        assert passa(f"cd '/{RAIZ.drive[0].lower()}{RAIZ.as_posix()[2:]}' && bin/cosmos sync")
