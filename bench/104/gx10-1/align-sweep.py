import math, pathlib
from brain.context import ContextAssembler
from brain.context.align import ALIGN_HEAD

OVER = len(ALIGN_HEAD.split())          # what the stub counter charges for the header

def contract(base, block, over=OVER):
    """align.py:518-524 (early return) and :536-538 (`first`)."""
    if base % block == 0:
        return base
    return block * math.ceil((base + over + 1) / block)

def seal(root, extra, block=8):
    a = ContextAssembler(pathlib.Path(root), block=block,
                         count_tokens=lambda t: len(t.split()))
    return a.align(lambda t: len(t.split()) + extra)

for label, root in (("HEAD(live now)", "/home/ryan/Repos/Hexapod/prompts"),
                    ("PATCHED(104)", "/dev/shm/pt/prompts")):
    print(f"--- {label}  (block=8, ALIGN_HEAD={OVER} stub tokens) ---")
    for extra in range(0, 9):
        r = seal(root, extra)
        nearest = 8 * math.ceil(r.tokens_before / 8)
        skipped = (r.tokens_after - nearest) // 8
        pred = contract(r.tokens_before, 8)
        print(f"  tools={extra}: base={r.tokens_before:5d} after={r.tokens_after:5d} "
              f"filler={r.filler_words:3d} nearest={nearest:5d} skipped={skipped} "
              f"contract={pred} {'OK' if pred == r.tokens_after else 'MISMATCH'}")
    print()
