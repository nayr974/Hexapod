#!/usr/bin/env python3
"""Stop perception, restart the brain, WAIT FOR THE STORE SOCKET, then start perception.

    tools/restart_ordered.py                 # the whole ordered restart
    tools/restart_ordered.py --dry-run       # print the three commands, run none
    tools/restart_ordered.py --wait-only     # restart nothing; just read the socket

BRIEF 390: PERCEPTION IS STOPPED FIRST, AND STARTED (NOT RESTARTED) LAST. Until
390 this tool restarted the brain and then RESTARTED perception, so perception
ran across the brain's restart and was replaced about a second after the new
brain came up. The new brain's gaze relay therefore read the outgoing
perception's last document on its first poll -- about a second old, against a
400 ms horizon -- and every boot wrote `gaze feed: stale` and `gaze relay:
stale` at WARNING (2026-11-07 10:35:33Z, 11:37:51Z, 12:40:25Z: 958, 1085 and
984 ms), and with a person in frame `the document seq went backwards` as the
replaced producer's seq restarted under it. Stopped first, perception is never
replaced under a running relay: the new brain sees only the old document (too
old to read) and then the new producer's first one. The socket rule below is
unchanged -- perception still starts only after the store takes a call.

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
`["systemctl", "--user", <stop|restart|start>, <unit>]`, the unit names are matched
against `^[A-Za-z0-9@._-]+\\.service$` and anything else exits 3, and no shell
is involved (`subprocess.run` with a list, `shell=False`). There is nowhere for
`sudo`, a pipe or a second command to enter.

EXIT CODES
    0   perception stopped, brain restarted, the socket answered, perception
        started (with --wait-only: the socket answered)
    2   usage (argparse's own)
    3   refused: a unit name that is not a plain `<name>.service`
    4   the brain's restart command exited non-zero -- perception NOT started
    5   the socket never answered within the ceiling -- perception NOT started
    6   perception's start command exited non-zero
    7   perception's stop command exited non-zero -- the brain NOT restarted
    8   (BRIEF 662c) every unit step succeeded, but a `--switch` read OFF in
        the running brain, or could not be read: the landing is not live
    9   (BRIEF 745) every unit step succeeded, but the started perception's
        `state.perception.stages` row did not read `full` by
        `--stages-ceiling-s` (90 s): it came up without its stages, and the
        line carries the failed build's last traceback line

A perception left stopped by exit 4 or 5 is said so on the last line, with the
command that starts it once the brain answers.

Every line goes to stdout, in order, with a UTC stamp, so the caller's log is
the record of which step reached where.

--------------------------------------------------------------------------
--switch NAME: THE DECISION-220 CHECK IS A TEST OF THE LANDING (brief 662c)
--------------------------------------------------------------------------

Decision 220: nothing lands switched off. A landing whose feature sits behind
a default-on switch is published by this restart, and on 2026-11-28 662's
clip-0 head trim was "on by default" in the code and OFF in the running brain,
because gx10-1's `brain.env` still carried the September `=0`. So a restart
that publishes such a landing names the switch:

    tools/restart_ordered.py --switch BRAIN_CLAUSE_TRIM_HEAD

and once the socket answers, the step line reads that switch FROM THE RUNNING
CHILD and prints it: `systemctl --user show -p MainPID --value brain.service`
gives the `uv run brain` wrapper, the brain is its child (incidents.md: "an
environ read is of the child"), and `/proc/<child>/environ` is scanned for
that ONE name. No other entry is decoded, kept or printed, and the value is
printed only when it is one of the switch words (0/1/on/off/true/false/
yes/no); anything else prints as `set, value not printed`. Unset is `on`
(the default the landing shipped). OFF, or a child that cannot be read, is
exit 8 -- after perception has been started, because the robot is up either
way and what failed is the landing, not the restart.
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
EXIT_PERCEPTION_STOP_FAILED = 7
EXIT_SWITCH_NOT_ON = 8
#: BRIEF 745 (2): every unit step succeeded, but the perception that came up
#: holds no stage set (ingest only) by the stages ceiling, or wrote no row.
EXIT_STAGES_MISSING = 9

#: BRIEF 745 (2): perception's own row of its stage set, and how long a fresh
#: perception has to write it in `full` mode. A build takes seconds; a failed
#: one is tried again every 30 s (`perception.tick.STAGES_RETRY_S`), so this
#: covers three attempts. A bound for a certain restore, not for uptime.
STAGES_STATE_KEY = "perception.stages"
DEFAULT_STAGES_CEILING_S = 90.0

#: A switch name: an env name and nothing else (it is matched, never parsed).
SWITCH_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
#: The only values ever printed. Anything else is "set, value not printed".
SWITCH_OFF = ("0", "false", "no", "off")
SWITCH_ON = ("1", "true", "yes", "on")

#: The three verbs this tool runs, and nothing else.
VERBS = ("stop", "restart", "start")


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


def read_stages_row(path: str, *, timeout: float = PROBE_TIMEOUT_S) -> dict[str, Any] | None:
    """`state.perception.stages`'s body over the store socket, or None.

    The row `/health.perception.mode` reads, taken from the same store; one
    `get`, the reply's id checked. Only the row's own fields are printed."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(path)
        request = {"id": 1, "method": "get",
                   "args": {"table": "state", "key": STAGES_STATE_KEY}}
        with s.makefile("rwb") as f:
            f.write(json.dumps(request).encode("utf-8") + b"\n")
            f.flush()
            line = f.readline()
        reply = json.loads(line) if line else {}
    except (OSError, ValueError):
        return None
    finally:
        try:
            s.close()
        except OSError:
            pass
    if not isinstance(reply, dict) or reply.get("id") != 1 or not reply.get("ok"):
        return None
    result = reply.get("result")
    body = result.get("json") if isinstance(result, dict) else None
    return body if isinstance(body, dict) else None


