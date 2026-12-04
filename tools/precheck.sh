#!/usr/bin/env bash
# THE PRE-CHECK: `make lint` and the SPAN's own tests, before eighty minutes are
# committed to a receipt. Brief 247.
#
# Usage:
#   make precheck                      the normal way in
#   tools/precheck.sh [--repo DIR] [--base REF]
#
# **WHY IT EXISTS, from the record and not from a principle.** CLAUDE.md has
# carried "a pre-check runs EVERY gate the receipt runs" since gates207, and
# NOTHING ENFORCED IT: a receipt could be armed on a tree nobody had linted.
# What that cost, in this repo's own receipts:
#
#   gates246  a FULL window (about eighty minutes, Tier A down on gx10-1) spent
#             to report 40 failures in two files -- 34 in
#             tests/test_window_receipt.py, 6 in tests/test_nightly_receipt.py --
#             that a ten-minute run would have shown. The span changed those two
#             TOOLS and not their test files, so nothing ran them by hand.
#   gates207, gates242, gates183, gates176   each re-run on a red a short run
#             would have caught; gates183 three times.
#
# WHAT IT IS NOT. It is a FILTER, never the receipt. It runs ONE pytest over the
# files `tools/span_tests.py` selects for this span; the receipt's own `make
# test` over the whole tree remains the authority, and results 246 part 4 is the
# record of what a whole-suite run catches that a per-file reading cannot.
#
# **AND SINCE 340 IT SAYS SO IN ITS OWN VERDICT, WITH BOTH NUMBERS.** A GREEN
# here is a claim about the SPAN'S test files and never about the suite, and the
# word GREEN was read as a prediction about the receipt: 338's precheck was
# green over 46 of 411 files and its receipt went RED thirteen minutes later on
# `tests/test_no_worktree_root_is_spelled.py` -- a whole-tree arm that no span
# reaches. So the verdict line and the marker both read "N of M test file(s),
# selected by span; the receipt runs all M", the N and the M come from
# `span_tests.py --counts` and not from its prose, and the whole-tree arms are
# ALWAYS in the N (`pytest.mark.whole_tree`, declared in each arm).
#
# ON GREEN IT WRITES `.precheck/<tree-id>` (gitignored) NAMING THE TREE IT
# CERTIFIED, and `tools/four_gates.sh` and `tools/window_receipt.sh` refuse to
# arm without it (exit 98). The marker is keyed on the TREE and not on HEAD: a
# message amend churns the commit hash and changes nothing that was tested
# (CLAUDE.md, 2026-10-03), and the tree is what the gates certify.
#
# EXIT CODES, each its own event, because a caller that cannot tell them apart
# retries with the same argv:
#   0  GREEN -- lint clean, the span's tests green, the marker written
#   1  RED   -- `make lint` or the span's pytest failed. NO MARKER IS WRITTEN.
#   2  REFUSED -- usage, not a repo root, handed root != resolved root, the span
#      or the test population UNREADABLE, no `uv`, or the packages do not import
#      from this tree. Nothing was measured; nothing is claimed.
#   4  RED -- the span changes code and NOT ONE tracked test file reaches it.
#      An empty set over a code span is a red, not a pass (brief 247 step 1).
#   5  REFUSED -- the tree is DIRTY. The marker names a TREE ID, and a dirty
#      tree's run did not test the tree that id names.
set -uo pipefail

#: **THE REPO ROOT IS DERIVED FROM THIS FILE, NEVER TYPED**, the way
#: `tools/four_gates.sh`, `tools/window_receipt.sh` and `tools/arm_watcher.sh`
#: derive theirs -- four tools in one tree do not hold four answers -- and it is
#: CONFIRMED BY GIT rather than by two filenames, because a root is a thing git
#: can name and not a thing a filename resembles (gx10-1's `push_gate.sh`
#: finding, 2026-10-13: `-d "$REPO/.git"` exits 2 in a WORKTREE, where `.git` is
#: a FILE, which is the one kind of tree a receipt is ever taken in).
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || {
  echo "REFUSING: cannot resolve this script's own directory" >&2; exit 2; }
