#!/usr/bin/env python3
"""TASK 306 arm A' verification: the export's `line` is PRODUCTION's `line`.

Three checks, each of which can FAIL LOUDLY rather than print a tidy pass:

  1. `__file__` is inside this worktree -- a bare run from a worktree without
     PYTHONPATH silently imports the LIVE tree (CLAUDE.md), so the assertion is
     on the resolved path of the imported module, not on the cwd.
  2. The regex constants COPIED into select_verdict_twenty.py are byte-equal to
     `mind.taste`'s own `_TAG_RE` / `_CONTROL_RE` patterns and
     `VERDICT_MIN_CHARS`. A copy asserted by eye is not asserted.
  3. The PRODUCTION callable `mind.taste.spoken_text` is driven over all twenty
     exported rows, shaped as the store hands them (a dict with no `meta` key),
     and its return is compared byte-for-byte with the exported `line`. This is
     the check that matters: it drives the function, not a reimplementation.
     A non-zero control: the same function over a `was_silent` row and over a
     3-character row must return None, so a pass cannot be an empty instrument.
"""
from __future__ import annotations

import json
import pathlib
import sys

WT = pathlib.Path(__file__).resolve().parents[2]

import mind.taste as taste  # noqa: E402

mod = pathlib.Path(taste.__file__).resolve()
assert str(mod).startswith(str(WT) + "/"), (
    f"IMPORTED THE WRONG TREE: mind.taste is {mod}, not under {WT}")
print(f"check 1 OK: mind.taste.__file__ = {mod}")

sys.path.insert(0, str(WT / "bench" / "300"))
import select_verdict_twenty as sel  # noqa: E402

pairs = [
    ("TAG_RE", sel.TAG_RE.pattern, taste._TAG_RE.pattern),
    ("CONTROL_RE", sel.CONTROL_RE.pattern, taste._CONTROL_RE.pattern),
]
bad = [(n, a, b) for n, a, b in pairs if a != b]
for n, a, b in pairs:
    print(f"  {n}: copied {a!r} vs production {b!r} -> {'EQUAL' if a == b else 'DIFFERS'}")
assert not bad, f"COPIED CONSTANTS DIFFER FROM PRODUCTION: {bad}"
assert sel.VERDICT_MIN_CHARS == taste.VERDICT_MIN_CHARS, "VERDICT_MIN_CHARS differs"
assert sel.VERDICT_CANDIDATES == taste.VERDICT_CANDIDATES, "VERDICT_CANDIDATES differs"
#: `slug` is NOT in taste.py -- it is `mind.common.slug`, imported there (the
#: three-line citation brief 306 step 2 corrects). Asserted by DRIVING the
#: production function over the hyphen/space case the candidates turn on,
#: rather than by comparing a regex under a guessed name.
from mind.common import slug as prod_slug  # noqa: E402
for probe in ("action-figure", "Vinyl_Record", "microphone-stand", "LAMP head"):
    assert sel.slug(probe) == prod_slug(probe), (
        f"slug COPY DIFFERS on {probe!r}: {sel.slug(probe)!r} vs {prod_slug(probe)!r}")
print(f"  slug: production mind.common.slug agrees with the copy on 4 probes"
      f" (e.g. 'action-figure' -> {prod_slug('action-figure')!r})")
print(f"check 2 OK: 2 regexes byte-equal, slug driven; VERDICT_MIN_CHARS="
      f"{taste.VERDICT_MIN_CHARS}, VERDICT_CANDIDATES={taste.VERDICT_CANDIDATES}")

#: Non-zero control FIRST: the function must be able to say None, or a run of
#: twenty agreements proves nothing about the function.
assert taste.spoken_text({"text": "anything", "meta": {"was_silent": True}}) is None, \
    "control failed: was_silent did not return None"
assert taste.spoken_text({"text": "ok"}) is None, \
    "control failed: a 2-char line did not return None"
assert taste.spoken_text({"text": "[EMOTION:happy] four"}) == "four", \
    "control failed: the tag strip did not fire"
print("check 3 control OK: spoken_text returns None on was_silent and on 2 chars,"
      " and strips a tag (so a match below is a reading, not a default)")

doc = json.loads((WT / "bench" / "300" / "store-lines-verdicts.json").read_text())
items = doc["items"]
mismatch = []
for it in items:
    #: Shaped as the store's row dict: NO `meta` key, which is the whole point
    #: of results 300 section 12.1 -- `turns` has no such column.
    got = taste.spoken_text({"text": it["text_raw"]})
    if got != it["line"]:
        mismatch.append((it["id"], repr(it["line"])[:80], repr(got)[:80]))
print(f"check 3 OK: production spoken_text byte-equal on"
      f" {len(items) - len(mismatch)} of {len(items)}")
assert not mismatch, f"PRODUCTION DISAGREES WITH THE EXPORT: {mismatch}"

prod_cands = taste.verdict_candidates(
    [c for c in doc["candidates"]], {})
print(f"  verdict_candidates over the exported 26 returns {len(prod_cands)}:"
      f" first 3 {prod_cands[:3]}")
assert len(items) == 20, f"expected 20 items, got {len(items)}"
assert len({i["id"] for i in items}) == 20, "duplicate ids in the export"
print("ALL CHECKS PASSED")
