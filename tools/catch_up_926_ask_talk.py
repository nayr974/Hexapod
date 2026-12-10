#!/usr/bin/env python3
"""Brief 926 (d): t55029's talk, set right by rows. Nothing is deleted.

personality.md 4 (the ask), audit row 4.2. Before 926 the talk on an ask was
matched against his words already placed on it, so a greeting placed once
("Morning, robot.") pulled the ask into every greeting, and his question
back was dropped from the ask's list (859d's `his_words` refuses a question).
Live 12-09: t55029 held "Morning, robot.", "John." and "I'm not talking to
you ..." among his words on it, and the 17:28Z exchange (turns 59418-59421:
"Any new thoughts on the name?", the Runa offer, "Still ruin, huh?", "Is
Runa the, the one that also means moon?") was not on it.

What it writes, in ONE `cas_update` of `mind.asked`:
* each of his words on the ask whose text begins with one of `OFF_TEXTS` is
  marked `off_subject: true` (`mind.asked.OFF_SUBJECT`), with `marked_by`;
  the word stays on the row;
* each of HIS turns in `TURNS` (his own channel, not a greeting) is placed on
  the ask's list (`mind.asked.talk_words`, `add_his`), and `talk_at` moves to
  the newest of them when that is later. The robot's lines in the range are
  NOT written: the reply's block reads them from `turns` (`heard_on`) by
  their `speech_outcome`, and the dry run prints them.
Ledger rows: one `asked.off_subject` per word marked and one `asked.talk`
per turn placed, each with `by: catch_up_926`.

IDEMPOTENT: a word already marked and a turn already on the list are left;
a second run writes nothing and says so.

--dry-run opens the store READ-ONLY (`Store.open_read_only`) and prints what
it would write. Without it the write is REFUSED while `brain.service` is
active (`systemctl --user is-active`: the brain holds `mind.asked` and would
write over it); run it with the brain stopped.

USAGE
    tools/catch_up_926_ask_talk.py --dry-run [--db PATH]
    tools/catch_up_926_ask_talk.py [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
IDENT = "t55029"
BY = "catch_up_926"
BRAIN_UNIT = "brain.service"
EV_OFF = "asked.off_subject"
#: His words on t55029 that are not on its subject (the starts of each).
OFF_TEXTS = ("Morning, robot.", "John.", "I'm not talking to you")
#: The 17:28Z exchange.
TURNS = (59418, 59419, 59420, 59421)


def _norm(text: object) -> str:
    return " ".join(str(text or "").split()).lower()


def plan(item: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What the run would write on `item` (t55029) from `rows` (the turns in
    `TURNS`): `{off: [his words to mark], place: [{turn, at, text}],
    robot: [{turn, outcome, text}]}`. PURE."""
    from mind import asked

    off = [dict(h) for h in item.get(asked.HIS) or ()
           if isinstance(h, Mapping) and not h.get(asked.OFF_SUBJECT)
           and any(_norm(h.get("text")).startswith(_norm(t)) for t in OFF_TEXTS)]
    have = {asked.as_int(h.get("turn")) for h in item.get(asked.HIS) or ()
            if isinstance(h, Mapping)}
    place, robot = [], []
    for r in sorted(rows, key=lambda r: asked.as_int(r.get("id"))):
        if r.get("role") == "assistant":
            robot.append({"turn": asked.as_int(r.get("id")),
                          "outcome": r.get("speech_outcome"),
                          "text": " ".join(str(r.get("text") or "").split())})
            continue
        got = asked.talk_words(r)
        if got is not None and got["turn"] not in have:
            place.append(got)
    return {"off": off, "place": place, "robot": robot}


def apply_plan(item: dict[str, Any], made: Mapping[str, Any], *, now: float) -> None:
    """`plan`'s writes onto `item`. PURE but for `item`."""
    from mind import asked

    marks = {(asked.as_int(h.get("turn")), h.get("text")) for h in made["off"]}
    for h in item.get(asked.HIS) or ():
        if isinstance(h, dict) and (asked.as_int(h.get("turn")), h.get("text")) in marks:
            h[asked.OFF_SUBJECT] = True
            h["marked_by"] = BY
            h["marked_at"] = round(float(now), 3)
    asked.add_his(item, made["place"])
    newest = max((float(p["at"]) for p in made["place"]), default=0.0)
    if newest > float(asked.as_float(item.get(asked.TALK_AT))):
        item[asked.TALK_AT] = round(newest, 3)


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def run(db: str, *, dry_run: bool, now: float) -> dict[str, Any]:
    from brain.store import Store
    from mind.common import cas_update

    from mind import asked

    if dry_run:
        with Store.open_read_only(db) as store:
            item = asked.by_key(store, asked.KEY_PREFIX + IDENT)
            if item is None:
                raise SystemExit(f"refused: asked.{IDENT} is not held")
            rows = [dict(r) for r in store.query("turns", where={"id": list(TURNS)})]
            made = plan(item, rows)
        return {"dry_run": True, "id": IDENT, "state": item.get("state"), **made}
    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds mind.asked and would write over this")
    with Store.open(db) as store:
        rows = [dict(r) for r in store.query("turns", where={"id": list(TURNS)})]
        done: dict[str, Any] = {}

        def op(state: dict[str, Any]) -> None:
            done.clear()
            item = asked.find(state, IDENT)
            if item is None:
                return
            made = plan(item, rows)
            apply_plan(item, made, now=now)
            done.update(made)

        wrote = cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
        if wrote is None or not done:
            raise SystemExit(f"refused: asked.{IDENT} is not held, or the row did not write")
        for h in done["off"]:
            asked._ledger(store, {"event": EV_OFF, "id": IDENT, "turn": h.get("turn"),
                                  "text": h.get("text"), "by": BY})
        for p in done["place"]:
            asked._ledger(store, {"event": asked.EV_TALK, "id": IDENT, "turn": p["turn"],
                                  "run_id": "", "by": BY})
    return {"dry_run": False, "id": IDENT, "marked": len(done["off"]),
            "placed": len(done["place"]), **done}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.db, dry_run=args.dry_run, now=time.time()), indent=1,
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