REPO=$(cd -- "$HERE/.." && pwd -P) || {
  echo "REFUSING: cannot resolve $HERE/.." >&2; exit 2; }
_top=$(git -C "$REPO" rev-parse --show-toplevel 2>/dev/null)
if [ -z "$_top" ] || [ "$_top" != "$REPO" ]; then
  echo "REFUSING: $REPO is not a git repo root (git says '${_top:-<not a git repo>}')." >&2
  echo "  Nothing was measured and no marker written." >&2
  exit 2
fi

BASE="origin/main"
HANDED=""
while :; do
  case "${1:-}" in
    --repo) shift; HANDED="${1:-}"
      test -n "$HANDED" || { echo "usage: --repo <dir>"; exit 2; }; shift ;;
    --base) shift; BASE="${1:-}"
      test -n "$BASE" || { echo "usage: --base <ref>"; exit 2; }; shift ;;
    --help|-h) sed -n '2,45p' "${BASH_SOURCE[0]}"; exit 0 ;;
    "") break ;;
    *) echo "unknown argument: $1  (usage: $0 [--repo DIR] [--base REF])"; exit 2 ;;
  esac
done

#: **RESOLVED BESIDE HANDED, AND A DIFFERENCE REFUSES** (CLAUDE.md: a tool takes
#: the place it acts on as an argument, prints resolved beside handed, refuses
#: when they differ). `make precheck` passes `$(CURDIR)`, so a `make` run from
#: one tree against the tools of another dies here instead of certifying a tree
#: id nobody tested.
if [ -n "$HANDED" ]; then
  _handed_abs=$(cd -- "$HANDED" 2>/dev/null && pwd -P)
  echo "precheck: repo HANDED $HANDED -> ${_handed_abs:-<unresolvable>}"
  echo "precheck: repo RESOLVED $REPO (derived from BASH_SOURCE)"
  if [ "${_handed_abs:-}" != "$REPO" ]; then
    echo "REFUSING: the directory handed on --repo is not the tree these tools live in." >&2
    echo "  A pre-check that lints one tree and certifies another's tree id is worse" >&2
    echo "  than no pre-check. Nothing was measured and no marker written." >&2
    exit 2
  fi
else
  echo "precheck: repo RESOLVED $REPO (derived from BASH_SOURCE; nothing handed)"
fi

#: ---------------------------------------------------------------- THE TREE ID
#: RUN BARE, THE STATUS CAPTURED ON ITS OWN LINE. The whole marker hangs on this
#: value, so an unreadable one is a refusal and never an empty filename.
TREE=$(git -C "$REPO" rev-parse "HEAD^{tree}" 2>/dev/null)
HEAD_SHA=$(git -C "$REPO" rev-parse HEAD 2>/dev/null)
if [ -z "$TREE" ] || [ -z "$HEAD_SHA" ]; then
  echo "REFUSING: cannot read this tree's id (git rev-parse HEAD^{tree} gave nothing)." >&2
  echo "  An unreadable tree id is not an absent one. Nothing was measured." >&2
  exit 2
fi
echo "precheck: HEAD $HEAD_SHA"
echo "precheck: TREE $TREE"

