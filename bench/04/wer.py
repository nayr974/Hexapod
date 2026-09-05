#!/usr/bin/env python3
"""Word error rate for the task 04 STT bake-off. One script, every engine.

Python standard library only. Every engine's WER goes through this script so
the numbers compare; no engine brings its own scorer.

    python3 wer.py --ref corpus/manifest.tsv --hyp runs/<engine>/hyps.jsonl \\
                   --out runs/<engine>/per_utt.csv [--subset under_8s]

    python3 wer.py --self-test        # hand-made cases, no files needed

Reference input
---------------
The Part A manifest, ``bench/04/corpus/manifest.tsv``: a tab-separated file
with a header row and at least the columns ``id`` and ``reference``. The
optional columns ``duration_s`` and ``under_8s`` are carried into the output
and ``under_8s`` is what ``--subset under_8s`` filters on.

Hypothesis input
----------------
Whatever the engine's harness wrote, in one of two shapes, chosen by the file
extension (``--hyp-format`` overrides):

*JSONL* (``.jsonl`` / ``.json``) -- one JSON object per line. The utterance id
comes from the first present of ``id``, ``utt_id``, ``utterance_id``, ``uid``;
the text from the first present of ``text``, ``hyp``, ``hypothesis``,
``transcript``, ``final``, ``final_text``. A ``null`` text counts as empty.
Lines that are blank or that hold no id are skipped and counted. This is the
shape ``stream_feed.py`` writes, so its per-utterance JSONL records can be fed
in directly.

*TSV* (anything else, e.g. ``.tsv`` / ``.txt``) -- ``id<TAB>text`` per line. A
header line whose first field is exactly ``id`` is ignored. A line with no tab
is read as an id with an empty hypothesis.

An id in the reference with no hypothesis is scored as an empty hypothesis
(every reference word a deletion) and flagged in the ``missing_hyp`` column, so
an engine that crashed on some utterances is penalised rather than excused.
Hypothesis ids that are not in the reference are ignored and counted.

Normalisation, applied identically to both sides
------------------------------------------------
1. Unicode NFKC; curly quotes ``' ' ` ´`` become the ASCII apostrophe.
2. Lower case.
3. Apostrophes are deleted, so ``DON'T`` and ``dont`` are the same word.
4. Every other character in a Unicode punctuation or symbol category (and the
   underscore) becomes a space -- so ``well-known`` becomes two words on both
   sides.
5. Whitespace is collapsed and the string is stripped.

Nothing is spelled out: digits stay digits, ``mr`` stays ``mr``. LibriSpeech
references contain no digits, so on this corpus the only thing rule 5 leaves
open is an engine that writes ``1996`` where the reference says ``NINETEEN
NINETY SIX``; that is counted as an error, and it is a real one for a robot
whose downstream parser reads the words.

Alignment
---------
Word-level Levenshtein with unit cost for substitution, insertion and
deletion, on the normalised token sequences. The matrix is backtracked with a
fixed preference -- match/substitution first, then deletion, then insertion --
so the split of a given minimum edit distance into S/I/D is deterministic.

    WER = (S + I + D) / N, where N is the number of reference words.

The corpus WER is the pooled one: the S, I and D of every utterance summed and
divided by the summed N, not the mean of the per-utterance rates.

Output
------
``--out`` gets a CSV with one row per scored reference utterance and the
columns ``id, duration_s, under_8s, n_ref, n_hyp, sub, ins, del, errors, wer,
missing_hyp, ref_norm, hyp_norm``. A one-line summary with S, I, D, N and WER
goes to stdout, and the same line plus the counts of skipped and unmatched
records is written beside the CSV as ``<out>.summary.txt``.
"""

import argparse
import csv
import json
import os
import re
import sys
import unicodedata


# --------------------------------------------------------------------------
# normalisation
# --------------------------------------------------------------------------

_APOSTROPHES = "'’‘ʼ`´"
_WS = re.compile(r"\s+")


