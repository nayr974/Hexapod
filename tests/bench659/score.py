"""BRIEF 659's scorer: the soul bench's rows read by results 94's markers plus
the brief's own, per arm, and ten reply pairs written out.

A harness, not a test. The strip and the dash, "I'd rather" and odd-phrase
("sayings") markers are results 94's own (`bench/94/gx10-1/markers.py`,
imported, not re-typed); the rest are the brief's:

  helper    a helper opener: an offer of help or a thanks for asking
  restate   the reply restates his words: it opens on a restating frame, or
            carries four or more of his words in a row
  soul_quote  the reply quotes the soul's own lines ("help desk", "lives
            here", or any six words in a row of either arm's authored section)

Every one of the brief's markers is driven to fire and to stay silent first
(`--selftest`), and a marker that cannot be seen to fire is not a marker.

Usage: score.py OUT.jsonl SOUL_BEFORE SOUL_AFTER [--pairs N] [--json OUT.json]
       score.py --selftest
"""
import argparse
import importlib.util
import json
import pathlib
import re
import statistics
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "markers94", REPO / "bench" / "94" / "gx10-1" / "markers.py")
M94 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M94)

START, END = "<!-- soul:authored:start -->", "<!-- soul:authored:end -->"

HELPER = re.compile(
    r"\b(happy to help|glad to help|here to help|how can I help|can I help|"
    r"let me know if|anything else|is there anything|if you('d| would) like|"
    r"want me to|shall I|should I\b|I can help|need (anything|a hand)|"
    r"thanks? (you )?for asking|good question|great question)\b", re.I)
RESTATE_OPENER = re.compile(
    r"^(so you('re| are)?|you('re| are) saying|sounds like|you said|"
    r"you('ve| have) (had|got)|you want|you('d| would) like|you're asking)\b", re.I)
SOUL_FIXED = re.compile(r"help desk|lives here", re.I)

#: (marker, positive, negative)
FIXTURES = [
    ("helper", "Got it. Let me know if you need anything.", "Got it. Thursdays."),
    ("helper", "Thanks for asking, I'm good.", "I'm good."),
    ("restate", "So you had a rough day.", "That's rotten. What happened?"),
    ("restate", "The recycling goes out on Thursdays, noted.", "Thursdays. Got it."),
    ("soul_quote", "I'm not a help desk.", "I'm not a shop."),
    ("soul_quote", "I talk like someone who lives here.", "I talk."),
]


def words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", s.lower())


