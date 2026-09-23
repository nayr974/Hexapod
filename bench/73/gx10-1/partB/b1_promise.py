#!/usr/bin/env python3
"""Task 73 Part B.1 -- THE PROMISE PREDICATE, and the four conditional counts.

WHAT THIS PRODUCES
------------------
    $ python3 b1_promise.py
    the population size (promise turns / with a tool_loop row / kept a call),
    the four conditional counts (kept-after-kept, missed-after-kept,
    kept-after-missed, missed-after-missed) for three populations, the split by
    thinking flag, and the consecutive-miss runs.

    $ python3 b1_promise.py --csv > promise-turns.csv
    the run-id list: one row per promise turn, with its outcome.  This file is
    the artefact that makes the population REBUILDABLE.  The brief's own
    144/134/72 could not be checked because no such list was ever written.

WHY THE PREDICATE IS THE FINDING
--------------------------------
The population is defined BY CAUSE -- assistant turns that OPEN with a
look-it-up promise -- and never cleaned by value.  A conditional rate over the
wrong population is worse than no conditional rate, so the predicate is stated
here in runnable form rather than in prose.  It gives 173 / 164 / 96 (59 %
kept).  The brief quotes 144 / 134 / 72 (54 %) from a predicate that is not
recorded anywhere in the repo and could not be reproduced; the two are not
even nested (see README.md).

`kept` is NOT in dispute: `tool_loop.calls > 0` reproduces the brief's own
contrast figure (428 turns offered the 9-tool set, 40 kept) EXACTLY.

READ-ONLY.  No request leaves the box.  `ts` is a COLUMN on `ledger`; the JSON
of a `tool_loop` row has no `ts` key at all (0 of 3,616), so
`json_extract(json,'$.ts')` silently returns zero rows on this event.
"""
import sqlite3, re, sys, json as J
from collections import Counter, defaultdict

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

# --------------------------------------------------------------------------
# THE PREDICATE
# --------------------------------------------------------------------------
#: leading cues are peeled so that "[EMOTION:thinking] Let me look at ..."
#: still counts as OPENING with a promise.
TAG = re.compile(r'^(?:\s*\[[A-Z_]+:[^\]]*\]\s*)+')

VERBS = (r"(look|check|pull|search|find|dig|read|grab|see|ground|fetch|retrieve"
         r"|take a look|have a look|go look|go and look)")

#: (A) the turn buys time without naming the act
RE_TIME = re.compile(r"^(?:(?:give me|gimme) (?:a )?(?:sec|second|moment|minute)"
                     r"|one sec(?:ond)?|hang on|hold on|two secs|checking\b)", re.I)
#: (B) the turn states the intent to go and look
RE_INTENT = re.compile(r"^(?:let me|lemme|i'?ll|i am going to|i'?m going to|i'?m gonna"
                       r"|gonna|going to)\s+"
                       r"(?:actually\s+|just\s+|quickly\s+|really\s+|go\s+|properly\s+)*"
                       + VERBS, re.I)

def strip_tags(text: str) -> str:
    prev, t = None, text.lstrip()
    while prev != t:
        prev = t; t = TAG.sub('', t).lstrip()
    return t.strip()

def is_promise(text) -> bool:
    if text is None:
        return False
    t = strip_tags(text)
    return bool(RE_TIME.match(t) or RE_INTENT.match(t))

def promise_sentence(text: str, limit: int = 72) -> str:
    """The promise clause only -- never the body of the turn.  Conversation is
    not dumped into results; only the sentence the population is defined by."""
    t = strip_tags(text)
    cut = len(t)
    # the first sentence only.  The em-dash clause is kept: it is part of the
    # robot's own promise sentence, which is what the population is defined by.
    for mark in ('\n', '. ', '.\n', '.['):
        i = t.find(mark)
        if 0 <= i < cut:
            cut = i + (1 if mark.startswith('.') else 0)
    return ' '.join(t[:min(cut, limit)].split())

# --------------------------------------------------------------------------
def load(db: str = DB):
    """Return (connection, population).  Each population row is a dict."""
    c = sqlite3.connect(db, uri=True)
    tool_loop = defaultdict(list)
    for rid, js in c.execute(
            "select json_extract(json,'$.run_id'), json from ledger "
            "where json_extract(json,'$.event')='tool_loop'"):
        tool_loop[rid].append(J.loads(js))
    pop = []
    for tid, ts, sess, seq, text, rid in c.execute(
            "select id, ts, session_id, turn_seq, text, run_id from turns "
            "where role='assistant' and text is not null order by ts"):
        if not is_promise(text):
            continue
        rows = tool_loop.get(rid or "", [])
        pop.append(dict(id=tid, ts=ts, sess=sess, seq=seq, run=rid,
                        promise=promise_sentence(text),
                        has_tl=bool(rows),
                        kept=(sum(r["calls"] for r in rows) > 0) if rows else None,
                        offered=rows[0]["tools_offered"] if rows else None,
                        calls=sum(r["calls"] for r in rows) if rows else None))
    return c, pop

