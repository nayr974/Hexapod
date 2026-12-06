"""BRIEFS 843 / 843b: replay his real lines through the addressing rule of
the tree this file sits in. READ ONLY: the rows are streamed from gx10-1's
store opened `mode=ro` over ssh and held in memory; nothing is written to
any store, no turn goes to any session, and no engine is called (the rule
is deterministic code).

    python bench/843/replay_his_lines.py              # both populations
    python bench/843/replay_his_lines.py --live-history

THE TWO POPULATIONS:

* his real conversations: every `voice` turn of his on session `reachy`
  admitted live (`turns.source = 'voice'`) from `--start` to `--end`,
  without the game hour, that belongs to an EXCHANGE: the robot answered it
  with a reply (spoken, cut or cancelled; not a canned line) and he spoke
  again within `REPLY_WINDOW_S` of that reply's audio end (845's
  `line_end`); both lines of every such link are in. 745 lines for
  2026-11-29T17:11:51Z to 2026-12-06T17:11:51Z.
* the game hour: every voice turn admitted live 2026-12-06 02:36:00Z to
  03:36:59Z (387).

HOW THE RULE IS DRIVEN: `addressing` and `question_floor.floor` are pure;
the script feeds them the facts the gate read, from rows. His lines
(`step_voice`, with the gate row's room word, roster, gaze, unmute and the
floor recomputed over the session as the replay leaves it), the robot's
lines (`step_speech_started` / `step_speech_ended` at the audio's start and
end from `body.speaker` / `speech_outcome_set`, `line` reply / cut /
not_a_reply; `ended_without_reply` for a canned, silent or empty run), the
openers and closes the live gate logged that no row here can re-derive
(`social.addressing` arrival / remark / wake / departure / decay / mute),
and `step_tick` before every event. By default a refused line gets no
reply (the counterfactual: its reply is dropped and it is `overheard` in
the floor's history); `--live-history` keeps the record as it was.

THE CLOCK: by default the window closes on the pure clock (`step_tick` at
every event, the room read present). The live gate's ticks close it later
whenever the room read empty (`step_tick`'s absence path defers the
`unanswered` close), so `--live-closes` takes the live gate's own
`unanswered` / `silence` closes instead; the truth for a line refused
`overheard` on the pure clock lies between the two.

KNOWN LIMITS: the subject lexicon and the people it knows are today's rows
(`mind.goals`, `mind.interests`, `mind.people`, the labelled person rows),
not each day's; `own_line`'s subject is the robot line's own words; the
mute is read only where the gate row recorded `muted`.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "brain/src"), str(ROOT / "mind/src"), str(ROOT / "body/src")]

from brain.social import addressing as A  # noqa: E402
from brain.social import question_floor as Q  # noqa: E402
from brain.social import rows as R  # noqa: E402
from brain.turn.gates import ROOM_NAME_ONLY, GateConfig  # noqa: E402

from mind import subject  # noqa: E402

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
SSH = ["ssh", "ryan@192.168.88.1"]
GAME = ("2026-12-06T02:36:00", "2026-12-06T03:36:59")
NAMES = GateConfig().addressing_openers
ROBOT_NAMES = GateConfig().all_names
CANNED_OUTCOMES = ("spoken", "cut", "cancelled")


def query(sql: str) -> list[dict]:
    """One read-only query on gx10-1's store, rows as dicts."""
    cmd = [*SSH, f"sqlite3 -json '{DB}' \"{sql}\""]
    out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
    return json.loads(out) if out.strip() else []


def ep(ts) -> float | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        return float(ts)
    s = str(ts).replace("Z", "+00:00")
    try:
        return float(s)
    except ValueError:
        return datetime.fromisoformat(s).timestamp()


def load(since: str) -> dict:
    turns = query(
        "select id,ts,session_id,role,text,speaker,speaker_epoch,source,run_id,"
        "speech_outcome,spoken_ms from turns where session_id='reachy' "
        f"and ts>='{since}' order by id")
    ledger = query(
        f"select id,ts,source,json from ledger where ts>='{since}' and ("
        "(source='gateway' and json_extract(json,'\\$.kind')='gate' "
        "and json_extract(json,'\\$.session_id')='reachy' "
        "and json_extract(json,'\\$.trigger')='voice') "
        "or (source='gateway' and json_extract(json,'\\$.event') in "
        "('body.speaker','speech_outcome_set')) "
        "or json_extract(json,'\\$.event')='social.addressing' "
        "or (source='route' and json_extract(json,'\\$.event')='mind.inner_life.armed' "
        "and json_extract(json,'\\$.trigger')='conversation_ended')) order by id")
    state = {r["key"]: json.loads(r["json"]) for r in query(
        "select key,json from state where key in ('mind.goals','mind.interests','mind.people')")}
    labelled = query("select key,label from entities where kind='person' and label>''")
    return {"turns": turns, "ledger": ledger, "state": state, "labelled": labelled}


