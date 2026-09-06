"""Task 11 Part F: what the prefix aligns to once the block is the engine's.

The same path `brain/app.py` takes at startup -- `resolve_block_size`, then
`ContextAssembler(block=...)`, the daily prelude rendered in, then
`align(tier_a_counter(...))` -- run against the live Tier A's /tokenize and
nothing heavier. Printed for 1,568 (what this box's engine reports) and for
1,600 (what REWRITE-PLAN 6.1 says), so the two totals sit side by side.

    uv run python bench/11/partF/block-align.py
"""

from __future__ import annotations

import datetime
import pathlib

from brain.context import ContextAssembler, resolve_block_size, tier_a_counter
from brain.context.prelude import default_memory_root, render_prelude

REPO = pathlib.Path(__file__).resolve().parents[3]
TIER_A, MODEL = "http://127.0.0.1:8000", "tier-a"
STORE = pathlib.Path("~/.local/share/hexapod/hexapod.db").expanduser()


def main() -> None:
    found = resolve_block_size(metrics_url=TIER_A)
    print(f"resolved block   {found.tokens} tokens, source {found.source}")
    print(f"                 {found.detail}")
    counter = tier_a_counter(TIER_A, MODEL)
    memory_root = default_memory_root(STORE)
    print(f"memory root      {memory_root} (exists: {pathlib.Path(memory_root).exists()})")
    for block in (found.tokens, 1600):
        asm = ContextAssembler(REPO / "prompts", block=block)
        prelude = render_prelude(memory_root, service_day=datetime.date.today(),
                                 session_id="reachy", count_tokens=asm.count_tokens)
        asm.set_prelude(prelude.text)
        aligned = asm.align(counter)
        head = asm.bootstrap_aligned
        print()
        print(f"block {block}")
        print(f"  bootstrap        {head.tokens_before} -> {head.tokens_after} tokens "
              f"(+{head.padding_tokens} padding, {head.tokens_after // block} blocks, "
              f"{head.filler_words} filler words)")
        print(f"  + prelude        {aligned.tokens_before} -> {aligned.tokens_after} tokens "
              f"(+{aligned.padding_tokens} padding, {aligned.tokens_after // block} blocks)")
        print(f"  prelude tokens   {prelude.tokens} from {len(prelude.sources)} memory file(s)")
        print(f"  prelude owns     {asm.prelude_blocks} block "
              f"({aligned.tokens_after - head.tokens_after} tokens)")
        print(f"  /tokenize calls  {aligned.calls}")
        print(f"  on a 1568-token engine, the last cached boundary would be "
              f"{(aligned.tokens_after // 1568) * 1568} "
              f"({aligned.tokens_after - (aligned.tokens_after // 1568) * 1568} "
              f"tokens of the prefix uncached on every turn)")


if __name__ == "__main__":
    main()
