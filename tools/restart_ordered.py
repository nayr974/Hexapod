#!/usr/bin/env python3
"""Restart the brain, WAIT FOR THE STORE SOCKET TO ANSWER, then restart perception.

    tools/restart_ordered.py                 # the whole ordered restart
    tools/restart_ordered.py --dry-run       # print the two commands, run neither
    tools/restart_ordered.py --wait-only     # restart nothing; just read the socket

WHY THIS FILE EXISTS, AND IT IS NOT A CONVENIENCE. On 2026-10-17 19:26:39Z a
`systemctl --user restart brain.service perception.service` restarted both IN
ONE COMMAND. `deploy/brain.service:234` owns `/run/user/1000/hexapod` with
`RuntimeDirectory=hexapod` (mode 0700 at `:235`), neither unit carries a
`RuntimeDirectoryPreserve` line so systemd's default `no` applies, and the
brain's STOP therefore DELETES that directory and the store socket in it.
Perception started 0 s later, inside that window, found no socket, and
`perception/src/perception/tick.py`'s `open_ledger` connects ONCE per process:
it ticked normally into a log-only sink for 12.5 minutes -- 1,662
`perception.tick` INFO lines, ERROR 0, write-failure warnings 0, `frame.jpg`
and `faces.json` still written, healthy on every surface but the only one that
mattered -- until a SECOND HUMAN RESTART ended it at 19:39:09Z. 3 ledger rows
with `source='perception'` in that window, against 564 in the 12.5 minutes
before and 1,513 after. The robot then greeted a man who had never left.

Results 218 section 6.4 records it, and `deploy/perception.service:64-66`
already recorded the same mechanism for a different file in the same directory
(the SEV pause file), eleven lines from the top of the unit being restarted.
A note was not enough twice. This is the command instead.

`RetryingLogLedger` (task 219 step 4(a), the same commit) makes perception
RECOVER from the race on its own within one retry cadence. This tool makes the
race not happen: the two are the belt and the braces, and neither replaces the
other -- the sink's retry cannot help a perception that needs the socket at
start for a read leg (`StoreIdleProbe`, the gist's speech probe, the anonymous
ledger's load), because every one of those is built once at process start.

--------------------------------------------------------------------------
WHAT "THE SOCKET ANSWERS" MEANS HERE, AND WHY IT IS NOT A FILE TEST
--------------------------------------------------------------------------

`os.path.exists` on the socket path is NOT the bar, and `systemctl is-active`
is not either: the unit is active from the moment the process is forked, and
the socket file can exist with nobody listening on it (a stale path the brain
has not yet unlinked). What perception needs is a store server that TAKES A
CALL, so this tool

  1. connects a `AF_UNIX`/`SOCK_STREAM` socket to the path, and
  2. sends ONE request -- `get` of a key that does not exist -- and reads one
     reply line back.

A well-formed reply with the matching id is ANSWERED, whether `ok` is true or
false: either way a store server is alive on the other end and speaking the
wire format, which is the fact being waited on. `ok` and any error type ARE
PRINTED, so a reply that came back refused is visible rather than swallowed.

The probe is a READ and writes nothing: `brain/src/brain/store/acl.py:120`
returns immediately for every read method, so no ACL rule is involved and no
row, counter or state key is touched. The key probed does not exist, so the
reply's `result` is `null` and NOTHING FROM THE STORE IS EVER PRINTED by this
tool -- which also means it cannot print scene text, a transcript or a name.

--------------------------------------------------------------------------
THE CEILING, MINED FROM A KNOWN-GOOD SEQUENCE
--------------------------------------------------------------------------

gx10-1, 2026-10-17, the publish that landed task 219 step 0:

    22:14:34Z     brain restarted
    22:14:47.682Z the store socket answered      -> 13.5 s
    22:14:54Z     perception restarted

So A CEILING OF A FEW SECONDS IS TOO TIGHT -- it would have failed this
box's own good restart -- and one of several minutes is right. The default is
180 s, about thirteen times the one measurement there is, which leaves room
for a cold page cache, a migration at boot and a loaded GPU without ever
turning into an unbounded wait. A ceiling that is reached is a NON-ZERO EXIT
and perception is NOT restarted: a brain that cannot serve its socket in three
minutes is a thing to look at, not a thing to race a second unit against.

--------------------------------------------------------------------------
NO SUDO, BY CONSTRUCTION
--------------------------------------------------------------------------

Both units are `--user` units and need no privilege. There is no flag to
change the command: the argv is built here as
`["systemctl", "--user", "restart", <unit>]`, the unit names are matched
against `^[A-Za-z0-9@._-]+\\.service$` and anything else exits 3, and no shell
is involved (`subprocess.run` with a list, `shell=False`). There is nowhere for
`sudo`, a pipe or a second command to enter.

EXIT CODES
    0   brain restarted, the socket answered, perception restarted
        (with --wait-only: the socket answered)
    2   usage (argparse's own)
    3   refused: a unit name that is not a plain `<name>.service`
    4   the brain's restart command exited non-zero -- perception NOT restarted
    5   the socket never answered within the ceiling -- perception NOT restarted
    6   perception's restart command exited non-zero

Every line goes to stdout, in order, with a UTC stamp, so the caller's log is
the record of which step reached where.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import socket
import subprocess
import time
from collections.abc import Callable
from typing import Any

#: The two units, in the only order that is safe.
BRAIN_UNIT = "brain.service"
PERCEPTION_UNIT = "perception.service"

#: Minutes, not seconds: the one measured sequence took 13.5 s (see above).
DEFAULT_CEILING_S = 180.0

#: How often the socket is asked. Small enough that the answer is noticed
#: promptly, large enough that a cold brain is not hammered with connects.
DEFAULT_POLL_S = 0.5

#: Each probe's own bound. A unix connect on the same box is immediate; this
#: only bounds a listener that accepts and never replies.
PROBE_TIMEOUT_S = 2.0

#: `state` is read by every component and the key is one no writer uses, so the
#: probe is a `get` that returns null. Nothing from the store is printed.
PROBE_TABLE = "state"
PROBE_KEY = "tools.restart_ordered.probe"

#: A plain user unit name and nothing else -- see "NO SUDO, BY CONSTRUCTION".
UNIT_RE = re.compile(r"^[A-Za-z0-9@._-]+\.service$")

EXIT_OK = 0
EXIT_REFUSED_UNIT = 3
EXIT_BRAIN_RESTART_FAILED = 4
EXIT_SOCKET_NEVER_ANSWERED = 5
EXIT_PERCEPTION_RESTART_FAILED = 6


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def say(line: str) -> None:
    print(f"{utcnow()}  {line}", flush=True)


def default_socket_path() -> str:
    """Where the store socket is, read the way the units read it.

    `PERCEPTION_STORE_SOCKET` first, because that is the path the unit that
    will be restarted second actually uses (`deploy/perception.service:57`),
    then `BRAIN_STORE_SOCKET`, then the runtime directory the brain's
    `RuntimeDirectory=hexapod` creates, then the code default
    `docs/contracts/store.md` names.
    """
    for env in ("PERCEPTION_STORE_SOCKET", "BRAIN_STORE_SOCKET"):
        value = os.environ.get(env)
        if value:
            return value
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return os.path.join(runtime, "hexapod", "store.sock")
    return "/run/hexapod/store.sock"


def probe_once(path: str, *, timeout: float = PROBE_TIMEOUT_S) -> tuple[bool, str]:
    """One connect plus one request/reply. `(answered, what happened)`.

    Answered means a reply line parsed as JSON came back carrying this
    request's id. `ok` false is still answered -- a store server that refuses
    a call is a store server -- and the reason is in the returned text so the
    caller prints it instead of hiding it.
    """
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        try:
            s.connect(path)
        except OSError as exc:
            return False, f"connect: {type(exc).__name__}: {exc}"
        request = {"id": 1, "method": "get",
                   "args": {"table": PROBE_TABLE, "key": PROBE_KEY}}
        try:
            with s.makefile("rwb") as f:
                f.write(json.dumps(request).encode("utf-8") + b"\n")
                f.flush()
                line = f.readline()
        except OSError as exc:
            return False, f"call: {type(exc).__name__}: {exc}"
        if not line:
            return False, "call: the socket closed without a reply"
        try:
            reply = json.loads(line)
        except ValueError as exc:
            return False, f"reply: not JSON: {exc}"
        if reply.get("id") != 1:
            return False, f"reply: id {reply.get('id')!r}, expected 1"
        if reply.get("ok"):
            return True, f"answered ok, {PROBE_TABLE}.{PROBE_KEY} is absent as expected"
        err = reply.get("error") or {}
        # A refusal is still an answer: the server is up and speaking. The type
        # and message are the store's own and carry no row content.
        return True, (f"answered, not ok: {err.get('type')}: {err.get('message')}")
    finally:
        try:
            s.close()
        except OSError:
            pass


def wait_for_socket(
    path: str,
    *,
    ceiling_s: float = DEFAULT_CEILING_S,
    poll_s: float = DEFAULT_POLL_S,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    probe: Callable[[str], tuple[bool, str]] = probe_once,
    out: Callable[[str], None] = say,
) -> tuple[bool, float, int, str]:
    """Poll until the socket answers or the ceiling is reached.

    Returns `(answered, seconds waited, probes spent, the last probe's text)`.
    The FIRST probe is spent immediately, before any sleep, so a socket that is
    already answering costs no delay at all; the deadline is taken once at the
    start, so a slow probe cannot push the ceiling out.
    """
    started = clock()
    deadline = started + float(ceiling_s)
    probes = 0
    last = "no probe ran"
    while True:
        probes += 1
        answered, last = probe(path)
        waited = clock() - started
        if answered:
            out(f"the store socket at {path} ANSWERED after {waited:.3f}s "
                f"({probes} probe(s)): {last}")
            return True, waited, probes, last
        now = clock()
        if now >= deadline:
            out(f"the store socket at {path} did NOT answer within {ceiling_s:g}s "
                f"({probes} probe(s)); last: {last}")
            return False, now - started, probes, last
        # Never overshoot the ceiling with the sleep itself.
        sleep(max(0.0, min(poll_s, deadline - now)))


def restart_argv(unit: str) -> list[str]:
    """The only command this tool runs. No shell, no sudo, no override."""
    return ["systemctl", "--user", "restart", unit]


def _restart(unit: str, *, dry_run: bool,
             run: Callable[..., Any] = subprocess.run) -> int:
    argv = restart_argv(unit)
    if dry_run:
        say(f"DRY RUN, not run: {' '.join(argv)}")
        return 0
    say(f"running: {' '.join(argv)}")
    proc = run(argv, check=False)
    rc = int(getattr(proc, "returncode", 1) or 0)
    say(f"{unit} restart exited {rc}")
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="tools/restart_ordered.py",
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="exit: 0 ok, 3 refused unit name, 4 brain restart failed, "
               "5 the socket never answered (perception NOT restarted), "
               "6 perception restart failed",
    )
    ap.add_argument("--socket", default=None,
                    help="the store socket path (default: PERCEPTION_STORE_SOCKET, "
                         "BRAIN_STORE_SOCKET, $XDG_RUNTIME_DIR/hexapod/store.sock)")
    ap.add_argument("--ceiling-s", type=float, default=DEFAULT_CEILING_S,
                    help=f"how long to wait for the socket (default {DEFAULT_CEILING_S:g}; "
                         "the one measured sequence took 13.5 s)")
    ap.add_argument("--poll-s", type=float, default=DEFAULT_POLL_S,
                    help=f"seconds between probes (default {DEFAULT_POLL_S:g})")
    ap.add_argument("--brain-unit", default=BRAIN_UNIT)
    ap.add_argument("--perception-unit", default=PERCEPTION_UNIT)
    ap.add_argument("--dry-run", action="store_true",
                    help="print both restart commands and run neither; the socket "
                         "is still probed, so the ordering is exercised for real")
    ap.add_argument("--wait-only", action="store_true",
                    help="restart nothing; probe the socket and exit 0 on an answer, "
                         "5 on the ceiling")
    args = ap.parse_args(argv)

    for unit in (args.brain_unit, args.perception_unit):
        if not UNIT_RE.match(unit):
            say(f"REFUSED: {unit!r} is not a plain <name>.service; nothing was run")
            return EXIT_REFUSED_UNIT

    path = args.socket or default_socket_path()
    say(f"ordered restart: {args.brain_unit} -> the store socket at {path} -> "
        f"{args.perception_unit} (ceiling {args.ceiling_s:g}s, poll {args.poll_s:g}s"
        f"{', DRY RUN' if args.dry_run else ''})")

    if args.wait_only:
        answered, _waited, _probes, _last = wait_for_socket(
            path, ceiling_s=args.ceiling_s, poll_s=args.poll_s)
        return EXIT_OK if answered else EXIT_SOCKET_NEVER_ANSWERED

    rc = _restart(args.brain_unit, dry_run=args.dry_run)
    if rc != 0:
        say(f"STOP: {args.brain_unit} did not restart cleanly; "
            f"{args.perception_unit} was NOT restarted")
        return EXIT_BRAIN_RESTART_FAILED

    answered, waited, _probes, last = wait_for_socket(
        path, ceiling_s=args.ceiling_s, poll_s=args.poll_s)
    if not answered:
        say(f"STOP: the store socket never answered; {args.perception_unit} was NOT "
            f"restarted. A perception started now would hold a log-only sink "
            f"(it would retry, but every read leg is built at start). Last: {last}")
        return EXIT_SOCKET_NEVER_ANSWERED

    rc = _restart(args.perception_unit, dry_run=args.dry_run)
    if rc != 0:
        say(f"{args.perception_unit} did not restart cleanly")
        return EXIT_PERCEPTION_RESTART_FAILED
    say(f"done: both units restarted in order, the socket answered after {waited:.3f}s")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