#: ------------------------------------------------------------- A DIRTY TREE
#: **THE MARKER NAMES A TREE ID, AND A DIRTY TREE'S RUN DID NOT TEST THE TREE
#: THAT ID NAMES.** The span is computed from COMMITS, so uncommitted work is
#: invisible to it -- `receipt_mode.py` refuses for the same reason -- and a
#: receipt asserts `dirty-lines-before 0` anyway, so refusing here costs a
#: correct caller nothing and catches the one who pre-checks before committing.
#: PATHS NAMED AND NOT ONLY COUNTED (task 204), bounded at ten: a count alone
#: cost gx10-1 the hand-moving in gates191d.
DIRTY=$(git -C "$REPO" status --porcelain 2>/dev/null)
if [ -n "$DIRTY" ]; then
  echo "REFUSING (exit 5): the tree is DIRTY ($(printf '%s\n' "$DIRTY" | grep -c .) line(s))." >&2
  printf '%s\n' "$DIRTY" | head -10 | sed 's/^/    /' >&2
  echo "  The marker this would write names TREE $TREE, which is the COMMITTED tree --" >&2
  echo "  not what was just linted and tested. Commit first, then pre-check." >&2
  echo "  (\`.precheck/\` is gitignored and is never one of these lines.)" >&2
  exit 5
fi
echo "precheck: dirty-lines 0"

#: --------------------------------------------------------------- GATE 1, LINT
#: `make lint` AND NOT ITS THREE COMMANDS RESPELLED. The Makefile owns which
#: lints run -- ruff, `tools/shadow_lint.py`, `tools/record_check.py` since 179 --
#: and a copy here would be the one that goes stale. Measured on gx10-2
#: 2026-10-26: 5.0 s.
echo "######## precheck gate 1: make lint"
LINT_START=$(date -u +%FT%TZ)
make -C "$REPO" lint
LINT_RC=$?
echo "precheck: make lint exit $LINT_RC  $LINT_START -> $(date -u +%FT%TZ)"
if [ "$LINT_RC" != 0 ]; then
  echo "PRECHECK RED: \`make lint\` exited $LINT_RC. NO MARKER WRITTEN, so no receipt" >&2
  echo "  can be armed on this tree until it is green." >&2
  exit 1
fi

#: ------------------------------------------------------ GATE 2, THE SPAN'S TESTS
echo "######## precheck gate 2: the span's own test files"
SEL=$(mktemp) || { echo "REFUSING: no temp file for the selection" >&2; exit 2; }
#: THE COUNTS COME OUT OF THEIR OWN FILE, for the reason the selection does: the
#: verdict line below has to print a DENOMINATOR, and a denominator scraped from
#: a tool's prose is a denominator one reworded sentence away from being wrong.
CNT=$(mktemp) || { echo "REFUSING: no temp file for the counts" >&2; exit 2; }
trap 'rm -f "$SEL" "$CNT"' EXIT
#: `python3 -B`: importing `span_tests`, `receipt_mode` and `union_check` writes
#: `tools/__pycache__/`, which `git status --porcelain` then reports -- the
#: receipt's own `dirty-lines-before` went from 1 to 2 naming the directory the
#: check had just created (246 step 1). An instrument must not trip the
#: assertion it exists to serve. NOT `-I`: the selection is a pure AST read that
#: needs no PYTHONPATH, but `-I` would also drop the caller's environment from
#: the import-site probe below, which is the one reading that needs it.
python3 -B "$REPO/tools/span_tests.py" --repo "$REPO" --base "$BASE" --out "$SEL" \
  --counts "$CNT"
SPAN_RC=$?
case "$SPAN_RC" in
  0) : ;;
  4) echo "PRECHECK RED (exit 4): the span changes code and no tracked test file" >&2
     echo "  reaches it. NO MARKER WRITTEN. Read the verdict line above: an empty set" >&2
     echo "  over a code span is a finding, not a clean scan." >&2
     exit 4 ;;
  *) echo "REFUSING (exit 2): tools/span_tests.py exited $SPAN_RC -- the span or the" >&2
     echo "  test population could not be READ. That is not an empty set. NO MARKER." >&2
     exit 2 ;;
