#!/usr/bin/env python3
"""Per-group WER for the Part F far-field manifests. Standard library only.

`bench/04/wer.py` scores a run and writes one row per utterance to
`per_utt.csv` (`id, duration_s, under_8s, n_ref, n_hyp, sub, ins, del,
errors, wer, missing_hyp, ref_norm, hyp_norm`). The Part F manifests carry
extra columns beside the Part A six — `room`, `distractor`, `mic`,
`source_id` for VOiCES, `scenario`, `action`, `recording_id` for SLURP. This
script joins the two on `id` and pools S, I, D and N inside each value of a
grouping column, so "does the room break it" is answered per room rather
than as one number.

    python3 bench/04/corpus-far/wer_by_group.py \\
        --per-utt bench/04/runs/partF/voices/nemo/per_utt.csv \\
        --manifest bench/04/corpus-far/voices/manifest.tsv \\
        --group room --group distractor --group mic \\
        --out bench/04/runs/partF/voices/nemo/wer-by-group.md

With no `--group`, every manifest column that is not one of the Part A six
(`id`, `path`, `duration_s`, `reference`, `sha256`, `under_8s`) is used,
except free-text identity columns (`source_id`, `recording_id`) which have
one row per value and say nothing; name one explicitly to override that.

WER is pooled the same way `wer.py` pools it: (S + I + D) / N over the
utterances in the group, never the mean of the per-utterance rates. A group
with N = 0 is printed with WER `n/a` rather than a zero.

`--subset under_8s` keeps only the rows the manifest marks `under_8s`; on
VOiCES that is three rows and 36 words, which is why Part F does not quote a
VOiCES under-8 s number.
"""

import argparse
import csv
import os
import sys

PART_A_COLUMNS = ("id", "path", "duration_s", "reference", "sha256",
                  "under_8s")
# columns that are an identity, not a group: one utterance per value
IDENTITY_COLUMNS = ("source_id", "recording_id", "path", "sha256")


def read_manifest(path):
    """(rows by id, header) from a Part A / Part F manifest TSV."""
    rows = {}
    with open(path, "r", encoding="utf-8", newline="") as fh:
        header = [h.strip() for h in fh.readline().rstrip("\n\r").split("\t")]
        if "id" not in header:
            raise SystemExit("%s: no 'id' column, found %s" % (path, header))
        for line in fh:
            line = line.rstrip("\n\r")
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < len(header):
                parts += [""] * (len(header) - len(parts))
            row = dict(zip(header, parts))
            rows[row["id"].strip()] = row
    return rows, header


def read_per_utt(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        rdr = csv.DictReader(fh)
        need = ("id", "sub", "ins", "del", "n_ref")
        missing = [c for c in need if c not in (rdr.fieldnames or [])]
        if missing:
            raise SystemExit("%s: not a wer.py per_utt.csv — missing %s"
                             % (path, ", ".join(missing)))
        return list(rdr)


def num(row, key):
    try:
        return int(float(row.get(key) or 0))
    except ValueError:
        return 0


def tally(per_utt, manifest, column):
    """{group value: counters} plus the pooled 'all' row."""
    groups = {}
    for r in per_utt:
        uid = (r.get("id") or "").strip()
        m = manifest.get(uid)
        key = (m.get(column, "") if m else "").strip() or "(not in manifest)"
        g = groups.setdefault(key, {"utts": 0, "N": 0, "S": 0, "I": 0,
                                    "D": 0, "missing": 0})
        g["utts"] += 1
        g["N"] += num(r, "n_ref")
        g["S"] += num(r, "sub")
        g["I"] += num(r, "ins")
        g["D"] += num(r, "del")
        g["missing"] += num(r, "missing_hyp")
    return groups


def wer_of(g):
    return (g["S"] + g["I"] + g["D"]) / g["N"] if g["N"] else None


def fmt_wer(g):
    w = wer_of(g)
    return "n/a" if w is None else "%.2f %%" % (100.0 * w)


def table(column, groups, total):
    lines = ["| %s | utts | N | S | I | D | errors | WER |" % column,
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for key in sorted(groups):
        g = groups[key]
        lines.append("| `%s` | %d | %d | %d | %d | %d | %d | %s |"
                     % (key, g["utts"], g["N"], g["S"], g["I"], g["D"],
                        g["S"] + g["I"] + g["D"], fmt_wer(g)))
    lines.append("| **all** | %d | %d | %d | %d | %d | %d | **%s** |"
                 % (total["utts"], total["N"], total["S"], total["I"],
                    total["D"], total["S"] + total["I"] + total["D"],
                    fmt_wer(total)))
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-utt", required=True,
                    help="per_utt.csv written by bench/04/wer.py")
    ap.add_argument("--manifest", required=True,
                    help="the Part F manifest with the group columns")
    ap.add_argument("--group", action="append", default=[], metavar="COLUMN",
                    help="manifest column to group by; repeatable "
                         "(default: every non-Part-A, non-identity column)")
    ap.add_argument("--subset", choices=["all", "under_8s"], default="all",
                    help="restrict to the manifest's under_8s rows")
    ap.add_argument("--out", default=None, metavar="FILE",
                    help="write the tables here as well as to stdout")
    ap.add_argument("--title", default=None,
                    help="heading for the output (default: the two paths)")
    args = ap.parse_args(argv)

    manifest, header = read_manifest(args.manifest)
    per_utt = read_per_utt(args.per_utt)

    if args.subset == "under_8s":
        per_utt = [r for r in per_utt
                   if (manifest.get((r.get("id") or "").strip(), {})
                       .get("under_8s", "")).strip() == "1"]

    cols = args.group or [c for c in header
                          if c not in PART_A_COLUMNS
                          and c not in IDENTITY_COLUMNS]
    unknown = [c for c in cols if c not in header]
    if unknown:
        raise SystemExit("--group: %s not in %s (columns: %s)"
                         % (", ".join(unknown), args.manifest,
                            ", ".join(header)))
    if not cols:
        raise SystemExit("%s has no grouping columns beyond the Part A six; "
                         "name one with --group" % args.manifest)

    total = {"utts": 0, "N": 0, "S": 0, "I": 0, "D": 0, "missing": 0}
    for r in per_utt:
        total["utts"] += 1
        total["N"] += num(r, "n_ref")
        total["S"] += num(r, "sub")
        total["I"] += num(r, "ins")
        total["D"] += num(r, "del")
        total["missing"] += num(r, "missing_hyp")

    out = []
    out.append("# WER by group — %s" % (args.title or os.path.basename(
        os.path.dirname(os.path.abspath(args.per_utt)))))
    out.append("")
    out.append("per_utt: `%s`  " % args.per_utt)
    out.append("manifest: `%s`  " % args.manifest)
    out.append("subset: `%s`, %d utterances, N = %d reference words, "
               "%d with no hypothesis  "
               % (args.subset, total["utts"], total["N"], total["missing"]))
    out.append("pooled WER = (S + I + D) / N, as in `bench/04/wer.py`.")
    out.append("")
    for c in cols:
        out.append("## by `%s`" % c)
        out.append("")
        out.extend(table(c, tally(per_utt, manifest, c), total))
        out.append("")

    text = "\n".join(out) + "\n"
    sys.stdout.write(text)
    if args.out:
        d = os.path.dirname(os.path.abspath(args.out))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
