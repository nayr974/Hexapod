"""BRIEF 870 bench (2): the matcher arm over frozen draws.

Input: the said_as bench's JSON (`said_as_bench.py --out`: per page its name,
the names it goes by, its `said_as`, and the store's lexicon) and a draws
JSONL, one `{turn, his, page, prev_robot}` a line (`his`: his turn's words;
`page`: the page that turn drew then; `prev_robot`: the robot's own line his
turn answered, the 733 (B) own-line rule's `line`, or empty).

`--matcher new` (default) runs this branch's `blocks.match_page_on_turn`, each
page's entry built by `blocks.page_phrases` from its names and its `said_as`
(a page with none in the JSON draws by whole name only). `--matcher old`
runs main's matcher (6ebad87ef's `match_page_on_turn`, kept verbatim below)
on the same entries and the same turns: the baseline. Prints one line a draw
(`turn<TAB>was<TAB>drawn`, `-` for none), then the matcher's time a turn over
`--reps` repetitions: p50 and p95 in microseconds. Reads no store and makes
no call.

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \\
    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
    uv run python bench/870/arm870.py --said-as bench/870/said_as.json \\
        --draws <draws.jsonl> --matcher old --reps 200 > bench/870/old.tsv
    (the same with --matcher new > bench/870/new.tsv)
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections.abc import Mapping, Sequence
from typing import Any


def old_match(entries: Sequence[Mapping[str, Any]] | None, turn: str | None, *,
              lexicon: Any = None, line: str = "") -> dict[str, Any] | None:
    """6ebad87ef's `blocks.match_page_on_turn`, verbatim but for its name."""
    from mind import subject as _subject

    if not entries or not turn:
        return None
    best: tuple[int, str, dict[str, Any]] | None = None
    for entry in entries:
        for name in entry.get("names") or ():
            found = _subject.turn_on(turn, name, lexicon=lexicon)
            if not found:
                continue
            if line and not _subject.turn_on(line, name, lexicon=lexicon):
                continue
            key = (-len(found.words), str(entry.get("id")))
            if best is None or key < (best[0], best[1]):
                best = (key[0], key[1], {**entry, "matched": found.record()})
            break
    return best[2] if best is not None else None


def lexicon_of(data: Mapping[str, Any]) -> Any:
    from mind import subject

    lex = data.get("lexicon") or {}
    if not lex:
        return subject.EMPTY
    return subject.Lexicon(
        carried={str(k): int(v) for k, v in (lex.get("carried") or {}).items()},
        named=frozenset(lex.get("named") or ()),
        names=tuple((str(t), tuple(frozenset(n) for n in ns)) for t, ns in lex.get("names") or ()),
        subjects=int(lex.get("subjects") or 0))


def entries_of(data: Mapping[str, Any]) -> list[dict[str, Any]]:
    from brain.context import blocks

    out = []
    for pid in sorted(data.get("pages") or {}):
        row = data["pages"][pid]
        names = tuple(dict.fromkeys([str(row.get("name") or pid), *(row.get("names") or ())]))
        said_as = tuple(str(p) for p in (row.get("said_as") or ()))
        out.append({"id": pid, "name": names[0], "names": names, "said_as": said_as,
                    "phrases": blocks.page_phrases(names, said_as)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--said-as", required=True)
    ap.add_argument("--draws", required=True)
    ap.add_argument("--matcher", choices=("new", "old"), default="new")
    ap.add_argument("--reps", type=int, default=100)
    args = ap.parse_args()

    from brain.context import blocks

    with open(args.said_as) as f:
        data = json.load(f)
    entries = tuple(entries_of(data))
    lex = lexicon_of(data)
    match = blocks.match_page_on_turn if args.matcher == "new" else old_match
    with open(args.draws) as f:
        draws = [json.loads(x) for x in f if x.strip()]

    times: list[float] = []
    for d in draws:
        his, line = str(d.get("his") or ""), str(d.get("prev_robot") or "")
        got = match(entries, his, lexicon=lex, line=line)
        per = []
        for _ in range(max(1, args.reps)):
            t0 = time.perf_counter_ns()
            match(entries, his, lexicon=lex, line=line)
            per.append(time.perf_counter_ns() - t0)
        times.append(statistics.median(per) / 1000.0)
        print(f"{d.get('turn')}\t{d.get('page') or '-'}\t"
              f"{(got or {}).get('id') or '-'}", flush=True)
    if times:
        times.sort()
        p95 = times[min(len(times) - 1, int(round(0.95 * (len(times) - 1))))]
        print(f"# matcher={args.matcher} pages={len(entries)} turns={len(times)} "
              f"reps={args.reps} p50_us={statistics.median(times):.1f} p95_us={p95:.1f}",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
