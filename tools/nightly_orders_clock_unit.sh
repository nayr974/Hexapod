#!/usr/bin/env bash
# BRIEF 776: THE NIGHTLY THAT CARRIES test-orders AND THE WHOLE-TREE test-clock.
#
# They left the FULL receipt (776): a FULL is now lint, `make test`, the span's
# clock arms (`make test-clock-span`) and the window's replay arms. The two
# whole-tree sweeps still run, once a night on gx10-2, against ORIGIN/MAIN, by
# `tools/nightly_receipt.sh --gates "test-orders test-clock"` -- the same runner
# the five-gate nightly uses (tmpfs worktree, no `.venv`, imports asserted inside
# it, its own temp tree), with its own archive and a parseable last line:
#
#   NIGHTLY-VERDICT result=<GREEN|RED|SKIPPED> date=... gates=test-orders:<n>,test-clock:<n> head=... tree=... failing=...
#
# read by `tools/nightly_verdict.py <archive>/<date>/verdict.txt`.
#
# THIS SCRIPT MAKES THE TIMER AND DOES NOTHING ELSE. Bare, it PRINTS the one
# `systemd-run` command and exits 0 without running it; `--create` runs it. The
# transient timer it makes is `--user` and does not survive a reboot (re-run
# `--create` after one). It never starts the service by hand: the first run is
# the timer's.
#
# Usage:
#   tools/nightly_orders_clock_unit.sh [--create] [--on-calendar SPEC] [--repo DIR]
#       [--archive DIR] [--timeout-s N]
#
# `NIGHTLY_UNIT_SYSTEMD_RUN` names the binary (a test's seam: the tests hand it a
# stub, so no arm can create a real timer).
set -euo pipefail

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO=$(cd -- "$HERE/.." && pwd -P)
UNIT=hexapod-nightly-orders-clock
#: 06:30Z: three hours before the five-gate nightly's 09:30Z, so the two never
#: run as two pytest trees at once (each also yields to the other while it runs).
CALENDAR="*-*-* 06:30:00 UTC"
ARCHIVE="$HOME/bench-archive/nightly-orders-clock"
#: The five-gate unit's bound (deploy/gx10-2/hexapod-nightly-receipt.service): a
#: hung run must not block the next night's; a bound, not a prediction.
TIMEOUT_S=25200
CLOCK_SHARDS=3
CREATE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --create) CREATE=1; shift ;;
    --on-calendar) CALENDAR=${2:?--on-calendar needs a value}; shift 2 ;;
    --repo) REPO=${2:?--repo needs a value}; shift 2 ;;
    --archive) ARCHIVE=${2:?--archive needs a value}; shift 2 ;;
    --timeout-s) TIMEOUT_S=${2:?--timeout-s needs a value}; shift 2 ;;
    *) echo "usage: $0 [--create] [--on-calendar SPEC] [--repo DIR] [--archive DIR] [--timeout-s N]" >&2; exit 2 ;;
  esac
done
case "$REPO" in /*) ;; *) echo "--repo must be absolute: $REPO" >&2; exit 2 ;; esac
case "$TIMEOUT_S" in ''|*[!0-9]*) echo "--timeout-s must be whole seconds: $TIMEOUT_S" >&2; exit 2 ;; esac
[ -x "$REPO/tools/nightly_receipt.sh" ] || { echo "not executable: $REPO/tools/nightly_receipt.sh" >&2; exit 2; }

SYSTEMD_RUN=${NIGHTLY_UNIT_SYSTEMD_RUN:-systemd-run}
CMD=("$SYSTEMD_RUN" --user "--unit=$UNIT"
     "--description=Hexapod nightly test-orders + whole-tree test-clock against origin/main (776)"
     "--on-calendar=$CALENDAR"
     --timer-property=Persistent=true --timer-property=AccuracySec=1min
     --service-type=oneshot "--property=TimeoutStartSec=$TIMEOUT_S"
     "--working-directory=$REPO"
     "--setenv=NIGHTLY_ARCHIVE=$ARCHIVE"
     #: each clock arm in three shards: four arms x 3 = 12 pytest processes, the
     #: whole-tree sweep in 627 s on gx10-2 (776, measured; ~0.9 GiB RSS each)
     "--setenv=CLOCK_SHARDS=$CLOCK_SHARDS"
     "--setenv=PATH=$PATH"
     "$REPO/tools/nightly_receipt.sh" --gates "test-orders test-clock")

printf 'unit     %s (.timer + .service, --user, transient)\n' "$UNIT"
printf 'calendar %s\n' "$CALENDAR"
printf 'archive  %s/<date>/verdict.txt (last line NIGHTLY-VERDICT ...)\n' "$ARCHIVE"
printf 'command  '; printf '%q ' "${CMD[@]}"; printf '\n'
if [ "$CREATE" != 1 ]; then
  echo "NOT CREATED: this prints the command; --create runs it."
  exit 0
fi
"${CMD[@]}"
echo "CREATED: systemctl --user list-timers $UNIT.timer shows its next elapse."
