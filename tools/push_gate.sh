#!/usr/bin/env bash
# THE PUSH SEQUENCE, IN ORDER, AS A TRACKED TOOL.
#
# Usage:
#   tools/push_gate.sh --prepare
#       fetch, rebase onto origin/main, report WHAT THE REBASE BROUGHT, and print the
#       tree id a receipt must be taken on. It does NOT push.
#       **AND IT PERSISTS THE BASE IT REBASED FROM** (283 step 1) to per-worktree refs
#       under `refs/worktree/push-gate/`, because the next command in this header's own
#       workflow -- `--push-docs-union` -- cannot recompute it: after the rebase HEAD is
#       a descendant of origin/main, so `merge-base HEAD origin/main` IS origin/main and
#       the incoming span comes out EMPTY. `--push-docs-union` reads those refs while
#       `result` is still HEAD, prints which base it used, and every push clears them.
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
#   tools/push_gate.sh --land
#       312 / decision 122: lint, `make test` OVER THE WHOLE TREE, push, for a span
#       the classifier calls LIGHT. **THE DENOMINATOR IS THE WHOLE SUITE AND NOT
#       `make precheck`'s SPAN SUBSET** (340): this route takes no `.precheck`
#       marker and runs no span selection, so its green is the one that speaks for
#       every test file; a pre-check's green speaks for N of M, which is what
#       338's receipt went red thirteen minutes after discovering.
#       (17 on FULL). **AND, SINCE 337, THE ONE ROUTE THAT YIELDS AT ITS PUSH
#       BOUNDARY**: after the gates and immediately before `git push` it re-reads
#       `refs/push-take/*` and WAITS on a peer receipt a CODE span would void,
#       refusing at exit 19 at that ref's ceiling with the ref and its due time
#       named. A docs-only move of origin is rebased and retried inside the tool
#       instead of being handed back as exit 8.
#       **AND, SINCE 348, THE CLOCK SHIFT OVER THE SPAN'S OWN TEST FILES**
#       (`test-clock-span`): after `make test` and before the push, `make
#       test-clock` runs at +30/+180/+400 days over the files
#       `tools/span_tests.py` says the span reaches, whole-tree arms excluded
#       (their shift is FULL's), and a red refuses at exit 20 with any red
#       file the span did not change printed as `IMPORTED RED: <file> last
#       changed by <hash> (<brief>)`. A span reaching no test file runs nothing
#       and says so. It catches an arm whose instant crosses a boundary under
#       the shift; an arm whose instant stays on one side of now under any
#       shift passes it while still sitting on a seam, so a green here is not
#       "no clock seam" (see `tools/receipt_mode.py`).
#       **AND, SINCE 353, IT DOES NOT SIT ON THE NIGHTLY**: before the first gate
#       it runs `arm_watcher.sh --timer-grid` over its own predicted ceiling (lint +
#       test + test-clock from the newest archived receipt's GATE lines, or a printed
#       5400 s FALLBACK), and on a collision WAITS until the timer has FIRED and the
#       run it started has FINISHED (`wait_on.sh unit <unit> --max 590`, re-armed
#       here), then goes on. Exit 22 only when that wait cannot be measured.
#
# **A CALLER WHO MUST WAIT ON THIS TOOL RUNS IT DETACHED, AND THE WAIT IS ONE
# COMMAND (345).** `--land` runs a lint and a full test; `--push-docs-union`
# runs a union lint; the routes that wait on a peer's green wait up to nine
# minutes. All of those outlast the ten-minute cap on the tool call that
# carries them, and a wait its harness kills reports NOTHING. The 10-30 token
# audit is what that cost: 14,048 API calls and 3.72 billion cached-context
# tokens across the three sessions, up from 10,458 and 2.2 billion the day
# decision 117 went in, the four largest agents declaring that the large
# majority of their calls were one-line waits. So:
#
#   systemd-run --user --unit=land-<tree8> --collect \
#     -p WorkingDirectory=<repo> <repo>/tools/push_gate.sh --land
#   tools/wait_on.sh unit land-<tree8>.service --max 590
#
# `make precheck`'s own green verdict prints that pair with this tree's unit
# name already in it, for the receipt the classifier predicts. Exit 3 from the
# wait is not a failure: it is the ceiling of one blocking command, so a long
# run is a handful of these rather than hundreds of polls.
#
#   tools/push_gate.sh --hold-from "<tree> <mode> <due ISO> [<window ref>] [<owns>...]"   (209; 251; 312)
#   tools/push_gate.sh --hold-line "<tree> <due ISO> [<window ref>] [<owns>...]"          (280 step 1; 312)
#       the line the ARMING box sends, printed from the one place the release
#       condition is worded: "released on this box's push, or at <due> if none",
#       with the green-against-green tiebreak under it. A due time is an upper
#       bound and nothing beside it named the release until this verb existed.
#   tools/push_gate.sh --hold-done | --hold-show | --takes
#       `--takes` on an EMPTY listing says which of the three endings this box
#       SAW (released on its own push / expired at its ceiling / no take ref
#       recorded), from its own sightings journal and with its read count as the
#       denominator (280 step 2).
#       the local record of the hold THIS box was told about, written in one command
#       when the other box's announcement arrives and cleared on "done". Every route
#       that moves origin prints the announcement line to send and REFUSES (exit 14)
#       while that record is live.
#       THE FOURTH FIELD IS THE OWNS LIST (251): the box and what it SERVES, so a
#       reader asking "may I restart the brain / dial that service" is answered by
#       the record instead of by a human. It is OPTIONAL -- the three-field form is
#       recorded unchanged -- and a hold that carries none says NOT DECLARED, which
#       is not the same claim as "owns nothing".
#
#   tools/push_gate.sh --cross-hold "<reason>" <route> ...
#       push anyway, with the reason printed and appended to the crossings log. For
#       the case where the other box said "done" by voice and the record was not
#       cleared -- a crossing is counted, never only spoken.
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

#: BRIEF 800 (b): THE GATE YIELDS THE PROCESSOR TO THE LIVE UNITS, from its first
#: line, so lint, every test run, every arm and every git call it starts inherit
#: nice 19 and the idle I/O class. Set here and in `tools/test_shards.py` /
#: `tools/clock_arms.py` themselves so no caller can omit it; no root, and the
#: STT, TTS and Tier B units are not touched. Why not a `systemd-run --user
#: --scope -p CPUWeight=`: `tools/test_shards.py`'s YIELD_* note. Read back from
#: /proc and printed, never assumed. Not a schedule or a hold: it runs at any hour.
#: On STDERR: some routes' stdout is read by machine (the LIVE WINDOW and take lines).
renice -n 19 -p $$ >/dev/null 2>&1 || echo "push-gate: could not lower the CPU priority" >&2
ionice -c 3 -p $$ >/dev/null 2>&1 || echo "push-gate: could not take the idle I/O class" >&2
echo "push-gate: yielding to the live units: nice $(awk '{print $19}' /proc/$$/stat), io $(ionice -p $$ 2>/dev/null | cut -d: -f1) (brief 800)" >&2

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
#: `teensy` (PlatformIO firmware, outside the uv workspace) is certified because
#: `ruff check .` lints its `tools/echo_check.py`: a change there can red `make lint`.
CODE_SUBTREES=(brain mind perception body console tests tools deploy prompts teensy Makefile pyproject.toml uv.lock)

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
  local base="$1" head="$2"
  shift 2
  #: `"$@"` SO THE DIRECTION TRAVELS (283 step 2). `--push-docs`'s span is OUTGOING and
  #: every other caller's is INCOMING, and the tool's moved-base refusal is about the
  #: incoming one; a route that wants the other reading says so here, at the call, rather
  #: than the tool guessing from arguments that look identical in both directions.
  PYTHONPATH= python3 tools/union_check.py "$base" "$head" "$@"
  return $?
}

#: ------------------------------------- 283 STEP 1: THE BASE `--prepare` REBASED FROM
#:
#: **A `--prepare` FOLLOWED BY `--push-docs-union` -- THE SEQUENCE THIS FILE'S OWN HEADER
#: PRESENTS AS THE WORKFLOW -- HANDED THE UNION ROUTE AN EMPTY SPAN.** `--prepare` rebases
#: and keeps its pre-rebase HEAD in a shell variable that dies with the process; the union
#: route then computes `merge-base HEAD origin/main`, and after that rebase HEAD is a
#: DESCENDANT of origin/main, so the merge-base IS origin/main and the incoming span is
#: empty by construction. It printed `incoming paths (0)` and verdict 0 over six paths
#: that had arrived (results 251's 2186-2200 part recorded the mechanism for the arm where
#: origin had NOT moved, where an empty span is harmless; this is the complement).
#:
#: So the base is PERSISTED, as git objects, by the one command that knows it.
#:
#: **`refs/worktree/`, NOT `refs/push-gate/` AS THE BRIEF SPELLED IT, AND THAT IS THE
#: WHOLE POINT OF THE NAME.** Ordinary refs are SHARED by every worktree of a repository,
#: and this box runs a worktree per task (twenty-odd exist today): two agents preparing at
#: once would each read the other's base, which is the shared-scratch-path fault with a
#: ref instead of a filename. `refs/worktree/*` is git's own PER-WORKTREE namespace
#: (verified on this box, git 2.43.0: a ref written here is `Needed a single revision` in
#: the main checkout), and `push-gate/` is kept inside it so the name still says who owns
#: it. The brief's "or an equivalent the box's rules allow" is this.
PREPARE_REF_NS=refs/worktree/push-gate
PREPARE_REFS=(base head onto result)

prepare_ref_read() {
  git rev-parse --verify --quiet "$PREPARE_REF_NS/$1" 2>/dev/null
}

#: FOUR REFS AND NOT ONE, because the reader has to answer two questions and a ref holds
#: one object: `result` is "is the tree still the one that rebase produced" (the brief's
#: condition), `base` is the value used, and `head`/`onto` are what it was derived FROM --
#: a reader asking "whose base is this" gets the pre-rebase HEAD and the origin/main it
#: was rebased onto instead of a number to trust. They are real commits, so the pre-rebase
#: HEAD cannot be garbage-collected out from under the record either.
#: **A BARE `return`, NEVER `return 1`, AND THAT IS NOT STYLE.**
#: `tests/test_push_gate.py::test_NO_TWO_REFUSALS_WITH_DIFFERENT_REMEDIES_SHARE_AN_EXIT_CODE`
#: pins this file's whole exit-code table by matching `exit|return <N>` over the source,
#: so a numeric literal returned from a helper enters the table as a REFUSAL CODE that
#: no caller of this script can ever see. (It fired on the first cut of these helpers,
#: which is the pin working.) A bare `return` passes the failing command's own status up,
#: which is all any caller here reads.
prepare_ref_write() {
  local base="$1" head="$2" onto="$3" result="$4" r
  git update-ref "$PREPARE_REF_NS/base" "$base" || return
  git update-ref "$PREPARE_REF_NS/head" "$head" || return
  git update-ref "$PREPARE_REF_NS/onto" "$onto" || return
  git update-ref "$PREPARE_REF_NS/result" "$result" || return
  say "PREPARED-BASE written to $PREPARE_REF_NS/ (per-worktree refs; 283 step 1):"
  for r in "${PREPARE_REFS[@]}"; do
    say "  $PREPARE_REF_NS/$r  $(prepare_ref_read "$r")"
  done
}

#: CLEARED ON THE PUSH, by every route that moves origin and not only the union one: once
#: origin holds the commit, the base a later `--push-docs-union` would read is a base from
#: before the landing, and a STALE base is the same defect as a wrong one with a longer
#: fuse. Deleting a ref that was never written is not an error here (`-d` on a missing ref
#: is reported and ignored), so the line prints what it actually cleared.
prepare_ref_clear() {
  local r n=0
  for r in "${PREPARE_REFS[@]}"; do
    if [ -n "$(prepare_ref_read "$r")" ]; then
      git update-ref -d "$PREPARE_REF_NS/$r" && n=$((n + 1))
    fi
  done
  say "PREPARED-BASE cleared: $n of ${#PREPARE_REFS[@]} refs under $PREPARE_REF_NS/ existed and were deleted"
}

#: THE READ, WITH BOTH CONDITIONS SPELLED AND THE OUTCOME PRINTED EITHER WAY (283 step 1).
#: `prepare_ref_why` says which condition failed, because "the gate used the right base" is
#: exactly the claim that was unfalsifiable before this existed, and a silent fallback to
#: the old computation is the pre-283 behaviour wearing the fix's name.
#:
#: (1) `result` IS STILL HEAD. If the tree moved since the prepare, the stored base is
#:     about a state nobody is pushing.
#:
#: (2) **THE RECEIPT IS NOT NEWER THAN THE PREPARE, which the brief did not state and this
#:     landing's own push found.** The union route's question is "what did the rebase bring
#:     in SINCE THE RECEIPT" -- that is what the route is for, the one case where a receipt
#:     survives a rebase. So the stored base is the incoming boundary only when the prepare
#:     came AFTER the receipt. Prepare first and receipt the rebased tree (which is the
#:     order this box is forced into when origin has already moved before a receipt is even
#:     armed) and the stored base makes the rebase's own arrivals look incoming: in my case
#:     five of gx10-2's commits, CODE, so the route would have answered "the incoming span
#:     is not docs-only; retake the receipt" about code the receipt had already covered --
#:     a FULL window refused for nothing. The handle on "when was the receipt" is the one
#:     argument the route already takes: the receipted TREE. If it is the tree the prepare
#:     produced, the receipt is on the prepare's output and the computed base is right.
prepare_ref_why() {
  local want="$1" stored_result stored_base
  stored_result=$(prepare_ref_read result)
  stored_base=$(prepare_ref_read base)
  if [ -z "$stored_result" ] || [ -z "$stored_base" ]; then
    printf 'no %s/result or /base exists, so no prepare has run in this worktree since the last push\n' "$PREPARE_REF_NS"
    return
  fi
  if [ "$stored_result" != "$(git rev-parse HEAD)" ]; then
    printf 'the prepare produced %s and HEAD is %s, so the stored base is about a tree nobody is pushing\n' \
      "$stored_result" "$(git rev-parse HEAD)"
    return
  fi
  if [ "$(git rev-parse "$stored_result^{tree}")" = "$want" ]; then
    printf 'the receipted tree %s IS the tree the prepare produced, so the receipt came AFTER the rebase and what the rebase brought in is already certified -- the incoming boundary is origin/main and not that base\n' "$want"
    return
  fi
  printf ''
}

prepare_ref_base_for_head() {
  local want="$1"
  test -z "$(prepare_ref_why "$want")" || return
  prepare_ref_read base
}

