#!/usr/bin/env python3
"""Task 46 gx10-1 -- build a REAL-shape Tier A prompt, the brain's own way.

Uses the live repo's prompts/ root, the brain's ContextAssembler, and the nine
real tool specs (5 core families + rest), counted by the engine's /tokenize so
the block alignment is the one the live warm sealed.

Writes prompt.json: {"tools": [...9...], "prefix": "<system text>",
                     "tails": ["<user text>", ...]}
Read only.  Nothing is sent to any session.
"""
from __future__ import annotations
import json, pathlib, sys, time

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
sys.path.insert(0, str(REPO / "brain" / "src"))

from brain.context.assembly import ContextAssembler, render_now  # noqa: E402
from brain.context.tokenizer import tier_a_counter               # noqa: E402
from brain.tools.registry import ToolRegistry                    # noqa: E402
from brain.tools import families as F, rest as R                 # noqa: E402

BASE, MODEL = "http://127.0.0.1:18300", "qwen3.8-flash-next"
OUT = pathlib.Path(__file__).parent / "prompt.json"

# The history region's shape: the brain seals conversation into the stable
# prefix above the prelude's boundary (assembly.build, history_text).  Live
# turns tonight ran 16,010-20,814 prompt tokens against a 12,000 token aligned
# prefix, so the region carries roughly 4k-9k.  Synthetic turns, real shape.
TURNS = [
    ("Ryan", "Can you see the bench from where you are?"),
    ("Reachy", "I can see the near end of it -- the vice and a coil of wire. The far end is out of frame."),
    ("Ryan", "What colour is the tin next to the wire?"),
    ("Reachy", "It reads as a dull amber under this light, though the lid has a paper label that has gone grey."),
    ("Ryan", "Right. Remember that the lathe hasn't been oiled since spring."),
    ("Reachy", "Noted -- the lathe is overdue for oil since spring. I'll bring it up if you go near it."),
]

def main():
    target = int(sys.argv[1]) if len(sys.argv) > 1 else 18000
    reg = ToolRegistry()
    F.register_core_families(reg, store=object(), gateway=object(), config=None)
    reg.register_family("rest", R.build(lambda: object()))
    specs = reg.specs()
    assert len(specs) == 9, len(specs)

    counter = tier_a_counter(BASE, MODEL, enable_thinking=False, tools=specs)
    asm = ContextAssembler(REPO / "prompts", count_tokens=counter, block=800)
    aligned = asm.align(counter)
    print(f"bootstrap aligned: {aligned.tokens_before} -> {aligned.tokens_after} "
          f"(live log: 10923 -> 11200 bootstrap, 12000 with the prelude)")

    # A prelude-shaped block on top, so the stable region reaches the live
    # 12,000 the way the brain's two-boundary alignment does.
    prefix = aligned.text
    n = aligned.tokens_after
    block = "\n\n## Today\nThe morning was clear and the house is quiet. " \
            "Nothing on the calendar until the afternoon.\n"
    while n < 12000:
        prefix += block
        n = counter(prefix)
    print(f"with a prelude-shaped block: {n} tokens")

    # The history region, in the brain's own transcript shape.
    hist = "\n\n## Earlier in this conversation\n"
    i = 0
    while n < target - 400:
        who, what = TURNS[i % len(TURNS)]
        hist += f"{who}: {what}\n"
        i += 1
        if i % 6 == 0:
            n = counter(prefix + hist)
    prefix = prefix + hist
    n = counter(prefix)
    print(f"stable region with {i} history turns: {n} tokens")

    # Ten DIFFERENT tails, as live turns have: the clock block moves and the
    # user's words differ, so the tail is uncached on every call exactly as it
    # is live.  The stable region above is identical across all ten.
    asks = ["what's going on?", "are you awake?", "how's the room look?",
            "did you hear that?", "what time is it now?", "anything new?",
            "can you see me?", "what's on the bench?", "you still there?",
            "how are you doing?"]
    now = time.time()
    tails = []
    for k, a in enumerate(asks):
        tails.append("## Now\n" + render_now(now + k * 37.0, asm.tz)
                     + f"\n\n## The person's words\nRyan: {a}")
    warm_tail = "## Now\n" + render_now(now - 300.0, asm.tz) + "\n\n## The person's words\nRyan: hello there."

    totals = [counter(prefix) + counter(t) for t in tails[:2]]
    print(f"approx total prompt tokens (first two tails): {totals} "
          f"(live span tonight 16,010-20,814)")
    json.dump({"tools": specs, "prefix": prefix, "tails": tails,
               "warm_tail": warm_tail, "stable_tokens": n}, open(OUT, "w"))
    print("wrote", OUT)

main()
