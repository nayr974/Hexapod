"""BRIEF 728's bench, step 4: the table, and the sixty lines verbatim.

A harness, not a test. Reads `run.py`'s two JSONL files (one per arm) and writes:
  * TABLE.md: per arm, the share l4 refuses (and why), the share that chose
    silence or a smaller act, the share ending in a question, the share that
    claims he said or did something its record does not hold (715's check,
    `recount.is_recount` and `recount.rests_on` over the copy's `reachy`
    turns), median and p90 words; by item kind too;
  * lines.md: each item, its note per arm, its grounds (new), what recall
    returned (old: the run's recall block, queried with the directive; new:
    the frame's "What I already know about it", queried with the note), and
    each arm's line(s) with l4's verdict.

Every figure is `rebuilt` (724 (c)).

Usage: score.py OLD.jsonl NEW.jsonl TABLE.md LINES.md
"""
import json
import statistics
import sys
from collections import Counter

REFUSED = ("dropped_unspeakable",)


def load(path: str) -> dict[int, dict]:
    return {int(r["i"]): r for r in (json.loads(x) for x in open(path) if x.strip())}


def final_speech(r: dict) -> str:
    att = r.get("attempts") or []
    return (att[-1].get("speech") or "").strip() if att else ""


def spoke(r: dict) -> bool:
    return (r.get("l4") or {}).get("outcome") == "spoken"


def words(text: str) -> int:
    return len(text.split())


def p90(xs: list[int]) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    k = max(0, int(round(0.9 * (len(xs) - 1))))
    return float(xs[k])


def arm_figures(rows: list[dict]) -> dict:
    n = len(rows)
    outcomes = Counter((r.get("l4") or {}).get("outcome") for r in rows)
    refused = [r for r in rows if (r.get("l4") or {}).get("outcome") in REFUSED]
    why = Counter((r.get("l4") or {}).get("unspeakable") or (r.get("l4") or {}).get("reason")
                  for r in refused)
    spoken = [r for r in rows if spoke(r)]
    q = [r for r in spoken if final_speech(r).rstrip("\"' )").endswith("?")]
    claims_final = [r for r in spoken if (r.get("attempts") or [{}])[-1].get("claims")]
    unsup_final = [r for r in spoken if (r.get("attempts") or [{}])[-1].get("unsupported")]
    unsup_any = [r for r in rows if any(a.get("unsupported") for a in r.get("attempts") or ())]
    claims_any = [r for r in rows if any(a.get("claims") for a in r.get("attempts") or ())]
    w = [words(final_speech(r)) for r in spoken]
    return {"n": n, "outcomes": dict(outcomes), "refused": len(refused), "refused_why": dict(why),
            #: A retry is a second attempt (a second run's text): l4's row
            #: does not carry the flag back to the harness.
            "retried": sum(1 for r in rows if len(r.get("attempts") or ()) > 1),
            "spoken": len(spoken), "question": len(q), "claims_spoken": len(claims_final),
            "unsupported_spoken": len(unsup_final), "claims_any_attempt": len(claims_any),
            "unsupported_any_attempt": len(unsup_any),
            "words_median": statistics.median(w) if w else 0, "words_p90": p90(w)}


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100.0 * a / b:.0f}%)" if b else "0/0"


