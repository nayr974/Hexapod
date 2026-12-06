# shellcheck shell=bash
# A GATE'S ROOM, ITS OWN TEMP TREE AND ITS END LINE (brief 661). SOURCED, never run:
# `tools/four_gates.sh` and `tools/push_gate.sh --land` source this file from their
# own directory, so both gates carry one copy of each rule.
#
# **WHY.** 2026-11-27 12:19Z: gx10-2's root filesystem (917 G, ~95% used, and /tmp is
# on it) filled during a LIGHT `push_gate.sh --land`, whose pytest tree was
# /tmp/pytest-of-ryan/pytest-8613. The gate exited 1, nobody read it for nine hours,
# and at 15:22Z the voice unit (`tts-qwen3-vc`) failed on the full disk
# (`docs/rules/incidents.md`, 2026-11-27). Three rules came out of it, one function
# each below:
#
#   gate_room_check  every filesystem the gate writes to (the worktree's, the temp
#                    tree's, the archive's) is read in the gate's first seconds, and
#                    one under GATE_ROOM_FLOOR_BYTES ends the gate REFUSED, exit 86,
#                    with the filesystem and the figure named. Nothing is created.
#   gate_tmp_make    pytest's basetemp root (and every tempfile the suite makes) is a
#                    directory THIS RUN names, on the box's own filesystem with the
#                    most room; `TMPDIR` is exported to it.
#   gate_tmp_remove  that directory is removed at the gate's end, green, red or
#                    refused, from the EXIT trap, after asserting the path is the one
#                    this run made.
#   gate_tmp_sweep   at its start, a gate removes its OWN label's trees whose pid
#                    is dead (a SIGKILLed run's), each listed by path first.
#   gate_end_line    the gate's end is ONE line: unit, exit, class, first red.
#
# **THE FLOOR IS MEASURED, NOT CHOSEN** (brief 661 (1)). MEASURED 2026-11-27
# 18:24-18:45Z on gx10-2, in a throwaway worktree at 03e46f89, green (15,732 passed):
#   TMPDIR=/tmp/hg-m661 UV_PROJECT_ENVIRONMENT=<live venv> UV_NO_SYNC=1 \
#     PYTHONPATH=brain/src:mind/src:body/src:perception/src nice -n 10 ionice -c3 make test
# with a watcher taking `du -sB1` (ALLOCATED bytes) of /tmp/hg-m661 every 10 s:
#   GATE_SUITE_WRITE_BYTES  that peak, 4,348,747,776 B (both pytest sessions of
#                           `make test`; the largest single test's tree is ~6 MB).
# The APPARENT size peaked at 83.8 GB and is not a write: it is almost all the two
# sparse tables `tests/deploy/test_435_live_plan_checkpoint.py` truncates to 28.8
# and 51.2 GB, 0 blocks on ext4, which `live_plan.py` only ever stats and nothing
# in the suite or the gates copies, tars or rewrites.
# A gate's temp tree holds up to THREE pytest sessions at once (pytest keeps the
# three newest `pytest-<N>` under `pytest-of-<user>/`, and a FULL receipt runs a
# dozen sessions in one tree), so the gate's own write is 3 x the suite's, plus a
# quarter for growth, the same margin `arm_watcher.sh` puts on a derived ceiling.
# And the gate must END with the box's own floor still standing: soma's disk vital
# calls a filesystem bad under 25 GB (`mind/src/mind/vitals.py` DISK_MIN_GB, the
# largest pinned model re-pulled), so a gate never starts unless its write fits
# ABOVE that line:
#   floor = 3 x GATE_SUITE_WRITE_BYTES x 1.25 + 25 GB
#
# **THE ONE SEAM IS A TEST'S**: `GATE_ROOM_FREE_BYTES` replaces the free figure df
# reads (the filesystem is still df's), so a refusal is driven without filling a
# disk; every line it shapes says FAKED. `GATE_TMP_ROOTS` names the candidate roots
# (default /tmp, then /var/tmp; NOT an inherited `$TMPDIR`, so a gate run inside
# another gate's suite does not nest one tree in the other).
#
# **THE TREE'S NAME IS SHORT ON PURPOSE: `<root>/hg-<label>-<pid>`.** A unix socket
# path is capped at 107 bytes, and the suite binds sockets under pytest's tree
# (`<TMPDIR>/pytest-of-<user>/pytest-<N>/<test, 30 chars>0/a/brain.sock`). MEASURED
# 2026-11-27 (661): with TMPDIR `/var/tmp/hexapod-measure-661-1795802534` (39
# chars) `tests/rules/test_390_a_restart_closes_its_streams.py` and
# `tests/rules/test_perception_store_sink_recovery.py` failed `AF_UNIX path too
# long` at 108 bytes; under /tmp the same socket is 73. So the prefix is kept within
# 12 bytes of /tmp's, and /tmp is listed first so a tie (one filesystem, gx10-2's
# and gx10-1's case) takes it.