esac
#: THE NUMERATOR, READ FROM THE FILE THE TOOL WROTE AND NOT FROM ITS PROSE.
NSEL=$(grep -c . "$SEL")
#: **AND THE DENOMINATOR, WHICH IS THE WHOLE OF 340.** `M` is every tracked test
#: file under `tests/` -- what the RECEIPT runs -- so the verdict below is "N of
#: M" and not a bare N. Read from `--counts`, which `span_tests.py` writes on
#: every measured path.
#:
#: AN UNREADABLE DENOMINATOR IS A REFUSAL AND NOT A GUESS. The one thing this
#: brief exists to stop is a count printed without its population, so a missing
#: `M` cannot fall back to "print N alone" -- that is the output 338 misread.
#: And `selected` is CROSS-CHECKED against the file: two readings of one fact
#: that disagree mean the tool and its caller are looking at different runs.
_cnt() { sed -n "s/^$1 \([0-9]\+\)$/\1/p" "$CNT" | head -1; }
MPOP=$(_cnt population); NREACH=$(_cnt reached)
NALWAYS=$(_cnt always); NDECL=$(_cnt declared); NCSEL=$(_cnt selected)
if [ -z "$MPOP" ] || [ -z "$NCSEL" ] || [ -z "$NREACH" ] || [ -z "$NALWAYS" ] \
   || [ -z "$NDECL" ]; then
  echo "REFUSING (exit 2): tools/span_tests.py exited 0 but its --counts file is" >&2
  echo "  missing a count (population='${MPOP:-}' selected='${NCSEL:-}'" >&2
  echo "  reached='${NREACH:-}' always='${NALWAYS:-}' declared='${NDECL:-}')." >&2
  echo "  A GREEN here would have to print N with no M beside it, which is the" >&2
  echo "  one sentence brief 340 exists to stop. NO MARKER WRITTEN." >&2
  exit 2
fi
if [ "$NSEL" != "$NCSEL" ]; then
  echo "REFUSING (exit 2): the selection file holds $NSEL path(s) and the counts" >&2
  echo "  file says $NCSEL selected. Two readings of one fact disagree, so this" >&2
  echo "  run cannot say what it ran. NO MARKER WRITTEN." >&2
  exit 2
fi
echo "precheck: $NSEL of $MPOP tracked test file(s) selected BY SPAN"
echo "  ($NREACH reached by this span's own changes, $NALWAYS whole-tree arm(s)"
echo "  always included of $NDECL declared, $(( MPOP - NSEL )) not in the span)."
echo "  tools/span_tests.py wrote them; its verdict, its three matchers and its"
echo "  counts line are the lines above. THE RECEIPT RUNS ALL $MPOP."

SUMMARY="not run"
COLLECTED="not collected"
if [ "$NSEL" -eq 0 ]; then
  #: THE ONLY WAY HERE IS span_tests' NOT APPLICABLE verdict: a docs-only span.
  #: `make lint` is the whole of the pre-check for one, which is what the
  #: docs-only push route already says (CLAUDE.md).
  echo "precheck: NO TESTS TO RUN -- the span publishes no code, so there is no test"
  echo "  set to be empty OF. \`make lint\` above is the whole pre-check for a"
  echo "  docs-only span, and the marker says so."
