#!/usr/bin/env python3
"""TASK 300 ARM A: the interleaved control file -- a case built to SUCCEED.

Arm A's twenty came back `neither` 60 of 60. Two explanations are
indistinguishable from that run alone: (a) the twenty voice no verdict, so
`neither` is CORRECT, or (b) a long state dilutes the verdict and the
question answers `neither` whatever the line says -- arm B's twelve passes
were measured at ~150 state chars, the twenty at 354 to 2,005.

So: three verdict sentences the question MUST answer `likes`/`dislikes`,
each in two cells differing ONLY by carrier length, INTERLEAVED with the
twenty store lines in one pass so treatment and control share the run
(CLAUDE.md: "a bench control is INTERLEAVED; n under 40 is a difference only
against an interleaved control"). The carrier is the robot's OWN words -- the
first 1,100 characters of store line 2898 -- so the long cell is the register
the production miner will actually hand the question, not filler.

The control lines are CONSTRUCTED and labelled `control-short` /
`control-long` everywhere. They are not the robot's verdicts and no accuracy
claim is made from them: they establish only that a non-`neither` answer was
REACHABLE on this state shape.

    PYTHONPATH=<four src dirs> uv run python bench/300/make_controls.py
"""
from __future__ import annotations

import json
import pathlib

SRC = pathlib.Path("bench/300/store-lines.json")
OUT = pathlib.Path("bench/300/control-lines.json")

#: Each on one of the three candidates `resolve_target` resolves over the
#: twenty (results 300 section 12.3), so a minting answer would carry a target
#: and the whole path is exercised, not just the question.
VERDICTS = [
    ("control-likes", "I have decided I love that vinyl record. "
     "Of everything on that shelf it is the one I would keep."),
    ("control-dislikes", "I do not like that microphone stand at all. "
     "It is ugly and it is always in my way, and I would be glad to see it gone."),
    ("control-likes", "The action figure is my favourite thing in this room. "
     "I like looking at it more than anything else here."),
]


def main() -> int:
    src = json.loads(SRC.read_text())
    candidates = src["candidates"]
    carrier = src["items"][0]["line"][:1100].strip()

    controls = []
    for n, (kind, sentence) in enumerate(VERDICTS, start=1):
        controls.append({
            "id": 900000 + n * 2 - 1, "kind": f"{kind}-short",
            "line": sentence, "candidates": candidates,
            "control_of": n, "cell": "short",
        })
        controls.append({
            "id": 900000 + n * 2, "kind": f"{kind}-long",
            #: The SAME sentence, last, after the robot's own carrier: a
            #: verdict at the END of a long utterance is the hard case and the
            #: common one (the robot answers at length and concludes).
            "line": f"{carrier} {sentence}", "candidates": candidates,
            "control_of": n, "cell": "long",
        })

    #: Interleaved: a control pair after every seventh store line, so the two
    #: populations are spread through one pass rather than run back to back.
    items: list[dict] = []
    store = list(src["items"])
    queue = list(controls)
    for index, item in enumerate(store):
        items.append(item)
        if (index + 1) % 7 == 0 and queue:
            items.append(queue.pop(0))
            items.append(queue.pop(0))
    items.extend(queue)

    payload = {
        "what": "TASK 300 arm A: the twenty INTERLEAVED with three "
                "constructed verdict controls in two length cells each",
        "treatment_population": src["predicate"],
        "control_is": "CONSTRUCTED, not the robot's verdicts; establishes "
                      "that a non-neither answer is reachable at this state "
                      "length. No accuracy claim is made from it.",
        "carrier": "the first 1,100 chars of store line 2898 (the robot's own "
                   "words), identical in all three long cells",
        "carrier_chars": len(carrier),
        "candidates": candidates,
        "candidates_source": "bench/300/store-lines.json, unchanged",
        "n_store": len(store), "n_control": len(controls),
        "items": items,
    }
    OUT.write_text(json.dumps(payload, indent=1))
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)), "ids must be unique for by_id"
    print(f"wrote {OUT} items={len(items)} "
          f"(store={len(store)}, control={len(controls)}) "
          f"chars short/long: "
          f"{[len(i['line']) for i in controls if i['cell']=='short']} / "
          f"{[len(i['line']) for i in controls if i['cell']=='long']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