assert_code_subtrees_match() {
  local want="$1" bad=0 a b sub
  for sub in "${CODE_SUBTREES[@]}"; do
    #: --verify -q: a bare rev-parse echoes an unresolved name to stdout, so a
    #: subtree absent on both sides compared unequal (teensy/ in a fixture repo).
    a=$(git rev-parse --verify -q "$want:$sub" || echo ABSENT)
    b=$(git rev-parse --verify -q "HEAD:$sub" || echo ABSENT)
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

#: ------------------------------------------------- TASK 209: THE HOLD AND THE TAKE
#:
#: **THE OPERATOR'S HALF OF THE INTER-BOX RULE, MADE MECHANICAL.** Since 2026-10-03 a
#: box starting a receipt announces it to the other box with its tree and due time and
#: the other holds pushes until "done" or the ceiling. On 2026-10-16 both boxes agreed
#: to the widened form (every push that moves origin, not only a code push) and each
#: broke it within minutes of agreeing. A rule two sessions can recite and still break
#: wants a tool -- the 2026-10-15 ruling, "a repair that removes the chance to forget
#: outranks a fourth statement of the rule".
#:
#: **THE SOURCE OF TRUTH FOR A HOLD IS STILL THE MESSAGE BETWEEN THE BOXES.** This gate
#: reads a LOCAL record of the last announcement THIS box received, written by one
#: tracked command when the message arrives. Nothing here reads origin for a hold and
#: nothing here involves the planning session, which is outside that loop by
#: construction (its pushes take no gate at all).
#:
#: THE RECORD IS NEVER IN THE WORKTREE and never under `bench/`: a live writer's file in
#: the tree gets `git add`ed mid-write and then blocks the next checkout (task 130 s4.3).
#: `$PUSH_HOLD_DIR` overrides it for a test fixture, the way `$PUSH_GATE_REPO` overrides
#: the root -- and it is an ARGUMENT the script prints beside what it resolved to,
#: because a check whose soundness depends on WHERE it runs and never says so is the
#: five-instance family of 2026-10-17.
HOLD_DIR=${PUSH_HOLD_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/hexapod}
HOLD_FILE="$HOLD_DIR/push-hold"
HOLD_CROSSINGS="$HOLD_DIR/push-hold-crossings.log"

#: ------------------------------------- BRIEF 280 STEP 1: THE RELEASE CONDITION
#:
#: **A DUE TIME IS AN UPPER BOUND AND NOTHING BESIDE IT NAMED THE RELEASE.**
#: gx10-1's reading of gx10-2's gates277 hold, 2026-10-24: the announcement said
#: due 21:35:03Z and the hold stood ELEVEN MINUTES, because a green receipt
#: releases on its own push (`release_crossed_window`) and the ceiling is reached
#: only by an author who took a receipt and never pushed. A peer reading
#: `--takes` empty 31 minutes later inferred the hold had never been taken --
#: wrong, and wrong in the direction that accuses a peer.
#:
#: So the due time travels WITH its release condition, in one clause, and the
#: WORDING HAS ONE OWNER. Both boxes run this file, so "one place both boxes'
#: scripts read" is a function here that `arm_watcher.sh` reaches through
#: `--hold-line`: a name two components both spell will be spelled two ways
#: (CLAUDE.md), and the two spellings of a release condition would be the peer
#: reading one box's wording against the other's.
#: **THE SUBJECT IS A PARAMETER AND THE SENTENCE IS NOT.** The announcement is
#: in the arming box's voice ("this box") and the recorded hold is in the
#: reader's ("the holding box"), and the same split already exists one function
#: down in `owns_render` ("they own" against "owns"). What must not differ is the
#: CONDITION; what must differ is who it is about, or a reader of the record
#: thinks their own push releases a hold they did not take.
RELEASE_SUBJECT_SELF="this box's"
RELEASE_SUBJECT_HOLDER="the holding box's"
release_clause() {
  printf 'released on %s push, or at %s if none' \
    "${2:-$RELEASE_SUBJECT_SELF}" "${1:-<due unknown>}"
}

#: THE AMENDMENT OF 2026-10-25 05:34Z: TWO GREEN RECEIPTS HOLDING EACH OTHER.
#: Expiry does not resolve it -- the SECOND push loses its receipt regardless of
#: order -- so the hold line names the resolution rather than leaving two boxes
#: to negotiate it at 3 a.m. One owner, read by `--hold-line` and by `--takes`
#: when it sees two done-refs.
green_tiebreak() {
  printf '%s' 'if both green: the push that unblocks held work goes first, the other re-receipts on the union'
}

#: ------------------------------- BRIEF 280 STEP 2: WHAT AN EMPTY `--takes` SAW
#:
#: **ONE OBSERVATION, THREE CAUSES.** An empty `--takes` is consistent with
#: (a) a window released on its own push, (b) a window that reached its ceiling,
#: (c) a window that was never taken -- and until now it printed the same zero
#: bytes for all three. The ref is GONE in all three cases, so the discriminator
#: cannot come from origin: it comes from what THIS BOX SAW while the ref
#: existed, which is why these two files exist.
#:
#: They are a journal of SIGHTINGS, written by every read of origin's take refs
#: (`--takes` and every push route's `assert_no_take`), and they are the
#: denominator of the verdict: "no take ref recorded" is a statement about this
#: box's own reads, never about the other box's receipt, and the verdict line
#: says so with the read count beside it. A verdict sentence carries its
#: denominator (CLAUDE.md).
TAKES_SEEN_FILE="$HOLD_DIR/push-takes-seen"
TAKES_LAST_FILE="$HOLD_DIR/push-takes-last"
TAKES_READS_FILE="$HOLD_DIR/push-takes-reads"
#: The journal is TRANSITIONS ONLY and the read counter lives in its own file,
#: which is not tidiness: a `READ` line per read would evict the sightings this
#: trim is meant to keep, so the bounded file would lose exactly the evidence
#: the verdict needs after a few hundred pushes.
TAKES_SEEN_MAX=200

#: **AND THE RULE IS ENFORCED AND NOT STATED**, because the first version of this
#: code broke it: the test fixture pointed `$PUSH_HOLD_DIR` inside the worktree, the
#: crossing branch wrote its log there, and the SECOND `assert_clean` of the docs
#: route refused the push the gate had just announced -- the gate dirtying the tree
#: it was about to push, which is task 130 s4.3 committed inside the tool that
#: carries the comment about it. A path inside the repo is REFUSED here rather than
#: relocated, the way `arm_watcher.sh` refuses a log outside `~/bench-archive/`.
case "$(cd -- "$(dirname -- "$HOLD_DIR")" 2>/dev/null && pwd -P || echo "$HOLD_DIR")/" in
  "$REPO"/*) say "REFUSING: the hold record would live inside the worktree ($HOLD_DIR)."
             say "  a live writer's file in the tree is git-added mid-write and then"
             say "  blocks the next checkout (task 130 s4.3). Point PUSH_HOLD_DIR"
             say "  outside $REPO."
             exit 2 ;;
esac

#: How long after the announced due time a hold stays live. The inter-box rule's own
#: number: "until done or T plus 15 minutes, whichever first".
HOLD_GRACE_S=900

#: How long a TAKE on origin lasts. Long enough for a union lint (two to four minutes)
#: plus the push and the verify, short enough that a session that dies mid-push cannot
#: hold origin for the night -- the expiry is in the REF NAME, so a reader tells a live
#: take from a dead one with no object fetch and a crashed taker needs nobody's hand.
TAKE_TTL_S=900
TAKE_PREFIX="refs/push-take"

#: ============ BRIEF 312 AMENDMENT (d): ONE TOOL OWNS THIS NAMESPACE =========
#:
#: **THE REF SET IS THE ONLY SHARED STATE THE TWO BOXES HAVE**, and until today
#: three readers parsed it with three sets of `case` arms: this file's globs,
#: `arm_watcher.sh`'s carrier check, and whatever an operator typed at a
#: terminal. Four of the seven stalls of 2026-10-30 were a reader applying the
#: wrong one of those parsers' ideas of "live".
#:
#: So the forms, the box, the due time and the one question that matters -- is
#: this a hold -- live in `tools/push_take.py`, and this file ASKS. No shell
#: glob reads the namespace any more; the test that pins it reads the CODE and
#: not the comments, which is why the old spelling may still appear above.
PUSH_TAKE=${PUSH_TAKE_TOOL:-$REPO/tools/push_take.py}
push_take() { PYTHONPATH= python3 "$PUSH_TAKE" "$@" --repo "$REPO"; }
#: **THE WINDOW TAKE (brief 240), AND ITS NAME IS THE WHOLE MECHANISM.**
#: `refs/push-take/receipt-<box>-<expiry>` against a push's
#: `refs/push-take/<box>-<expiry>`. Two consequences fall straight out of the
#: name and neither needs a second code path:
#:
#:   * `takes_live` parses the TRAILING segment as the expiry, so a window ref
#:     is live-or-dead readable with no object fetch, exactly like a push ref
#:     (209's convention). **A name ending in anything non-numeric would be
#:     `continue`d by that parser and the ref would be INVISIBLE to both the
#:     refusal and the sweep** -- a hold that holds nothing. The brief writes
#:     the name as `receipt-<box>-<id>`; the id IS the expiry, for that reason.
#:   * `assert_no_take` skips `$TAKE_PREFIX/$BOX-` so a push's own in-flight
#:     take cannot refuse the push that created it. `receipt-` does not match
#:     that prefix, so **a box's own WINDOW take refuses its own push while
#:     its own PUSH take does not** -- brief 240 step 2, told apart by name
#:     and never by timing, with no new branch to get wrong.
RECEIPT_INFIX="receipt"

#: 240 ITEM (b): THE SAME WINDOW, AFTER ITS RECEIPT CAME BACK GREEN.
#:
#: **THE GAP THIS CLOSES, MEASURED ON THIS BOX.** A receipt released its
#: window at DONE and its push took its own take minutes later, so nothing
#: held origin in between. 2026-10-23, gates260: window released 20:32:46Z,
#: `--push` run 20:34:09Z, and gx10-1's 261 landed at 20:33:39Z inside those
#: 83 seconds -- the push refused with "origin/main is not an ancestor of
#: HEAD" and the receipt had to be re-routed. That one was docs-only so the
#: union route paid for it; a CODE commit in the same gap voids the receipt
#: outright. gx10-1's words, adopted: THE WINDOW BECOMES THE PUSH TAKE AT
#: DONE, held by the receipt instead of by the pushing process.
#:
#: **IT IS A SECOND INFIX AND NOT A SECOND EXPIRY RANGE, because the two
#: states mean OPPOSITE things to `assert_no_take` and a reader must not have
#: to do arithmetic to tell them apart.** `receipt-<box>-<expiry>` means a
#: measurement is running and even its own author must not push.
#: `receipt-done-<box>-<expiry>` means the measurement is GREEN and is
#: holding origin FOR that author's push -- so that one push crosses it and
#: releases it, and every other push on either box still refuses. Told apart
#: by NAME, never by timing, which is brief 240 step 2's own rule applied to
#: the state 240 step 2 did not have.
#:
#: **ORDER THE GLOBS DONE-FIRST.** `receipt-done-...` also matches
#: `receipt-*`, so a case arm testing the running form first would swallow
#: every re-stamped ref and refuse the push the ref exists to protect.
RECEIPT_DONE_INFIX="receipt-done"

#: The grace a GREEN receipt holds origin for after its done, in seconds.
#: It is `TAKE_TTL_S` because this IS a push take now -- the same 900 s,
#: already justified where that constant is set, and reused rather than
#: respelled.
#:
#: **240 (c) NARROWED WHAT THIS IS A FLOOR ON, AND THE SENTENCE THAT STOOD
#: HERE IS WITHDRAWN.** It read "THE PUSH TAKE'S OWN FIGURE AND DELIBERATELY
#: NOT THE RECEIPT'S CEILING: a green receipt that ran 12 minutes of a
#: 3600 s ceiling would otherwise hold origin for about 3,000 s it has no
#: use for." Measured on gates262, that reasoning was paying for the wrong
#: thing: the re-stamp DISCARDED 2,082 s of hold the ceiling already had,
#: and the line announcing it said "WINDOW HELD PAST DONE" -- a lengthening
#: sentence over a shortening (results 240's 8.7 part).
#:
#: The hold is now `max(ceiling, done + this)`. The old worry -- origin held
#: for a window nobody needs -- is bounded by the fact that a green receipt
#: RELEASES on its own push (`release_crossed_window`), so the ceiling is
#: only ever reached by an author who took a receipt and then never pushed.
#: Holding origin in that case is the safe direction and this file already
#: says so where a failed re-stamp leaves the old ref standing: "an
#: un-re-stamped window expires at its ceiling, which holds origin too long,
#: and that is the safe direction."
WINDOW_DONE_GRACE_S=$TAKE_TTL_S

#: Epoch seconds to the ISO the announcements use, so an expiry can be
#: COMPARED by a reader rather than subtracted. One spelling, here.
take_iso() { date -u -d "@$1" +%FT%TZ 2>/dev/null || printf 'epoch %s' "$1"; }

#: The box, for the take's name and the announcement line. `hostname -s` and not a
#: spelled name: the two boxes spell their checkouts differently and would spell this
#: differently too. `$PUSH_BOX` overrides it, and that override is LOAD-BEARING rather
#: than a convenience: without it no test can drive "the OTHER box holds origin", which
#: is the only case the take exists for -- a lock whose contended path cannot be driven
#: is a lock nobody has seen work.
BOX=${PUSH_BOX:-$(hostname -s 2>/dev/null || echo unknown)}

#: An ISO stamp as epoch seconds, or empty. **EPOCH ARITHMETIC EVERYWHERE BELOW**:
#: `date -d "$STAMP +15 minutes"` parses `+15` AS A TIMEZONE and silently answers an
#: hour earlier (CLAUDE.md, 2026-10-03, a window that came out before its own start and
#: printed a clean zero over 178 lines).
epoch_of() { date -u -d "$1" +%s 2>/dev/null || true; }

#: ------------------------------------------- TASK 251: WHAT THE WINDOW *OWNS*
#:
#: **A HOLD SAID WHAT A WINDOW MEASURED AND NEVER WHAT IT OWNED, AND THE GAP COST AN
#: INCIDENT.** During gates228b (2026-10-22 23:1xZ) gx10-2 told gx10-1 that its 160
#: calls to the decision service were "independent of the receipt". It had checked
#: whether the run touched its SPAN -- paths, tree, push -- and answered that
#: correctly; the question was whether it touched its BOX, where the decision
#: service runs. This protocol's whole vocabulary was tree, mode and due, so NOTHING
#: MADE THE SPAN CHECK VISIBLY THE WRONG CHECK -- the subject-mismatch family, and
#: the first instance whose subject is a resource rather than a field. The mirror
#: was live at the same moment: a brain restart on gx10-1 re-dials gx10-2's STT, TTS
#: and decision service, and nothing here would have held it.
#:
#: RULED 2026-10-22 23:23Z and 23:43Z (both boxes; brief 240 amended, 251 builds it):
#: a dependency travels with the RESOURCE, not the diff, and the announcement and
#: `--hold-from` carry the box's served resources beside the tree, mode and due time.
#:
#: **THE FIELD IS OPTIONAL, AND ITS ABSENCE IS PRINTED RATHER THAN EMPTY.** Optional
#: because the three-field form is what results 209, both boxes' runbooks and every
#: arm here spell: a protocol that REFUSED the old form would turn a missing
#: courtesy into a box unable to record the hold it was just told about, which is a
#: worse failure than a hold with an unknown owner. Absent is SPELLED because "owns
#: nothing" is a claim and "nobody said" is not -- an empty field on this line reads
#: as the former, which is a `getattr` default reporting ABSENT as a measurement
#: (CLAUDE.md). A reader must be able to tell "they serve nothing you want" from
#: "nobody told us", because only one of those two is safe to act on.
HOLD_OWNS_ABSENT="OWNS-NOT-DECLARED"

#: The stored field as a READER needs it, in ONE function, because `--hold-show` and
#: the refusal are two components spelling one name and a name two components both
#: spell will be spelled two ways (CLAUDE.md). An empty field is rendered the same
#: way as the sentinel so a record written by the PRE-251 tool -- four fields, no
#: owns -- reads as NOT DECLARED and never as a box that serves nothing.
owns_render() {
  case "${1:-}" in
    ""|"$HOLD_OWNS_ABSENT")
      printf '%s' 'NOT DECLARED -- the announcement named no served resources. That is NOT "owns nothing": ask the other box before restarting or dialling anything on it.' ;;
    *) printf '%s' "$1" ;;
  esac
}

#: WHAT *THIS* BOX SERVES, for the announcement line it prints. Keyed on `$BOX`,
#: which `$PUSH_BOX` already overrides -- so both rows are drivable from a test,
#: which is the only reason a table like this is allowed to exist here (a lock whose
#: contended path cannot be driven is a lock nobody has seen work, and the same goes
#: for a table nobody has seen both rows of). A box this table does not know is
#: DECLARED UNKNOWN rather than silently empty, and `$PUSH_OWNS` overrides the whole
#: thing for a box whose services move under it.
owns_here() {
  if [ -n "${PUSH_OWNS:-}" ]; then printf '%s' "$PUSH_OWNS"; return 0; fi
  case "$BOX" in
    gx10-1) printf '%s' "gx10-1: Tier A, the store, the Pi link" ;;
    gx10-2) printf '%s' "gx10-2: the decision service, STT, TTS" ;;
    *)      printf '%s' "$HOLD_OWNS_ABSENT" ;;
  esac
}

#: ------------------------------- BRIEF 280 STEP 1: THE LINE THE ARMING BOX SENDS
#:
#: **THE ANNOUNCEMENT IS PRINTED FROM THE ONE PLACE THE WORDING LIVES, NEVER
#: RETYPED.** `arm_watcher.sh` computes the unit deadline and prints it with
#: "QUOTE THIS as the due time"; the operator then wrote the sentence around it
#: by hand, which is where a release condition goes missing -- it was never in
#: any file to be left out of. This verb takes the tree and that due time and
#: prints the line, so the hand step is a copy and the clause cannot drift
#: between the boxes.
#:
#: **NO MODE FIELD, DELIBERATELY.** The mode is the classifier's and an
#: announcement names none before arming (ruled 2026-10-23, `docs/CURRENT.md`'s
#: receipts section). `--hold-from` DOES want one, because the recording box
#: records what it was told once the receipt prints `######## MODE`; so the
#: record command is printed with the mode as a visible placeholder rather than
#: with a guess, which would be a figure nothing verified.
hold_line() {
  local spec="${1:-}" tree due owns win=""
  test -n "$spec" || {
    say "usage: $0 --hold-line \"<tree> <due ISO> [<window ref>] [<owns>...]\""; exit 2; }
  read -r tree due owns <<<"$spec"
  test -n "$tree" && test -n "$due" || {
    say "REFUSING: --hold-line wants two fields, <tree> <due ISO>, and may carry"
    say "  two more, in this order: the WINDOW REF (recognised by its $TAKE_PREFIX/"
    say "  prefix, never by position) and the OWNS list. Got: $spec"
    exit 2; }
  #: 312 (b): THE WINDOW REF TRAVELS ON THE LINE, so the recording box can
  #: check the record against origin instead of holding it on a due time
  #: nothing re-derives. Sniffed by prefix, exactly as `--hold-from` does.
  case "$owns" in
    "$TAKE_PREFIX/"*) win=${owns%% *}; owns=${owns#"$win"}; owns=${owns# } ;;
  esac
  test -n "$(epoch_of "$due")" || {
    say "REFUSING: the due time does not parse as a stamp: $due"; exit 2; }
  #: This box's own list when the caller named none: the announcement is ABOUT
  #: this box, so `owns_here` is the right default here where it would be wrong
  #: in `hold_write` (which records what ANOTHER box said).
  owns=${owns:-$(owns_here)}
  say "HOLD LINE (send this, one line, to both other sessions):"
  say "  receipt running on tree $tree, due $due ($(release_clause "$due")), OWNS $(owns_render "$owns")"
  say "  $(green_tiebreak)"
  say "  they record it with:  $0 --hold-from \"$tree <LIGHT|FULL> $due${win:+ $win} $owns\""
  say "  the mode is the classifier's; an announcement names none before arming,"
  say "  so the recording box fills it from the receipt's '######## MODE' line."
}

#: ======== BRIEF 312 AMENDMENT (b): THE RECORD NAMES THE WINDOW IT IS ABOUT
#:
#: **STALL 7 OF 2026-10-30, AND IT IS THE ONE OUTSIDE THE REF NAMESPACE.** The
#: local record refused this box's own push AFTER the window it described had
#: LANDED and its ref was gone from origin. It is a fourth copy of the same
#: state -- per box, written by hand, enforced by this gate -- with nothing
#: deriving it from the tree and no expiry anyone checked against the thing it
#: was about. A repair confined to `refs/push-take/` leaves it standing.
#:
#: So the record carries the WINDOW REF, and a record whose window is no
#: longer live at origin refuses nothing. The field is OPTIONAL and is
#: recognised BY ITS PREFIX and never by position: the owns list is free text
#: with spaces in it and is still the tail, so a record written by the pre-312
#: tool reads back here with no window named rather than with its owns list
#: shifted one field left (251's own lesson, one field along).
#:
#: Sets `HR_*` rather than returning, because three callers want five fields
#: and a function that parsed them three times is three places for the sniff
#: to drift.
#: **NO NUMERIC RETURN FROM EITHER OF THESE TWO, AND THAT IS A RULE OF THIS
#: FILE RATHER THAN A STYLE.** `tests/test_push_gate.py::test_NO_TWO_REFUSALS_
#: WITH_DIFFERENT_REMEDIES_SHARE_AN_EXIT_CODE` reads every `exit <n>` AND
#: every `return <n>` here as the script's exit-code table, because a verb
#: like `take_window` IS a route and its return is what the caller branches
#: on. An internal predicate answering `return 1` would therefore enter that
#: table as a refusal nobody declared -- so these answer by SETTING a
#: variable and by PRINTING a word, which is also the only form a three-way
#: answer can take without inventing two more numbers.
HR_TREE="" HR_MODE="" HR_DUE="" HR_AT="" HR_WIN="" HR_OWNS=""
hold_read() {
  local f5 rest
  HR_TREE="" HR_MODE="" HR_DUE="" HR_AT="" HR_WIN="" HR_OWNS=""
  test -f "$HOLD_FILE" || return
  read -r HR_TREE HR_MODE HR_DUE HR_AT f5 rest < "$HOLD_FILE"
  case "$f5" in
    "$TAKE_PREFIX/"*) HR_WIN="$f5"; HR_OWNS="$rest" ;;
    *)                HR_WIN="";    HR_OWNS="${f5}${rest:+ $rest}" ;;
  esac
}

#: Rendered the way `owns_render` renders an absent owns list, and for the same
#: reason: "no window named" is a statement about what the announcement
#: carried, and it must not read as "its window is over".
HOLD_WIN_ABSENT="NO WINDOW NAMED -- the announcement named no take ref, so this record cannot be checked against origin and stands on its due time alone"

#: **IS THE WINDOW THIS RECORD DESCRIBES STILL LIVE AT ORIGIN?** 0 yes, 1 no,
#: 2 UNREADABLE (origin could not be reached), and the three are kept apart
#: because only one of them is safe to act on. An unreachable origin keeps the
#: refusal: a record that fell open the moment the network did is worse than
#: the stall it replaces.
#: Prints LIVE, OVER or UNREADABLE. Three words and not three numbers, for
#: the reason above -- and three and not two because only one of them is safe
#: to act on: an unreachable origin must keep the refusal standing.
hold_window_live() {
  local listing state kind ref
  test -n "$HR_WIN" || { printf 'UNREADABLE\n'; return; }
  listing=$(push_take read --remote origin 2>/dev/null) || {
    printf 'UNREADABLE\n'; return; }
  while read -r state kind ref _rest; do
    test "$ref" = "$HR_WIN" || continue
    if [ "$state" = LIVE ]; then printf 'LIVE\n'; else printf 'OVER\n'; fi
    return
  done <<<"$listing"
  printf 'OVER\n'
}

hold_write() {
  local spec="${1:-}" tree mode due owns due_at win
  test -n "$spec" || { say "usage: $0 --hold-from \"<tree> <mode> <due ISO> [<window ref>] [<owns>...]\""; exit 2; }
  #: FOUR READS, AND THE LAST TAKES THE REMAINDER OF THE LINE. The OWNS list is free
  #: text with spaces and commas in it ("gx10-2: the decision service, STT, TTS"), so
  #: it is the TAIL and never a fixed word count. The three-variable form this
  #: replaces did not ignore a fourth field -- `read` gives the last variable the
  #: rest, so the owns list landed INSIDE `$due`, the stamp stopped parsing, and the
  #: whole announcement came back as a usage error.
  read -r tree mode due owns <<<"$spec"
  test -n "$tree" && test -n "$mode" && test -n "$due" || {
    say "REFUSING: --hold-from wants three fields, <tree> <mode> <due ISO>, and may carry"
    say "  two more, in this order: the WINDOW REF (recognised by its $TAKE_PREFIX/"
    say "  prefix, never by position) and the OWNS list, the box and what it"
    say "  serves. Got: $spec"
    exit 2; }
  #: 312 (b): AND IT MAY CARRY THE WINDOW REF, between the due and the owns
  #: list, recognised by its prefix. Sniffed and not counted, for the reason
  #: the owns list is the tail: a positional field in front of free text is a
  #: field that eats the free text the first time somebody omits it.
  case "$owns" in
    "$TAKE_PREFIX/"*) win=${owns%% *}
                      owns=${owns#"$win"}
                      owns=${owns# } ;;
  esac
  case "$mode" in
    LIGHT|FULL) ;;
    *) say "REFUSING: mode must be LIGHT or FULL (the receipt prints it); got: $mode"; exit 2 ;;
  esac
  due_at=$(epoch_of "$due")
  test -n "$due_at" || {
    say "REFUSING: the due time does not parse as a stamp: $due"; exit 2; }
  mkdir -p "$HOLD_DIR" || { say "cannot create $HOLD_DIR"; exit 2; }
  #: READ, CLOSE, WRITE, THEN ASSERT THE CONTENTS. `open(p,"w").write(open(p).read()...)`
  #: emptied a 957-line results file on origin under a message claiming the opposite
  #: (2026-10-02); the lesson generalises to any record edit, and the post-assert is
  #: the half that would have caught it.
  #: THE OWNS LIST IS LAST ON THE LINE, and that position is load-bearing: it is the
  #: only field that contains spaces, so every field before it keeps the position it
  #: had before 251 and a record written by the PRE-251 tool still reads back here
  #: (its `owns` comes out empty, which `owns_render` prints as NOT DECLARED).
  owns=${owns:-$HOLD_OWNS_ABSENT}
  #: THE WINDOW FIELD IS WRITTEN ONLY WHEN THERE IS ONE, and a placeholder is
  #: NOT written in its place: a sentinel in field five would be read as the
  #: first word of the owns list by the pre-312 reader and by `hold_read`'s
  #: own prefix sniff, which is the fault this shape exists to avoid.
  if [ -n "${win:-}" ]; then
    printf '%s %s %s %s %s %s\n' "$tree" "$mode" "$due_at" "$(date -u +%FT%TZ)" "$win" "$owns" > "$HOLD_FILE"
  else
    printf '%s %s %s %s %s\n' "$tree" "$mode" "$due_at" "$(date -u +%FT%TZ)" "$owns" > "$HOLD_FILE"
  fi
  test -s "$HOLD_FILE" || { say "the hold record was not written"; exit 2; }
  say "HOLD RECORDED  tree $tree  mode $mode  due $(date -u -d "@$due_at" +%FT%TZ)"
  #: 280 STEP 1: THE DUE TIME DOES NOT TRAVEL ALONE. The record is what a reader
  #: comes back to, so the condition that ends the hold is printed beside the
  #: bound rather than left as a thing the reader has to know.
  say "  release      $(release_clause "$(date -u -d "@$due_at" +%FT%TZ)" "$RELEASE_SUBJECT_HOLDER")"
  say "  they own     $(owns_render "$owns")"
  say "  window       ${win:-$HOLD_WIN_ABSENT}"
  say "  live until   $(date -u -d "@$((due_at + HOLD_GRACE_S))" +%FT%TZ)  (due + ${HOLD_GRACE_S}s)"
  say "  file         $HOLD_FILE"
}

hold_clear() {
  if [ -f "$HOLD_FILE" ]; then
    rm -f "$HOLD_FILE"
    say "HOLD CLEARED  $HOLD_FILE"
  else
    say "NO HOLD to clear at $HOLD_FILE"
  fi
}

#: Prints the record and whether it is LIVE. Exit 0 when nothing holds, 14 when one
#: does -- the same code the routes refuse with, so a caller can ask before it starts.
#:
#: **14 AND NOT 7, FOUND 2026-10-18 BY READING THE WHOLE TABLE AND NOT THE DIFF.** The
#: first cut of 209 took 7, which `--push-docs-union` has used for UNION LINT RED since
#: the file was written. A chainer branching on 7 would have had to tell "the other box
#: holds origin, wait" from "your tree does not lint, fix it" -- two opposite remedies
#: behind one number, and the kind of thing nothing fails on until the day it matters.
#: A new exit code is chosen by listing every `exit <n>` in the file, never by picking
#: the next number the author remembers.
hold_show() {
  local tree mode due_at at owns now
  hold_read
  if [ -z "$HR_TREE" ]; then say "NO HOLD  $HOLD_FILE"; return 0; fi
  tree=$HR_TREE mode=$HR_MODE due_at=$HR_DUE at=$HR_AT owns=$HR_OWNS
  now=$(date -u +%s)
  say "HOLD  tree $tree  mode $mode  due $(date -u -d "@$due_at" +%FT%TZ)  recorded $at"
  say "  release  $(release_clause "$(date -u -d "@$due_at" +%FT%TZ)" "$RELEASE_SUBJECT_HOLDER")"
  say "  owns  $(owns_render "$owns")"
  say "  window  ${HR_WIN:-$HOLD_WIN_ABSENT}"
  if [ "$now" -lt "$((due_at + HOLD_GRACE_S))" ]; then
    say "  LIVE  for another $((due_at + HOLD_GRACE_S - now))s"
    return 14
  fi
  say "  EXPIRED  $((now - due_at - HOLD_GRACE_S))s ago -- it refuses nothing"
  return 0
}

#: **THE REFUSAL IS AN EXIT CODE THE CHAIN TESTS, never a printed line it continues
#: past.** That is this repo's oldest unlearned lesson in its newest place: a gate
#: printed GATE SHUT and the restart ran three seconds later because the chain was
#: gated on another command's exit (2026-09-25), and again on 2026-10-14 through a
#: `grep` in the pipeline, with six of Ryan's turns inside it.
assert_no_hold() {
  local route="$1" tree mode due_at at owns now
  if [ -n "$CROSS_HOLD" ]; then
    mkdir -p "$HOLD_DIR" 2>/dev/null
    printf '%s %s crossed: %s\n' "$(date -u +%FT%TZ)" "$route" "$CROSS_HOLD" \
      >> "$HOLD_CROSSINGS" 2>/dev/null
    say "CROSSING A HOLD DELIBERATELY  route $route  reason: $CROSS_HOLD"
    say "  recorded in $HOLD_CROSSINGS -- a crossing is counted, never only spoken"
    return 0
  fi
  hold_read
  test -n "$HR_TREE" || return 0
  tree=$HR_TREE mode=$HR_MODE due_at=$HR_DUE at=$HR_AT owns=$HR_OWNS
  now=$(date -u +%s)
  test "$now" -lt "$((due_at + HOLD_GRACE_S))" || {
    say "hold record EXPIRED (due $(date -u -d "@$due_at" +%FT%TZ) + ${HOLD_GRACE_S}s), not refusing"
    return 0; }
  #: ============ 312 (b): A RECORD ABOUT MY OWN WINDOW IS NOT A HOLD ON ME
  #: "A box's own record cannot refuse its own push." This record exists to
  #: carry what the OTHER box announced; one naming a window of this box's is
  #: a second copy of state this box already owns, and the first copy -- the
  #: ref at origin, read by `assert_no_take` -- is the one with a writer. Two
  #: refusals over one fact is how a box talks itself into a stall alone.
  case "$HR_WIN" in
    "$TAKE_PREFIX/$RECEIPT_DONE_INFIX-$BOX-"*|"$TAKE_PREFIX/$RECEIPT_INFIX-$BOX-"*)
      say "hold record names its own window ($HR_WIN) and this box is $BOX, so it"
      say "  refuses nothing here: the ref at origin is the copy with a writer."
      return 0 ;;
  esac
  #: ============ 312 (b): AND A RECORD WHOSE WINDOW HAS ENDED IS VOID
  #: Tonight's case: the record stood after the window it described had
  #: LANDED and its ref was gone. The due time alone could not see that --
  #: a ceiling is an upper bound, and a window that ends on its own push
  #: ends long before it. So the record is checked against the one shared
  #: thing that knows, and a void record is CLEARED rather than left to
  #: refuse the next push too.
  if [ -n "$HR_WIN" ]; then
    case "$(hold_window_live)" in
      OVER)
        say "hold record VOID: the window it describes ($HR_WIN) is no longer live at"
        say "  origin -- it landed, was released or was swept. A record is not a second"
        say "  hold; clearing it (312 (b), the seventh stall of 2026-10-30)."
        rm -f "$HOLD_FILE"
        return 0 ;;
      UNREADABLE)
        say "hold record: origin could not be read, so the window $HR_WIN cannot be"
        say "  checked and the record STANDS on its due time. A record that fell open"
        say "  the moment the network did would be the worse failure." ;;
    esac
  fi
  say "REFUSING: the other box announced a receipt and this box recorded it."
  say "  their tree $tree  mode $mode"
  #: **THE REFUSAL NAMES THE OWNS LIST, so the reader who came here asking "may I
  #: dial that service" is answered by the record and not by going to find a human.**
  #: It is printed on the REFUSAL and not only on `--hold-show` because the refusal is
  #: the line a reader quotes, and a verdict sentence carries its denominator.
  say "  they own   $(owns_render "$owns")"
  say "  that list is held by THIS SAME RECORD, not only pushes: a restart or a dial of"
  say "  anything on it runs inside their receipt. A dependency travels with the"
  say "  RESOURCE, not the diff (brief 240 amended; the gates228b incident)."
  say "  due        $(date -u -d "@$due_at" +%FT%TZ)   live until $(date -u -d "@$((due_at + HOLD_GRACE_S))" +%FT%TZ)"
  #: 280 STEP 1 ON THE REFUSAL TOO, which is the line a reader quotes: the due
  #: time above is an UPPER BOUND, and a reader who waits for it when the hold
  #: ends on a push waits eleven minutes too long (gates277), while a reader who
  #: assumes the push already happened crosses a live window.
  say "  release    $(release_clause "$(date -u -d "@$due_at" +%FT%TZ)" "$RELEASE_SUBJECT_HOLDER")"
  say "  tiebreak   $(green_tiebreak)"
  say "  window     ${HR_WIN:-$HOLD_WIN_ABSENT}"
  say "  recorded   $at   from $HOLD_FILE"
  say "  clear it with:  $0 --hold-done        (when they say the receipt is done)"
  say "  or cross it:    $0 --cross-hold \"<reason>\" $route ..."
  exit 14
}

#: **THE ANNOUNCEMENT THE OPERATOR SENDS, PRINTED FROM WHAT THE GATE ALREADY KNOWS.**
#: The gate computes the outgoing span in every route; retyping it into a message is
#: where the figures drift. The operator's job becomes copying one line.
#: **TASK 233: THE BASE IS THE MERGE-BASE, AND THE LINE SAYS WHICH ONE.**
#:
#: This counted `git diff --name-only origin/main..HEAD`, which is a TREE-TO-TREE
#: diff and therefore counts every path THE OTHER BOX changed on origin that this
#: branch still holds in its older form. Measured by gx10-1 at 2026-10-19T11:30:11Z
#: on its own 225/227/229 docs push: the gate announced **12 paths for a true span
#: of 4**, and eight of the twelve were gx10-2's and the planning session's files.
#: Staleness was excluded as the cause -- the ref had been fetched 95 s earlier --
#: so the diff form alone did it.
#:
#: THE TRAP IS THAT `A..B` MEANS TWO DIFFERENT THINGS. To `git log` it is a COMMIT
#: range and already excludes the other side's work, which is why `:606`'s
#: "outgoing commits" listing was right all along; to `git diff` the same spelling
#: is the tree pair. One notation, two semantics, and the file used both.
#:
#: CLAUDE.md's 2026-10-03 entry had already written the mirror of this for the
#: INCOMING direction ("an incoming check's base is `merge-base HEAD origin/main`,
#: never HEAD"); the outgoing direction had never been written down, here or there.
#: gx10-1 made the same error BY HAND one minute before the push, reading 7 where
#: its agent read 4.
#:
#: And the second half: every caller announced BEFORE its route's own fetch
#: (`:618`, `:643`, `:667` against the fetches at `:645` and `:668`), so the base
#: could also be stale. This fetches for itself and SAYS whether it managed to,
#: rather than printing a figure whose freshness the reader cannot see.
announce_push() {
  local route="$1" mode="${2:-}" base n stamp
  if git fetch --quiet origin 2>/dev/null; then
    stamp="fetched $(date -u +%FT%TZ)"
  else
    #: Not fatal here -- the route's own fetch is the one that gates the push, and
    #: an announcement that refused to print would cost the operator the line the
    #: other box is waiting for. It says so instead, which is the honest shape: a
    #: reader can tell "as of now" from "as of whenever this ref last moved".
    stamp="NOT FETCHED, base is as of the last fetch"
  fi
  base=$(git merge-base HEAD origin/main 2>/dev/null) || base=""
  if [ -z "$base" ]; then
    say "ANNOUNCE  $BOX  $route  SPAN UNREADABLE (no merge-base with origin/main)${mode:+  mode $mode}  tree $(tree_now)  at $(date -u +%FT%TZ)"
    say "  the span is NOT zero; it could not be computed. Do not read this as a"
    say "  small push -- re-run after a successful fetch."
    #: **ON THIS BRANCH TOO** -- a narrowing whose complement goes unwritten is how a
    #: fix lands on one arm and leaves a hole where the behaviour used to sit. The
    #: span being unreadable says nothing about what this box serves.
    #:
    #: BELOW the "NOT zero" sentence and not above it, which an existing arm
    #: taught: `test_AN_UNREADABLE_SPAN_IS_NOT_ANNOUNCED_AS_ZERO` reads the 400
    #: characters after "SPAN UNREADABLE", and this block inserted above it pushed
    #: that sentence out of the window. The arm was right and the first cut of this
    #: line was wrong -- a neighbour line printed for another reason catching a
    #: fault, which is how most of them are caught (CLAUDE.md).
    say "  owns $(owns_render "$(owns_here)")"
    return 0
  fi
  n=$(git diff --name-only "$base..HEAD" 2>/dev/null | wc -l | tr -d ' ')
  say "ANNOUNCE  $BOX  $route  ${n} path(s)${mode:+  mode $mode}  tree $(tree_now)  at $(date -u +%FT%TZ)"
  #: TASK 233 step 3: the base, so a reader can re-derive the count instead of
  #: taking the next line on faith. The old wording told the reader not to retype
  #: the span, which is the authority-asserted-in-its-own-output shape -- it is
  #: only true while the figure is right, and for 12-against-4 it was not.
  say "  base $(git rev-parse --short "$base")  (merge-base HEAD origin/main; $stamp)"
  #: TASK 251: WHAT THIS BOX SERVES, so the line the operator copies is already the
  #: four-field announcement `--hold-from` now takes. The other box pastes it back as
  #: the fourth field and its refusal can then answer a question about resources.
  say "  owns $(owns_render "$(owns_here)")"
  say "  send this to the other box before or with the push; it is the gate's own"
  say "  figures, and the base above is printed so they can be re-derived."
}

#: ----------------------------------------------------------------- THE TAKE
#:
#: **A REFUSAL ALONE MAKES THE RACE FAIR IN ONE DIRECTION ONLY** (both boxes, three
#: measured cases on 2026-10-16). The union route re-runs ruff, shadow-lint over 600+
#: files and record-check, two to four minutes, and THEN asserts origin is still an
#: ancestor; a docs push needs no receipt and retries for nothing. With three writers
#: the quiet writer loses, and each retry buys another lint's exposure (gx10-1's stage 4
#: rejected twice at exit 8 inside twenty minutes). An announcement cannot reach a
#: session already mid-push.
#:
#: **SO THE ASYMMETRY GOES IN THE GATE'S RULES AND NOT IN ANYONE'S JUDGEMENT: a
#: RECEIPTED push may TAKE origin for the length of one push, and a docs push yields to
#: a live take.** A receipted push cannot be retaken for nothing and a docs push can.
#:
#: WHY A REF AND NOT A FILE. The boxes share exactly one medium, and it is origin. A
#: marker on `main` would be the very thing being contended; a lightweight ref under
#: `refs/push-take/` is pushed and deleted without touching `main` and is read by one
#: `git ls-remote`, which is one round trip and no fetch.
#:
#: **THE EXPIRY IS IN THE REF NAME**, `<box>-<epoch>`, so a reader tells a live take
#: from a dead one without fetching the object, and a session that dies mid-push cannot
#: hold origin for the night -- the nine-day waiter's lesson pointed at a lock. A stale
#: ref is deleted by whoever next notices it, so the cleanup needs no daemon.
#:
#: WHAT THIS CANNOT SEE, stated rather than left: the PLANNING SESSION's pushes take no
#: gate, so nothing here binds them. The take makes the two BOXES' race fair; the third
#: writer is covered only by its own half of the 2026-10-16 ruling (batching its records
#: into fewer pushes and holding origin on request). A take that claimed to cover all
#: three would be a lock with a hole somebody would learn to trust.
#: 312 (d): THE THREE NAMES ARE SPELLED BY THEIR OWNER AND NOT HERE. A name
#: two components both spell will be spelled two ways (CLAUDE.md), and the
#: reader that refuses on these names now lives in `push_take.py`: a writer
#: here and a reader there is exactly how `receipt-<box>-gates240` would have
#: become a hold that holds nothing.
take_name()             { push_take name --form push   --box "$BOX" --due "$1"; }
window_take_name()      { push_take name --form window --box "$BOX" --due "$1"; }
window_done_take_name() { push_take name --form done   --box "$BOX" --due "$1"; }

#: 240: take origin for the life of a RECEIPT WINDOW. Called by
#: `arm_watcher.sh` at the arm, which is the only caller: it owns the ceiling
#: and it is what observes a kill. Prints the ref it created on stdout and
#: NOTHING else there, because its caller captures it.
take_window() {
  local sha="$1" expiry="$2" ref
  case "$expiry" in ''|*[!0-9]*) { say "--take-window wants <sha> <expiry epoch>"; exit 2; }; esac
  ref=$(push_take take --form window --box "$BOX" --due "$expiry" --sha "$sha" 2>/dev/null) || {
    ref=$(window_take_name "$expiry")
    say "WINDOW TAKE FAILED  $ref -- origin unreachable; the window holds nothing"
    #: ITS OWN CODE, not a bare 1. `arm_watcher.sh` branches on this to say
    #: "origin is NOT held for this receipt" out loud rather than arming
    #: silently, and a shared code would make that branch guess.
    return 15
  }
  printf '%s\n' "$ref"
}

#: 240: release it. Called from `arm_watcher.sh`'s `--end`, which systemd runs
#: from `ExecStopPost=` on EVERY exit path including the ceiling and a
#: SIGKILL -- so the release fires on done AND on void without a trap, which
#: is the half a bash trap cannot do because the arming process is long gone.
#: 240 (b): RE-STAMP a green receipt's window as a post-done hold. The new
#: ref FIRST and the delete SECOND, which is the whole mechanism: between the
#: two calls origin is held TWICE, and there is no instant at which it is held
#: by neither. A delete-then-create would reintroduce the gap this item exists
#: to close, with a smaller number on it and no one watching.
#:
#: Prints the new ref on stdout and nothing else there, as `take_window` does.
#: Every failure leaves the OLD ref standing and says so: an un-re-stamped
#: window expires at its ceiling, which holds origin too long, and that is the
#: safe direction. The opposite failure -- releasing the old one and failing to
#: create the new -- is the gap itself.
restamp_window() {
  local ref="$1" expiry="$2" sha new old_expiry kept grace="$2"
  case "$ref" in
    "$TAKE_PREFIX/$RECEIPT_INFIX-"*) ;;
    *) say "--restamp-window takes a window take ref, got: $ref"; exit 2 ;;
  esac
  case "$expiry" in ''|*[!0-9]*) { say "--restamp-window wants <ref> <expiry epoch>"; exit 2; }; esac
  #: **240 (c): THE HOLD IS NEVER SHORTENED.** The old ref carries its own
  #: expiry in its NAME -- the ceiling the arm took it for -- and a green
  #: receipt that finishes early must not hand back hold it already has.
  #: `max(ceiling, done + grace)`. An unreadable trailing segment is treated
  #: as ABSENT and the grace stands alone, which is the same direction every
  #: other failure in this function takes.
  old_expiry=${ref##*-}
  case "$old_expiry" in
    ''|*[!0-9]*) old_expiry="" ;;
  esac
  if [ -n "$old_expiry" ] && [ "$old_expiry" -ge "$expiry" ]; then
    expiry=$old_expiry
    kept=ceiling
  else
    kept=grace
  fi
  sha=$(git ls-remote origin "$ref" 2>/dev/null | cut -f1)
  test -n "$sha" || {
    say "WINDOW RE-STAMP FAILED  $ref is not at origin; nothing to re-stamp"
    return 15; }
  new=$(push_take take --form done --box "$BOX" --due "$expiry" --sha "$sha" 2>/dev/null) || {
    new=$(window_done_take_name "$expiry")
    say "WINDOW RE-STAMP FAILED  $new -- the old window stands and expires at ${ref##*-}"
    return 15; }
  #: The delete may fail and the hold is still correct: two refs holding
  #: origin is a stricter state than one, and the leftover is swept by
  #: `assert_no_take` the moment it expires.
  push_take release "$ref" >/dev/null 2>&1 \
    || say "WINDOW RE-STAMP: the old ref $ref survived and expires by its own name"
  #: **THE LINE SAYS WHICH WAY THE WINDOW MOVED, AND BOTH EXPIRIES ARE ON
  #: IT.** "WINDOW HELD PAST DONE" was printed on every green receipt,
  #: including the ones where the re-stamp SHORTENED the hold by half an
  #: hour, and a reader of a take listing holds the ceiling in mind -- not
  #: the done instant the sentence was true against.
  if [ "$kept" = ceiling ]; then
    say "WINDOW HELD TO ITS CEILING  $new  (green receipt; the ceiling $(take_iso "$expiry") already outlasts done plus ${WINDOW_DONE_GRACE_S}s at $(take_iso "$grace"), so the hold is LEFT where the arm put it and is NOT shortened)"
  else
    say "WINDOW HELD PAST DONE  $new  (green receipt; ${WINDOW_DONE_GRACE_S}s for its push, to $(take_iso "$expiry") -- past the ceiling$([ -n "$old_expiry" ] && printf " at %s" "$(take_iso "$old_expiry")"))"
  fi
  printf '%s\n' "$new"
}

#: **312: THIS VERB STAYS, AND IT STAYS BY NAME.** gx10-1 used it by hand four
#: times on the night of the seven stalls -- twice to free a spent done-ref
#: that was refusing this box's push -- and it is the only remedy either box
#: has for a ref that should not be there. The repair below makes a spent
#: marker release itself; it does not remove the hand that can still do it,
#: because an automatic release nobody can override is a lock with no key.
#:
#: The SHAPE GUARD is now asked of the owner rather than re-spelled: a push
#: lock pointed at this verb is still refused at 2, because the two are
#: different locks sharing a namespace and a release that deleted by shape
#: would take out a live sibling.
release_window() {
  local ref="$1" form
  form=$(push_take classify "$ref" 2>/dev/null | awk '{print $2}')
  case "$form" in
    WINDOW|DONE) ;;
    *) say "--release-window takes a window take ref, got: $ref"; exit 2 ;;
  esac
  push_take release "$ref" >/dev/null 2>&1 \
    && say "WINDOW RELEASED  $ref" \
    || say "WINDOW RELEASE FAILED  $ref -- it expires by its own name at ${ref##*-}"
}

#: 240 (b): drop my own green receipt's window, AFTER the push it was held
#: for has been verified at origin. Called from the two receipted routes and
#: nowhere else, and only `assert_no_take` ever sets the variable -- so a
#: route that never crossed a window releases nothing and says nothing.
#:
#: **AFTER `verify_at_origin` AND NOT AFTER `git push`.** The push's own exit
#: through a pipe is not the outcome (`verify_at_origin`'s own rule); a
#: release placed on the push's exit would unhold origin on a push that
#: reported success without landing, which is the one case the hold is still
#: needed for.
release_crossed_window() {
  test -n "${WINDOW_TO_RELEASE:-}" || return 0
  release_window "$WINDOW_TO_RELEASE"
  WINDOW_TO_RELEASE=""
}

#: 433: ONE READ OF ORIGIN'S TAKE REFS THROUGH THE OWNER, AND ITS EXIT IS KEPT.
#: `$@` is the whole `push_take` command, spelled at each call site.
#: 432 (3) made `read` and `holders` exit 93 with one stderr line when
#: `ls-remote` fails; a `2>/dev/null` here turned that back into an empty
#: listing, which every reader takes as "nothing is held". So stdout passes
#: through untouched, stderr is captured and shown ONLY on failure, and any
#: non-zero is 93 with "origin unreadable; no push". The message goes to
#: stderr because every caller holds this function's stdout in a `$(...)`;
#: the caller takes the exit and stops. No retry: the operator re-runs.
origin_read() {
  local err rc
  { err=$("$@" 2>&1 >&3 3>&-); rc=$?; } 3>&1
  test "$rc" -eq 0 && return 0
  say "${err:-$*: exit $rc with no error text}" >&2
  say "origin unreadable; no push" >&2
  return 93
}

#: Every live take at origin, as `<ref> <expiry>`, newest bound last. Expired refs are
#: reported separately so a caller can sweep them.
#:
#: **280 STEP 2 SPLIT THIS IN TWO AND THE SPLIT IS LOAD-BEARING.** `takes_live`
#: is consumed by `assert_no_take` through `< <(takes_live)`, whose loop reads
#: five positional fields and DELETES any ref whose first field is not `LIVE`.
#: A verdict sentence printed on this function's stdout would be read as a ref
#: row and handed to `git push --delete`. So the computation is here, the
#: journal is a file, and the verdict belongs to `takes_report` -- the
#: `--takes` entry point and nothing else.
takes_listing() {
  #: 312 (d): ONE `ls-remote`, IN ONE TOOL, WITH ONE IDEA OF LIVE. The glob,
  #: the expiry parse and the four `case` arms that used to live here are
  #: `tools/push_take.py`'s now -- and with them the rule that changed: the
  #: STATE field below is LIVE, SPENT, DEAD or UNREADABLE, and **only LIVE is
  #: a hold**. A `receipt-done-*` ref comes back SPENT at every instant,
  #: before its due as well as after, because a finished receipt cannot be
  #: retaken for nothing either: there is nothing left to take.
  #:
  #: The five fields are unchanged -- `<state> <form> <ref> <due> <sha>` --
  #: so `assert_no_take`'s loop, the journal and the verdict all read what
  #: they always read.
  origin_read push_take read --remote origin
}

#: 280 STEP 2: WHICH BOX A TAKE REF BELONGS TO, read from its NAME.
#:
#: **DONE-FIRST AND THE EXPIRY OFF THE TAIL, because a box name CONTAINS a
#: dash.** `gx10-1` would otherwise come back as `gx10` from any split on `-`,
#: and the verdict would be filed under a box that does not exist. The expiry is
#: dropped first (it is the trailing segment, which is the whole 240 mechanism),
#: then the infix, in the order the infixes' own comment demands.
box_of_ref() {
  local r=${1#"$TAKE_PREFIX/"}
  r=${r%-*}
  case "$r" in
    "$RECEIPT_DONE_INFIX-"*) r=${r#"$RECEIPT_DONE_INFIX-"} ;;
    "$RECEIPT_INFIX-"*)      r=${r#"$RECEIPT_INFIX-"} ;;
  esac
  printf '%s' "$r"
}

#: 280 STEP 2: THE JOURNAL. Writes nothing to stdout, ever -- its only caller
#: path runs inside `takes_live`, whose stdout is a parser's input.
#:
#: Two transitions are recorded, and they are the whole discriminator:
#:   SEEN  a ref that was not in the previous read of origin and is in this one
#:   GONE  a ref that was in the previous read and is not in this one
#: A ref's own name carries its expiry and its kind, so a GONE line plus `now`
#: answers "released early" against "reached its ceiling" with no guesswork --
#: and a kind of `DONE+...` answers "the receipt went green first", which is the
#: one fact that separates "released on its own push" from every other ending.
#:
#: FAILURE IS SILENT AND IS NOT A ZERO: if `$HOLD_DIR` cannot be written the
#: journal simply does not grow, and the verdict below says the record is
#: UNREADABLE rather than printing "never taken" from an absent file.
takes_note() {
  local listing="${1:-}" now line state kind ref expiry sha cur prev first count
  now=$(date -u +%s)
  mkdir -p "$HOLD_DIR" 2>/dev/null || return 0
  cur=""
  while read -r state kind ref expiry sha; do
    test -n "$ref" || continue
    cur="$cur$ref $expiry $sha $kind $state"$'\n'
  done <<<"$listing"
  prev=""
  test -f "$TAKES_LAST_FILE" && prev=$(cat "$TAKES_LAST_FILE" 2>/dev/null)
  #: THE MEMBERSHIP TEST IS ON `"<ref> "` AT A LINE START, so a ref that is a
  #: PREFIX of another (`receipt-boxA-17` against `receipt-boxA-179`) cannot be
  #: read as present. The leading newline is prepended to the haystack so the
  #: first line matches like every other.
  while read -r ref expiry sha kind state; do
    test -n "$ref" || continue
    case $'\n'"$prev" in *$'\n'"$ref "*) continue ;; esac
    printf '%s SEEN %s %s %s %s\n' "$now" "$kind" "$ref" "$expiry" "$sha" \
      >> "$TAKES_SEEN_FILE" 2>/dev/null || return 0
  done <<<"$cur"
  while read -r ref expiry sha kind state; do
    test -n "$ref" || continue
    case $'\n'"$cur" in *$'\n'"$ref "*) continue ;; esac
    printf '%s GONE %s %s %s %s\n' "$now" "$kind" "$ref" "$expiry" "$sha" \
      >> "$TAKES_SEEN_FILE" 2>/dev/null || return 0
  done <<<"$prev"
  printf '%s' "$cur" > "$TAKES_LAST_FILE.$$" 2>/dev/null \
    && mv -f "$TAKES_LAST_FILE.$$" "$TAKES_LAST_FILE" 2>/dev/null
  #: THE READ COUNTER IS THE VERDICT'S DENOMINATOR: first read, last read,
  #: count. "No take ref recorded" over two reads an hour apart is a different
  #: statement from the same words over four hundred reads across the night, and
  #: only the second is close to "nobody took one".
  first=""; count=0
  if [ -f "$TAKES_READS_FILE" ]; then
    read -r first _ count < "$TAKES_READS_FILE" 2>/dev/null || true
  fi
  case "$first" in ''|*[!0-9]*) first=$now ;; esac
  case "$count" in ''|*[!0-9]*) count=0 ;; esac
  printf '%s %s %s\n' "$first" "$now" "$((count + 1))" > "$TAKES_READS_FILE.$$" \
    2>/dev/null && mv -f "$TAKES_READS_FILE.$$" "$TAKES_READS_FILE" 2>/dev/null
  #: BOUNDED, and trimmed to the NEWEST lines: the verdict only ever reads the
  #: last transition per box, so an old sighting is history and not evidence.
  if [ -f "$TAKES_SEEN_FILE" ]; then
    line=$(wc -l < "$TAKES_SEEN_FILE" 2>/dev/null | tr -d ' ')
    case "$line" in ''|*[!0-9]*) line=0 ;; esac
    if [ "$line" -gt "$TAKES_SEEN_MAX" ]; then
      tail -n "$TAKES_SEEN_MAX" "$TAKES_SEEN_FILE" > "$TAKES_SEEN_FILE.$$" 2>/dev/null \
        && mv -f "$TAKES_SEEN_FILE.$$" "$TAKES_SEEN_FILE" 2>/dev/null
    fi
  fi
  return 0
}

#: The parser's view: the listing, byte for byte as before 280, plus the journal
#: as a side effect. `TAKES_LIVE_N` is set for `takes_report`, which calls this
#: in the CURRENT shell (the process substitution in `assert_no_take` is a
#: subshell and simply drops it, which costs that caller nothing).
TAKES_LIVE_N=0
TAKES_REFS_N=0
TAKES_LISTING=""
takes_live() {
  local state rest
  #: ONE `ls-remote` PER CALL. The listing is stashed rather than recomputed by
  #: the verdict: a second read would be a second round trip whose answer could
  #: differ from the one just printed, and a verdict about a listing the reader
  #: cannot see is the mismatched-subject family again.
  TAKES_LISTING=$(takes_listing) || exit 93
  takes_note "$TAKES_LISTING"
  TAKES_LIVE_N=0
  TAKES_REFS_N=0
  if [ -n "$TAKES_LISTING" ]; then
    while read -r state rest; do
      test -n "$state" || continue
      TAKES_REFS_N=$((TAKES_REFS_N + 1))
      case "$state" in LIVE) TAKES_LIVE_N=$((TAKES_LIVE_N + 1)) ;; esac
    done <<<"$TAKES_LISTING"
    printf '%s\n' "$TAKES_LISTING"
  fi
}

#: 280 STEP 2: THE VERDICT ON AN EMPTY `--takes`.
#:
#: **THREE CAUSES, THREE LINES, AND THE EVIDENCE BESIDE EACH.** The ref is gone
#: in all three cases; what tells them apart is the LAST TRANSITION this box
#: recorded for that box's refs:
#:
#:   a GONE `DONE+...` ref, gone before its own expiry
#:        -> RELEASED ON ITS OWN PUSH. The done-ref exists only after a green
#:           receipt, and `release_crossed_window` deletes it after
#:           `verify_at_origin` -- so an early disappearance IS the push.
#:   a GONE `DONE+...` ref whose expiry has passed
#:        -> GREEN AND NEVER PUSHED: the author took a receipt, it came back
#:           green, and the hold expired with no push crossing it.
#:   a GONE `WINDOW` ref whose expiry has passed
#:        -> EXPIRED AT ITS CEILING, which is the `--end` release on a window
#:           that ran out of time.
#:   a GONE `WINDOW` ref, gone early, with no done-ref SEEN
#:        -> ENDED BEFORE ITS CEILING AND NO DONE-REF WAS SEEN (a void, a kill
#:           or a red receipt), which is NOT the same news as a release -- and
#:           it is the ONE verdict a gap in this box's reads can produce, so it
#:           carries that caveat and the read count that bounds it. The others
#:           cannot: a done-ref seen at all proves the receipt went green, and
#:           a re-stamp never shortens a hold below its own expiry.
#:   nothing in the journal for any box
#:        -> NO TAKE REF RECORDED, with the read count that makes it a reading
#:           rather than a shrug.
#:
#: Every line is about THIS BOX'S READS and says so. A peer's receipt this box
#: never read is invisible here by construction, which is exactly the thing the
#: gates277 reader got wrong by stating it the other way round.
takes_report() {
  local b boxes seen_stamp seen_event seen_kind seen_ref seen_expiry seen_sha
  local stamp event kind ref expiry sha now first last count
  takes_live
  now=$(date -u +%s)
  #: 240 (c) + 280's amendment: TWO GREEN RECEIPTS HOLDING EACH OTHER is not a
  #: state expiry resolves, so the sentence is printed where both refs are
  #: visible rather than left in a rule nobody has open at 3 a.m.
  #: **312 RETIRED THE COUNT THAT USED TO STAND HERE.** It printed the
  #: tiebreak when two done-refs were LIVE at once -- the GREEN-AGAINST-GREEN
  #: deadlock of 2026-10-30, where each box's finished receipt read to the
  #: other's gate as a live hold and neither pushed in the order its own ref
  #: implied. A done-ref is SPENT now and is never LIVE, so the state this
  #: block described cannot occur and a count of it would print zero forever.
  #: The SENTENCE is not retired: `green_tiebreak` still rides on the hold
  #: line, because two RUNNING windows finishing together is a real question
  #: about who pushes first, and that one expiry still does not answer.
  test "$TAKES_REFS_N" -eq 0 || return 0

  first=""; last=""; count=0
  if [ -f "$TAKES_READS_FILE" ]; then
    read -r first last count < "$TAKES_READS_FILE" 2>/dev/null || true
  fi
  case "$count" in ''|*[!0-9]*) count=0 ;; esac

  if [ ! -f "$TAKES_SEEN_FILE" ]; then
    say "TAKES EMPTY  no ref at origin, and NO TAKE REF RECORDED by this box."
    if [ "$count" -le 1 ]; then
      say "  The sightings journal does not exist yet ($TAKES_SEEN_FILE), so this"
      say "  box has read origin's take refs $count time(s): the empty listing above"
      say "  is NOT evidence that a window was never taken. It is ABSENT, not zero."
    else
      say "  $count read(s) of origin's take refs between $(take_iso "$first") and"
      say "  $(take_iso "$last") recorded no take ref at all. A window opened and"
      say "  closed entirely between two of those reads would be invisible here."
    fi
    say "  the three causes this cannot yet tell apart: released on its own push,"
    say "  expired at its ceiling, never taken (brief 280 step 2)."
    return 0
  fi

  boxes=$(while read -r stamp event kind ref expiry sha; do
            test -n "$ref" || continue
            box_of_ref "$ref"; printf '\n'
          done < "$TAKES_SEEN_FILE" | sort -u)
  if [ -z "$boxes" ]; then
    say "TAKES EMPTY  no ref at origin; the journal $TAKES_SEEN_FILE holds no"
    say "  readable sighting, so this box can say nothing about which cause."
    return 0
  fi

  say "TAKES EMPTY  no ref at origin. What this box SAW, per box, from"
  say "  $TAKES_SEEN_FILE ($count read(s) since $(take_iso "$first")):"
  for b in $boxes; do
    seen_stamp=""; seen_event=""; seen_kind=""; seen_ref=""; seen_expiry=""; seen_sha=""
    while read -r stamp event kind ref expiry sha; do
      test -n "$ref" || continue
      test "$(box_of_ref "$ref")" = "$b" || continue
      seen_stamp=$stamp; seen_event=$event; seen_kind=$kind
      seen_ref=$ref; seen_expiry=$expiry; seen_sha=$sha
    done < "$TAKES_SEEN_FILE"
    test -n "$seen_ref" || continue
    case "$seen_expiry" in ''|*[!0-9]*) seen_expiry=0 ;; esac
    if [ "$seen_event" != GONE ]; then
      #: Last seen APPEARING and not gone, yet origin holds nothing now: the
      #: journal is behind its own subject (a ref deleted by another process
      #: between this read's listing and this read's note is impossible --
      #: `takes_note` ran first -- so this is a truncated or hand-edited file).
      say "  $b: last recorded $seen_event $seen_ref at $(take_iso "$seen_stamp")"
      say "      and no GONE line follows it, so the journal is INCOMPLETE for"
      say "      this box: no cause is derivable from it."
      continue
    fi
    case "$seen_kind" in
      #: `DONE*` AND NOT `DONE+*`: the form is `DONE` since 312 and was
      #: `DONE+900` before it, and this journal is appended to across that
      #: change -- a file whose old lines must keep answering.
      DONE*)
        if [ "$seen_expiry" -gt "$seen_stamp" ]; then
          say "  $b: RELEASED ON ITS OWN PUSH -- its receipt came back green and the"
          say "      hold it kept for that push was deleted at $(take_iso "$seen_stamp"),"
          say "      before its own expiry $(take_iso "$seen_expiry"). ref $seen_ref"
          say "      sha $seen_sha. Only the push it was held for crosses that ref"
          say "      (release_crossed_window, after verify_at_origin), so this is the"
          say "      push and not a ceiling."
        else
          say "  $b: GREEN AND NEVER PUSHED -- the done-ref $seen_ref reached its own"
          say "      expiry $(take_iso "$seen_expiry") and went at $(take_iso "$seen_stamp")"
          say "      with no push crossing it. sha $seen_sha. Ask before assuming it"
          say "      landed: a green receipt is ON ORIGIN only after its push."
        fi ;;
      WINDOW)
        if [ "$seen_expiry" -gt "$seen_stamp" ]; then
          say "  $b: ENDED BEFORE ITS CEILING AND NO DONE-REF WAS SEEN -- $seen_ref went"
          say "      at $(take_iso "$seen_stamp"), before its expiry $(take_iso "$seen_expiry"),"
          say "      and this box never saw a done-ref for it: a void, a kill or a red"
          say "      receipt. sha $seen_sha."
          #: **THE ONE BRANCH WHOSE EVIDENCE CAN BE A GAP IN THIS BOX'S READS,
          #: SAID HERE RATHER THAN LEFT.** A green receipt re-stamps its window
          #: to `receipt-done-...` and then deletes that ref on its own push; if
          #: BOTH of those fell between two reads, the window is simply gone
          #: early and reads exactly like a void. The other verdicts cannot be
          #: produced this way -- a done-ref seen at all proves the receipt went
          #: green -- so the caveat belongs on this line only, with the read
          #: count that bounds it.
          say "      CAVEAT: a green receipt re-stamps to receipt-done-... and then"
          say "      deletes it on its own push. If both fell between two of this box's"
          say "      $count read(s) of origin, a RELEASE reads exactly like this. The"
          say "      other verdicts cannot be produced that way."
        else
          say "  $b: EXPIRED AT ITS CEILING -- $seen_ref was released at"
          say "      $(take_iso "$seen_stamp"), at or past its expiry"
          say "      $(take_iso "$seen_expiry"); the window ran out of time and its"
          say "      own --end released the ref. sha $seen_sha."
        fi ;;
      *)
        say "  $b: a PUSH take ($seen_ref) went at $(take_iso "$seen_stamp"); those"
        say "      clear in seconds and say nothing about a receipt window." ;;
    esac
  done
}

#: ============ 345: A GREEN THAT HAS NOT PUSHED YET IS WAITED ON, NOT WALKED
#: THROUGH -- 337'S OTHER HALF, IN THE ONE READER ALL THREE ROUTES SHARE.
#:
#: **MEASURED, 2026-10-31T02:05:33Z: A DOCS PUSH WALKED THROUGH 340'S GREEN
#: DONE-REF 32 SECONDS AFTER ITS RECEIPT ENDED AND VOIDED 94 MINUTES OF
#: GATES.** The gate was not blind. `do_push_docs` called `assert_no_take
#: --push-docs`, the ref reached the `SPENT)` arm below, and THE RULE THERE
#: TOLD THE ROUTE TO PASS -- and to delete the marker on its way through, so
#: the other box's next read of origin could not even tell what had happened.
#:
#: 312 made a done-ref SPENT at every instant and that closed four stalls, on
#: an argument about COST: a finished receipt cannot be retaken for nothing, so
#: a yield rule about cost does not apply to it. What that argument missed is
#: the other cost. A green that has not pushed is still worth 58 to 95 minutes,
#: and ANYTHING that moves origin inside that gap voids it -- a DOCS commit as
#: surely as a code one, because the receipt certifies a TREE and a rebase onto
#: the new origin produces a different tree. The 02:05:33Z push was docs-only
#: and it cost 94 minutes all the same.
#:
#: So the SPENT arm learns the one thing `holders` has known since 337: under
#: the atomic swap a done ref still at origin means **a green whose push HAS
#: NOT BEGUN**. Inside its due it is a WAIT. Past its due it is abandoned and
#: swept exactly as 312 left it, which is why none of those four stalls comes
#: back and why nothing has to be released by hand.
#:
#: **THE EXEMPTION IS NARROWLY THE PUSHER'S OWN DONE-REF UNDER THE SWAP**, and
#: `--push-docs` is NOT under the swap: it moves origin while taking nothing,
#: so for it a done ref of its own box is not "the publish it was taken for"
#: -- which is precisely the route that did the damage. The two routes that
#: take a lock keep the exemption they have had since 337, in the arm below.
#:
#: **AND THE WAIT IS BOUNDED, BECAUSE ONE BLOCKING COMMAND IS BOUNDED.** This
#: brief's own measurement (see `tools/wait_on.sh`): the tool call that carries
#: a wait is capped at ten minutes, and a wait killed by its harness reports
#: NOTHING. A done ref's due can be 45 minutes out, so this route waits up to
#: nine minutes and then refuses at 19 NAMING THE REF AND ITS DUE -- the one
#: text the other box can act on, and the same code and the same remedy
#: `--land` has used since 337 (a message, or a re-run after that due).
PEER_GREEN_WAIT_MAX_S=${PUSH_PEER_WAIT_MAX_S:-540}

peer_green_wait() {
  local route="$1" ref="$2" due="$3" box="$4" now deadline waited=0 out rc
  now=$(date -u +%s)
  deadline=$(( now + PEER_GREEN_WAIT_MAX_S ))
  say "WAITING  $ref"
  say "  held by  $box     form DONE (a receipt that finished GREEN)"
  say "  due      $(take_iso "$due")"
  say "  why      under 337's swap a done ref still at origin is a green whose push"
  say "           has NOT begun. This route would move origin under it and void the"
  say "           tree it certified -- 94 minutes at 02:05:33Z on 2026-10-31, to a"
  say "           docs push that walked through this exact arm."
  say "  waiting  up to ${PEER_GREEN_WAIT_MAX_S}s, polling every ${LAND_POLL_S}s, and then refusing at 19:"
  say "           one blocking command is capped at ten minutes and a wait its harness"
  say "           kills reports nothing."
  say "  the tiebreak is a MESSAGE between the boxes: 'the push that unblocks the most"
  say "  held work goes first' is the negotiated override."
  while :; do
    now=$(date -u +%s)
    #: **THE DUE IS CHECKED FIRST, SO THE PERMISSIVE SIDE WINS A TIE.** Past
    #: its due the green is ABANDONED: the expiry is in the ref's name and this
    #: read parses it, so no hand ever has to clear it (312's repair, kept).
    if [ "$now" -ge "$due" ]; then
      say "ABANDONED after ${waited}s -- $ref reached its own due $(take_iso "$due")"
      say "  with no push, so it holds nothing now and this route proceeds."
      return 0
    fi
    #: GONE means the push it was taken for WENT: the swap released it and took
    #: a lock, and that lock is a LIVE row this loop's next pass refuses on.
    out=$(git -C "$REPO" ls-remote origin "$ref" 2>/dev/null)
    rc=$?
    if [ "$rc" -eq 0 ] && [ -z "$out" ]; then
      say "CLEARED  after ${waited}s -- $ref is GONE from origin: the push it was"
      say "  taken for has begun (337's swap), and this route proceeds."
      return 0
    fi
    if [ "$now" -ge "$deadline" ]; then
      say "REFUSING (exit 19): a green receipt of $box is STILL unpushed at origin."
      say "  ref      $ref"
      say "  held by  $box   form DONE"
      say "  due      $(take_iso "$due")  (waited ${waited}s, the ${PEER_GREEN_WAIT_MAX_S}s ceiling of one"
      say "           blocking command; its due is still ahead)"
      say "  route    $route -- nothing was taken, armed, announced or pushed."
      say "  Send the message: the ref and its due above are what the other box needs"
      say "  to release it or to say it is pushing. Or re-run after that due, when"
      say "  this read calls it abandoned by itself."
      exit 19
    fi
    sleep "$LAND_POLL_S"
    waited=$((waited + LAND_POLL_S))
  done
}

#: Refuse when ANOTHER box holds origin. `$CROSS_HOLD` overrides this too, with the
#: same recorded crossing: one override for one family of refusal, because two flags
#: for "I know, do it anyway" is how one of them gets used without reading.
assert_no_take() {
  local route="$1" state ref expiry sha mine kind tree listing
  #: **MY OWN PUSH TAKE IS SKIPPED AND MY OWN WINDOW TAKE IS NOT**, and the
  #: name is what tells them apart (brief 240 step 2). The skip below is
  #: deliberate and predates 240: a push's own in-flight 900 s take must not
  #: refuse the push that created it. A WINDOW take is
  #: `$TAKE_PREFIX/receipt-$BOX-...`, which does not match this prefix, so a
  #: box pushing while its own receipt window is open refuses itself -- "a
  #: receipt's done cannot be forgotten by its own author" -- with no second
  #: branch and nothing to keep in step.
  mine="$TAKE_PREFIX/$BOX-"
  #: 240 (b): MY OWN GREEN RECEIPT'S WINDOW, which is the one take that is
  #: held FOR the push being gated rather than against it. Only the two
  #: RECEIPTED routes may cross it, and the crossing is not a skip: the ref
  #: travels in `WINDOW_TO_RELEASE` and the route deletes it after
  #: `verify_at_origin`, so the hold ends when the push it protects has
  #: actually landed and not a moment before.
  #:
  #: A docs push of my own is NOT a receipted push and is refused by it. That
  #: is the point rather than an oversight: a docs commit of mine landing in
  #: this window moves origin under my own receipted tree exactly as the
  #: other box's would, and 2026-10-23's gates260 gap was closed by a docs
  #: push from gx10-1 doing precisely that.
  #: **312: THERE IS NO "MY OWN GREEN RECEIPT'S WINDOW" TO CROSS ANY MORE.**
  #: A `receipt-done-*` ref reads SPENT to the owner below, at every instant,
  #: so the loop deletes it before any route has to decide whether it may be
  #: crossed. `WINDOW_TO_RELEASE` therefore stays empty and
  #: `release_crossed_window` is a no-op -- kept, because a route calling a
  #: release that has become unreachable is cheaper to read than a route
  #: whose two call sites were deleted and whose next green receipt
  #: reintroduces them.
  WINDOW_TO_RELEASE=""
  #: 433: TAKEN BEFORE THE LOOP, because `< <(takes_live)` runs it in a
  #: subshell whose exit nothing reads: an unread origin would be an empty
  #: loop and a push let through. The loop reads the same bytes it always did.
  listing=$(takes_live) || exit 93
  #: **THE KIND IS A FIELD NOW (240 (c)) AND THIS READ TAKES IT.** A loop
  #: left at four names would bind `ref` to the kind and `expiry` to the
  #: ref, and the numeric test below would then refuse every take on this
  #: box with an arithmetic error -- the push gate failing CLOSED over a
  #: format change inside its own file. Named `_kind` because this loop
  #: already has a `kind` of its own, computed below from `$ref` for the
  #: refusal sentence; two different quantities must not share a name in
  #: one function.
  while read -r state _kind ref expiry sha; do
    #: **312: THE WAITER DELETES WHAT HOLDS NOTHING, AND SAYS WHICH KIND OF
    #: NOTHING IT WAS.** A spent done-ref refused two live pushes on
    #: 2026-10-30, one in each direction, and both were released BY HAND
    #: after a message. The sweep is the repair; the line is so the next
    #: reader of a refusal can see that a marker went and why.
    #:
    #: **UNREADABLE IS NOT SWEPT.** A name whose due does not parse is a
    #: name nobody can date, and deleting it would be a guess about another
    #: box's lock. It is said out loud instead, which is what the old
    #: parser's silent `continue` never did -- a ref invisible to the
    #: refusal AND to the sweep is a hold that holds nothing and reads
    #: exactly like the absence it replaces.
    if [ "$state" != LIVE ]; then
      case "$state" in
        SPENT)
          #: **337: MY OWN DONE REF IS NOT SWEPT BY THE ROUTE THAT PUBLISHES
          #: IT -- IT IS SWAPPED.** 312 deleted it here and `take_origin` took
          #: the lock a moment later, and between the two origin was held by
          #: NEITHER: measured 2026-10-30 22:01:08Z, an empty namespace read
          #: while gx10-1's push was 17 seconds into flight. A land that reads
          #: that instant sees nothing and lands on top of an unlanded green,
          #: which is what makes PRESENCE unusable as a condition. So the ref
          #: travels in `WINDOW_TO_RELEASE` and `take_origin` releases it in
          #: the SAME ref update that creates the lock.
          #:
          #: ONLY THE TWO ROUTES THAT TAKE A LOCK, because only they have a
          #: second half of the swap: `--push-docs` moves origin without
          #: taking anything, so for it a done ref of mine is swept exactly as
          #: 312 left it (and `tests/test_push_gate.py::test_240b_MY_OWN_DONE_
          #: WINDOW_NO_LONGER_REFUSES_MY_DOCS_PUSH` is that arm).
          case "$route" in
            --push|--push-docs-union)
              case "$ref" in
                "$TAKE_PREFIX/$RECEIPT_DONE_INFIX-$BOX-"*)
                  WINDOW_TO_RELEASE="$ref"
                  say "SPENT  $ref -- MINE, and THIS route is the publish it was taken"
                  say "       for, so it is not deleted here: it is released in the SAME"
                  say "       ref update that takes this push's lock (337), and there is"
                  say "       no instant in which this green holds neither marker."
                  continue ;;
              esac ;;
          esac
          #: **345: THE ONE CONDITION, AND IT IS HERE AND NOWHERE ELSE.** Every
          #: route that reaches this line is about to move origin while a
          #: GREEN sits at origin unpushed: a peer's on any route, or this
          #: box's own on `--push-docs`, which has no swap to be the second
          #: half of. `$CROSS_HOLD` is deliberately NOT consulted here and
          #: nowhere above it either -- it crosses a LIVE hold, and this is a
          #: measurement already paid for; an operator who means to spend it
          #: waits for the due in the ref's own name.
          case "$_kind" in
            DONE)
              case "$expiry" in
                ""|none|*[!0-9]*) ;;
                *) if [ "$(date -u +%s)" -lt "$expiry" ]; then
                     peer_green_wait "$route" "$ref" "$expiry" "$(box_of_ref "$ref")"
                   fi ;;
              esac ;;
          esac
          say "SPENT  $ref -- a finished receipt holds nothing (there is nothing"
          say "       left to retake), so it is not a hold and the waiter deletes it" ;;
        UNREADABLE)
          say "UNREADABLE take ref $ref -- its due time does not parse, so this box"
          say "       cannot date it and will NOT delete it. Ask the box that wrote it."
          continue ;;
      esac
      push_take release "$ref" >/dev/null 2>&1
      continue
    fi
    case "$ref" in "$mine"*) continue ;; esac
    if [ -n "$CROSS_HOLD" ]; then
      say "CROSSING A TAKE DELIBERATELY  $ref  reason: $CROSS_HOLD"
      continue
    fi
    #: 240 step 3: WHICH KIND, because the two mean different waits. A push
    #: take clears in seconds; a receipt window runs to its ceiling.
    #: DONE-FIRST in both pairs: `receipt-done-...` matches `receipt-*` too,
    #: so a running-form arm written above a done-form arm would mislabel
    #: every post-done hold as a measurement still in flight.
    #: 312: TWO KINDS REACH HERE AND NOT FOUR. The done forms are swept
    #: above, so the only live holds left are a RUNNING window and a push
    #: lock -- and the form is the owner's reading of the name, not a
    #: fourth `case` over it in this file.
    case "$_kind" in
      WINDOW)
        case "$ref" in
          "$TAKE_PREFIX/$RECEIPT_INFIX-$BOX-"*)
            kind="YOUR OWN RECEIPT WINDOW is open -- its done was never recorded" ;;
          *) kind="the other box's RECEIPT WINDOW is open" ;;
        esac ;;
      *)  kind="the other box has TAKEN origin for a receipted push" ;;
    esac
    say "REFUSING: $kind."
    say "  take     $ref"
    #: **THE TREE, AND THE FIRST VERSION OF THIS LINE RESOLVED ONLY WHERE IT
    #: WAS NOT NEEDED.** Step 1 asks the refusal to name the tree. It read
    #: `git rev-parse "$sha^{tree}"` against the LOCAL object store --
    #: which holds the other box's receipted commit only by coincidence,
    #: because `refs/push-take/*` is not in the default fetch refspec. So
    #: the resolving case was "the ref is mine" and `assert_no_take` SKIPS
    #: my own refs: **the success path and the calling path were disjoint by
    #: construction**, and `(unfetched: <sha>)` was not a rare degradation
    #: but the normal output of the only caller that prints it. Measured on
    #: its first live use, 2026-10-23, refusing gx10-1's gates251b window.
    #:
    #: A branch whose precondition is the COMPLEMENT of its caller's, which
    #: is its own shape: ask which caller reaches it, then ask whether that
    #: caller can ever satisfy it.
    #:
    #: So the object is fetched. `FETCH_HEAD` and not a named ref
    #: (gx10-1): a named probe leaves a ref behind on every refusal, and a
    #: refusal is the one path nobody watches, so the leftovers pile up
    #: exactly where they are not noticed.
    #:
    #: **BOUNDED, BECAUSE A REFUSAL MUST STAY CHEAP.** `--filter=blob:none`
    #: takes the commit and its trees and no file contents, which is all
    #: `^{tree}` needs; between two boxes sharing history it is usually
    #: nothing at all, and on a box far behind it is bounded rather than a
    #: whole clone. Every failure -- no network, an old server with no
    #: filter support, a ref deleted between the listing and now -- falls
    #: back to the sha, which is still an identity a reader can chase.
    tree=$(git rev-parse --quiet --verify "$sha^{tree}" 2>/dev/null)
    if [ -z "$tree" ] && git fetch --quiet --filter=blob:none origin "$ref" 2>/dev/null; then
      tree=$(git rev-parse --quiet --verify "FETCH_HEAD^{tree}" 2>/dev/null)
    fi
    tree=${tree:-"(unfetched: $sha)"}
    say "  tree     $tree"
    say "  expires  $(date -u -d "@$expiry" +%FT%TZ)  (in $((expiry - $(date -u +%s)))s)"
    say "  what it owns is in the announcement and the hold record, not here:"
    say "  the ref answers one question, 'is someone holding origin'."
    say "  a docs push yields to a receipted one, because a docs push can be"
    say "  retaken for nothing and a LIVE receipt cannot. That is a statement"
    say "  about a window still running: a FINISHED receipt is swept, not waited"
    say "  on, because there is nothing left in it to retake (312). Wait, or cross it with"
    say "  $0 --cross-hold \"<reason>\" $route ..."
    exit 14
  done < <(test -z "$listing" || printf '%s\n' "$listing")
}

TAKEN_REF=""

#: Take origin for this push. Non-fatal on failure: a take that cannot be pushed is a
#: race lost, not a reason to refuse a receipted push -- the gate's own ancestry check
#: is still the thing that keeps the push correct.
take_origin() {
  local ref due
  due=$(( $(date -u +%s) + TAKE_TTL_S ))
  ref=$(take_name "$due")
  #: **337: ONE ATOMIC REF UPDATE, AND THIS IS WHY PRESENCE SUFFICES.** When
  #: this route is publishing a green receipt, `assert_no_take` handed the
  #: done ref over instead of deleting it, and the release and the take go to
  #: origin as ONE transaction. A reader of the namespace at any instant then
  #: sees the done ref or the lock, never neither -- which is the whole of the
  #: yield condition, since 337 has no ancestry test to fall back on.
  #:
  #: THE OWNER DOES THE WRITE (312 (d)), because the deletion spelling is not
  #: obvious: `--delete` applies to every refspec in a push, so the atomic
  #: form is `:<ref>` beside `<sha>:<ref>` and `--atomic --delete <a> <b>:<c>`
  #: dies at `fatal: --delete only accepts plain target ref names`. A spelling
  #: that subtle belongs with the forms and not in two files.
  #:
  #: EVERY FAILURE LEAVES THE DONE REF STANDING and says so: it keeps holding
  #: origin and `release_crossed_window` drops it after `verify_at_origin`.
  #: Holding origin too long is the safe direction; the opposite failure is
  #: the gap itself (`restamp_window`'s own rule, one state along).
  if [ -n "${WINDOW_TO_RELEASE:-}" ]; then
    if push_take swap "$WINDOW_TO_RELEASE" --form push --box "$BOX" \
         --due "$due" --sha "$(git rev-parse HEAD)" >/dev/null 2>&1; then
      say "SWAPPED  $WINDOW_TO_RELEASE -> $ref  in ONE ref update (337): this green's"
      say "         done ref is released and this push's lock is taken together, so no"
      say "         reader can see an instant with neither."
      TAKEN_REF="$ref"
      WINDOW_TO_RELEASE=""
      trap '_pg_rc=$?; release_origin; ${PG_EXIT_HOOK:-:} $_pg_rc' EXIT
      return 0
    fi
    say "ATOMIC SWAP FAILED  $WINDOW_TO_RELEASE -> $ref -- the done ref STANDS and still"
    say "  holds origin (the safe direction); it is released after this push is verified"
    say "  at origin. Taking the lock on its own now."
  fi
  if git push --quiet origin "HEAD:$ref" 2>/dev/null; then
    TAKEN_REF="$ref"
    trap '_pg_rc=$?; release_origin; ${PG_EXIT_HOOK:-:} $_pg_rc' EXIT
    say "TAKEN  $ref  for ${TAKE_TTL_S}s -- a docs push on the other box now yields"
  else
    say "TAKE FAILED (origin refused the marker ref); continuing without it"
  fi
}

release_origin() {
  test -n "$TAKEN_REF" || return 0
  git push --quiet origin --delete "$TAKEN_REF" 2>/dev/null \
    && say "RELEASED  $TAKEN_REF" \
    || say "RELEASE FAILED  $TAKEN_REF -- it expires by its own name at ${TAKEN_REF##*-}"
  TAKEN_REF=""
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

#: ======== THE IMPORT SITE: ONE IMPLEMENTATION, TWO CALLERS, THE CALLER'S CODE
#:
#: `make test` is `$(UV) run pytest` and sets no `PYTHONPATH`, so from a WORKTREE the
#: live venv's editable `.pth` ABSOLUTE paths win: the run collects THIS tree's tests
#: and executes them against the MAIN checkout's code. **"My change is broken" and "my
#: tests never met my change" are the same red**, and only this reading tells them
#: apart -- and the loud failure is not the danger. The danger is a span whose imports
#: resolve in BOTH trees, which goes GREEN about the wrong tree and pushes.
#:
#: **WHY THIS FUNCTION EXISTS AND IS NOT A SECOND COPY.** `tools/four_gates.sh` states
#: the principle at its own import-site check: it ASSERTS AND DOES NOT REPAIR, because
#: setting PYTHONPATH there "would change what every gate runs, which is a bigger claim
#: than a receipt should make on its own authority; the repair belongs in the caller
#: that chose the worktree". Both callers here ARE that caller -- each chose the tree,
#: each invokes `make` itself with no caller between -- so each exports the four src
#: dirs AND then asks this function whether the export actually took. An export
#: trusted silently is the pre-312-follow-up `--land`: two guards printed, the
#: deciding one absent, and a landing that tested another tree.
#:
#: The union route had this check and `--land` needed it; the wrong repair is a second
#: copy with its own counts and its own wording, which is the very defect this
#: follow-up is about (`tests/test_push_gate.py::test_312f_THE_IMPORT_SITE_PROBE_HAS_
#: ONE_IMPLEMENTATION_AND_TWO_CALLERS` pins the count). `four_gates.sh` keeps its own
#: because it is a RECEIPT and asserts WITHOUT repairing; factoring across the two
#: files would move a receipt's refusal into the push gate, a wider span than this
#: follow-up has, and is said so in its DONE rather than left unsaid.
#:
#: **THE EXIT CODE IS THE CALLER'S ARGUMENT** and not a constant here, because the two
#: refusals are branched on by the other box's agents and they are two remedies: 13
#: says a union push would have certified another tree (retake the receipt), 18 says a
#: `--land` would have TESTED another tree (the shell the land ran from is wrong).
#:
#: **AND IT PRINTS ITS DENOMINATOR.** A `grep -qv` over the printed lines passes when
#: FEWER LINES ARE PRINTED THAN THERE ARE PACKAGES -- two of four, both inside, reads
#: clean (gx10-1, 2026-10-16, measured under the GNU grep a receipt actually gets).
#: FOUR AND NOT THREE: a brief on 2026-10-02 named three src dirs and `mind` resolved
#: to the live tree.
imports_resolve_inside() {
  local label="$1" venv="$2" src="$3" code="$4" where inside examined
  where=$(PYTHONPATH="$src" UV_PROJECT_ENVIRONMENT="$venv" UV_NO_SYNC=1 \
    "$venv/bin/python" -c 'import brain, perception, mind, body
for m in (brain, perception, mind, body):
    print(m.__name__, m.__file__)' 2>&1)
  printf '%s\n' "$where" | sed "s|^|  ${label^^}-IMPORTS |"
  examined=$(printf '%s\n' "$where" | grep -c "^[a-z]* /" || true)
  inside=$(printf '%s\n' "$where" | grep -c "^[a-z]* $REPO/" || true)
  say "$label imports: $inside of $examined resolved inside the tree, 4 expected"
  if [ "$examined" -ne 4 ] || [ "$inside" -ne 4 ]; then
    say "REFUSING: the $label's imports did not all resolve inside the tree"
    say "  being pushed ($inside inside, $examined examined, 4 expected), so it"
    say "  would have run this tree's tests against other code -- or looked at"
    say "  less than it claimed. The caller exports PYTHONPATH over this tree's"
    say "  four src dirs (brain, perception, mind, body) and runs again."
    say "  Tree $REPO, interpreter $venv/bin/python."
    say "  Four and not three: a brief on 2026-10-02 named three src dirs and"
    say "  \`mind\` resolved to the live tree."
    exit "$code"
  fi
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
  local kind="${1:-docs}" venv out rc out_lines ln creation="" stray mode _rep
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
    #: same fault one layer in. `window_receipt.sh:744-745` had this right (it said `:272-273` until 2026-10-25: a line from the untracked 423-line copy, unrelated in every tracked revision).
    #:
    #: FOUR DIRS AND NOT THREE: a brief on 2026-10-02 named three and `mind`
    #: resolved to the live tree.
    local src="$REPO/brain/src:$REPO/perception/src:$REPO/mind/src:$REPO/body/src"
    #: **AND THE IMPORT IS ASSERTED, because PYTHONPATH alone can still lose.**
    #: The rule is the worktree rule's second half: a run sets the path AND
    #: asserts `<package>.__file__` resolves inside the tree before its first
    #: verdict is believed. ONE implementation, above, called here and by
    #: `--land` with ITS OWN exit code -- 13 here, because this route's remedy
    #: is "retake the receipt" and the land's is "fix the shell you ran from".
    imports_resolve_inside union "$venv" "$src" 13
    #: THE OUTPUT IS KEPT. It was `tail -5` to stdout and nowhere else, so a red
    #: union test's 23 failures and 217 errors were UNRECOVERABLE -- gx10-1 had
    #: to reproduce the condition by hand to read them.
    local log="$REPO/.union-test.log"
    #: **`REPLAY_GATE=0`: THE UNION TEST RUNS NO REPLAY** (283 step 5, the 2026-10-25
    #: half). This route exists for a RECORD-ONLY push, and the docs-only route's
    #: requirement (CLAUDE.md) is `make lint` on the union plus `union_check.py` -- the
    #: replay selection is not part of it, and it ran here only because it is `make
    #: test`'s second invocation. Measured cost: a clean docs diff failed at exit 12 at
    #: 16:11Z on 2026-10-25 when the replay child hit a CUDA allocation failure (16
    #: kernel `NV_ERR_NO_MEMORY` lines inside the child's window, the same signature as
    #: 15:01Z, results 130's family), holding a record push hostage to GPU headroom.
    #: The gates this union owes are the gates the RECEIPT ran, and a LIGHT receipt now
    #: runs no replay either, so the two still match -- which is the argument this
    #: branch was written on.
    PYTHONPATH="$src" UV_PROJECT_ENVIRONMENT="$venv" UV_NO_SYNC=1 make test REPLAY_GATE=0 >"$log" 2>&1
    rc=$?
    #: **THE DISPLAY ENUMERATES THE CLASS; IT DOES NOT PICK A LINE BY POSITION.**
    #: Found by the gx10-2 session, 2026-10-23, against results 251: `make test`
    #: runs TWO pytest invocations -- the suite, then the replay gate ALONE
    #: (`Makefile`'s `test` target) -- and the second DESELECTS nearly everything.
    #: `tail -5` therefore always showed the replay pass. The two lines of one
    #: real run sit side by side in results 251 section 8 and are reconciled in
    #: its section 9 item 4; on gx10-2's own push the displayed line was
    #: `7 skipped, 10131 deselected in 2.20s` while `10106 passed in 599.13s`
    #: was about 400 lines UP THE SAME LOG. (Results 251 section 12.9 is named
    #: in the brief for this change; read 2026-10-23, its two owed items are
    #: `arm_watcher.sh`'s ceiling and `pytest_clock_shift --check`, so the
    #: citation for the two invocations is sections 8 and 9 and not 12.9.)
    #:
    #: **THE DEFECT WAS NOT UGLINESS: the number shown was the one that proved
    #: LEAST, and `7 skipped, 10131 deselected in 2.20s` is INDISTINGUISHABLE
    #: BY EYE FROM A UNION TEST THAT RAN NOTHING.** A failure mode and the
    #: healthy state rendering identically is this repo's own fault family.
    #:
    #: NOT "the other" tail, and not `head`/`sed -n`: picking a summary by
    #: POSITION is the same fault with a new offset, and the log's shape changes
    #: whenever the `Makefile`'s `test` target does. EVERY summary line is
    #: printed WITH ITS LINE NUMBER, preceded by the MATCH COUNT, so no reader
    #: has to know how many invocations `make test` makes and the display
    #: CARRIES ITS OWN DENOMINATOR.
    #:
    #: THE PATTERN WAS BUILT FROM REAL LOGS, not from memory: the 62 archived
    #: `gates/test.log` files under `~/bench-archive/` (2026-10-08..2026-10-23),
    #: censused 2026-10-23. 113 summary lines in all; 53 logs carry two, 7 carry
    #: one (a red first invocation never reaches the replay gate) and **2 carry
    #: NONE** -- both ending `make: *** [Makefile:69: test] Terminated`, which is
    #: precisely the run `tail -5` rendered as progress dots. `pyproject.toml`'s
    #: `addopts` carries no `-q`; the `Makefile` passes it, so pytest prints the
    #: summary BARE and not `===== ... =====` decorated. The optional `=+` prefix
    #: covers a run made without `-q`, and the `no tests ran` form is matched
    #: explicitly because it has no leading count. A loose census of every line
    #: holding `N passed|failed|skipped|deselected|xfailed|error(s)` over the
    #: same 62 files returned the same 113 lines, so the pattern is neither
    #: narrower nor wider than its subject on the population it was built from.
    local sumpat='^(=+[[:space:]]+)?([0-9]+ [a-z]+(, [0-9]+ [a-z]+)*|no tests ran) in [0-9]+\.[0-9]+s'
    local nsum
    nsum=$(grep -cE "$sumpat" "$log" || true)
    say "union test summary lines: $nsum  (every pytest summary in $log, with its line number)"
    if [ "$nsum" -eq 0 ]; then
      #: **AN EMPTY INSTRUMENT MUST NOT RENDER AS A CLEAN PASS.** Printing
      #: nothing here is the `e3b0c442` shape: a display with no subject reading
      #: as a quiet success. Two of the 62 archived logs are exactly this case.
      say "  UNION-TEST NO SUMMARY LINE FOUND -- 0 matched. The run did not finish"
      say "  UNION-TEST (both archived instances end in \`make ... Terminated\`), or"
      say "  UNION-TEST pytest's summary shape has changed. Read the whole log at"
      say "  UNION-TEST $log. The verdict below is the exit code and the anchored"
      say "  UNION-TEST FAILED count, never this display."
      say "  UNION-TEST the log's last 5 lines, for the terminated case:"
      tail -5 "$log" | sed 's/^/  UNION-TEST /'
    else
      grep -nE "$sumpat" "$log" | sed 's/^/  UNION-TEST /'
    fi
    #: THE OMISSION, NAMED BY COUNT (283 step 5): the LIGHT path prints the replay
    #: set's SIZE in place of running it, and a union line silent about that reads
    #: exactly like one that ran the arm.
    _rep=$(grep -m1 -oE '^[0-9]+/[0-9]+ tests collected' "$log" || true)
    if [ -n "${_rep:-}" ]; then
      say "union test replay-set OUT OF SCOPE: $_rep, COLLECTED AND NOT RUN (REPLAY_GATE=0)"
    else
      say "union test replay-set UNREAD: no 'N/M tests collected' line in $log -- NOT a"
      say "  zero: with REPLAY_GATE=0 the replay invocation collects instead of running,"
      say "  so a missing count means that collection did not happen or the marker"
      say "  stopped matching, and the omission is unmeasured."
    fi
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
    say "union test SKIPPED: the span classifies FULL, whose receipt ran its gates (lint, test, test-clock-span, the replay arms)"
  fi
}

do_prepare() {
  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
  local before mb onto
  before=$(git rev-parse HEAD)
  onto=$(git rev-parse origin/main)
  git pull --rebase --quiet origin main || { say "REBASE FAILED (conflict or dirty tree)"; exit 3; }
  assert_clean
  mb=$(git merge-base "$before" origin/main)
  say "local-before   $before"
  say "origin/main    $(git rev-parse origin/main)"
  say "merge-base     $mb"
  #: 283 STEP 1: THE BASE LEAVES THIS PROCESS. `$mb` is the value the verdict two lines
  #: down is computed from, and until this landing it existed only for the length of
  #: this function -- which is why the union route, a receipt later, had to recompute it
  #: from a tree that had already been rebased and got origin/main.
  prepare_ref_write "$mb" "$before" "$onto" "$(git rev-parse HEAD)" \
    || { say "REFUSING: the prepared base could not be written to $PREPARE_REF_NS/ -- a"
         say "  prepare whose base did not persist hands the union route the empty span"
         say "  283 exists to end, and it would do so silently"; exit 16; }
  union_verdict "$mb" origin/main
  say "incoming verdict $? (0 docs-only, 3 CODE ARRIVED -> receipt AFTER this rebase, 4 a read dependency, 2 population)"
  say "RECEIPT-TREE   $(tree_now)"
  say "RECEIPT-HEAD   $(git rev-parse HEAD)"
  say "outgoing commits:"
  #: TASK 233 READ THIS AND LEFT IT: `A..B` IS A COMMIT RANGE TO `git log` and a
  #: TREE PAIR to `git diff`. One notation, two semantics. The log form already
  #: excludes the other box's commits, so this line was right while
  #: `announce_push`'s identical-looking spelling was wrong by 12 against 4. It is
  #: NOT changed to a merge-base: it does not need one, and rewriting correct code
  #: to look like the fix is how the next reader learns the wrong rule.
  git log --oneline "$(git rev-parse origin/main)..HEAD" | sed 's/^/  /'
}

do_push() {
  local want="${1:-}" have
  test -n "$want" || { say "usage: $0 --push <receipted-tree-id>"; exit 2; }
  assert_clean
  #: 209: BEFORE ANY WORK. A hold the operator was told about refuses here, and a
  #: receipted push TAKES origin for its own length so a docs push elsewhere cannot
  #: land inside it.
  assert_no_hold --push
  assert_no_take --push
  announce_push --push
  take_origin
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
  #: 283 step 1: the base dies with the landing it was taken for.
  prepare_ref_clear
  release_crossed_window
}

do_push_docs_union() {
  local want="${1:-}" mb inc base prepared
  test -n "$want" || { say "usage: $0 --push-docs-union <receipted-tree-id>"; exit 2; }
  assert_clean
  #: 209: the take goes BEFORE the union lint and not after it. The lint is the two
  #: to four minutes this route loses the race in, so a take armed after it would
  #: guard the one second that was never the problem -- the arm-before-the-stop
  #: shape of `four_gates.sh`'s restart guard, in a push.
  assert_no_hold --push-docs-union
  assert_no_take --push-docs-union
  announce_push --push-docs-union
  take_origin
  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
  mb=$(git merge-base HEAD origin/main)
  #: 283 STEP 1: THE PERSISTED BASE WINS WHEN IT IS ABOUT THIS TREE, and the route says
  #: which one it used. `$mb` is kept and PRINTED BESIDE IT rather than dropped, because
  #: the two agreeing is the normal case (nobody prepared) and the two DIFFERING is the
  #: whole defect: the difference is the span that was invisible.
  prepared=$(prepare_ref_base_for_head "$want") || prepared=""
  if [ -n "$prepared" ]; then
    base="$prepared"
    say "union base: the PERSISTED pre-rebase base $base from $PREPARE_REF_NS/base"
    say "  (its prepare rebased $(prepare_ref_read head) onto $(prepare_ref_read onto)"
    say "   and produced $(prepare_ref_read result), which is HEAD now)"
    say "  computed-today base would have been $mb -- $(test "$base" = "$mb" && echo 'the same commit' || echo 'A DIFFERENT COMMIT, and the span between them is what a recomputed base cannot see')"
  else
    base="$mb"
    say "union base: computed here, $base (merge-base HEAD origin/main), because"
    say "  $(prepare_ref_why "$want")"
    say "  -- so this route computes the base as it did before 283, which is the right"
    say "  answer for this shape and not a fallback nobody noticed"
  fi
  union_verdict "$base" origin/main
  inc=$?
  say "incoming verdict $inc (must be 0: docs-only with no read dependency; 5 is an empty span over a moved origin, which means the base is wrong)"
  test "$inc" -eq 0 || { say "REFUSING: the incoming span is not docs-only; retake the receipt"; exit 5; }
  git pull --rebase --quiet origin main || { say "REBASE FAILED"; exit 3; }
  assert_clean
  assert_code_subtrees_match "$want"
  union_lint code
  git merge-base --is-ancestor origin/main HEAD || { say "REFUSING: origin moved again"; exit 5; }
  git push --quiet origin HEAD:main || { say "PUSH REJECTED"; exit 8; }
  verify_at_origin
  prepare_ref_clear
  release_crossed_window
}

#: ===================== BRIEF 312 / DECISION 122: THE LIGHT LAND ============
#:
#: Ryan, 2026-10-29 23:57Z, "Agree in full": the receipt ceremony is dropped
#: for a span the classifier calls LIGHT. **THE WHOLE ROUTE IS LINT, TEST,
#: PUSH.** No hold record is written or read, no `refs/push-take/*` ref is
#: taken, no announcement is sent, no `.precheck/<tree-id>` is required, and
#: neither `tools/window_receipt.sh` nor `tools/four_gates.sh` is called.
#:
#: **THE MODE IS THE CLASSIFIER'S AND THERE IS NO FLAG FOR IT.** There is no
#: `--light`: `receipt_mode.py`'s own docstring is the argument ("a mode a
#: caller passes is a mode a caller gets wrong at 2 a.m."), and the whole
#: evening of 2026-10-15 is the evidence. `$PUSH_RECEIPT_MODE` names WHICH
#: tool answers, the way `$ARM_WATCHER_PUSH_GATE` names this one -- never
#: what it answers.
RECEIPT_MODE_TOOL=${PUSH_RECEIPT_MODE:-$REPO/tools/receipt_mode.py}

#: 0 LIGHT, 1 FULL, anything else FULL -- the expensive side on an unreadable
#: span, which is `union_mode`'s rule and is not respelled with a different
#: default one function down.
land_mode() {
  PYTHONPATH= python3 "$RECEIPT_MODE_TOOL" --repo "$REPO" >/dev/null 2>&1
  case $? in
    0) printf 'LIGHT\n' ;;
    *) printf 'FULL\n' ;;
  esac
}

#: ===== BRIEF 337: A CODE LAND YIELDS TO A RECEIPT IT WOULD VOID ============
#:
#: **THE FACT.** 312's LIGHT land takes no `refs/push-take/*` window and
#: announces nothing, so it is invisible to the other box's live receipt until
#: it has voided it. 2026-10-30: gx10-2's 332 (code in `brain/`, `mind/`,
#: `tests/rules/`) landed while gx10-1 held a live receipt window; that receipt
#: went green (11,445 passed) and was correctly discarded by `--prepare`'s
#: incoming verdict 3. Twelve minutes of gates, and nothing either box did was
#: wrong. The asymmetry was the wrong way round: a DOCS push, retakable for
#: nothing, yields (`assert_no_take`, exit 14), while a CODE land -- the one
#: thing that can void a receipt -- did not.
#:
#: **FOUR THINGS WERE LEARNT BY USING IT, each of which deleted a rule written
#: before it**, and they are the whole design:
#:
#:   1. THE RE-READ IS AT THE PUSH BOUNDARY, INSIDE THE TOOL. A check taken
#:      once before the gates is stale by the push: the gates run some twelve
#:      minutes and origin moved every few minutes on 2026-10-30. The rule as
#:      first written -- check, then gate, then push -- would have caught
#:      NEITHER of that night's two actual failures.
#:   2. THE ACTION AT THE BOUNDARY IS WAIT, NOT ABORT (gx10-1's correction): a
#:      peer receipt going live mid-gate does not invalidate this tree, only
#:      origin MOVING does, and several of that day's windows ended spent with
#:      no push at all. So the gates run to completion and the wait is at the
#:      boundary, where it costs wall clock and nothing else. A peer window
#:      that appeared and cleared mid-gate costs exactly one `ls-remote`.
#:   3. PRESENCE IS THE WHOLE CONDITION, AND THERE IS NO ANCESTRY TEST. An
#:      earlier form compared the done ref's target to `origin/main`;
#:      `--push-docs-union` composes a NEW commit over the peer's docs, so
#:      neither the sha nor the tree matches what lands (measured: gx10-1's
#:      done ref pointed at d573a623 / tree d0c1b7da and what landed was
#:      295a868c / tree f0418853) and an ancestry test reads "unlanded for
#:      ever" after every union push. The publishing push swaps the done ref
#:      for its lock in ONE ref update (`take_origin`), so presence is enough:
#:      there is no instant in which an unlanded green has neither marker.
#:   4. A MOVED ORIGIN WHOSE INCOMING SPAN IS DOCS-ONLY IS REBASED AND RETRIED
#:      HERE, never handed back as exit 8. 336 went green on three bases and
#:      lost the push each time to a docs commit, two of them the planning
#:      session's: five gate runs, about 61 minutes of green tests, for one
#:      landing.
#:
#: So a reader sees exactly one of four, and `push_take.py holders` is the
#: reading: a live `receipt-*` (gates running: WAIT), a `receipt-done-*` inside
#: its due (green, unpushed, its push not yet begun: WAIT), a bare lock (a push
#: in flight: WAIT it out, seconds), or nothing (landed or abandoned: LAND). A
#: done ref PAST its due is ABANDONED -- permissive, and said out loud naming
#: the ref, because that is the one state a human says to another human.
#:
#: **AND THE REFUSAL NAMES THE REF AND ITS DUE TIME, ALWAYS.** The waiting box
#: can only choose between waiting and asking if the text says what is holding
#: and until when: every hand-release between the two boxes on 2026-10-30 was
#: possible only because the refusal named its subject.

#: The margin past a hold's own end. A hold's `until` is already the number
#: both carriers of that window agree on (a window's due plus the inter-box
#: rule's 900 s, a done ref's or a lock's own due); this is the slack for a
#: push that is landing AT its ceiling, and it is small because the remedy at
#: the ceiling is a message and not a longer wait.
#: `PUSH_LAND_MARGIN_S` BESIDE `PUSH_LAND_POLL_S`, AND BOTH ARE TEST SEAMS AND
#: NOTHING ELSE. The ceiling arm has to reach a ceiling: at the real margin
#: every run of it would cost two minutes of wall clock, and a test nobody runs
#: is the gate that lived in /tmp. Named, so an operator who moves either is
#: choosing to.
LAND_WAIT_MARGIN_S=${PUSH_LAND_MARGIN_S:-120}
#: THE POLL, AND `PUSH_LAND_POLL_S` IS THE TEST SEAM AND NOTHING ELSE -- the
#: same role `PRECHECK_UV` and `FOUR_GATES_MODE_TOOL` play. A wait whose
#: contended path cannot be driven is a wait nobody has seen work.
LAND_POLL_S=${PUSH_LAND_POLL_S:-10}
#: How many docs-only rebases this route will do before it gives up and hands
#: back the push rejection. THREE because 336 lost three in a row on one
#: evening and a bound that cannot be reached by the measured case is not a
#: bound; past it the honest answer is exit 8 and a message.
LAND_REBASE_RETRIES=3

#: ONE `ls-remote`, IN THE OWNER, WITH THE LANDER'S OWN QUESTION (312 (d)).
#: `holders` prints `<verdict> <form> <box> <due> <until> <ref>` and NO SHA, so
#: this route cannot resolve an object even by accident -- which is the
#: structural half of "there is no ancestry test".
land_holders() { origin_read push_take holders --box "$BOX" --remote origin; }

#: The hold in force, or nothing. **THE ONE THAT ENDS LAST**, because every
#: hold must clear before this push may go and the ceiling has to be the one
#: that outlasts the others.
land_hold_subject() { awk '$1 == "HOLD"' | sort -k5,5n | tail -1; }

#: CODE or DOCS, into `LAND_SPAN_KIND`. Only a CODE span can void a peer's
#: receipt, so only a CODE span yields; a docs-only land proceeds exactly as
#: today. The base is the MERGE-BASE and not `origin/main`: this runs BEFORE
#: any rebase, where the two are different commits, and `--push-docs`'s
#: comment is the record of a check whose soundness depended on where it ran.
LAND_SPAN_KIND=CODE
land_span_kind() {
  local base rc
  base=$(git merge-base HEAD origin/main 2>/dev/null)
  if [ -z "$base" ]; then
    LAND_SPAN_KIND=CODE
    say "  span CODE -- the merge-base with origin/main is UNREADABLE, so the"
    say "       expensive side is taken (union_mode's rule, not a default here)"
    return 0
  fi
  union_verdict "$base" HEAD --direction outgoing >/dev/null 2>&1
  rc=$?
  case "$rc" in 0) LAND_SPAN_KIND=DOCS ;; *) LAND_SPAN_KIND=CODE ;; esac
  say "  span $LAND_SPAN_KIND -- outgoing verdict $rc over $base..HEAD (0 is docs-only"
  say "       with no read dependency; anything else can void a receipt)"
}

#: The boundary read's own lines, printed once per attempt: what is at origin
#: and what this box is doing about each of them. ABANDONED is here and not in
#: the wait loop because it is a statement, not a wait.
land_boundary_lines() {
  local verdict form box due until ref n=0
  while read -r verdict form box due until ref; do
    n=$((n + 1))
    case "$verdict" in
      HOLD)
        say "  HOLD       $ref  ($form, $box, due $(take_iso "$due"))" ;;
      ABANDONED)
        say "  ABANDONED  $ref -- a green receipt of $box whose own due time"
        say "             $(take_iso "$due") has passed with no push. Treating it as"
        say "             PERMISSIVE and landing: the expiry is in the ref's name and"
        say "             this read parses it, so nothing has to clear it by hand." ;;
      MINE)
        say "  MINE       $ref -- this box's own ref holds nothing against this box" ;;
      UNREADABLE)
        say "  UNREADABLE $ref -- its due does not parse, so this box cannot date it"
        say "             and will not wait on it. Ask the box that wrote it." ;;
      DEAD)
        say "  DEAD       $ref -- past its own expiry, so it holds nothing" ;;
    esac
  done < <(printf '%s\n' "$1")
  test "$n" -gt 0 || say "  (the namespace is EMPTY: nothing at origin holds anything)"
}

#: WAIT, THEN LAND -- or refuse at the ceiling naming the ref and its due.
land_yield() {
  local rows row verdict form box due until ref ceiling now waited=0 gone
  say "boundary: re-reading $TAKE_PREFIX/ immediately before the push (the gates are"
  say "  already green; a check taken before them is stale by twelve minutes)"
  land_span_kind
  #: **ONE `ls-remote` PER ATTEMPT, AND THE LINES AND THE VERDICT READ THE SAME
  #: ONE.** The brief's words are "`ls-remote` on the namespace is the whole
  #: read"; two calls would also be two instants, and a report that named one
  #: instant while the decision was taken in another is this repo's own
  #: printed-listing fault with a clock in it.
  rows=$(land_holders) || exit 93
  land_boundary_lines "$rows"
  row=$(printf '%s\n' "$rows" | land_hold_subject)
  if [ -z "$row" ]; then
    say "YIELD none -- no peer ref holds origin at this instant, and PRESENCE is the"
    say "  whole condition (337: no ancestry test, because a union push composes a new"
    say "  commit and an ancestry test would read 'unlanded' for ever)."
    return 0
  fi
  read -r verdict form box due until ref <<<"$row"
  if [ "$LAND_SPAN_KIND" != CODE ]; then
    say "YIELD not required -- $ref ($form, $box, due $(take_iso "$due")) is holding"
    say "  origin, and this span is DOCS-ONLY: it cannot void that receipt. A docs span"
    say "  proceeds exactly as it did before 337."
    return 0
  fi
  #: **THE CEILING IS THE FIRST SUBJECT'S AND IS NEVER EXTENDED, and that is
  #: the starvation bound rather than an oversight.** A hold that simply
  #: EXPIRES ends the wait by holding nothing -- so the only way to reach this
  #: ceiling is a peer that RENEWS: a re-stamped window, or one receipt taken
  #: after another. That is exactly the case the brief sends to a message
  #: ("two boxes both yielding to continuous receipts would starve one"), so
  #: the wait stops at the ceiling of the hold it started on and says what is
  #: holding NOW.
  ceiling=$(( until + LAND_WAIT_MARGIN_S ))
  say "WAITING  $ref"
  say "  held by  $box     form $form"
  say "  due      $(take_iso "$due")"
  say "  holds to $(take_iso "$until"), so this land waits to $(take_iso "$ceiling")"
  say "           (that plus the ${LAND_WAIT_MARGIN_S}s margin), polling every ${LAND_POLL_S}s"
  say "  why      this span is CODE and would void that receipt. The gates above are"
  say "           already green, so the wait costs this box wall clock and nothing"
  say "           else -- and a peer window that ends spent costs one ls-remote."
  say "  the tiebreak is a MESSAGE between the boxes: 'the push that unblocks the most"
  say "  held work goes first' is the negotiated override, since two boxes both"
  say "  yielding to continuous receipts would starve one."
  while :; do
    now=$(date -u +%s)
    if [ "$now" -ge "$ceiling" ]; then
      say "REFUSING (exit 19): the peer receipt is STILL at origin at its ceiling."
      say "  ref      $ref"
      say "  form     $form   held by $box"
      say "  due      $(take_iso "$due")"
      say "  held to  $(take_iso "$until")  (ceiling $(take_iso "$ceiling"), waited ${waited}s)"
      say "  This tree is still green and nothing was taken, armed or announced. Send"
      say "  the message: the ref and its due time above are what the other box needs"
      say "  to release it or to say it is pushing, and the tiebreak is 'the push that"
      say "  unblocks the most held work goes first'."
      exit 19
    fi
    sleep "$LAND_POLL_S"
    waited=$((waited + LAND_POLL_S))
    rows=$(land_holders) || exit 93
    row=$(printf '%s\n' "$rows" | land_hold_subject)
    if [ -z "$row" ]; then
      #: **WHY IT CLEARED, AND NOT ONLY THAT IT DID.** A ref that was RELEASED
      #: and a ref that merely ran out are different facts about the other box
      #: -- the first says its push went, the second says its window ended
      #: spent -- and the reader of this log is choosing whether to send a
      #: message. The verdict is read back from the same listing the decision
      #: was taken on, never re-derived here.
      gone=$(printf '%s\n' "$rows" | awk -v r="$ref" '$6 == r { print $1 }')
      if [ -n "$gone" ]; then
        say "CLEARED  after ${waited}s -- $ref is still at origin and now reads $gone,"
        say "  which holds nothing, and no other ref holds: this lands."
      else
        say "CLEARED  after ${waited}s -- $ref is GONE from origin (released) and no"
        say "  other ref holds: this lands."
      fi
      return 0
    fi
    read -r verdict form box due until ref <<<"$row"
    say "  still held after ${waited}s: $ref ($form, $box, due $(take_iso "$due"))"
  done
}

#: THE PUSH BOUNDARY, WITH THE YIELD AND THE DOCS-ONLY RETRY INSIDE IT.
#:
#: `$1` is the tree the gates were green about, and it is asserted again after
#: every rebase: an incoming docs-only span cannot move a code subtree, so the
#: assertion costs nothing and is what makes "rebase and retry" a claim about
#: the tested tree rather than about a tree with the same name.
land_push() {
  local want_tree="$1" tries=0 base inc head
  while :; do
    git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
    land_yield
    #: **ORIGIN'S POSITION IS RE-READ AFTER THE WAIT, AND THE FIRST VERSION OF
    #: THIS LOOP READ IT BEFORE.** `land_yield` can sit for minutes; the ref
    #: fetched above it is then exactly the stale reading 337 exists to end --
    #: FOUND BY THE ARM THAT DRIVES A PEER LANDING CODE WHILE THIS BOX WAITS
    #: (`tests/test_push_gate.py::test_337_ORIGIN_MOVING_WITH_CODE_WHILE_THE_
    #: LAND_WAITS_RE_PREPARES`): the ancestry check passed against a ref from
    #: before the wait, the push was rejected, and the span was then computed
    #: against that same stale ref and came back DOCS-ONLY over a code move.
    #: One fetch per decision, taken at the instant of the decision.
    git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
    if git merge-base --is-ancestor origin/main HEAD; then
      head=$(git rev-parse HEAD)
      say "pushing  $head  tree $(tree_now)"
      if git push --quiet origin HEAD:main; then
        verify_at_origin
        return 0
      fi
      say "PUSH REJECTED -- origin moved between the ancestry check and the push itself"
    else
      say "ORIGIN MOVED: origin/main is not an ancestor of HEAD"
    fi
    #: AND AGAIN HERE, for the same reason one line up: a push that lost the
    #: race lost it to a commit this process has not fetched.
    git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
    #: WHAT ARRIVED decides, and it is the union route's OWN verdict rather
    #: than a second idea of "docs-only" in this function.
    base=$(git merge-base HEAD origin/main)
    union_verdict "$base" origin/main
    inc=$?
    say "incoming verdict $inc (0 docs-only, 3 CODE ARRIVED, 4 a read dependency)"
    if [ "$inc" -ne 0 ]; then
      say "RE-PREPARING: CODE arrived, so the green above is about another base and no"
      say "  rebase can carry it. The existing --prepare verdict follows."
      do_prepare
      say "REFUSING (exit 5): origin/main is not an ancestor of HEAD -- it moved and"
      say "  CODE arrived. The rebase is done and its verdict is above; run --land"
      say "  again on this tree and the gates run on the base that is now origin's."
      exit 5
    fi
    tries=$((tries + 1))
    if [ "$tries" -gt "$LAND_REBASE_RETRIES" ]; then
      say "PUSH REJECTED after $LAND_REBASE_RETRIES docs-only rebases inside this one"
      say "  run. Origin is moving faster than this route can land; the remedy is a"
      say "  quiet window negotiated by message, which is how 336 landed."
      exit 8
    fi
    say "DOCS-ONLY MOVE ($tries of $LAND_REBASE_RETRIES): rebasing and retrying INSIDE"
    say "  the tool. This is the exit-8 churn 336 paid five gate runs for: a docs commit"
    say "  that moves origin cannot invalidate a green, so it must not cost one."
    git pull --rebase --quiet origin main || { say "REBASE FAILED"; exit 3; }
    assert_clean
    assert_code_subtrees_match "$want_tree"
  done
}

#: ===================== BRIEF 348: A LIGHT LANDING SURVIVES THE CLOCK ======
#:
#: **THE FACT.** A LIGHT land ran lint and test and no clock shift, so 345
#: landed LIGHT (0e09d204e) with arms in `tests/test_wait_on.py` that read a
#: ref's expiry off the test's SHIFTED clock and handed it to an unshifted
#: `wait_on.sh`. Every gate 345 ran was green; 340's FULL receipt (gates340b,
#: 06:20:23Z on 2026-10-31, 98 minutes) ended `test-clock 2` on them, and 340
#: had never touched the file. So the cost of a LIGHT clock seam landed on
#: whoever ran the next FULL receipt, and nothing told them it was imported.
#:
#: `$PUSH_SPAN_TESTS` names WHICH selector answers, the way
#: `$PUSH_RECEIPT_MODE` names the classifier -- never what it answers.
SPAN_TESTS_TOOL=${PUSH_SPAN_TESTS:-$REPO/tools/span_tests.py}

#: The paths this span changed, one per line, against the merge-base with
#: origin/main -- the base `span_tests.py` and `receipt_mode.py` both use.
land_span_paths() {
  local base
  base=$(git -C "$REPO" merge-base origin/main HEAD 2>/dev/null) || return
  git -C "$REPO" diff --name-only "$base" HEAD
}

#: **PROVENANCE, NOT GUILT** (348 item 2). Every red test FILE in the logs
#: named, that this span did not change, is printed with the commit that last
#: changed it -- so the next author reads "imported from 345" instead of
#: debugging their own span for an hour. Read from `FAILED`/`ERROR` lines and
#: from the `path:lineno:` lines `--tb=line` and a long traceback both write.
imported_reds() {
  local span f h subj brief n=0
  span=$(land_span_paths) || { say "IMPORTED RED: (the span could not be read, so provenance is not printed)"; return 0; }
  for f in $(cat "$@" 2>/dev/null \
             | sed -nE -e 's/^(FAILED|ERROR) (tests\/[^: ]+\.py).*/\2/p' \
                       -e 's/^([^ ]*\/)?(tests\/[^: ]+\.py):[0-9]+: .*/\2/p' \
             | sort -u); do
    if printf '%s\n' "$span" | grep -qxF -- "$f"; then continue; fi
    h=$(git -C "$REPO" log -1 --format=%h -- "$f" 2>/dev/null)
    subj=$(git -C "$REPO" log -1 --format=%s -- "$f" 2>/dev/null)
    case "$subj" in
      [0-9]*:*) brief="brief ${subj%%:*}" ;;
      *)        brief="${subj:0:60}" ;;
    esac
    say "IMPORTED RED: $f last changed by ${h:-<untracked>} (${brief:-no commit}), not in this span"
    n=$((n + 1))
  done
  test "$n" -eq 0 || say "  ($n red file(s) above were not changed by this span: read their commit first)"
}

