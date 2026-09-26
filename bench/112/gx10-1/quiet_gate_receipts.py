#!/usr/bin/env python3
"""Drive `quiet_gate.py` to OPEN and to SHUT on every one of its four clauses.

SUPERSEDED 2026-09-26, AND NOT RUNNABLE AS IT STANDS. The gate this harness
drives was promoted out of this directory to `tools/quiet_gate.py` the same
day -- so that `make lint` covers it and its receipts become tests -- and
`GATE` below still names the path it was at. Its receipts are now
`tests/test_quiet_gate.py`, which drives the same clauses through the gate's
entry point, builds the same rows by calling the same writer, and adds the
port-from-argv reading this harness predates. NOTHING HERE IS EDITED BEYOND
THIS NOTE: this file and `quiet_gate_receipts.txt` beside it are the record of
the run behind the brain restart at 2026-09-26T12:14:10Z.

CLAUDE.md: "A gate clause is driven once against a row that must open it and
once against a row that must close it before it is trusted", and "A mutation
harness is itself a check and is seen to fail first". Both are the deliverable,
not an extra. So this file does three things:

1. BUILDS THE FIXTURE ROWS BY CALLING THE WRITER. Every `runs` row it writes
   goes through `RunEngine._append_run_row`
   (`brain/src/brain/turn/engine.py:4924-4961`) on a real `Run`/`Turn`/
   `RunState`, into a real `Store` (`brain/src/brain/store/store.py`), so the
   column set, the `state` spelling (`RunState.stored`) and the `ts` format are
   the writer's and not this file's. Never a hand-written dict shaped like the
   row: on 2026-09-26 eleven console readers were green against fixtures that
   shared the reader's invented spelling, and the one series whose test
   imported the writer was the one that worked (CLAUDE.md, task 112).
   The `error` STRINGS are built by calling the gateway's own factories --
   `_map_transport`, `_engine_error` and `_Ambient.error`
   (`brain/src/brain/gateway/gateway.py:1254-1274`, `:359-366`) -- and the one
   expression this file does reproduce by hand,
   `f"{type(exc).__name__}: {exc}"` (`engine.py:2663`), is CHECKED AGAINST THE
   LIVE STORE's own ERROR rows in exercise `FMT` below, so the hand-written
   half is validated against rows the real writer wrote.

2. CHOOSES EACH FIXTURE WHERE A RIGHT GATE AND A WRONG GATE DISAGREE, never
   where they agree (CLAUDE.md, task 112 group 5: three fixtures in one session
   sat exactly where a wrong reader and a right one give the same answer,
   because the tidiest input usually does). The named wrong shapes are in
   `MUTANTS` (patches to the gate's own source) and `WRONG_SHAPES` (the SQL a
   wrong gate would have run), and the receipt prints both columns.

3. IS SEEN TO FAIL FIRST. `--mutant NAME` copies the gate, applies one targeted
   patch (refusing to run if the patch matched anything other than exactly
   once -- a mutation that did not apply is the 2026-09-25 route-guard fault),
   and runs the same exercises against the mutant. Each mutant must turn at
   least one exercise RED. `--mutant all` runs all four and reports.

It writes nothing outside its fixture directory, never touches the live store
except to READ it (`mode=ro`) for the format check and the bound-trap table,
and starts, stops and restarts nothing.

    python quiet_gate_receipts.py                  # the real gate, all exercises
    python quiet_gate_receipts.py --mutant all     # seen-to-fail run
    python quiet_gate_receipts.py --keep           # leave the fixture stores

Fixtures live under the session scratchpad, NEVER `/dev/shm` (a store is not
an image read) and NEVER the live path; the harness refuses to start otherwise.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

HERE = Path(__file__).resolve().parent
GATE = HERE / "quiet_gate.py"
REPO = Path("/home/ryan/Repos/Hexapod")
PYTHON = str(REPO / ".venv" / "bin" / "python")
LIVE_DB = "/home/ryan/.local/share/hexapod/hexapod.db"
SCRATCH = Path(
    "/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad"
)
FIXTURES = SCRATCH / "quiet-gate-fixtures"

# Nothing in this process may publish an onset state anywhere: set before the
# brain is imported, because `speech_onset.writer()` builds from the
# environment on first use (`brain/src/brain/speech_onset.py:512-524`).
os.environ["BRAIN_SPEECH_ONSET"] = "0"
os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(FIXTURES / "onset-never-published.json")

sys.path.insert(0, str(REPO / "brain" / "src"))

import httpx  # noqa: E402
from brain.gateway.gateway import _Ambient, _engine_error, _map_transport  # noqa: E402
from brain.store.store import Store  # noqa: E402
from brain.turn.engine import WRITER as ENGINE_WRITER  # noqa: E402
from brain.turn.engine import RunEngine  # noqa: E402
from brain.turn.states import RunState  # noqa: E402
from brain.turn.turns import Run, Turn, new_run_id  # noqa: E402


#: The one statement that turns an exception into `runs.error`
#: (`brain/src/brain/turn/engine.py:2663`, and `:2426`, `:2791`, `:3106`).
def error_text(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


# --------------------------------------------------------- the writer, called

_APPEND_RUN_ROW = RunEngine._append_run_row


class _EngineShim:
    """Exactly the two attributes `_append_run_row` reads off `self`.

    The row dict, the `state.stored` spelling and the `ts` stamp are all the
    writer's own; this shim only holds the store and the writer name
    (`brain/src/brain/turn/engine.py:316`, `WRITER = "brain.turn"`).
    """

    def __init__(self, store: Store) -> None:
        self.store = store
        self.writer = ENGINE_WRITER


def write_run_row(store: Store, run: Run, state: RunState) -> None:
    _APPEND_RUN_ROW(_EngineShim(store), run, state)


def new_run(session: str = "fixture-quiet-gate", trigger: str = "voice") -> Run:
    turn = Turn(text="", session_id=session, trigger=trigger)
    return Run(run_id=new_run_id(), session_id=session, turn=turn,
               generation=0, started_at=0.0)


def ambient_aborted_exception() -> BaseException:
    """The gateway's own `AmbientAborted`, message and all (`gateway.py:359-366`)."""
    amb = _Ambient("stream_turn", SimpleNamespace(
        tier="a", priority=1, tags={"consumer": "appraiser"}))
    amb.abort("voice")
    return amb.error()


