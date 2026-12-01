"""BRIEF 720's bench: render each dumped reply's camera lines with THIS tree's code.

Run once under the pre-720 tree (an archive of a1f1e9665) and once under 720's, so the
two arms are each tree's own `blocks.render_room` and noticed line over the same rows.
REBUILT, NOT THE LIVE BYTES: `state.room_now` is put back from the rows -- the gist
perception.log printed in the 180 s before (its own stamp), the newest emitted event's
`doing` as the steady state (stamped with that event, CONFIRMED: the fold's confirmation
is on no row), Ryan as the one person, no roster lines -- and the scene events are the
emitted rows of the 200 s before. The noticed line: pre-720, the line the live request
carried, its source read from its thought's cites; 720, `pick_noticed` over that one
thought (made after the previous reply, so the fresh branch). A harness, not a test.

Usage: prompts.py DUMP.json OUT.json
"""
import json
import sys

from brain.context import blocks
from mind.common import epoch, iso


def source_of(n):
    cites = n.get("cites") or []
    return "his words" if any((c or {}).get("table") == "turns" for c in cites) else "camera"


def main():
    dump = json.load(open(sys.argv[1]))
    out = {}
    new = hasattr(blocks, "riding_events")
    for it in dump["items"]:
        t = float(epoch(it["ts"]))
        ev = sorted(it["events"], key=lambda e: e["json"]["ts"])
        room = {"ts": iso(t - 1.0), "camera_ok": True, "people": 1, "unknowns": 0,
                "names": ["Ryan"]}
        if it.get("gist"):
            room["gist"] = {"text": it["gist"][1], "ts": it["gist"][0]}
        if ev and ev[-1]["json"].get("doing"):
            room["doing"] = {"text": ev[-1]["json"]["doing"], "ts": ev[-1]["json"]["ts"],
                             "confirmed": True}
        text = blocks.render_room(room, (), now=t, events=list(reversed(ev)))
        n = it.get("noticed")
        line = ""
        if n and n.get("text"):
            entry = {"text": n["text"], "strength": n.get("strength") or 5,
                     "ledger_id": n.get("ledger_id"), "kind": "notice",
                     "at": float(epoch(n.get("thought_ts") or it["ts"])),
                     "source": source_of(n)}
            if new:
                picked = blocks.pick_noticed({**entry, "recent": [entry]}, now=t,
                                             last_turn_at=entry["at"] - 1.0)
                line = blocks.noticed_line(picked) if picked else ""
            else:
                line = blocks.noticed_line(entry)
        out[str(it["turn"])] = {"room": text, "noticed": line}
    json.dump(out, open(sys.argv[2], "w"))
    print(len(out), "new" if new else "old")


if __name__ == "__main__":
    main()
