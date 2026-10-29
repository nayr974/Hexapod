#!/usr/bin/env python3
"""BRIEF 306 ARM A': the SAME interleaved control, against the NEW twenty.

Arm A' answered `neither` 54 and `unclear` 6 over twenty lines SCREENED FOR a
verdict, nine of which gx10-1 named in advance as plainly voicing a liking or
disliking (results 300 section 14). That is a reading about the CLASSIFIER
rather than about the sample -- but only if the question could have answered
`likes`/`dislikes` on this run, on this service, at these state lengths.
CLAUDE.md: "a 'never' is checked against a case built to succeed", and "a
bench control is INTERLEAVED; n under 40 is a difference only against an
interleaved control".

`bench/300/make_controls.py` does exactly this for section 12's twenty, but
hardcodes its input and output. Its THREE CONTROL SENTENCES AND ITS CARRIER
RULE ARE IMPORTED HERE, NOT RETYPED, so the control is the same instrument
pointed at the new treatment set and a divergence cannot hide in a copy.

Controls are CONSTRUCTED and labelled so everywhere. No accuracy claim is made
from three sentences; they establish only that a minting answer was REACHABLE
in this pass.

    PYTHONPATH=<four src dirs> uv run python bench/306/make_controls_verdicts.py
"""
from __future__ import annotations

import importlib.util
import json
import pathlib

SRC = pathlib.Path("bench/300/store-lines-verdicts.json")
OUT = pathlib.Path("bench/306/control-lines-verdicts.json")
DONOR = pathlib.Path("bench/300/make_controls.py")


def _donor():
    """`bench/300/make_controls.py` is not importable by name (`bench/` is not a
    package and carries no `__init__`), so it is loaded from its path -- and
    only for its constants. Its `main()` is never called: it would rewrite
    `bench/300/control-lines.json`, which is section 13.3's record."""
    spec = importlib.util.spec_from_file_location("_mc300", DONOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    donor = _donor()
    src = json.loads(SRC.read_text())
    candidates = src["candidates"]
    #: The donor's carrier rule, applied to THIS export's first line: the first
    #: 1,100 characters of the robot's own words. The donor's own carrier came
    #: from line 2898, which is not in this draw.
    carrier = src["items"][0]["line"][:1100].strip()

    controls = []
    for n, (kind, sentence) in enumerate(donor.VERDICTS, start=1):
        controls.append({
            "id": 960000 + n * 2 - 1, "kind": f"{kind}-short",
            "line": sentence, "candidates": candidates,
            "control_of": n, "cell": "short",
        })
        controls.append({
            "id": 960000 + n * 2, "kind": f"{kind}-long",
            "line": f"{carrier} {sentence}", "candidates": candidates,
            "control_of": n, "cell": "long",
        })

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
        "what": "BRIEF 306 arm A': the twenty VERDICT-BEARING lines "
                "INTERLEAVED with the same three constructed verdict controls "
                "in two length cells each",
        "treatment_population": src["predicate"],
        "treatment_screen": src["screen"],
        "control_is": "CONSTRUCTED, not the robot's verdicts; establishes "
                      "that a minting answer is reachable on this service at "
                      "these state lengths. No accuracy claim is made from it.",
        "control_sentences_source": "imported from bench/300/make_controls.py "
                                    "VERDICTS, not retyped",
        "carrier": "the first 1,100 chars of this export's first line "
                   f"(id {store[0]['id']}), identical in all three long cells",
        "carrier_chars": len(carrier),
        "candidates": candidates,
        "candidates_source": "bench/300/store-lines-verdicts.json, unchanged",
        "n_store": len(store), "n_control": len(controls),
        "items": items,
    }
    OUT.write_text(json.dumps(payload, indent=1))
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)), "ids must be unique for by_id"
    assert len(donor.VERDICTS) == 3, donor.VERDICTS
    print(f"wrote {OUT} items={len(items)} "
          f"(store={len(store)}, control={len(controls)}) "
          f"carrier_chars={len(carrier)} "
          f"chars short/long: "
          f"{[len(i['line']) for i in controls if i['cell']=='short']} / "
          f"{[len(i['line']) for i in controls if i['cell']=='long']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