else
  #: ---- THE GATES WOULD NOT BE TESTING THIS TREE (four_gates.sh's import-site
  #: refusal, one layer earlier and for the same reason). A bare pytest from a
  #: worktree resolves the four packages through the live venv's editable `.pth`
  #: files to the MAIN checkout, so a green here would be a green about another
  #: tree. ASKED OF `receipt_mode.assert_imports_inside`, which already does
  #: exactly this WITH ITS DENOMINATOR, rather than respelled: two spellings of
  #: one derivation is how `pcm_sec` happened.
  #:
  #: NOT APPLICABLE IS A STATE WITH A NAME. A tree with fewer than four `*/src`
  #: directories is not a checkout of this repo, so there are no packages to
  #: resolve and the question is not about it -- the count is printed either way.
  ISP_DIRS=0
  for _p in brain perception mind body; do
    test -d "$REPO/$_p/src" && ISP_DIRS=$(( ISP_DIRS + 1 ))
  done
  if [ "$ISP_DIRS" -ne 4 ]; then
    echo "precheck: import-site NOT APPLICABLE -- $ISP_DIRS of 4 src dirs under $REPO,"
    echo "  so this tree holds no packages to resolve and the run below is not about them."
  fi
  #: ---- THE INTERPRETER IS THE MAKEFILE'S OWN `$(UV)`, ASKED FOR AND NOT
  #: RESPELLED. Gate 1 ran `make lint`; a pytest that used another interpreter
  #: would not be reporting on the same workspace. `--eval` asks the Makefile for
  #: its own value, exactly as `four_gates.sh`'s per-file step does.
  #: `PRECHECK_UV` is the TEST SEAM and nothing else -- the same role
  #: `FOUR_GATES_MODE_TOOL` and `IMPORT_SITE_PY` play one file along -- and the
  #: line below PRINTS which of the two answered, so an operator who points it
  #: somewhere is choosing to.
  if [ -n "${PRECHECK_UV:-}" ] && [ -x "${PRECHECK_UV:-}" ]; then
    UV="$PRECHECK_UV"; UV_SRC="PRECHECK_UV (the test seam)"
  else
    UV=$(make --no-print-directory -s -C "$REPO" --eval='print-uv:;@echo $(UV)' print-uv 2>/dev/null)
    UV_SRC="the Makefile's own \$(UV)"
  fi
  if [ -z "$UV" ] || [ ! -x "$UV" ]; then
    echo "REFUSING (exit 2): could not resolve a uv to run pytest with (got '${UV:-}'" >&2
    echo "  from $UV_SRC). THIS IS NOT A PASS and no marker was written." >&2
    exit 2
  fi
  echo "precheck: uv $UV  (from $UV_SRC)"
  if [ "$ISP_DIRS" -eq 4 ]; then
    #: Run from `$REPO/tools` on `sys.path` with `-B`, and hand the probe THIS
    #: process's environment -- `-I` implies `-E`, which stops the OUTER
    #: interpreter reading PYTHONPATH for its own `sys.path` while leaving
    #: `os.environ` intact, so the probe still sees the caller's path.
    ISP_OUT=$(python3 -B -I - "$REPO" "$UV" <<'PYISP' 2>&1
import os, pathlib, subprocess, sys
repo = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(repo / "tools"))
import receipt_mode
py = subprocess.run([sys.argv[2], "run", "python", "-c", "import sys; print(sys.executable)"],
                    cwd=repo, capture_output=True, text=True)
exe = py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ""
if not exe:
    print("UNREAD: `uv run python` printed no interpreter: "
          + (py.stderr.strip().splitlines() or ["no output"])[-1][:160])
    raise SystemExit(2)
try:
    for line in receipt_mode.assert_imports_inside(pathlib.Path(exe), repo, dict(os.environ)):
        print("  " + line)
except receipt_mode.Unmeasured as exc:
    print("REFUSED: " + str(exc))
    raise SystemExit(3) from None
