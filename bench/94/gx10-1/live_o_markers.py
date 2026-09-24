#!/usr/bin/env python3
"""TASK 94: the O-marker families measured on RYAN'S OWN TRAFFIC.

WHY THIS FILE EXISTS. The draft's section 1.5 counts its 32 odd-phrase
families over the REPO CORPUS of 1,275 replies, **84 percent of which is one
enrolment replay** (bench/32, bench/33, 2026-09-12, a person at a desk at
2-4 a.m.). Those counts were relayed to this box, and to Ryan, without that
caveat, and three of them do not survive contact with the store: "my face
stack" 114 in the corpus and **0 in any session ever**; "make it stick" 98
and 1; "provisional" 228 and 2. An arm that strips prompt vocabulary and
measures its own before/after on the corpus would report a large success on
phrases Ryan has never heard.

So this is the TRUE before-arm: every family, counted on the replies he
actually received, with the query beside it. Families at zero here are
**out of scope for the bench's success criteria** -- they are real properties
of the enrolment scenario and they are not his complaint.

PRIVACY. Counts only. `turns.text` is matched, never selected, never printed,
never written. The output is a family name, a count and a fraction.

Run:  ./.venv/bin/python bench/94/gx10-1/live_o_markers.py
"""
from __future__ import annotations

import re
import sqlite3

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

#: session_id is the grouping column CLAUDE.md requires before any count of
#: "his" traffic: the bench sessions are excluded here, by name, not by hope.
LIVE = "reachy"

#: One representative pattern per family from the draft's 1.5 (a) table.
#: Case-insensitive, substring; the draft's own fragments are the source.
FAMILIES: list[tuple[str, str, str]] = [
    ("O1",  "make it stick",            r"make it stick|and it sticks|it'?ll stick"),
    ("O2", "written down as a guess",
         r"written (?:you )?down as a guess|a guess, not a (?:name|fact)"),
    ("O3", "put a name on your face",
         r"put (?:a|the) name on (?:your |the )?face|put your face down"),
    ("O4",  "registered / provisional", r"\bregistered\b|\bregistration\b|\bprovisional"),
    ("O5",  "my face stack / the stack",r"face stack|vision stack|speech stack|\bthe stack\b"),
    ("O6",  "no tool on me tonight",    r"tool on me tonight|the tool'?s on me"),
    ("O7",  "the record is stale",      r"record is stale|\bimpostor\b"),
    ("O8",  "on record / in my book",   r"on record\b|on file\b|in my book\b|back in the book"),
    ("O9", "half my thinking offline",
         r"thinking'?s? (?:still )?offline|half offline|running thin|on fumes"),
    ("O10", "holes in my hearing",
         r"holes in (?:me|my hearing)|losing pieces of your sentences"),
    ("O11", "the transcriber",          r"\bthe transcriber\b"),
    ("O12", "the room's mine",          r"room'?s (?:still )?mine|keep the (?:room|watch|quiet)"),
    ("O13", "I'd rather X than Y",      r"\bI'?d rather\b"),
    ("O14", "that's on me",             r"that'?s on me\b|my fault, not yours|own the other half"),
    ("O15", "the honest kind",          r"honest kind, not the polite|one honest thing"),
    ("O16", "my human",                 r"\bmy (?:own )?human\b"),
    ("O17", "properly (intensifier)",   r"\bproperly\b"),
    ("O18", "plainly / say so",         r"\bplainly\b|\bsay so\b"),
    ("O19", "genuinely",                r"\bgenuinely\b"),
    ("O20", "out loud (qualifier)",     r"\bout loud\b"),
    ("O21", "it's gone three",          r"\bit'?s gone (?:three|two|one|mid)"),
    ("O22", "round (for around)",       r"\bround (?:your|the|his|her) \w+"),
    ("O23", "sorted / fair enough",     r"\bsorted\b|fair enough\b|fair hit\b"),
    ("O24", "Noted. / Worth knowing",   r"\bNoted\b|worth knowing\b|by the way\b"),
    ("O25", "brain work / in daylight",
         r"to my brain\b|brain work\b|operating table|in daylight\b|wait for daylight"),
    ("O26", "go to bed / lie down",     r"go to bed\b|go lie down\b|both be horizontal"),
    ("O27", "coined compounds",
         r"you-knowing-who|asleep-ish|owl-shaped|beanie or no beanie"),
    ("O28", "aphoristic tails",
         r"correct use of a \w+|a fine thing to be at|becomes a fact in"),
    ("O29", "in whatever way I am",     r"in whatever way I'?m|in whatever way I am"),
    ("O30", "turned toward me",
         r"turned toward me\b|this time instead of away|\bfor once\b"),
    ("O31", "one-offs",
         r"existential crisis|me and the hum|listening to the fridge|the room breathing"),
    ("O32", "what's actually out there",r"what'?s actually out there"),
]