#: 661b (E): does THIS box hold the replay gate's recordings? The archive and
#: the two sequences are `tests/replay/test_perception_gate.py`'s (`ARCHIVE`,
#: `SEQUENCES`; a test holds them equal). `LAND_REPLAY_ARCHIVE` is a test's seam.
LAND_REPLAY_ARCHIVE=${LAND_REPLAY_ARCHIVE:-$HOME/bench-archive/31}
land_has_replay_recordings() {
  local seq
  for seq in 34-c3-one-person 34-c3-enter-dwell-leave; do
    [ -d "$LAND_REPLAY_ARCHIVE/$seq" ] && return 0
  done
  #: `false`, not a numbered return: the exit-code table reads every number
  false
}

#: 348 item 1: `make test-clock` over the span's OWN test files. Called after
#: `make test` and before `land_push`, with the guards array. Exits 20 on a red
#: and 21 when the span's test set cannot be read (never a silent skip).
land_clock_span() {
  local dir rc n files out
  dir=$(mktemp -d "${TMPDIR:-/tmp}/land-clock-span.XXXXXX") || {
    say "REFUSING: no temp dir for test-clock-span"; exit 21; }
  PYTHONPATH= python3 -B "$SPAN_TESTS_TOOL" --repo "$REPO" \
    --reached-out "$dir/reached" > "$dir/span.txt" 2>&1
  rc=$?
  case "$rc" in
    0|4) : ;;
    *) cat "$dir/span.txt"
       say "test-clock-span UNMEASURED (span_tests.py exited $rc)"
       say "REFUSING: the span's test files could not be READ, which is not an empty set (exit 21)"
       exit 21 ;;
  esac
  n=$(grep -c . "$dir/reached" 2>/dev/null)
  if [ "${n:-0}" -eq 0 ]; then
    say "test-clock-span none -- no test file is reached by this span, so nothing ran"
    say "  under the shift (span_tests.py exit $rc). The whole-tree clock run is FULL's."
    return 0
  fi
  files=$(paste -sd' ' "$dir/reached")
  say "test-clock-span: $n test file(s) this span reaches, at +30/+180/+400 days, the 04:00 edge and 01:30 local (night)"
  say "  (whole-tree arms excluded: their shift is FULL's). Logs: $dir/test-clock.*.log"
  out=$(env "${guards[@]}" make test-clock CLOCK_TESTS="$files" CLOCK_LOG="$dir/test-clock" 2>&1)
  rc=$?
  printf '%s\n' "$out"
  say "test-clock-span $rc"
  if [ "$rc" -ne 0 ]; then
    #: 804: THE ARMS' FINDINGS, NOT THEIR DECLARED ARTEFACTS. The 06:21Z 798b
    #: gate named the perception_views thumbnail test (an ARTEFACTS entry of
    #: pytest_clock_shift.py, red at every offset by design and first in the
    #: log) as first_red, and IMPORTED RED listed the artefacts' files, while
    #: the arm was red only on the gateway race. `--findings` drops them; the
    #: raw logs are read only if that tool itself could not run.
    local reds=("$dir"/test-clock.*.log)
    if PYTHONPATH= python3 -B "$HERE/pytest_clock_shift.py" --findings "$dir"/test-clock.*.log \
         > "$dir/findings.txt" 2>"$dir/findings.err"; then
      reds=("$dir/findings.txt")
    else
      say "  (the findings could not be read -- $(head -c 200 "$dir/findings.err") -- so the raw logs are named)"
    fi
    imported_reds "${reds[@]}"
    GATE_FIRST_RED=$(gate_first_red_in "${reds[@]}") || GATE_FIRST_RED="test-clock-span(no_test_id)"
    say "REFUSING: test-clock-span is RED (exit $rc) -- a test this span reaches fails"
    say "  under the clock shift. NOTHING WAS PUSHED. (exit 20)"
    exit 20
  fi
}

