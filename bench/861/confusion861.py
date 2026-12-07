"""BRIEF 861: each arm's interruptible against his labels, as a confusion table.

    python3 -I bench/861/confusion861.py <sample.json> <labels.txt> bench/861/raw/B0.jsonl ...

<sample.json> is the `state.yardstick.sample` row's json and <labels.txt> the
`yardstick.label` ledger rows as `id|json`, both read from gx10-1's store
`mode=ro` with bakeoff's own queries (SAMPLE_SQL, LABELS_SQL), newest row per
clip. Scoring is `tools/bakeoff.score`; the table counts his label (rows)
against the arm's answer (columns), `none` for an unparsed line; then
`doing` right per his class.
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
import bakeoff  # noqa: E402

ANS = ("free", "partly", "occupied")


def main() -> int:
    sample = json.loads(pathlib.Path(sys.argv[1]).read_text("utf-8"))
    labels: dict = {}
    for line in pathlib.Path(sys.argv[2]).read_text("utf-8").splitlines():
        rid, _, body = line.partition("|")
        b = json.loads(body)
        labels[b["clip"]] = {**b, "row": int(rid)}
    for raw in sys.argv[3:]:
        rows = [json.loads(x) for x in pathlib.Path(raw).read_text("utf-8").splitlines() if x]
        t = bakeoff.score(rows, sample, labels)
        by = {r["clip"]: r for r in rows}
        print(f"## {t['arm']}: interruptible {bakeoff.fmt(t['questions']['interruptible']['all'])}"
              f", errors {t['errors']}, missing {t['missing']}")
        print("| his \\ arm | free | partly | occupied | none |")
        print("|---|---|---|---|---|")
        for want in ANS:
            ids = [c for c in sample["clip_ids"] if labels[c]["interruptible"] == want]
            got = [by[c].get("interruptible") if c in by else None for c in ids]
            cells = [sum(1 for g in got if g == a) for a in ANS]
            print(f"| {want} ({len(ids)}) | " + " | ".join(map(str, cells))
                  + f" | {sum(1 for g in got if g not in ANS)} |")
        doing = t["questions"]["doing"]
        per = {}
        for c in sample["clip_ids"]:
            want = labels[c].get("doing")
            got = by.get(c, {}).get("doing")
            cell = per.setdefault(want, [0, 0])
            cell[1] += 1
            cell[0] += int(got == want)
        print(f"doing {bakeoff.fmt(doing['all'])}; by his class (right/n): "
              + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(per.items())))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
