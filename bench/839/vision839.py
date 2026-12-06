"""Brief 839 (2) and (3): 787's A4 arms and 802's G1 on the bench engine
(127.0.0.1:18404, F8 or N4), through 787's own code, unchanged but for:

  - the rows go to bench/839/raw/ (ids and text only, `bakeoff.ROW_FIELDS`);
  - the arm names carry the build: F8off / F8low / N4off / N4low, G1-f8 / G1-n4;
  - every request carries `seed: 839` (both builds alike);
  - an item's `paths` is its MIDDLE frame only (the one frame the gist read
    sends: `A0.answer` takes `paths[len // 2]`), so only those frames are
    copied from gx10-1.

  BENCH839_SCRATCH=<mode-700 dir> python -I bench/839/vision839.py run f8|n4 off|low
  BENCH839_SCRATCH=<mode-700 dir> python -I bench/839/vision839.py gestures f8|n4

The scratch holds (from fetch839.py): data/store_rows.json (the frozen
sample, his newest label per clip, the `yardstick.gesture` rows), frames/<day>/
(the 120 middle frames) and gframes/<S2>/ (frames.jsonl and the G1 frames).
Thinking off is `chat_template_kwargs.enable_thinking: false` at 81 tokens; low
is `reasoning_effort: low` at 2048 (787's settings). The arms run under
benchguard with planning's 30-min bound (arms787.Starter).
"""
from __future__ import annotations

import os
import pathlib
import sys

D = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(D))
import common839 as C  # noqa: E402

os.environ["BENCH787_SCRATCH"] = str(C.SCR)
os.environ.setdefault("BENCH_WATCH", "ssh")
sys.path.insert(0, str(C.REPO / "bench/787"))
import arms787 as A  # noqa: E402

A.RAW = C.RAW
A.GRAW = C.RAW
A.WINDOWS = C.RAW / "windows.jsonl"
C.RAW.mkdir(exist_ok=True)

_chat = A.chat


def chat_seeded(guard, base, body, key="", timeout=180.0):
    assert base == C.BENCH_BASE, base  # the bench engine only, never the live Tier B
    return _chat(guard, base, {**body, "seed": C.SEED}, key=key, timeout=timeout)


A.chat = chat_seeded

_items = A.items


def middle_items():
    out = []
    for it in _items():
        k = len(it["paths"]) // 2
        out.append({**it, "paths": [it["paths"][k]]})
    return out


A.items = middle_items


class F8off(A.A4off):
    pass


class F8low(A.A4low):
    pass


class N4off(A.A4off):
    pass


class N4low(A.A4low):
    pass


A.ARMS.update({"F8off": F8off, "F8low": F8low, "N4off": N4off, "N4low": N4low})

if __name__ == "__main__":
    (C.SCR / "mux").mkdir(mode=0o700, exist_ok=True)
    build = sys.argv[2]
    assert build in ("f8", "n4")
    if sys.argv[1] == "run":
        A.run(f"{build.upper()}{sys.argv[3]}")
    elif sys.argv[1] == "gestures":
        A.gestures(f"G1-{build}")
    else:
        raise SystemExit(__doc__)
