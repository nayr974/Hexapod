"""BRIEF 632's measurement: `mind.engagement` replayed over his stored turns.

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \
      python bench/632/replay_engagement.py dump OUT.json [--from 2026-11-17 --to 2026-11-26]
    PYTHONPATH=... python bench/632/replay_engagement.py replay OUT.json REPORT.json

`dump` is ONE `ssh ryan@192.168.88.1 'timeout 120 python3 -'` over gx10-1's
store, `mode=ro` and `query_only`, by indexed reads: the live session's
(`reachy`) turns in the window (`turns_ts`: his `voice`/`web` rows, the
`social`/`presence` rows whose replies it volunteered, every assistant row;
bench sessions are other session ids and are never read), the `tool_call`
rows (`ledger_source_event_id`), 628's `mood.exchange` rows, and the speech
rungs (4, 5) each `social.initiate` occasion weighed (its chosen and its best
refusal, `choice_of`'s fields). `replay` folds the turns through THIS tree's
`mind.engagement.fold_rows` in id order, a quarter-hour of the day before as
warm-up, and reports per day: the stretches above one half with the turns
that built them, how many of those were built mostly by commands or
acknowledgements, and the occasions whose speech rung was refused and would
have cleared at the level then (`would_clear`), beside what it volunteered.
"""
import argparse
import json
import pathlib
import subprocess
import sys

REMOTE = r'''
import json, sqlite3, sys
a = {"from": sys.argv[1], "to": sys.argv[2]}
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
c.execute("PRAGMA query_only=1")
out = {"now": c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]}
cols = "id, ts, role, source, text, speaker, run_id, speech_outcome, spoken_ms, session_id"
try:
    c.execute("select superseded_by from turns limit 0"); cols += ", superseded_by"
except Exception: pass
q = ("select " + cols + " from turns where ts >= ? and ts < ? and session_id = 'reachy' "
     "and (role = 'assistant' or source in ('voice','web','social','presence')) order by id")
names = [x.strip() for x in cols.split(",")]
out["turns"] = [dict(zip(names, r)) for r in c.execute(q, (a["from"], a["to"]))]
q = ("select id, ts, json from ledger where source = ? and json_extract(json, '$.event') = ? "
     "and ts >= ? and ts < ? order by id")
def rows(src, ev):
    return [(i, ts, json.loads(j)) for i, ts, j in c.execute(q, (src, ev, a["from"], a["to"]))]
out["tools"] = [{"run_id": j.get("run_id"), "family": j.get("family"), "name": j.get("name")}
                for _i, _t, j in rows("gateway", "tool_call")]
out["exchanges"] = [{"id": i, "ts": t, "json": j} for i, t, j in rows("mood", "mood.exchange")]
keep = ("rung", "value", "want", "floor", "dampers", "damper_why", "welcome", "why", "held_by",
        "origin", "source", "subject")
occ = []
for i, t, j in rows("social", "social.initiate"):
    for tag in ("chosen", "passed_over"):
        x = j.get(tag)
        if isinstance(x, dict) and x.get("rung") in (4, 5):
            occ.append({"id": i, "ts": t, "tag": tag, "opening": j.get("opening"),
                        "occasion": j.get("occasion"), **{k: x.get(k) for k in keep}})
out["occasions"] = occ
acts = []
for i, t, j in rows("social", "social.act"):
    if j.get("rung") in (4, 5) and j.get("delivered"):
        acts.append({"id": i, "ts": t, "origin": j.get("origin"), "kind": j.get("kind")})
out["acts"] = acts
json.dump(out, sys.stdout)
'''


def dump(args) -> None:
    proc = subprocess.run(
        ["ssh", "ryan@192.168.88.1", f"timeout 120 python3 - {args.frm} {args.to}"],
        input=REMOTE,
        capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout)
    data["window"] = {"from": args.frm, "to": args.to}
    pathlib.Path(args.out).write_text(json.dumps(data))
    print("dumped", len(data["turns"]), "turns,", len(data["tools"]), "tool calls,",
          len(data["occasions"]), "speech-rung weighings at", data["now"])


def would_clear(o: dict, level: float) -> bool:
    """A refused speech rung at the level: the his-turn damper and the floor
    times `bar_factor` (the gate's terms; the gain is taken as 0)."""
    from mind import engagement

    f = engagement.bar_factor(level)
    h = engagement.his_turn_factor(level)
    want, floor = float(o.get("want") or 0.0), float(o.get("floor") or 0.0)
    if o.get("damper_why") == "his_turn":
        #: The damper's cut returns to the drive: value + pressure - dampers x h.
        want = max(0.0, want) + float(o.get("dampers") or 0.0) * (1.0 - h)
        if o.get("why") == "no_drive":
            #: `want` read 0 at the clamp: the drive's true sign is unknown.
            want = float(o.get("value") or 0.0) - float(o.get("dampers") or 0.0) * h
    elif o.get("why") == "no_drive":
        return False
    w = float(o.get("welcome") or 0.5)
    floor *= f
    return want > floor and want * w > floor * (1.0 - w)


