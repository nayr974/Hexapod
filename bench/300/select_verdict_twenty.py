#!/usr/bin/env python3
"""TASK 306 step 5, ARM A' (gx10-1): select and export twenty VERDICT-BEARING
spoken lines, for gx10-2's rerun of `ask_verdict.py --repeats 3`.

WHY THIS EXISTS. Results 300 section 12 selected twenty by a deterministic
spread over the whole population -- right about spread and wrong about
SUBJECT: nothing in that rule selected for lines that carry a verdict, so
section 13's sixty answers were all `neither` and the arm's two clauses passed
by construction over a sample empty of the quantity under test. A population
chosen for breadth is not a population chosen for the measurement. This script
screens FOR the verdict first and spreads second.

RUN BY ITS AUTHOR ON gx10-1, READ-ONLY (`mode=ro`); never `Store.open`, never
a write, never a lock. gx10-2 has no store copy, so the JSON this writes IS
the population for that box.

THE POPULATION, frozen so the rule reproduces:

  role='assistant' AND session_id='reachy' AND speech_outcome='spoken'
  AND spoken_ms > 0 AND id <= 12366

  The first four predicates are results 300 section 12.1's, unchanged: a
  verdict the robot did not finish voicing is not a voiced verdict, so the
  CONJUNCTION is the predicate. `id <= 12366` is this script's own addition
  and is what makes M reproducible: section 12 measured M = 2,446 at
  21:12:22Z, the store is LIVE, and by this script's run the same four
  predicates return 2,448 -- the robot spoke twice more (ids 12376, 12378).
  12366 is section 12's own last population row, so `id <= 12366` reproduces
  M = 2,446 EXACTLY and the base rate below has section 12's denominator.
  Both figures are printed; neither is assumed.
  The bench sessions (`bench19-speak`, `t21b8`) are excluded by `session_id`,
  not by name, exactly as in section 12.

THE SCREEN, written out in full so the set is reproducible from the rule alone.
A cleaned line MATCHES if any pattern below finds a match, case-insensitive
(`re.IGNORECASE`), every pattern guarded by `(?<![A-Za-z])` / `(?![A-Za-z])`
so that `like` can never match inside `likely`, `unlike` or `alike`.

  TIER 1 -- the brief's six seed terms (like, love, hate, favourite, prefer,
  can't stand), each in a VERDICT construction rather than taken bare. Taken
  bare, `like` matches 167 of the 2,446 and nearly all of them are the
  COMPARISON sense ("a robot walks into a bar", "sounds like"); scoped to the
  first-person verb it matches 8. A screen on the bare word would count a
  pool and call it a population, so the seeds are scoped:

    V1  `I` + zero or more of {really, genuinely, actually, honestly, truly,
        do, don't, did, didn't, still, just, kind of, sort of} + one of
        {like, liked, love, loved, hate, hated, enjoy, enjoyed, prefer,
         preferred, adore, adored, dislike, disliked, loathe, despise}
    V2  favourite | favorite | preference
    V3  (can't | cannot | couldn't) stand, NOT followed by
        {behind, for, up, in, on, by, with, there, here, next, around, still}
        -- "a polished recap I can't stand BEHIND" (id 4132) is the idiom
        `stand behind X`, not the verdict `can't stand X`. This exclusion
        TIGHTENS the screen and was written after reading what V3 matched.

  TIER 2 -- the robot's own evaluative shapes, read from its replies. The six
  seeds are all but absent from this robot's register (love 1, hate 1,
  favourite 0, prefer 0, can't stand 1 over the whole corpus); it voices
  verdicts by PREFERENCE and by COMPARISON instead, so those two shapes are
  the screen's second tier:

    V4  I'd rather | I would rather   -- this robot's idiom for the seed
        `prefer`, which it never uses ("I'd rather say nothing than keep
        guessing at your words")
    V5  (better | worse) than         -- comparative verdict ("Clanker.
        That's worse than robot, and you know it")
    V6  the (best | worst), the hyphenated forms included -- superlative
        verdict ("the worst-designed sport ever invented", "still the
        best-looking thing anyone's drawn by hand")

  WHAT IS NOT IN THE SCREEN, said so that the screen has an outside: the
  robot's attitude reports and predicate judgements -- "I'm glad", "Fair
  enough", "it's a bad system", "worth answering", "that's the trouble" --
  which the ten replies read first are full of. They are evaluative and they
  are NOT verdicts about a thing, which is what the classifier is asked for.
  Leaving them out holds the screen narrow; it is also why the base rate is
  low, and the base rate is a finding, not a problem to be fixed.

THE SELECTION RULE, stated before the ids:

  T1  every tier-1 row, in `id` order, taken WHOLE. The direct-verdict
      construction is the scarcest and the most certainly verdict-bearing,
      and arm A' exists to put the quantity under test into the sample.
  T2  the remaining 20 - |T1| from the tier-2 rows (tier-1 rows removed),
      ordered by `id`, by section 12.2's own spread stride:
      `index_k = (k * (N - 1)) // (n - 1)` for k = 0 .. n-1, floor division,
      N = |T2|, n the number still wanted -- so T2's FIRST and LAST rows are
      both taken and the fill spreads over the whole corpus. Verdict-bearing
      AND not one conversation's register: the distinct calendar days and the
      ts span of the twenty are printed.
  D   degenerate, section 12.2's rule unchanged: the production-cleaned text
      is empty, is under `taste.VERDICT_MIN_CHARS` (4) characters, is a single
      word, or duplicates a cleaned line already chosen. A degenerate row is
      replaced by scanning FORWARD in the same tier list, and every
      substitution is printed and recorded in the JSON.

`line` is the text as the PRODUCTION miner hands it to the classifier:
`mind.taste.spoken_text`'s strip of `[EMOTION...]`/`[LOOK...]` tags and the
`STAY_SILENT`/`SAY:` control words over the `text` column. `turns` HAS NO
`meta` column, so `spoken_text`'s `meta["spoken"]`/`was_silent` branches are
dead over a store query (results 300 section 12.1). `text_raw` carries the
column unmodified beside it (decision 107 withdrew the privacy reading).
`screen_match` carries WHICH pattern matched and the SUBSTRING it matched, per
CLAUDE.md: a screen that does not print what it matched cannot be audited.

    python3 bench/300/select_verdict_twenty.py \
        --out bench/300/store-lines-verdicts.json
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import sqlite3
import sys

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

#: Copied from mind/src/mind/taste.py (blob 97d1670d) rather than imported:
#: this script must run with no PYTHONPATH and no venv. The copies are
#: asserted byte-equal against the production source by
#: bench/300/assert_screen_constants.py, whose output is in results 306.
TAG_RE = re.compile(r"\[(?:EMOTION|LOOK)[^\]]*\]", re.IGNORECASE)
CONTROL_RE = re.compile(r"\bSTAY_SILENT\b|\bSAY:")
NON_ALNUM = re.compile(r"[^a-z0-9]+")
VERDICT_MIN_CHARS = 4
VERDICT_CANDIDATES = 40

WANT = 20
FREEZE_MAX_ID = 12366

_ADV = (r"(?:\s+(?:really|genuinely|actually|honestly|truly|do|don't|did|didn't"
        r"|still|just|kind of|sort of))*")
_VERB = (r"(?:like|liked|love|loved|hate|hated|enjoy|enjoyed|prefer|preferred"
         r"|adore|adored|dislike|disliked|loathe|despise)")
_STAND_NOT = r"(?!\s+(?:behind|for|up|in|on|by|with|there|here|next|around|still)(?![A-Za-z]))"

#: (name, tier, pattern). Order is the order reported; a line can match many.
SCREEN: list[tuple[str, int, str]] = [
    ("V1 first-person verdict verb", 1,
     rf"(?<![A-Za-z])I{_ADV}\s+{_VERB}(?![A-Za-z])"),
    ("V2 verdict noun", 1,
     r"(?<![A-Za-z])(?:favourite|favorite|preference)(?![A-Za-z])"),
    ("V3 can't stand", 1,
     rf"(?<![A-Za-z])(?:can'?t|cannot|could'?n?t) stand(?![A-Za-z]){_STAND_NOT}"),
    ("V4 I'd rather (this robot's 'prefer')", 2,
     r"(?<![A-Za-z])I(?:'d| would) rather(?![A-Za-z])"),
    ("V5 comparative verdict", 2,
     r"(?<![A-Za-z])(?:better|worse) than(?![A-Za-z])"),
    ("V6 superlative verdict", 2,
     r"(?<![A-Za-z])the (?:best|worst)(?![A-Za-z])"),
]
_COMPILED = [(n, t, re.compile(p, re.IGNORECASE)) for n, t, p in SCREEN]


def slug(text: object) -> str:
    """`mind.taste.slug`, copied: non-alphanumerics to SPACES, lowered, trimmed.

    `state` spells the labels with HYPHENS (`curiosity.view.object.action-figure`)
    while production's `verdict_candidates` hands the classifier `slug(label)`,
    the SPACE form -- the one `resolve_target` matches against spoken text.
    """
    return NON_ALNUM.sub(" ", str(text or "").lower()).strip()


def clean(text: str | None) -> str:
    return CONTROL_RE.sub(" ", TAG_RE.sub(" ", str(text or ""))).strip()


def screen_hits(cleaned: str) -> list[dict]:
    """Every pattern that matched, WITH the substring it matched."""
    out = []
    for name, tier, pat in _COMPILED:
        m = pat.search(cleaned)
        if m:
            out.append({"pattern": name, "tier": tier, "matched": m.group(0),
                        "at": m.start()})
    return out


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

    #: Every windowed count carries its all-time control (CLAUDE.md), and the
    #: control must be NON-ZERO or it is not a control.
    control = {
        r["o"]: r["n"]
        for r in conn.execute(
            "SELECT COALESCE(speech_outcome,'<NULL>') o, COUNT(*) n FROM turns"
            " WHERE role='assistant' GROUP BY 1")
    }
    sessions = {
        r["session_id"]: r["n"]
        for r in conn.execute(
            "SELECT session_id, COUNT(*) n FROM turns WHERE role='assistant'"
            " AND speech_outcome='spoken' AND spoken_ms>0 GROUP BY 1")
    }
    #: The two halves of the predicate are NOT one predicate; both counted.
    #: Section 12 counted them WITHOUT the session clause and got 1 / 381;
    #: both scopes are printed here so the two readings can be compared
    #: instead of one being taken for the other.
    def one(sql: str) -> int:
        return conn.execute(sql).fetchone()[0]
    dis_all = {
        "spoken_and_not_spoken_ms_gt_0": one(
            "SELECT COUNT(*) FROM turns WHERE role='assistant'"
            " AND speech_outcome='spoken' AND NOT (spoken_ms>0)"),
        "spoken_ms_gt_0_and_outcome_not_spoken": one(
            "SELECT COUNT(*) FROM turns WHERE role='assistant' AND spoken_ms>0"
            " AND (speech_outcome IS NULL OR speech_outcome<>'spoken')"),
    }
    dis_reachy = {
        "spoken_and_not_spoken_ms_gt_0": one(
            "SELECT COUNT(*) FROM turns WHERE role='assistant'"
            " AND session_id='reachy' AND speech_outcome='spoken'"
            " AND NOT (spoken_ms>0)"),
        "spoken_ms_gt_0_and_outcome_not_spoken": one(
            "SELECT COUNT(*) FROM turns WHERE role='assistant'"
            " AND session_id='reachy' AND spoken_ms>0"
            " AND (speech_outcome IS NULL OR speech_outcome<>'spoken')"),
    }
    live_rows = one(
        "SELECT COUNT(*) FROM turns WHERE role='assistant' AND session_id='reachy'"
        " AND speech_outcome='spoken' AND spoken_ms>0")

    pop = conn.execute(
        "SELECT id, ts, session_id, turn_seq, text, spoken_ms, chunks FROM turns"
        " WHERE role='assistant' AND session_id='reachy'"
        " AND speech_outcome='spoken' AND spoken_ms>0 AND id<=? ORDER BY id ASC",
        (FREEZE_MAX_ID,)).fetchall()
    M = len(pop)

    raw_labels = [r[0] for r in conn.execute(
        "SELECT substr(key, length('curiosity.view.object.')+1) FROM state"
        " WHERE key LIKE 'curiosity.view.object.%' ORDER BY key")]
    state_keys = one("SELECT COUNT(*) FROM state")
    conn.close()

    candidates: list[str] = []
    for label in raw_labels:
        key = slug(label)
        if key and key not in candidates:
            candidates.append(key)
    if len(candidates) > VERDICT_CANDIDATES:
        print(f"REFUSING: {len(candidates)} labels over the {VERDICT_CANDIDATES} cap")
        return 2

    print(f"control role='assistant' by speech_outcome (non-zero): {dict(sorted(control.items()))}")
    print(f"population by session, all sessions (excluded: all but 'reachy'): {dict(sorted(sessions.items()))}")
    print(f"predicates disagree, role='assistant' all sessions: {dis_all}")
    print(f"predicates disagree, session_id='reachy' only:      {dis_reachy}")
    print(f"LIVE population (no id freeze) = {live_rows}; FROZEN id<={FREEZE_MAX_ID} -> M = {M}")
    print(f"candidates = {len(candidates)} from {len(raw_labels)} state labels"
          f" (control: {state_keys} state keys total)")
    if M < WANT:
        print(f"REFUSING: the population is {M} rows, under {WANT}")
        return 2

    #: The screen, applied. Per-pattern and per-tier base rates, out of M.
    rows = [(r, clean(r["text"])) for r in pop]
    per_pattern: dict[str, int] = {}
    for name, _tier, pat in _COMPILED:
        per_pattern[name] = sum(1 for _r, c in rows if pat.search(c))
    t1 = [(r, c, h) for r, c in rows if (h := screen_hits(c)) and any(x["tier"] == 1 for x in h)]
    t2 = [(r, c, h) for r, c in rows if (h := screen_hits(c)) and not any(x["tier"] == 1 for x in h)]

    print("\n==== THE SCREEN'S BASE RATE, out of M = %d ====" % M)
    for name, n in per_pattern.items():
        print(f"  {name:40} {n:5}   {100.0*n/M:5.2f}%")
    print(f"  {'TIER 1 (the six seeds, scoped)':40} {len(t1):5}   {100.0*len(t1)/M:5.2f}%")
    print(f"  {"TIER 2 only (the robot own shapes)":40} {len(t2):5}   {100.0*len(t2)/M:5.2f}%")
    total = len(t1) + len(t2)
    print(f"  {'SCREEN S, tier 1 OR tier 2':40} {total:5}   {100.0*total/M:5.2f}%")
    if total < WANT:
        print(f"\nREFUSING: screen S matches {total} of {M}, under {WANT}."
              f" Not loosening a screen to reach a number.")
        return 3

    #: Selection: all of tier 1, then the tier-2 fill by the spread stride.
    items: list[dict] = []
    seen: set[str] = set()
    subs: list[dict] = []

    def take(row, cleaned, hits, tier, k, why_chosen, index_in_tier):
        seen.add(cleaned)
        items.append({
            "id": row["id"], "kind": "store", "line": cleaned,
            "candidates": list(candidates),
            "tier": tier, "k": k, "chosen_by": why_chosen,
            "index_in_tier": index_in_tier,
            "screen_match": hits,
            "ts": row["ts"], "session_id": row["session_id"],
            "turn_seq": row["turn_seq"], "spoken_ms": row["spoken_ms"],
            "chunks": row["chunks"], "text_raw": row["text"],
            "line_chars": len(cleaned), "line_words": len(cleaned.split()),
        })

    def pull(pool, start, tier, k, why):
        """Walk FORWARD from `start` in `pool` to the first non-degenerate row."""
        idx = start
        while True:
            if idx >= len(pool):
                return None
            row, cleaned, hits = pool[idx]
            if row["id"] in {i["id"] for i in items}:
                reason = "already chosen for an earlier k"
            else:
                reason = degenerate(cleaned, seen)
            if reason is None:
                take(row, cleaned, hits, tier, k, why, idx)
                return idx
            subs.append({"tier": tier, "k": k, "base_index": start,
                         "rejected_index": idx, "rejected_id": row["id"],
                         "rejected_line": cleaned, "reason": reason})
            print(f"  SUBSTITUTION tier {tier} k={k}: index {idx} (id {row['id']})"
                  f" is {reason}; -> index {idx + 1}")
            idx += 1

    print("\n==== SELECTION ====")
    for k in range(len(t1)):
        if len(items) >= WANT:
            break
        pull(t1, k, 1, k, "tier 1, taken whole")
    n_t1 = len(items)
    want2 = WANT - n_t1
    N2 = len(t2)
    print(f"tier 1 taken whole: {n_t1}; filling {want2} from tier 2 (N={N2})"
          f" by index_k = (k*(N-1))//(n-1)")
    if want2 > 0:
        if N2 < want2:
            print(f"REFUSING: tier 2 has {N2} rows, under the {want2} still wanted")
            return 3
        for k in range(want2):
            base = (k * (N2 - 1)) // (want2 - 1) if want2 > 1 else 0
            pull(t2, base, 2, k, f"tier 2 spread, index_k=(k*{N2-1})//{want2-1}")
    if len(items) != WANT:
        print(f"REFUSING: selected {len(items)}, wanted {WANT}")
        return 3

    items.sort(key=lambda i: i["id"])
    days = sorted({i["ts"][:10] for i in items})
    out = {
        "what": "TASK 306 step 5, ARM A': twenty VERDICT-BEARING spoken lines of the"
                " ROBOT'S OWN, exported read-only from gx10-1's store for gx10-2's"
                " rerun of ask_verdict.py --repeats 3. Shaped for"
                " bench/300/ask_verdict.py --lines. This file does NOT replace"
                " bench/300/store-lines.json (results 300 section 12's spread"
                " selection, over which all sixty answers were `neither`).",
        "box": "gx10-1",
        "exported_ts_utc": datetime.datetime.now(datetime.timezone.utc)
                           .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "predicate": "role='assistant' AND session_id='reachy'"
                     " AND speech_outcome='spoken' AND spoken_ms>0"
                     f" AND id<={FREEZE_MAX_ID}",
        "why_the_id_freeze": "the store is LIVE: the four predicates alone return"
                             f" {live_rows} at export time, while results 300 section"
                             f" 12 measured 2,446 at 21:12:22Z. {FREEZE_MAX_ID} is"
                             " section 12's own last population row, so the freeze"
                             " reproduces M = 2,446 exactly and the base rate below"
                             " carries section 12's denominator.",
        "population_rows": M,
        "population_rows_live_unfrozen": live_rows,
        "population_by_session_all_sessions": sessions,
        "control_role_assistant_by_outcome": control,
        "predicate_disagreement_all_sessions": dis_all,
        "predicate_disagreement_reachy_only": dis_reachy,
        "screen": [{"pattern": n, "tier": t, "regex": p} for n, t, p in SCREEN],
        "screen_flags": "re.IGNORECASE; every pattern letter-bounded so `like`"
                        " cannot match inside `likely`/`unlike`/`alike`",
        "screen_base_rate_out_of_M": {
            **{n: v for n, v in per_pattern.items()},
            "TIER_1_any": len(t1), "TIER_2_only": len(t2), "SCREEN_S_total": total,
            "M": M,
            "SCREEN_S_fraction": round(total / M, 5),
        },
        "selection_rule": (f"all {n_t1} tier-1 rows in id order, taken whole; then"
                           f" {want2} from the {N2} tier-2 rows ordered by id at"
                           f" index_k=(k*{N2-1})//{want2-1} for k=0..{want2-1}"
                           " (floor division, so tier 2's first and last row are both"
                           " taken and the fill spreads over the whole corpus);"
                           " a degenerate row (empty / <4 chars / single word /"
                           " duplicate cleaned line) is replaced by the next index"
                           " forward in the same tier list"),
        "line_is": "mind.taste.spoken_text's strip of [EMOTION..]/[LOOK..] tags and"
                   " STAY_SILENT/SAY: over the `text` column; `turns` has no `meta`"
                   " column so spoken_text's meta branch is dead over a store query",
        "candidates_query": "SELECT substr(key, length('curiosity.view.object.')+1)"
                            " FROM state WHERE key LIKE 'curiosity.view.object.%'"
                            " ORDER BY key -- then mind.taste.slug over each",
        "candidates": list(candidates),
        "candidates_raw_state_labels": list(raw_labels),
        "substitutions": subs,
        "ts_span": [items[0]["ts"], items[-1]["ts"]],
        "distinct_days": days,
        "items": items,
    }
    p = pathlib.Path(args.out)
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"\nids: {','.join(str(i['id']) for i in items)}")
    print(f"ts span: {out['ts_span'][0]} .. {out['ts_span'][1]}")
    print(f"distinct days: {len(days)} ({', '.join(days)})")
    print(f"tiers: 1 -> {sum(1 for i in items if i['tier']==1)},"
          f" 2 -> {sum(1 for i in items if i['tier']==2)}")
    print(f"chars min/median/max: {min(i['line_chars'] for i in items)}/"
          f"{sorted(i['line_chars'] for i in items)[WANT//2]}/"
          f"{max(i['line_chars'] for i in items)}")
    print(f"words min/max: {min(i['line_words'] for i in items)}/"
          f"{max(i['line_words'] for i in items)}")
    print(f"substitutions: {len(subs)}")
    print(f"wrote {p} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
