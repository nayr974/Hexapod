"""BRIEF 904: replay every open conversation of 7 days through the tree's
doubt and renewal logic, before (843c as landed) and after (904's weights and
the cut that no longer renews). READ ONLY: the store is opened `mode=ro`;
nothing is written, no turn goes to any session, no engine is called.
Numbers only: no turn text is printed.

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
        python3 -I bench/904/replay_openness.py <db> [--start ...] [--end ...] \\
        [--level N]

ANCHORED ON THE LIVE GATE (second version, after the first run's baseline
closed conversations live kept open). A CONVERSATION is a live
`social.addressing` transition to `open` and the next one out of it (its
actual close). Everything the live gate closed on by its clock -- the
window run out (`unanswered`, `silence`), a departure, decay, the mute, a
dismissal -- and every renewal this script cannot see (an absent room
deferring the window, a speaking mark, audio of another session) is taken
as live: the replay never closes a conversation by its own clock. It closes
one only where the doubt or the renewal logic under test does:

* DOUBT: his lines are fed to `step_voice` inside OPEN with the gate row's
  own reading (speaker, room count, gaze, unmute, the floor's `why`, and
  843c's own `doubt_moved` where the row has it), and -- after only -- a
  voice run aborted before any audio over talk to `step_aborted_over_talk`.
  A close at the level is the replayed close, why `doubt`.
* CUT (after, and only with `cut_renews` false -- a sweep dimension; the
  tree renews on a cut, as 843b, since this replay closed the 12-03 22:12
  talk by it): a reply cut off no longer renews. The replay keeps two
  bases, every reply's end (what live renewed on) and only the ends of
  replies heard through; while the second lags, the window would have run
  out at `heard + REPLY_WINDOW_S` -- but only where live's own base was
  still inside its window then (`all + REPLY_WINDOW_S` later), since past
  that something unseen kept live open and would have kept this open too.
  Why `cut`.

`before` is the same replay with both weights 0 and the cut renewing: 843c
alone. It differs from the actual close only by a doubt close, and each
such row says whether 843c was live then (`843c_live`: the gate's rows
carried a doubt from that time on) -- before it was, a doubt close is 843c's
effect, not a fault of the replay.

`not_for_me` (904 (a)) is the reply's own call and cannot be replayed.
"""
from __future__ import annotations

import argparse
import bisect
import json
import sqlite3
import sys
from collections import Counter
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
CALL, TWO, ONE = "the call 12-08 20:00", "two-voice 12-03 22:12", "one-voice 12-06 03:01"
NAMED = ((CALL, "2026-12-08T20:00:22", 120.0),
         (TWO, "2026-12-03T22:12:00", 150.0),
         (ONE, "2026-12-06T03:01:00", 150.0))
#: The bar: the call closes inside this many seconds of its open.
CALL_BY_S = 120.0
NAMES = GateConfig().addressing_openers
ROBOT_NAMES = GateConfig().all_names
SPOKEN = ("spoken", "cut", "cancelled")
W = A.REPLY_WINDOW_S
#: `doubt_moved` words that are a fit reading (843c's own, off the row).
MOVED_FIT = {D.MOVED_UNFITTING: False, D.MOVED_FITS: True}

_UNMATCHED = D.unmatched


def unmatched_nobody(speaker, n_present) -> bool:
    """Sweep variant: only nobody in view (`n_present` 0)."""
    return n_present is not None and n_present <= 0


#: Sweep variants of "a voice matched to nobody in view".
UNMATCHED_MODES = {"unbound": _UNMATCHED, "nobody": unmatched_nobody}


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


def fmt(v: float | None) -> str:
    return "-" if v is None else f"{v:.0f}"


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
    level = None
    try:
        row = con.execute("select value from knobs where key=?",
                          (D.DOUBT_LINES_KNOB,)).fetchone()
        if row is not None and row[0] is not None:
            level = min(D.DOUBT_LINES_MAX, max(D.DOUBT_LINES_MIN, float(row[0])))
    except (sqlite3.Error, TypeError, ValueError):
        level = None
    con.close()
    return {"turns": turns, "ledger": ledger, "level": level}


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
        #: 843c live from the first gate row that carries a doubt.
        self.doubt_live_at = next(
            (g["at"] for g in self.gates
             if "doubt" in (((g.get("detail") or {}).get("addressing")) or {})), None)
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

    def last_end_before(self, at: float) -> float | None:
        i = bisect.bisect_left(self.ev_at, at) - 1
        while i >= 0:
            e = self.events[i]
            if e[2] in ("end_reply", "end_cut"):
                return e[0]
            i -= 1
        return None


