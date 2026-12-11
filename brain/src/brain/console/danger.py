"""The console's danger ops: the memory wipe and the robot app restart.

TASK 116, on Ryan's word of 2026-09-29 (RYAN-DECISIONS entry 23): wipe erases
"Conversation + Mind + Faces + Names, but not any settings or config", and
redeploy is "Restart the robot app". The session reset, the third danger op,
is `POST /api/session/reset` and needs nothing here.

THE WIPE IS DONE BY A PROCESS THAT IS NOT THE BRAIN, AND THAT IS THE DESIGN

Two processes hold the memory being erased IN MEMORY and write it back:

- perception's anonymous-person ledger re-saves every person on its 60 s pass
  (`perception/persons_store.py:LedgerStore.save`);
- the brain's mind faculties re-write their `state` rows, and its session
  holds the conversation it is in.

A wipe run from inside the live brain would be partly undone within a
minute, silently. So the console route only PLANS and CONFIRMS. The erase is
`python -m brain.console.danger wipe ...`, launched as a transient
`systemd-run --user` SERVICE (its own cgroup: CLAUDE.md's reaper rule), which
does four things in order:

1. stops perception and the brain;
2. writes a full backup of the database with SQLite's backup API;
3. deletes the scoped rows and the crop files;
4. starts both units again, whatever happened in step 3.

Its verdict is read from ITS LOG (`^WIPE_OK` / `^WIPE_FAILED`), never from
`systemctl show` after `--collect` has removed the unit (CLAUDE.md).

THE LIVE COUNT IS ASSERTED EQUAL TO THE DRY RUN BEFORE THE FIRST DELETE.
CLAUDE.md, task 112's sweep: "a live removal count that differs from its dry
run is asserted equal BEFORE the first rm, a stop and not a figure to explain
afterwards". The confirmation Ryan types carries the dry run's total. The
process recomputes the plan with both writers stopped, and refuses on any
difference.

WHAT IS ERASED IS A LIST; EVERYTHING ELSE IS KEPT. The `state` table has more
keys than any document lists, so it is an ERASE list of prefixes. An unknown
key therefore errs toward being kept, never toward erasing a setting. What is
kept is counted by prefix and never listed by key: a `curiosity.<slug>` key is
slugified from his words (CLAUDE.md).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import logging
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from typing import Any

log = logging.getLogger("brain.console.danger")

# --------------------------------------------------------------------- scope

#: Whole tables: the conversation (`turns`, and `turns_fts` follows by its
#: delete trigger), its runs and tool calls, recall's `embeddings`, and the
#: faces and voices (`face_prototypes`, `speaker_bindings`).
#: BRIEF 942 (b2): and `turn_vectors_standing`, the standing turns' copy of
#: `embeddings` (migration 0035), which goes with it.
WIPE_TABLES: tuple[str, ...] = (
    "turns", "runs", "tool_calls", "embeddings", "turn_vectors_standing", "face_prototypes",
    "speaker_bindings",
)

#: `entities` rows of this kind: every person, named or not. Objects and
#: places are the room, which is neither a face nor a name, and are kept.
WIPE_ENTITY_KIND = "person"

#: `state` keys erased by prefix. Everything else in `state` is kept.
#:
#: TASK 124: `fact.` added. The memory tool keeps what the robot learned about a
#: person as `fact.<who>.<kind>.<slug>` (`tools/memory.py:fact_key`), which is
#: Mind and Names by Ryan's ruling, and the first list kept it. Checked against
#: every writer of `state` in brain, mind and perception (results 124): the
#: other families are the room, the body, settings and bookkeeping.
WIPE_STATE_PREFIXES: tuple[str, ...] = (
    "mind.", "curiosity.", "fact.", "enrolment.", "history.", "briefing.",
    "perception.persons", "room_now",
)

#: Erased whole, and NOT in the confirmation total. RYAN-DECISIONS 25, Ryan,
#: 2026-09-30: "yes, erase the whole ledger. This feature is designed for
#: essentially a one-time go-live reset". The ledger is part of the robot's
#: memory, not only its log: the memory tool's marked moments live there and
#: the mind's episodic, people and rhythm faculties read them back. It is out of
#: the total because perception writes ledger rows every second, so a phrase
#: that counted them would never match; it is erased whole, whatever its count,
#: and the backup written first is the record of everything before the wipe.
#: Recall's index of it (`ledger_recall_fts`) follows by its delete trigger
#: (`ledger_fts`, the index over every row, is dropped by migration 0030).
WIPE_WHOLE: tuple[str, ...] = ("ledger",)

#: Tables never touched, named so the dry run can say so.
KEPT_TABLES: tuple[str, ...] = ("knobs", "jobs", "schema_migrations")

#: The two units that hold the erased memory in their processes.
PERCEPTION_UNIT = "perception.service"
BRAIN_UNIT = "brain.service"

WIPE_OK = "WIPE_OK"
WIPE_FAILED = "WIPE_FAILED"


def default_backup_dir() -> pathlib.Path:
    raw = os.environ.get("CONSOLE_WIPE_BACKUP_DIR") or "~/.local/state/hexapod/wipe-backups"
    return pathlib.Path(raw).expanduser()


def _state_erased(key: str) -> bool:
    return any(key == p.rstrip(".") or key.startswith(p) for p in WIPE_STATE_PREFIXES)


def _prefix(key: str) -> str:
    return key.split(".", 1)[0]


def plan(conn: sqlite3.Connection, mint_dir: pathlib.Path | None) -> dict[str, Any]:
    """What a wipe would erase and keep, as counts. Reads only."""
    erase: dict[str, int] = {}
    for table in WIPE_TABLES:
        erase[table] = int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
    erase["entities.person"] = int(conn.execute(
        "SELECT COUNT(*) FROM entities WHERE kind = ?", (WIPE_ENTITY_KIND,)).fetchone()[0])
    erased_state = 0
    kept_state: dict[str, int] = {}
    for (key,) in conn.execute("SELECT key FROM state"):
        if _state_erased(str(key)):
            erased_state += 1
        else:
            kept_state[_prefix(str(key))] = kept_state.get(_prefix(str(key)), 0) + 1
    erase["state"] = erased_state
    crops = 0
    if mint_dir is not None and mint_dir.is_dir():
        crops = sum(1 for p in mint_dir.iterdir() if p.is_dir())
    erase["mint_crop_dirs"] = crops
    kept = {t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])
            for t in KEPT_TABLES}
    kept["entities.other"] = int(conn.execute(
        "SELECT COUNT(*) FROM entities WHERE kind IS NOT ? OR kind IS NULL",
        (WIPE_ENTITY_KIND,)).fetchone()[0])
    total = sum(erase.values())
    whole = {t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])
             for t in WIPE_WHOLE}
    return {
        "erase": erase,
        "total": total,
        #: Erased whole, counted here for the page and outside `total` (above).
        "erase_whole": whole,
        "kept": kept,
        "kept_state_by_prefix": dict(sorted(kept_state.items())),
        "state_prefixes_erased": list(WIPE_STATE_PREFIXES),
        "confirm_phrase": f"wipe {total}",
    }


def backup(conn: sqlite3.Connection, backup_dir: pathlib.Path) -> dict[str, Any]:
    """A full copy through SQLite's backup API, fsynced, before any delete."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir / f"hexapod-before-wipe-{stamp}.db"
    target = sqlite3.connect(dest)
    try:
        conn.backup(target)
    finally:
        target.close()
    with open(dest, "rb") as handle:
        digest = hashlib.sha256()
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
        os.fsync(handle.fileno())
    return {"path": str(dest), "bytes": dest.stat().st_size, "sha256": digest.hexdigest()}


