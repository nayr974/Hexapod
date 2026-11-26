#!/usr/bin/env python3
"""bench/11/addendum/verify_items.py -- items 2 and 3, read off one arm's own rows.

Item 2 (`SAY: STAY_SILENT` spoken aloud). Part F: the input "Went to sleep."
produced the reply `SAY: STAY_SILENT`, the run ended **FINAL**, and the Pi's
`turn_marks` row carried `first_audio` and 2.32 s of PCM. The fix should make
that turn end **SILENT** with no spoken text and no PCM, so the
check is: the run's state, the persisted assistant text, the run's
`completion_tokens`, and the Pi's own row for that run id
(taken from the arm's `pi-journal.txt`, which the capture has already masked).

Item 3 (a queued turn's gate trace). The promoted run's `runs.gate` must keep
the gates' own trace and end with `admission:queued`, where Part F's read a
bare `queued`.

    python3 bench/11/addendum/verify_items.py <arm-dir> [--label ...]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3

QUEUED_MARKER = "admission:queued"
SILENT_INPUTS = ("went to sleep",)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm_dir")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    d = pathlib.Path(a.arm_dir)
    db = sqlite3.connect(f"file:{d / 'store-snapshot.sqlite'}?mode=ro", uri=True)
    run_ids = [r.strip() for r in (d / "run_ids.txt").read_text().splitlines() if r.strip()]

    journal = ""
    jp = d / "pi-journal.txt"
    if jp.is_file():
        journal = jp.read_text(encoding="utf-8", errors="replace")

    print(f"# {a.label or d.name}: items 2 and 3 on the robot")
    print()

    # ---- every run in the window, with its user text and its reply ---------
    rows = []
    for run in run_ids:
        state, gate, comp = (db.execute(
            "select state, gate, completion_tokens from runs where run_id=? "
            "order by id desc limit 1", (run,)).fetchone() or (None, None, None))
        user = db.execute(
            "select text from turns where run_id=? and role='user' order by id limit 1",
            (run,)).fetchone()
        asst = db.execute(
            "select text from turns where run_id=? and role='assistant' order by id desc limit 1",
            (run,)).fetchone()
        reason = ""
        for (blob,) in db.execute(
                "select json from ledger where json_extract(json,'$.run_id')=? order by id",
                (run,)):
            try:
                rec = json.loads(blob)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(rec, dict):
                if rec.get("event") == "run_state" and rec.get("reason"):
                    reason = str(rec.get("reason"))
        rows.append({
            "run": run, "state": state, "gate": gate,
            "user": (user or [None])[0], "assistant": (asst or [None])[0],
            "completion": comp, "reason": reason,
        })

    print("## Every turn: state, the user text, the reply, `runs.gate`")
    print()
    h = "| # | run | state | user text | assistant text | assistant chars | runs.gate |"
    print(h)
    print("|" + "---|" * (h.count("|") - 1))
    for n, r in enumerate(rows, 1):
        at = r["assistant"]
        print(f"| {n} | `{r['run']}` | {r['state']} | {(r['user'] or '')[:60]!r} | "
              f"{'' if at is None else repr(at[:70])} | "
              f"{'-' if at is None else len(at)} | `{r['gate'] or '-'}` |")

    # ---- item 2 -----------------------------------------------------------
    print()
    print("## Item 2: the structural-silence turn")
    print()
    hits = [r for r in rows
            if r["user"] and any(s in r["user"].lower() for s in SILENT_INPUTS)]
    if not hits:
        print("No turn in this arm carried the 'Went to sleep.' text "
              "(the endpointer did not split utterance 4 the same way).")
    for r in hits:
        print(f"- run `{r['run']}`: state **{r['state']}**, reason {r['reason']!r}, "
              f"assistant text {r['assistant']!r} "
              f"({0 if r['assistant'] is None else len(r['assistant'])} chars), "
              f"`runs.completion_tokens` {r['completion']}")
        if journal:
            lines = [ln for ln in journal.splitlines() if r["run"] in ln]
            print(f"- the Pi's journal lines mentioning `{r['run']}`: {len(lines)}")
            for ln in lines:
                print(f"      {ln.strip()}")
        else:
            print("- (no pi-journal.txt in this arm directory yet)")

    # ---- item 3 -----------------------------------------------------------
    print()
    print("## Item 3: queued turns")
    print()
    q = [r for r in rows if r["gate"] and "queued" in r["gate"]]
    if not q:
        print("No turn of the ten queued in this arm (no `runs.gate` mentions `queued`).")
    for r in q:
        gate = r["gate"] or ""
        #: 643: a trace written since opens with `rest:` (no presence token).
        ok = gate.endswith(QUEUED_MARKER) and gate.split()[0].startswith(("presence:", "rest:"))
        print(f"- `{r['run']}`: `{gate}` -- "
              f"{'**full trace + admission:queued**' if ok else '**BARE / UNEXPECTED**'}")
    # every queued run in the whole snapshot, not only the ten
    print()
    print("Every `runs.gate` in this arm's snapshot that mentions `queued`, ten or not:")
    for run, gate in db.execute(
            "select run_id, gate from runs where gate like '%queued%' group by run_id"):
        print(f"  {run}: {gate!r}")
    bare = db.execute(
        "select count(*) from runs where trim(coalesce(gate,''))='queued'").fetchone()[0]
    print(f"\n- rows whose `gate` is the bare string `queued` (Part F's defect): **{bare}**")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
