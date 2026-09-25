"""Task 110 B.5: the stamp's and the marker's cost, on the real tokenizers.

Four Qwen tokenizers, as B.1's header measurement used. Costs are stated as
the DELTA against the same line unstamped, so the line's own text cancels.
"""
import glob, json
from tokenizers import Tokenizer

TOKS = {}
for d in sorted(glob.glob("/home/ryan/.cache/huggingface/hub/models--*Qwen3*/")):
    hit = sorted(glob.glob(d + "snapshots/*/tokenizer.json"))
    if hit:
        TOKS[d.split("models--")[1].rstrip("/").replace("--", "/")] = hit[0]

#: representative history lines: his, the robot's, short and long
LINES = [
    "Ryan: what did you make of the room this morning",
    "reachy: I noticed you were gone about eight hours.",
    "Ryan: hi",
    "reachy: " + "a fairly long reply that runs on for a while " * 4,
]
STAMPS = ["00:00 ", "04:07 ", "09:14 ", "13:07 ", "23:59 "]
MARKERS = ["--- Sat 26 Sep ---\n", "--- Friday 26 Sep ---\n",
           "--- 2026-09-26 ---\n", "--- Sat 26 Sep 2026 ---\n"]
ALTS = ["9:14 ", "0914 ", "[09:14] ", "(09:14) ", "09:14 | "]

out = {}
for name, path in TOKS.items():
    t = Tokenizer.from_file(path)
    n = lambda s: len(t.encode(s, add_special_tokens=False).ids)
    row = {
        "stamp_delta": sorted({n(s + line) - n(line) for s in STAMPS for line in LINES}),
        "alt_deltas": {a.strip(): sorted({n(a + line) - n(line) for line in LINES})
                       for a in ALTS},
        "markers": {m.strip(): n(m) for m in MARKERS},
    }
    out[name] = row
    print(f"{name}\n  stamp 'HH:MM ' delta: {row['stamp_delta']}")
    for a, d in row["alt_deltas"].items():
        print(f"    alt {a!r:12} {d}")
    for m, c in row["markers"].items():
        print(f"    marker {m!r:26} {c}")
print(json.dumps(out, indent=2), file=open("bench/110/gx10-2/b5_cost.json", "w"))
