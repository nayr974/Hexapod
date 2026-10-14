#!/usr/bin/env python3
"""Build a SYNTHETIC store and drive every statement in `step1-queries.sql`.

**WHY THIS EXISTS, in one sentence: a script handed to the other box is run by
its author first, and I did not.** `step1-queries.sql` went to gx10-1 unrun on
2026-10-14 02:3xZ and its two key-list queries died on its terminal with
`ambiguous column name: json`. That is the repo's own rule ("a script published
unrun is a claim, not an artefact") broken on the one kind of file where the
cost lands entirely on someone else -- gx10-1 holds the only store, so every
syntax error in this file is a round trip through another session.

The store here is SYNTHETIC: seven planted rows, no transcript, no copy of
anything of Ryan's. gx10-2 has no `hexapod.db` and must not have one. So this
harness cannot check a COLUMN NAME against the real schema (section 0c's
`pragma_table_info` is what does that, on the box that can) and it cannot check
a FIGURE. It checks exactly one thing: that every statement parses and executes.
That is the whole class of fault that reached gx10-1.

THREE FAULTS IT CAUGHT, all mine, none of which a reading would have found:
  1. `FROM ledger, json_each(ledger.json)` -- `json_each` exposes its own hidden
     `json` column, so the bare `json` in the WHERE is ambiguous. (This is the
     one that reached gx10-1.)
  2. Aliasing the table fixed that and left `malformed JSON` behind it: in a
     comma join SQLite evaluates `json_each` over rows the WHERE has not
     filtered. The form that works is `json_each((SELECT ... LIMIT 1))`, which
     gx10-1 had already proved from the other side -- so the fix is its form
     rather than a third guess of mine.
  3. `json_type(j.value)` raises `malformed JSON` on every STRING key, because
     `j.value` hands back the bare text `social.decision` and an unquoted string
     is not JSON. `json_each` already publishes `type` as a column, so the
     question needed no function: the reader reached for one without having read
     the surface's own key list, which is the fault this file's own header warns
     about, committed in the header's own query.

AND THE CHECKER WAS BLIND ONCE TOO, which is worth more than the three: a
`grep -iE "error"` over the output reported STILL FAILING on a clean run,
because it matched the column name `unstreamed_error` that the same edit had
just added. It is anchored on sqlite3's own `^Runtime error|^Parse error` now.
A checker whose denominator includes its own subject is the whole family.
"""
from __future__ import annotations

import json
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SQL = HERE / "step1-queries.sql"

#: sqlite3's OWN error prefixes, anchored at the start of a line. Never a bare
#: `grep -i error`: see the docstring's last paragraph.
ERROR_RE = re.compile(r"^(Runtime error|Parse error|Error)", re.M)