#: Measured 2026-11-27 (brief 661): the peak `du -sb` of one `make test`'s TMPDIR.
GATE_SUITE_WRITE_BYTES=4348747776
#: soma's disk floor, `mind/src/mind/vitals.py` DISK_MIN_GB (25 GB, decimal).
GATE_BOX_RESERVE_BYTES=25000000000
GATE_ROOM_FLOOR_BYTES=$(( GATE_SUITE_WRITE_BYTES * 3 * 125 / 100 + GATE_BOX_RESERVE_BYTES ))
#: The refusal's exit status, the same in both gates: unused by either file's table
#: (four_gates.sh: 0/1/2/87-98; push_gate.sh: 0-22 and 93).
GATE_ROOM_EXIT=86

GATE_TMP="" GATE_TMP_MADE="" GATE_TMP_ROOT=""
GATE_FIRST_RED=""

#: `<N> GB` with one decimal, decimal units, the way df -H and soma both print.
_gate_gb() { awk -v b="$1" 'BEGIN { printf "%.1f GB", b / 1e9 }'; }

#: The nearest existing ancestor of a path: an archive directory the gate is about to
#: create has no filesystem of its own yet, its parent's is the one it will land on.
_gate_existing() {
  local p=$1
  while [ -n "$p" ] && [ ! -e "$p" ]; do p=$(dirname -- "$p"); done
  printf '%s' "${p:-/}"
}

#: `<avail bytes> <mount target> <source> <fstype>` for the filesystem holding $1.
_gate_df() {
  local line
  line=$(df -B1 --output=avail,target,source,fstype -- "$(_gate_existing "$1")" 2>/dev/null | tail -n 1)
  [ -n "$line" ] || return 1
  if [ -n "${GATE_ROOM_FREE_BYTES+x}" ]; then
    set -- $line
    printf '%s %s %s %s\n' "$GATE_ROOM_FREE_BYTES" "$2" "$3" "$4"
  else
    printf '%s\n' "$line"
  fi
}

#: RAM is not room: a tmpfs is memory, and a gate tree there is memory pressure on a
#: box whose speech engines have a 16 GiB MemAvailable watchdog (2026-11-07).
_gate_is_ram() { case "$1" in tmpfs|ramfs|devtmpfs) return 0 ;; esac; return 1; }

#: Choose the temp root: the candidate whose filesystem has the most free bytes, RAM
#: filesystems excluded, the first listed on a tie. Read-only; prints one line per
#: candidate and the choice. Sets GATE_TMP_ROOT.
gate_tmp_choose() {
  local roots c best="" bestfree=-1 avail target src fstype
  roots=${GATE_TMP_ROOTS:-/tmp /var/tmp}
  for c in $roots; do
    [ -d "$c" ] || { echo "  temp candidate $c: not a directory, skipped"; continue; }
    read -r avail target src fstype < <(_gate_df "$c") || {
      echo "  temp candidate $c: df could not read it, skipped"; continue; }
    if _gate_is_ram "$fstype"; then
      echo "  temp candidate $c: on $target ($fstype), RAM and not room, skipped"; continue
    fi
    echo "  temp candidate $c: on $target ($src, $fstype) $(_gate_gb "$avail") free"
    if [ "$avail" -gt "$bestfree" ]; then best=$c; bestfree=$avail; fi
  done
  GATE_TMP_ROOT=$best
  [ -n "$best" ]
}