# --------------------------------------------------------------------------
#: the thinking flag is NOT in the store.  Its only per-boot record is
#: brain.log's own config line, which commit 7ad98be9 added on 2026-09-17.
#: Before that timestamp the flag is UNRECORDED and is not imputed as "off".
THINK_LINE_FROM = "2026-09-17T22:27:57Z"
THINK_ON_WINDOWS = [("2026-09-17T22:27:57Z", "2026-09-17T23:09:19Z")]
def thinking_for(ts):
    if ts < THINK_LINE_FROM:
        return "unrecorded"
    return "on" if any(a <= ts < b for a, b in THINK_ON_WINDOWS) else "off"

def crosstab(pop):
    """The four counts.  Pairs are formed INSIDE a session_id -- the identity
    column -- and never across one.  Turns with no tool_loop row have no
    outcome and are excluded from the pairing entirely."""
    bysess = defaultdict(list)
    for p in pop:
        bysess[p["sess"]].append(p)
    tab, noprior, pairs = Counter(), 0, []
    for _, rows in bysess.items():
        rows.sort(key=lambda r: r["ts"])
        prev = None
        for p in rows:
            if not p["has_tl"]:
                continue
            if prev is None:
                noprior += 1
            else:
                tab[("kept" if prev["kept"] else "missed",
                     "kept" if p["kept"] else "missed")] += 1
                pairs.append((prev, p))
            prev = p
    return tab, noprior, pairs

def show(tab, noprior=None, indent=""):
    kk, mk = tab[("kept", "kept")], tab[("kept", "missed")]
    km, mm = tab[("missed", "kept")], tab[("missed", "missed")]
    print(f"{indent}kept-after-kept     {kk:4}")
    print(f"{indent}missed-after-kept   {mk:4}   miss rate after a KEPT call : "
          f"{mk/max(kk+mk,1):.0%}  (n={kk+mk})")
    print(f"{indent}kept-after-missed   {km:4}")
    print(f"{indent}missed-after-missed {mm:4}   miss rate after a MISS      : "
          f"{mm/max(km+mm,1):.0%}  (n={km+mm})")
    if noprior is not None:
        print(f"{indent}(first promise turn of its session, no prior: {noprior})")

# --------------------------------------------------------------------------
def main():
    c, P = load()
    if "--csv" in sys.argv:
        print("turn_id,ts,session_id,run_id,tools_offered,calls,outcome,promise_sentence")
        for p in P:
            out = ("no_tool_loop" if not p["has_tl"]
                   else ("kept" if p["kept"] else "missed"))
            s = p["promise"].replace('"', "'")
            print(f'{p["id"]},{p["ts"]},{p["sess"]},{p["run"] or ""},'
                  f'{p["offered"] if p["offered"] is not None else ""},'
                  f'{p["calls"] if p["calls"] is not None else ""},{out},"{s}"')
        return

    print(f"promise turns                : {len(P)}")
    print(f"  with a tool_loop row       : {sum(1 for p in P if p['has_tl'])}")
    kept = sum(1 for p in P if p['has_tl'] and p['kept'])
    print(f"  of those, kept a call      : {kept} "
          f"({kept/sum(1 for p in P if p['has_tl']):.0%})")
    print()

    # the `kept` definition, validated against the brief's own second figure
    n9, k9 = c.execute(
        "select count(*), sum(json_extract(json,'$.calls')>0) from ledger "
        "where json_extract(json,'$.event')='tool_loop' "
        "  and json_extract(json,'$.tools_offered')=9").fetchone()
    print(f"CONTROL on the `kept` definition: turns offered the 9-tool set = {n9}, "
          f"kept = {k9}  (the brief's 428 / 40 -- EXACT)")
    print()

    pop = [p for p in P if p["has_tl"]]
    for sub, label in [
            (pop, "all sessions"),
            ([p for p in pop if p["sess"] != "bench19-speak"],
             "bench19-speak excluded (a synthetic replay harness -- see README)"),
            ([p for p in pop if p["sess"] == "reachy"],
             "session 'reachy' only (the live conversation)")]:
        t, n, _ = crosstab(sub)
        print(f"=== B.1  {label} ===")
        show(t, n)
        print()

    print("=== B.1 split (a): thinking flag for the request  (X: from brain.log, "
          "not the store) ===")
    for flag in ("unrecorded", "off", "on"):
        s = [p for p in pop if thinking_for(p["ts"]) == flag]
        if not s:
            print(f"-- thinking {flag}: 0 promise turns  <-- no contrast exists")
            continue
        t, n, _ = crosstab(s)
        print(f"-- thinking {flag}: {len(s)} promise turns")
        show(t, n, indent="   ")
    print()

    print("=== consecutive-miss runs (>= 3), by session ===")
    bysess = defaultdict(list)
    for p in pop:
        bysess[p["sess"]].append(p)
    for k, rows in bysess.items():
        rows.sort(key=lambda r: r["ts"])
        cur = []
        for p in rows:
            if not p["kept"]:
                cur.append(p)
            else:
                if len(cur) >= 3:
                    print(f"  {k:14} {len(cur):3} misses  {cur[0]['ts']} .. {cur[-1]['ts']}")
                cur = []
        if len(cur) >= 3:
            print(f"  {k:14} {len(cur):3} misses  {cur[0]['ts']} .. {cur[-1]['ts']}")

if __name__ == "__main__":
    main()
