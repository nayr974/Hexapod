#!/usr/bin/env python3
"""The three persona token cells, and the two sealed prefix numbers, for
`prompts/PROVENANCE.md`.

Task 22 / the persona swap. `prompts/PROVENANCE.md` has one table whose
`tokens` column is empty -- "The real files (2026-09-07)", the three files
Ryan pushed over the placeholders -- and one paragraph ("How the token counts
were taken") that carries the sealed prefix totals. This script produces both,
in the exact shape those two want, so the swap's bookkeeping is a paste and
not a retype.

What it measures, and in which form:

* **per file** -- `SOUL.md`, `IDENTITY.md`, `USER.md` as they sit in the tree:
  bytes, sha256, and the token count. Two counts are printed. The **prompt**
  form is the one the PROVENANCE tables' `tokens` column has always held
  ("The prompt form is used for the per-file counts above: it counts the
  file's own text"), so that is the number in the emitted rows; the
  **messages** form -- `brain.context.tokenizer.tier_a_counter`, the form
  `bench/11/partF/block-align.py` aligns with, chat template applied -- is
  printed beside it because it is the form the turn is actually sent in and
  the difference between the two is the template's own overhead.
* **sealed** -- the bootstrap prefix and bootstrap+prelude, aligned to the
  block the engine reports, counted **with the 7 registered tool specs**,
  built with `bench/12/realign/align_with_tools.py`'s own
  `build_registry()` and the same `ContextAssembler` path `Brain.start`
  takes. These are the two numbers `bench/22/21-prefix-with-persona.txt`
  recorded pre-swap as 14,112 and 15,680.

Read-only against Tier A: POST /tokenize only. No completion, no engine
restart, nothing sent to the brain, to Tier B or to the robot. The store is
never opened -- the prelude is rendered straight from the memory root, as
`align_with_tools.py` does.

    uv run python bench/22/persona_tokens.py --label pre-swap \
        | tee bench/22/22-persona-tokens-pre-swap.txt

Run it again with no `--label` (or `--label post-swap`) after the tree carries
Ryan's files; that run's rows are the ones PROVENANCE keeps.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import pathlib
import sys

import httpx

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "brain" / "src"))

from brain.context.align import resolve_block_size  # noqa: E402
from brain.context.assembly import ContextAssembler  # noqa: E402
from brain.context.prelude import render_prelude  # noqa: E402
from brain.context.tokenizer import tier_a_counter  # noqa: E402
from brain.store.boundary import service_day  # noqa: E402

#: The three files the swap moved. PROVENANCE's row order.
PERSONA = ("SOUL.md", "IDENTITY.md", "USER.md")

#: `mind.becoming.PERSONA_MARKER`. Printed, not asserted: a run against the
#: placeholders is a legitimate pre-swap run, it just has to say so.
PLACEHOLDER_MARKER = "<!-- PLACEHOLDER:"

REALIGN = REPO / "bench" / "12" / "realign" / "align_with_tools.py"


def load_realign():
    """`align_with_tools.py`'s `build_registry`, imported from the file.

    `bench/12/realign` is not a package and never will be; the module is
    loaded by path so the registry this script counts is byte-identically the
    one task 12 counted, not a second copy of the same four `register_core_
    families` calls.
    """
    spec = importlib.util.spec_from_file_location("align_with_tools", REALIGN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prompt_tokens(base_url: str, model: str, text: str, timeout: float = 120.0) -> int:
    """POST /tokenize in the **prompt** form: the file's own text, no template.

    `prompts/PROVENANCE.md`, "How the token counts were taken" -- the same
    request, as a function instead of a curl.
    """
    url = base_url.rstrip("/").removesuffix("/v1") + "/tokenize"
    with httpx.Client(timeout=timeout) as client:
        response = client.post(url, json={
            "model": model, "prompt": text, "add_special_tokens": False,
        }, headers={"Content-Type": "application/json"})
    response.raise_for_status()
    return int(response.json()["count"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier-a-url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="tier-a")
    ap.add_argument("--session-id", default="reachy")
    ap.add_argument("--memory-root", default="~/.local/share/hexapod/memory")
    ap.add_argument("--label", default="",
                    help="a word for the state of the tree, e.g. pre-swap")
    ap.add_argument("--prompts", default=str(REPO / "prompts"))
    args = ap.parse_args()

    prompts = pathlib.Path(args.prompts).expanduser()
    tag = f" [{args.label}]" if args.label else ""
    print(f"# persona tokens{tag}  {dt.datetime.now(dt.UTC).isoformat(timespec='seconds')}")
    print(f"# prompts dir      {prompts}")
    print(f"# tier A           {args.tier_a_url} model {args.model} (POST /tokenize only)")

    # ---------------------------------------------------------- per file
    rows = []
    marked = []
    for name in PERSONA:
        path = prompts / name
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        if PLACEHOLDER_MARKER in text:
            marked.append(name)
        rows.append({
            "file": name,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "prompt_tokens": prompt_tokens(args.tier_a_url, args.model, text),
        })

    counter_plain = tier_a_counter(args.tier_a_url, args.model)
    for row in rows:
        row["messages_tokens"] = counter_plain((prompts / row["file"]).read_text("utf-8"))

    if marked:
        print(f"# STATE            PLACEHOLDERS still in the tree: {', '.join(marked)}")
        print("#                  these are not the numbers PROVENANCE keeps")
    else:
        print("# STATE            no placeholder marker in any of the three")

    # -------------------------------------------------------- the seal
    registry = load_realign().build_registry()
    specs = registry.specs() or []
    print(f"specs: {len(specs)} tools, {len(json.dumps(specs))} bytes of JSON")

    block = resolve_block_size(metrics_url=args.tier_a_url)
    print(f"block: {block.tokens} tokens (source {block.source}: {block.detail})")

    memory_root = pathlib.Path(args.memory_root).expanduser()
    prelude = render_prelude(memory_root, service_day=service_day(),
                             session_id=args.session_id)
    print(f"prelude: {prelude.tokens} tokens (word budget), "
          f"{len(prelude.sources)} memory file(s)")

    counter = tier_a_counter(args.tier_a_url, args.model, tools=specs)
    assembler = ContextAssembler(prompts, block=block.tokens, prelude=prelude.text)
    raw_bootstrap = counter(assembler.bootstrap_prefix)
    raw_full = counter(assembler.base_prefix)
    aligned = assembler.align(counter)
    head = assembler.bootstrap_aligned
    print(f"\n[with the {len(specs)} tool specs]")
    print(f"  bootstrap raw      {raw_bootstrap:>6}")
    print(f"  bootstrap SEALED   {head.tokens_after:>6}  "
          f"({head.tokens_after // block.tokens} whole block(s), "
          f"+{head.padding_tokens} filler)")
    print(f"  +prelude raw       {raw_full:>6}")
    print(f"  +prelude SEALED    {aligned.tokens_after:>6}  "
          f"({aligned.tokens_after // block.tokens} whole block(s), "
          f"+{aligned.padding_tokens} filler total)")
    print(f"  prelude owns       {assembler.prelude_blocks} block(s)")
    print(f"  /tokenize calls    {aligned.calls}")

    # ------------------------------------------- what PROVENANCE wants
    print(f"\n--- for prompts/PROVENANCE.md{tag} "
          "-------------------------------------")
    print('\n"The real files (2026-09-07)" table -- paste over the three rows:\n')
    print("| file | bytes | sha256 | tokens |")
    print("|---|---|---|---|")
    for row in rows:
        print(f"| `{row['file']}` | {row['bytes']:,} | `{row['sha256']}` "
              f"| {row['prompt_tokens']:,} |")
    print("\n(prompt form, the column's own form. The messages form, for "
          "reference: " + ", ".join(
              f"{r['file']} {r['messages_tokens']:,}" for r in rows) + ".)")
    total_prompt = sum(r["prompt_tokens"] for r in rows)
    print(f"\nthe three sum to {total_prompt:,} tokens in the prompt form.")
    print('\n"How the token counts were taken" -- the sealed pair, with the '
          f"{len(specs)} tool specs\nand block {block.tokens} from the engine's "
          "own metrics:\n")
    print(f"  bootstrap sealed          **{head.tokens_after:,}** tokens "
          f"({head.tokens_after // block.tokens} x {block.tokens:,})")
    print(f"  bootstrap+prelude sealed  **{aligned.tokens_after:,}** tokens "
          f"({aligned.tokens_after // block.tokens} x {block.tokens:,})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