#: The room check. Args: a label for the lines, then every path the gate writes to.
#: Each distinct filesystem is read once and named with every path that lands on it.
#: Returns 0 with one `room` line per filesystem, or GATE_ROOM_EXIT after printing
#: `REFUSED (exit 86): ...` naming the filesystem and the figure. Creates nothing.
gate_room_check() {
  local label=$1; shift
  local p avail target src fstype faked="" bad=0
  local -A seen=() free=() what=()
  local -a order=()
  [ -n "${GATE_ROOM_FREE_BYTES+x}" ] && faked=" (FAKED by GATE_ROOM_FREE_BYTES, a test's seam)"
  for p in "$@"; do
    [ -n "$p" ] || continue
    if ! read -r avail target src fstype < <(_gate_df "$p"); then
      echo "$label REFUSED (exit $GATE_ROOM_EXIT): df could not read the filesystem of $p, so its room is unmeasured"
      return "$GATE_ROOM_EXIT"
    fi
    if [ -z "${seen[$target]+x}" ]; then
      seen[$target]=1; order+=("$target"); free[$target]=$avail
      what[$target]="$src $fstype: $p"
    else
      what[$target]="${what[$target]}, $p"
    fi
  done
  for target in "${order[@]}"; do
    if [ "${free[$target]}" -lt "$GATE_ROOM_FLOOR_BYTES" ]; then
      echo "$label REFUSED (exit $GATE_ROOM_EXIT): filesystem $target has $(_gate_gb "${free[$target]}") free${faked}, under the gate's floor of $(_gate_gb "$GATE_ROOM_FLOOR_BYTES") ($target holds ${what[$target]})"
      bad=1
    else
      echo "$label room $target $(_gate_gb "${free[$target]}") free${faked}, floor $(_gate_gb "$GATE_ROOM_FLOOR_BYTES") ($target holds ${what[$target]})"
    fi
  done
  if [ "$bad" = 1 ]; then
    echo "  floor = 3 x $(_gate_gb "$GATE_SUITE_WRITE_BYTES") (one suite's measured temp write; a tree holds three sessions) x 1.25 + 25 GB (soma's disk floor). NOTHING WAS RUN OR CREATED."
    return "$GATE_ROOM_EXIT"
  fi
  return 0
}

#: THE STALE SWEEP (661). A run killed by SIGKILL (a unit's stop timeout, a reboot
#: mid-gate) never reaches its EXIT trap, so its tree would sit in /tmp for the next
#: gate to trip on -- the planning session's theory of 2026-11-27 is exactly that,
#: trees left over 36 days of uptime. So at its start a gate removes every tree of
#: ITS OWN naming, `<root>/hg-<label>-<pid>`, under every candidate root, whose pid is
#: no longer alive: each is listed by path before its rm, and nothing else is
#: touched -- another label's tree, a live pid's, a name that is not exactly
#: `hg-<label>-<digits>`, a symlink, or a directory not owned by this user.
gate_tmp_sweep() {
  local label=$1 roots r d pid n=0
  roots=${GATE_TMP_ROOTS:-/tmp /var/tmp}
  for r in $roots; do
    for d in "$r"/hg-"$label"-*; do
      [ -d "$d" ] && [ ! -L "$d" ] && [ -O "$d" ] || continue
      pid=${d##*/hg-"$label"-}
      case "$pid" in ''|*[!0-9]*) continue ;; esac
      [ "$pid" = "$$" ] && continue
      if kill -0 "$pid" 2>/dev/null || [ -e "/proc/$pid" ]; then
        echo "stale sweep: $d KEPT (pid $pid is alive)"
        continue
      fi
      echo "stale sweep: removing $d (pid $pid is not alive; a run of this gate that never reached its end)"
      chmod -R u+rwX -- "$d" 2>/dev/null
      rm -rf --one-file-system -- "$d"
      n=$((n + 1))
    done
  done
  echo "stale sweep: $n stale hg-$label-* tree(s) removed"
}

#: Make this run's temp tree under GATE_TMP_ROOT and export TMPDIR to it. The name
#: is `hg-<label>-<pid>` (label `fg` four_gates, `ld` a land, `nt` the nightly): this shell's pid makes
#: it this run's, and it is SHORT for the socket cap above. `mkdir` without -p, so a
#: name that already exists (a killed run's tree under a recycled pid) is refused
#: rather than adopted.
gate_tmp_make() {
  local label=$1 d
  [ -n "$GATE_TMP_ROOT" ] || return 1
  d="$GATE_TMP_ROOT/hg-$label-$$"
  mkdir -- "$d" || return 1
  GATE_TMP=$d GATE_TMP_MADE=$d
  export TMPDIR=$d
  echo "temp tree $d (TMPDIR: pytest's basetemp root and every tempfile; the most room among the box's own filesystems; removed at this gate's end, green or red)"
}

