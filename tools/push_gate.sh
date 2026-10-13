#!/usr/bin/env bash
# THE PUSH SEQUENCE, IN ORDER, AS A TRACKED TOOL.
#
# Usage:
#   tools/push_gate.sh --prepare
#       fetch, rebase onto origin/main, report WHAT THE REBASE BROUGHT, and print the
#       tree id a receipt must be taken on. It does NOT push.
#
#   tools/push_gate.sh --push <receipted-tree-id>
#       a CODE push: assert the tree is still the receipted one, assert origin has not
#       moved, push, then verify ancestry AT ORIGIN after the push.
#
#   tools/push_gate.sh --push-docs-union <receipted-tree-id>
#       the DOCS-ONLY UNION route, the one case where a receipt survives a rebase:
#       the incoming span must be docs-only with no read dependency, and every CODE
#       SUBTREE must be byte-identical to the receipted tree.
#
#   tools/push_gate.sh --push-docs
#       a pure docs-only push with no receipt at all: the OUTGOING span must itself be
#       docs-only with no read dependency.
#
# **WHY THIS FILE IS TRACKED.** It replaces two scripts that lived in a session
# scratchpad under `/tmp` and DID NOT SURVIVE A REBOOT (2026-10-08), while
# `tools/four_gates.sh` did because it had been ruled tracked two days earlier. Those
# scripts existed because the sequence had been assembled WRONGLY BY HAND TWICE in one
# day -- `union_check <base> <head> && git push` with no rebase between answers about a
# union the push would not create, and git's non-fast-forward rejection was then the
# only gate (CLAUDE.md, both boxes, 2026-09-28). A gate that lives in /tmp is not a gate.
#
# **EVERY CHECK IS AN ASSERTION, NEVER A PRINTED LISTING.** A printed listing of the
# incoming files above a push that runs anyway is the fault this repo has paid for on
# both boxes; `union_check` is run as its OWN call and its exit code is read on the next
# line, and the tree comparison exits non-zero rather than narrating.
#
# **AND EVERY OUTCOME IS READ FROM THE RESULT, never from the exit of the command that
# was supposed to produce it**: `git push --quiet | tail` once printed "push exit 0" on a
# push rejected as 3 behind. The last thing this script does is
# `git merge-base --is-ancestor HEAD origin/main` after a fresh fetch.
set -uo pipefail

#: THE REPO ROOT IS DERIVED FROM THIS FILE AND ASSERTED, never spelled: the two boxes do
#: not spell `~/Repos` the same way, and `check_live.py:25` hardcoded one of them and had
#: therefore never run on the other (CLAUDE.md, 2026-10-03). `$PUSH_GATE_REPO` overrides
#: it for a worktree or a test fixture.
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO=${PUSH_GATE_REPO:-$(cd -- "$HERE/.." && pwd -P)}
#: ASKED OF GIT, never of `.git`: this was `test -d "$REPO/.git"`, and in a
#: WORKTREE `.git` is a FILE (a `gitdir:` pointer), so the gate exited 2 in the
#: one kind of tree every union receipt is taken in (CLAUDE.md puts an agent
#: editing brain/, perception/, body/, mind/ or tests/ in one). `-e` would pass
#: on a stray file of that name; the TOPLEVEL compared against $REPO keeps the
#: other half of `-d`, that $REPO is the ROOT and not merely inside a repo.
#: Asked with `git -C`, because the `cd "$REPO"` is still two lines below.
REPO_TOP=$(git -C "$REPO" rev-parse --show-toplevel 2>/dev/null)
test -n "$REPO_TOP" && test "$REPO_TOP" = "$(cd -- "$REPO" && pwd -P)" || {
  echo "not a git repo: $REPO"; exit 2; }
test -f "$REPO/tools/union_check.py" || { echo "no union_check.py under $REPO/tools"; exit 2; }
cd "$REPO" || exit 2

#: The subtrees a receipt certifies. A docs-only rebase legitimately moves the TREE ID,
#: so "the tree matches" becomes "every code subtree matches", compared by TREE HASH --
#: which is a recursive content comparison, where a path listing would compare names.
CODE_SUBTREES=(brain mind perception body tests tools deploy prompts Makefile pyproject.toml uv.lock)

say() { printf '%s\n' "$*"; }

tree_now() { git rev-parse HEAD^{tree}; }

assert_clean() {
  local n
  n=$(git status --porcelain | wc -l)
  test "$n" -eq 0 || { say "TREE DIRTY ($n lines) -- a push is a claim about a clean tree"; exit 4; }
}

#: `union_check` as its OWN call, exit read on the next line. 0 docs-only, 3 code
#: arrived, 4 a read dependency, 2 a population too small to trust.
union_verdict() {
  PYTHONPATH= python3 tools/union_check.py "$1" "$2"
  return $?
}