#: ============== BRIEF 353: A LAND DOES NOT SIT ON THE NIGHTLY ==============
#:
#: **THE FACT.** The 10-25 and 10-30 nightlies were red because a worker's
#: `--land` and `hexapod-nightly-receipt.timer` (`OnCalendar=09:30:00 UTC`,
#: oneshot) ran full suites on this box at once and each voided the other's
#: census arm (350 measured it: pytest-1139 and pytest-1140 together).
#: `arm_watcher.sh --timer-grid` already refuses a FULL window an in-scope
#: timer would elapse inside; until 353 this route had no such check. So,
#: BEFORE the first gate, the land runs THAT predicate (one owner, called, not
#: copied) over its own predicted ceiling, and on a collision it WAITS instead
#: of refusing: the land is cheap to delay and the nightly is not.
#:
#: **THE WAIT IS NOT "UNTIL THE UNIT IS INACTIVE", WHICH IS THE BRIEF'S
#: WORDING AND WOULD BE THE COLLISION ITSELF.** A ceiling that contains the
#: timer's NEXT elapse means the nightly has NOT fired yet, so its unit is
#: ALREADY inactive (or `failed`, from the last run) when the land starts: a
#: wait on "inactive" returns at once, the suite starts, and the nightly fires
#: in the middle of it. There are three states and only the third clears:
#:   NOT-YET  the timer's `LastTriggerUSec` has not moved since the collision
#:            was seen: the elapse is ahead, whatever the unit's word says.
#:   RUNNING  it has moved, and the unit's ActiveState is a running word
#:            (`wait_on.sh`'s own classifier: `activating` for a oneshot).
#:   DONE     it has moved, the unit is not running, and the unit's
#:            `InactiveExitTimestamp` (the run's start) is at or after that
#:            trigger -- the run the elapse started is the run that ended.
#:            A trigger whose run never shows a start (a failed Condition=)
#:            is called DONE after `$LAND_TIMER_START_GRACE_S`, and says so.
#: NOT-YET sleeps toward the elapse; RUNNING is `wait_on.sh unit <unit>
#: --max 590`, re-armed here once per 590 s. Then the grid is read again from
#: the top, so a second timer, or the same one rescheduled, is seen.
#:
#: **EXIT 22, ITS OWN CODE**: the collision could not be WAITED OUT -- the
#: predicate refused without naming a collider, a collider is on the SYSTEM
#: manager (`wait_on.sh unit` reads `--user` only), a field could not be
#: read, or the whole wait passed `$LAND_TIMER_WAIT_MAX_S`. Nothing has run
#: and nothing was pushed; the remedy is to read the grid, not the tree.
ARM_WATCHER_TOOL=${PUSH_ARM_WATCHER:-$REPO/tools/arm_watcher.sh}
WAIT_ON_TOOL=${PUSH_WAIT_ON:-$REPO/tools/wait_on.sh}
#: WHERE THE PREDICTED CEILING IS READ FROM: the most recent window receipt
#: (`<archive>/*/gates/receipt.txt` and `<archive>/*/*/gates/receipt.txt`,
#: `arm_watcher.sh`'s own `_derive_ceiling` glob, newest by its `RECEIPT start`
#: stamp) that carries `GATE lint`, `GATE test` and `GATE test-clock` lines.
#: The ceiling is lint + test + test-clock from that receipt: the first two
#: are what this route runs, and the receipt's WHOLE-TREE test-clock is an
#: upper bound on this route's span-only `test-clock-span`, which no archive
#: times. `PUSH_LAND_RECEIPT_ARCHIVE` is the test seam.
LAND_RECEIPT_ARCHIVE=${PUSH_LAND_RECEIPT_ARCHIVE:-$HOME/bench-archive}
#: NO PRIOR TIMING IS NEVER ZERO. 5400 s, printed as FALLBACK: above every
#: measured lint+test+test-clock sum on this box (gates352 3382 s, the
#: 2026-10-29 nightly 2773 s) with ~60% to spare, so an unmeasured land waits
#: too often rather than colliding once.
LAND_CEILING_FALLBACK_S=5400
LAND_TIMER_POLL_S=${PUSH_LAND_TIMER_POLL_S:-590}
LAND_TIMER_WAIT_MAX_S=${PUSH_LAND_TIMER_WAIT_MAX_S:-14400}
LAND_TIMER_START_GRACE_S=${PUSH_LAND_TIMER_START_GRACE_S:-120}

