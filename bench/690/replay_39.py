"""BRIEF 690 (i): the 104 rung-4 acts of 11-15..11-29 through 690's logic.

Uncollected (`bench/`). Input: `dump-39.json` (one read-only ssh read of gx10-1,
`dump_39.py.txt`, taken 2026-11-29T05:46:54.043Z: every `social.act` at rung 4,
every words `social.l4`, `social.submit`, `speech.refused_directive` row of the
14 days, and the `runs` and `turns` rows of their runs) and `ticks.json` (the
count of `social.initiate` rows between each pressure refusal and the call that
charged it; 0 means the same tick, `ticks_query.py.txt`).

What it applies, from this tree's own code:
* (4) a want decided again in the SAME tick as its first rung-4 decision is not
  decided at all (`Gate._words_held`, `words_in_flight`);
* (2) a words call nothing was heard from, not by the model's choice
  (`l4.UNHEARD`: aborted, error, echo, dropped), no longer charges l4's
  pressure, so a pressure refusal is re-priced without it (`rows.L4_W`,
  `rows.L4_HL_S`; 158's take-up adjustment is not modelled, so a re-priced
  pressure is at or over the live one);
* (1) each terminal named by `l4.outcome_of`, the echo by its rows;
* (5) every heard line held to `l4.unspeakable` against its act's want and cause,
  a ritual's line exempt from the item check (planning's ruling).

Usage: PYTHONPATH=brain/src:mind/src:body/src:perception/src \
         python bench/690/replay_39.py bench/690/dump-39.json bench/690/ticks.json OUT.json
"""
import collections
import datetime
import json
import sys

from brain.social import l4, rows


def epoch(ts: str) -> float:
    return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def main() -> None:
    dump = json.load(open(sys.argv[1]))
    ticks = {(lo, hi): n for lo, hi, n in json.load(open(sys.argv[2]))}
    acts, l4s = dump["acts"], dump["l4"]
    echo_runs = {e[2].get("run_id") for e in dump["echo"] if e[2].get("retried") is False}

    def l4_of(act_id):
        prev = [r for r in l4s if act_id - 40 < r[0] < act_id]
        return prev[-1] if prev else None

    def outcome(row):
        """690's name for an admitted words row, from its run's terminal."""
        body = row[2]
        if not body.get("admitted"):
            return l4.OUTCOME_REFUSED
        rid = body.get("run_id") or ""
        states = [r["state"] for r in dump["runs"].get(rid, [])]
        said = next((t["text"] for t in reversed(dump["turns"].get(rid, []))
                     if t["role"] == "assistant"), "")
        return l4.outcome_of(states[-1] if states else "PENDING", said or "",
                             echoed=rid in echo_runs)[0]

    charged = [(r[2]["ts"], r[0]) for r in l4s
               if r[2].get("admitted") and outcome(r) not in l4.UNHEARD]

    def repriced(at):
        return sum(rows.L4_W[rows.L4_WORDS] * 0.5 ** ((at - ts) / rows.L4_HL_S)
                   for ts, _id in charged if ts < at)

    out, seen_in_tick = [], {}
    for act_id, ts, act in acts:
        row = l4_of(act_id)
        body = row[2] if row else {}
        rec = {"id": act_id, "ts": ts, "origin": act.get("origin"),
               "want": (act.get("want") or "")[:80], "delivered": act.get("delivered"),
               "reason_then": body.get("reason")}
        if body.get("reason") == "pressure":
            adm = [r for r in l4s if r[0] < act_id and r[2].get("admitted")]
            charger = adm[-1]
            same_tick = ticks.get((charger[0], row[0])) == 0
            charger_act = next((a for a in acts if charger[0] < a[0] < charger[0] + 40), None)
            group = charger[0] if same_tick else None
            key = (act.get("origin"), act.get("want"))
            if group is not None:
                first = seen_in_tick.setdefault(group, {})
                if charger_act is not None:
                    first.setdefault((charger_act[2].get("origin"),
                                      charger_act[2].get("want")), charger_act[0])
                if key in first:
                    rec["now"] = "not decided: the same want's words call was in flight"
                    out.append(rec)
                    continue
                first[key] = act_id
            then = outcome(charger)
            held = repriced(float(body.get("ts")))
            rec.update(charger_outcome=then, pressure_then=body.get("pressure"),
                       pressure_now=round(held, 4), strength=body.get("strength"))
            if then in l4.UNHEARD and held < float(body.get("strength") or 0.0):
                rec["now"] = ("reaches the words call: the call that held it was "
                              f"{then}, which no longer charges")
            elif then in l4.UNHEARD:
                rec["now"] = "still refused by l4's pressure (other charged calls)"
            else:
                rec["now"] = f"still refused by l4's pressure after a call that was {then}"
            out.append(rec)
            continue
        if act.get("delivered"):
            rid = (act.get("parts") or [""])[0]
            said = next((t["text"] for t in reversed(dump["turns"].get(rid, []))
                         if t["role"] == "assistant"), "")
            why = l4.unspeakable(said, note=act.get("want") or "",
                                 why=str((act.get("cause") or {}).get("why") or ""),
                                 who="id:Ryan",
                                 greeting=act.get("origin") in l4.GREETING_ORIGINS
                                 ) if act.get("origin") != "afterthought" else ""
            rec["now"] = (f"heard; the hold would now ask once more ({why})" if why
                          else "heard, and passes the checks")
            out.append(rec)
            continue
        name = outcome(row) if row else l4.OUTCOME_REFUSED
        rec["outcome"] = name
        if name in (l4.OUTCOME_SILENT, l4.OUTCOME_INSTEAD):
            rec["now"] = f"still the model's own choice ({name}), charged as before"
        elif name == l4.OUTCOME_REFUSED:
            rec["now"] = (f"refused at submit ({body.get('reason')}): kept for the next "
                          "opening, its episode charge taken back")
        elif name == l4.OUTCOME_ECHO:
            rec["now"] = "dropped unspoken (directive_echo): not charged, not raised"
        else:
            rec["now"] = f"{name}: kept for the next opening, nothing charged"
        out.append(rec)
    json.dump(out, open(sys.argv[3], "w"), indent=1)
    undelivered = [r for r in out if not r["delivered"]]
    print("acts", len(out), "delivered", sum(1 for r in out if r["delivered"]))
    print("decided now", sum(1 for r in out if not r["now"].startswith("not decided")))
    for k, v in collections.Counter(r["now"].split(":")[0].split(" (")[0]
                                    for r in undelivered).most_common():
        print(f"  {v:3d}  {k}")
    for k, v in collections.Counter(r["now"] for r in out if r["delivered"]).most_common():
        print(f"  heard {v:3d}  {k}")


if __name__ == "__main__":
    main()
