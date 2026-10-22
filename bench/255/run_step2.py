#: 255 step 2: the four held-out sets, asked twice each. gx10-1 orchestrator.
#:
#: WHAT THIS DOES NOT DO, on purpose, following `bench/253/run_step3.py`:
#:   * it does not contain the items. They are `bench/255/holdout.json`'s,
#:     fixed in results 255 section 5 before any call, and are READ from the
#:     committed file. A set of mine would void the pre-registration.
#:   * it does not evaluate section 5.8's floor search or its three
#:     no-floor outcomes. It writes the raw record. The arithmetic is applied
#:     separately against 5.8's literal wording, because a runner that both
#:     measures and judges can quietly decide the verdict by assumption --
#:     253's lesson, where "36 of 40" had three readings over one artefact.
#:   * it never prints, logs or argv-passes BRAIN_DECISION_KEY.
#:   * it does not call `consume`. 5.8 requires `cleared` and
#:     `chosen_in_acting_set` computed SEPARATELY, and `consume`'s control
#:     flow tests the floor first (`questions.py:201`) and the allowed set
#:     second (`:203`), so routing through it would attribute every double
#:     failure to the floor.
#:
#: It asks via the COMMITTED path -- `DecisionClient` plus each question as
#: `ALL_QUESTIONS` declares it, located BY KIND and never rebuilt here.
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

assert __file__.endswith("run_step2.py"), __file__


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


#: THE SETS ARE ACCEPTED ONLY IF THE COMMITTED CHECKER ACCEPTS THEM. Reusing
#: `bench/255/validate_holdout.py` rather than re-deriving its checks is the
#: point: a second implementation of "is this set the pre-registered one" is a
#: second place for the answer to live. Its exit is read on its own line,
#: never through a pipe.
def precondition(repo: Path, holdout: Path, py: str, env: dict) -> None:
    checker = repo / "bench" / "255" / "validate_holdout.py"
    if not checker.exists():
        sys.exit("REFUSING: %s is missing -- this worktree does not hold "
                 "255 step 2's committed checker" % checker)
    proc = subprocess.run([py, str(checker), str(holdout)],
                          cwd=str(repo), env=env,
                          capture_output=True, text=True)
    code = proc.returncode
    tail = "\n".join(proc.stdout.strip().splitlines()[-3:])
    print("precondition: validate_holdout.py exit %d" % code)
    print("  %s" % tail.replace("\n", "\n  "))
    if code != 0:
        sys.exit("REFUSING: the committed checker rejected the set (exit %d); "
                 "a run against a set that is not the pre-registered one "
                 "measures nothing" % code)