def wait_for_stages(
    path: str,
    since: str,
    *,
    ceiling_s: float = DEFAULT_STAGES_CEILING_S,
    poll_s: float = DEFAULT_POLL_S,
    read: Callable[[str], dict[str, Any] | None] = read_stages_row,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[bool, str]:
    """BRIEF 745 (2): wait for the NEW perception's stage row to read `full`.

    `since` is the UTC instant the start command was issued: a row whose
    `started_at` is earlier is the previous process's and is never read as
    this one's. Returns `(full, the step line)`; not full by the ceiling is the
    row's mode with the failed build's last traceback line."""
    deadline = clock() + float(ceiling_s)
    last: dict[str, Any] | None = None
    while True:
        row = read(path)
        if isinstance(row, dict) and str(row.get("started_at") or "") >= since:
            last = row
            if row.get("mode") == "full":
                names = ", ".join(str(n) for n in row.get("stages") or [])
                return True, (f"perception mode: full (attempt "
                              f"{row.get('attempts')}, pid {row.get('pid')}): {names}")
        if clock() >= deadline:
            break
        sleep(max(0.0, min(poll_s, deadline - clock())))
    if last is None:
        return False, (f"STOP: no stages row from the new perception within "
                       f"{ceiling_s:g}s (state.{STAGES_STATE_KEY} not written since "
                       f"{since}); perception came up WITHOUT its stages as far as "
                       f"can be read")
    return False, (f"STOP: perception came up WITHOUT its stages (mode "
                   f"{last.get('mode')}, {last.get('attempts')} attempt(s), pid "
                   f"{last.get('pid')}): {last.get('error')}")


def unit_argv(verb: str, unit: str) -> list[str]:
    """The only commands this tool runs. No shell, no sudo, no override."""
    if verb not in VERBS:
        raise ValueError(f"{verb!r} is not one of {VERBS}")
    return ["systemctl", "--user", verb, unit]


def restart_argv(unit: str) -> list[str]:
    """The brain's command (kept under its old name)."""
    return unit_argv("restart", unit)


def _unit(verb: str, unit: str, *, dry_run: bool,
          run: Callable[..., Any] = subprocess.run) -> int:
    argv = unit_argv(verb, unit)
    if dry_run:
        say(f"DRY RUN, not run: {' '.join(argv)}")
        return 0
    say(f"running: {' '.join(argv)}")
    proc = run(argv, check=False)
    rc = int(getattr(proc, "returncode", 1) or 0)
    say(f"{unit} {verb} exited {rc}")
    return rc


def _restart(unit: str, *, dry_run: bool,
             run: Callable[..., Any] = subprocess.run) -> int:
    return _unit("restart", unit, dry_run=dry_run, run=run)


def main_pid(unit: str, *, run: Callable[..., Any] = subprocess.run) -> int | None:
    """The unit's MainPID, or None. `systemctl --user show`, no shell."""
    proc = run(["systemctl", "--user", "show", "-p", "MainPID", "--value", unit],
               check=False, capture_output=True, text=True)
    try:
        pid = int(str(getattr(proc, "stdout", "") or "").strip())
    except ValueError:
        return None
    return pid if pid > 0 else None


def child_pids(pid: int, *, proc_root: str = "/proc") -> list[int]:
    """The direct children of `pid`, read from /proc (no listing by pattern)."""
    kids: set[int] = set()
    task_dir = os.path.join(proc_root, str(pid), "task")
    try:
        tasks = os.listdir(task_dir)
    except OSError:
        return []
    for tid in tasks:
        try:
            with open(os.path.join(task_dir, tid, "children")) as f:
                kids.update(int(x) for x in f.read().split())
        except (OSError, ValueError):
            continue
    return sorted(kids)


def read_switch(pid: int, name: str, *, proc_root: str = "/proc") -> str | None:
    """ONE name's state in `pid`'s environ: 'on', 'off', 'unset' or 'set'.

    Returns None when the environ cannot be read. Only the entry whose key is
    exactly `name` is decoded; every other entry is compared as bytes and
    dropped. The value itself is returned only as one of the four states.
    """
    if not SWITCH_RE.match(name):
        raise ValueError(f"{name!r} is not an env name")
    try:
        with open(os.path.join(proc_root, str(pid), "environ"), "rb") as f:
            blob = f.read()
    except OSError:
        return None
    key = name.encode("ascii") + b"="
    for entry in blob.split(b"\0"):
        if entry.startswith(key):
            value = entry[len(key):].decode("utf-8", "replace").strip().lower()
            if value in SWITCH_OFF:
                return f"off ({value})"
            if value in SWITCH_ON:
                return f"on ({value})"
            return "set, value not printed"
    return "on (unset: the landing's default)"


def report_switches(unit: str, names: list[str], *,
                    run: Callable[..., Any] = subprocess.run,
                    proc_root: str = "/proc") -> bool:
    """The step line for each `--switch`, read from the RUNNING CHILD.

    True only when every named switch reads on.
    """
    if not names:
        return True
    wrapper = main_pid(unit, run=run)
    if wrapper is None:
        say(f"SWITCH CHECK FAILED: {unit} has no MainPID; "
            f"{', '.join(names)} UNREAD")
        return False
    kids = child_pids(wrapper, proc_root=proc_root)
    if len(kids) != 1:
        say(f"SWITCH CHECK FAILED: {unit} MainPID {wrapper} has {len(kids)} "
            f"children, expected the one brain; {', '.join(names)} UNREAD "
            f"(the wrapper's environ is never read in its place)")
        return False
    child = kids[0]
    ok = True
    for name in names:
        state = read_switch(child, name, proc_root=proc_root)
        if state is None:
            say(f"switch {name}: UNREAD, /proc/{child}/environ could not be "
                f"read ({unit} MainPID {wrapper}, child {child})")
            ok = False
            continue
        live = state.startswith("on ")
        ok = ok and live
        say(f"switch {name} in the running brain (child pid {child} of "
            f"{unit} MainPID {wrapper}): {state}"
            f"{'' if live else ' -- NOT LIVE: decision 220, nothing lands switched off'}")
    return ok


def main(argv: list[str] | None = None, *,
         run: Callable[..., Any] = subprocess.run,
         wait: Callable[..., tuple[bool, float, int, str]] | None = None,
         proc_root: str = "/proc",
         stages: Callable[..., tuple[bool, str]] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="tools/restart_ordered.py",
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="exit: 0 ok, 3 refused unit name, 4 brain restart failed, "
               "5 the socket never answered (perception NOT started), "
               "6 perception start failed, 7 perception stop failed, "
               "8 a --switch is not on in the running brain, "
               "9 perception came up without its stages",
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
                    help="print the three commands and run none; the socket "
                         "is still probed, so the ordering is exercised for real")
    ap.add_argument("--wait-only", action="store_true",
                    help="restart nothing; probe the socket and exit 0 on an answer, "
                         "5 on the ceiling")
    ap.add_argument("--switch", action="append", default=[], metavar="NAME",
                    help="a default-on switch the landing being published "
                         "ships; read from the RUNNING brain child's environ "
                         "(that one name only) once the socket answers, and "
                         "printed on/off. Repeatable. Exit 8 if not on")
    ap.add_argument("--stages-ceiling-s", type=float, default=DEFAULT_STAGES_CEILING_S,
                    help="how long the started perception has to write its "
                         "stage row in full mode (default "
                         f"{DEFAULT_STAGES_CEILING_S:g}); exit 9 if it does not")
    args = ap.parse_args(argv)
    for name in args.switch:
        if not SWITCH_RE.match(name):
            say(f"REFUSED: {name!r} is not an env name; nothing was run")
            return EXIT_REFUSED_UNIT

    for unit in (args.brain_unit, args.perception_unit):
        if not UNIT_RE.match(unit):
            say(f"REFUSED: {unit!r} is not a plain <name>.service; nothing was run")
            return EXIT_REFUSED_UNIT

    path = args.socket or default_socket_path()
    wait = wait or wait_for_socket
    say(f"ordered restart: {args.perception_unit} stopped -> {args.brain_unit} "
        f"restarted -> the store socket at {path} -> {args.perception_unit} started "
        f"(ceiling {args.ceiling_s:g}s, poll {args.poll_s:g}s"
        f"{', DRY RUN' if args.dry_run else ''})")

    if args.wait_only:
        answered, _waited, _probes, _last = wait(
            path, ceiling_s=args.ceiling_s, poll_s=args.poll_s)
        if not answered:
            return EXIT_SOCKET_NEVER_ANSWERED
        live = report_switches(args.brain_unit, args.switch, run=run,
                               proc_root=proc_root)
        return EXIT_OK if live else EXIT_SWITCH_NOT_ON

    left = (f"{args.perception_unit} is STOPPED; once the brain answers, start it: "
            f"tools/restart_ordered.py --wait-only && systemctl --user start "
            f"{args.perception_unit}")

    rc = _unit("stop", args.perception_unit, dry_run=args.dry_run, run=run)
    if rc != 0:
        say(f"STOP: {args.perception_unit} did not stop cleanly; "
            f"{args.brain_unit} was NOT restarted")
        return EXIT_PERCEPTION_STOP_FAILED

    rc = _unit("restart", args.brain_unit, dry_run=args.dry_run, run=run)
    if rc != 0:
        say(f"STOP: {args.brain_unit} did not restart cleanly. {left}")
        return EXIT_BRAIN_RESTART_FAILED

    answered, waited, _probes, last = wait(
        path, ceiling_s=args.ceiling_s, poll_s=args.poll_s)
    if not answered:
        say(f"STOP: the store socket never answered. A perception started now "
            f"would hold a log-only sink (it would retry, but every read leg is "
            f"built at start). Last: {last}. {left}")
        return EXIT_SOCKET_NEVER_ANSWERED

    live = report_switches(args.brain_unit, args.switch, run=run,
                           proc_root=proc_root)

    started_at = utcnow()
    rc = _unit("start", args.perception_unit, dry_run=args.dry_run, run=run)
    if rc != 0:
        say(f"{args.perception_unit} did not start cleanly")
        return EXIT_PERCEPTION_RESTART_FAILED
    say(f"done: perception stopped, the brain restarted, the socket answered "
        f"after {waited:.3f}s, perception started")
    #: BRIEF 745 (2): THE STEP LINE READS PERCEPTION'S MODE. A perception up
    #: with no stage set is not a restart that worked.
    if args.dry_run:
        say("DRY RUN: perception's stage row not read")
    else:
        full, line = (stages or wait_for_stages)(
            path, started_at, ceiling_s=args.stages_ceiling_s, poll_s=args.poll_s)
        say(line)
        if not full:
            return EXIT_STAGES_MISSING
    if not live:
        say("STOP: the landing is NOT live -- a --switch above is off or unread")
        return EXIT_SWITCH_NOT_ON
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