print(f"  interpreter {exe}")
PYISP
    )
    ISP_RC=$?
    printf '%s\n' "$ISP_OUT" | sed 's/^/precheck: import-site /'
    if [ "$ISP_RC" != 0 ]; then
      echo "REFUSING (exit 2): the four packages do not all import from $REPO, so a" >&2
      echo "  green here would be a green about another tree. Set PYTHONPATH over this" >&2
      echo "  tree's four src dirs (brain, perception, mind, body) and run again." >&2
      echo "  NO MARKER WRITTEN." >&2
      exit 2
    fi
  fi
  #: ---- THE COLLECTED COUNT, PRINTED BEFORE THE VERDICT (brief 247 step 1).
  #: `-o addopts=` clears the ini flags and the ones that matter are re-passed by
  #: hand, the way `receipt_mode.replay_files` does it: a count read under the
  #: project's own addopts is a count read under whatever a later edit puts
  #: there. A non-empty file set that collects ZERO tests is UNREADABLE, not
  #: green -- a selection that collects nothing certifies nothing.
  mapfile -t FILES < "$SEL"
  #: **345: THE COLLECTOR'S EXIT IS READ ON ITS OWN LINE, AND IT USED TO BE
  #: READ NOWHERE.** This was one command substitution -- `"$UV" run pytest
  #: --collect-only ... | tail -3 | grep -oE ... | head -1` -- and the only
  #: thing anybody asked of it was whether what came out the far end was
  #: EMPTY. `set -o pipefail` at the top of this file cannot help that: a
  #: pipeline's status is swallowed by the substitution, and a status nobody
  #: reads is not a status. So a `--collect-only` that printed a summary line
  #: and then CRASHED left `$COLLECTED` non-empty and this script went on to
  #: certify the tree -- a marker four gate scripts refuse to arm without.
  #:
  #: It is the third instance of one family on 2026-10-30: `make test` piped
  #: through `tail` read as exit 0 (19 of the 20 retained lines were the replay
  #: set), and `union_check.py` twice, printing `VERDICT: 0` over a real exit
  #: of 4. CLAUDE.md already says "never pipe a command whose exit gates an
  #: action"; this is that line enforced where it was being broken.
  #:
  #: The RUN two gates down always had this shape (`TEST_RC=$?` on its own
  #: line). The collection did not, because its output was being parsed rather
  #: than judged -- and a parse is not a substitute for an exit.
  COLLECT_OUT=$(PYTHONFAULTHANDLER=1 "$UV" run pytest -o addopts= --import-mode=importlib \
      -p no:cacheprovider -q --collect-only \
      -m "not live and not replay" "${FILES[@]}" 2>&1)
  COLLECT_RC=$?
  if [ "$COLLECT_RC" != 0 ]; then
    echo "REFUSING (exit 2): the collection itself exited $COLLECT_RC. A count parsed" >&2
    echo "  out of a failed collector is a number it happened to print, not a" >&2
    echo "  population -- and the pipe this used to run through would have reported" >&2
    echo "  \`tail\`'s 0. NO MARKER WRITTEN. Its last lines:" >&2
    printf '%s\n' "$COLLECT_OUT" | tail -5 | sed 's/^/    collect /' >&2
    exit 2
  fi
  #: AND THE PARSE IS STILL A PARSE, over output whose producer is now known to
  #: have succeeded. No exit is read from this pipeline, which is why it may be
  #: one.
  COLLECTED=$(printf '%s\n' "$COLLECT_OUT" | tail -3 \
      | grep -oE '[0-9]+ (test|tests) collected' | head -1)
  if [ -z "$COLLECTED" ]; then
    echo "REFUSING (exit 2): $NSEL file(s) were selected and pytest reported NO" >&2
    echo "  'N tests collected' line for them. An unreadable collection is not a zero" >&2
    echo "  and not a pass. NO MARKER WRITTEN." >&2
    exit 2
  fi
  echo "precheck: $COLLECTED from the $NSEL selected file(s), BEFORE the run:"
  printf '    %s\n' "${FILES[@]}"
  TEST_START=$(date -u +%FT%TZ)
  PYTHONFAULTHANDLER=1 "$UV" run pytest -q -rs -m "not live and not replay" "${FILES[@]}"
  TEST_RC=$?
  echo "precheck: pytest exit $TEST_RC  $TEST_START -> $(date -u +%FT%TZ)"
  if [ "$TEST_RC" != 0 ]; then
    echo "PRECHECK RED: the span's own tests exited $TEST_RC. NO MARKER WRITTEN." >&2
    echo "  This is the eighty minutes gates246 spent discovering 40 failures in two" >&2
    echo "  files its span did not name; they are above, and they cost minutes here." >&2
    exit 1
  fi
  SUMMARY="pytest 0 over $COLLECTED"
fi

