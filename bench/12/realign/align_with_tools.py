#!/usr/bin/env python3
"""What the stable prefix aligns to once the tools text is counted.

Task 12, the closing additions (decision 1): "Realign with the tools text in
place: build the registry before align() so the seals include the rendered
specs, and re-warm; the prize is the full prefix cached and TTFT back near
150 ms."

Read-only against Tier A: POST /tokenize only (no completion, no engine time
beyond the tokenizer), and nothing at all is sent to the brain or to Tier B.
It builds the same objects `Brain.start` builds -- the four core families on a
`ToolRegistry`, a `ContextAssembler` on `prompts/`, the same prelude renderer
-- and runs `ContextAssembler.align` twice: once with a counter that sends no
`tools` (today's alignment) and once with a counter that sends the registry's
`specs()` (the change).

    uv run python bench/12/realign/align_with_tools.py \
        | tee bench/12/realign/00-aligned-totals.txt

The store is NOT opened: the prelude is rendered straight from the memory root
with `render_prelude`, which is what `prelude_for_store` does once it has the
service day and the session id, so this script never touches the file the
running brain has open.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "brain" / "src"))

from brain.context.align import resolve_block_size  # noqa: E402
from brain.context.assembly import ContextAssembler  # noqa: E402
from brain.context.prelude import render_prelude  # noqa: E402
from brain.context.tokenizer import tier_a_counter  # noqa: E402
from brain.store.boundary import service_day  # noqa: E402
from brain.tools import ToolRegistry, register_core_families  # noqa: E402


def build_registry() -> ToolRegistry:
    """The four core families, exactly as `Brain.start` registers them.

    `store` and `gateway` are sentinels: `register_core_families` only checks
    them for None (a family that cannot work is not registered) and the
    builders close over neither -- the real objects ride each call in the
    `ToolContext`.
    """
    registry = ToolRegistry()
    names = register_core_families(
        registry, store=object(), gateway=object(), config=None
    )
    print(f"registry: {len(names)} families {names}, {len(registry)} tools "
          f"{list(registry.names())}")
    return registry


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier-a-url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="tier-a")
    ap.add_argument("--session-id", default="reachy")
    ap.add_argument("--memory-root",
                    default="~/.local/share/hexapod/memory")
    args = ap.parse_args()

    print(f"# {dt.datetime.now(dt.UTC).isoformat(timespec='seconds')}")
    registry = build_registry()
    specs = registry.specs() or []
    print(f"specs: {len(specs)} tools, {len(json.dumps(specs))} bytes of JSON")

    block = resolve_block_size(metrics_url=args.tier_a_url)
    print(f"block: {block.tokens} tokens (source {block.source}: {block.detail})")

    memory_root = pathlib.Path(args.memory_root).expanduser()
    prelude = render_prelude(memory_root, service_day=service_day(),
                             session_id=args.session_id)
    print(f"prelude: {prelude.tokens} tokens (word budget), "
          f"{len(prelude.sources)} memory file(s)")

    rows = []
    for label, tools in (("no tools (today)", None), ("with tools", specs)):
        counter = tier_a_counter(args.tier_a_url, args.model, tools=tools)
        assembler = ContextAssembler(REPO / "prompts", block=block.tokens,
                                     prelude=prelude.text)
        raw_bootstrap = counter(assembler.bootstrap_prefix)
        raw_full = counter(assembler.base_prefix)
        aligned = assembler.align(counter)
        head = assembler.bootstrap_aligned
        rows.append((label, raw_bootstrap, head.tokens_after, raw_full,
                     aligned.tokens_after, assembler.prelude_blocks))
        print(f"\n[{label}]")
        print(f"  bootstrap raw      {raw_bootstrap:>6}  "
              f"({raw_bootstrap % block.tokens} over "
              f"{raw_bootstrap // block.tokens} block(s))")
        print(f"  bootstrap SEALED   {head.tokens_after:>6}  "
              f"({head.tokens_after // block.tokens} whole block(s), "
              f"+{head.padding_tokens} filler)")
        print(f"  +prelude raw       {raw_full:>6}")
        print(f"  +prelude SEALED    {aligned.tokens_after:>6}  "
              f"({aligned.tokens_after // block.tokens} whole block(s), "
              f"+{aligned.padding_tokens} filler total)")
        print(f"  prelude owns       {assembler.prelude_blocks} block(s)")
        print(f"  token counts       {aligned.calls}")

    print("\n| alignment | bootstrap raw | bootstrap sealed | +prelude raw | "
          "+prelude sealed | prelude blocks |")
    print("|---|---|---|---|---|---|")
    for row in rows:
        print("| " + " | ".join(str(v) for v in row) + " |")

    (_, _, _, _, before, _), (_, _, _, _, after, _) = rows[0], rows[1]
    print(f"\nexpected cached_tokens on the next restart's first turn: {after} "
          f"(was {before}); the stable region that was re-prefilled every turn "
          f"is now inside the seal.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
