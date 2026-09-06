"""Task 12 Part C: what the stable prefix costs, before and after the prompt fix.

The same path `bench/11/partF/block-align.py` takes -- `resolve_block_size`,
`ContextAssembler`, the daily prelude rendered in, `align(tier_a_counter(...))`
-- run against the live Tier A's /tokenize and nothing heavier. Read-only: it
posts to `/tokenize` and reads `/metrics`, and writes nothing anywhere.

Run it once before `prompts/TOOLS.md` and `prompts/AGENTS.md` are rewritten
and once after; the two outputs are `bench/12/partC/04-prefix-before.txt` and
`05-prefix-after.txt`.

    uv run python bench/12/partC/prefix_tokens.py
"""

from __future__ import annotations

import datetime
import hashlib
import pathlib

from brain.context import ContextAssembler, resolve_block_size, tier_a_counter
from brain.context.prelude import default_memory_root, render_prelude

import httpx

REPO = pathlib.Path(__file__).resolve().parents[3]
TIER_A, MODEL = "http://127.0.0.1:8000", "tier-a"
STORE = pathlib.Path("~/.local/share/hexapod/hexapod.db").expanduser()
FILES = ("SOUL.md", "IDENTITY.md", "USER.md", "AGENTS.md", "TOOLS.md")


def prompt_tokens(text: str) -> int:
    """The `prompt` form, which counts the file's own text and nothing else.

    `prompts/PROVENANCE.md`, "How the token counts were taken".
    """
    with httpx.Client(timeout=120.0) as client:
        response = client.post(
            f"{TIER_A}/tokenize",
            json={"model": MODEL, "prompt": text, "add_special_tokens": False},
        )
    response.raise_for_status()
    return int(response.json()["count"])


def main() -> None:
    print(f"taken {datetime.datetime.now(datetime.UTC).isoformat(timespec='seconds')}")
    found = resolve_block_size(metrics_url=TIER_A)
    print(f"resolved block   {found.tokens} tokens, source {found.source}")
    counter = tier_a_counter(TIER_A, MODEL)

    print()
    print("per file (bytes, sha256[:16], tokens in the *prompt* form,")
    print("          prompts/PROVENANCE.md's form)")
    total = 0
    for name in FILES:
        path = REPO / "prompts" / name
        text = path.read_text()
        tokens = prompt_tokens(text)
        total += tokens
        digest = hashlib.sha256(text.encode()).hexdigest()[:16]
        print(f"  {name:<14} {len(text.encode()):>7} B  {digest}  {tokens:>6}")
    print(f"  {'(sum)':<14} {'':>7}    {'':16}  {total:>6}")

    memory_root = default_memory_root(STORE)
    asm = ContextAssembler(REPO / "prompts", block=found.tokens)
    prelude = render_prelude(
        memory_root,
        service_day=datetime.date.today(),
        session_id="reachy",
        count_tokens=asm.count_tokens,
    )
    asm.set_prelude(prelude.text)
    aligned = asm.align(counter)
    head = asm.bootstrap_aligned
    block = found.tokens
    print()
    print(f"block {block}")
    print(
        f"  bootstrap        {head.tokens_before} -> {head.tokens_after} tokens "
        f"(+{head.padding_tokens} padding, {head.tokens_after // block} blocks, "
        f"{head.filler_words} filler words)"
    )
    print(
        f"  + prelude        {aligned.tokens_before} -> {aligned.tokens_after} tokens "
        f"(+{aligned.padding_tokens} padding, {aligned.tokens_after // block} blocks)"
    )
    print(f"  prelude tokens   {prelude.tokens} from {len(prelude.sources)} memory file(s)")
    print(f"  /tokenize calls  {aligned.calls}")


if __name__ == "__main__":
    main()