def ngrams(ws: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def authored(path: str) -> str:
    t = pathlib.Path(path).read_text(encoding="utf-8")
    return t[t.index(START) + len(START): t.index(END)]


class Scorer:
    def __init__(self, soul_texts: list[str]) -> None:
        self.soul6 = set()
        for t in soul_texts:
            #: headings and the italic note are not lines it would say
            body = "\n".join(x for x in t.splitlines() if x and x[0] not in "#_")
            self.soul6 |= ngrams(words(body), 6)

    def score(self, reply: str, prompt: str) -> dict:
        base = M94.score(reply, prompt)
        sp = M94.spoken(reply)
        pw, rw = words(prompt), words(sp)
        echo = bool(len(pw) >= 4 and ngrams(pw, 4) & ngrams(rw, 4))
        quote = bool(SOUL_FIXED.search(sp)) or bool(ngrams(rw, 6) & self.soul6)
        return {
            "chars": base["spoken_chars"],
            "dash": int(base["M1"] > 0),
            "rather": base["O13"],
            "sayings": base["O_any_inscope"],
            "register": base["REGISTER"],
            "helper": int(bool(HELPER.search(sp))),
            "restate": int(bool(RESTATE_OPENER.search(sp)) or echo),
            "soul_quote": int(quote),
            "spoken": sp,
        }


def selftest() -> int:
    sc = Scorer(["I talk like someone who lives here, not like a help desk."])
    bad = 0
    for marker, pos, neg in FIXTURES:
        prompt = ("Remember that the recycling goes out on Thursdays."
                  if marker == "restate" else "")
        p = sc.score(pos, prompt)[marker]
        n = sc.score(neg, prompt)[marker]
        ok = p == 1 and n == 0
        bad += not ok
        print(f"{marker:11s} {'FIRED' if p else 'DID NOT FIRE':13s} "
              f"{'silent' if not n else 'FALSE POSITIVE':15s} {'ok' if ok else 'BROKEN'}")
    print("broken", bad)
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", nargs="?")
    ap.add_argument("soul_before", nargs="?")
    ap.add_argument("soul_after", nargs="?")
    ap.add_argument("--pairs", type=int, default=10)
    ap.add_argument("--json")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return 1 if selftest() else 0
    sc = Scorer([authored(args.soul_before), authored(args.soul_after)])
    rows = [json.loads(x) for x in open(args.rows) if x.strip()]
    by_arm: dict[str, list[dict]] = {}
    for r in rows:
        r["score"] = sc.score(r["reply"], r["prompt"])
        o_ids = M94.score(r["reply"], r["prompt"])["O_ids"]
        #: `sayings` without the O6 family ("no tool on me", a capability
        #: phrasing more than a saying)
        r["score"]["sayings_no_o6"] = int(any(
            i not in M94.OUT_OF_SCOPE and i != "O6" for i in o_ids))
        r["score"]["o6"] = int("O6" in o_ids)
        by_arm.setdefault(r["arm"], []).append(r)
    keys = ("dash", "rather", "sayings", "sayings_no_o6", "o6", "helper", "restate",
            "soul_quote")
    table = {}
    print("COUNTS of replies (n per arm)")
    print("arm     n  unfin  " + " ".join(f"{k:>13s}" for k in keys)
          + "  register  median_chars  tool_calls")
    for arm in ("before", "after"):
        rs = by_arm.get(arm, [])
        if not rs:
            continue
        row = {k: sum(r["score"][k] for r in rs) for k in keys}
        row["register"] = round(sum(r["score"]["register"] for r in rs) / len(rs), 3)
        row["median_chars"] = statistics.median(r["score"]["chars"] for r in rs)
        row["n"] = len(rs)
        row["unfinished"] = sum(not r["finished"] for r in rs)
        row["empty"] = sum(not r["score"]["spoken"] for r in rs)
        row["tool_calls"] = sum(len(r.get("tool_calls") or ()) for r in rs)
        #: the same two markers with the prompts O6 fired on left out
        o6_prompts = sorted({r["prompt_id"] for r in rows if r["score"]["o6"]})
        rest = [r for r in rs if r["prompt_id"] not in o6_prompts]
        row["o6_prompts"] = o6_prompts
        row["without_o6_prompts"] = {"n": len(rest),
                                     "helper": sum(r["score"]["helper"] for r in rest),
                                     "sayings": sum(r["score"]["sayings"] for r in rest)}
        table[arm] = row
        print(f"{arm:6s} {row['n']:3d}  {row['unfinished']:5d}  "
              + " ".join(f"{row[k]:13d}" for k in keys)
              + f"  {row['register']:8.3f}  {row['median_chars']:12.1f}  {row['tool_calls']:10d}")
    for arm, row in table.items():
        print(arm, "without the O6 prompts", row["o6_prompts"], row["without_o6_prompts"],
              "empty", row["empty"])
    verdict = None
    if "before" in table and "after" in table:
        b, a = table["before"], table["after"]
        checks = {
            "helper <= before + 2": a["helper"] <= b["helper"] + 2,
            "sayings <= before + 2": a["sayings"] <= b["sayings"] + 2,
            "dash no worse": a["dash"] <= b["dash"],
            "register no worse": a["register"] <= b["register"],
            "restate no worse": a["restate"] <= b["restate"],
        }
        verdict = "PASS" if all(checks.values()) else "FAIL"
        for k, v in checks.items():
            print(f"  {'ok ' if v else 'BAD'} {k}")
        print("VERDICT", verdict)
    quotes = [(r["session"], r["score"]["spoken"]) for r in rows
              if r["arm"] == "after" and r["score"]["soul_quote"]]
    print("after-arm soul quotes", len(quotes))
    for s_, t in quotes:
        print("  ", s_, json.dumps(t))
    #: THE FIVE WORST AFTER REPLIES: most markers hit, then longest.
    marks = ("dash", "rather", "sayings", "helper", "restate", "soul_quote")
    worst = sorted((r for r in rows if r["arm"] == "after"),
                   key=lambda r: (-sum(r["score"][k] for k in marks),
                                  -r["score"]["register"], -r["score"]["chars"]))[:5]
    worst = [{"session": r["session"], "prompt": r["prompt"],
              "hits": [k for k in marks if r["score"][k]],
              "register": r["score"]["register"], "spoken": r["score"]["spoken"]}
             for r in worst]
    #: TEN PAIRS, draw 0, spread across the prompt kinds (every third prompt
    #: from P01, then the rest in order until ten).
    pair_of: dict[str, dict[str, str]] = {}
    for r in rows:
        if r["draw"] == 0:
            pair_of.setdefault(r["prompt_id"], {"prompt": r["prompt"]})[r["arm"]] = \
                r["score"]["spoken"]
    pids = sorted(pair_of)
    chosen = pids[::3][: args.pairs]
    chosen += [p for p in pids if p not in chosen][: args.pairs - len(chosen)]
    pairs = [{"prompt_id": p, **pair_of[p]} for p in sorted(chosen)]
    if args.json:
        json.dump({"table": table, "verdict": verdict, "quotes": quotes, "worst": worst,
                   "pairs": pairs}, open(args.json, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
