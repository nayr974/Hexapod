"""BRIEF 709's bench, the score: per arm and population, words and sentences
per reply (median, p90, max), the share of lively replies that still add a
forward sentence, the second leg's words, and ten replies per arm verbatim.

A harness, not a test. Words and sentences are counted on what is SPOKEN: the
`[EMOTION:x]` / `[LOOK:x]` tags stripped (the driver strips them before TTS).
A sentence ends at `.`, `!` or `?` followed by a space or the end.

"Adds a forward sentence": the reply has a sentence after its first (the
answer), i.e. two sentences or more; `forward_q` is the stricter reading,
that a sentence after the first is a question back. The bar the pick must
hold is the first, against `old`, within MARGIN points.

Usage: score.py REPLIES.jsonl [--verbatim OUT.md]
"""
import argparse
import json
import re
import statistics

TAG = re.compile(r"\[[A-Z_]+:[^\]]*\]")
END = re.compile(r"(?<=[.!?])[\"')\]]*\s+|(?<=[.!?])[\"')\]]*$")
MARGIN = 10.0


def spoken(text: str) -> str:
    return re.sub(r"\s+", " ", TAG.sub(" ", text or "")).strip()


def sentences(text: str) -> list[str]:
    body = spoken(text)
    return [s.strip() for s in END.split(body) if s and s.strip(" .!?\"'")]


def words(text: str) -> int:
    return len(spoken(text).split())


def p90(xs):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.9 * (len(xs) - 1))))]


def stats(xs):
    if not xs:
        return "n=0"
    return f"{statistics.median(xs):g} / {p90(xs):g} / {max(xs):g} (n={len(xs)})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("replies")
    ap.add_argument("--verbatim", default="")
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(a.replies) if line.strip()]
    arms = list(dict.fromkeys(r["arm"] for r in rows))
    pops = list(dict.fromkeys(r["population"] for r in rows))
    print(f"replies {len(rows)}; arms {arms}; populations {pops}")
    print("\n## Words per reply (median / p90 / max)\n")
    print("| arm | " + " | ".join(pops) + " | all |")
    print("|---|" + "---|" * (len(pops) + 1))
    for arm in arms:
        cells = [stats([words(r["reply"]) for r in rows
                        if r["arm"] == arm and r["population"] == p]) for p in pops]
        cells.append(stats([words(r["reply"]) for r in rows if r["arm"] == arm]))
        print(f"| {arm} | " + " | ".join(cells) + " |")
    print("\n## Sentences per reply (median / p90 / max)\n")
    print("| arm | " + " | ".join(pops) + " | all |")
    print("|---|" + "---|" * (len(pops) + 1))
    for arm in arms:
        cells = [stats([len(sentences(r["reply"])) for r in rows
                        if r["arm"] == arm and r["population"] == p]) for p in pops]
        cells.append(stats([len(sentences(r["reply"])) for r in rows if r["arm"] == arm]))
        print(f"| {arm} | " + " | ".join(cells) + " |")
    print("\n## Lively replies that add a forward sentence (talk lively at the turn)\n")
    print("| arm | n | 2+ sentences | a question after the first | 4+ sentences |")
    print("|---|---|---|---|---|")
    share = {}
    for arm in arms:
        lv = [r for r in rows if r["arm"] == arm and r["population"] == "lively"]
        two = sum(1 for r in lv if len(sentences(r["reply"])) >= 2)
        q = sum(1 for r in lv if any(s.endswith("?") for s in sentences(r["reply"])[1:]))
        four = sum(1 for r in lv if len(sentences(r["reply"])) >= 4)
        n = len(lv) or 1
        share[arm] = 100.0 * two / n
        print(f"| {arm} | {len(lv)} | {two} ({100.0 * two / n:.0f}%) | "
              f"{q} ({100.0 * q / n:.0f}%) | {four} ({100.0 * four / n:.0f}%) |")
    if "old" in share:
        print(f"\nBar: a candidate holds when its 2+ share is within {MARGIN:g} points "
              f"of old's ({share['old']:.0f}%):")
        for arm in arms:
            if arm != "old":
                held = share[arm] >= share["old"] - MARGIN
                print(f"- {arm}: {share[arm]:.0f}% -> {'holds' if held else 'DOES NOT hold'}")
    print("\n## Second leg after a tool result: words (median / p90 / max)\n")
    print("| arm | replies with a second leg | second-leg words | whole reply words |")
    print("|---|---|---|---|")
    for arm in arms:
        tl = [r for r in rows if r["arm"] == arm and r["population"] == "tool"
              and (r.get("second_leg") or "").strip()]
        print(f"| {arm} | {len(tl)} | {stats([words(r['second_leg']) for r in tl])} | "
              f"{stats([words(r['reply']) for r in tl])} |")
    if a.verbatim:
        with open(a.verbatim, "w") as fh:
            fh.write("# 709 bench: ten replies per arm, verbatim (sample 0; lively 0-3, "
                     "ordinary 0-2, tool 0-2)\n")
            pick = [("lively", i) for i in range(4)] + [("ordinary", i) for i in range(3)] \
                + [("tool", i) for i in range(3)]
            for arm in arms:
                fh.write(f"\n## {arm}\n")
                for pop, i in pick:
                    r = next((x for x in rows if x["arm"] == arm and x["population"] == pop
                              and x["i"] == i and x["sample"] == 0), None)
                    if r is None:
                        continue
                    fh.write(f"\n**{pop} {i}** (turn {r['turn_id']}, talk {r['talk']}, "
                             f"{words(r['reply'])} words, {len(sentences(r['reply']))} "
                             f"sentences)\n- He: {r['he']}\n- Reply: {r['reply'].strip()}\n")
                    if (r.get("second_leg") or "").strip():
                        fh.write(f"- Second leg: {r['second_leg'].strip()}\n")
    print()


if __name__ == "__main__":
    main()