def now_store_ts() -> str:
    """This box's clock in the store's own shape (`store.py:125-127`)."""
    return (
        dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


# ------------------------------------------------------------------ fixtures


def build_fixtures() -> dict[str, Any]:
    """Three throwaway stores. Returns the paths and the two serve bounds."""
    guard_fixture_dir()
    FIXTURES.mkdir(parents=True, exist_ok=True)
    out: dict[str, Any] = {}

    # ---- clause 1, MUST OPEN: a PENDING row FOLLOWED BY a terminal row.
    # The discriminating shape: a wrong gate that counts rows in PENDING or
    # STREAMING calls this run in flight, and every completed run in the live
    # store leaves exactly this pair behind for ever.
    p1 = FIXTURES / "fx_c1_open.db"
    p1.unlink(missing_ok=True)
    with Store.open(p1) as store:
        run = new_run()
        write_run_row(store, run, RunState.PENDING)
        run.state = RunState.STREAMING
        write_run_row(store, run, RunState.STREAMING)
        run.total_ms = 1234
        write_run_row(store, run, RunState.FINAL)
        out["c1_open_run"] = run.run_id
    out["fx_c1_open"] = str(p1)

    # ---- clause 1, MUST SHUT: a terminal row FOLLOWED BY a new PENDING.
    # The other discriminating shape: a wrong gate that asks "does this run
    # have a terminal row" calls it quiet. (The engine never emits a second
    # PENDING for one run -- this is an ORDER the writer does not produce, and
    # it is here because it is where the two readers disagree.)
    p2 = FIXTURES / "fx_c1_shut.db"
    p2.unlink(missing_ok=True)
    with Store.open(p2) as store:
        done = new_run()
        done.total_ms = 900
        write_run_row(store, done, RunState.FINAL)
        write_run_row(store, done, RunState.PENDING)
        out["c1_shut_run"] = done.run_id
    out["fx_c1_shut"] = str(p2)

    # ---- clause 2: engine-side errors BEFORE a serve line, designed aborts
    # and a 4xx AFTER it. This is task 56's fault as a fixture: a warm that hit
    # a LOADING engine logged `TierUnavailable` 81 s before the serve line and
    # held the gate shut for ever.
    p3 = FIXTURES / "fx_c2.db"
    p3.unlink(missing_ok=True)
    with Store.open(p3) as store:
        quiet = new_run()
        quiet.total_ms = 800
        write_run_row(store, quiet, RunState.PENDING)
        write_run_row(store, quiet, RunState.FINAL)        # clause 1 stays OPEN

        # The store's `ts` carries MILLISECONDS and these writes take far less
        # than one, so without these sleeps `serve_before` and `serve_after`
        # land on the SAME millisecond and the fixture stops discriminating --
        # which is exactly what the first run of this harness reported
        # (2026-09-26 12:06Z, C2-OPEN red, both bounds 12:06:57.369Z). The
        # assertions below are the instrument, not the sleeps.
        time.sleep(0.01)
        out["serve_before"] = now_store_ts()
        time.sleep(0.01)
        for exc in (
            _map_transport(httpx.ConnectError("[Errno 111] Connection refused"),
                           tier="a", deadline_s=None),
            _map_transport(httpx.ReadError("peer closed connection"),
                           tier="a", deadline_s=None),
            _engine_error("a", 503, b'{"error":{"message":"engine overloaded"}}'),
        ):
            bad = new_run()
            bad.error = error_text(exc)
            write_run_row(store, bad, RunState.ERROR)
        time.sleep(0.01)
        out["serve_after"] = now_store_ts()
        time.sleep(0.01)
        for exc in (
            ambient_aborted_exception(),
            _engine_error("a", 400, b'{"error":{"message":"bad request"}}'),
        ):
            benign = new_run(trigger="proactive")
            benign.error = error_text(exc)
            write_run_row(store, benign, RunState.ERROR)
        # THE FIXTURE IS CHECKED, not assumed: the three engine-side rows must
        # sit strictly between the two bounds, or neither C2 exercise
        # discriminates anything.
        rows = store.query("runs", where={"state": "ERROR"}, order="id asc")
        engine_side = [r["ts"] for r in rows if r["error"].startswith(
            ("TierUnavailable:", "EngineError: tier a: HTTP 503"))]
        benign_ts = [r["ts"] for r in rows if r["ts"] not in engine_side]
        if not (len(engine_side) == 3 and len(benign_ts) == 2
                and out["serve_before"] <= min(engine_side)
                and max(engine_side) < out["serve_after"] <= min(benign_ts)):
            raise SystemExit(
                "fx_c2 is not discriminating: engine-side rows "
                f"{engine_side}, benign {benign_ts}, bounds "
                f"{out['serve_before']}..{out['serve_after']}"
            )
    out["fx_c2"] = str(p3)
    return out


def guard_fixture_dir() -> None:
    resolved = str(FIXTURES.resolve()) if FIXTURES.exists() else str(FIXTURES)
    if "/dev/shm" in resolved or ".local/share/hexapod" in resolved:
        raise SystemExit(f"refusing to build fixtures at {resolved}")
    if not resolved.startswith(str(SCRATCH)):
        raise SystemExit(f"fixtures must live under the scratchpad, not {resolved}")


def dead_port() -> int:
    """A port nothing listens on, proved by the gate's own probe below."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# ------------------------------------------------------------------- mutants

#: One targeted patch each, and each must turn a named exercise RED.
MUTANTS: dict[str, tuple[str, str, str]] = {
    "clause1_any_row": (
        "clause 1 counts ANY row of a run touched in the window, not its LATEST"
        " state (the 2026-09-23 shape: 7,367 historical PENDING/STREAMING rows)",
        "ON r.id = t.last_id",
        "ON r.run_id = t.run_id",
    ),
    "clause2_like_tier_a": (
        "clause 2 matches LIKE '%tier a%' instead of parsing the writer's format"
        " (task 56: it matched AmbientAborted and held the gate shut for ever)",
        "    return False, cls",
        "    return ('tier a' in text), cls",
    ),
    "clause3_any_answer": (
        "clause 3 accepts ANY answer instead of 200",
        'elif got["status"] == 200:',
        'elif got["answered"]:',
    ),
    "clause4_stt_only": (
        "clause 4 checks STT and forgets TTS",
        'both = stt["answered"] and tts["answered"]',
        'both = stt["answered"]',
    ),
}


def build_mutant(name: str) -> Path:
    why, old, new = MUTANTS[name]
    src = GATE.read_text()
    hits = src.count(old)
    if hits != 1:
        raise SystemExit(
            f"mutant {name}: pattern matched {hits} times, expected exactly 1 -- "
            "a mutation that does not apply is a harness that proves nothing"
        )
    path = FIXTURES / f"quiet_gate_mutant_{name}.py"
    path.write_text(src.replace(old, new))
    return path


# ----------------------------------------------------------------- exercises


def exercises(fx: dict[str, Any], port: int) -> list[dict[str, Any]]:
    early = "2026-01-01T00:00:00.000Z"
    open_db = ["--db", fx["fx_c1_open"], "--serve-since", early]
    return [
        {
            "id": "C1-OPEN", "clause": 1,
            "input": f"run {fx['c1_open_run'][:7]}: PENDING, STREAMING, then FINAL "
                     "(all in the window)",
            "argv": ["--window-seconds", "900", "--db", fx["fx_c1_open"],
                     "--serve-since", early],
            "expect_clause": "OPEN", "expect_exit": 0,
        },
        {
            "id": "C1-SHUT", "clause": 1,
            "input": f"run {fx['c1_shut_run'][:7]}: FINAL, then a NEW PENDING",
            "argv": ["--window-seconds", "900", "--db", fx["fx_c1_shut"],
                     "--serve-since", early],
            "expect_clause": "SHUT", "expect_exit": 1,
        },
        {
            "id": "C2-OPEN", "clause": 2,
            "input": "3 engine-side ERROR rows BEFORE the serve line; an "
                     "AmbientAborted and an HTTP 400 after it",
            "argv": ["--window-seconds", "900", "--db", fx["fx_c2"],
                     "--serve-since", fx["serve_after"]],
            "expect_clause": "OPEN", "expect_exit": 0,
        },
        {
            "id": "C2-SHUT", "clause": 2,
            "input": "the same store, serve line moved BEFORE the three "
                     "(TierUnavailable connect, TierUnavailable transport, HTTP 503)",
            "argv": ["--window-seconds", "900", "--db", fx["fx_c2"],
                     "--serve-since", fx["serve_before"]],
            "expect_clause": "SHUT", "expect_exit": 1,
        },
        {
            "id": "C2-FAILED", "clause": 2,
            "input": "no serve line obtainable (container name that does not exist) "
                     "-- a clause that cannot be evaluated is not a clause that passed",
            "argv": ["--window-seconds", "900", "--db", fx["fx_c1_open"],
                     "--engine-container", "no-such-container-quiet-gate"],
            "expect_clause": "FAILED", "expect_exit": 1,
        },
        {
            "id": "C3-OPEN", "clause": 3,
            "input": "the live Tier A at http://127.0.0.1:18300 (the port is 18300)",
            "argv": ["--window-seconds", "900", *open_db],
            "expect_clause": "OPEN", "expect_exit": 0,
        },
        {
            "id": "C3-SHUT-dead", "clause": 3,
            "input": f"nothing listening on 127.0.0.1:{port}",
            "argv": ["--window-seconds", "900", *open_db,
                     "--tier-a-url", f"http://127.0.0.1:{port}"],
            "expect_clause": "SHUT", "expect_exit": 1,
        },
        {
            "id": "C3-SHUT-non200", "clause": 3,
            "input": "the live Tier A ANSWERING a non-200 "
                     "(http://127.0.0.1:18300/nonexistent/v1/models)",
            "argv": ["--window-seconds", "900", *open_db,
                     "--tier-a-url", "http://127.0.0.1:18300/nonexistent"],
            "expect_clause": "SHUT", "expect_exit": 1,
        },
        {
            "id": "C4-OPEN", "clause": 4,
            "input": "the live STT ws://192.168.200.2:18801/v1/realtime and "
                     "TTS http://192.168.200.2:8013",
            "argv": ["--window-seconds", "900", *open_db],
            "expect_clause": "OPEN", "expect_exit": 0,
        },
        {
            "id": "C4-SHUT-stt", "clause": 4,
            "input": f"STT pointed at ws://127.0.0.1:{port}/v1/realtime (dead), TTS live",
            "argv": ["--window-seconds", "900", *open_db,
                     "--stt-url", f"ws://127.0.0.1:{port}/v1/realtime"],
            "expect_clause": "SHUT", "expect_exit": 1,
        },
        {
            "id": "C4-SHUT-tts", "clause": 4,
            "input": f"TTS pointed at http://127.0.0.1:{port} (dead), STT live",
            "argv": ["--window-seconds", "900", *open_db,
                     "--tts-url", f"http://127.0.0.1:{port}"],
            "expect_clause": "SHUT", "expect_exit": 1,
        },
        {
            "id": "USAGE-no-window", "clause": 0,
            "input": "the window bound omitted altogether",
            "argv": ["--db", fx["fx_c1_open"], "--serve-since", early],
            "expect_clause": None, "expect_exit": 2,
        },
        {
            "id": "USAGE-empty-serve", "clause": 0,
            "input": "--serve-since '' (the 2026-09-24 empty bound, which admits "
                     "every row ever written)",
            "argv": ["--window-seconds", "900", "--db", fx["fx_c2"], "--serve-since", ""],
            "expect_clause": None, "expect_exit": 2,
        },
        {
            "id": "USAGE-zero-window", "clause": 0,
            "input": "--window-seconds 0",
            "argv": ["--window-seconds", "0", *open_db],
            "expect_clause": None, "expect_exit": 2,
        },
    ]


def run_gate(gate: Path, argv: list[str]) -> tuple[int, dict[str, Any] | None, str]:
    p = subprocess.run(
        [PYTHON, str(gate), "--json", *argv],
        capture_output=True, text=True, timeout=120, check=False,
    )
    payload = None
    text = p.stdout
    start = text.find("\n{\n")
    if start >= 0:
        try:
            payload = json.loads(text[start + 1:])
        except json.JSONDecodeError:
            payload = None
    return p.returncode, payload, (p.stderr or "").strip()


def clause_verdict(payload: dict[str, Any] | None, clause: int) -> str | None:
    if payload is None or clause == 0:
        return None
    return payload["clauses"][clause - 1]["verdict"]


# --------------------------------------------------- the wrong shapes, in SQL

WRONG_SHAPES: dict[str, str] = {
    "W1 count rows in PENDING/STREAMING in the window":
        "SELECT count(*) FROM runs WHERE state IN ('PENDING','STREAMING') AND ts >= :bound",
    "W2 a run_id with any terminal row is finished":
        "SELECT count(DISTINCT run_id) FROM runs WHERE ts >= :bound AND run_id NOT IN "
        "(SELECT run_id FROM runs WHERE state IN ('FINAL','SILENT','ABORTED','ERROR'))",
    "W3 ERROR rows matching LIKE '%tier a%' since serve":
        "SELECT count(*) FROM runs WHERE state='ERROR' AND ts >= :serve "
        "AND error LIKE '%tier a%'",
}


def wrong_shape_readings(db_path: str, bound: str, serve: str) -> dict[str, int]:
    out: dict[str, int] = {}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        for label, sql in WRONG_SHAPES.items():
            params = {}
            if ":bound" in sql:
                params["bound"] = bound
            if ":serve" in sql:
                params["serve"] = serve
            out[label] = con.execute(sql, params).fetchone()[0]
    finally:
        con.close()
    return out


#: Each trap as a comparison SQLite answers, with the answer that IS the trap.
#: The live counts below depend on what the store happens to hold today (on
#: 2026-09-26 the newest `runs` row was 17 h old, so traps 1 and 3 could not
#: bite a same-day comparison and read 0 exactly like a working bound); these
#: probes bite whatever the data is, which is why both sections are printed.
TRAP_PROBES: list[tuple[str, str, int]] = [
    ("TRAP 1  a SPACE bound admits a row 3 h older than a 15-minute window",
     "SELECT '2026-09-26T09:00:00.000Z' >= '2026-09-26 11:51:57'", 1),
    ("TRAP 2  an EPOCH bound admits every row, any text > any integer",
     "SELECT '2026-09-20T00:00:00.000Z' >= 1790423517", 1),
    ("TRAP 3  a second-precision bound WITH a Z drops its own boundary second",
     "SELECT '2026-09-26T11:51:57.601Z' >= '2026-09-26T11:51:57Z'", 0),
    ("TRAP 3  control: the same bound WITHOUT the Z keeps it",
     "SELECT '2026-09-26T11:51:57.601Z' >= '2026-09-26T11:51:57'", 1),
    ("TRAP 4  the EMPTY bound admits every row ever written",
     "SELECT '2020-01-01T00:00:00.000Z' >= ''", 1),
    ("RIGHT   the gate's own bound shape excludes the millisecond below it",
     "SELECT '2026-09-26T11:51:57.600Z' >= '2026-09-26T11:51:57.601Z'", 0),
    ("RIGHT   and includes its own",
     "SELECT '2026-09-26T11:51:57.601Z' >= '2026-09-26T11:51:57.601Z'", 1),
]


def trap_probe_table() -> list[tuple[str, str, int, int, bool]]:
    con = sqlite3.connect(":memory:")
    try:
        out = []
        for label, sql, expect in TRAP_PROBES:
            got = con.execute(sql).fetchone()[0]
            out.append((label, sql, expect, got, got == expect))
    finally:
        con.close()
    return out


def bound_trap_table() -> list[tuple[str, str, int]]:
    """The same traps against the LIVE store, counts only."""
    now = dt.datetime.now(dt.UTC)
    iso = (now - dt.timedelta(seconds=900)).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    epoch = int((now - dt.timedelta(seconds=900)).timestamp())
    rows: list[tuple[str, str, int]] = []
    con = sqlite3.connect(f"file:{LIVE_DB}?mode=ro", uri=True, timeout=5)
    try:
        total = con.execute("SELECT count(*) FROM runs").fetchone()[0]
        rows.append(("all-time control", "SELECT count(*) FROM runs", total))
        rows.append((
            f"RIGHT: ISO ms+Z bound {iso}",
            "ts >= :iso",
            con.execute("SELECT count(*) FROM runs WHERE ts >= :iso", {"iso": iso}).fetchone()[0],
        ))
        rows.append((
            "TRAP 1: datetime('now','-900 seconds') -- a SPACE where the column has a T",
            "ts >= datetime('now','-900 seconds')",
            con.execute(
                "SELECT count(*) FROM runs WHERE ts >= datetime('now','-900 seconds')"
            ).fetchone()[0],
        ))
        rows.append((
            f"TRAP 2: epoch integer {epoch} against a TEXT column",
            "ts >= :epoch",
            con.execute("SELECT count(*) FROM runs WHERE ts >= :epoch",
                        {"epoch": epoch}).fetchone()[0],
        ))
        rows.append((
            "TRAP 3: second-precision bound WITH a trailing Z ('.' 0x2E < 'Z' 0x5A)",
            "ts >= :zbound",
            con.execute("SELECT count(*) FROM runs WHERE ts >= :zbound",
                        {"zbound": iso[:19] + "Z"}).fetchone()[0],
        ))
        rows.append((
            "TRAP 3 control: the same second WITHOUT the Z",
            "ts >= :nozbound",
            con.execute("SELECT count(*) FROM runs WHERE ts >= :nozbound",
                        {"nozbound": iso[:19]}).fetchone()[0],
        ))
        rows.append((
            "TRAP 4: the empty bound '' -- every row ever written",
            "ts >= ''",
            con.execute("SELECT count(*) FROM runs WHERE ts >= ''").fetchone()[0],
        ))
    finally:
        con.close()
    return rows


def live_error_format_check() -> dict[str, Any]:
    """Is `f"{type(exc).__name__}: {exc}"` really the shape of a live ERROR row?

    The one expression this harness reproduces by hand, checked against the
    rows the real writer wrote. Class names and counts only: an `EngineError`
    body is the engine's reply to one of our prompts.
    """
    con = sqlite3.connect(f"file:{LIVE_DB}?mode=ro", uri=True, timeout=5)
    try:
        rows = con.execute(
            "SELECT error FROM runs WHERE state='ERROR' AND error IS NOT NULL"
        ).fetchall()
    finally:
        con.close()
    classes: dict[str, int] = {}
    matched = 0
    for (error,) in rows:
        head = error.split(":", 1)[0]
        if head.isidentifier() and error[len(head):].startswith(": "):
            matched += 1
            classes[head] = classes.get(head, 0) + 1
    return {"rows": len(rows), "matched": matched, "classes": classes}


# -------------------------------------------------------------------- report


def run_all(gate: Path, fx: dict[str, Any], port: int) -> tuple[list[dict[str, Any]], bool]:
    results: list[dict[str, Any]] = []
    ok = True
    for ex in exercises(fx, port):
        code, payload, err = run_gate(gate, ex["argv"])
        got = clause_verdict(payload, ex["clause"])
        passed = code == ex["expect_exit"] and (
            ex["expect_clause"] is None or got == ex["expect_clause"]
        )
        ok = ok and passed
        results.append({**ex, "got_clause": got, "got_exit": code,
                        "verdict": payload["verdict"] if payload else None,
                        "passed": passed, "stderr": err[:90]})
    return results, ok


def print_table(results: list[dict[str, Any]]) -> None:
    head = (f"{'EXERCISE':<18} {'CL':<3} {'EXPECT':<14} {'GOT':<14} "
            f"{'EXIT':<5} {'GATE':<5} RESULT")
    print(head)
    print("-" * len(head))
    for r in results:
        expect = f"{r['expect_clause'] or '-':<6} exit {r['expect_exit']}"
        got = f"{r['got_clause'] or '-':<6} exit {r['got_exit']}"
        print(f"{r['id']:<18} {r['clause'] or '-':<3} {expect:<14} {got:<14} "
              f"{r['got_exit']:<5} {str(r['verdict'] or '-'):<5} "
              f"{'PASS' if r['passed'] else 'FAIL'}")
        print(f"{'':<18} input: {r['input']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mutant", default="none",
                    choices=["none", "all", *MUTANTS], help="seen-to-fail run")
    ap.add_argument("--keep", action="store_true", help="leave the fixture stores")
    args = ap.parse_args()

    print(f"quiet gate receipts   {now_store_ts()}   (this box's clock, UTC)")
    print(f"gate     {GATE}")
    print(f"python   {PYTHON}")
    print(f"fixtures {FIXTURES}  (session scratchpad; never /dev/shm, never the live store)")
    fx = build_fixtures()
    port = dead_port()
    print(f"dead port for the not-answering probes: 127.0.0.1:{port}")
    print(f"fixture serve bounds: before={fx['serve_before']}  after={fx['serve_after']}")
    print()

    fmt = live_error_format_check()
    print("FORMAT CHECK -- the one hand-written expression, against the live store's "
          "own rows")
    print(f"  `f\"{{type(exc).__name__}}: {{exc}}\"` (engine.py:2663): "
          f"{fmt['matched']} of {fmt['rows']} live ERROR rows match "
          f"`^<ClassName>: `; classes {fmt['classes']}")
    print("  query: SELECT error FROM runs WHERE state='ERROR' AND error IS NOT NULL "
          "(classified in python, text never printed)")
    print()

    print("THE FOUR TIMESTAMP TRAPS as comparisons SQLite answers "
          "(data-independent; the trap IS the expected answer)")
    for label, sql, expect, got, ok in trap_probe_table():
        print(f"  {'ok ' if ok else 'XX '}{label}")
        print(f"      {sql}  ->  {got}  (expected {expect})")
    print()

    print("THE SAME TRAPS against the LIVE store (counts only; what they do to "
          "today's rows)")
    for label, sql, count in bound_trap_table():
        print(f"  {count:>7}  {label}")
        print(f"           {sql}")
    print()

    if args.mutant == "none":
        results, ok = run_all(GATE, fx, port)
        print("EXERCISES against the real gate")
        print_table(results)
        print()
        print("THE SAME FIXTURES READ BY THE WRONG SHAPES (a fixture is only "
              "worth having where they DISAGREE)")
        for label, db, bound, serve in (
            ("fx_c1_open (C1-OPEN, right gate OPEN)", fx["fx_c1_open"],
             "2026-01-01T00:00:00.000Z", "2026-01-01T00:00:00.000Z"),
            ("fx_c1_shut (C1-SHUT, right gate SHUT)", fx["fx_c1_shut"],
             "2026-01-01T00:00:00.000Z", "2026-01-01T00:00:00.000Z"),
            ("fx_c2 at serve_after (C2-OPEN, right gate OPEN)", fx["fx_c2"],
             "2026-01-01T00:00:00.000Z", fx["serve_after"]),
            ("fx_c2 at serve_before (C2-SHUT, right gate SHUT)", fx["fx_c2"],
             "2026-01-01T00:00:00.000Z", fx["serve_before"]),
        ):
            print(f"  {label}")
            for name, count in wrong_shape_readings(db, bound, serve).items():
                print(f"      {name}: {count}  -> a gate on this reading is "
                      f"{'SHUT' if count else 'OPEN'}")
        print()
        print(f"RECEIPT: {'ALL EXERCISES PASS' if ok else 'SOME EXERCISES FAILED'}")
        rc = 0 if ok else 1
    else:
        names = list(MUTANTS) if args.mutant == "all" else [args.mutant]
        rc = 0
        for name in names:
            why, _, _ = MUTANTS[name]
            path = build_mutant(name)
            results, ok = run_all(path, fx, port)
            reds = [r["id"] for r in results if not r["passed"]]
            print(f"MUTANT {name}: {why}")
            print(f"  patch: {MUTANTS[name][1]!r} -> {MUTANTS[name][2]!r}")
            print_table(results)
            print(f"  -> exercises turned RED by this mutant: {reds or 'NONE'}")
            if not reds:
                print("  -> THE HARNESS IS NOT A CHECK: a mutant nothing catches")
                rc = 1
            print()
        print("RECEIPT: every mutant above must have turned at least one exercise RED.")
    if not args.keep:
        shutil.rmtree(FIXTURES, ignore_errors=True)
        print(f"fixtures removed: {FIXTURES}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
