#!/bin/bash
# The box census: every process on this box that would make a replay or receipt
# gate unsafe to read. Prints one `ps` line per such process and nothing else,
# so the caller's verdict is `wc -l` and a count of 0 is the only clean reading.
#
# WHY THIS FILE IS TRACKED. It lived outside the repo as
# `~/bench-archive/130/box-census.sh` and was referenced by hand from each
# night's receipt, which is how it acquired the `-m pytest` blind spot below
# and kept it: an instrument nobody can diff is an instrument nobody re-derives.
#
# IT IS A SHELL SCRIPT AND NOT PYTHON, deliberately. The census runs BEFORE
# every gate, including before anything has shown that the venv resolves, the
# four `.pth` files point where they should or `uv` works at all. A Python
# census would make the first reading of a receipt depend on the very thing the
# receipt is about to test, and a census that cannot run is indistinguishable,
# in the caller's `wc -l`, from a census that found nothing. `ps` + `awk` are
# the only things it needs.
#
# -------------------------------------------------------------- what it matches
#
# Matched on ARGV POSITIONS, never on the whole command line:
#   * argv[0] basename `pytest`                       -- a bare pytest
#   * argv[1] basename `pytest`                       -- a python running the
#     pytest script. THE SURVIVOR SHAPE: when the `uv` wrapper is killed this
#     is what keeps running, and a census that missed it is how 2026-10-02's
#     SIGSEGV got blamed on the GPU.
#   * argv[0] `uv`, argv[1] `run`, argv[2] `pytest`   -- the wrapper
#   * a PYTHON at argv[0] (or `uv run python`) whose option list reaches `-m`
#     with `pytest` after it -- THE FIX; see below. The glued `-mpytest` counts
#     too: it is the same invocation.
#   * a `perception-tick` (or a `uv` ...) carrying `--replay`. The LIVE
#     perception unit is excluded BY SHAPE and not by name: it never carries
#     `--replay`, so there is no unit name in here to go stale.
#
# THE BUG THIS FIXES. `python -m pytest` was invisible. In the `-m` form
# argv[1] is `-m` and `pytest` is argv[2], so neither the argv[0] nor the
# argv[1] test could see it, and the `uv run pytest` triple did not apply.
# Measured against real `ps` on gx10-1 with forged argv (2026-10-03):
#
#     .venv/bin/pytest tests/x.py            matched
#     python .venv/bin/pytest tests/x.py     matched
#     uv run pytest tests/x.py               matched
#     .venv/bin/python -m pytest tests/x.py  NOT MATCHED   <-- the blind spot
#     python3 -m pytest tests/x.py           NOT MATCHED
#     uv run python -m pytest tests/x.py     NOT MATCHED
#
# A FAILED `python3 -m pytest` HAS THE SAME SHAPE, which is why this matters:
# two such invocations either side of a census both read clean, so a receipt
# taken between them claims a quiet box it never had.
#
# WHY NOT A WHOLE-LINE GREP FOR "pytest". It matched the census's own author:
# any shell whose command line mentions pytest -- including the editor, the
# `grep`, and the agent asking the question -- reads as a running pytest.
#
# AND WHY THE `-m` SCAN IS ANCHORED ON argv[0]. `ps -eo args=` HANDS AWK A FLAT
# STRING, so awk's field splitting CANNOT TELL A SPACE INSIDE AN ARGV TOKEN FROM
# A SEPARATOR. `bash -c '<one long string>'` is three argv entries, but if that
# string contains `python3 -m pytest` then awk sees the fields `-m` and `pytest`
# all the same. The first version of this fix scanned every field for them and
# promptly matched THIS SCRIPT'S OWN TEST HARNESS -- the author's shell again,
# one layer down, and exactly the fault the whole-line grep was replaced for
# (found 2026-10-03 by running the function standalone).
# So the `-m` scan is anchored where the old matcher anchored: on $4, which is
# argv[0] and the one field that is reliably a whole argv entry, because
# executable paths do not contain spaces. Two anchors, no more:
#   * $4 is a python  (`python`, `python3`, `python3.12`: /^python[0-9.]*$/), or
#   * $4 is `uv` and $5 is `run`  (the wrapper, whose own tokens are real argv).
# A shell is NEVER scanned, and NOTHING IS LOST BY THAT: `bash -c 'python -m
# pytest x'` spawns a CHILD whose own `ps` line is `python -m pytest x` with
# python at argv[0], so the running pytest is still counted -- counted as the
# process it actually is, rather than as the shell that launched it.
#
# WITHIN THAT ARGV, PYTHON'S OWN CLI SEMANTICS BOUND THE SCAN. Options come
# first and the first `-m` or `-c` ends them, so the scan walks forward to
# whichever comes first: `-m` with `pytest` after it matches, `-m` with anything
# else does not, and `-c` STOPS the scan -- everything after `-c` is a code
# string, and a `python -c '... -m pytest ...'` is not a running pytest.
# `python -X dev -m pytest` and `python -u -m pytest` are therefore caught
# without the scan ever leaving the option list.
#
# WHAT THIS DELIBERATELY DOES NOT CATCH, stated so it is a choice and not a
# blind spot: `coverage run -m pytest`, and any other runner that is not a
# python or `uv` at argv[0]. Nothing in this repo invokes pytest that way; if
# something starts to, the runner joins the two anchors above and gets a test.
#
# ---------------------------------------------------------------------- usage
#   tools/box_census.sh            read this box's process table
#   tools/box_census.sh --stdin    read `ps -eo pid=,ppid=,etimes=,args=`-shaped
#                                  lines from stdin; this is how
#                                  `tests/test_box_census.py` drives the
#                                  matcher. The tests MUST NOT spawn a real
#                                  `python -m pytest` to check the matcher:
#                                  such a process is exactly what every other
#                                  census on this box is looking for, and the
#                                  test would void whatever receipt was running.
#                                  One matcher, two input sources, no second
#                                  copy of the awk.
# Exit status is 0 whether or not anything matched: the COUNT is the reading,
# and an exit code here would be mistaken for the gate's own verdict.
set -u

