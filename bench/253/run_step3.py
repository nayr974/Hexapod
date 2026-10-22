#: 253 step 3: the twenty-sentence reproducibility arm. gx10-1 orchestrator.
#:
#: WHAT THIS DOES NOT DO, on purpose:
#:   * it does not contain the twenty sentences. They are results 253 section
#:     5.1's, fixed before any call, and are PARSED from the committed file.
#:     A set of mine would void the pre-registration it is meant to test.
#:   * it does not evaluate section 5.2's two clauses. It writes the raw data.
#:     The clause arithmetic is written separately against 5.2's literal text,
#:     because "36 of 40" has more than one reading over 20 sentences asked
#:     twice and guessing which would decide the verdict by assumption.
#:   * it never prints, logs or argv-passes BRAIN_DECISION_KEY.
#:
#: It asks via the COMMITTED code path -- DecisionClient plus the question as
#: 253 declares it -- so the arm measures the shipped question and not a
#: hand-rolled HTTP call that could differ in instructions or parsing.
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path


def env_getter(env_file: Path):
    """Resolve ONE name at a time, by name, and never materialise the file."""
    def get(name: str, default=None):
        if not env_file.exists():
            return default
        pat = re.compile(rf"^{re.escape(name)}=(.*)$")
        found = default
        for line in env_file.read_text().splitlines():
            m = pat.match(line)
            if m:
                found = m.group(1).strip().strip('"').strip("'")
        return found
    return get