class WipeRefused(Exception):
    """The live plan does not match the one Ryan confirmed; nothing was erased."""


def execute(conn: sqlite3.Connection, *, expected_total: int,
            mint_dir: pathlib.Path | None, backup_dir: pathlib.Path) -> dict[str, Any]:
    """Recount, assert equal, back up, erase. Raises `WipeRefused` before any write."""
    live = plan(conn, mint_dir)
    if live["total"] != int(expected_total):
        raise WipeRefused(
            f"the live count is {live['total']}, the confirmed dry run was "
            f"{expected_total}; nothing was erased")
    saved = backup(conn, backup_dir)
    conn.execute("BEGIN IMMEDIATE")
    try:
        for table in WIPE_TABLES + WIPE_WHOLE:
            conn.execute(f'DELETE FROM "{table}"')
        conn.execute("DELETE FROM entities WHERE kind = ?", (WIPE_ENTITY_KIND,))
        keys = [str(k) for (k,) in conn.execute("SELECT key FROM state")]
        for key in keys:
            if _state_erased(key):
                conn.execute("DELETE FROM state WHERE key = ?", (key,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    # A go-live reset: the erased rows' text must not stay in SQLite's freed
    # pages. Both writers are stopped (the detached process's first step), so the
    # rewrite takes nothing from anyone; the backup above already holds it all.
    conn.execute("VACUUM")
    removed = 0
    if mint_dir is not None and mint_dir.is_dir():
        for child in mint_dir.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
                removed += 1
    after = plan(conn, mint_dir)
    return {"erased": live["erase"], "backup": saved, "crop_dirs_removed": removed,
            "left_after": {**after["erase"], **after["erase_whole"]}}


def launch_argv(*, db: pathlib.Path, mint_dir: pathlib.Path | None,
                backup_dir: pathlib.Path, expected_total: int, log_path: pathlib.Path,
                unit: str, python: str = sys.executable) -> list[str]:
    """The `systemd-run` line that runs the wipe outside the brain's cgroup."""
    argv = ["systemd-run", "--user", f"--unit={unit}", "--collect",
            python, "-m", "brain.console.danger", "wipe",
            "--db", str(db), "--backup-dir", str(backup_dir),
            "--expect", str(int(expected_total)), "--log", str(log_path)]
    if mint_dir is not None:
        argv += ["--mint-dir", str(mint_dir)]
    return argv


def _systemctl(args: list[str]) -> int:
    return subprocess.run(["systemctl", "--user", *args], check=False).returncode


def run_wipe(*, db: pathlib.Path, mint_dir: pathlib.Path | None, backup_dir: pathlib.Path,
             expected_total: int, log_line: Callable[[str], None],
             systemctl: Callable[[list[str]], int] = _systemctl,
             open_store: Callable[[pathlib.Path], Any] | None = None) -> bool:
    """The detached process's body: stop, erase, and ALWAYS start again."""
    if open_store is None:
        from ..store import Store
        open_store = Store.open
    ok = False
    try:
        for unit in (PERCEPTION_UNIT, BRAIN_UNIT):
            rc = systemctl(["stop", unit])
            log_line(f"stop {unit} rc={rc}")
            if rc != 0:
                raise WipeRefused(f"{unit} did not stop (rc {rc}); nothing was erased")
        with open_store(db) as store:
            result = execute(store._conn, expected_total=expected_total,
                             mint_dir=mint_dir, backup_dir=backup_dir)
        log_line("RESULT " + json.dumps(result, sort_keys=True))
        ok = True
    except Exception as exc:  # noqa: BLE001 -- recorded, and the units still start
        log_line(f"ERROR {type(exc).__name__}: {exc}")
    finally:
        for unit in (PERCEPTION_UNIT, BRAIN_UNIT):
            log_line(f"start {unit} rc={systemctl(['start', unit])}")
        log_line(WIPE_OK if ok else WIPE_FAILED)
    return ok


def note_launch(log_path: pathlib.Path, unit: str) -> None:
    """The ROUTE's line, written before the process is started (task 124).

    Only the detached process wrote `begin`, so a wipe that died before its
    first line left the previous run's `WIPE_OK` as the newest verdict: a
    console reading "ok" for a wipe that never ran. With this line the last
    run is the one just launched, and it reads `running` until it says more.
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(f"launch {unit} {stamp}\n")


def read_verdict(log_path: pathlib.Path) -> dict[str, Any]:
    """The last wipe's verdict, from anchored lines of its own log."""
    try:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {"state": "none", "lines": []}
    # The log is appended run after run; the verdict is the LAST run's, and a
    # run starts at the route's `launch` line or the process's `begin`.
    starts = [i for i, line in enumerate(lines)
              if line.startswith("begin ") or line.startswith("launch ")]
    if starts:
        lines = lines[starts[-1]:]
    state = "running"
    for line in lines:
        if line == WIPE_OK:
            state = "ok"
        elif line == WIPE_FAILED:
            state = "failed"
    return {"state": state, "lines": lines[-40:]}


# -------------------------------------------------------- the robot app restart

#: The daemon on the Pi. Unauthenticated, on :8000, every route under
#: `/api/apps/` (CLAUDE.md, from its own openapi.json). Perception's default for
#: the same daemon (`perception/ingest_head.py:DEFAULT_DAEMON_BASE`).
DEFAULT_DAEMON_BASE = "http://192.168.88.2:8000"
APPS = "/api/apps"
DEFAULT_APP = "body"

#: The sudo line CLAUDE.md gives as the way back when the daemon's own state
#: sticks at "stopping" (task 111, 2026-09-28): only Ryan can run it.
WEDGE_REPAIR = "ssh pollen@<the Pi> 'sudo systemctl restart reachy-mini-daemon'"

#: BRIEF 322: THE WEDGE'S FINGERPRINT, AND IT IS THE PAIR. `docs/rules/pi-daemon.md`
#: section 2 item 4, which is the record read off `reachy_mini` 1.10.0 on the
#: Pi itself: in the wedged state `stop-current-app` answers **400 "No app is
#: currently running"** (`manager.py:305-307` refuses a DONE or STOPPING app)
#: and `start-app/<any>` answers **400 "An app is already running"**
#: (`manager.py:144`, `is_app_running()` at `:99-106` counting STOPPING as
#: running). The file's own sentence is the rule: *"That pair is the
#: fingerprint; neither message alone is."*
#:
#: NEITHER ALONE, AND THE RECORD SAYS WHY FOR EACH. A 400 from the stop on its
#: own is AMBIGUOUS BY CONSTRUCTION (section 1.3): `apps.py` renders a
#: `RuntimeError` raised out of the daemon's return-to-zero block in the shape
#: of an ordinary rejection, so "there was nothing to stop" and "the app
#: stopped and the daemon then broke" arrive as the same status. And a 400
#: from the start on its own is what a healthy daemon answers to a start
#: issued while an app really is running -- the two-call form's own
#: `test_the_stop_is_confirmed_before_the_start_is_issued` turns on exactly
#: that. Only the CONTRADICTION is diagnostic.
#:
#: MATCHED ON THE BODY, LOWERCASED, AS A SUBSTRING. The daemon's `detail`
#: string is Pollen's and may gain a period or a name; the status alone is not
#: enough (above) and an equality on prose we do not own would make the
#: fingerprint fail silently on a punctuation change. Read 2026-10-30 from
#: this morning's outage -- `stop-current-app` 400 "No app is currently
#: running", `start-app/body` 400 "An app is already running" -- and
#: 2026-09-15 from results 39 F.1 through `docs/rules/pi-daemon.md`.
WEDGE_STOP_400_DETAIL = "no app is currently running"
WEDGE_START_400_DETAIL = "an app is already running"

#: `restart_app`'s `wedge` field: WHICH wedge, because the two are told apart
#: by their evidence and not by their repair. `stopping` is task 111's --
#: `current-app-status` stuck at "stopping" past the stop budget, which is the
#: shape `pi-daemon.md` section 2 item 1 records. `daemon_wedged` is brief
#: 322's: the two 400s contradict while the status says anything at all,
#: including "no current app". ONE REPAIR, TWO READINGS: both end at the
#: daemon process, and a reader asking "which of these have we seen" needs the
#: evidence named, not the lever.
WEDGE_STOPPING = "stopping"
WEDGE_TWO_400S = "daemon_wedged"


def _detail(body: Any) -> str:
    """The daemon's `detail` prose, lowercased, or the raw text it answered.

    `_call` hands back a parsed object when the answer was JSON and the first
    500 characters of text when it was not, and an `HTTPError`'s body arrives
    as text either way -- so both shapes are read here rather than at each of
    the two call sites.
    """
    if isinstance(body, dict):
        detail = body.get("detail")
        return str(detail).strip().lower() if detail is not None else ""
    return str(body or "").strip().lower()


def stop_says_no_app(status: int | None, body: Any) -> bool:
    """`stop-current-app` answered 400 "No app is currently running"."""
    return status == 400 and WEDGE_STOP_400_DETAIL in _detail(body)


def start_says_app_running(status: int | None, body: Any) -> bool:
    """`start-app/<name>` answered 400 "An app is already running"."""
    return status == 400 and WEDGE_START_400_DETAIL in _detail(body)


def wedged_by_two_400s(stop: tuple[int | None, Any],
                       start: tuple[int | None, Any]) -> bool:
    """THE CONJUNCTION, and it is the whole reading (`pi-daemon.md` 2.4).

    `stop` and `start` are each the `(status, body)` pair `_call` returns for
    that POST. True only when the two answers contradict each other: the stop
    says no app is running and the start says one already is. One of them is
    false and the daemon cannot say which, which is why no further API call
    recovers it and why the only lever left is the daemon PROCESS.
    """
    return stop_says_no_app(*stop) and start_says_app_running(*start)


def daemon_base() -> str:
    return (os.environ.get("CONSOLE_PI_DAEMON_BASE") or DEFAULT_DAEMON_BASE).rstrip("/")


def _call(base: str, path: str, method: str = "GET",
          timeout: float = 10.0) -> tuple[int | None, Any]:
    request = urllib.request.Request(base + path, method=method,
                                     data=b"" if method == "POST" else None)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            raw = response.read().decode("utf-8", "replace")
            status = response.status
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")[:500]
    except Exception as exc:  # noqa: BLE001 -- an unreachable daemon is a result
        return None, f"{type(exc).__name__}: {exc}"
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw[:500]


def _app_name(body: Any) -> str | None:
    """The running app's name, when the daemon reports one (task 124).

    The recorded shape of `current-app-status` (docs/rules/pi-daemon.md) names
    only `state`, so a body without a name is "unknown", never a match."""
    if not isinstance(body, dict):
        return None
    name = body.get("name") or (body.get("info") or {}).get("name")
    return str(name) if name else None


def _app_state(body: Any) -> str | None:
    """`current-app-status` reads `null` for "no current app" (CLAUDE.md)."""
    if body is None:
        return None
    if isinstance(body, dict):
        state = body.get("state") or (body.get("info") or {}).get("state")
        return str(state).lower() if state is not None else "unknown"
    return "unknown"


def current_app(*, base: str | None = None,
                call: Callable[..., tuple[int | None, Any]] = _call,
                ) -> tuple[str | None, str | None]:
    """The running app's NAME and state, from `current-app-status`.

    TASK 140. Added because `restart_app` below takes the name to start back
    as an ARGUMENT and its only two callers used to supply a constant: the
    console route defaults to `DEFAULT_APP` (a person can override it) and the
    camera self-heal has no person to ask. The daemon's "current app" lives in
    `AppManager.current_app`, in the daemon's memory and nowhere else -- no
    name file, no config entry, no symlink (`body/src/body/shell/wayback.py`
    header, results 37 B.1.1) -- so this call is the ONLY truthful source for
    the name, and an automatic restart that hardcoded `body` would, on the day
    another app is running, stop that app and start a different one by itself.

    The live shape, read off the daemon 2026-10-12T23:06Z:
    `{"info":{"name":"body","source_kind":"installed","description":"",
    "url":null,"extra":{}},"state":"running","error":null}`. The name is read
    through `_app_name` and the state through `_app_state`, so this is not a
    second speller of either: `current-app-status` reads a bare `null` for "no
    current app" between a stop and a start (CLAUDE.md), and `(None, None)` is
    that answer rather than an exception.
    """
    base = (base or daemon_base()).rstrip("/")
    status, body = call(base, f"{APPS}/current-app-status", "GET")
    if status != 200:
        return None, f"http-{status}"
    return _app_name(body), _app_state(body)


def restart_app(*, app: str = DEFAULT_APP, base: str | None = None,
                call: Callable[..., tuple[int | None, Any]] = _call,
                sleep: Callable[[float], None] = time.sleep,
                poll_s: float = 1.0, stop_budget_s: float = 30.0,
                start_budget_s: float = 30.0) -> dict[str, Any]:
    """CLAUDE.md's two-call way back, polled between the calls. Never raises.

    stop-current-app; poll `current-app-status` until the app is gone (null,
    done or stopped); an app held in ERROR gets a SECOND stop, because a start
    after a killed app fails silently until one clears it; then
    start-app/<app>; then poll until it reads running. A 400 from the daemon
    is "state unknown", never "nothing happened": the status is polled after
    every answer, 400 included. A state stuck at "stopping" past the budget is
    reported as the wedge whose only lever is the daemon process.
    """
    base = (base or daemon_base()).rstrip("/")
    steps: list[dict[str, Any]] = []

    def step(name: str, path: str, method: str = "GET") -> tuple[int | None, Any]:
        status, body = call(base, path, method)
        steps.append({"step": name, "status": status, "state": _app_state(body)
                      if path.endswith("current-app-status") and status == 200 else None})
        return status, body

    seen_name: list[str | None] = [None]

    def status_now(name: str) -> str | None:
        status, body = step(name, f"{APPS}/current-app-status")
        seen_name[0] = _app_name(body) if status == 200 else None
        return _app_state(body) if status == 200 else f"http-{status}"

    before = status_now("before")
    if before is not None and before.startswith("http-"):
        return {"ok": False, "steps": steps, "why": "the daemon did not answer",
                "base": base}
    stop_answer = step("stop", f"{APPS}/stop-current-app", "POST")
    #: THE BODY IS READ, AND IT DECIDES WHETHER THE STOP IS POLLED AT ALL.
    #: `pi-daemon.md` 1.3's instruction for this exact status is "read the
    #: body, and then read `current-app-status`": a 400 saying *no app is
    #: currently running* is the daemon stating there is nothing to stop, so
    #: polling for a stop to complete is waiting for an event the daemon has
    #: already said will not happen -- 30 s of budget spent to arrive at the
    #: same place. The only question left is whether a START is accepted, and
    #: THAT ANSWER IS THE DIAGNOSIS: 200 and the walk is an ordinary start of
    #: an app that was already down; 400 "an app is already running" and the
    #: two answers contradict each other, which is the wedge.
    #:
    #: IT CANNOT STOP A HEALTHY APP BY TAKING THIS PATH. The branch is entered
    #: only on a 400 whose body says no app is running, and what it issues is
    #: a START of the name that was read before anything was touched -- the
    #: walk's own next step either way.
    stop_no_app = stop_says_no_app(*stop_answer)
    stopped_twice = False
    waited = 0.0
    while not stop_no_app:
        state = status_now("poll-stop")
        if state in (None, "done", "stopped"):
            break
        if state == "error" and not stopped_twice:
            stopped_twice = True
            step("stop-again", f"{APPS}/stop-current-app", "POST")
        elif waited >= stop_budget_s:
            return {"ok": False, "steps": steps, "base": base,
                    "why": f"the app did not stop in {stop_budget_s:.0f} s (state {state!r})",
                    "wedge": WEDGE_STOPPING if state == "stopping" else None,
                    "repair": WEDGE_REPAIR if state == "stopping" else None}
        sleep(poll_s)
        waited += poll_s
    start_answer = step("start", f"{APPS}/start-app/{app}", "POST")
    if wedged_by_two_400s(stop_answer, start_answer):
        # THE FINGERPRINT, AND THE WALK STOPS HERE. Nothing further in this
        # API clears it (`pi-daemon.md` 1.2: the third call answers 400 by the
        # same `is_app_running()` and `POST /api/daemon/restart` answers 200
        # and does not fix it), so a retry is an outage we would be causing.
        return {"ok": False, "steps": steps, "base": base, "app": app,
                "wedge": WEDGE_TWO_400S, "repair": WEDGE_REPAIR,
                "why": ("the daemon's two answers contradict each other: "
                        f"stop-current-app says {WEDGE_STOP_400_DETAIL!r} and "
                        f"start-app/{app} says {WEDGE_START_400_DETAIL!r}. One of "
                        "them is false, the daemon cannot say which, and no route "
                        "in its API clears it (docs/rules/pi-daemon.md 1.2, 2.4)")}
    waited = 0.0
    while True:
        state = status_now("poll-start")
        if state == "running":
            # Task 124: running is not enough; it must be THIS app. A daemon
            # that names the app and names another is a failure; one that
            # names none cannot be checked, and the answer says so.
            if seen_name[0] is not None and seen_name[0] != app:
                return {"ok": False, "steps": steps, "base": base,
                        "why": f"{seen_name[0]!r} is running, not {app!r}"}
            return {"ok": True, "steps": steps, "base": base, "app": app,
                    "app_confirmed": seen_name[0] == app,
                    "not_checked": ("the camera's 200 and perception seeing a person "
                                    "(CLAUDE.md's last two steps) are read by a person")}
        if waited >= start_budget_s:
            return {"ok": False, "steps": steps, "base": base,
                    "why": f"{app} did not read running in {start_budget_s:.0f} s "
                           f"(state {state!r})",
                    "wedge": WEDGE_STOPPING if state == "stopping" else None,
                    "repair": WEDGE_REPAIR if state == "stopping" else None}
        sleep(poll_s)
        waited += poll_s


# ------------------------------------------------------------------ the CLI


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brain.console.danger")
    sub = parser.add_subparsers(dest="op", required=True)
    wipe = sub.add_parser("wipe", help="stop, back up, erase, start (task 116)")
    wipe.add_argument("--db", required=True, type=pathlib.Path)
    wipe.add_argument("--backup-dir", required=True, type=pathlib.Path)
    wipe.add_argument("--mint-dir", type=pathlib.Path)
    wipe.add_argument("--expect", required=True, type=int)
    wipe.add_argument("--log", required=True, type=pathlib.Path)
    args = parser.parse_args(list(argv) if argv is not None else None)
    args.log.parent.mkdir(parents=True, exist_ok=True)
    with open(args.log, "a", encoding="utf-8", buffering=1) as handle:
        def line(text: str) -> None:
            handle.write(text + "\n")
            handle.flush()
        with contextlib.suppress(Exception):
            line(f"begin {dt.datetime.now(dt.UTC).isoformat(timespec='seconds')}")
        ok = run_wipe(db=args.db, mint_dir=args.mint_dir, backup_dir=args.backup_dir,
                      expected_total=args.expect, log_line=line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())


__all__ = [
    "BRAIN_UNIT", "DEFAULT_APP", "DEFAULT_DAEMON_BASE", "KEPT_TABLES", "PERCEPTION_UNIT",
    "WEDGE_REPAIR", "WEDGE_START_400_DETAIL", "WEDGE_STOPPING",
    "WEDGE_STOP_400_DETAIL", "WEDGE_TWO_400S",
    "WIPE_ENTITY_KIND", "WIPE_FAILED", "WIPE_OK", "WIPE_STATE_PREFIXES",
    "start_says_app_running", "stop_says_no_app", "wedged_by_two_400s",
    "WIPE_TABLES", "WIPE_WHOLE", "WipeRefused", "backup", "daemon_base", "default_backup_dir",
    "current_app", "execute", "launch_argv", "main", "note_launch", "plan", "read_verdict",
    "restart_app",
    "run_wipe",
]