#: Seconds between a receipt's `GATE <name> exit N  <start> -> <end>` stamps,
#: or nothing.
land_gate_secs() {
  local s e a b
  read -r s e < <(awk -v g="$2" '$1 == "GATE" && $2 == g && $3 == "exit" { print $5, $7; exit }' "$1")
  test -n "${s:-}" && test -n "${e:-}" || return
  a=$(date -u -d "$s" +%s 2>/dev/null) || return
  b=$(date -u -d "$e" +%s 2>/dev/null) || return
  test "$b" -ge "$a" || return
  printf '%s\n' $(( b - a ))
}

#: Sets LAND_CEILING and prints where it came from. No numeric return (see
#: the exit-code table's rule above).
land_predicted_ceiling() {
  local r s l t c best="" best_s="" bl="" bt="" bc=""
  for r in "$LAND_RECEIPT_ARCHIVE"/*/gates/receipt.txt "$LAND_RECEIPT_ARCHIVE"/*/*/gates/receipt.txt; do
    [ -f "$r" ] || continue
    s=$(awk '$1 == "RECEIPT" && $2 == "start" { print $3; exit }' "$r")
    test -n "$s" || continue
    l=$(land_gate_secs "$r" lint) || continue
    t=$(land_gate_secs "$r" test) || continue
    #: 776: a FULL receipt's clock gate is `test-clock-span` now; an older one's
    #: whole-tree `test-clock` is still read (an upper bound on the span's).
    c=$(land_gate_secs "$r" test-clock-span) || c=$(land_gate_secs "$r" test-clock) || continue
    if [ -z "$best_s" ] || [[ "$s" > "$best_s" ]]; then
      best=$r best_s=$s bl=$l bt=$t bc=$c
    fi
  done
  if [ -z "$best" ]; then
    LAND_CEILING=$LAND_CEILING_FALLBACK_S
    say "ceiling  ${LAND_CEILING}s FALLBACK -- no receipt under $LAND_RECEIPT_ARCHIVE carries GATE"
    say "         lint/test/test-clock timings, and an unmeasured ceiling is not zero"
    return 0
  fi
  LAND_CEILING=$(( bl + bt + bc ))
  say "ceiling  ${LAND_CEILING}s predicted = lint ${bl}s + test ${bt}s + test-clock ${bc}s (whole-tree,"
  say "         an upper bound on this span's test-clock-span) from $best (RECEIPT start $best_s)"
}