def parse_sentences(results: Path) -> list[dict]:
    """Section 5.1's table, asserted into the shape the arm requires.

    Refuses rather than repairs: a pre-registration that does not parse is a
    finding, not something to pad out to twenty.
    """
    text = results.read_text()
    m = re.search(r"^###+\s*5\.1\b.*?$(.*?)^###+\s", text,
                  re.S | re.M)
    if not m:
        sys.exit("REFUSING: no section 5.1 found in %s" % results)
    block = m.group(1)

    #: THE TABLE IS FOUR COLUMNS AND TWO SENTENCES PER LINE:
    #: `| # | dismissal (aimed at the robot) | # | false friend |`
    #: so TEN lines carry TWENTY sentences, 1-10 in column 1 and 11-20 in
    #: column 3. My first version read column 1 only, got ten rows numbered
    #: 1-10, and REFUSED -- which is the whole reason the refusal exists: it
    #: would otherwise have run 20 calls on half the set and called them 40.
    #: There is NO expected-verdict column; the arm is implied by the column a
    #: sentence sits in, so that is what is recorded, verbatim, and nothing is
    #: inferred about what the answer ought to be.
    header = None
    for line in block.splitlines():
        if line.strip().startswith("|") and "false friend" in line:
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            break
    if header is None or len(header) != 4:
        sys.exit("REFUSING: section 5.1's header is not the four-column form "
                 "this arm was written against; got %r" % (header,))

    rows = []
    for line in block.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4 or not cells[0].isdigit() or not cells[2].isdigit():
            continue
        rows.append({"n": int(cells[0]), "text": cells[1],
                     "arm": "dismissal", "column": header[1]})
        rows.append({"n": int(cells[2]), "text": cells[3],
                     "arm": "false_friend", "column": header[3]})
    rows.sort(key=lambda r: r["n"])
    ns = [r["n"] for r in rows]
    if ns != list(range(1, 21)):
        sys.exit("REFUSING: section 5.1 parsed %d row(s) numbered %r; "
                 "the pre-registration fixes 1-20 and this arm will not "
                 "renumber, pad or drop" % (len(rows), ns))
    arms = {}
    for r in rows:
        arms[r["arm"]] = arms.get(r["arm"], 0) + 1
    if arms != {"dismissal": 10, "false_friend": 10}:
        sys.exit("REFUSING: section 5.1 is not ten and ten; got %r" % (arms,))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="worktree at 253's commit")
    ap.add_argument("--out", required=True, help="artefact path")
    ap.add_argument("--env-file", default=os.path.expanduser(
        "~/.config/hexapod/brain.env"))
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true",
                    help="parse and report readiness; make NO calls")
    a = ap.parse_args()

    repo = Path(a.repo)
    sys.path[:0] = [str(repo / p / "src") for p in
                    ("brain", "mind", "perception", "body")]

    import brain  # noqa: E402
    assert str(repo) in brain.__file__, (
        "import site %s is not under %s" % (brain.__file__, repo))

    from brain.decision import questions as Q  # noqa: E402
    from brain.decision.client import DecisionClient  # noqa: E402

    # The question 253 declares. Located by KIND, never rebuilt here.
    dismissal = next((q for q in Q.ALL_QUESTIONS if q.kind == "dismissal"),
                     None)
    if dismissal is None:
        sys.exit("REFUSING: no question of kind 'dismissal' in "
                 "ALL_QUESTIONS at %s -- 253 is not in this worktree"
                 % (repo,))
    floor = float(Q.DEFAULT_MIN_P[dismissal.kind])

    results = next(repo.glob("docs/results/253-*.md"), None)
    if results is None:
        sys.exit("REFUSING: no docs/results/253-*.md in %s" % repo)
    rows = parse_sentences(results)

    get = env_getter(Path(a.env_file))
    url = get("BRAIN_DECISION_URL")
    key = get("BRAIN_DECISION_KEY")
    print("question kind   : %s" % dismissal.kind)
    print("options         : %r" % (tuple(dismissal.options),))
    print("floor           : %.3f  (DEFAULT_MIN_P, env may override)" % floor)
    print("sentences       : %d, numbered 1-20, from %s section 5.1"
          % (len(rows), results.name))
    print("decision URL    : configured=%s len=%s  (value NOT printed)"
          % (bool(url), len(url) if url else 0))
    print("decision KEY    : configured=%s len=%s  (value NEVER printed)"
          % (bool(key), len(key) if key else 0))
    longest = max(rows, key=lambda r: len(r["text"]))
    print("longest sentence: %d chars (n=%d)" % (len(longest["text"]),
                                                 longest["n"]))
    if a.dry_run:
        print("DRY RUN: parsed and ready; no calls made")
        return 0

    #: `max_state_chars` REFUSES an over-long state at the client rather
    #: than sending it (client.py:376). The twenty are short, but the bound
    #: is printed so a future longer set cannot be silently truncated.
    client = DecisionClient.from_env(get)
    if client is None:
        sys.exit("REFUSING: DecisionClient.from_env returned None on the box "
                 "that holds the config -- that is a finding, not a reason to "
                 "hand-roll the call")

    recs = []
    for r in rows:
        for rep in range(1, a.repeats + 1):
            #: `decide(state, question)` -- that argument order, and it
            #: BLOCKS and NEVER RAISES (client.py:363). Its docstring
            #: sanctions exactly this caller: "a sync caller that is not on
            #: the loop may use it". A None is an answer here, not an error.
            t0 = time.monotonic()
            d = client.decide(r["text"], dismissal)
            wall_ms = (time.monotonic() - t0) * 1000.0
            recs.append({
                "n": r["n"], "repeat": rep, "arm": r["arm"], "column": r["column"],
                "chosen": getattr(d, "chosen", None),
                #: `top_p` is a PROPERTY over `probs`, which sums to 1;
                #: there is no `.p`. `probs` is kept whole because clause 2
                #: turns on whether the FIRST answer was informative, and
                #: that may need the full distribution rather than its max.
                "top_p": (d.top_p if d is not None else None),
                "probs": (dict(d.probs) if d is not None else None),
                #: TWO latencies on purpose: the service's own number and my
                #: wall clock around the call. They answer different
                #: questions and a single figure would hide the client's
                #: share. gx10-2 asked for the spread; this is the honest
                #: form of it.
                "latency_ms": (d.latency_ms if d is not None else None),
                "wall_ms": round(wall_ms, 3),
                "state_chars": (d.state_chars if d is not None
                                else len(r["text"])),
                "clears_floor": bool(d is not None and d.clears(floor)),
            })
            print("  %2d/%d  %-14s top_p=%-6s svc=%-6s wall=%7.1f ms" % (
                r["n"], rep, recs[-1]["chosen"], recs[-1]["top_p"],
                recs[-1]["latency_ms"], wall_ms))

    Path(a.out).write_text(json.dumps({
        "question": dismissal.kind,
        "options": list(dismissal.options),
        "floor": floor,
        "repeats": a.repeats,
        "results_file": results.name,
        "records": recs,
    }, indent=2))
    print("wrote %s  (%d records)" % (a.out, len(recs)))
    print("CLAUSES NOT EVALUATED HERE: section 5.2 decides, against its own "
          "literal wording, from this artefact.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