class Replay:
    def __init__(self, data: dict, *, counterfactual: bool, live_closes: bool = False,
                 doubt_lines: float | None = None) -> None:
        from brain.social import known_names

        self.cf = counterfactual
        self.live_closes = live_closes
        #: 843c: the doubt level (None: doubt off, 843b alone).
        self.doubt_lines = doubt_lines
        st = data["state"]
        self.lex = subject.lexicon_from(st.get("mind.goals"), st.get("mind.interests"))
        self.known = known_names.from_rows(
            labelled=[r for r in data["labelled"] if not str(r["key"]).startswith("tr:")],
            people=st.get("mind.people"), robot_names=NAMES)
        self.turns = data["turns"]
        for t in self.turns:
            t["at"] = ep(t["ts"])
        self.gates, self.spk, self.outc, self.ended, self.trans = [], {}, {}, [], []
        for r in data["ledger"]:
            j = json.loads(r["json"])
            at = ep(r["ts"])
            if j.get("kind") == "gate":
                self.gates.append({"at": at, **j})
            elif j.get("event") == "body.speaker" and j.get("run_id"):
                self.spk[j["run_id"]] = (at, j.get("end_reason"))
            elif j.get("event") == "speech_outcome_set" and j.get("run_id"):
                self.outc[j["run_id"]] = at
            elif j.get("event") == "social.addressing":
                self.trans.append({"at": at, **j})
            elif j.get("event") == "mind.inner_life.armed":
                self.ended.append(ep(j.get("at")) or at)
        self.ended.sort()
        self.gates.sort(key=lambda g: g["at"])
        self._match_gates()
        self.prompt_of: dict[str, dict] = {}
        for t in self.turns:
            if t["role"] == "user" and t.get("run_id"):
                self.prompt_of.setdefault(t["run_id"], t)
        self.refused: set[int] = set()
        self.verdict: dict[int, dict] = {}

    def _match_gates(self) -> None:
        """Each of his lines to its gate row: the nearest within 1.5 s, one
        each (`mind.becoming`'s 853 join)."""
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

    def line_end(self, row: dict) -> float:
        """845's `line_end`: the Pi's drain, else the gateway's outcome row,
        else the row's own sum."""
        rid = row.get("run_id")
        if rid in self.spk:
            return self.spk[rid][0]
        if rid in self.outc:
            return self.outc[rid]
        return row["at"] + max(0.0, float(row.get("spoken_ms") or 0) / 1000.0)

    def _events(self) -> list:
        ev = []
        for t in self.turns:
            if t["role"] == "user" and t["source"] in ("voice", "overheard"):
                ev.append((t["at"], 2, "voice", t))
            elif t["role"] == "assistant":
                end = self.line_end(t)
                t["end"] = end
                t["prompt"] = self.prompt_of.get(t.get("run_id"))
                oc = t.get("speech_outcome")
                start = max(t["at"] - 60.0, end - float(t.get("spoken_ms") or 0) / 1000.0)
                if A.not_a_reply_line(t.get("text")) or oc not in CANNED_OUTCOMES:
                    ev.append((t["at"], 1, "noreply", t))
                    if A.not_a_reply_line(t.get("text")) and oc in CANNED_OUTCOMES:
                        ev.append((start, 1, "start", t))
                        ev.append((end, 1, "end_not_a_reply", t))
                    continue
                cut = oc in ("cut", "cancelled") or self.spk.get(
                    t.get("run_id"), (0, None))[1] == "cancelled"
                ev.append((start, 1, "start", t))
                ev.append((end, 1, "end_cut" if cut else "end_reply", t))
        for tr in self.trans:
            closes = ("unanswered", "silence") if self.live_closes else ()
            if tr.get("reason") in ("arrival", "remark", "wake", "departure", "decay", "mute",
                                    *closes):
                ev.append((tr["at"], 0, "live_" + tr["reason"], tr))
        ev.sort(key=lambda e: (e[0], e[1]))
        return ev

    def _floor_rows(self, before_id: int) -> list[dict]:
        out = []
        for t in self.turns:
            if t["id"] >= before_id:
                break
            if t["role"] == "assistant":
                p = t.get("prompt")
                if self.cf and p is not None and p["id"] in self.refused:
                    continue
            elif t["role"] == "user" and t["source"] in ("voice", "overheard") and self.cf:
                v = self.verdict.get(t["id"])
                if v is not None:
                    out.append({**t, "source": "voice" if v["admit"] else "overheard"})
                    continue
            out.append(t)
        return out[-Q.SCAN:]

    def _floor(self, t: dict, now: float):
        rows = self._floor_rows(t["id"])
        asked = next((r for r in reversed(rows) if Q._robots_line(r)), None)
        age, ended = None, []
        if asked is not None:
            age = now - asked["end"]
            i = bisect.bisect_right(self.ended, asked["at"])
            ended = [e for e in self.ended[i:] if e <= now][:200]
        det = (t.get("gate") or {}).get("detail") or {}
        n_present = int((det.get("floor") or {}).get("n_present") or 1)
        muted = (det.get("addressing") or {}).get("question") == Q.WHY_MUTED
        return Q.floor(rows, text=t.get("text") or "", speaker=t.get("speaker"),
                       speaker_epoch=t.get("speaker_epoch"), n_present=n_present,
                       muted=muted, ended=ended, about=None, lexicon=self.lex,
                       age_s=age), asked

    def _doubt_inputs(self, fopen: bool, fwhy: str, in_flight: bool) -> dict:
        """843c's two inputs, only where the tree has doubt and it is on."""
        if self.doubt_lines is None:
            return {}
        from brain.social import doubt

        return {"fits": None if in_flight else doubt.fit_of(fopen, fwhy),
                "doubt_lines": self.doubt_lines}

    def run(self, start_at: float) -> None:
        S = A.closed(None)
        for at, _o, kind, p in self._events():
            if at < start_at - 3600:
                continue
            if not self.live_closes:
                S = A.step_tick(S, now=at).state
            if kind == "voice":
                det = (p.get("gate") or {}).get("detail") or {}
                ad, fl = det.get("addressing") or {}, det.get("floor") or {}
                live_why = ad.get("why")
                in_flight = live_why == R.ADDRESSING_WHY_IN_FLIGHT
                (fopen, fwhy, _d), asked = self._floor(p, at)
                floor_why = fwhy if (fopen and not in_flight) else None
                before = S
                step = A.step_voice(
                    S, text=p.get("text") or "", speaker=p.get("speaker"), names=NAMES,
                    now=at, roster=ad.get("roster") or "fresh", in_flight=in_flight,
                    dismissal_confirmed=live_why == R.ADDRESSING_BY_DISMISSAL,
                    question=floor_why is not None and floor_why != Q.WHY_SPOKE,
                    spoke=floor_why == Q.WHY_SPOKE,
                    nobody=ad.get("room") in ROOM_NAME_ONLY, robot_names=ROBOT_NAMES,
                    unmuted=bool((ad.get("unmute") or {}).get("admits")),
                    gaze=bool(fl.get("gaze")), known_names=self.known,
                    n_present=fl.get("n_present"),
                    **self._doubt_inputs(fopen, fwhy, in_flight))
                S = step.state
                if not step.admit:
                    self.refused.add(p["id"])
                self.verdict[p["id"]] = {
                    "admit": step.admit, "why": step.why, "from": before.state,
                    "floor": fwhy, "asked": (asked or {}).get("text"),
                    "asked_ts": (asked or {}).get("ts"),
                    "doubt": getattr(step.state, "doubt", None),
                    "moved": getattr(step, "doubt_moved", None)}
                continue
            pr = p.get("prompt") if kind in (
                "start", "end_reply", "end_cut", "end_not_a_reply", "noreply") else None
            if self.cf and pr is not None and pr["id"] in self.refused:
                continue
            rid = p.get("run_id")
            if kind == "noreply":
                S = A.ended_without_reply(S, now=at).state
            elif kind == "start":
                his = pr is not None and pr["source"] in ("voice", "overheard", "web")
                if not his and S.open and not A.not_a_reply_line(p.get("text")):
                    S = A.step_robot_spoke(S, who=None, now=at).state
                S = A.step_speech_started(S, now=at, run_id=rid).state
            elif kind.startswith("end_"):
                line = {"end_reply": R.ADDRESSING_LINE_REPLY, "end_cut": R.ADDRESSING_LINE_CUT,
                        "end_not_a_reply": R.ADDRESSING_LINE_NOT_A_REPLY}[kind]
                S = A.step_speech_ended(S, now=at, run_id=rid, line=line).state
            elif kind == "live_arrival":
                S = A.step_arrival(S, who=p.get("who"), now=at).state
            elif kind == "live_remark" and not S.open:
                S = A.step_robot_spoke(S, who=p.get("who"), now=at).state
            elif kind == "live_wake":
                S = A.step_wake(S, who=p.get("who"), now=at).state
            elif kind in ("live_departure", "live_decay", "live_mute", "live_unanswered",
                          "live_silence"):
                if S.state != R.ADDRESSING_CLOSED:
                    S = A._close(S, now=at, reason=kind[5:]).state