def load_items(holdout: Path) -> dict:
    data = json.loads(holdout.read_text())
    sets = data.get("sets") if isinstance(data, dict) else None
    meta = data.get("questions") if isinstance(data, dict) else None
    #: **THE SHAPE IS READ AT THE WRITER AND NOT GUESSED.** My first version
    #: looked for `sets[kind]["items"]` and the file holds `sets[kind]` as the
    #: list itself, with the acting sets under `questions[kind]`; the refusal
    #: below is the only reason that guess did not become 160 calls against a
    #: half-read file. Shape is asserted and never repaired: a
    #: pre-registration that does not parse is a finding.
    if not isinstance(sets, dict) or not isinstance(meta, dict):
        sys.exit("REFUSING: %s needs `sets` and `questions` mappings; got "
                 "top-level keys %r"
                 % (holdout, sorted(data) if isinstance(data, dict) else type(data)))
    if len(sets) != 4 or sorted(sets) != sorted(meta):
        sys.exit("REFUSING: %d kind(s) in `sets` %r against %r in `questions`"
                 % (len(sets), sorted(sets), sorted(meta)))
    for kind, items in sorted(sets.items()):
        if not isinstance(items, list) or len(items) != 20:
            sys.exit("REFUSING: %s holds %r item(s), not 20"
                     % (kind, len(items) if isinstance(items, list) else items))
        classes: dict[str, int] = {}
        for it in items:
            classes[it.get("class", "?")] = classes.get(it.get("class", "?"), 0) + 1
        if classes != {"positive": 10, "false_friend": 10}:
            sys.exit("REFUSING: %s is not ten and ten; got %r" % (kind, classes))
        ns = sorted(int(it["n"]) for it in items)
        if ns != list(range(1, 21)):
            sys.exit("REFUSING: %s is numbered %r; 5.8 fixes 1-20 and this "
                     "arm will not renumber, pad or drop" % (kind, ns))
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="worktree at the 255 commit")
    ap.add_argument("--out", required=True, help="artefact path")
    ap.add_argument("--env-file", default=os.path.expanduser(
        "~/.config/hexapod/brain.env"))
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--kinds", default="",
                    help="comma-separated kinds; default all four")
    ap.add_argument("--first-n", type=int, default=0,
                    help="only items with n <= this, for 5.8's fresh-process "
                         "control; 0 means all twenty")
    ap.add_argument("--dry-run", action="store_true",
                    help="parse, validate and report readiness; NO calls")
    a = ap.parse_args()

    repo = Path(a.repo).resolve()
    sys.path[:0] = [str(repo / p / "src") for p in
                    ("brain", "mind", "perception", "body")]

    import brain  # noqa: E402
    assert str(repo) in brain.__file__, (
        "import site %s is not under %s" % (brain.__file__, repo))

    from brain.decision import questions as Q  # noqa: E402
    from brain.decision.client import DecisionClient  # noqa: E402

    holdout = repo / "bench" / "255" / "holdout.json"
    if not holdout.exists():
        sys.exit("REFUSING: %s is missing -- the sets are not in this "
                 "worktree, so there is no pre-registration to run"
                 % holdout)

    env = dict(os.environ)
    env["UV_NO_SYNC"] = "1"
    env["UV_PROJECT_ENVIRONMENT"] = "/home/ryan/Repos/Hexapod/.venv"
    env["PYTHONPATH"] = ":".join(str(repo / p / "src") for p in
                                 ("brain", "mind", "perception", "body"))
    precondition(repo, holdout, sys.executable, env)
    data = load_items(holdout)

    wanted = [k.strip() for k in a.kinds.split(",") if k.strip()] or None
    questions = {}
    for kind in sorted(data["sets"]):
        q = next((x for x in Q.ALL_QUESTIONS if x.kind == kind), None)
        if q is None:
            sys.exit("REFUSING: no question of kind %r in ALL_QUESTIONS at "
                     "%s -- this worktree does not hold the question the set "
                     "was built against" % (kind, repo))
        questions[kind] = q

    #: THE ACTING SET IS THE COMMITTED ONE, AND IT IS CHECKED AGAINST THE
    #: REPO rather than trusted: `dismissal`'s and `addressed`'s are
    #: declared in `questions.py` as frozensets, so a drift between the
    #: published section and the shipped code is a refusal, not a footnote.
    declared = {"dismissal": getattr(Q, "DISMISSAL_WITHDRAWING", None),
                "addressed": getattr(Q, "ADDRESSED_SUPPRESSING", None)}
    for kind, published in sorted(
            (k, set(v.get("acting_set", [])))
            for k, v in data["questions"].items()):
        decl = declared.get(kind)
        if decl is not None and set(decl) != published:
            sys.exit("REFUSING: %s's acting set in the record is %r and the "
                     "shipped set is %r" % (kind, sorted(published),
                                            sorted(set(decl))))

    get = env_getter(Path(a.env_file))
    url = get("BRAIN_DECISION_URL")
    key = get("BRAIN_DECISION_KEY")
    print("sets            : %s" % ", ".join(
        "%s %d items floor %.2f arity %d" % (
            k, len(data["sets"][k]),
            float(Q.DEFAULT_MIN_P[k]), len(questions[k].options))
        for k in sorted(data["sets"])))
    print("decision URL    : configured=%s len=%s  (value NOT printed)"
          % (bool(url), len(url) if url else 0))
    print("decision KEY    : configured=%s len=%s  (value NEVER printed)"
          % (bool(key), len(key) if key else 0))
    kinds = [k for k in sorted(data["sets"]) if not wanted or k in wanted]
    planned = sum(len([i for i in data["sets"][k]
                       if not a.first_n or int(i["n"]) <= a.first_n])
                  for k in kinds) * a.repeats
    print("planned calls   : %d  (%d kind(s) x items x %d repeat(s))"
          % (planned, len(kinds), a.repeats))
    if a.dry_run:
        print("DRY RUN: parsed, validated and ready; no calls made")
        return 0

    client = DecisionClient.from_env(get)
    if client is None:
        sys.exit("REFUSING: DecisionClient.from_env returned None on the box "
                 "that holds the config -- that is a finding, not a reason "
                 "to hand-roll the call")

    recs = []
    for kind in kinds:
        q = questions[kind]
        acting = set(data["questions"][kind].get("acting_set", []))
        for it in sorted(data["sets"][kind], key=lambda i: int(i["n"])):
            if a.first_n and int(it["n"]) > a.first_n:
                continue
            state = it.get("state", it.get("text"))
            if not isinstance(state, str) or not state:
                sys.exit("REFUSING: %s n=%s carries no state to send"
                         % (kind, it.get("n")))
            for rep in range(1, a.repeats + 1):
                t0 = time.monotonic()
                #: `decide(state, question)` BLOCKS and NEVER RAISES
                #: (`client.py:363`); a None is an answer here, not an error.
                d = client.decide(state, q)
                wall_ms = (time.monotonic() - t0) * 1000.0
                chosen = getattr(d, "chosen", None)
                recs.append({
                    "kind": kind, "n": int(it["n"]), "repeat": rep,
                    "class": it.get("class"), "truth": it.get("truth"),
                    "truth_in_acting_set": it.get("truth_in_acting_set"),
                    "chosen": chosen,
                    "probs": (dict(d.probs) if d is not None else None),
                    "top_p": (d.top_p if d is not None else None),
                    #: The two 5.8 columns, computed INDEPENDENTLY of each
                    #: other and of `consume`. `cleared_shipped` is recorded
                    #: for the shipped floor only; every candidate floor is
                    #: applied later, from `top_p`, by the analysis.
                    "correct": (chosen == it.get("truth")) if chosen else None,
                    "chosen_in_acting_set": (chosen in acting) if chosen else None,
                    "cleared_shipped": (
                        bool(d is not None
                             and d.top_p >= float(Q.DEFAULT_MIN_P[kind]))),
                    "inert": (bool(kind == "worth" and chosen == Q.WORTH_RAISE)
                              if chosen else None),
                    "fallback_reason": getattr(d, "fallback_reason", None),
                    "latency_ms": (d.latency_ms if d is not None else None),
                    "wall_ms": round(wall_ms, 3),
                    "state_chars": (d.state_chars if d is not None
                                    else len(state)),
                })
                print("  %-10s %2d/%d  %-14s top_p=%-8s acting=%-5s svc=%-6s "
                      "wall=%7.1f ms" % (
                          kind, it["n"], rep, chosen, recs[-1]["top_p"],
                          recs[-1]["chosen_in_acting_set"],
                          recs[-1]["latency_ms"], wall_ms))

    answered = sum(1 for r in recs if r["chosen"] is not None)
    print("answered        : %d of %d call(s)" % (answered, len(recs)))
    if answered == 0:
        sys.exit("REFUSING to write an artefact of %d unanswered calls: a set "
                 "of Nones is a service finding, not a measurement of the "
                 "sets" % len(recs))
    Path(a.out).write_text(json.dumps({
        "floors_shipped": {k: float(Q.DEFAULT_MIN_P[k]) for k in kinds},
        "arity": {k: len(questions[k].options) for k in kinds},
        "options": {k: list(questions[k].options) for k in kinds},
        "acting_sets": {k: sorted(data["questions"][k].get("acting_set", []))
                        for k in kinds},
        "repeats": a.repeats,
        "holdout": "bench/255/holdout.json",
        "records": recs,
    }, indent=2))
    print("wrote %s  (%d records)" % (a.out, len(recs)))
    print("NOT EVALUATED HERE: section 5.8's floor search and its three "
          "no-floor outcomes decide from this artefact, separately.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