#: Remove this run's temp tree. ASSERTS before the first rm: the path is the one
#: gate_tmp_make made in THIS shell, its name is a gate tree's, it is a directory and
#: not a symlink. Anything else is left standing and said.
gate_tmp_remove() {
  local d=$GATE_TMP
  [ -n "$d" ] || return 0
  GATE_TMP=""
  if [ "$d" != "$GATE_TMP_MADE" ] || [ -L "$d" ] || [ ! -d "$d" ]; then
    echo "temp tree NOT REMOVED: $d is not the directory this run made ($GATE_TMP_MADE)"
    return 1
  fi
  case "${d##*/}" in
    hg-*-"$$") : ;;
    *) echo "temp tree NOT REMOVED: $d does not carry this run's name"; return 1 ;;
  esac
  chmod -R u+rwX -- "$d" 2>/dev/null
  rm -rf --one-file-system -- "$d"
  if [ -e "$d" ]; then
    echo "temp tree $d: rm left it standing"
    return 1
  fi
  echo "temp tree $d removed"
}

#: The unit this gate runs in, from its own cgroup: `gates661.service`,
#: `land-1a2b3c4d.service`; `none` when run by hand from a session scope.
gate_unit() {
  local u
  u=$(awk -F/ '{ print $NF }' /proc/self/cgroup 2>/dev/null | grep -m1 '\.service$')
  printf '%s' "${u:-none}"
}

#: The first red in the given logs: an anchored `FAILED <id>` / `ERROR <id>` at column
#: 0 if any log has one, else the first `_____ <name> _____` failure header (`make
#: test`'s `-q -rs` prints no FAILED line, only the headers; nightly_receipt.sh's
#: `failing_ids` reads the same two shapes).
gate_first_red_in() {
  local f
  for f in "$@"; do
    [ -f "$f" ] || continue
    awk '/^(FAILED|ERROR) [^ ]/ { print $2; found = 1; exit } END { exit !found }' "$f" && return 0
  done
  for f in "$@"; do
    [ -f "$f" ] || continue
    awk '/^_+ [^ ]+ _+$/ && $2 !~ /^(ERROR|FAILURES|warnings)$/ { print $2; found = 1; exit }
         END { exit !found }' "$f" && return 0
  done
  return 1
}

#: THE END LINE (brief 661 (3)). Args: gate name, exit, class, first red, file.
#: Printed as stdout's LAST line and written (overwritten, never appended) to the
#: file, so the unit's journal, the arm_watcher log and that file carry one line:
#:   GATE_END gate=<g> unit=<u> exit=<n> class=<GREEN|RED|REFUSED|VOID|WAITED|NETWORK> first_red=<id|-> [load_flake=<id>,<id>] at=<UTC>
#: A failure line is WORK OWED by whoever reads it (docs/rules/worker-conduct.md),
#: never a thing to wait on. 818: `load_flake=` is there only when a land's test
#: step was red under load on ids that then passed alone (arg 6, newline-separated
#: ids; each id's blanks become `_` as first_red's do, the ids joined by `,`). It
#: is work owed too: each id's test is to be fixed.
gate_end_line() {
  local g=$1 rc=$2 class=$3 red=${4:--} file=${5:-} flakes=${6:-} line lf=""
  red=$(printf '%s' "$red" | tr -s ' \t\n' '_')
  if [ -n "$flakes" ]; then
    lf=" load_flake=$(printf '%s\n' "$flakes" | sed '/^$/d; s/[[:space:]]\{1,\}/_/g' | paste -sd, -)"
  fi
  line="GATE_END gate=$g unit=$(gate_unit) exit=$rc class=$class first_red=${red:--}$lf at=$(date -u +%FT%TZ)"
  if [ -n "$file" ]; then printf '%s\n' "$line" > "$file" 2>/dev/null || true; fi
  printf '%s\n' "$line"
}