def exchange_lines(rp: Replay, start: str, end: str) -> list[dict]:
    """His live-admitted voice lines in an exchange with the robot (the
    module docstring's definition), the game hour left out."""
    his = [t for t in rp.turns if t["role"] == "user" and t["source"] == "voice"]
    reply: dict[str, dict] = {}
    for t in rp.turns:
        if t["role"] == "assistant" and t.get("run_id"):
            reply.setdefault(t["run_id"], t)
    members: set[int] = set()
    for i, a in enumerate(his):
        r = reply.get(a.get("run_id"))
        if (r is None or r.get("speech_outcome") not in CANNED_OUTCOMES
                or A.not_a_reply_line(r.get("text"))):
            continue
        nxt = next((b for b in his[i + 1:] if b["id"] > r["id"]), None)
        if nxt is not None and nxt["at"] - rp.line_end(r) <= A.REPLY_WINDOW_S:
            members.update((a["id"], nxt["id"]))
    return [t for t in his if start <= t["ts"] < end
            and not (GAME[0] <= t["ts"] < GAME[1]) and t["id"] in members]


def report(rp: Replay, args: argparse.Namespace, *, quiet: bool = False) -> dict:
    """The two populations' counts; every refusal of his in words unless
    `quiet`, and every doubt close on his real set with its lines."""
    pop = exchange_lines(rp, args.start, args.end)
    refused = [t for t in pop if not rp.verdict[t["id"]]["admit"]]
    game = [t for t in rp.turns if t["role"] == "user" and t["source"] == "voice"
            and GAME[0] <= t["ts"] < GAME[1]]
    admitted = [t for t in game if rp.verdict[t["id"]]["admit"]]
    closes = [t for t in pop if rp.verdict[t["id"]]["why"] == "doubt"]
    print(f"his exchange lines {len(pop)}: admitted {len(pop) - len(refused)}, "
          f"refused {len(refused)}")
    print("refused by why:", dict(collections.Counter(
        rp.verdict[t["id"]]["why"] for t in refused)))
    if not quiet:
        for t in refused:
            v = rp.verdict[t["id"]]
            print(f"  {t['ts'][:19]}Z {v['why']}: robot {str(v['asked'] or '')[:90]!r} "
                  f"-> him {t['text']!r}")
    print(f"doubt closes on his real set: {len(closes)}")
    order = {t["id"]: i for i, t in enumerate(pop)}
    for t in closes:
        i = order[t["id"]]
        run = [u for u in pop[max(0, i - 3):i + 1]]
        print(f"  CLOSED {t['ts'][:19]}Z after robot "
              f"{str(rp.verdict[t['id']]['asked'] or '')[:80]!r}:")
        for u in run:
            v = rp.verdict[u["id"]]
            print(f"    {u['ts'][11:19]} [{v['why']}, floor {v['floor']}, "
                  f"doubt {v['doubt']}] {u['text']!r}")
    print(f"game hour {len(game)}: admitted {len(admitted)}")
    print("game hour admitted by why:", dict(collections.Counter(
        rp.verdict[t["id"]]["why"] for t in admitted)))
    return {"refused": len(refused), "closes": len(closes), "game": len(admitted)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2026-11-29T17:11:51")
    ap.add_argument("--end", default="2026-12-06T17:11:51")
    ap.add_argument("--live-history", action="store_true")
    ap.add_argument("--live-closes", action="store_true",
                    help="close the window where the live gate's clock closed it "
                         "(`unanswered` / `silence` rows), not on the pure clock")
    ap.add_argument("--doubt-lines", type=float, default=None,
                    help="843c: the doubt level (omit: doubt off)")
    ap.add_argument("--levels", default=None,
                    help="843c: a comma list of levels, each run on both clocks")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    data = load("2026-11-29T15:00")
    if args.levels:
        table = []
        for lvl in [float(x) for x in args.levels.split(",")]:
            for live in (False, True):
                print(f"== level {lvl:g}, {'live' if live else 'strict'} clock")
                rp = Replay(json.loads(json.dumps(data)), counterfactual=not args.live_history,
                            live_closes=live, doubt_lines=lvl)
                rp.run(ep(args.start + "Z"))
                table.append((lvl, "live" if live else "strict", report(rp, args, quiet=True)))
        print("level clock refused doubt-closes game-admitted")
        for lvl, clock, r in table:
            print(f"{lvl:g} {clock} {r['refused']} {r['closes']} {r['game']}")
        return
    rp = Replay(data, counterfactual=not args.live_history, live_closes=args.live_closes,
                doubt_lines=args.doubt_lines)
    rp.run(ep(args.start + "Z"))
    report(rp, args, quiet=args.quiet)


if __name__ == "__main__":
    main()