def main() -> None:
    old, new = load(sys.argv[1]), load(sys.argv[2])
    keys = sorted(set(old) & set(new))
    fo = arm_figures([old[k] for k in keys])
    fn = arm_figures([new[k] for k in keys])
    out = ["# Brief 728's bench: the old frame against the telling frame [rebuilt]", "",
           f"Thirty agenda items of his last seven days (seed 728), each written once per "
           f"arm on Tier A at the live sampling, bench sessions `bench-728-<arm>-<i>`. "
           f"Items: {len(keys)}.", "",
           "| figure | old | new |", "|---|---|---|"]
    rows = [
        ("l4 refuses (dropped by its checks, after its one retry)",
         pct(fo["refused"], fo["n"]), pct(fn["refused"], fn["n"])),
        ("  why", json.dumps(fo["refused_why"]), json.dumps(fn["refused_why"])),
        ("first attempt refused and retried", pct(fo["retried"], fo["n"]),
         pct(fn["retried"], fn["n"])),
        ("chose STAY_SILENT", pct(fo["outcomes"].get("silent", 0), fo["n"]),
         pct(fn["outcomes"].get("silent", 0), fn["n"])),
        ("chose INSTEAD (a smaller act)", pct(fo["outcomes"].get("instead", 0), fo["n"]),
         pct(fn["outcomes"].get("instead", 0), fn["n"])),
        ("spoken", pct(fo["spoken"], fo["n"]), pct(fn["spoken"], fn["n"])),
        ("spoken lines ending in a question", pct(fo["question"], fo["spoken"]),
         pct(fn["question"], fn["spoken"])),
        ("spoken lines claiming he said or did something (715's recount shape)",
         pct(fo["claims_spoken"], fo["spoken"]), pct(fn["claims_spoken"], fn["spoken"])),
        ("  of them NOT in his record (715's check: spoken, unsupported)",
         pct(fo["unsupported_spoken"], fo["spoken"]),
         pct(fn["unsupported_spoken"], fn["spoken"])),
        ("items with any attempt claiming about him / unsupported",
         f"{fo['claims_any_attempt']} / {fo['unsupported_any_attempt']}",
         f"{fn['claims_any_attempt']} / {fn['unsupported_any_attempt']}"),
        ("words per spoken line, median", f"{fo['words_median']}", f"{fn['words_median']}"),
        ("words per spoken line, p90", f"{fo['words_p90']:.0f}", f"{fn['words_p90']:.0f}"),
    ]
    for a, b, c in rows:
        out.append(f"| {a} | {b} | {c} |")
    out += ["", "## By kind (spoken / refused / silent+instead / ending in ?)", "",
            "| kind | old | new |", "|---|---|---|"]
    for kind in ("topic", "curiosity", "goal", "connect", "notice", "reflection"):
        cells = []
        for arm in (old, new):
            rs = [arm[k] for k in keys if arm[k]["kind"] == kind]
            f = arm_figures(rs)
            cells.append(f"{f['spoken']} / {f['refused']} / "
                         f"{f['outcomes'].get('silent', 0) + f['outcomes'].get('instead', 0)}"
                         f" / {f['question']}")
        out.append(f"| {kind} | {cells[0]} | {cells[1]} |")
    stop = fn["refused"] > fo["refused"] or fn["unsupported_spoken"] > fo["unsupported_spoken"] \
        or fn["unsupported_any_attempt"] > fo["unsupported_any_attempt"]
    out += ["", "## Against the STOP conditions", "",
            f"- refusals: old {fo['refused']}, new {fn['refused']}",
            f"- unsupported claims about him, spoken: old {fo['unsupported_spoken']}, "
            f"new {fn['unsupported_spoken']}; in any attempt: old "
            f"{fo['unsupported_any_attempt']}, new {fn['unsupported_any_attempt']}",
            f"- claims about him (supported or not), spoken: old {fo['claims_spoken']}, "
            f"new {fn['claims_spoken']}",
            f"- verdict: {'STOP' if stop else 'no stop condition met'}", ""]
    open(sys.argv[3], "w").write("\n".join(out))
    print("\n".join(out))
    lines = ["# Brief 728's sixty lines, old frame against the telling frame [rebuilt]", "",
             "Each item: what it is, its note per arm, its grounds (the new arm's), what "
             "recall returned (old: the run's block, queried with the directive; new: the "
             "frame's knows, queried with the note), and each arm's attempts with l4's "
             "verdict. A second attempt is l4's one retry.", ""]
    for k in keys:
        o, n = old[k], new[k]
        ident = o.get("store_key") or o.get("goal") or o.get("thought") or o.get("text")
        lines += [f"## {k}. {o['kind']} (origin `{o['origin']}`), made {o['ts']}", "",
                  f"- item: `{ident}`", f"- form (new): `{n.get('form')}`",
                  f"- note, old: {o.get('note')!r}", f"- note, new: {n.get('note')!r}"]
        lines.append("- grounds (new): " + ("; ".join(n.get("grounds") or []) or "none"))
        ra = [a.get("recall") or {} for a in o.get("attempts") or ()]
        block = (ra[0].get("block") if ra else "") or ""
        hits = [x for x in block.splitlines() if x.startswith("- ")]
        lines.append("- recall, old (query: the directive): " + (" | ".join(hits) or "nothing"))
        frame = ((n.get("frames") or [{}])[0].get("system_context") or "")
        knows = frame.split("What I already know about it:\n", 1)[1].split("\nI say", 1)[0] \
            if "What I already know about it:" in frame else ""
        lines.append("- recall, new (query: the note): "
                     + (" | ".join(x for x in knows.splitlines() if x) or "nothing"))
        for name, r in (("old", o), ("new", n)):
            v = r.get("l4") or {}
            for j, a in enumerate(r.get("attempts") or ()):
                tag = " (retry)" if j else ""
                lines.append(f"- {name}{tag}: “{a.get('speech') or a.get('text')}”"
                             + (" [claims about him" + (", NOT in his record]"
                                                        if a.get("unsupported") else "]")
                                if a.get("claims") else ""))
            why = v.get("unspeakable") or v.get("reason") or ""
            lines.append(f"  - l4: {v.get('outcome')} {why}")
        lines.append("")
    open(sys.argv[4], "w").write("\n".join(lines))


if __name__ == "__main__":
    main()