def _voice(s: A.Addressing, p: dict, at: float, level: float) -> A.Step:
    det = (p.get("gate") or {}).get("detail") or {}
    ad, fl = det.get("addressing") or {}, det.get("floor") or {}
    live_why = ad.get("why")
    in_flight = live_why == R.ADDRESSING_WHY_IN_FLIGHT
    fwhy = ad.get("question")
    spoke = fwhy == "spoke" and not in_flight
    question = fwhy == "question" and not in_flight
    fits = None if in_flight else D.fit_of(spoke or question, fwhy)
    moved = ad.get("doubt_moved")
    if not in_flight and moved in MOVED_FIT:
        fits = MOVED_FIT[moved]
    n_present = fl.get("n_present")
    return A.step_voice(
        s, text=p.get("text") or "", speaker=p.get("speaker"), names=NAMES,
        now=at, roster=ad.get("roster") or "fresh", in_flight=in_flight,
        dismissal_confirmed=live_why == R.ADDRESSING_BY_DISMISSAL,
        question=question, spoke=spoke, robot_names=ROBOT_NAMES,
        unmuted=bool((ad.get("unmute") or {}).get("admits")),
        gaze=bool(fl.get("gaze")),
        n_present=None if n_present is None else int(n_present),
        fits=fits, doubt_lines=level)


def replay(week: Week, conv: dict, *, level: float, after: bool,
           cut_renews: bool = True) -> tuple:
    """(second from the open, why, doubt) of the replayed close, or
    (None, None, peak doubt) when it stays open to the live close."""
    t0 = conv["open"]
    t1 = conv["close"] if conv["close"] is not None else t0 + 3600.0
    s = A.step_wake(A.closed(t0), who=conv.get("who"), now=t0).state
    base_all = base_heard = week.last_end_before(t0)
    speaking = False
    peak = 0.0
    cuts = after and not cut_renews
    i = bisect.bisect_left(week.ev_at, t0)
    while i < len(week.events) and week.events[i][0] < t1:
        at, _o, kind, p = week.events[i]
        i += 1
        if (cuts and not speaking and base_heard is not None and base_all is not None
                and base_all > base_heard):
            due = base_heard + W
            if due < at and due < base_all + W and due >= t0:
                return due - t0, "cut", s.doubt
        if kind == "voice":
            step = _voice(s, p, at, level)
        elif kind == "aborted":
            if not after:
                continue
            step = A.step_aborted_over_talk(s, now=at, doubt_lines=level)
        elif kind == "start":
            speaking = True
            continue
        elif kind == "end_reply":
            speaking = False
            base_all = base_heard = at
            continue
        elif kind == "end_cut":
            speaking = False
            base_all = at
            if not cuts:
                base_heard = at
            continue
        else:
            if kind == "end_not_a_reply":
                speaking = False
            continue
        s = step.state
        peak = max(peak, s.doubt)
        if not s.open:
            return at - t0, "doubt", s.doubt
    if (cuts and not speaking and base_heard is not None and base_all is not None
            and base_all > base_heard):
        due = base_heard + W
        if t0 <= due < t1 and due < base_all + W:
            return due - t0, "cut", s.doubt
    return None, None, peak


def weighted(aborted: float, unmatched: float, mode: str = "unbound"):
    """Set the weights (and the unmatched reading) on the module the tree
    reads them from, at call time."""
    D.ABORTED, D.UNMATCHED = float(aborted), float(unmatched)
    D.unmatched = UNMATCHED_MODES[mode]


def named_of(conv: dict) -> str:
    for label, around, tol in NAMED:
        if abs(conv["open"] - ep(around + "Z")) <= tol:
            return label
    return ""


def features(week: Week, conv: dict) -> str:
    """Counts only: his lines by voice kind and room count, the floor's fit,
    aborts over talk, replies heard and cut."""
    t0 = conv["open"]
    t1 = conv["close"] if conv["close"] is not None else t0 + 3600.0
    c: Counter = Counter()
    for at, _o, kind, p in week.events[bisect.bisect_left(week.ev_at, t0):]:
        if at >= t1:
            break
        if kind == "voice":
            det = (p.get("gate") or {}).get("detail") or {}
            spk = str(p.get("speaker") or "")
            who = "id" if spk.startswith("id:") else ("tag" if spk else "none")
            n = (det.get("floor") or {}).get("n_present")
            c[f"line:{who}:n{n}"] += 1
            c[f"floor:{(det.get('addressing') or {}).get('question')}"] += 1
            if (det.get("floor") or {}).get("gaze"):
                c["gaze"] += 1
        elif kind in ("aborted", "end_reply", "end_cut", "noreply"):
            c[kind] += 1
    return " ".join(f"{k}={v}" for k, v in sorted(c.items()))


def run_all(week: Week, convs: list[dict], level: float, a: float, u: float,
            mode: str, cut_renews: bool = True) -> list[tuple]:
    out = []
    for c in convs:
        weighted(0.0, 0.0, "unbound")
        before = replay(week, c, level=level, after=False)
        weighted(a, u, mode)
        after = replay(week, c, level=level, after=True, cut_renews=cut_renews)
        out.append((c, before, after, named_of(c)))
    return out