assert_code_subtrees_match() {
  local want="$1" bad=0 a b sub
  for sub in "${CODE_SUBTREES[@]}"; do
    a=$(git rev-parse "$want:$sub" 2>/dev/null || echo ABSENT-IN-RECEIPTED)
    b=$(git rev-parse "HEAD:$sub" 2>/dev/null || echo ABSENT-NOW)
    if [ "$a" = "$b" ]; then
      say "  same    $sub"
    else
      say "  DIFFERS $sub  receipted=$a now=$b"
      bad=$((bad + 1))
    fi
  done
  test "$bad" -eq 0 || { say "REFUSING: $bad code subtree(s) moved since the receipt"; exit 6; }
}

#: THE OUTCOME, after a fresh fetch. Never the push's own exit through a pipe.
verify_at_origin() {
  git fetch --quiet origin
  if git merge-base --is-ancestor HEAD origin/main; then
    say "ON ORIGIN $(git rev-parse HEAD)  tree $(tree_now)  at $(date -u +%FT%TZ)"
  else
    say "NOT ON ORIGIN -- the push reported success and the ref does not contain it"
    exit 9
  fi
}

do_prepare() {
  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
  local before mb
  before=$(git rev-parse HEAD)
  git pull --rebase --quiet origin main || { say "REBASE FAILED (conflict or dirty tree)"; exit 3; }
  assert_clean
  mb=$(git merge-base "$before" origin/main)
  say "local-before   $before"
  say "origin/main    $(git rev-parse origin/main)"
  say "merge-base     $mb"
  union_verdict "$mb" origin/main
  say "incoming verdict $? (0 docs-only, 3 CODE ARRIVED -> receipt AFTER this rebase, 4 a read dependency, 2 population)"
  say "RECEIPT-TREE   $(tree_now)"
  say "RECEIPT-HEAD   $(git rev-parse HEAD)"
  say "outgoing commits:"
  git log --oneline "$(git rev-parse origin/main)..HEAD" | sed 's/^/  /'
}

do_push() {
  local want="${1:-}" have
  test -n "$want" || { say "usage: $0 --push <receipted-tree-id>"; exit 2; }
  assert_clean
  have=$(tree_now)
  #: ASSERTED EQUAL, not printed beside. A step line that prints two hashes and pushes
  #: anyway is the printed-listing fault.
  test "$have" = "$want" || {
    say "REFUSING: the tree has moved since the receipt. receipted $want, now $have"; exit 4; }
  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
  git merge-base --is-ancestor origin/main HEAD || {
    say "REFUSING: origin/main is not an ancestor of HEAD -- it moved; re-prepare and re-receipt"
    exit 5; }
  git push --quiet origin HEAD:main || { say "PUSH REJECTED"; exit 8; }
  verify_at_origin
}

do_push_docs_union() {
  local want="${1:-}" mb inc
  test -n "$want" || { say "usage: $0 --push-docs-union <receipted-tree-id>"; exit 2; }
  assert_clean
  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
  mb=$(git merge-base HEAD origin/main)
  union_verdict "$mb" origin/main
  inc=$?
  say "incoming verdict $inc (must be 0: docs-only with no read dependency)"
  test "$inc" -eq 0 || { say "REFUSING: the incoming span is not docs-only; retake the receipt"; exit 5; }
  git pull --rebase --quiet origin main || { say "REBASE FAILED"; exit 3; }
  assert_clean
  assert_code_subtrees_match "$want"
  make lint >/dev/null 2>&1 || { say "UNION LINT RED"; exit 7; }
  say "union lint 0"
  git merge-base --is-ancestor origin/main HEAD || { say "REFUSING: origin moved again"; exit 5; }
  git push --quiet origin HEAD:main || { say "PUSH REJECTED"; exit 8; }
  verify_at_origin
}

do_push_docs() {
  local out
  assert_clean
  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
  git pull --rebase --quiet origin main || { say "REBASE FAILED"; exit 3; }
  assert_clean
  union_verdict "$(git rev-parse origin/main)" HEAD
  out=$?
  say "outgoing verdict $out (must be 0 for a docs-only push with no receipt)"
  test "$out" -eq 0 || { say "REFUSING: this push is not docs-only, or something reads what it changes"; exit 4; }
  make lint >/dev/null 2>&1 || { say "UNION LINT RED"; exit 7; }
  say "union lint 0"
  git push --quiet origin HEAD:main || { say "PUSH REJECTED"; exit 8; }
  verify_at_origin
}

case "${1:-}" in
  --prepare)          do_prepare ;;
  --push)             shift; do_push "${1:-}" ;;
  --push-docs-union)  shift; do_push_docs_union "${1:-}" ;;
  --push-docs)        do_push_docs ;;
  *) say "usage: $0 --prepare | --push <tree> | --push-docs-union <tree> | --push-docs"; exit 2 ;;
esac
