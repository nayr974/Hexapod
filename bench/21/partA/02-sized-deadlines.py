#!/usr/bin/env python3
"""Task 21 A.2: the eight integration deadlines, as the brain sizes them from
the LIVE store's real inputs.

Task 20 D.1 sized all eight with `becoming.sized_deadline_s` but only two rows
(`becoming.mood`, `episodic.curate`) had a measured input; the other six are
shape estimates. Nothing in the running brain prints them -- they are computed
inside `call_json`'s caller at the moment of the call, and the only place they
surface is the faculty's own outcome (`becoming` prints `deadline_s`; the eight
integration calls do not). So this reproduces the call sites.

HOW IT STAYS READ-ONLY ON THE LIVE STORE. The live database is copied with
sqlite3's own online backup from a `mode=ro` handle; every faculty here runs
against the COPY, so their `write_state`/`stamp_integrated` writes land there
and never on the brain's file. Nothing is restarted and no engine is called:
the gateway handed to the faculties records the request and raises, so the
sizing is computed exactly as the night computes it and no model call goes out.

    uv run python bench/21/partA/02-sized-deadlines.py [--date 2026-09-06]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sqlite3
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "brain/src"))
sys.path.insert(0, str(REPO / "mind/src"))

LIVE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"

from brain.store.store import Store  # noqa: E402
from mind import becoming, episodic, intentions, people, rituals  # noqa: E402
from mind.nightly import Digest as Ctx  # noqa: E402


class Recorded(RuntimeError):
    pass


class Recorder:
    """A gateway handle that records the request and refuses to call."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response",
                      max_tokens=None, deadline_s=None, consumer="", **kw):
        text = "\n".join(str(m.get("content") or "") for m in messages)
        self.calls.append(dict(
            consumer=consumer, schema_name=schema_name, max_tokens=max_tokens,
            deadline_s=deadline_s, input_tokens=becoming.approx_tokens(text),
            chars=len(text), words=len(text.split()),
        ))
        raise Recorded("recorded, not called")


#: The faculties that own the eight integration calls, in the night's order.
RUNS = (
    ("mood_integrate", becoming.nightly_mood),
    ("people", people.nightly),
    ("rituals", rituals.nightly),
    ("intentions", intentions.reconcile_durable),
    ("episodic", episodic.nightly),
    ("self_intentions", intentions.nightly_mint),
)

