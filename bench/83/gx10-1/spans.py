#!/usr/bin/env python3
"""Task 83 A.2: the four spans, from the brain's own log plus the store.

READ ONLY.  Parses `~/.local/state/hexapod/log/brain.log` (gx10-1, UTC, the
same clock and format as `ledger.ts`) and the read-only store.

WHY THE LOG AND NOT THE LEDGER FOR THE DECISION.  The `speech_dropped` row is
written by `floor.barge` -> `drop_speech`, which runs AFTER
`_barge_in()`'s `await self.send(protocol.barge_in())`.  Taking its `ts` as
the decision instant folds the send into the decision and hides the term this
task is looking for.  `session.py` logs the decision itself:

  * `voice: barge held by <reason> (audible via <source>)` -- `_maybe_barge`,
    at most once per reason per arm.  The FIRST of an arm is one audio frame
    after `_arm_barge`, i.e. Silero's `speech_start`.
  * `voice: barge-in fired (audible via <source>)` -- `_maybe_barge`, the
    instant `decide_barge` returned fire.  THE DECISION.
  * `voice: barge-in on speech onset during playback` -- `_barge_in`'s first
    statement, immediately before `await self.send(protocol.barge_in())`.
  * `voice: barge on <session> (run <id>) clears the speaker and N queued` --
    `SpeechFloor.barge`, the first statement of `floor.barge`, reached only
    after that send returned.  So the gap between the two is the SEND.

NO TRANSCRIPT, PARTIAL OR CLAUSE TEXT IS READ HERE: the four lines above
carry none, and the run id is the only identifier taken.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import statistics

LOG = "/home/ryan/.local/state/hexapod/log/brain.log"
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

TS = r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3})"
RE_HELD = re.compile(TS + r".*barge held by (\S+) \(audible via (\S+)\)")
RE_FIRED = re.compile(TS + r".*barge-in fired \(audible via (\S+)\)")
RE_ENTER = re.compile(TS + r".*barge-in on speech onset during playback")
RE_FLOOR = re.compile(TS + r".*voice: barge on (\S+) \(run (\S+)\) clears")


def stamp(m: re.Match) -> dt.datetime:
    return dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=dt.timezone.utc) + dt.timezone.utc.utcoffset(None) + dt.timedelta(
        milliseconds=int(m.group(2)))


def pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo), 1)


def main() -> None:
    events, held_run = [], []
    with open(LOG, errors="replace") as fh:
        for line in fh:
            if "barge" not in line:
                continue
            m = RE_HELD.search(line)
            if m:
                held_run.append((stamp(m), m.group(3), m.group(4)))
                continue
            m = RE_FIRED.search(line)
            if m:
                events.append({"fired": stamp(m), "audible": m.group(3),
                               "held": list(held_run), "enter": None,
                               "floor": None, "run_id": None,
                               "session_id": None})
                held_run = []
                continue
            m = RE_ENTER.search(line)
            if m and events and events[-1]["enter"] is None:
                events[-1]["enter"] = stamp(m)
                continue
            m = RE_FLOOR.search(line)
            if m and events and events[-1]["floor"] is None:
                events[-1]["floor"] = stamp(m)
                events[-1]["session_id"] = m.group(3)
                events[-1]["run_id"] = m.group(4)
                held_run = []

    # WHICH HOLDS BELONG TO THIS ARM.  `held_run` is reset at every fire, so
    # these are the holds since the previous one -- but an onset that arrived
    # while the robot was silent also arms, holds and is disarmed by
    # `speech_end` without ever firing, and its lines are in the same block.
    #
    # THE BOUNDARY IS IN `_arm_barge`: it sets `self._barge_logged = ""`.
    # `_maybe_barge` logs a hold only when `verdict.reason != self._barge_logged`,
    # so WITHIN one arm no two consecutive holds can carry the same reason --
    # and a reason repeated back to back is therefore an arm boundary, not a
    # re-log.  The arm that fired is the last segment after splitting on those
    # repeats.  This is a property of the writer, not a guess about timing.
    # A SECOND BOUNDARY, and it is a bound, not a guess: an arm is disarmed by
    # `speech_end` or `turn_timeout`, so every hold of one arm falls inside one
    # Silero speech run.  Two holds more than ARM_GAP_S apart cannot be the
    # same arm.  5 s is longer than any continuous utterance in this store's
    # `turn_cut` windows and shorter than the shortest gap between two of
    # Ryan's turns; the cases it changes are named in the results file.
    ARM_GAP_S = 5.0
    for e in events:
        block = [h for h in e["held"] if h[0] <= e["fired"]]
        seg: list = []
        for h in block:
            if seg and (seg[-1][1] == h[1]
                        or (h[0] - seg[-1][0]).total_seconds() > ARM_GAP_S):
                seg = [h]
            else:
                seg.append(h)
        if seg and (e["fired"] - seg[-1][0]).total_seconds() > ARM_GAP_S:
            seg = []
        e["arm_first_hold"] = seg[0][0] if seg else None
        e["arm_reasons"] = [h[1] for h in seg]

    con = sqlite3.connect(DB, uri=True)
    onsets = []
    for _id, ts, js in con.execute(
            "select id, ts, json from ledger where source='perception' "
            "and json like '%first_voiced_wall%' order by ts"):
        o = (json.loads(js).get("onset") or {})
        if o.get("first_voiced_wall"):
            onsets.append((
                dt.datetime.fromtimestamp(float(o["first_voiced_wall"]), dt.timezone.utc),
                dt.datetime.fromisoformat(ts.replace("Z", "+00:00")),
                o.get("session_id"), o.get("seq")))

    live = [e for e in events if e["session_id"] in (None, "reachy")]
    print(f"# Task 83 A.2 -- the four spans (gx10-1 clock, UTC)\n")
    print(f"`barge-in fired` lines in {LOG}: {len(events)} "
          f"({events[0]['fired']} .. {events[-1]['fired']})")
    print(f"of those in session `reachy`: {len(live)} "
          f"(no other session appears; the log names the session on the floor "
          f"line only, and every one of them is `reachy`)")
    sessions = {e["session_id"] for e in events}
    print(f"session ids seen on the floor line: {sorted(s for s in sessions if s)}")
    print()

    rows = []
    for e in live:
        # onset: the latest publication at-or-before the fire whose READ is
        # at-or-after it, same session.  Symmetric on purpose: a backward-only
        # nearest would take an onset the file had already replaced.
        cand = [o for o in onsets
                if o[2] == "reachy" and o[0] <= e["fired"] and o[1] >= e["fired"]]
        onset = max(cand)[0] if cand else None
        ms = lambda a, b: None if (a is None or b is None) else round(
            (b - a).total_seconds() * 1000.0, 1)
        rows.append({
            "run_id": e["run_id"],
            "fired_ts": e["fired"].isoformat(timespec="milliseconds"),
            "audible": e["audible"],
            "arm_reasons": e["arm_reasons"],
            "onset_ts": None if onset is None else onset.isoformat(timespec="milliseconds"),
            "onset_to_decision_ms": ms(onset, e["fired"]),
            "arm_to_decision_ms": ms(e["arm_first_hold"], e["fired"]),
            "decision_to_cancel_sent_ms": ms(e["fired"], e["enter"]),
            "cancel_send_returned_ms": ms(e["enter"], e["floor"]),
        })

    def stats(key, note):
        xs = [r[key] for r in rows if r[key] is not None]
        print(f"### {key}   n={len(xs)}")
        if xs:
            print(f"  p50={pct(xs,0.5)}  p90={pct(xs,0.9)}  max={max(xs)}  "
                  f"min={min(xs)}  mean={round(statistics.mean(xs),1)}")
        print(f"  {note}\n")

    stats("onset_to_decision_ms",
          "onset = `speech-onset.json`'s `first_voiced_wall`, the wall stamp "
          "Silero takes at the first voiced frame; decision = `barge-in fired`.")
    stats("arm_to_decision_ms",
          "arm = the first `barge held` line of this arm, one audio frame "
          "after `_arm_barge` (Silero `speech_start`, `min_speech_s`=0.10 s "
          "after first voiced). A lower bound on onset_to_decision.")
    stats("decision_to_cancel_sent_ms",
          "`barge-in fired` -> `barge-in on speech onset during playback`, "
          "the line immediately before `await self.send(protocol.barge_in())`.")
    pure = [r for r in rows if r["arm_reasons"] == ["speech_run_too_short"]]
    xs = [r["arm_to_decision_ms"] for r in pure if r["arm_to_decision_ms"] is not None]
    print(f"### arm_to_decision_ms, THE PURE CASE   n={len(xs)}")
    print("  the arms whose only logged hold is `speech_run_too_short`: no")
    print("  partial arrived, no audibility flicker, so this span IS the")
    print("  speech-run gate's own cost, `MIN_BARGE_SPEECH_RUN_S` = 0.4 s")
    print("  (gates.py:113) measured on the endpointer's audio clock.")
    if xs:
        print(f"  p50={pct(xs,0.5)}  p90={pct(xs,0.9)}  max={max(xs)}  min={min(xs)}")
    print()

    stats("cancel_send_returned_ms",
          "that `await self.send(...)` itself: entry line -> `SpeechFloor."
          "barge`'s line, which is the first statement after the send returns. "
          "NOT the Pi's receipt: it is how long the gateway's own socket took "
          "to accept the frame.")

    print("## per-barge (ids only)\n")
    hdr = ["run_id", "fired_ts (UTC)", "audible", "onset->dec ms",
           "arm->dec ms", "dec->sent ms", "send ms", "holds on this arm"]
    print("| " + " | ".join(hdr) + " |")
    print("|" + "---|" * len(hdr))
    for r in rows:
        print("| " + " | ".join(str(x) for x in (
            r["run_id"], r["fired_ts"], r["audible"],
            r["onset_to_decision_ms"], r["arm_to_decision_ms"],
            r["decision_to_cancel_sent_ms"], r["cancel_send_returned_ms"],
            ",".join(r["arm_reasons"]) or "(none)")) + " |")

    json.dump(rows, open("/tmp/claude-1000/-home-ryan/"
                         "0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/spans.json", "w"),
              indent=1)


if __name__ == "__main__":
    main()
