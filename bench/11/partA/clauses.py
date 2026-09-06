#!/usr/bin/env python3
"""Task 11 Part A: the ten first clauses task 10's `paced_first_clause` arm spoke.

The arm's ten replies are in its store snapshot
(`bench/10/runs/addendum/paced_first_clause/store-snapshot.sqlite`, table
`turns`). The gateway's own code decides what the first clause IS, so this
replays it rather than guessing: `parse_tags` strips `[EMOTION:x]` and the
`SAY:` head, `ClauseCutter` (with the shipped constants) takes the first cut,
and `EmotionSpan.instruct()` gives the `instruct` string the driven path would
have sent with it. Output: bench/11/partA/clauses.json.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "brain" / "src"))

from brain.context.emotion_tags import EmotionSpan, parse_tags  # noqa: E402
from brain.gateway_voice.tts import ClauseCutter, shape_text  # noqa: E402

SNAP = ROOT / "bench/10/runs/addendum/paced_first_clause/store-snapshot.sqlite"
RUN_IDS = ROOT / "bench/10/runs/addendum/paced_first_clause/run_ids.txt"


def cut_once(reply: str):
    """The gateway's own strip + cutter over one delta, as `_on_delta` does."""
    span = EmotionSpan()
    cutter = ClauseCutter()
    speech, tags = parse_tags(reply, head=True)
    for tag in tags:
        if tag.is_emotion:
            span.arm(tag.param)
    cuts = cutter.feed(speech)
    return (cuts[0] if cuts else None), span.instruct()


def first_clause(reply: str):
    """The cut, plus the SHORTEST prefix of the raw reply that produces it.

    The prefix is what the stub run engine emits in arm 3: the gateway then
    strips the tags, arms the span and takes the cut itself, so the clause the
    driven path speaks is the one this arm measures and not a paraphrase of
    it. `text` is post-`shape_text` -- the string that actually reaches the
    container, and the one arms 1 and 2 send.
    """
    for n in range(1, len(reply) + 1):
        clause, instruct = cut_once(reply[:n])
        if clause:
            return shape_text(clause), clause, reply[:n], instruct
    return "", "", "", None


def main() -> None:
    ids = [ln.strip() for ln in RUN_IDS.read_text().split() if ln.strip()]
    con = sqlite3.connect(f"file:{SNAP}?mode=ro", uri=True)
    by_run = {
        run_id: text
        for run_id, text in con.execute(
            "select run_id, text from turns where role='assistant' "
            "and run_id in (%s)" % ",".join("?" * len(ids)),
            ids,
        )
    }
    rows = [(rid, by_run.get(rid, "")) for rid in ids]
    out = []
    for run_id, reply in rows:
        text, raw, prefix, instruct = first_clause(reply or "")
        if not text:
            continue
        out.append(
            {
                "run_id": run_id,
                "text": text,
                "raw": raw,
                "prefix": prefix,
                "instruct": instruct,
                "chars": len(text),
                "words": len(text.split()),
            }
        )
    path = pathlib.Path(__file__).with_name("clauses.json")
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    for i, c in enumerate(out, 1):
        print(f"{i:2d} {c['chars']:3d}ch {c['words']:2d}w instruct={c['instruct']!r}")
        print(f"     {c['text']}")
    print(f"\n{len(out)} clauses -> {path}")


if __name__ == "__main__":
    main()