#: Task 20 D.1's table: floor, max_tokens, and the estimate this replaces.
D1 = {
    "becoming.mood":        (90.0, 400, 222, 142.2, "F.8.5 measured"),
    "episodic.curate":      (90.0, 900, 645, 207.5, "F.8.5 measured"),
    "episodic.merge":       (90.0, 900, 400, 207.3, "shape estimate"),
    "intentions.mint":      (60.0, 500, 400, 125.3, "shape estimate"),
    "intents.reconcile":    (60.0, 500, 500, 125.4, "shape estimate"),
    "people.curate":        (60.0, 500, 600, 125.5, "shape estimate"),
    "rituals.author":       (60.0, 300, 250,  99.2, "shape estimate"),
    "rituals.relational":   (60.0, 300, 250,  99.2, "shape estimate"),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-09-06",
                    help="target date; the last date with a written digest")
    ap.add_argument("--copy", default="/tmp/claude-1000/-home-ryan/"
                    "16d3e02e-ad1b-49a1-b79a-f2b08c6f5b2e/scratchpad/t21/store-copy.db")
    args = ap.parse_args()
    day = dt.date.fromisoformat(args.date)

    now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    print(f"# task 21 A.2: the eight integration deadlines from the live store")
    print(f"# {now}   live store {LIVE} (opened mode=ro, backed up to a copy)")
    print(f"# target date {day}  (the newest digest in `state.mind.becoming`)")

    src = sqlite3.connect(f"file:{LIVE}?mode=ro", uri=True)
    dst_path = pathlib.Path(args.copy)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if dst_path.exists():
        dst_path.unlink()
    dst = sqlite3.connect(str(dst_path))
    src.backup(dst)
    dst.close()
    src.close()
    print(f"# copy {dst_path} ({dst_path.stat().st_size} bytes)")

    rec = Recorder()
    outcomes = {}
    with Store.open(dst_path) as store:
        for name, fn in RUNS:
            ctx = Ctx(target_date=day, data={}, gateway=rec, tier="a", priority=2)
            try:
                outcomes[name] = fn(store, ctx, day)
            except Exception as exc:  # noqa: BLE001
                outcomes[name] = {"raised": f"{type(exc).__name__}: {exc}"}

    print()
    print("## what fired, faculty by faculty")
    for name, _ in RUNS:
        print(f"- {name}: {json.dumps(outcomes[name], default=str)[:300]}")

    print()
    print("## the calls, as sized")
    print("| call | floor | max_tokens | D.1 input | live input | D.1 sized | "
          "**live sized** | delta |")
    print("|---|---|---|---|---|---|---|---|")
    seen = set()
    for c in rec.calls:
        key = c["consumer"]
        seen.add(key)
        floor, mx, est_in, est, _src = D1.get(key, (0.0, 0, 0, 0.0, ""))
        print("| `%s` | %.0f s | %d | ~%d | **%d** | %.1f s | **%.1f s** | %+.1f s |" % (
            key, floor, mx, est_in, c["input_tokens"], est, c["deadline_s"],
            c["deadline_s"] - est))
    missing = [k for k in D1 if k not in seen]
    print()
    print("not reached on this store's real inputs: " +
          (", ".join(f"`{m}`" for m in missing) or "none"))

    # ---- the four that did not fire: why, and what they would be sized at.
    print()
    print("## the calls that did not fire, and what the code would size them at")
    print("| call | why it did not fire | floor | max_tokens | live input | "
          "sized | D.1 said |")
    print("|---|---|---|---|---|---|---|")
    with Store.open(dst_path) as store:
        ctx = Ctx(target_date=day, data={}, gateway=rec, tier="a", priority=2)
        d = becoming.Digest.of(store, ctx, day)
        # episodic.merge: the 28-day stamp is not due, but the input it would
        # send is fully determined by the state that is there now.
        est = episodic.load(store)
        merge_msgs = episodic.merge_messages(est)
        n = becoming.approx_tokens("\n".join(
            str(m.get("content") or "") for m in merge_msgs))
        s = becoming.sized_deadline_s(merge_msgs, episodic.MODEL_MAX_TOKENS,
                                      floor=episodic.MODEL_TIMEOUT_S)
        print("| `episodic.merge` | `merge_due` false: `last_thread_merge`=%s, "
              "s6's 28-day stamp | %.0f s | %d | **%d** | **%.1f s** | 207.3 s |" % (
                  est.get("last_thread_merge"), episodic.MODEL_TIMEOUT_S,
                  episodic.MODEL_MAX_TOKENS, n, s))
        plans = intentions.lived_plans(store, day)
        base = intentions.MODEL_TIMEOUT_S + intentions.MODEL_MAX_TOKENS * 0.13
        print("| `intentions.mint` | no lived plans (%d): no lived-capture engine "
              "in this slice | %.0f s | %d | - | **%.1f s + 0.0006/token** | 125.3 s |" % (
                  len(plans), intentions.MODEL_TIMEOUT_S,
                  intentions.MODEL_MAX_TOKENS, base))
        now_ = becoming.ref_epoch(day)
        rstate = rituals.load(store, date=day.isoformat())
        events = rituals.arrival_events(store, now=now_,
                                        days=rituals.AUTHOR_ARRIVAL_DAYS)
        cands = rituals.author_candidates(events, rstate)
        rel = rituals.relational_candidates(rstate, today=day.isoformat())
        rbase = rituals.MODEL_TIMEOUT_S + rituals.MODEL_MAX_TOKENS * 0.13
        print("| `rituals.author` | no arrival candidates (%d) in the last %d days "
              "| %.0f s | %d | - | **%.1f s + 0.0006/token** | 99.2 s |" % (
                  len(cands), rituals.AUTHOR_ARRIVAL_DAYS, rituals.MODEL_TIMEOUT_S,
                  rituals.MODEL_MAX_TOKENS, rbase))
        print("| `rituals.relational` | no relational candidates (%d) | %.0f s | %d "
              "| - | **%.1f s + 0.0006/token** | 99.2 s |" % (
                  len(rel), rituals.MODEL_TIMEOUT_S, rituals.MODEL_MAX_TOKENS, rbase))
    print()
    print("## raw calls")
    for c in rec.calls:
        print(json.dumps(c, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