def build(path: pathlib.Path) -> None:
    """Seven planted rows, chosen so every arm is driven NON-ZERO.

    A zero from an empty set and a zero from a broken join read identically, so
    each arm gets at least one row it must find: one proactive bid with a 12.1 s
    wait (his reported band), one voice turn at 0.4 s as the control, a decision
    row WITH a live `latency_ms` and one WITHOUT (the 6-of-116 shape), an l4 row
    with `call_ms` and one without, and a `decode_pacing` row CARRYING a
    `run_id` -- that last one added only after the first run showed (e1)'s new
    join returning 0 rows for want of a joinable row, which is a structural zero
    wearing a measurement's clothes.
    """
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE ledger(id INTEGER PRIMARY KEY, ts TEXT, source TEXT, json TEXT);
        CREATE TABLE runs(id INTEGER PRIMARY KEY, run_id TEXT, state TEXT, ts TEXT,
          ttft_ms REAL, total_ms REAL, prompt_tokens INT, cached_tokens INT,
          completion_tokens INT);
        CREATE TABLE turns(id INTEGER PRIMARY KEY, ts TEXT, role TEXT, source TEXT,
          session_id TEXT, run_id TEXT);
        """
    )

    def row(ts: str, source: str, payload: dict) -> None:
        conn.execute("INSERT INTO ledger(ts,source,json) VALUES(?,?,?)",
                     (ts, source, json.dumps(payload)))

    row("2026-10-13T20:00:00.100Z", "turn",
        {"event": "turn_admitted", "trigger": "proactive", "run_id": "R-social",
         "commit_to_admit_ms": 42.5})
    row("2026-10-13T20:10:00.100Z", "turn",
        {"event": "turn_admitted", "trigger": "voice", "run_id": "R-voice"})
    #: The stamps carry a `Z` and a fractional second ON PURPOSE: `julianday()`
    #: parsing them is what section 1's whole distribution rests on, and if it
    #: returned NULL every wait would read "never streamed" with no error
    #: anywhere (gx10-1 pre-flighted this against the live store and it parses).
    waits = {"R-social": ("2026-10-13T20:00:00.200Z", "2026-10-13T20:00:12.300Z",
                          "2026-10-13T20:00:14.000Z"),
             "R-voice": ("2026-10-13T20:10:00.200Z", "2026-10-13T20:10:00.600Z",
                         "2026-10-13T20:10:03.000Z")}
    for run_id, (pending, stream, end) in waits.items():
        for state, ts, ttft in (("PENDING", pending, None),
                                ("STREAMING", stream, 1200.0),
                                ("FINAL", end, None)):
            conn.execute(
                "INSERT INTO runs(run_id,state,ts,ttft_ms,total_ms,prompt_tokens,"
                "cached_tokens,completion_tokens) VALUES(?,?,?,?,?,?,?,?)",
                (run_id, state, ts, ttft, 3000.0 if ttft else None,
                 16000 if ttft else None, 15200 if ttft else None,
                 40 if ttft else None))
    conn.execute("INSERT INTO turns(ts,role,source,session_id,run_id) VALUES(?,?,?,?,?)",
                 ("2026-10-13T20:10:00.100Z", "user", "voice", "reachy", "R-voice"))
    row("2026-10-13T20:00:05Z", "social",
        {"event": "social.decision", "latency_ms": 104.0, "fallback_reason": None,
         "chosen": "engaged"})
    row("2026-10-13T20:00:06Z", "social",
        {"event": "social.decision", "latency_ms": None,
         "fallback_reason": "not_configured"})
    row("2026-10-13T20:00:07Z", "social",
        {"event": "social.l4", "reason": "stay_silent", "call_ms": 880.0})
    row("2026-10-13T20:00:08Z", "social",
        {"event": "social.l4", "reason": "knob_off", "call_ms": None})
    row("2026-10-13T20:00:09Z", "gateway",
        {"event": "decode_pacing", "hold_s": 0.135, "hold_release_mode": "event"})
    row("2026-10-13T20:00:10Z", "gateway",
        {"event": "decode_pacing", "run_id": "R-social", "hold_s": 0.91,
         "hold_release_mode": "event"})
    conn.commit()
    conn.close()


def main() -> int:
    if not SQL.exists():
        print(f"DRY RUN: cannot look -- {SQL} is not here", file=sys.stderr)
        return 2
    statements = sum(1 for line in SQL.read_text().splitlines()
                     if line.rstrip().endswith(";"))
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "synthetic.db"
        build(path)
        done = subprocess.run(["sqlite3", str(path)], stdin=SQL.open(),
                              capture_output=True, text=True)
    out = done.stdout + done.stderr
    found = ERROR_RE.findall(out)
    #: The denominator printed before the verdict, so a checker that looked at
    #: nothing cannot report clean: a file with no statements would otherwise
    #: pass this harness silently.
    print(f"DRY RUN: {statements} statement-terminating lines in {SQL.name}; "
          f"{len(out.splitlines())} output lines; sqlite3 exit {done.returncode}")
    if statements < 20:
        print(f"DRY RUN FAILED: only {statements} statements found -- the file "
              f"this harness is pointed at is not the query file")
        return 2
    if found:
        print(f"DRY RUN FAILED: {len(found)} sqlite3 error(s)")
        for line in out.splitlines():
            if ERROR_RE.match(line):
                print(f"    {line}")
        return 1
    print("DRY RUN CLEAN: every statement parsed and executed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
