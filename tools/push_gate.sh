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
#:
#: **`console` JOINED THE LIST ON 2026-10-15 (189 step 0c), AFTER IT WAS MISSED BY A
#: REAL PUSH.** gx10-1's `--push-docs-union` for task 188 asserted ELEVEN subtrees
#: byte-identical to the receipted tree and did not compare the one directory 188's
#: 115 lines of change lived in; found because a subagent's stat disagreed with the
#: step line, not by the gate. It is a live-served directory, not a static asset:
#: `console/__init__.py:63` resolves `DEFAULT_CONSOLE_DIR` to this path and `:175`
#: mounts it as `StaticFiles` in the running brain, so a change here is published by
#: the same restart as a change under `brain/` -- the pull-is-the-publish rule, with
#: no `.py` in sight.
#:
#: Not an open hole at the time: `union_check.py`'s `DOCS_PREFIXES` is
#: `("bench/", "docs/")`, so a `console/` path on the INCOMING side already exited 3.
#: But those are two checks answering two questions, and the one that was blind is the
#: RECEIPT-VALIDITY half -- "is the tree I am pushing the tree I receipted".
#:
#: **THE LIST IS NOW ASSERTED AGAINST THE TREE** rather than maintained by memory:
#: `tests/test_push_gate.py::test_EVERY_TOP_LEVEL_PATH_IS_CERTIFIED_OR_DECLARED_DOCS`
#: requires every top-level tracked entry to be in this array or in that test's own
#: declared docs/exempt set, so a new top-level directory reds the gate instead of
#: being quietly uncertified. A list typed once and never compared to what it covers
#: is the shape that produced this entry.
CODE_SUBTREES=(brain mind perception body console tests tools deploy prompts Makefile pyproject.toml uv.lock)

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

