#!/bin/bash
# THE LIVE ENGINE'S MEMORY WATCHDOG, ON THE PIN (brief 399, part 5).
#
# `deploy/hexapod-memwatch.service` runs this at every start: it reads the live
# engine's container name from BRAIN_ENGINE_CONTAINER in the brain's env file
# (`tools/engine_pin.py`, one key, no execution) and execs the MiaAI watchdog,
# `$MEMWATCH_SCRIPT <container> 6 5` -- boot_actor.py's argv, so the floors are
# the d9d10 ones. Until 399 the watchdog was only ever a transient
# `systemd-run --collect` unit, gone at a reboot while `unless-stopped` brought
# the engine back unwatched; the transient form is kept for a bench window only.
#
# REFUSES (exit 2) when the pin is unreadable, EMPTY (this box declares no
# engine: there is nothing to watch), or MEMWATCH_SCRIPT is unset or missing.
# `Restart=always` retries; the watchdog itself exits 0 when its container is
# not running ("container gone"), so the unit polls until the engine is up.
set -uo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
NAME=$(python3 "$HERE/engine_pin.py"); rc=$?
if [ "$rc" = 4 ]; then
  echo "engine-memwatch: REFUSED (exit 2): the pin is EMPTY -- this box declares no engine to watch" >&2; exit 2
elif [ "$rc" != 0 ] || [ -z "$NAME" ]; then
  echo "engine-memwatch: REFUSED (exit 2): the engine pin is unreadable (engine_pin rc=$rc); no name is assumed" >&2; exit 2
fi
if [ -z "${MEMWATCH_SCRIPT:-}" ] || [ ! -f "$MEMWATCH_SCRIPT" ]; then
  echo "engine-memwatch: REFUSED (exit 2): MEMWATCH_SCRIPT='${MEMWATCH_SCRIPT:-}' is not a file" >&2; exit 2
fi
echo "engine-memwatch: watching $NAME (BRAIN_ENGINE_CONTAINER) with $MEMWATCH_SCRIPT"
exec /bin/bash "$MEMWATCH_SCRIPT" "$NAME" 6 5