#: One `Key=Value` field of a --user unit, or nothing.
land_unit_field() {
  local out
  out=$(systemctl --user show --no-pager -p "$2" -- "$1" 2>/dev/null) || return
  printf '%s\n' "$out" | sed -n "s/^$2=//p" | head -1
}

#: A systemd timestamp as epoch seconds; EMPTY for an unset one (`n/a`, ``),
#: and `?` for one that is set and will not parse.
land_stamp_epoch() {
  case "$1" in
    ''|n/a|0) printf '\n' ;;
    *) date -u -d "$1" +%s 2>/dev/null || printf '?\n' ;;
  esac
}

land_timer_refuse() {
  say "REFUSING (exit 22): $*"
  say "  NOTHING HAS RUN AND NOTHING WAS PUSHED. Read the grid:"
  say "    $ARM_WATCHER_TOOL --timer-grid --ceiling $LAND_CEILING"
  exit 22
}

#: The state of one pending collider, `NOT-YET`, `RUNNING` or `DONE`, printed
#: (never returned as a number: see the exit-code table's rule).
land_collider_state() {
  local id=$1 unit=$2 pre=$3 now=$4 cur word ex
  cur=$(land_stamp_epoch "$(land_unit_field "$id" LastTriggerUSec)")
  if [ "$cur" = '?' ]; then
    printf "UNREADABLE %s's LastTriggerUSec will not parse, so its elapse cannot be seen to pass\n" "$id"
    return 0
  fi
  if [ "${cur:-0}" -le "$pre" ]; then
    printf 'NOT-YET\n'; return 0
  fi
  word=$(land_unit_field "$unit" ActiveState)
  case "$word" in
    '') printf "UNREADABLE %s's ActiveState could not be read\n" "$unit"; return 0 ;;
    active|activating|deactivating|reloading|refreshing) printf 'RUNNING\n'; return 0 ;;
  esac
  ex=$(land_stamp_epoch "$(land_unit_field "$unit" InactiveExitTimestamp)")
  if [ -n "$ex" ] && [ "$ex" != '?' ] && [ "$ex" -ge "$cur" ]; then
    printf 'DONE %s\n' "$word"; return 0
  fi
  if [ $(( now - cur )) -ge "$LAND_TIMER_START_GRACE_S" ]; then
    printf 'DONE %s, and no start was seen in the %ss grace since the trigger\n' "$word" "$LAND_TIMER_START_GRACE_S"
    return 0
  fi
  #: Fired, not running, and its run not yet seen to start: the instant
  #: between the trigger and the start job. Waited through, never cleared.
  printf 'STARTING\n'
}

