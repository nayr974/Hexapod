#!/usr/bin/env python3
"""TASK 300 step 2, ARM A (gx10-1): select and export the twenty of the robot's
OWN spoken lines that gx10-2's reproducibility run reads.

RUN BY ITS AUTHOR ON gx10-1, 2026-10-29, READ-ONLY (`mode=ro`); it never calls
`Store.open`, never writes to the store, and takes no lock. gx10-2 has no store
copy, so the JSON this writes IS the population for that box.

THE SELECTION RULE, so the set is reproducible from the rule alone:

  P  the population, `ORDER BY id ASC`:
       role='assistant' AND session_id='reachy'
       AND speech_outcome='spoken' AND spoken_ms > 0
     indexed 0 .. M-1.  `session_id='reachy'` is the live conversation; the
     bench sessions (`bench19-speak`, `t21b8`) are excluded by session_id,
     which is CLAUDE.md's own rule for a population about this robot's turns.
  N  the stride: integer `index_k = (k * (M - 1)) // 19` for k = 0 .. 19.
     Floor division, no rounding: k=0 is P's FIRST row and k=19 its LAST, so
     the twenty are spread evenly over the whole corpus and the span of ts is
     the corpus's own span.  NOT the twenty most recent (one evening's
     register would not generalise).
  D  degenerate, in the same pass: the production-cleaned text is empty, is
     under `taste.VERDICT_MIN_CHARS` (4) characters, is a single word, or
     duplicates a cleaned text already chosen.  A degenerate row is replaced
     by scanning FORWARD in P (index+1, +2, ...) to the first row that is not,
     and every substitution is printed and recorded in the JSON.

`line` is the text as the PRODUCTION miner would hand it to the classifier:
`mind.taste.spoken_text`'s strip of `[EMOTION...]`/`[LOOK...]` tags and the
`STAY_SILENT`/`SAY:` control words.  `turns` HAS NO `meta` COLUMN (schema read
2026-10-29), so `spoken_text`'s `meta["spoken"]` branch is dead over a store
query and the `text` column is what it reads.  `text_raw` carries the column
unmodified beside it (decision 107 withdrew the privacy reading).

The candidate list is ONE fixed list for all twenty, the robot's own object
labels, so that the agreement measured is the classifier's and not a different
candidate list per line:
    SELECT substr(key, length('curiosity.view.object.')+1) FROM state
     WHERE key LIKE 'curiosity.view.object.%' ORDER BY key
26 labels on 2026-10-29, under `taste.VERDICT_CANDIDATES` (40), so no cut --
each passed through `slug` first, because `state` spells them with HYPHENS and
production's `verdict_candidates` hands the classifier the SPACE form.

    python3 bench/300/select_twenty.py --out bench/300/store-lines.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

#: Copied from mind/src/mind/taste.py (blob 97d1670d, read 2026-10-29) rather
#: than imported: this script must run with no PYTHONPATH and no venv, and the
#: copy is asserted against the source by the CONSTANTS printed below.
TAG_RE = re.compile(r"\[(?:EMOTION|LOOK)[^\]]*\]", re.IGNORECASE)
CONTROL_RE = re.compile(r"\bSTAY_SILENT\b|\bSAY:")
NON_ALNUM = re.compile(r"[^a-z0-9]+")
VERDICT_MIN_CHARS = 4
VERDICT_CANDIDATES = 40
WANT = 20


def slug(text: object) -> str:
    """`mind.taste.slug`, copied: non-alphanumerics to SPACES, lowered, trimmed.

    THE SAME NAME IS SPELLED TWO WAYS. `state` holds the labels as
    `curiosity.view.object.action-figure` -- HYPHENS, `mind.residents`'
    key-safe spelling -- while production's `verdict_candidates` hands the
    classifier `slug(label)`, which is `action figure` with a SPACE. The space
    form is the one exported, because it is the one `resolve_target` matches
    against the robot's spoken text. Asserted byte-equal to the production
    `slug` by the verification pass recorded in results 300 section 12.
    """
    return NON_ALNUM.sub(" ", str(text or "").lower()).strip()


def clean(text: str | None) -> str:
    return CONTROL_RE.sub(" ", TAG_RE.sub(" ", str(text or ""))).strip()


def degenerate(cleaned: str, seen: set[str]) -> str | None:
    if not cleaned:
        return "empty after the production strip"
    if len(cleaned) < VERDICT_MIN_CHARS:
        return f"under VERDICT_MIN_CHARS ({len(cleaned)} < {VERDICT_MIN_CHARS})"
    if len(cleaned.split()) < 2:
        return "a single word"
    if cleaned in seen:
        return "a duplicate of a line already chosen"
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    conn = sqlite3.connect(DB, uri=True)
    conn.row_factory = sqlite3.Row

    #: Every windowed count carries its all-time control (CLAUDE.md).
    control = {
        r["o"]: r["n"]
        for r in conn.execute(
            "SELECT COALESCE(speech_outcome,'<NULL>') o, COUNT(*) n FROM turns"
            " WHERE role='assistant' GROUP BY 1"
        )
    }
    sessions = {
        r["session_id"]: r["n"]
        for r in conn.execute(
            "SELECT session_id, COUNT(*) n FROM turns WHERE role='assistant'"
            " AND speech_outcome='spoken' AND spoken_ms>0 GROUP BY 1"
        )
    }
    #: The two predicates are NOT one predicate: both disagreements counted.
    only_outcome = conn.execute(
        "SELECT COUNT(*) FROM turns WHERE role='assistant' AND speech_outcome='spoken'"
        " AND NOT (spoken_ms>0)"
    ).fetchone()[0]
    only_ms = conn.execute(
        "SELECT COUNT(*) FROM turns WHERE role='assistant' AND spoken_ms>0"
        " AND (speech_outcome IS NULL OR speech_outcome<>'spoken')"
    ).fetchone()[0]

    pop = conn.execute(
        "SELECT id, ts, session_id, turn_seq, text, spoken_ms, chunks FROM turns"
        " WHERE role='assistant' AND session_id='reachy'"
        " AND speech_outcome='spoken' AND spoken_ms>0 ORDER BY id ASC"
    ).fetchall()
    M = len(pop)
    if M < WANT:
        print(f"REFUSING: the population is {M} rows, under {WANT}")
        return 2

    raw_labels = [
        r[0]
        for r in conn.execute(
            "SELECT substr(key, length('curiosity.view.object.')+1) FROM state"
            " WHERE key LIKE 'curiosity.view.object.%' ORDER BY key"
        )
    ]
    #: Production spelling, deduped in the query's order (slug can collide).
    candidates: list[str] = []
    for label in raw_labels:
        key = slug(label)
        if key and key not in candidates:
            candidates.append(key)
    respelled = [(a, b) for a, b in zip(raw_labels, (slug(x) for x in raw_labels)) if a != b]
    conn.close()
    if len(candidates) > VERDICT_CANDIDATES:
        print(f"REFUSING: {len(candidates)} labels over the {VERDICT_CANDIDATES} cap")
        return 2

    print(f"control role='assistant' by speech_outcome: {dict(sorted(control.items()))}")
    print(f"population by session (excluded: everything but 'reachy'): {dict(sorted(sessions.items()))}")
    print(f"predicates disagree: spoken AND NOT spoken_ms>0 = {only_outcome};"
          f" spoken_ms>0 AND outcome<>spoken = {only_ms}")
    print(f"M = {M}; index_k = (k*{M - 1})//19 for k=0..19; candidates = {len(candidates)}"
          f" (from {len(raw_labels)} state labels, {len(respelled)} respelled by slug)")
    for a, b in respelled:
        print(f"  respelled: {a!r} -> {b!r}")

    items: list[dict] = []
    seen: set[str] = set()
    taken: set[int] = set()
    subs: list[dict] = []
    for k in range(WANT):
        base = (k * (M - 1)) // 19
        idx = base
        while True:
            if idx >= M:
                print(f"REFUSING: k={k} ran off the end of P from index {base}")
                return 2
            row = pop[idx]
            cleaned = clean(row["text"])
            why = degenerate(cleaned, seen) if idx not in taken else "already chosen for an earlier k"
            if why is None:
                break
            subs.append({"k": k, "base_index": base, "rejected_index": idx,
                         "rejected_id": row["id"], "reason": why})
            print(f"  SUBSTITUTION k={k}: index {idx} (id {row['id']}) is {why}; -> index {idx + 1}")
            idx += 1
        taken.add(idx)
        seen.add(cleaned)
        items.append({
            "id": row["id"], "kind": "store", "line": cleaned,
            "candidates": list(candidates),
            "k": k, "index_in_population": idx, "ts": row["ts"],
            "session_id": row["session_id"], "turn_seq": row["turn_seq"],
            "spoken_ms": row["spoken_ms"], "chunks": row["chunks"],
            "text_raw": row["text"], "line_chars": len(cleaned),
            "line_words": len(cleaned.split()),
        })

    out = {
        "what": "TASK 300 step 2 ARM A: twenty of the ROBOT'S OWN spoken lines,"
                " exported read-only from gx10-1's store on 2026-10-29 for gx10-2's"
                " reproducibility run. Shaped for bench/300/ask_verdict.py --lines."
                " Distinct from shape-lines.json, which is CONSTRUCTED sentences.",
        "box": "gx10-1", "exported_ts_utc": None,
        "predicate": "role='assistant' AND session_id='reachy'"
                     " AND speech_outcome='spoken' AND spoken_ms>0",
        "selection_rule": f"P ordered by id ASC, M={M}, index_k=(k*(M-1))//19 for k=0..19;"
                          " a degenerate row (empty / <4 chars / single word / duplicate"
                          " cleaned text) is replaced by the next index forward in P",
        "population_rows": M,
        "population_by_session_all_sessions": sessions,
        "control_role_assistant_by_outcome": control,
        "predicate_disagreement": {"spoken_and_not_spoken_ms_gt_0": only_outcome,
                                   "spoken_ms_gt_0_and_outcome_not_spoken": only_ms},
        "line_is": "mind.taste.spoken_text's strip of [EMOTION..]/[LOOK..] tags and"
                   " STAY_SILENT/SAY: over the `text` column; `turns` has no `meta`"
                   " column so spoken_text's meta branch is dead over a store query",
        "candidates_query": "SELECT substr(key, length('curiosity.view.object.')+1)"
                            " FROM state WHERE key LIKE 'curiosity.view.object.%' ORDER BY key"
                            " -- then mind.taste.slug over each, deduped in that order",
        "candidates": list(candidates),
        "candidates_raw_state_labels": list(raw_labels),
        "candidates_respelled_by_slug": [{"state_key": a, "production": b} for a, b in respelled],
        "substitutions": subs,
        "ts_span": [items[0]["ts"], items[-1]["ts"]],
        "items": items,
    }
    import datetime
    out["exported_ts_utc"] = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    p = pathlib.Path(args.out)
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"ids: {','.join(str(i['id']) for i in items)}")
    print(f"ts span: {out['ts_span'][0]} .. {out['ts_span'][1]}")
    print(f"chars min/median/max: "
          f"{min(i['line_chars'] for i in items)}/"
          f"{sorted(i['line_chars'] for i in items)[WANT // 2]}/"
          f"{max(i['line_chars'] for i in items)}")
    print(f"substitutions: {len(subs)}")
    print(f"wrote {p} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
