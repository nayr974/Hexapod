#!/usr/bin/env python3
"""bench/19/partB/cells.py -- the four cells, from the runs `speak_trace.py` took.

Task 19 Part B.2 asks for one table: "Report per cell: first chunk, real-time
factor of production, the arrival deficit at the Pi, and the difference between
the brain-side and Pi-side traces, which is the head link's share and should be
the same in every cell." B.3 asks for one more number on the remote arm: "the
gap between the engine's standalone first chunk on `gx10-2` (556 ms, task 17
Part C) and what the brain sees is the LAN hop's share".

This reads every `runs/<cell>/<n>/run.json` under `--runs-dir` and prints
exactly those, plus the per-run detail behind each cell so no median in the
first table is unaccounted for, plus a list of what is missing. It computes
nothing that is not in the run files and it never dials anything.

    uv run python bench/19/partB/cells.py
    uv run python bench/19/partB/cells.py --out bench/19/partB/cells.md

WHICH WAY ROUND THE REAL-TIME FACTOR IS. The brief's is **audio seconds
produced per wall second**, so 1.0 is real time and below 1.0 is the engine
falling behind the speaker -- the failure task 15 D.3.3 was trying to name.
Task 05, task 06 and task 17 C.2 report the reciprocal (wall per audio, 0.734
standalone on `gx10-2`); both columns are printed so neither reader has to
invert the other's.

CONTAMINATED RUNS ARE DROPPED BY RULE, AND THE TABLE SAYS SO. A run whose
window a live turn ran inside is not a measurement of its cell: Tier A and the
TTS are shared with the robot's own conversation, and results 33 A.3.6's run 8
read as the very effect it was measuring because Ryan spoke to the robot
seventeen seconds into it. `speak_trace.py` marks such a run in its own
`run.json` (`summary.contaminated`, evidence under `contamination`); this drops
it from every median and prints how many it dropped, from which cells, and
which turn did it. A median that silently lost two runs is its own kind of lie,
so the count of excluded runs is a column in the first table and never only a
footnote. A run taken before that check existed is `contaminated: null`, which
is neither clean nor excluded: it is counted as UNJUDGED, used, and said.

ONE ROW NEVER SPANS TWO PROVENANCE STATES. `runs/remote-idle/` holds fifteen
runs: six from 2026-09-07, taken before the gist existed, and nine from
2026-09-13, taken with it running. Printed as one row, its median was a mix of
two states and did not say so -- the fault of the contamination check one level
up. So each run carries a `provenance` key (`speak_trace.py`: the instrument's
own measurement version, the commits the brain and perception processes were
started on, the engine's model and revision, and whether the gist was on), this
groups by it, and a cell whose runs fall into more than one state is printed as
one row PER STATE with a line saying it was split and why. There is no combined
row for such a cell, because a combined row is the thing that was wrong.

A run that predates the key gets `?` in the fields nothing can recover, exactly
as an unjudged run gets no contamination verdict. `?` never equals a commit or a
model, so an unknown state can never merge with a known one; a group holding any
`?` is printed as **unresolved**, and its median is a number from runs whose
state is not fully known -- which is said in the table, not in a footnote.

THE HEAD LINK'S SHARE, and when it is empty. `brain - Pi` is the gateway's own
production wall for the reply minus the wall the Pi took to play it. It exists
only for a run the **Pi** spoke, i.e. one taken with `speak_trace.py --via
run`; a `--via tts` run is spoken to the driver's own socket on `gx10-1`, so
its Pi columns are empty by construction and say so rather than borrowing a
number from another reply.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
# The writer and the reader share the key as one constant, never as two
# strings (CLAUDE.md, after task 34's `pcm_sec` against `pcm_seconds`).
from speak_trace import (  # noqa: E402
    ANNOUNCED_FLAG,
    CONTAMINATED_FLAG,
    CONTAMINATION_KEY,
    PROVENANCE_FIELDS,
    PROVENANCE_KEY,
    UNKNOWN,
    provenance_key,
    provenance_label,
    provenance_resolved,
)

CELLS = ("local-idle", "local-busy", "remote-idle", "remote-busy")
GX10_2_STANDALONE_FIRST_CHUNK_MS = 556.2


def load(runs_dir: pathlib.Path) -> dict[str, list[dict]]:
    """`{cell: [run.json, ...]}`, in run order, for every cell that has any."""
    out: dict[str, list[dict]] = {}
    if not runs_dir.exists():
        return out
    for cell_dir in sorted(runs_dir.iterdir()):
        if not cell_dir.is_dir():
            continue
        records = []
        for run_dir in sorted(cell_dir.iterdir(), key=lambda p: _order(p.name)):
            path = run_dir / "run.json"
            if not path.is_file():
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                print(f"# skipped {path}: {exc}", file=sys.stderr)
                continue
            record["_path"] = str(path)
            records.append(record)
        if records:
            out[cell_dir.name] = records
    return out


def _order(name: str) -> tuple[int, str]:
    return (0, f"{int(name):09d}") if name.isdigit() else (1, name)


def flag(record: dict):
    """The run's contamination verdict: True, False, or None for not judged."""
    return (record.get("summary") or {}).get(CONTAMINATED_FLAG)


