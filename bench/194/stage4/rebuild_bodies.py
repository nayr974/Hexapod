"""R1's proof: rebuild all 90 frozen bodies and require 90/90 byte-identical.

What this asserts, and why in this order
----------------------------------------
`freeze.json` holds 90 rows, one per body that task 60 froze BEFORE any
generation (`bench/60/gx10-1/freeze.py:14-29`), each carrying
`sha256 = suite.sha(body)`. If R1's shim changed the body in any way, a hash
would move.

The hazard is NOT the hash comparison, it is the label reconstruction. The
sibling design agent's first attempt reported 18 of 90 mismatched and nearly
published "the suite drifted in 72 places"; the 18 that matched were exactly
the 2 x 9 quality rows, which use the simple label, and the fault was its own
reconstruction of `freeze.py:21,27`'s namespaces. So this script does not
reconstruct a namespace from a row at all:

  * it walks `freeze.py:14-29`'s nested loops in their exact order,
  * and before comparing any hash it requires the FROZEN ROW AT THAT INDEX to
    carry the metadata that loop position implies (label, kind, case,
    position, repeat, arm, passes).

A wrong loop order therefore fails on metadata, loudly, at row 0 -- it cannot
express itself as a plausible-looking partial mismatch count. The hash count
is only ever read after the walk has been shown to line up.

Run:  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 rebuild_bodies.py
"""

from __future__ import annotations

import argparse
import json
import sys

import task60


def planned_rows():
    """`freeze.py:14-29`, in order, as (metadata, namespace, kwargs)."""
    for label in ("engine0", "engine1"):
        yield from _quality(label)
        for position in (1, 2):
            for repeat in range(6):
                for arm in ("present", "absent"):
                    suffix = 0 if arm == "present" else 1
                    yield (
                        {
                            "label": label,
                            "kind": "budget",
                            "position": position,
                            "repeat": repeat,
                            "arm": arm,
                        },
                        f"{label}-b{position}-{repeat}-{suffix}",
                        {"case_id": "reasoning", "budget": arm == "present", "continuation": position == 2},
                    )
        for repeat in range(6):
            for passes in (1, 3):
                suffix = 0 if passes == 1 else 1
                yield (
                    {"label": label, "kind": "warm", "repeat": repeat, "passes": passes},
                    f"{label}-w-{repeat}-{suffix}",
                    {"case_id": "reasoning", "budget": False, "continuation": False},
                )


_CASES_PLACEHOLDER = object()


def _quality(label):
    for case in _QUALITY_CASES:
        yield (
            {"label": label, "case": case, "kind": "quality"},
            f"{label}-quality",
            {"case_id": case, "budget": False, "continuation": False},
        )


_QUALITY_CASES: list[str] = []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-out", help="write the full per-row table here")
    args = parser.parse_args()

    suite, _ = task60.load(with_run=False)
    fixture = task60.frozen_fixture(suite)
    frozen = json.loads((task60.TASK60 / "freeze.json").read_text())

    print("### MARKER R1 rebuild: all 90 frozen bodies, byte-identical or not")
    print(f"  task60 dir        {task60.TASK60}")
    print(f"  fixture sha256    {fixture['sha256']}  (run.py:55 integrity: True)")
    print(f"  freeze fixture    {frozen['fixture_sha256']}")
    if frozen["fixture_sha256"] != fixture["sha256"]:
        print("  FIXTURE MISMATCH between freeze.json and fixture.json -- STOP")
        return 2
    print(f"  freeze rows       {len(frozen['rows'])}  tokenize_posts {frozen['tokenize_posts']}")
    provenance = task60.brain_provenance()
    for key in ("brain_module_file", "brain_checkout_head", "bench_worktree_head"):
        print(f"  {key:<18}{provenance[key]}")

    _QUALITY_CASES[:] = [case for case, _, _ in fixture["cases"]]
    print(f"  quality cases     {_QUALITY_CASES}")

    plan = list(planned_rows())
    rows = frozen["rows"]
    if len(plan) != len(rows):
        print(f"  PLAN LENGTH {len(plan)} != FROZEN ROWS {len(rows)} -- STOP, the walk is wrong")
        return 2

    identical = 0
    mismatches = []
    metadata_faults = []
    table = []
    for index, ((meta, namespace, kwargs), row) in enumerate(zip(plan, rows)):
        # Metadata FIRST. A wrong walk dies here, not in the hash count.
        bad = {k: (v, row.get(k)) for k, v in meta.items() if row.get(k) != v}
        if bad:
            metadata_faults.append((index, namespace, bad))
            continue
        rebuilt = suite.body(
            fixture,
            kwargs["case_id"],
            namespace,
            budget=kwargs["budget"],
            continuation=kwargs["continuation"],
        )
        got = suite.sha(rebuilt)
        same = got == row["sha256"]
        identical += same
        if not same:
            mismatches.append((index, namespace, row["sha256"], got, dict(meta)))
        table.append(
            {"index": index, "namespace": namespace, **meta,
             "frozen_sha256": row["sha256"], "rebuilt_sha256": got, "identical": same}
        )

    print()
    if metadata_faults:
        print(f"  METADATA FAULTS {len(metadata_faults)} -- the walk does not match freeze.py's order.")
        for index, namespace, bad in metadata_faults[:8]:
            print(f"    row {index} ns={namespace} expected/frozen {bad}")
        print("  The hash count below is NOT trustworthy. STOP.")
        return 2

    by_kind = {}
    for entry in table:
        slot = by_kind.setdefault(entry["kind"], [0, 0])
        slot[0] += 1
        slot[1] += entry["identical"]
    print("  per kind (attempted, identical):")
    for kind in sorted(by_kind):
        print(f"    {kind:<9} {by_kind[kind][0]:>3} {by_kind[kind][1]:>3}")

    print()
    print(f"  byte-identical bodies {identical} of {len(rows)}, MISMATCH {len(mismatches)}")
    for index, namespace, want, got, meta in mismatches[:12]:
        print(f"    row {index} ns={namespace} {meta} frozen={want[:16]} rebuilt={got[:16]}")

    sample = suite.body(fixture, "reasoning", "engine0-w-0-0")
    print()
    print("  envelope of one rebuilt body (the shim cannot reach the wire):")
    print(f"    keys                 {sorted(sample)}")
    print(f"    model                {sample.get('model')!r}")
    print(f"    chat_template_kwargs {sample.get('chat_template_kwargs')}")
    print(f"    stream_options       {sample.get('stream_options')}")
    print(f"    temperature          {sample.get('temperature')!r}  max_tokens {sample.get('max_tokens')!r}")

    if args.json_out:
        from pathlib import Path

        Path(args.json_out).write_text(json.dumps(
            {"identical": identical, "attempted": len(rows), "mismatch": len(mismatches),
             "fixture_sha256": fixture["sha256"], "provenance": provenance, "rows": table},
            indent=2) + "\n")
        print(f"  wrote {args.json_out}")

    verdict = identical == len(rows) == 90 and not mismatches
    print()
    print(f"  VERDICT {'PASS 90/90' if verdict else 'FAIL'}")
    if not verdict:
        print("  First hypothesis is THIS SCRIPT's factory or label construction,")
        print("  NOT suite drift (design doc R1's own near-miss).")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
