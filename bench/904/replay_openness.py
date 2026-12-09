"""BRIEF 904: replay every open conversation of 7 days through the tree's
doubt and renewal logic, before (843c as landed) and after (904's weights and
the cut that no longer renews). READ ONLY: the store is opened `mode=ro`;
nothing is written, no turn goes to any session, no engine is called.
Numbers only: no turn text is printed.

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
        python3 -I bench/904/replay_openness.py <db> [--start ...] [--end ...] \\
        [--level 4] [--sweep 0.25:0.5,0.35:0.5,0.5:0.5]

A CONVERSATION is a live `social.addressing` transition to `open` and the
next transition out of `open` (its actual close). Each is replayed from its
open: the state is OPEN on the opener's voice, and the rows inside it are fed
in order -- his lines (`step_voice` with the gate row's own reading: its
speaker, room count, gaze, unmute and the question floor's `why`), the
robot's audio (`step_speech_started` / `step_speech_ended` from `body.speaker`
and the turns row's outcome: `reply`, `cut`, `not_a_reply`), a run that said
no reply (`ended_without_reply`), and (after only) a voice run aborted before
any audio because talk went on over it (`step_aborted_over_talk`) -- with
`step_tick` every second. The replayed close is the first second, counted
from the open, at which the replayed state is not OPEN; `-` when it stays
open to the live close. `before` is the same replay with the weights at 0
and a cut renewing (843c as landed), so a close the pure clock makes in both
is not 904's.

`not_for_me` (904 (a)) is the reply's own call and cannot be replayed.
"""
from __future__ import annotations

import argparse
import bisect
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

#: `python3 -I` ignores PYTHONPATH, so the tree this file sits in is put first
#: on the path here: the replay runs THIS branch's code, not the venv's.
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / d) for d in ("brain/src", "mind/src", "body/src", "perception/src")]

from brain.social import addressing as A  # noqa: E402
from brain.social import doubt as D  # noqa: E402
from brain.social import rows as R  # noqa: E402
from brain.turn.gates import ABORTED_OVER_TALK_WHYS, GateConfig  # noqa: E402

START = "2026-12-01T20:15:00"
END = "2026-12-08T20:20:00"
SESSION = "reachy"
#: The named three: (label, open around, tolerance s).
NAMED = (("the call 12-08 20:00", "2026-12-08T20:00:22", 120.0),
         ("two-voice 12-03 22:12", "2026-12-03T22:12:00", 150.0),
         ("one-voice 12-06 03:01", "2026-12-06T03:01:00", 150.0))
NAMES = GateConfig().addressing_openers
ROBOT_NAMES = GateConfig().all_names
SPOKEN = ("spoken", "cut", "cancelled")
TICK_S = 1.0


def ep(ts) -> float | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        return float(ts)
    s = str(ts).replace("Z", "+00:00")
    try:
        return float(s)
    except ValueError:
        pass
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d.timestamp()