_usage() {
    sed -n '2,/^set -u$/p' "$0" | sed 's/^# \{0,1\}//'
}

# A LOOP, NOT A SINGLE `case` (246 step 4): the old form read `${1-}` once, so
# `--stdin --with-match` was unreachable by construction -- the second flag became
# "unknown argument". The empty-string branch is KEPT rather than tidied away,
# because callers pass `""` for "no source given" and dropping it would turn a
# working call into exit 2.
_source=ps
_with_match=0
while [ $# -gt 0 ]; do
    case "$1" in
        "")           shift ;;
        --stdin)      _source=stdin; shift ;;
        # 246 step 4: PREPEND THE EVIDENCE, OPT IN. The row shape
        # `pid ppid etimes argv...` has fourteen consumers; changing it for
        # everybody to serve one reader is how a census starts disagreeing with
        # itself. The alternative was `four_gates.sh` re-running this anchored
        # scan over the argv it already holds, which is a SECOND SPELLER of the
        # rule this file owns -- the fault 248 recorded three times over.
        --with-match) _with_match=1; shift ;;
        -h|--help)    _usage; exit 0 ;;
        *) echo "box_census.sh: unknown argument: $1" >&2
           echo "usage: box_census.sh [--stdin] [--with-match]" >&2
           exit 2 ;;
    esac
done

# $1 pid  $2 ppid  $3 etimes  $4.. argv. ONE copy of the matcher, fed by either
# source; `--stdin` exists so a test can drive this exact program.
_match() {
    awk -v with_match="$_with_match" '
      function base(s) { n = split(s, p, "/"); return p[n] }
      {
        if (NF < 4) next
        b0 = base($4); b1 = (NF >= 5 ? base($5) : "")
        # THE TOKEN THAT MATCHED AND ITS argv INDEX (246 step 4). argv[0] is field 4,
        # so field i is argv index i-4. Recorded at EVERY site that can set a flag,
        # because a row whose evidence is "argv[0..2]" cannot be checked by a reader
        # when the thing that matched was argv[9] -- and the whole point of printing
        # three fields rather than the command line is that whole command lines in a
        # receipt are what the truncation exists to prevent.
        mtok = ""; midx = -1
        is_pytest = 0
        if (b0 == "pytest")                                   { is_pytest = 1; mtok = $4; midx = 0 }
        else if (b1 == "pytest")                              { is_pytest = 1; mtok = $5; midx = 1 }
        else if (b0 == "uv" && $5 == "run" && $6 == "pytest") { is_pytest = 1; mtok = $6; midx = 2 }
        # THE -m FORM. ANCHORED ON $4 (argv[0]) and bounded by the option list
        # of python itself -- see the header for why an unanchored scan matched
        # the test harness of this very script. (No apostrophes in here: the awk
        # program is a single-quoted shell string, and one closed it. 2026-10-03.)
        if (!is_pytest) {
          start = 0
          if (b0 ~ /^python[0-9.]*$/)                   start = 5
          else if (b0 == "uv" && $5 == "run")           start = 6
          if (start) {
            for (i = start; i <= NF; i++) {
              if ($i == "-mpytest") { is_pytest = 1; mtok = $i; midx = i - 4; break }
              if ($i == "-c") break          # a code string, not an option list
              if ($i == "-m") {
                if (i < NF && base($(i + 1)) == "pytest") {
                  # JOINED WITH A COMMA, NOT A SPACE: this field is read by
                  # `read -r mev pid ppid ...` on the other side, so a space here
                  # would shift every column after it and `pid` would become the
                  # word "pytest". Caught by driving it, not by reading it.
                  is_pytest = 1; mtok = $i "," $(i + 1); midx = i - 4
                }
                break                        # the first -m ends the options
              }
            }
          }
        }
        # The replay shape, unchanged: the live perception unit carries no
        # --replay, so it is excluded without this file naming it.
        is_replay = 0
        if (b0 ~ /perception-tick/ || b1 ~ /perception-tick/ || b0 == "uv") {
          for (i = 4; i <= NF; i++) if ($i == "--replay") {
            is_replay = 1
            if (midx < 0) { mtok = $i; midx = i - 4 }
          }
        }
        if (is_pytest || is_replay) {
          if (with_match) printf "%d:%s %s\n", midx, mtok, $0
          else print
        }
      }'
}

if [ "$_source" = stdin ]; then
    _match
else
    ps -eo pid=,ppid=,etimes=,args= | _match
fi