#: --------------------------------------------------------------- THE MARKER
#: WRITTEN LAST AND ONLY ON GREEN. Its NAME is the tree id, so the gate's read is
#: a stat and not a parse; its FIRST LINE repeats the tree id, so a marker copied
#: from another tree is caught by its own contents and not only by its name.
mkdir -p "$REPO/.precheck" || {
  echo "PRECHECK: lint and tests are GREEN but $REPO/.precheck could not be created," >&2
  echo "  so nothing is certified and a receipt will still refuse. Fix the directory." >&2
  exit 2; }
{
  echo "tree $TREE"
  echo "head $HEAD_SHA"
  echo "stamp $(date -u +%FT%TZ)"
  echo "repo $REPO"
  echo "base $BASE $(git -C "$REPO" rev-parse --short "$BASE" 2>/dev/null || echo UNREADABLE)"
  echo "lint 0"
  #: **THE CERTIFICATE CARRIES BOTH NUMBERS** (340), and on ONE line: the gates
  #: echo `sed -n '2,8p'` of this marker into the receipt a reader quotes, so an
  #: eighth line would be a line nobody downstream prints.
  echo "tests $NSEL of $MPOP test file(s) selected by span ($NREACH reached, $NALWAYS whole-tree arm(s) always); $COLLECTED; $SUMMARY; the receipt runs all $MPOP"
} > "$REPO/.precheck/$TREE"
NMARK=$(find "$REPO/.precheck" -maxdepth 1 -type f -printf 'x\n' 2>/dev/null | grep -c .)
#: **THE VERDICT LINE SAYS WHAT IT RAN** (340, and it is the whole brief). The
#: word GREEN alone was read as a prediction about the receipt's suite; it is a
#: claim about N test files out of M, chosen by this span, and the sentence now
#: carries all three facts in the order a reader needs them.
echo "PRECHECK GREEN over $NSEL of $MPOP test file(s), selected by span; the receipt runs all $MPOP"
echo "PRECHECK GREEN tree $TREE -- certified in $REPO/.precheck/$TREE"

#: ---- 345: THE VERDICT LINE PRINTS THE EXACT WAIT FOR THE RECEIPT IT PREDICTS
#:
#: **DECISION 117 WAS WRITTEN AND WAS NOT HAPPENING**, and the 10-30 audit is
#: the measurement: 14,048 API calls and 3.72 billion cached-context tokens
#: across the three sessions, up from 10,458 and 2.2 billion the day the rule
#: went in, with the four largest agents declaring in their own DONEs that the
#: large majority of their calls were one-line waits. A rule with no call site
#: is advice. This is the call site: the operator is standing HERE, green, with
#: a receipt next, and the two commands that make that receipt one wait are
#: printed with THIS TREE'S OWN unit name in them.
#:
#: **THE MODE IS THE CLASSIFIER'S** (`receipt_mode.py`: "a mode a caller passes
#: is a mode a caller gets wrong at 2 a.m."), and this script does not branch
#: on it for anything but which command to print. UNREADABLE is said out loud
#: and is NOT a silent omission or a default to LIGHT: a blind instrument means
#: ABSENT. The marker above is the certificate and is already written, so
#: nothing below can turn this green into a refusal.
#: `$PUSH_RECEIPT_MODE` NAMES WHICH TOOL ANSWERS AND NEVER WHAT IT ANSWERS --
#: the same seam, by the same name, that `tools/push_gate.sh --land` reads, so
#: the pre-check and the lander cannot be pointed at two different classifiers.
PRED_TOOL=${PUSH_RECEIPT_MODE:-$REPO/tools/receipt_mode.py}
PRED_OUT=$(PYTHONPATH= python3 -B "$PRED_TOOL" --repo "$REPO" 2>&1)
PRED_RC=$?
case "$PRED_RC" in
  0) PRED=LIGHT ;;
  1) PRED=FULL ;;
  *) PRED=UNREADABLE ;;