land_timer_gate() {
  local out rc hits id mgr unit pre now st entry seen next due step started
  local -a pend=() keep=()
  LAND_CEILING=""
  land_predicted_ceiling
  started=$(date -u +%s)
  while :; do
    out=$("$ARM_WATCHER_TOOL" --timer-grid --ceiling "$LAND_CEILING" 2>&1)
    rc=$?
    hits=""
    case "$rc" in
      0) ;;
      9) hits=$(printf '%s\n' "$out" | sed -nE \
           's/^  ([^ ]+\.timer) \((user|system)\) in -?[0-9]+s by [a-z]+ -- Persistent=[^,]*, triggers ([^ ]+)$/\1 \2 \3/p')
         if [ -z "$hits" ]; then
           printf '%s\n' "$out"
           land_timer_refuse "the timer predicate refused (exit 9) without naming a collider, so there is nothing to wait out"
         fi ;;
      *) printf '%s\n' "$out"
         land_timer_refuse "the timer predicate could not run ($ARM_WATCHER_TOOL exit $rc)" ;;
    esac
    now=$(date -u +%s)
    #: Every pending collider re-read. DONE leaves; NOT-YET leaves too when
    #: the grid no longer names it (stopped, or rescheduled past the
    #: ceiling) -- by the grid's own reading, never by a guess here.
    keep=()
    for entry in ${pend+"${pend[@]}"}; do
      id=${entry%%|*}; unit=${entry#*|}; unit=${unit%%|*}; pre=${entry##*|}
      st=$(land_collider_state "$id" "$unit" "$pre" "$now")
      case "$st" in
        UNREADABLE*) land_timer_refuse "${st#UNREADABLE }" ;;
        DONE*) say "CLEARED  $id FIRED and $unit FINISHED (${st#DONE }) after $(( now - started ))s" ;;
        NOT-YET)
          if printf '%s\n' "$hits" | awk -v t="$id" '$1 == t { f = 1 } END { exit !f }'; then
            keep+=("$entry|NOT-YET")
          else
            say "CLEARED  $id no longer elapses inside the ${LAND_CEILING}s ceiling and has not fired (stopped or rescheduled)"
          fi ;;
        STARTING) keep+=("$entry|STARTING") ;;
        *) keep+=("$entry|RUNNING") ;;
      esac
    done
    #: New colliders join with the trigger stamp they had WHEN SEEN: that
    #: stamp moving is the only proof the elapse has passed.
    while read -r id mgr unit; do
      test -n "${id:-}" || continue
      seen=""
      for entry in ${keep+"${keep[@]}"}; do
        [ "${entry%%|*}" = "$id" ] && seen=1
      done
      test -z "$seen" || continue
      if [ "$mgr" != user ]; then
        printf '%s\n' "$out"
        land_timer_refuse "$id is on the SYSTEM manager; tools/wait_on.sh unit reads --user only, so its run cannot be waited out from here"
      fi
      pre=$(land_stamp_epoch "$(land_unit_field "$id" LastTriggerUSec)")
      test "$pre" != '?' || land_timer_refuse "$id's LastTriggerUSec will not parse, so its elapse cannot be seen to pass"
      keep+=("$id|$unit|${pre:-0}|NOT-YET")
      say "WAITING  $id elapses inside this land's ${LAND_CEILING}s ceiling: no gate starts until it has FIRED and $unit has FINISHED -- tools/wait_on.sh unit $unit --max 590, re-armed by this lander"
    done <<<"$hits"
    pend=()
    for entry in ${keep+"${keep[@]}"}; do pend+=("${entry%|*}"); done
    if [ "${#pend[@]}" -eq 0 ]; then
      printf '%s\n' "$out" | grep -E '^timers   CLEAR' || true
      return 0
    fi
    if [ $(( now - started )) -ge "$LAND_TIMER_WAIT_MAX_S" ]; then
      land_timer_refuse "waited $(( now - started ))s, past the ${LAND_TIMER_WAIT_MAX_S}s bound, on: ${pend[*]}"
    fi
    #: A RUNNING collider first: that is the wait the brief names.
    unit=""
    for entry in "${keep[@]}"; do
      case "$entry" in
        *'|RUNNING') unit=${entry#*|}; unit=${unit%%|*}; break ;;
      esac
    done
    if [ -n "$unit" ]; then
      out=$("$WAIT_ON_TOOL" unit "$unit" --max 590 2>&1)
      rc=$?
      printf '%s\n' "$out"
      case "$rc" in
        0|3) ;;
        *) land_timer_refuse "tools/wait_on.sh unit $unit exited $rc" ;;
      esac
      continue
    fi
    #: Only NOT-YET (or STARTING) colliders: sleep toward the first one's
    #: elapse, never past one blocking step; a STARTING one is re-read in 5 s.
    id=${pend[0]%%|*}
    next=$(land_stamp_epoch "$(land_unit_field "$id" NextElapseUSecRealtime)")
    step=$LAND_TIMER_POLL_S
    case "${keep[*]}" in *'|STARTING'*) [ "$step" -le 5 ] || step=5; next="" ;; esac
    if [ -n "$next" ] && [ "$next" != '?' ]; then
      due=$(( next - now + 1 ))
      [ "$due" -ge 1 ] || due=1
      if [ "$due" -lt "$step" ]; then step=$due; fi
    fi
    #: 661b-2: in the background and WAITED ON, so a TERM to this bash alone is
    #: taken now and not after the sleep; `_pg_land_signal` kills the sleep.
    sleep "$step" &
    PG_SLEEP_PID=$!
    wait "$PG_SLEEP_PID"
    PG_SLEEP_PID=""
  done
}