def verdict(rows: list[tuple]) -> tuple[dict, list]:
    named, earlier = {}, []
    for c, before, after, name in rows:
        if name:
            named[name] = (after[0], after[1], c)
        elif after[0] is not None and (before[0] is None or after[0] < before[0] - 0.5):
            earlier.append((c, after, before))
    return named, earlier


def passes(named: dict) -> bool:
    call = named.get(CALL)
    return (call is not None and call[0] is not None and call[0] <= CALL_BY_S
            and all(named.get(n) is not None and named[n][0] is None for n in (TWO, ONE)))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--start", default=START)
    ap.add_argument("--end", default=END)
    ap.add_argument("--level", type=float, default=None,
                    help="the doubt level; default the store's knob row, else 4")
    args = ap.parse_args(argv)
    data = load(args.db, args.start, args.end)
    level = args.level if args.level is not None else float(
        data["level"] if data["level"] is not None else D.DOUBT_LINES)
    week = Week(data)
    convs = week.conversations()
    w_abort, w_unm = D.ABORTED, D.UNMATCHED
    print(f"# 904 replay (live-anchored) {args.start}Z..{args.end}Z level={level} "
          f"(knob row {data['level']}) weights aborted={w_abort} unmatched={w_unm}; "
          f"conversations={len(convs)} "
          f"his_lines={sum(1 for e in week.events if e[2] == 'voice')} "
          f"talk_aborts={len(week.talk_aborts)} 843c_live_from="
          f"{'-' if week.doubt_live_at is None else iso(week.doubt_live_at)}")
    print("open_at\tby\tactual_close_s\tactual_why\tbefore_close\tbefore_why\t"
          "replayed_close\treplayed_why\tfidelity\tnamed")
    rows = run_all(week, convs, level, w_abort, w_unm, "unbound")
    mism = 0
    for c, before, after, name in rows:
        actual = None if c["close"] is None else c["close"] - c["open"]
        if before[0] is None:
            fid = "ok"
        elif week.doubt_live_at is None or c["open"] < week.doubt_live_at:
            fid = "843c_not_live"
        else:
            fid = "MISMATCH"
            mism += 1
        print(f"{iso(c['open'])}\t{c.get('by')}\t{fmt(actual)}\t{c.get('why')}\t"
              f"{fmt(before[0])}\t{before[1] or '-'}\t{fmt(after[0])}\t{after[1] or '-'}\t"
              f"{fid}\t{name}")
    print(f"\n# fidelity: before_close is the actual close on every row but a doubt "
          f"close; MISMATCH (843c live, live did not close it by doubt) = {mism}")
    named, earlier = verdict(rows)
    print(f"\n# closed earlier by 904 than by 843c alone: {len(earlier)}")
    for c, after, before in earlier:
        actual = None if c["close"] is None else c["close"] - c["open"]
        print(f"{iso(c['open'])}\tat {fmt(after[0])}s by {after[1]} (doubt "
              f"{after[2]:.2f})\t(before {fmt(before[0])}, actual {fmt(actual)} "
              f"{c.get('why')})")
    print("\n# the named three: counts")
    for label, _a, _t in NAMED:
        hit = named.get(label)
        print(f"{label}\t{'-' if hit is None else features(week, hit[2])}")
    print("\n# sweep: cut_renews mode aborted:unmatched -> the named three "
          "(replayed close s, why), others closed earlier than 843c alone, PASS = call <= "
          f"{CALL_BY_S:.0f}s and both talks open to their end")
    passing = []
    for cut_renews in (True, False):
        for mode in ("unbound", "nobody"):
            for a in (0.0, 0.2, 0.25, 0.35, 0.5, 0.75):
                for u in (0.0, 0.05, 0.1, 0.15, 0.25, 0.35, 0.5):
                    named, earlier = verdict(
                        run_all(week, convs, level, a, u, mode, cut_renews))
                    cells = "  ".join(
                        f"{lab}={fmt(named[lab][0]) if lab in named else '?'}"
                        f"{'/' + named[lab][1] if lab in named and named[lab][1] else ''}"
                        for lab, _x, _y in NAMED)
                    ok = passes(named)
                    print(f"{str(cut_renews).lower()} {mode} {a}:{u}\t{cells}\t"
                          f"others_earlier={len(earlier)}\t{'PASS' if ok else 'fail'}")
                    if ok:
                        passing.append((len(earlier), named[CALL][0], cut_renews, mode,
                                        a, u, earlier))
    passing.sort(key=lambda p: (p[0], p[1]))
    print(f"\n# passing sets, fewest others closed earlier first: {len(passing)}")
    for n, call_s, cut_renews, mode, a, u, earlier in passing[:8]:
        names = ", ".join(f"{iso(c['open'])}@{fmt(af[0])}/{af[1]}" for c, af, _b in earlier)
        print(f"cut_renews={str(cut_renews).lower()} {mode} {a}:{u}\tcall={fmt(call_s)}\t"
              f"others={n}\t{names}")
    weighted(w_abort, w_unm, "unbound")
    return 0


if __name__ == "__main__":
    sys.exit(main())
