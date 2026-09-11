#!/usr/bin/env python3
"""How often does a clause reach the speaker carrying an UNTERMINATED tag?

READ-ONLY. The store is opened `file:...?mode=ro` with `PRAGMA query_only=ON`
and no statement in this file writes: it is run against the database the live
brain is serving from.

    uv run python bench/30/gx10-1/tag_split_prevalence.py --since 2026-09-11

WHAT THIS IS EVIDENCE OF, AND WHAT IT IS NOT
--------------------------------------------
**This is a RECONSTRUCTION, not a record.** `tts_trace` stores a clause's
LENGTH (`ClauseMark.as_row` writes `chars`) and not its text, so what the
speaker was actually handed is not in the store at all. Every clause printed
below was produced HERE, by replaying the stored assistant reply through the
live `ClauseCutter` -- so a defect this script reports is a defect the cutter
would produce on that reply, not one the store witnessed.

Two consequences, and neither is a footnote:

1. The recorded number is ambiguous in exactly the way that matters. Clause 0
   of run `rc6c907da4b13` is recorded as `chars: 15`. `"Ryan. Eighteen."` and
   `"Ryan. [EMOTION:"` are both fifteen characters. The row cannot tell them
   apart, so neither can any query over it.
2. The replay has to invent the delta boundaries, because those are not stored
   either -- and where the boundaries fall is the whole of whether a tag is
   split. This script therefore sweeps them (`--delta-sizes`) and reports the
   WORST case over the sweep, which is an upper bound on the reply's exposure
   and not a count of what happened.

`ClauseMark.text` (task 32) puts the clause text on the row from now on, so
this question becomes answerable from record after the next brain restart.
**Until then, treat every number below as an estimate**, and read the run ids
and clause text -- printed in full -- rather than the totals. A count is not
evidence.

WHAT IT COUNTS
--------------
A clause is OFFENDING when, after `shape_text`, it contains an unterminated
`[`: a `[` with no `]` after it. That covers both halves of what run
`rc6c907da4b13` did -- a clause that ENDS inside a tag (`'Ryan. [EMOTION:'`,
the forced cut landing on the colon) and a clause that merely contains one.
It ALSO counts a clause carrying a WHOLE tag the strip should have removed
(`leaked_tag`) -- `[EMOTION:angry]` reaching the engine, which reads it aloud.
That is the other half of what run `rc6c907da4b13` did: its clauses 6, 9 and
10 each OPEN with one. A free-form bracketed cue that the strip leaves on
purpose (`[whisper]`, `[long pause]`; `prompts/AGENTS.md` "Voice delivery") is
counted separately and is NOT a defect.

THE TWO ARMS
------------
Each reply is replayed twice, and the difference is the fix:

  `live`    the code in this checkout -- `VoiceSession._on_delta`'s tag carry
            plus `ClauseCutter.cuttable`'s hold-back.
  `pre-fix` the same cutter with the hold-back defeated
            (`open_tag_max_chars=0`) and no carry, which is `_on_delta` as it
            was when the recorded runs were spoken.

The `pre-fix` column is what the day's replies WOULD have exposed; the `live`
column should be empty, and an entry in it is a hole in the fix.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sqlite3
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "brain" / "src"))

from brain.context.emotion_tags import parse_tags, strip_tags  # noqa: E402
from brain.gateway_voice.tts import (  # noqa: E402
    EMIT_END_OF_STREAM,
    ClauseCutter,
    emit_reason_of,
    open_tag_at,
    shape_text,
)

DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"
DEFAULT_DELTA_SIZES = (1, 2, 3, 4, 5, 6, 8, 12)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="tag_split_prevalence.py",
        description=(
            "Replay the day's stored assistant replies through the live "
            "ClauseCutter and report clauses that begin with or contain an "
            "unterminated tag. Read-only; a reconstruction, not a record."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--store",
        default=os.environ.get("BRAIN_STORE_PATH", DEFAULT_STORE),
        help=f"path to hexapod.db (default: {DEFAULT_STORE})",
    )
    parser.add_argument("--since", default="", metavar="ISO", help="turns with ts >= this")
    parser.add_argument("--until", default="", metavar="ISO", help="turns with ts < this")
    parser.add_argument("--session", default="", metavar="ID", help="only this session_id")
    parser.add_argument(
        "--floor",
        type=int,
        default=37,
        metavar="N",
        help=(
            "the session cutter's first-cut floor in spoken characters "
            "(default 37, which is BRAIN_FIRST_CLAUSE_MIN_S=2.0 through "
            "PacingConfig.first_clause_min_chars, the value live on this box "
            "when run rc6c907da4b13 was spoken). Not read from the "
            "environment: this script must not depend on brain.env."
        ),
    )
    parser.add_argument(
        "--delta-sizes",
        default=",".join(str(n) for n in DEFAULT_DELTA_SIZES),
        metavar="N,N,...",
        help=(
            "delta sizes to sweep, in characters. The real boundaries are not "
            "stored, so the worst case over this sweep is reported."
        ),
    )
    parser.add_argument(
        "--max-replies", type=int, default=0, metavar="N", help="stop after N replies (0 = all)"
    )
    parser.add_argument(
        "--quiet", action="store_true", help="totals only; no per-clause evidence"
    )
    return parser.parse_args(argv)


def connect_readonly(path: str) -> sqlite3.Connection:
    """`file:...?mode=ro`. Anything that would write raises instead."""
    resolved = pathlib.Path(path).expanduser()
    if not resolved.exists():
        sys.exit(f"no store at {resolved}")
    con = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    con.execute("PRAGMA query_only = ON")
    return con


def replies(con: sqlite3.Connection, args: argparse.Namespace) -> list[dict]:
    """The stored assistant replies, newest last.

    `turns.text` is the reply as the run engine finalised it -- the raw model
    text, tags included, which is what the voice session was fed delta by
    delta. It is the only copy of a reply's words the store holds.
    """
    sql = ["select id, ts, session_id, run_id, text from turns where role = 'assistant'"]
    params: list[object] = []
    if args.since:
        sql.append("and ts >= ?")
        params.append(args.since)
    if args.until:
        sql.append("and ts < ?")
        params.append(args.until)
    if args.session:
        sql.append("and session_id = ?")
        params.append(args.session)
    sql.append("order by id")
    out = []
    for row_id, ts, session_id, run_id, text in con.execute(" ".join(sql), params):
        if not (text or "").strip():
            continue
        out.append(
            {
                "id": row_id,
                "ts": ts,
                "session_id": session_id,
                "run_id": run_id or "-",
                "text": text,
            }
        )
        if args.max_replies and len(out) >= args.max_replies:
            break
    return out


def deltas(text: str, size: int) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


def replay(text: str, size: int, *, floor: int, live: bool) -> list:
    """One reply through the session's path, at one delta size.

    `live` is this checkout: `_on_delta`'s tag carry and the cutter's
    hold-back. `not live` is the path as it was when the stored runs were
    spoken -- per-delta `parse_tags` with no carry, and no hold-back.
    """
    cutter = ClauseCutter(
        first_min_chars=floor, **({} if live else {"open_tag_max_chars": 0})
    )
    out, carry, at_head = [], "", True
    for delta in deltas(text, size):
        if live:
            delta, carry = carry + delta, ""
            start = open_tag_at(delta)
            if start is not None:
                carry, delta = delta[start:], delta[:start]
        speech, _tags = parse_tags(delta, head=at_head)
        if delta.strip():
            at_head = False
        out += cutter.feed(speech)
    if carry:  # `_flush_tag_carry`: the run ended with an unmatched `[`
        out += cutter.feed(parse_tags(carry, head=at_head)[0])
    out += cutter.flush(EMIT_END_OF_STREAM)
    return out


def offence(clause: str) -> str:
    """How a clause is bracketed. Four answers, and only two are defects.

    * `"unterminated"` -- a `[` with no `]` after it. The forced cut landing
      inside a tag (`'Ryan. [EMOTION:'`) is this, and so is a clause that
      merely trails off into one.
    * `"leaked_tag"` -- a WHOLE tag the strip is supposed to remove
      (`strip_tags` would change the clause). `[EMOTION:angry]` reaching the
      speaker is this: run `rc6c907da4b13`'s clauses 6, 9 and 10 each OPENED
      with one, and the engine reads them aloud -- "an `[super happy]` left in
      `input` is read out loud" (`gateway_voice/tts.py`, lesson 3).
    * `"cue"` -- a whole bracket the strip deliberately leaves: `[whisper]`,
      `[laughing]`, `[long pause]`. `prompts/AGENTS.md` "Voice delivery" makes
      those spoken text that steers the voice, so they are NOT a defect and are
      counted only so the two are never added together.
    * `""` -- no bracket at all.
    """
    said = shape_text(str(clause))
    if open_tag_at(said, max_chars=-1) is not None:
        return "unterminated"
    if "[" not in said:
        return ""
    return "leaked_tag" if strip_tags(said) != said else "cue"


def scan(reply: dict, sizes: list[int], *, floor: int, live: bool) -> dict:
    """The WORST delta size for this reply, and what it produced there.

    Worst because the real boundaries are unknown: the answer to "could this
    reply have been spoken with a half tag in it" is yes if any boundary
    placement does it.
    """
    worst: dict = {"size": sizes[0], "bad": [], "cues": 0, "clauses": 0}
    for size in sizes:
        clauses = replay(reply["text"], size, floor=floor, live=live)
        bad: list = []
        cues = 0
        for index, clause in enumerate(clauses):
            kind = offence(clause)
            if kind in ("unterminated", "leaked_tag"):
                bad.append((index, kind, emit_reason_of(clause), shape_text(str(clause))))
            elif kind == "cue":
                cues += 1
        if len(bad) > len(worst["bad"]) or not worst["clauses"]:
            worst = {"size": size, "bad": bad, "cues": cues, "clauses": len(clauses)}
    return worst


def report(name: str, rows: list[dict], args: argparse.Namespace, *, live: bool) -> dict:
    print()
    print("=" * 78)
    print(f"{name}  --  {len(rows)} replies")
    print("=" * 78)
    sizes = [int(n) for n in args.delta_sizes.split(",") if n.strip()]
    replies_hit = clause_zero_hit = cues = 0
    kinds = {"unterminated": 0, "leaked_tag": 0}
    for reply in rows:
        found = scan(reply, sizes, floor=args.floor, live=live)
        cues += found["cues"]
        if not found["bad"]:
            continue
        replies_hit += 1
        for _index, kind, _reason, _text in found["bad"]:
            kinds[kind] += 1
        if any(index == 0 for index, _k, _r, _t in found["bad"]):
            clause_zero_hit += 1
        if args.quiet:
            continue
        print()
        print(
            f"  run {reply['run_id']}  turn {reply['id']}  {reply['ts']}  "
            f"session {reply['session_id']}  (worst at delta size {found['size']})"
        )
        for index, kind, reason, text in found["bad"]:
            print(
                f"      clause {index:>2}  {kind:<13} {reason:<13} {len(text):>4}  {text!r}"
            )
    total = kinds["unterminated"] + kinds["leaked_tag"]
    # The sweep, spelled out. The summary above is the WORST size, which is an
    # upper bound; this is the shape of the bound, and at 12 characters a tag
    # is often whole in one delta while at 1 it never is. The real boundaries
    # are Tier A's tokens and are not stored, so the truth is inside this row.
    print()
    print("    by delta size (replies with tag text in a clause):")
    for size in sizes:
        hit = sum(
            1
            for reply in rows
            if any(
                offence(clause) in ("unterminated", "leaked_tag")
                for clause in replay(reply["text"], size, floor=args.floor, live=live)
            )
        )
        print(f"      {size:>3} chars  {hit:>4} / {len(rows)}")
    print()
    print(f"    replies with tag text in a clause            : {replies_hit} / {len(rows)}")
    print(f"    clauses ending inside a tag (unterminated)   : {kinds['unterminated']}")
    print(f"    clauses carrying a whole leaked tag          : {kinds['leaked_tag']}")
    print(f"    replies where CLAUSE 0 carried tag text      : {clause_zero_hit}")
    print(f"    free-form cues (deliberate, NOT a defect)    : {cues}")
    return {"replies": replies_hit, "clauses": total, "clause_zero": clause_zero_hit,
            "unterminated": kinds["unterminated"], "leaked": kinds["leaked_tag"]}


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    con = connect_readonly(args.store)
    rows = replies(con, args)
    print(f"store   {pathlib.Path(args.store).expanduser()} (read-only)")
    print(f"replies {len(rows)}"
          + (f"  since {args.since}" if args.since else "")
          + (f"  until {args.until}" if args.until else ""))
    print(f"floor   {args.floor} spoken characters   delta sizes {args.delta_sizes}")
    print()
    print("RECONSTRUCTION. `tts_trace` stores clause LENGTHS and not clause text, and")
    print("the delta boundaries are not stored either, so every clause below was")
    print("produced by replaying the stored reply through the live ClauseCutter at the")
    print("worst delta size in the sweep. It is an upper bound on what the day's")
    print("replies exposed, not a record of what was said. `ClauseMark.text` puts the")
    print("real text on the row from the next brain restart onward.")

    pre = report("PRE-FIX PATH (no tag carry, no hold-back)", rows, args, live=False)
    now = report("LIVE PATH (this checkout)", rows, args, live=True)

    print()
    print("=" * 78)
    print(
        f"pre-fix {pre['clauses']} offending clauses in {pre['replies']} replies "
        f"({pre['unterminated']} unterminated, {pre['leaked']} leaked whole); "
        f"live {now['clauses']} in {now['replies']} "
        f"({now['unterminated']} unterminated, {now['leaked']} leaked whole)"
    )
    print(
        "A residue of `unterminated` on the LIVE arm is expected and is not a "
        "hole in the fix\nWHEN the reply itself ends on a `[`: the hold-back's "
        "second release condition is\nthe end of the stream, and a literal `[` "
        "must never be swallowed. Read the\nclause text above and check the "
        "reply's last characters before calling it a defect."
    )
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
