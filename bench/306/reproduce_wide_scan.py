"""Brief 306's DEFECT, reproduced as a measurement on whichever code is loaded.

The permanent tests in `tests/rules/test_taste_verdicts.py` pin the FIXED
behaviour; against the pre-306 code most of them fail with `TypeError: tick()
got an unexpected keyword argument 'session_id'`, which proves the signature
changed and says nothing about the defect. The defect is the scan's WIDTH, and
this script measures it: the same five rows, the same stub classifier, the call
shape each tree accepts, and a count of how many lines the scan handed to the
classifier.

It runs on both trees and prints which one it is on, so the two numbers can be
read side by side (CLAUDE.md: "A fix's test REPRODUCES THE DEFECT ON THE
PRE-FIX CODE"; "an unchanged red after a fix is first 'which tree ran'").

The DB is a temp file named for the task, never `hexapod.db`: gx10-2 has no
brain store. Nothing is spoken, played or unmuted and no service is dialled --
the classifier is a local stub.

Run:  PYTHONPATH=<four src dirs> uv run python bench/306/reproduce_wide_scan.py
"""

from __future__ import annotations

import inspect
import pathlib
import sys
import tempfile

from brain.store import Store

import mind.taste as taste

LINE = "I really love the blue mug on this desk, it is the best one"
#: Identical in shape to the test fixture's five rows, in the same seed order.
FIVE = (
    ("cut", "cut", 900, "reachy"),
    ("zero_ms", "spoken", 0, "reachy"),
    ("bench", "spoken", 1200, "bench306-not-the-robot"),
    ("null_outcome", None, None, "reachy"),
    ("voiced", "spoken", 1200, "reachy"),
)


def stub_classify(text, candidates):
    """A verdict for EVERY line, so the mint count counts what the scan READ."""
    stub_classify.seen.append(text)
    return taste.Verdict(target="blue mug", polarity=1, sincere=True,
                         kind="topic", answer="likes")


stub_classify.seen = []


def main() -> int:
    tree = str(pathlib.Path(__file__).resolve().parents[2])
    assert str(pathlib.Path(taste.__file__).resolve()).startswith(tree), taste.__file__
    print(f"tree:               {tree}")
    print(f"mind.taste.__file__ {taste.__file__}")

    params = inspect.signature(taste.tick).parameters
    fixed = "session_id" in params
    print(f"tick() signature:   ({', '.join(params)})")
    print(f"CODE UNDER TEST:    {'POST-306 (narrow scan)' if fixed else 'PRE-306 (wide scan)'}")
    print(f"`voiced_where`:     {'present' if hasattr(taste, 'voiced_where') else 'ABSENT'}")

    with tempfile.TemporaryDirectory() as tmp:
        with Store.open(pathlib.Path(tmp) / "taste306-repro.db") as store:
            ids = {}
            for label, outcome, ms, session in FIVE:
                turn_id = store.append(
                    "turns",
                    {"session_id": session, "role": "assistant", "text": LINE},
                    writer="bench306")
                if outcome is not None:
                    store.set_speech_outcome(turn_id, outcome=outcome, spoken_ms=ms,
                                             chunks=3, writer="bench306")
                ids[label] = turn_id
            print(f"\nseeded, ascending: {ids}")

            #: Every one of the five is an assistant turn carrying the same
            #: line -- which is ALL the pre-306 `where` selected on.
            wide = store.query("turns", where={"role": "assistant", "id": {">": 0}})
            print(f"rows the PRE-306 `where` selects: {len(wide)} "
                  f"(ids {[r['id'] for r in wide]})")

            now = 1_757_270_000.0
            kwargs = {"classify": stub_classify, "objects": ["blue mug"]}
            if fixed:
                kwargs["session_id"] = "reachy"
            summary = taste.tick(store, now, **kwargs)

            minted = {k: v for k, v in (taste.load(store).get("targets") or {}).items()}
            evidence = minted.get("blue mug", {}).get("evidence", [])
            shadow = [r["json"]["id"] for r in
                      store.query("ledger", where={"source": "taste"}, order="id asc")
                      if r["json"].get("event") == "verdict_shadow"]

            print(f"\nLINES SHOWN TO THE CLASSIFIER: {len(stub_classify.seen)}")
            print(f"summary scanned/minted/dropped: "
                  f"{summary['scanned']}/{summary['minted']}/{summary['dropped']}")
            print(f"charges minted:                 {sorted(minted)}")
            print(f"evidence turn ids:              {evidence}")
            print(f"shadow ledger turn ids:         {shadow}")
            print(f"cursor:                         {summary['cursor']} "
                  f"(voiced row is {ids['voiced']})")

            expected = 1 if fixed else 5
            verdict = "OK" if len(stub_classify.seen) == expected else "UNEXPECTED"
            print(f"\n{verdict}: this tree showed the classifier "
                  f"{len(stub_classify.seen)} of the 5 rows; "
                  f"{'only the voiced one' if fixed else 'every assistant turn, voiced or not'}.")
            if not fixed:
                print("THE DEFECT: four of the five were never voiced in the robot's "
                      "own conversation, and all five were mined.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