#: ----------------------------------------------------------------- THE UNION LINT
#: **IT RUNS WITH BOTH uv GUARDS, IT KEEPS uv's OUTPUT, AND IT REFUSES IF uv BUILT A
#: VENV IN THE TREE BEING PUSHED** (task 162 item 5).
#:
#: Both call sites below were a bare `make lint >/dev/null 2>&1 || ...`, with neither
#: guard and nothing kept. So a docs push taken from a worktree on gx10-1 BUILT A
#: ~249 MB VENV IN THAT WORKTREE on the engine's NVMe (18:28:42Z, 8 s before the push,
#: the engine serving since 18:23:53Z), printed `union lint 0` over the write it had
#: just made, and sent the one line that announces it to /dev/null. It was found four
#: hours later by an agent reading the directory's BIRTH TIME -- not by the operator and
#: not by anything on the push path, because nothing on the push path could see it.
#:
#: THE GUARDS. `UV_PROJECT_ENVIRONMENT` points uv at the LIVE venv, so the lint resolves
#: the environment this box actually has instead of building a new one where it happens
#: to be standing; `UV_NO_SYNC=1` stops it mutating that environment from a tree that is
#: about to be pushed. **MEASURED, because the pair is not interchangeable** (gx10-1,
#: uv 0.12.9, 2026-10-14): with `UV_NO_SYNC=1` set and `UV_PROJECT_ENVIRONMENT` pointed
#: at a path that did not exist, `uv run` still printed `Creating virtual environment
#: at: .venv` and still created it. The RELOCATION is the guard that prevents the write;
#: the no-sync is what keeps the live venv unchanged.
#:
#: THE VENV PATH IS DERIVED, NEVER SPELLED, for the reason the repo root is: the two
#: boxes do not spell `~/Repos` alike. `git rev-parse --git-common-dir` answers the MAIN
#: CHECKOUT's `.git` from inside any worktree -- which is exactly what is wanted, since
#: every receipt here is taken in a worktree and the venv belongs to the main checkout.
#: In the main checkout git answers the RELATIVE `.git`, so a non-absolute answer is
#: resolved against $REPO.
#:
#: **AND THERE ARE TWO DETECTORS, BECAUSE ONE OF THEM IS A STRING.** uv's wording is
#: matched per line and loosely (`creat...` plus `virtual`/`venv`/`environment`), and
#: that cannot be the only check: a reworded uv would pass it SILENTLY, which is the
#: whole fault class. The second detector is a fact about the FILESYSTEM -- a `.venv`
#: under the tree being pushed that is not the derived live venv -- and no rewording
#: defeats it. Each has its own exit code so a receipt says which one fired.
live_venv() {
  local common
  common=$(git -C "$REPO" rev-parse --git-common-dir 2>/dev/null) || common=""
  if [ -z "$common" ]; then printf '%s\n' "$REPO/.venv"; return 0; fi
  case "$common" in /*) ;; *) common="$REPO/$common" ;; esac
  (cd -- "$common/.." 2>/dev/null && printf '%s/.venv\n' "$(pwd -P)") ||
    printf '%s\n' "$REPO/.venv"
}

#: PER LINE, never over the whole blob: a pattern with a `.*` gap applied to the whole
#: output joins a `Creat...` on one line to a `venv` on another and reports a creation
#: that never happened.
VENV_CREATION_RE='[Cc]reat(e|ed|ing)[^"]*([Vv]irtual|[Vv]env|[Ee]nvironment)'

#: ------------------------------------------- THE UNION FOLLOWS THE MODE (193)
#: Brief 193 step 4: "a code push whose span classifies LIGHT needs `make lint`
#: and `make test` on the union; FULL as today."
#:
#: The reasoning, so the asymmetry is not read as a mistake: a FULL receipt ran
#: five gates over the receipted tree and the union route's existing requirement
#: (`make lint`, ruled 2026-09-28 after three full receipts were overtaken while
#: publishing inert files) is what that exception was granted for. A LIGHT
#: receipt ran only lint and one test, so the union gets exactly the gates the
#: receipt itself ran -- no more, and not fewer.
#:
#: Asked of the same tool the receipt asks, never retyped here.
union_mode() {
  local out rc
  out=$(python3 "$REPO/tools/receipt_mode.py" --repo "$REPO" --allow-dirty 2>&1)
  rc=$?
  case "$rc" in
    0) printf 'LIGHT\n' ;;
    1) printf 'FULL\n' ;;
    *) printf 'FULL\n' ;;  #: unreadable spans take the expensive side here too
  esac
}

#: `union_lint <code|docs>`: a CODE push's union follows the mode (193 step 4);
#: a DOCS-ONLY push with no receipt does not, and that distinction is the whole
#: of the argument. **THE FIRST VERSION PUT THE MODE CHECK INSIDE THIS FUNCTION
#: AND BOTH ROUTES CALL IT**, so a pure docs push -- the planning session's
#: every push, and this box's results pushes -- would have started running an
#: 8.5-minute `make test` on a span with no code in it at all. Caught by
#: re-reading the brief's wording ("a code push whose span classifies LIGHT"),
#: not by a failing test, which is the weaker way to find it.
union_lint() {
  local kind="${1:-docs}" venv out rc out_lines ln creation="" stray mode
  venv=$(live_venv)
  say "union lint guards: UV_PROJECT_ENVIRONMENT=$venv UV_NO_SYNC=1 (derived from --git-common-dir, not spelled)"
  #: ITS OWN CALL, exit read on the next line -- never through a pipe (CLAUDE.md: a
  #: `gate | grep && act` tests the grep). The output goes to a VARIABLE and then to
  #: this receipt, which is requirement (b): kept, not discarded.
  out=$(UV_PROJECT_ENVIRONMENT="$venv" UV_NO_SYNC=1 make lint 2>&1)
  rc=$?
  out_lines=$(printf '%s\n' "$out" | wc -l)
  printf '%s\n' "$out" | sed 's/^/  LINT /'
  say "union lint exit $rc  output-lines $out_lines"
  test "$rc" -eq 0 || { say "UNION LINT RED"; exit 7; }
  while IFS= read -r ln; do
    if [[ "$ln" =~ $VENV_CREATION_RE ]]; then creation="$ln"; break; fi
  done <<< "$out"
  test -z "$creation" || {
    say "REFUSING: the union lint ANNOUNCED A VENV CREATION in its own output: $creation"
    say "  the guards above did not take effect; nothing is pushed from a tree uv just wrote into"
    exit 10; }
  stray="$REPO/.venv"
  if [ -e "$stray" ] && [ "$stray" != "$venv" ]; then
    say "REFUSING: a .venv EXISTS UNDER THE TREE BEING PUSHED: $stray (live venv is $venv)"
    say "  birth $(stat -c %w "$stray" 2>/dev/null) size $(du -sh "$stray" 2>/dev/null | cut -f1)"
    say "  this is the 2026-10-13 fault's own artefact; removing it is the operator's call, not this gate's"
    exit 11
  fi
  say "union lint 0  no-venv-in-tree $stray  live-venv $venv"

  #: THE SECOND GATE, ON A LIGHT SPAN ONLY. Its output is kept and its exit read
  #: on the next line, like the lint above: a gate whose output goes to /dev/null
  #: is the fault this file already carries a paragraph about.
  if [ "$kind" != code ]; then
    say "union test N/A: a docs-only push with no receipt is not a code push"
    return 0
  fi
  mode=$(union_mode)
  say "union mode $mode"
  if [ "$mode" = LIGHT ]; then
    #: **PYTHONPATH OVER THE MERGED TREE'S FOUR SRC DIRS, OR THIS GATE TESTS
    #: THE LIVE TREE'S CODE** (gx10-1, 2026-10-16, measured three ways).
    #:
    #: Without it the imports fall through to the venv's editable `.pth` files,
    #: which point at the MAIN checkout -- so the union test ran the merged
    #: tree's TESTS against the live tree's SOURCE. It reddened gates191's push
    #: with 23 failures and 217 collection errors on code that was green in its
    #: own receipt minutes earlier, and -- the half that matters -- **it goes
    #: GREEN while claiming to have tested the merged tree whenever the new
    #: tests happen not to touch the new code.** 193 step 4's first real LIGHT
    #: union run reported `union test exit 0, anchored-FAILED 0`; that was one
    #: of those blind readings, and it is recorded as such in results 193.
    #:
    #: A gate whose output goes to /dev/null is the fault this file already
    #: carries a paragraph about; a gate that imports the wrong source is the
    #: same fault one layer in. `window_receipt.sh:272-273` had this right.
    #:
    #: FOUR DIRS AND NOT THREE: a brief on 2026-10-02 named three and `mind`
    #: resolved to the live tree.
    local src="$REPO/brain/src:$REPO/perception/src:$REPO/mind/src:$REPO/body/src"
    #: **AND THE IMPORT IS ASSERTED, because PYTHONPATH alone can still lose.**
    #: The rule is the worktree rule's second half: a run sets the path AND
    #: asserts `<package>.__file__` resolves inside the tree before its first
    #: verdict is believed.
    local where
    where=$(PYTHONPATH="$src" UV_PROJECT_ENVIRONMENT="$venv" UV_NO_SYNC=1 \
      "$venv/bin/python" -c 'import brain, perception, mind, body
for m in (brain, perception, mind, body):
    print(m.__name__, m.__file__)' 2>&1)
    printf '%s\n' "$where" | sed 's/^/  UNION-IMPORTS /'
    #: **THE DENOMINATOR, because a `grep -qv` over the printed lines passes
    #: when FEWER LINES ARE PRINTED THAN THERE ARE PACKAGES** -- two of four,
    #: both inside, reads clean (gx10-1, 2026-10-16, measured under the GNU
    #: grep a receipt actually gets). A check that cannot say how much it
    #: looked at is the fault this repo has paid for in seven instruments; it
    #: is not excused by being a small one.
    local inside examined
    examined=$(printf '%s\n' "$where" | grep -c "^[a-z]* /" || true)
    inside=$(printf '%s\n' "$where" | grep -c "^[a-z]* $REPO/" || true)
    say "union imports: $inside of $examined resolved inside the tree, 4 expected"
    if [ "$examined" -ne 4 ] || [ "$inside" -ne 4 ]; then
      say "REFUSING: the union test's imports did not all resolve inside the tree"
      say "  being pushed ($inside inside, $examined examined, 4 expected), so it"
      say "  would have run this tree's tests against other code -- or looked at"
      say "  less than it claimed. Four and not three: a brief on 2026-10-02"
      say "  named three src dirs and \`mind\` resolved to the live tree."
      exit 13
    fi
    #: THE OUTPUT IS KEPT. It was `tail -5` to stdout and nowhere else, so a red
    #: union test's 23 failures and 217 errors were UNRECOVERABLE -- gx10-1 had
    #: to reproduce the condition by hand to read them.
    local log="$REPO/.union-test.log"
    PYTHONPATH="$src" UV_PROJECT_ENVIRONMENT="$venv" UV_NO_SYNC=1 make test >"$log" 2>&1
    rc=$?
    tail -5 "$log" | sed 's/^/  UNION-TEST /'
    say "union test exit $rc  (full output kept at $log)"
    test "$rc" -eq 0 || {
      say "UNION TEST RED -- the anchored failures:"
      grep -E '^(FAILED|ERROR) ' "$log" | head -40 | sed 's/^/  /'
      say "  (and $(grep -cE '^(FAILED|ERROR) ' "$log") in total; the whole log is at $log)"
      exit 12; }
    #: THE ANCHORED COUNT, not the summary's wording: a `-q --tb=no` log names
    #: only failures, and a summary parsed from a guessed position is how a
    #: collection list was once read as a failure list.
    say "union test 0  anchored-FAILED $(grep -c '^FAILED ' "$log")"
  else
    say "union test SKIPPED: the span classifies FULL, whose receipt ran five gates"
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
  union_lint code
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
  union_lint docs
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