# ASCII is handled by a translate table; anything outside it falls back to
# unicodedata categories in normalise().
_ASCII_TABLE = {}
for _cp in range(0x20, 0x80):
    _ch = chr(_cp)
    if _ch in _APOSTROPHES:
        _ASCII_TABLE[_cp] = None
    elif not (_ch.isalnum() or _ch.isspace()):
        _ASCII_TABLE[_cp] = " "


def normalise(text):
    """Lower case, strip punctuation, collapse whitespace. Spell out nothing."""
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_ASCII_TABLE)
    if not text.isascii():
        out = []
        for ch in text:
            if ch in _APOSTROPHES:
                continue
            cat = unicodedata.category(ch)
            out.append(" " if cat[0] in ("P", "S") else ch)
        text = "".join(out)
    text = text.lower()
    return _WS.sub(" ", text).strip()


def tokens(text):
    norm = normalise(text)
    return norm.split() if norm else []


# --------------------------------------------------------------------------
# alignment
# --------------------------------------------------------------------------

def levenshtein(ref, hyp):
    """Return (sub, ins, dele, distance) for two word lists."""
    n, m = len(ref), len(hyp)
    # d[i][j] = distance between ref[:i] and hyp[:j]
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        d[i][0] = i
    for j in range(1, m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ri = ref[i - 1]
        di, dprev = d[i], d[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ri == hyp[j - 1] else 1
            di[j] = min(dprev[j - 1] + cost,   # match / substitution
                        dprev[j] + 1,          # deletion (ref word dropped)
                        di[j - 1] + 1)         # insertion (extra hyp word)

    sub = ins = dele = 0
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and \
                d[i][j] == d[i - 1][j - 1] + (0 if ref[i - 1] == hyp[j - 1] else 1):
            if ref[i - 1] != hyp[j - 1]:
                sub += 1
            i -= 1
            j -= 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            dele += 1
            i -= 1
        else:
            ins += 1
            j -= 1
    return sub, ins, dele, d[n][m]


# --------------------------------------------------------------------------
# input
# --------------------------------------------------------------------------

ID_KEYS = ("id", "utt_id", "utterance_id", "uid")
TEXT_KEYS = ("text", "hyp", "hypothesis", "transcript", "final", "final_text")


def read_manifest(path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        if "id" not in header or "reference" not in header:
            raise SystemExit("%s: needs at least the id and reference columns, "
                             "found %s" % (path, header))
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            rows.append(dict(zip(header, line.split("\t"))))
    return rows


def read_hyps(path, fmt):
    """Return (dict id -> text, skipped_lines)."""
    hyps = {}
    skipped = 0
    with open(path, "r", encoding="utf-8") as fh:
        if fmt == "jsonl":
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    skipped += 1
                    continue
                if not isinstance(obj, dict):
                    skipped += 1
                    continue
                uid = next((str(obj[k]) for k in ID_KEYS if obj.get(k) is not None), None)
                if uid is None:
                    skipped += 1
                    continue
                text = next((obj[k] for k in TEXT_KEYS if k in obj), "")
                hyps[uid] = text if isinstance(text, str) else ("" if text is None else str(text))
        else:
            for line in fh:
                line = line.rstrip("\n")
                if not line.strip():
                    continue
                uid, tab, text = line.partition("\t")
                uid = uid.strip()
                if not tab and uid.lower() == "id":
                    continue
                if uid == "id":
                    continue
                hyps[uid] = text
    return hyps, skipped


# --------------------------------------------------------------------------
# scoring
# --------------------------------------------------------------------------

FIELDS = ["id", "duration_s", "under_8s", "n_ref", "n_hyp", "sub", "ins",
          "del", "errors", "wer", "missing_hyp", "ref_norm", "hyp_norm"]


def score(ref_rows, hyps, out_path, subset="all"):
    rows = []
    S = I = D = N = 0
    missing = 0
    for r in ref_rows:
        if subset == "under_8s" and r.get("under_8s", "0") != "1":
            continue
        uid = r["id"]
        ref = tokens(r["reference"])
        present = uid in hyps
        if not present:
            missing += 1
        hyp = tokens(hyps.get(uid, ""))
        sub, ins, dele, dist = levenshtein(ref, hyp)
        n = len(ref)
        S += sub
        I += ins
        D += dele
        N += n
        rows.append({
            "id": uid,
            "duration_s": r.get("duration_s", ""),
            "under_8s": r.get("under_8s", ""),
            "n_ref": n,
            "n_hyp": len(hyp),
            "sub": sub,
            "ins": ins,
            "del": dele,
            "errors": dist,
            "wer": "%.6f" % (dist / n) if n else "",
            "missing_hyp": 0 if present else 1,
            "ref_norm": " ".join(ref),
            "hyp_norm": " ".join(hyp),
        })

    if out_path:
        out_dir = os.path.dirname(os.path.abspath(out_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            for row in rows:
                w.writerow(row)
    return rows, S, I, D, N, missing


def summary_line(subset, rows, S, I, D, N):
    wer = (S + I + D) / N if N else float("nan")
    return ("SUMMARY subset=%s utts=%d N=%d S=%d I=%d D=%d errors=%d "
            "WER=%.4f (%.2f%%)" % (subset, len(rows), N, S, I, D, S + I + D,
                                   wer, 100.0 * wer))


# --------------------------------------------------------------------------
# self-test
# --------------------------------------------------------------------------

SELF_TEST_CASES = [
    # name,                 reference,                    hypothesis,
    #                       expected (S, I, D, N, errors)
    ("identity",            "THE QUICK BROWN FOX",        "the quick brown fox",
     (0, 0, 0, 4, 0)),
    ("one substitution",    "THE QUICK BROWN FOX",        "the quick brown dog",
     (1, 0, 0, 4, 1)),
    ("one insertion",       "THE QUICK BROWN FOX",        "the quick brown fox jumped",
     (0, 1, 0, 4, 1)),
    ("one deletion",        "THE QUICK BROWN FOX",        "the quick fox",
     (0, 0, 1, 4, 1)),
    ("empty hypothesis",    "THE QUICK BROWN FOX",        "",
     (0, 0, 4, 4, 4)),
    ("all three at once",   "THE QUICK BROWN FOX JUMPS",  "the slow brown fox over jumps",
     (1, 1, 0, 5, 2)),
    ("punctuation and case", "DON'T STOP, HE SAID.",      "dont stop he said",
     (0, 0, 0, 4, 0)),
    ("hyphen splits both sides", "A WELL-KNOWN MAN",      "a well known man",
     (0, 0, 0, 4, 0)),
    ("whitespace collapse", "  THE   QUICK  BROWN FOX ",  "the quick brown fox",
     (0, 0, 0, 4, 0)),
    ("digits are not spelled out", "TWENTY TWO",          "22",
     (1, 0, 1, 2, 2)),
    ("empty reference, extra words", "",                  "hello there",
     (0, 2, 0, 0, 2)),
]


def self_test(out):
    failures = 0
    out.write("wer.py self-test: %d hand-made cases\n" % len(SELF_TEST_CASES))
    out.write("%-28s %-5s %-5s %-5s %-5s %-7s %s\n"
              % ("case", "S", "I", "D", "N", "WER", "result"))
    for name, ref, hyp, expected in SELF_TEST_CASES:
        r, h = tokens(ref), tokens(hyp)
        sub, ins, dele, dist = levenshtein(r, h)
        got = (sub, ins, dele, len(r), dist)
        wer = (sub + ins + dele) / len(r) if r else float("inf")
        ok = got == expected
        if not ok:
            failures += 1
        out.write("%-28s %-5d %-5d %-5d %-5d %-7s %s\n"
                  % (name, sub, ins, dele, len(r),
                     ("%.4f" % wer) if r else "n/a",
                     "PASS" if ok else "FAIL expected S/I/D/N/err=%s got %s"
                     % (expected, got)))

    # the pooled-summary path, over the four single-error cases
    ref_rows = [{"id": "u%d" % i, "reference": c[1], "duration_s": "1.0",
                 "under_8s": "1"} for i, c in enumerate(SELF_TEST_CASES[:5])]
    hyps = dict(("u%d" % i, c[2]) for i, c in enumerate(SELF_TEST_CASES[:5]))
    rows, S, I, D, N, missing = score(ref_rows, hyps, None)
    expect = (1, 1, 5, 20, 0)
    got = (S, I, D, N, missing)
    ok = got == expect
    if not ok:
        failures += 1
    out.write("\npooled over cases 1-5: %s  %s\n"
              % (summary_line("selftest", rows, S, I, D, N),
                 "PASS" if ok else "FAIL expected S/I/D/N/missing=%s got %s"
                 % (expect, got)))

    # a reference id with no hypothesis at all must score as all deletions
    rows, S, I, D, N, missing = score(
        [{"id": "u0", "reference": "ONE TWO THREE", "under_8s": "1"}], {}, None)
    ok2 = (S, I, D, N, missing) == (0, 0, 3, 3, 1) and rows[0]["missing_hyp"] == 1
    if not ok2:
        failures += 1
    out.write("missing hypothesis scores as %d deletions of %d, flagged=%s  %s\n"
              % (D, N, rows[0]["missing_hyp"], "PASS" if ok2 else "FAIL"))

    # --subset under_8s must drop the long rows
    ref_rows = [{"id": "s", "reference": "A B", "under_8s": "1"},
                {"id": "l", "reference": "C D", "under_8s": "0"}]
    rows, S, I, D, N, _ = score(ref_rows, {"s": "a b", "l": "x y"}, None,
                                subset="under_8s")
    ok3 = (len(rows), N, S) == (1, 2, 0)
    if not ok3:
        failures += 1
    out.write("--subset under_8s keeps %d of 2 rows, N=%d, S=%d  %s\n"
              % (len(rows), N, S, "PASS" if ok3 else "FAIL"))

    out.write("\n%d of %d checks failed\n"
              % (failures, len(SELF_TEST_CASES) + 3))
    return 1 if failures else 0


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", help="Part A manifest.tsv")
    ap.add_argument("--hyp", help="hypotheses, JSONL or TSV (see the docstring)")
    ap.add_argument("--out", help="per-utterance CSV to write")
    ap.add_argument("--hyp-format", choices=["auto", "jsonl", "tsv"], default="auto")
    ap.add_argument("--subset", choices=["all", "under_8s"], default="all")
    ap.add_argument("--self-test", action="store_true",
                    help="run the hand-made cases and exit")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test(sys.stdout)
    if not (args.ref and args.hyp):
        ap.error("--ref and --hyp are required unless --self-test is given")

    fmt = args.hyp_format
    if fmt == "auto":
        fmt = "jsonl" if args.hyp.lower().endswith((".jsonl", ".json")) else "tsv"

    ref_rows = read_manifest(args.ref)
    hyps, skipped = read_hyps(args.hyp, fmt)
    ref_ids = set(r["id"] for r in ref_rows)
    unmatched = sorted(set(hyps) - ref_ids)

    rows, S, I, D, N, missing = score(ref_rows, hyps, args.out, args.subset)
    line = summary_line(args.subset, rows, S, I, D, N)
    extra = ("hyp records: %d read, %d skipped, %d not in the reference, "
             "%d reference utterances had no hypothesis"
             % (len(hyps), skipped, len(unmatched), missing))
    sys.stdout.write("ref  %s (%d utterances)\n" % (args.ref, len(ref_rows)))
    sys.stdout.write("hyp  %s (%s)\n" % (args.hyp, fmt))
    if args.out:
        sys.stdout.write("out  %s\n" % args.out)
    sys.stdout.write("%s\n%s\n" % (extra, line))
    if args.out:
        with open(args.out + ".summary.txt", "w", encoding="utf-8") as fh:
            fh.write("ref %s\nhyp %s (%s)\n%s\n%s\n"
                     % (args.ref, args.hyp, fmt, extra, line))
    return 0


if __name__ == "__main__":
    sys.exit(main())
