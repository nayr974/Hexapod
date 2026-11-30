"""BRIEF 697 B (4): the subconscious's CONNECT passes of 2026-11-25..27 (697 A's
days, 12:00Z to 12:00Z) replayed with c4581b2ef's prompt (`old`) and this
tree's (`new`, the connect's BAD example added). Uncollected (bench/). Tier B
at priority 10 (`call.tier_b`), user `bench-697b-connect-<arm>`, the pass's own
schema, temperature and token bound; nothing is written on gx10-1.

THE INPUT IS RECONSTRUCTED, the same for both arms, from the pulled rows
(the live pass stored no prompt): WHAT YOU WANT NOW -- the want it met and the
wants the day's other connects met (lines rebuilt as `build_wants` writes them,
matched by `want_id`); YOUR DAY SO FAR -- the six thoughts before it, each with
its first cited event; WHAT JUST CHANGED -- its cited rows through this tree's
`classify_ledger`/`classify_turn`, HERE "Ryan", his cited turns under HE SAID.
No image and no SEEN line (a pass that looked had one): a property of the
replay, both arms.

Usage: connect.py PULL.json.gz OLD_PROMPTS.json OUT.jsonl --arm old|new
"""
import argparse
import gzip
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from call import LowMemory, tier_b  # noqa: E402

from brain.mind_loop import subconscious as sc  # noqa: E402
from mind.common import epoch  # noqa: E402

A, B = "2026-11-25T12:00:00", "2026-11-28T12:00:00"


def want_lines(state):
    out = {}
    for key, row in state.items():
        if key.startswith("curiosity.") and isinstance(row, dict):
            q = row.get("question") or key
            out[sc.want_id("q", key)] = f"question: {q}"
            out[sc.want_id("p", key)] = f"topic: {q}"
    g = state.get("mind.goals") or {}
    for goal in [*(g.get("goals") or []), *(g.get("archived") or [])]:
        step = str(goal.get("next_step") or "").strip()
        out[sc.want_id("g", str(goal.get("id") or ""))] = (
            f"goal: {goal.get('title') or goal.get('id')}" + (f" (next: {step})" if step else ""))
    for row in ((state.get("mind.intentions") or {}).get("intentions") or []):
        if isinstance(row, dict):
            on = (row.get("trigger") or {}).get("on") or "the moment comes"
            out[sc.want_id("n", str(row.get("id") or ""))] = f"intention: when {on}, {row.get('do')}"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pull")
    ap.add_argument("old")
    ap.add_argument("out")
    ap.add_argument("--arm", required=True, choices=("old", "new"))
    a = ap.parse_args()
    pull = json.load(gzip.open(a.pull))
    system = json.load(open(a.old))["subconscious"] if a.arm == "old" else sc.load_prompt("prompts")
    lines = want_lines(pull["state"])
    turns = {int(t["id"]): t for t in pull["turns"]}
    cited = pull["cited"]
    thoughts = sorted(pull["thoughts"], key=lambda r: r["id"])

    def events_of(r, now):
        evs = []
        for c in (r["json"].get("cites") or []):
            if c.get("table") == "ledger" and str(c["id"]) in cited:
                e = sc.classify_ledger(cited[str(c["id"])], now=now)
            elif c.get("table") == "turns" and int(c["id"]) in turns:
                e = sc.classify_turn(turns[int(c["id"])], now=now)
            else:
                e = None
            if e is not None:
                evs.append(e)
        return evs

    connects = [r for r in thoughts if r["json"].get("kind") == "connect" and A <= r["ts"] < B]
    out = open(a.out, "w")
    for r in connects:
        now = epoch(r["ts"])
        met = str(r["json"].get("meets") or "")
        near = [str(x["json"].get("meets") or "") for x in connects
                if abs(epoch(x["ts"]) - now) <= 6 * 3600]
        ids = sorted({w for w in [met, *near] if w in lines})[:sc.WANTS_MAX]
        wants = [{"id": w, "line": lines[w]} for w in ids]
        before = [x for x in thoughts if x["id"] < r["id"] and x["json"].get("kind") != "nothing"][-6:]
        stream = []
        for x in before:
            ev = events_of(x, epoch(x["ts"]))
            stream.append({"changed": ev[0].text if ev else "", "kind": x["json"].get("kind"),
                           "strength": x["json"].get("strength"),
                           "thought": x["json"].get("thought")})
        evs = events_of(r, now)
        said = [f"[t{t}] just now: {turns[int(t)]['text']}" for t in (r["json"].get("turn_ids") or [])
                if int(t) in turns]
        fresh = sc.render_fresh(evs, room="", here=["Ryan"], turns=said)
        user = "\n\n".join([sc.render_wants(wants), sc.render_stream([], stream), fresh]) \
            + sc.USER_SUFFIX
        rec = {"arm": a.arm, "thought_id": r["id"], "ts": r["ts"],
               "live": r["json"].get("thought"), "live_meets": met,
               "met_line": lines.get(met, ""), "frame": r["json"].get("frame"),
               "events": [e.text for e in evs]}
        try:
            text = tier_b([{"role": "system", "content": system},
                           {"role": "user", "content": user}],
                          user=f"bench-697b-connect-{a.arm}", schema=sc.schema(),
                          schema_name="subconscious", max_tokens=sc.MAX_TOKENS)
            reply, err = json.loads(text), ""
        except LowMemory as exc:
            rec["error"] = f"stopped: {exc}"
            out.write(json.dumps(rec) + "\n")
            break
        except Exception as exc:  # noqa: BLE001 - recorded, not retried
            reply, err = None, repr(exc)[:200]
        reply = reply or {}
        rec.update(reply=reply, error=err,
                   minted=reply.get("kind") == "connect" and reply.get("meets") in ids
                   and bool(str(reply.get("thought") or "").strip()))
        out.write(json.dumps(rec) + "\n")
        out.flush()
    out.close()


if __name__ == "__main__":
    main()