#: ---------------------- 661: THE ROOM FIRST, THE TEMP TREE OURS, THE END A LINE
#: `tools/gate_room.sh` (sourced, one copy for both gates) holds the rules and the
#: floor's derivation. `_pg_land_exit` is the land's EXIT hook: it removes the temp
#: tree (asserted to be this run's) and prints the GATE_END line, on every ending.
#: `take_origin` re-traps EXIT for its release and CALLS this hook after it, through
#: PG_EXIT_HOOK, so the release cannot displace the end line.
# shellcheck source=tools/gate_room.sh
. "$HERE/gate_room.sh"
#:
#: 661b-2: **GREEN IS EVIDENCE, NEVER A DEFAULT.** 2026-11-29 ~09:14Z on gx10-2 a
#: `timeout 60 ... --land` was Terminated while WAITING on the nightly's timer and
#: printed `exit=0 class=GREEN` with nothing pushed: bash ran this hook on the TERM
#: with `$?` still the last command's 0. Now GREEN needs `PG_LAND_DONE=yes`, set
#: only on do_land's last line, after the push; a 0 without it is VOID at 97. A
#: TERM, INT or HUP ends at 143, 130 or 129 (128 + the signal): WAITED when no gate
#: had started (`PG_LAND_PHASE` is still `pre` or `waiting`), VOID once one had.
PG_EXIT_HOOK=""
PG_LAND_DONE=no
PG_LAND_PHASE=pre
PG_LAND_SIGNAL=""
PG_SLEEP_PID=""
_pg_land_signal() {
  PG_LAND_SIGNAL=$2
  if [ -n "$PG_SLEEP_PID" ]; then kill "$PG_SLEEP_PID" 2>/dev/null || true; fi
  say "STOPPED  by SIG$2 during phase $PG_LAND_PHASE: nothing after it ran"
  exit "$1"
}
_pg_land_exit() {
  local rc=$1 class endf
  gate_tmp_remove
  if [ -n "$PG_LAND_SIGNAL" ]; then
    case "$PG_LAND_PHASE" in pre|waiting) class=WAITED ;; *) class=VOID ;; esac
  else
    case "$rc" in
      0) if [ "$PG_LAND_DONE" = yes ]; then class=GREEN; else class=VOID; rc=97; fi ;;
      7|10|20) class=RED ;;
      *) class=REFUSED ;;
    esac
  fi
  endf=$(git -C "$REPO" rev-parse --absolute-git-dir 2>/dev/null)
  gate_end_line land "$rc" "$class" "${GATE_FIRST_RED:--}" "${endf:+$endf/gate-end.txt}" \
    "$GATE_LOAD_FLAKE"
  exit "$rc"
}

#: ---------------------- 818: A RED UNDER LOAD THAT PASSES ALONE IS NAMED, AND OWED
#: The land's `make test` runs with `TEST_SHARDS_LOAD_RERUN=3`: when the shards end
#: red on at most three ids, `tools/test_shards.py` reruns each ALONE three times,
#: after the shards have ended (one run on the box), and only all-green makes the
#: step green, each id printed `test-shards: LOAD_FLAKE <id>`. Here the ids go
#: to GATE_END's `load_flake=` and are APPENDED, `<UTC> <id>` per line, to ONE
#: file per box: `bench/load_flakes.txt` under the MAIN checkout (derived from
#: --git-common-dir as the venv is, so every worktree's land writes the same
#: file; gitignored, never committed). An id already in it is said LOUDLY: a
#: load flake seen twice is a test nobody fixed. `LAND_LOAD_FLAKES` is a test's seam.
#: 821: the number is `tools/gate_room.sh`'s (GATE_LAND_LOAD_RERUN), beside the one
#: builder of the test step's environment (`gate_test_env`), which a FULL receipt
#: uses too; it is read only inside the land, never at this file's top level.
GATE_LOAD_FLAKE=""
land_load_flakes_file() {
  if [ -n "${LAND_LOAD_FLAKES:-}" ]; then printf '%s\n' "$LAND_LOAD_FLAKES"; return 0; fi
  printf '%s/bench/load_flakes.txt\n' "$(dirname -- "$(live_venv)")"
}
#: Arg: the make test output. Sets GATE_LOAD_FLAKE (ids, one per line), prints one
#: line per id and one REPEAT line per id the file already held.
land_record_load_flakes() {
  local ids file id n at
  ids=$(printf '%s\n' "$1" | sed -n 's/^test-shards: LOAD_FLAKE //p' | awk '!seen[$0]++')
  [ -n "$ids" ] || return 0
  GATE_LOAD_FLAKE=$ids
  file=$(land_load_flakes_file)
  at=$(date -u +%FT%TZ)
  mkdir -p -- "$(dirname -- "$file")" 2>/dev/null || true
  while IFS= read -r id; do
    [ -n "$id" ] || continue
    n=0
    if [ -f "$file" ]; then
      n=$(awk -v id="$id" '{ sub(/^[^ ]+ /, "") } $0 == id { c++ } END { print c + 0 }' "$file")
    fi
    if printf '%s %s\n' "$at" "$id" >> "$file" 2>/dev/null; then
      say "LOAD FLAKE: $id was red under load and green alone $GATE_LAND_LOAD_RERUN of $GATE_LAND_LOAD_RERUN; recorded in $file -- its test is owed a fix"
    else
      say "LOAD FLAKE: $id was red under load and green alone $GATE_LAND_LOAD_RERUN of $GATE_LAND_LOAD_RERUN; NOT RECORDED: $file is not writable -- its test is owed a fix"
    fi
    if [ "$n" -ge 1 ]; then
      say "LOAD FLAKE REPEAT: $id is in $file $((n + 1)) times now -- seen before and still not fixed"
    fi
  done <<< "$ids"
}

do_land() {
  local mode venv src out rc head
  local -a guards
  #: 661: IN THE LAND'S FIRST SECONDS, before the tree or the classifier is asked:
  #: the temp root is chosen and every filesystem the land writes to (the tree's,
  #: the temp tree's) is read; under the floor it ends REFUSED at 86, the
  #: filesystem and the figure named, nothing created.
  PG_EXIT_HOOK=_pg_land_exit
  trap '_pg_land_exit $?' EXIT
  trap '_pg_land_signal 143 TERM' TERM
  trap '_pg_land_signal 130 INT' INT
  trap '_pg_land_signal 129 HUP' HUP
  gate_tmp_sweep ld
  gate_tmp_choose || { say "REFUSED (exit $GATE_ROOM_EXIT): no temp root on a filesystem of the box's own; nothing was run"; exit "$GATE_ROOM_EXIT"; }
  gate_room_check "room:" "$REPO" "$GATE_TMP_ROOT" || exit "$GATE_ROOM_EXIT"
  gate_tmp_make ld || { say "REFUSED (exit $GATE_ROOM_EXIT): could not make the temp tree under $GATE_TMP_ROOT"; exit "$GATE_ROOM_EXIT"; }
  assert_clean
  mode=$(land_mode)
  say "mode     $mode   (asked of $RECEIPT_MODE_TOOL; the mode is the classifier's)"
  if [ "$mode" != LIGHT ]; then
    #: **FULL IS UNCHANGED, WHICH MEANS THIS ROUTE DOES NOT PUSH IT.** A
    #: route that quietly took the cheap path on a FULL span would be the
    #: 2026-10-15 evening again, with the gate's name on it.
    say "REFUSING TO LAND: this span classifies $mode, so the receipt stands."
    say "  run the classifier for its reasons:  python3 tools/receipt_mode.py --verbose"
    say "  then, as before:"
    say "    make precheck                       (writes .precheck/<tree-id>)"
    say "    tools/arm_watcher.sh --task <NNN> --unit <unit> --ceiling derive \\"
    say "      --workdir $REPO -- $REPO/tools/window_receipt.sh ..."
    say "    $0 --push <receipted-tree-id>"
    exit 17
  fi
  say "LIGHT: lint, test, the span's test-clock (348), push -- and nothing else. No hold record, no"
  say "  $TAKE_PREFIX/ ref, no announcement, no .precheck marker, and neither"
  say "  receipt script is called (decision 122, 2026-10-29 23:57Z)."
  venv=$(live_venv)
  #: **PYTHONPATH OVER THIS TREE'S FOUR SRC DIRS, OR `make test` TESTS THE LIVE
  #: TREE.** The 312 landing exported the two uv guards and not this one, and
  #: printed a guards line naming the two -- so a bare `--land` from a worktree
  #: ran the worktree's tests against `~/repos/Hexapod`: measured on 317,
  #: 2026-10-30, 12 collection errors on imports that exist only in the
  #: worktree. The loud failure was not the danger; a span whose imports
  #: resolve in BOTH trees goes green about the wrong one and pushes.
  #:
  #: The form is `tools/nightly_receipt.sh`'s, in its order, and FOUR AND NOT
  #: THREE: a brief on 2026-10-02 named three src dirs and `mind` resolved to
  #: the live tree.
  src="$REPO/brain/src:$REPO/perception/src:$REPO/mind/src:$REPO/body/src"
  #: **THE GUARDS LINE IS THE SET, NOT A SENTENCE ABOUT IT** (defect 3, and it
  #: is not cosmetic). The pre-fix line named two of three, which reads as "the
  #: environment is handled" -- a statement about the enforcement that is not
  #: itself enforced, and that is how the missing PYTHONPATH survived a
  #: landing. So the array below is printed AND passed to `env`: one object,
  #: and a line that cannot under-report what the gates got.
  #: `tests/test_push_gate.py::test_312f_THE_GUARDS_LINE_IS_THE_SET_THE_GATES_
  #: ACTUALLY_GET` reads it back out of `make`'s own environment.
  guards=( "UV_PROJECT_ENVIRONMENT=$venv" "UV_NO_SYNC=1" "PYTHONPATH=$src" )
  say "guards   ${guards[*]}"
  say "         (UV_* derived from --git-common-dir, PYTHONPATH from the tree root;"
  say "          this line IS the set handed to every gate below, not a note about it)"
  #: **AND THE EXPORT IS ASSERTED BEFORE THE FIRST GATE, never trusted.** "The
  #: variable is set" is a claim about this script; "all four packages resolve
  #: inside the tree" is a claim about what the gates will import, and only the
  #: second is the guard. 18 and not 13: `--push-docs-union`'s 13 says a union
  #: push would have CERTIFIED another tree and is remedied by retaking the
  #: receipt, this says a land would have TESTED another tree and is remedied
  #: in the shell it was run from -- and the other box's agents branch on these
  #: numbers.
  imports_resolve_inside land "$venv" "$src" 18
  #: 353: THE BOX'S TIMER GRID OVER THIS LAND'S PREDICTED CEILING, BEFORE THE
  #: FIRST GATE. A collision WAITS (until the timer has fired AND its run has
  #: finished) and then goes on; it never refuses except at 22 when the wait
  #: itself cannot be measured.
  PG_LAND_PHASE=waiting
  land_timer_gate
  PG_LAND_PHASE=gates
  #: EACH GATE ITS OWN CALL WITH ITS EXIT READ ON THE NEXT LINE, never through
  #: a pipe: a `gate | grep && act` tests the grep, and this repo has two
  #: measured landings that prove it. `env "${guards[@]}"` and not a hand-typed
  #: prefix per gate: the prefix is where the third guard went missing once.
  out=$(env "${guards[@]}" make lint 2>&1)
  rc=$?
  printf '%s\n' "$out"
  test "$rc" -eq 0 || { GATE_FIRST_RED=lint; say "REFUSING: make lint is RED (exit $rc)"; exit 7; }
  #: 661b (E): THE REPLAY ARM IS FULL'S, AND A LAND SAYS SO ITSELF. It needs the
  #: engine stopped (`make test`'s second invocation runs the real detector), so
  #: on a box that HOLDS the recordings a bare `make test` would run it inside a
  #: LIGHT land beside the live engine. There the land passes `REPLAY_GATE=0`;
  #: elsewhere the replay arm skips itself on the missing recordings, as before.
  land_test_args=()
  if land_has_replay_recordings; then
    land_test_args=(REPLAY_GATE=0)
    say "replay   recordings at $LAND_REPLAY_ARCHIVE: the replay arm is FULL's (the engine"
    say "         stopped), so this land runs make test REPLAY_GATE=0"
  else
    say "replay   no replay recordings at $LAND_REPLAY_ARCHIVE: make test as it is"
  fi
  #: 818: the load rerun is ASKED FOR in make's environment and not as a make
  #: argument or a guard: it is the land's policy, not a tree guard.
  #: 821: AND THE ENVIRONMENT IS BUILT BY THE ONE FUNCTION A FULL RECEIPT USES
  #: (`gate_test_env`, tools/gate_room.sh), so the land's test step and the
  #: receipt's differ only where that function says, and the line below prints it.
  gate_test_env land "${guards[@]}"
  say "$(gate_test_env_line land)"
  out=$(env "${GATE_TEST_ENV[@]}" make test "${land_test_args[@]}" 2>&1)
  rc=$?
  printf '%s\n' "$out"
  if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$out" > "${TMPDIR:-/tmp}/land-test.$$.log"
    imported_reds "${TMPDIR:-/tmp}/land-test.$$.log"
    GATE_FIRST_RED=$(gate_first_red_in "${TMPDIR:-/tmp}/land-test.$$.log") || GATE_FIRST_RED="test(no_test_id)"
    say "REFUSING: make test is RED (exit $rc)"; exit 10
  fi
  land_record_load_flakes "$out"
  #: 348: THE CLOCK SHIFT OVER THE SPAN'S OWN TEST FILES, after the suite and
  #: before anything about the push. Refuses at 20 (red) or 21 (unreadable).
  land_clock_span
  #: TASK 162 ITEM 5'S FILESYSTEM HALF, which the guards above are supposed to
  #: make unreachable and which is checked anyway: a docs push once BUILT a
  #: ~249 MB venv in the worktree it was about to push, on the engine's NVMe,
  #: and printed a clean line over it.
  if [ -d "$REPO/.venv" ] && [ "$venv" != "$REPO/.venv" ]; then
    say "REFUSING: a .venv appeared under the worktree ($REPO/.venv) -- the guards"
    say "  did not hold and the tree being pushed is not the tree that was linted"
    exit 12
  fi
  #: **337: THE BOUNDARY RE-READ LIVES HERE, AFTER THE GATES AND IMMEDIATELY
  #: BEFORE THE PUSH.** Everything above is the green; everything in
  #: `land_push` is about the instant it is published into. The yield, the
  #: wait, the abandoned line and the docs-only rebase-and-retry are all one
  #: function away and none of them is reachable before the gates have run.
  land_push "$(tree_now)"
  #: A LANDING IS A LANDING: a base recorded before it is a base from before
  #: one, and clearing only where the value is READ is how a stale instrument
  #: survives.
  prepare_ref_clear
  #: 661b-2: THE ONE PLACE A LAND IS GREEN -- every stage above returned zero.
  PG_LAND_DONE=yes
}

do_push_docs() {
  local out
  assert_clean
  #: 209: this route YIELDS and never takes. A docs push can be retaken for nothing;
  #: the receipted push it would starve cannot.
  assert_no_hold --push-docs
  assert_no_take --push-docs
  announce_push --push-docs
  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
  git pull --rebase --quiet origin main || { say "REBASE FAILED"; exit 3; }
  assert_clean
  #: TASK 233: SOUND HERE, AND ONLY HERE. `origin/main` is the right base for this
  #: OUTGOING check solely because the rebase two lines up made HEAD a descendant
  #: of it, so it equals `merge-base HEAD origin/main` at this point and nowhere
  #: else in the file. That is the 2026-10-17 family -- a check whose soundness
  #: depends on where it runs, and whose verdict never says so. Moving this call
  #: above the rebase, or copying the expression to another route, reintroduces
  #: exactly the fault 233 fixed in `announce_push`.
  union_verdict "$(git rev-parse origin/main)" HEAD --direction outgoing
  out=$?
  say "outgoing verdict $out (must be 0 for a docs-only push with no receipt)"
  test "$out" -eq 0 || { say "REFUSING: this push is not docs-only, or something reads what it changes"; exit 4; }
  union_lint docs
  git push --quiet origin HEAD:main || { say "PUSH REJECTED"; exit 8; }
  verify_at_origin
  #: AND HERE TOO, though this route never reads the ref: it moves origin, so a base
  #: recorded before it is a base from before a landing. Clearing only where the value
  #: is READ is how a stale instrument survives (the brief's own fault family).
  prepare_ref_clear
}

#: **`--cross-hold "<reason>"` IS STRIPPED FROM argv BEFORE THE ROUTE IS CHOSEN**, so
#: it composes with every route and there is no second spelling per route. It carries a
#: MANDATORY reason: an override with no reason is a flag somebody adds to a chain once
#: and never removes, and the reason is what a later reader has.
CROSS_HOLD=""
ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --cross-hold)
      shift
      test $# -gt 0 && test -n "${1:-}" || {
        say "usage: $0 --cross-hold \"<reason>\" <route> ..."; exit 2; }
      CROSS_HOLD="$1"; shift ;;
    *) ARGS+=("$1"); shift ;;
  esac
done
set -- ${ARGS+"${ARGS[@]}"}

case "${1:-}" in
  --prepare)          do_prepare ;;
  --push)             shift; do_push "${1:-}" ;;
  --push-docs-union)  shift; do_push_docs_union "${1:-}" ;;
  --push-docs)        do_push_docs ;;
  #: 312 / decision 122: classify, then lint-test-push a LIGHT span. The
  #: entry point takes NO mode argument, by construction.
  --land)             do_land ;;
  --hold-from)        shift; hold_write "${1:-}" ;;
  #: 280 step 1: the line the ARMING box sends, printed from the one place the
  #: release clause lives. `arm_watcher.sh` is its caller.
  --hold-line)        shift; hold_line "${1:-}" ;;
  --hold-done)        hold_clear ;;
  --hold-show)        hold_show ;;
  #: 280 step 2: `takes_report` and NOT `takes_live` -- the listing is identical,
  #: and on an EMPTY listing it adds the verdict that tells released from
  #: expired from never-taken. Reverting this one word is the pre-fix script.
  --takes)            takes_report ;;
  #: 240: the window take's two routes. `arm_watcher.sh` is the only caller
  #: of either -- it owns the ceiling and observes the kill -- and the
  #: vocabulary lives HERE because this file owns take refs and their reader.
  --take-window)      shift; take_window "${1:-}" "${2:-}" ;;
  --release-window)   shift; release_window "${1:-}" ;;
  --restamp-window)   shift; restamp_window "${1:-}" "${2:-}" ;;
  *) say "usage: $0 [--cross-hold \"<reason>\"] --prepare | --push <tree> | --push-docs-union <tree> | --push-docs"
     say "       $0 --land     (312: lint, test, push when the classifier says LIGHT; 17 on FULL)"
     say "                     (337: a CODE land re-reads $TAKE_PREFIX/ at the push boundary and"
     say "                      WAITS on a peer receipt, refusing at exit 19 at its ceiling with the"
     say "                      ref and its due time named; a docs-only move of origin is rebased and"
     say "                      retried here rather than handed back as exit 8)"
     say "                     (348: after make test, test-clock-span -- make test-clock over the"
     say "                      span's OWN test files, whole-tree arms excluded; red refuses at 20,"
     say "                      unreadable at 21. It catches an arm whose instant crosses a boundary"
     say "                      under the shift, NOT every seam; the whole-tree clock run is FULL's)"
     say "                     (353: before the first gate, the timer grid over this land's predicted"
     say "                      ceiling; a collision WAITS until the timer has FIRED and its run has"
     say "                      FINISHED, then goes on; exit 22 only when that wait cannot be measured)"
     say "       $0 --hold-from \"<tree> <mode> <due ISO> [<window ref>] [<owns>...]\" | --hold-done | --hold-show | --takes"
     say "       $0 --hold-line \"<tree> <due ISO> [<window ref>] [<owns>...]\"   (280; the line the arming box sends)"
     say "       $0 --take-window <sha> <expiry epoch> | --release-window <ref>   (240; arm_watcher's)"
     say "       $0 --restamp-window <ref> <expiry epoch>   (240 (b); a GREEN receipt holds origin for its push)"
     exit 2 ;;
esac