QUERY = (
    "SELECT text FROM turns WHERE session_id = ? AND role = 'assistant'"
)


def main() -> None:
    conn = sqlite3.connect(DB, uri=True)
    # The text is matched in this process and never leaves it.
    replies = [r[0] or "" for r in conn.execute(QUERY, (LIVE,))]
    n = len(replies)

    # The control CLAUDE.md asks for: a reader that returns zero is shown a
    # window it must find rows in. If `n` is 0 the whole table is wrong.
    print(f"population: session_id={LIVE!r}, role='assistant' -> n = {n} replies")
    print(f"query: {QUERY}")
    bench = conn.execute(
        "SELECT session_id, COUNT(*) FROM turns WHERE role='assistant'"
        " AND session_id <> ? GROUP BY 1 ORDER BY 2 DESC LIMIT 5", (LIVE,)
    ).fetchall()
    print(f"excluded bench sessions (top 5, by session_id, before counting): {bench}")
    print()
    print(f"{'#':<5}{'family':<28}{'replies':>8}{'  fraction':>12}   scope")
    hits_total = 0
    for tag, name, pattern in FAMILIES:
        rx = re.compile(pattern, re.I)
        hits = sum(1 for t in replies if rx.search(t))
        hits_total += hits
        frac = hits / n if n else 0.0
        scope = "IN SCOPE" if hits else "out of scope (0 on his traffic)"
        print(f"{tag:<5}{name:<28}{hits:>8}{frac:>11.3%}   {scope}")
    print()
    hit = sum(1 for _, _, pat in FAMILIES
              if any(re.search(pat, x, re.I) for x in replies))
    print(f"families with at least one hit: {hit} of {len(FAMILIES)}")

    # ------------------------------------------------------------------
    # AN ALL-TIME COUNT IS NOT A CURRENT RATE, and on this population the
    # difference is the whole answer. The table above pools 17 days across
    # several fixes: task 77 deleted the stale Self lines, and the history
    # echo that kept a coinage alive was cut. Three of the four largest
    # all-time families have not been said since. A bench that set its
    # targets on the all-time column would chase phrases the robot has
    # already stopped using -- the era fault CLAUDE.md records, in a new
    # place.
    # ------------------------------------------------------------------
    CUT = "2026-09-22"          # after task 77's Self-line deletions
    dated = [(ts, t or "") for ts, t in conn.execute(
        "SELECT ts, text FROM turns WHERE session_id = ? AND role = 'assistant'",
        (LIVE,))]
    recent = [t for ts, t in dated if ts[:10] >= CUT]
    print()
    print(f"=== THE SAME FAMILIES SINCE {CUT} (n = {len(recent)}) ===")
    print(f"{'#':<5}{'family':<28}{'all':>6}{'recent':>8}{'rate':>9}  last seen")
    for tag, name, pattern in FAMILIES:
        rx = re.compile(pattern, re.I)
        seen = [ts for ts, t in dated if rx.search(t)]
        rec = sum(1 for t in recent if rx.search(t))
        last = max(seen)[:10] if seen else "-"
        rate = rec / len(recent) if recent else 0.0
        flag = "  EXTINCT" if seen and last < CUT else ""
        print(f"{tag:<5}{name:<28}{len(seen):>6}{rec:>8}{rate:>8.2%}  {last}{flag}")


if __name__ == "__main__":
    main()