def split(records: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """`(used, excluded, unjudged)`.

    `used` is every run that is not marked contaminated -- the clean ones and
    the unjudged ones, which are also listed separately so the unjudged are
    never mistaken for a verdict. `excluded` is the rule's work, and it is
    printed, never silent.
    """
    used = [r for r in records if flag(r) is not True]
    excluded = [r for r in records if flag(r) is True]
    unjudged = [r for r in records if flag(r) is None]
    return used, excluded, unjudged


def why(record: dict) -> str:
    block = record.get(CONTAMINATION_KEY) or {}
    return str(block.get("why") or "no reason recorded")


def prov(record: dict) -> dict | None:
    block = record.get(PROVENANCE_KEY)
    return block if isinstance(block, dict) else None


def groups(records: list[dict]) -> dict[tuple[str, ...], list[dict]]:
    """`{provenance key: [run, ...]}`, in first-seen order."""
    out: dict[tuple[str, ...], list[dict]] = {}
    for record in records:
        out.setdefault(provenance_key(prov(record)), []).append(record)
    return out


def state_ids(by_cell: dict[str, list[dict]]) -> dict[tuple[str, ...], str]:
    """One short id per distinct key across the whole render, so the same state
    in two cells is visibly the same state."""
    keys: list[tuple[str, ...]] = []
    for records in by_cell.values():
        for key in groups(records):
            if key not in keys:
                keys.append(key)
    # First-seen order, so the first row printed is `s1`.
    return {key: f"s{n}" for n, key in enumerate(keys, start=1)}


def values(records: list[dict], key: str) -> list[float]:
    out = []
    for record in records:
        value = (record.get("summary") or {}).get(key)
        if isinstance(value, int | float):
            out.append(float(value))
    return out


def med(numbers: list[float]) -> float | None:
    return None if not numbers else round(statistics.median(numbers), 3)


def spread(numbers: list[float]) -> str:
    if not numbers:
        return "—"
    if len(numbers) == 1:
        return f"{numbers[0]:.0f}"
    return f"{min(numbers):.0f}–{max(numbers):.0f}"


def num(value, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, int | float):
        return f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"
    return str(value)


def table(headers: list[str], rows: list[list[str]]) -> str:
    line = "| " + " | ".join(headers) + " |"
    rule = "|" + "|".join("---" for _ in headers) + "|"
    body = ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([line, rule, *body])


def cell_row(cell: str, records: list[dict], state: str = "—") -> list[str]:
    used, excluded, unjudged = split(records)
    records = used
    first = values(records, "first_chunk_engine_ms")
    rtf = values(records, "produce_audio_s_per_wall_s")
    inverse = values(records, "produce_wall_s_per_audio_s")
    behind = values(records, "pi_behind_pct_of_wall")
    slow = values(records, "pi_slow_pct")
    gap = values(records, "pi_max_gap_ms")
    delta = values(records, "brain_minus_pi_s")
    return [
        f"`{cell}`",
        state,
        str(len(records)),
        (f"**{len(excluded)}**" if excluded else "0"),
        (str(len(unjudged)) if unjudged else "0"),
        f"{num(med(first), 0)} ({spread(first)})" if first else "—",
        num(med(rtf)),
        num(med(inverse)),
        num(med(behind), 1),
        num(med(slow), 1),
        num(med(gap), 0),
        num(med(delta)),
    ]


def hop_row(cell: str, records: list[dict], state: str = "—") -> list[str] | None:
    records = split(records)[0]
    hops = values(records, "lan_hop_ms")
    if not hops:
        return None
    first = values(records, "first_chunk_engine_ms")
    return [
        f"`{cell}`",
        state,
        str(len(hops)),
        f"{num(med(first), 0)} ({spread(first)})",
        f"{GX10_2_STANDALONE_FIRST_CHUNK_MS:.1f}",
        f"{num(med(hops), 0)} ({spread(hops)})",
    ]


def run_row(cell: str, record: dict, state: str = "—") -> list[str]:
    s = record.get("summary") or {}
    arm = record.get("arm") or {}
    flags = []
    if record.get("via") == "run":
        flags.append("run-borne")
    if not record.get("fixed_text", True):
        flags.append("text not fixed")
    if record.get("trace") is None:
        flags.append("NO TRACE ROW")
    if flag(record) is True:
        flags.append(f"**EXCLUDED, contaminated**: {why(record)}")
    elif flag(record) is None:
        flags.append("contamination not judged")
    heard = (record.get("summary") or {}).get(ANNOUNCED_FLAG)
    if heard is False:
        flags.append("**NOT ANNOUNCED**: the gist could not see this run")
    elif heard is None:
        flags.append("unannounced: the gist did not see this run")
    if record.get("arm_matches_cell") is False:
        flags.append(f"arm={arm.get('arm')}")
    if (record.get("driver") or {}).get("error"):
        flags.append(str(record["driver"]["error"]))
    return [
        f"`{cell}`",
        state,
        str(record.get("run")),
        record.get("started_ts", "—"),
        num(s.get("first_chunk_engine_ms"), 0),
        num(s.get("audio_seconds"), 2),
        num(s.get("produce_wall_s"), 2),
        num(s.get("produce_audio_s_per_wall_s")),
        num(s.get("chunks"), 0),
        num(s.get("send_lag_ms_p50")),
        num(s.get("send_lag_ms_max")),
        num(s.get("pi_behind_pct_of_wall"), 1),
        ", ".join(flags) or "",
    ]


def render(by_cell: dict[str, list[dict]], runs_dir: pathlib.Path) -> str:
    out: list[str] = []
    out.append("# Task 19 Part B: the four cells")
    out.append("")
    out.append(f"Source: `{runs_dir}` (one directory per cell, one per run).")
    out.append("`RTF` is audio seconds produced per wall second: **above 1.0 is faster")
    out.append("than real time**. The next column is the reciprocal, the sense task 05,")
    out.append("06 and 17 report (`gx10-2` standalone: 0.734).")
    out.append("")
    total = sum(len(rs) for rs in by_cell.values())
    dropped = [(c, r) for c, rs in sorted(by_cell.items()) for r in split(rs)[1]]
    unj = sum(len(split(rs)[2]) for rs in by_cell.values())
    out.append(
        f"**Runs excluded by rule: {len(dropped)} of {total}.** A run is excluded when a "
        "turn it did not start was live inside its window, which `speak_trace.py` marks "
        f"in the run's own `run.json`. Every median below is over the runs that were "
        f"kept, and the excluded ones are listed with their reasons under *Runs excluded "
        f"by rule*. {unj} run(s) predate the check and are counted as **unjudged**: they "
        "are used, and they are not evidence of being clean."
    )
    out.append("")
    ids = state_ids(by_cell)
    order = [c for c in CELLS if c in by_cell] + [c for c in sorted(by_cell) if c not in CELLS]
    split_cells = [(c, len(groups(by_cell[c]))) for c in order if len(groups(by_cell[c])) > 1]
    if split_cells:
        for cell, n in split_cells:
            out.append(
                f"**`{cell}` is {n} provenance states, not one, so it is printed as {n} rows.** "
                "Its runs were not all taken against the same brain, perception, engine, gist "
                "or instrument, and one median over them would be a number about no state at "
                "all. The states are spelled out under *The states behind those rows*."
            )
        out.append("")
    rows = []
    for cell in order:
        for key, records in groups(by_cell[cell]).items():
            rows.append(cell_row(cell, records, ids[key]))
    out.append(
        table(
            [
                "cell",
                "state",
                "runs used",
                "**excluded**",
                "unjudged",
                "**first chunk** ms (engine→brain), p50 (min–max)",
                "**RTF** audio s / wall s",
                "wall s / audio s",
                "**Pi behind** % of reply wall",
                "Pi slow % of chunks",
                "Pi max_gap ms",
                "**brain − Pi** s",
            ],
            rows,
        )
    )
    out.append("")

    out.append("## The states behind those rows")
    out.append("")
    seen: dict[tuple[str, ...], tuple[str, list[dict]]] = {}
    for cell in order:
        for key, records in groups(by_cell[cell]).items():
            where, kept = seen.get(key, ("", []))
            seen[key] = ((where + ", " if where else "") + f"`{cell}`", kept + records)
    state_rows = []
    for key in sorted(seen, key=lambda k: int(ids[k][1:])):
        where, records = seen[key]
        block = prov(records[0])
        resolved = provenance_resolved(block)
        state_rows.append(
            [ids[key], where, str(len(records)),
             "yes" if resolved else "**no**", *[f"`{part}`" for part in key]]
        )
    out.append(table(["state", "cells", "runs", "resolved", *PROVENANCE_FIELDS], state_rows))
    out.append("")
    unresolved = [ids[k] for k in sorted(seen, key=lambda k: int(ids[k][1:])) if UNKNOWN in " ".join(k)]
    if unresolved:
        out.append(
            f"**{len(unresolved)} state(s) are unresolved: {', '.join(unresolved)}.** A `{UNKNOWN}` "
            "is a field nothing on this box can recover for those runs -- the engine a run six "
            "days old was served by, or a perception process that has since been restarted. "
            f"A `{UNKNOWN}` never equals a commit or a model, so an unresolved state can never "
            "merge with a known one; two runs sharing one only agree on being equally unknown. "
            "Read their medians as numbers whose state is partly unknown, not as a controlled "
            "comparison."
        )
        out.append("")

    hops = [
        row
        for c in sorted(by_cell)
        for key, records in groups(by_cell[c]).items()
        if (row := hop_row(c, records, ids[key]))
    ]
    out.append("## The LAN hop's share (Part B.3)")
    out.append("")
    if hops:
        out.append(
            table(
                [
                    "cell",
                    "state",
                    "runs",
                    "brain-seen first chunk ms",
                    "`gx10-2` standalone ms (task 17 C.2)",
                    "**hop's share** ms",
                ],
                hops,
            )
        )
    else:
        out.append("No run on the remote arm yet, so the hop's share has nothing to subtract.")
    out.append("")

    out.append("## Runs excluded by rule")
    out.append("")
    if dropped:
        out.append(
            table(
                ["cell", "run", "started", "RTF it would have contributed", "why it was excluded"],
                [
                    [
                        f"`{cell}`",
                        str(record.get("run")),
                        record.get("started_ts", "—"),
                        num((record.get("summary") or {}).get("produce_audio_s_per_wall_s")),
                        why(record),
                    ]
                    for cell, record in dropped
                ],
            )
        )
        out.append("")
        for cell, record in dropped:
            block = record.get(CONTAMINATION_KEY) or {}
            out.append(f"- `{cell}` run {record.get('run')}: "
                       f"`{block.get('query', 'no query recorded')}`")
    else:
        out.append("Nothing was excluded: no run carries a live turn inside its window.")
        if unj:
            out.append("")
            out.append(f"That is over {total - unj} judged run(s); {unj} predate the "
                       "check and were not judged, so they are not part of that claim.")
    out.append("")

    out.append("## Every run behind those medians")
    out.append("")
    rows = [
        run_row(cell, record, ids[key])
        for cell in sorted(by_cell)
        for key, records in groups(by_cell[cell]).items()
        for record in records
    ]
    out.append(
        table(
            [
                "cell",
                "state",
                "run",
                "started",
                "first chunk ms",
                "audio s",
                "produce s",
                "RTF",
                "chunks",
                "send lag p50 ms",
                "send lag max ms",
                "Pi behind %",
                "notes",
            ],
            rows,
        )
    )
    out.append("")

    out.append("## What is missing")
    out.append("")
    missing = [cell for cell in CELLS if cell not in by_cell]
    if missing:
        out.append(f"- cells with no run at all: {', '.join('`' + c + '`' for c in missing)}")
    for cell, records in sorted(by_cell.items()):
        no_trace = [r["run"] for r in records if r.get("trace") is None]
        if no_trace:
            out.append(
                f"- `{cell}`: runs {no_trace} have no `tts_trace` row "
                "(the brain was not running with `BRAIN_TTS_TRACE=1`)"
            )
        unheard = [r["run"] for r in records
                   if (r.get("summary") or {}).get(ANNOUNCED_FLAG) is not True]
        if unheard:
            out.append(
                f"- `{cell}`: runs {unheard} wrote no `runs` row of their own, so "
                "perception's gist could not see them and did not yield to them. "
                "Their speech numbers stand; they are **not** evidence about the "
                "yield (`speak_trace.py` Part E.4)."
            )
        no_prov = [r["run"] for r in records if prov(r) is None]
        if no_prov:
            out.append(
                f"- `{cell}`: runs {no_prov} carry no `provenance` block at all, so their "
                f"whole key reads `{provenance_label(None)}`. They group only with each "
                "other, never with a run whose state is known. `speak_trace.py --judge` "
                "recovers the fields that are recoverable (the unit starts from journald, "
                "the commits from the reflog) and leaves the rest unknown."
            )
        unjudged = [r["run"] for r in split(records)[2]]
        if unjudged:
            out.append(
                f"- `{cell}`: runs {unjudged} were taken before the contamination check "
                "existed and carry no verdict. They are used and counted as unjudged; "
                "`speak_trace.py --judge` marks them from the store."
            )
        no_pi = [r["run"] for r in records if not r.get("pi_row")]
        if no_pi:
            out.append(
                f"- `{cell}`: runs {no_pi} have no Pi `ws-speak summary` row, so their "
                "arrival deficit and the head link's share are empty. A `--via tts` run "
                "is spoken to the driver's socket on this box and never reaches the Pi; "
                "only `--via run` puts the Pi on the far end."
            )
    if not missing and all(
        r.get("trace") and r.get("pi_row") for rs in by_cell.values() for r in rs
    ):
        out.append("- nothing: every cell has runs, a trace row and a Pi row.")
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs-dir", default=str(HERE / "runs"))
    parser.add_argument("--out", help="write the markdown here as well as to stdout")
    args = parser.parse_args(argv)
    runs_dir = pathlib.Path(args.runs_dir).expanduser()
    by_cell = load(runs_dir)
    text = render(by_cell, runs_dir)
    print(text)
    if args.out:
        pathlib.Path(args.out).expanduser().write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
