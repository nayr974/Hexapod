"""Task 14 Part B: how big the Self block is, in the tokens the engine counts.

Sizes the block Tier A's own tokenizer, through the read-only `/tokenize`
endpoint the context aligner uses (`brain/context/tokenizer.py`), because the
500-token tail is a budget in engine tokens and the word-budget approximation
in `blocks.approx_tokens` is only the offline stand-in.

Every count is *net*: `/tokenize` counts a whole templated system message, so
the constant chat-template overhead (`count("")`) is measured once and
subtracted. `approx` is `blocks.approx_tokens` on the same text, for the ratio
between the two.

Run:

    uv run python bench/14/partB/measure.py --out bench/14/partB

Nothing is written to the store and no model is called: `/tokenize` is a pure
function of the text.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import fixture  # noqa: E402

from brain.context.blocks import (  # noqa: E402
    SELF_BUDGET_TOKENS,
    TAIL_BUDGET_TOKENS,
    TailBlock,
    approx_tokens,
    fit_tail,
    render_now,
    render_room,
    render_self,
)
from brain.context.self_block import LINES, integration_lines  # noqa: E402
from brain.context.tokenizer import tier_a_counter  # noqa: E402

BASE = "http://127.0.0.1:8000"
MODEL = "tier-a"
NOW = fixture.NOW


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(pathlib.Path(__file__).resolve().parent))
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--model", default=MODEL)
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    raw = tier_a_counter(args.base, args.model)
    # The chat template wraps the text in a system message, so every count
    # carries a constant. `raw("")` is 0 (vLLM renders an empty message to
    # nothing), which does not reveal it, so it is calibrated two-point
    # instead: tokenisation is additive across a newline join, so
    # `raw(A) + raw(B) - raw(A + B)` is the constant. Two independent pairs
    # must agree or the calibration is not trusted.
    pairs = (("## Self (live)\n", "Rest: dozing."),
             ("Mood: content, energy moderate\n", "With you: Ryan, 20 minutes"))
    overheads = {raw(a) + raw(b) - raw(a + b) for a, b in pairs}
    if len(overheads) != 1:
        raise SystemExit(f"template overhead is not constant: {sorted(overheads)}")
    overhead = overheads.pop()

    def count(text: str) -> int:
        """Net engine tokens for `text`, the template constant removed."""
        return max(0, raw(text) - overhead) if text else 0

    full = fixture.full_rows()
    mind_only = {k: v for k, v in full.items() if k.startswith(("mind.", "rest"))}
    placeholder_only = {k: v for k, v in full.items()
                        if k.startswith(("self.", "rest", "integration."))}

    cases = {
        "full": full,
        "mind_rows_only": mind_only,
        "placeholder_rows_only": placeholder_only,
        "integrations_only": {k: v for k, v in full.items() if k.startswith("integration.")},
        "empty": {},
    }
    sizes: dict[str, dict] = {}
    for name, rows in cases.items():
        text = render_self(rows, now=NOW, budget=None)
        tokens = count(text)
        sizes[name] = {
            "lines": len(text.splitlines()),
            "chars": len(text),
            "tokens_tier_a": tokens,
            "tokens_approx": approx_tokens(text),
            "share_of_tail_pct": round(100.0 * tokens / TAIL_BUDGET_TOKENS, 1),
            "text": text,
        }

    # The block as it actually ships: capped at SELF_BUDGET_TOKENS by the
    # engine's own counter, which is what `LiveBlockSource` does on the robot
    # when the aligner has handed it a real counter.
    shipped = render_self(full, now=NOW, budget=SELF_BUDGET_TOKENS, count_tokens=count)
    sizes["full_at_self_budget"] = {
        "budget": SELF_BUDGET_TOKENS,
        "lines": len(shipped.splitlines()),
        "tokens_tier_a": count(shipped),
        "tokens_approx": approx_tokens(shipped),
        "dropped": [line for line in render_self(full, now=NOW, budget=None).splitlines()
                    if line not in shipped.splitlines()],
        "text": shipped,
    }

    # Per line: what each of §6's lines costs on its own, in order.
    per_line = []
    for spec, text in zip(LINES, _lines_by_spec(full), strict=True):
        per_line.append({
            "name": spec.name, "section": spec.section, "keys": list(spec.keys),
            "text": text, "tokens_tier_a": count(text) if text else 0,
            "tokens_approx": approx_tokens(text) if text else 0,
        })
    for text in integration_lines(full):
        per_line.append({"name": "integration", "section": "task 12 Part D",
                         "keys": ["integration.*"], "text": text,
                         "tokens_tier_a": count(text),
                         "tokens_approx": approx_tokens(text)})

    # The whole volatile tail with this block in it, counted the same way.
    now_block = render_now(NOW)
    room_block = render_room(fixture.room_row(), fixture.entities(), now=NOW,
                             budget=None, count_tokens=count)
    recall = ("## Recall\n" + "A note from three weeks ago about the kitchen light "
              "switch and the two evenings it took to trace the neutral. " * 3)
    user = "hey, did the light switch thing ever get sorted out?"
    tail_parts = {
        "now": now_block, "room": room_block,
        "self": sizes["full_at_self_budget"]["text"], "recall": recall, "user": user,
    }
    tail = {name: count(text) for name, text in tail_parts.items()}
    tail["total"] = sum(tail.values())
    tail["budget"] = TAIL_BUDGET_TOKENS
    tail["over_by"] = max(0, tail["total"] - TAIL_BUDGET_TOKENS)

    # And the tail if the Self block were *not* capped at SELF_BUDGET_TOKENS:
    # what `fit_tail` drops first, in the assembly order.
    slots = [TailBlock("now", now_block, protected=True),
             TailBlock("room", room_block),
             TailBlock("self", sizes["full"]["text"]),
             TailBlock("recall", recall),
             TailBlock("user", user, protected=True)]
    fitted, fitted_tokens, truncated = fit_tail(slots, count_tokens=count)
    uncapped = {
        "self_tokens": sizes["full"]["tokens_tier_a"],
        "total_before": sum(count(b.text) for b in slots),
        "total_after": fitted_tokens,
        "truncated_in_order": truncated,
        "kept": {b.name: count(b.text) for b in fitted},
    }

    record = {
        "when": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
        "tier_a": {"base": args.base, "model": args.model,
                   "template_overhead_tokens": overhead},
        "clock": NOW,
        "self_budget_tokens": SELF_BUDGET_TOKENS,
        "tail_budget_tokens": TAIL_BUDGET_TOKENS,
        "sizes": sizes,
        "per_line": per_line,
        "tail": tail,
        "tail_with_an_uncapped_self": uncapped,
    }
    (out / "01-sizes.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    log = [f"# Task 14 Part B: Self block sizes ({record['when']})",
           f"# Tier A {args.base} model={args.model}, vLLM /tokenize, "
           f"chat-template overhead {overhead} tokens (calibrated, subtracted)", ""]
    log.append(f"{'case':26} {'lines':>5} {'tokens':>7} {'approx':>7} {'% of 500 tail':>14}")
    for name, row in sizes.items():
        if "share_of_tail_pct" not in row:
            continue
        log.append(f"{name:26} {row['lines']:5d} {row['tokens_tier_a']:7d} "
                   f"{row['tokens_approx']:7d} {row['share_of_tail_pct']:13.1f}%")
    ship = sizes["full_at_self_budget"]
    log += ["", f"as shipped (budget {SELF_BUDGET_TOKENS}): {ship['lines']} lines, "
                f"{ship['tokens_tier_a']} tokens; dropped {len(ship['dropped'])} lines:"]
    log += [f"  - {line[:88]}" for line in ship["dropped"]]
    log += ["", f"{'line':16} {'§6':14} {'tokens':>7} {'approx':>7}  text"]
    for row in per_line:
        log.append(f"{row['name']:16} {row['section']:14} {row['tokens_tier_a']:7d} "
                   f"{row['tokens_approx']:7d}  {row['text'][:70]}")
    log += ["", "the volatile tail with this block in it:"]
    for name in ("now", "room", "self", "recall", "user"):
        log.append(f"  {name:8} {tail[name]:5d}")
    log += [f"  {'total':8} {tail['total']:5d} of {TAIL_BUDGET_TOKENS}"
            f" ({'over by ' + str(tail['over_by']) if tail['over_by'] else 'inside'})", ""]
    log += [f"the same tail with the Self block uncapped ({uncapped['self_tokens']} tokens): "
            f"{uncapped['total_before']} tokens before fit_tail, {uncapped['total_after']} after;",
            f"  fit_tail truncated, in order: {uncapped['truncated_in_order'] or 'nothing'}",
            f"  kept: {uncapped['kept']}", ""]
    log.append("full block, whole:")
    log += ["  " + line for line in sizes["full"]["text"].splitlines()]
    (out / "02-measure.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))
    return 0


def _lines_by_spec(rows: dict) -> list[str]:
    """One entry per `LINES` spec, empty when that line did not render."""
    from brain.context.self_block import Ctx

    ctx = Ctx(state=rows, now=NOW)
    return [spec.render(ctx) for spec in LINES]


if __name__ == "__main__":
    start = time.time()
    code = main()
    print(f"# {time.time() - start:.1f} s")
    raise SystemExit(code)