#: ----------------- 821: THE TEST STEP'S ENVIRONMENT, ONE BUILDER FOR BOTH GATES
#: 818's four `tests/test_push_gate.py` arms were green in its FULL receipt and red
#: in every land after it, because the receipt's `make test` and the land's ran
#: under different environments and nothing said so: the land asked for the load
#: rerun (`TEST_SHARDS_LOAD_RERUN=3`) and the receipt inherited whatever its caller
#: had. So the test step's environment is built HERE, once, for both, and the one
#: place they differ is a `case` arm below rather than a word on one call site.
#:
#: `gate_test_env ROLE [GUARD...]` sets the array GATE_TEST_ENV, the argv prefix
#: of `env` for the gate's test step (`env "${GATE_TEST_ENV[@]}" make test`):
#:   receipt  the guards, and the rerun ask REMOVED (`-u`): a receipt never
#:            inherits it from the shell it was started in, so its green is
#:            about the tree alone
#:   land     the guards, and the rerun ask: TEST_SHARDS_LOAD_RERUN=$GATE_LAND_LOAD_RERUN
#: GUARD words are `NAME=value` (push_gate's guards array; a receipt passes none:
#: its caller sets them, and `four_gates.sh` asserts and does not repair them).
#: `gate_test_env_line ROLE` is the one printed line, the same in both gates.
GATE_LAND_LOAD_RERUN=3
GATE_LOAD_RERUN_NAME=TEST_SHARDS_LOAD_RERUN
GATE_TEST_ENV=()
gate_test_env() {
  local role=$1
  shift
  GATE_TEST_ENV=( -u "$GATE_LOAD_RERUN_NAME" "$@" )
  case "$role" in
    receipt) ;;
    land) GATE_TEST_ENV+=( "$GATE_LOAD_RERUN_NAME=$GATE_LAND_LOAD_RERUN" ) ;;
    *) printf 'gate_test_env: unknown role %s\n' "$role" >&2; GATE_TEST_ENV=(); return 2 ;;
  esac
}
gate_test_env_line() {
  local other
  case "$1" in receipt) other=land ;; *) other=receipt ;; esac
  printf 'test-env %s: env %s   (the %s differs ONLY in %s; tools/gate_room.sh gate_test_env)\n' \
    "$1" "${GATE_TEST_ENV[*]}" "$other" "$GATE_LOAD_RERUN_NAME"
}

#: ----------------- 821: THE LAND PATH, AND ITS TESTS UNDER THE LAND'S ENVIRONMENT
#: The files a land runs through. A FULL receipt of a span that touches one of them
#: runs `tests/test_push_gate.py` and the span's own gate test files ONCE MORE,
#: under `gate_test_env land` (`four_gates.sh`'s `land-env` gate), so a test that
#: is green only outside a land (818) is red in the receipt and not in the land.
GATE_LAND_PATH="tools/push_gate.sh tools/test_shards.py tools/gate_room.sh tools/clock_arms.py tools/receipt_mode.py"
GATE_LAND_ALWAYS_TESTS="tests/test_push_gate.py"

#: `gate_land_path_touched REPO`: the land-path files the span (origin/main...HEAD)
#: changes, one per line; nothing when it changes none. Exit 1 when the span cannot
#: be read (no origin/main): NOT APPLICABLE, which the caller says by name.
gate_land_path_touched() {
  local repo=$1 changed p
  git -C "$repo" rev-parse -q --verify origin/main >/dev/null 2>&1 || return 1
  changed=$(git -C "$repo" diff --name-only origin/main...HEAD 2>/dev/null) || return 1
  for p in $GATE_LAND_PATH; do
    printf '%s\n' "$changed" | grep -qxF -- "$p" && printf '%s\n' "$p"
  done
  return 0
}

#: `gate_land_env_tests REPO TOUCHED...`: the test files the land-env gate runs, one
#: per line: `tests/test_push_gate.py`, then every test file the span changes
#: (`tests/**/test_*.py`, present in the tree) that names a touched land-path file
#: by its base name -- the gate's own tests, as the span wrote them.
gate_land_env_tests() {
  local repo=$1 f p
  shift
  {
    for f in $GATE_LAND_ALWAYS_TESTS; do
      [ -f "$repo/$f" ] && printf '%s\n' "$f"
    done
    git -C "$repo" diff --name-only origin/main...HEAD -- 'tests/' 2>/dev/null |
      while IFS= read -r f; do
        case "$f" in */test_*.py|test_*.py) ;; *) continue ;; esac
        [ -f "$repo/$f" ] || continue
        for p in "$@"; do
          if grep -qF -- "${p##*/}" "$repo/$f"; then printf '%s\n' "$f"; break; fi
        done
      done
  } | awk '!seen[$0]++'
}