esac
#: THE UNIT CARRIES THE TREE so two trees cannot collide on one name --
#: `systemd-run --collect` refuses the second, and a wait on the first box's
#: unit name would then be a wait on somebody else's run.
PRED_UNIT=${TREE:0:8}
if [ "$PRED" = UNREADABLE ]; then
  echo "precheck: receipt UNREADABLE -- $PRED_TOOL exited $PRED_RC, so"
  echo "  this run cannot say which receipt the span needs and will not guess at the"
  echo "  cheap one. Ask it yourself:  python3 tools/receipt_mode.py --verbose"
  printf '%s\n' "$PRED_OUT" | sed 's/^/    classifier /'
elif [ "$PRED" = LIGHT ]; then
  echo "precheck: receipt LIGHT -- the land runs lint and one test itself (decision"
  echo "  122), which is still minutes. Run it DETACHED and wait with ONE command:"
  echo "    systemd-run --user --unit=land-$PRED_UNIT --collect \\"
  echo "      -p WorkingDirectory=$REPO $REPO/tools/push_gate.sh --land"
  echo "    $REPO/tools/wait_on.sh unit land-$PRED_UNIT.service --max 590"
else
  echo "precheck: receipt FULL -- TWO runs (421): the engine-free gates (~107 min) with the"
  echo "  engine LIVE, then the window (the replay arms alone, minutes) with it stopped,"
  echo "  at any hour. Arm each DETACHED and wait with ONE command:"
  echo "    $REPO/tools/arm_watcher.sh --task <NNN> --unit gates-${PRED_UNIT}f \\"
  echo "      --ceiling derive --workdir $REPO -- \\"
  echo "      $REPO/tools/window_receipt.sh $REPO $HOME/bench-archive/gates<NNN> derive --phase engine-free"
  echo "    $REPO/tools/wait_on.sh unit gates-${PRED_UNIT}f.service --max 590"
  echo "  then, when that is green (and the quiet gate is OPEN):"
  #: **348 ITEM 4: THE FLAGS BELONG TO THE WRAPPER AND THE RECEIPT TAKES
  #: POSITIONALS.** 345 printed `window_receipt.sh --task <NNN> --unit ...`,
  #: which that script reads as worktree `--task`, archive `<NNN>`, guard
  #: minutes `--unit` -- and refuses at 92. The line printed to stop an agent
  #: guessing a command was itself a command that failed (340's third run,
  #: 2026-10-31 08:28Z). `tests/test_precheck.py` now runs THIS printed shape
  #: against `window_receipt.sh`'s own parser, so it cannot drift again.
  echo "    $REPO/tools/arm_watcher.sh --task <NNN> --unit gates-${PRED_UNIT}w \\"
  echo "      --ceiling window --workdir $REPO -- \\"
  echo "      $REPO/tools/window_receipt.sh $REPO $HOME/bench-archive/gates<NNN> derive"
  echo "    (window_receipt.sh takes POSITIONALS: <worktree> <archive-dir> <guard-min|derive>;"
  echo "     --task/--unit/--ceiling are arm_watcher.sh's; the SAME <archive-dir> both times)"
  echo "    $REPO/tools/wait_on.sh unit gates-${PRED_UNIT}w.service --max 590"
  echo "  (exit 3 from the wait is NOT a failure: it is the ten-minute ceiling of one"
  echo "   blocking command, so a FULL window is six to ten of these, not hundreds of"
  echo "   polls -- which is what the 10-30 token audit counted.)"
fi
#: THE COUNT IS A DENOMINATOR AND NOT HOUSEKEEPING: a directory holding one
#: marker and one holding forty are different stories, and markers are NEVER
#: deleted here -- a stale one names a tree no gate will ever ask about, and
#: nothing in this repo deletes what it did not create in the task.
echo "precheck: $NMARK marker(s) in $REPO/.precheck, this tree's among them"
exit 0