def replay(args) -> None:
    from mind.common import epoch

    from mind import engagement

    data = json.loads(pathlib.Path(args.dump).read_text())
    fams: dict[str, list[str]] = {}
    for t in data["tools"]:
        fams.setdefault(str(t.get("run_id") or ""), []).append(str(t.get("family") or ""))
    turns = data["turns"]
    state = engagement.fresh()
    timeline = []  # (epoch, level, who, move, turn)
    exchanges = sorted(data["exchanges"], key=lambda r: r["id"])
    ex_i = 0
    for t in turns:
        at = epoch(t["ts"])
        while ex_i < len(exchanges) and epoch(exchanges[ex_i]["ts"]) <= at:
            body = exchanges[ex_i]["json"]
            if body.get("outcome") == "appraised":
                m = engagement.refine(state, run_ids=[str(x) for x in body.get("run_ids") or ()],
                                      landed=str(body.get("landed") or ""),
                                      strength=int(body.get("strength") or 0),
                                      now=epoch(exchanges[ex_i]["ts"]))
                if m:
                    timeline.append((epoch(exchanges[ex_i]["ts"]), m, None))
            ex_i += 1
        moves = engagement.fold_rows(state, [t], families=fams, now=at + 1e6)
        for m in moves:
            timeline.append((epoch(m["ts"]), m, t))
    # stretches above one half
    days: dict[str, dict] = {}
    stretch = None
    stretches = []
    for _at, m, _t in timeline:
        if m["level"] >= 0.5 and stretch is None:
            stretch = {"start": m["ts"], "who": m["who"], "peak": m["level"], "built": []}
        if stretch is not None:
            stretch["peak"] = max(stretch["peak"], m["level"])
            if m["level"] < 0.5 and m["move"] in ("miss", "zero", "spend"):
                stretch["end"] = m["ts"]
                stretches.append(stretch)
                stretch = None
    if stretch is not None:
        stretches.append(stretch)
    # the turns that built each stretch: the rises in the 3 minutes before it passed one half
    rises = [(at, m, t) for at, m, t in timeline if m["move"] == "rise" and t]
    for s in stretches:
        s0 = epoch(s["start"])
        built = [(m, t) for at, m, t in rises if s0 - 180 <= at <= s0]
        s["built"] = [{"ts": t["ts"], "text": t["text"], "why": m["why"], "delta": m["delta"],
                       "command_or_ack": (not engagement.contentful(t["text"])) or
                       engagement.is_command(t["text"], fams.get(str(t.get("run_id") or ""), ()))}
                      for m, t in built]
        acks = sum(b["command_or_ack"] for b in s["built"])
        s["mostly_commands_or_acks"] = acks * 2 > len(s["built"])
        days.setdefault(s["start"][:10], {"stretches": []})["stretches"].append(s)
    # level at a time: the last move before it, decayed
    import bisect
    stamps = [at for at, _m, _t in timeline]

    def level_at(at: float) -> float:
        i = bisect.bisect_right(stamps, at) - 1
        if i < 0:
            return 0.0
        m = timeline[i][1]
        return engagement.decayed({"level": m["level"], "at": timeline[i][0], "trace": 0.0,
                                   "momentum": 0.0}, at)["level"]

    for o in data["occasions"]:
        d = days.setdefault(o["ts"][:10], {"stretches": []})
        d.setdefault("occasions_weighed", 0)
        d["occasions_weighed"] += 1
        if o["tag"] != "passed_over":
            continue
        lv = level_at(epoch(o["ts"]))
        if lv > 0 and would_clear(o, lv):
            d.setdefault("would_have_spoken", []).append(
                {"ts": o["ts"], "level": round(lv, 3), "origin": o.get("origin"),
                 "source": o.get("source"), "subject": o.get("subject"), "value": o.get("value"),
                 "want": o.get("want"), "floor": o.get("floor"), "why": o.get("why"),
                 "damper_why": o.get("damper_why")})
    for a in data["acts"]:
        d = days.setdefault(a["ts"][:10], {"stretches": []})
        d["volunteered"] = d.get("volunteered", 0) + 1
    his = [t for t in turns if t["role"] == "user" and t.get("source") in ("voice", "web")]
    for t in his:
        d = days.setdefault(t["ts"][:10], {"stretches": []})
        d["his_turns"] = d.get("his_turns", 0) + 1
    report = {"window": data.get("window"), "dumped_at": data.get("now"),
              "ruling": "(a): his-turn damper x (1 - level), floor x (1 - 0.5 level)",
              "figures": {k: getattr(engagement, k) for k in (
                  "HALF_LIFE_S", "BASE_RISE", "MOMENTUM_HL_S", "TRACE_HL_S", "MISS_SHARE",
                  "SPEND_SHARE", "BAR_CUT", "ANSWER_WINDOW_S", "ABSENT_S")},
              "moves": {k: sum(1 for _a, m, _t in timeline if m["move"] == k)
                        for k in engagement.MOVES},
              "days": dict(sorted(days.items()))}
    for d in report["days"].values():
        d["summary"] = {"his_turns": d.get("his_turns", 0),
                        "stretches_over_half": len(d["stretches"]),
                        "built_mostly_by_commands_or_acks": sum(
                            s["mostly_commands_or_acks"] for s in d["stretches"]),
                        "volunteered": d.get("volunteered", 0),
                        "would_have_spoken": len(d.get("would_have_spoken", [])),
                        "more_than_doubled": len(d.get("would_have_spoken", []))
                        > d.get("volunteered", 0)}
    pathlib.Path(args.report).write_text(json.dumps(report, indent=1))
    for day, d in report["days"].items():
        print(day, d["summary"])
    print("moves", report["moves"])


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("out")
    d.add_argument("--from", dest="frm", default="2026-11-16T23:45:00Z")
    d.add_argument("--to", default="2026-11-26T00:00:00Z")
    r = sub.add_parser("replay")
    r.add_argument("dump")
    r.add_argument("report")
    args = ap.parse_args()
    {"dump": dump, "replay": replay}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