def iso(at: float) -> str:
    return datetime.fromtimestamp(at, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(db: str, start: str, end: str) -> dict:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    turns = [dict(r) for r in con.execute(
        "select id,ts,role,text,speaker,source,run_id,speech_outcome,spoken_ms from turns "
        "where session_id=? and ts>=? and ts<=? order by id", (SESSION, start, end))]
    ledger = []
    for r in con.execute(
            "select id,ts,json from ledger where ts>=? and ts<=? and ("
            "(json_extract(json,'$.kind')='gate' and json_extract(json,'$.session_id')=? "
            "and json_extract(json,'$.trigger')='voice') "
            "or json_extract(json,'$.event') in "
            "('body.speaker','speech_outcome_set','run_aborted','social.addressing')) "
            "order by id", (start, end, SESSION)):
        try:
            j = json.loads(r["json"])
        except (TypeError, ValueError):
            continue
        ledger.append({"at": ep(r["ts"]), **j})
    con.close()
    return {"turns": turns, "ledger": ledger}


class Week:
    def __init__(self, data: dict) -> None:
        self.turns = data["turns"]
        for t in self.turns:
            t["at"] = ep(t["ts"])
        self.gates, self.spk, self.outc, self.trans, self.aborts = [], {}, {}, [], []
        for j in data["ledger"]:
            ev = j.get("event")
            if j.get("kind") == "gate":
                self.gates.append(j)
            elif ev == "body.speaker" and j.get("run_id"):
                self.spk[j["run_id"]] = (j["at"], j.get("end_reason"))
            elif ev == "speech_outcome_set" and j.get("run_id"):
                self.outc[j["run_id"]] = j["at"]
            elif ev == R.ADDRESSING_EVENT:
                self.trans.append(j)
            elif ev == "run_aborted":
                self.aborts.append(j)
        self.gates.sort(key=lambda g: g["at"])
        self.trans.sort(key=lambda t: t["at"])
        self._match_gates()
        audio = {t.get("run_id") for t in self.turns
                 if t["role"] == "assistant" and t.get("speech_outcome") in SPOKEN}
        audio |= set(self.spk)
        self.talk_aborts = sorted(
            a["at"] for a in self.aborts
            if a.get("why") in ABORTED_OVER_TALK_WHYS
            and a.get("trigger") in (None, "voice")
            and a.get("run_id") not in audio)
        self.events = self._events()
        self.ev_at = [e[0] for e in self.events]

    def _match_gates(self) -> None:
        at = [g["at"] for g in self.gates]
        used: set[int] = set()
        for t in self.turns:
            if t["role"] != "user" or t["source"] not in ("voice", "overheard"):
                continue
            i = bisect.bisect_left(at, t["at"] - 1.5)
            best, gap = None, 1.5
            while i < len(at) and at[i] <= t["at"] + 1.5:
                g = self.gates[i]
                if i not in used and g.get("speaker") in (None, t.get("speaker")):
                    d = abs(at[i] - t["at"])
                    if d <= gap:
                        best, gap = i, d
                i += 1
            if best is not None:
                used.add(best)
                t["gate"] = self.gates[best]

    def _events(self) -> list:
        ev = []
        for t in self.turns:
            if t["role"] == "user" and t["source"] in ("voice", "overheard"):
                ev.append((t["at"], 2, "voice", t))
            elif t["role"] == "assistant":
                rid = t.get("run_id")
                end = (self.spk[rid][0] if rid in self.spk else self.outc.get(rid)
                       or t["at"] + float(t.get("spoken_ms") or 0) / 1000.0)
                oc = t.get("speech_outcome")
                start = max(t["at"] - 60.0, end - float(t.get("spoken_ms") or 0) / 1000.0)
                canned = A.not_a_reply_line(t.get("text"))
                if canned or oc not in SPOKEN:
                    ev.append((t["at"], 1, "noreply", t))
                    if canned and oc in SPOKEN:
                        ev.append((start, 1, "start", t))
                        ev.append((end, 1, "end_not_a_reply", t))
                    continue
                cut = oc in ("cut", "cancelled") or self.spk.get(rid, (0, None))[1] == "cancelled"
                ev.append((start, 1, "start", t))
                ev.append((end, 1, "end_cut" if cut else "end_reply", t))
        for at in self.talk_aborts:
            ev.append((at, 1, "aborted", None))
        ev.sort(key=lambda e: (e[0], e[1]))
        return ev

    def conversations(self) -> list[dict]:
        out, cur = [], None
        for tr in self.trans:
            to, frm = tr.get(R.ADDRESSING_TO), tr.get(R.ADDRESSING_FROM)
            if to == R.ADDRESSING_OPEN and frm != R.ADDRESSING_OPEN and cur is None:
                cur = {"open": tr["at"], "by": tr.get(R.ADDRESSING_REASON),
                       "who": tr.get(R.ADDRESSING_WHO)}
            elif cur is not None and frm == R.ADDRESSING_OPEN and to != R.ADDRESSING_OPEN:
                cur["close"], cur["why"] = tr["at"], tr.get(R.ADDRESSING_REASON)
                out.append(cur)
                cur = None
        if cur is not None:
            cur["close"], cur["why"] = None, "-"
            out.append(cur)
        return out


def replay(week: Week, conv: dict, *, level: float, after: bool) -> float | None:
    """The first second (from the open) the replayed state is not OPEN, or None."""
    t0 = conv["open"]
    t1 = conv["close"] if conv["close"] is not None else t0 + 3600.0
    s = A.step_wake(A.closed(t0), who=conv.get("who"), now=t0).state
    i = bisect.bisect_left(week.ev_at, t0)
    clock = t0
    while i < len(week.events) and week.events[i][0] <= t1:
        at, _o, kind, p = week.events[i]
        i += 1
        while clock + TICK_S < at:
            clock += TICK_S
            s = A.step_tick(s, now=clock).state
            if not s.open:
                return clock - t0
        s = A.step_tick(s, now=at).state
        if not s.open:
            return at - t0
        if kind == "voice":
            det = (p.get("gate") or {}).get("detail") or {}
            ad, fl = det.get("addressing") or {}, det.get("floor") or {}
            live_why = ad.get("why")
            in_flight = live_why == R.ADDRESSING_WHY_IN_FLIGHT
            fwhy = ad.get("question")
            spoke = fwhy == "spoke" and not in_flight
            question = fwhy == "question" and not in_flight
            fits = None if in_flight else D.fit_of(spoke or question, fwhy)
            n_present = fl.get("n_present")
            step = A.step_voice(
                s, text=p.get("text") or "", speaker=p.get("speaker"), names=NAMES,
                now=at, roster=ad.get("roster") or "fresh", in_flight=in_flight,
                dismissal_confirmed=live_why == R.ADDRESSING_BY_DISMISSAL,
                question=question, spoke=spoke, robot_names=ROBOT_NAMES,
                unmuted=bool((ad.get("unmute") or {}).get("admits")),
                gaze=bool(fl.get("gaze")),
                n_present=None if n_present is None else int(n_present),
                fits=fits, doubt_lines=level)
            s = step.state
        elif kind == "aborted":
            if after:
                s = A.step_aborted_over_talk(s, now=at, doubt_lines=level).state
        elif kind == "noreply":
            s = A.ended_without_reply(s, now=at).state
        elif kind == "start":
            s = A.step_speech_started(s, now=at, run_id=p.get("run_id")).state
        elif kind.startswith("end_"):
            line = {"end_reply": R.ADDRESSING_LINE_REPLY,
                    "end_cut": R.ADDRESSING_LINE_CUT if after else R.ADDRESSING_LINE_REPLY,
                    "end_not_a_reply": R.ADDRESSING_LINE_NOT_A_REPLY}[kind]
            s = A.step_speech_ended(s, now=at, run_id=p.get("run_id"), line=line).state
        if not s.open:
            return at - t0
    return None


def fmt(v: float | None) -> str:
    return "-" if v is None else f"{v:.0f}"


def weighted(aborted: float, unmatched: float):
    """Set the two weights on the module the tree reads them from."""
    D.ABORTED, D.UNMATCHED = float(aborted), float(unmatched)


def named_of(conv: dict) -> str:
    for label, around, tol in NAMED:
        if abs(conv["open"] - ep(around + "Z")) <= tol:
            return label
    return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--start", default=START)
    ap.add_argument("--end", default=END)
    ap.add_argument("--level", type=float, default=float(D.DOUBT_LINES))
    ap.add_argument("--sweep", default="0.25:0.5,0.35:0.25,0.35:0.5,0.5:0.5,0.35:0.75",
                    help="aborted:unmatched weight pairs for the summary")
    args = ap.parse_args(argv)
    week = Week(load(args.db, args.start, args.end))
    convs = week.conversations()
    w_abort, w_unm = D.ABORTED, D.UNMATCHED
    print(f"# 904 replay {args.start}Z..{args.end}Z level={args.level} "
          f"weights aborted={w_abort} unmatched={w_unm}; conversations={len(convs)} "
          f"his_lines={sum(1 for e in week.events if e[2] == 'voice')} "
          f"talk_aborts={len(week.talk_aborts)}")
    print("open_at\tby\tactual_close_s\tactual_why\tbefore_close\treplayed_close\tnamed")
    earlier = []
    for c in convs:
        weighted(0.0, 0.0)
        before = replay(week, c, level=args.level, after=False)
        weighted(w_abort, w_unm)
        after = replay(week, c, level=args.level, after=True)
        actual = None if c["close"] is None else c["close"] - c["open"]
        name = named_of(c)
        print(f"{iso(c['open'])}\t{c.get('by')}\t{fmt(actual)}\t{c.get('why')}\t"
              f"{fmt(before)}\t{fmt(after)}\t{name}")
        if after is not None and (before is None or after < before - 0.5):
            earlier.append((c, after, before, actual, name))
    print(f"\n# closed earlier by 904 than by 843c alone: {len(earlier)}")
    for c, after, before, actual, name in earlier:
        print(f"{iso(c['open'])}\tat {after:.0f}s\t(before "
              f"{'-' if before is None else f'{before:.0f}s'}, actual "
              f"{'-' if actual is None else f'{actual:.0f}s'})\t{name}")
    print("\n# sweep: aborted:unmatched -> the three named (replayed close s) and how "
          "many others close earlier than 843c alone")
    for pair in [p for p in args.sweep.split(",") if p.strip()]:
        a, u = (float(x) for x in pair.split(":"))
        res, n_earlier = {}, 0
        for c in convs:
            weighted(0.0, 0.0)
            before = replay(week, c, level=args.level, after=False)
            weighted(a, u)
            after = replay(week, c, level=args.level, after=True)
            name = named_of(c)
            if name:
                res[name] = after
            elif after is not None and (before is None or after < before - 0.5):
                n_earlier += 1
        named = "  ".join(f"{label}={'-' if res.get(label) is None else f'{res[label]:.0f}'}"
                          for label, _a, _t in NAMED)
        print(f"{a}:{u}\t{named}\tothers_earlier={n_earlier}")
    weighted(w_abort, w_unm)
    return 0


if __name__ == "__main__":
    sys.exit(main())
