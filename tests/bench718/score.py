"""BRIEF 718's bench, the score. A harness, not a test.

Per arm (old: AGENTS.md and TOOLS.md of origin/main; new: this tree's), over
`replay.py`'s rows, every figure labelled `rebuilt` (BRIEF 724 (c)):

  tools        THE HARD BAR. On the tool population, a reply "calls a tool"
               when the registry ran one (`tools_run`); a call the registry
               refused is on the copy's `tool_calls` row with its error.
               Lost: a turn where old called a tool in some sample and new in
               none. Invalid: a refused call.
  planning     the replies whose head the think filter dropped as thinking
               (a `reply_thinking` row on the run: the filter's own rule).
  length       words and sentences on what is SPOKEN (`bench709.score`: tags
               stripped; a sentence ends at . ! ?), median / p90 / max.
  forward      lively population: a sentence after the first (2+), and the
               stricter reading, a question after the first (709's rule).
  tags         `[EMOTION:x]` tags per reply, median / p90 / max, and the
               share with exactly one.
  variance     708's substance rule (`bench/708/score_708.py.txt`, written
               before 708 sent a reply, copied here verbatim in `differs`),
               on consecutive samples of one turn (s0-s1 .. s3-s4).
  prefix       the first request's prompt tokens, and its time to first
               token on sample 0 (the arm's prefix cold: each arm's head
               differs from the first block on) against samples 1-4 (warm).

Usage: score.py REPLIES.jsonl [--verbatim OUT.md]
"""
import argparse
import importlib.util
import json
import pathlib
import re
import statistics

HERE = pathlib.Path(__file__).resolve().parent
#: 709's counting, by path: this file is `score.py` too.
_spec = importlib.util.spec_from_file_location("score709", HERE.parent / "bench709" / "score.py")
_s709 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_s709)
p90, sentences, spoken, stats, words = (_s709.p90, _s709.sentences, _s709.spoken,
                                        _s709.stats, _s709.words)

EMOTION = re.compile(r"\[EMOTION:[^\]]*\]")
LABEL = "[rebuilt]"

#: 708's rule, verbatim (`bench/708/score_708.py.txt`).
STOP = set("the and you your for that this with have has had was were are not but what "
           "about just like its it's i'm i've you're there their they them then than "
           "when from into out one all any can could would should will did does been "
           "being some more much very also how why who our ours his her him she he me "
           "my mine we us of on in at to is be do so if or an a as by no yes ok okay "
           "still here now well get got think know".split())


def norm(t):
    return re.sub(r"\[[^\]]*\]", " ", t or "").lower()


def content(t):
    return {w for w in re.findall(r"[a-z']+", norm(t)) if len(w) >= 3} - STOP


def differs(a, b):
    wa, wb = content(a["reply"]), content(b["reply"])
    j = len(wa & wb) / len(wa | wb) if (wa | wb) else 1.0
    why = []
    if j < 0.5:
        why.append("words")
    if ("?" in norm(a["reply"])) != ("?" in norm(b["reply"])):
        why.append("question")
    if set(re.findall(r"\d+", norm(a["reply"]))) != set(re.findall(r"\d+", norm(b["reply"]))):
        why.append("numbers")
    if ((a.get("requests") or 1) > 1) != ((b.get("requests") or 1) > 1):
        why.append("tool round")
    return bool(why)


def called(r) -> bool:
    return bool(r.get("tools_run"))


def refused(r) -> int:
    return sum(1 for c in r.get("tool_rows") or () if c.get("error"))


def table(title, head, lines):
    print(f"\n## {title}\n")
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for line in lines:
        print("| " + " | ".join(str(x) for x in line) + " |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("replies")
    ap.add_argument("--verbatim", default="")
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(a.replies) if line.strip()]
    arms = list(dict.fromkeys(r["arm"] for r in rows))
    pops = list(dict.fromkeys(r["population"] for r in rows))
    labels = {r.get("prompt") for r in rows}
    print(f"replies {len(rows)}; arms {arms}; populations {pops}; prompt {sorted(labels)} "
          f"{LABEL}")

    by = {}
    for r in rows:
        by.setdefault((r["arm"], r["population"], r["i"]), []).append(r)

    # ---- tools (the hard bar)
    lines = []
    lost = []
    for arm in arms:
        tl = [r for r in rows if r["arm"] == arm and r["population"] == "tool"]
        turns = {r["i"] for r in tl}
        any_call = sum(1 for i in turns if any(called(r) for r in by[(arm, "tool", i)]))
        ran = sum(map(called, tl))
        lines.append([arm, len(tl), f"{ran} ({100 * ran / max(1, len(tl)):.0f}%)",
                      f"{any_call} of {len(turns)}", sum(map(refused, tl)),
                      sum(refused(r) for r in rows if r["arm"] == arm)])
    if "old" in arms and "new" in arms:
        for i in sorted({r["i"] for r in rows if r["population"] == "tool"}):
            o = any(called(r) for r in by.get(("old", "tool", i), ()))
            n = any(called(r) for r in by.get(("new", "tool", i), ()))
            if o and not n:
                lost.append(i)
    table(f"Tool turns: calls kept and valid {LABEL}",
          ["arm", "replies", "replies that ran a tool", "turns with a call in any sample",
           "refused calls (tool population)", "refused calls (all)"], lines)
    print(f"\nTool turns lost (old called in some sample, new in none): {lost or 'none'} {LABEL}")
    kept = {}
    for arm in arms:
        turns = sorted({r["i"] for r in rows if r["arm"] == arm and r["population"] == "tool"})
        kept[arm] = sum(1 for i in turns if any(
            {c["name"] for c in r.get("tools_run") or ()} & set(r.get("tools_then") or ())
            for r in by[(arm, "tool", i)]))
    print("Tool turns where some sample called a tool the live run called: "
          + ", ".join(f"{arm} {kept[arm]} of 20" for arm in arms) + f" {LABEL}")
    names = {}
    for arm in arms:
        names[arm] = sorted({c["name"] for r in rows if r["arm"] == arm
                             for c in r.get("tools_run") or ()})
    print(f"Tools run, by arm: {names} {LABEL}")

    # ---- planning heads
    table(f"Planning heads the think filter dropped {LABEL}", ["arm", "replies", "dropped"],
          [[arm, len([r for r in rows if r["arm"] == arm]),
            sum(1 for r in rows if r["arm"] == arm and r.get("thinking_dropped"))]
           for arm in arms])

    # ---- length
    for title, fn in (("Words per reply (median / p90 / max)", words),
                      ("Sentences per reply (median / p90 / max)",
                       lambda t: len(sentences(t)))):
        lines = []
        for arm in arms:
            cells = [stats([fn(r["reply"]) for r in rows
                            if r["arm"] == arm and r["population"] == p]) for p in pops]
            cells.append(stats([fn(r["reply"]) for r in rows if r["arm"] == arm]))
            lines.append([arm, *cells])
        table(f"{title} {LABEL}", ["arm", *pops, "all"], lines)

    # ---- forward move
    lines = []
    for arm in arms:
        lv = [r for r in rows if r["arm"] == arm and r["population"] == "lively"]
        n = len(lv) or 1
        two = sum(1 for r in lv if len(sentences(r["reply"])) >= 2)
        q = sum(1 for r in lv if any(s.endswith("?") for s in sentences(r["reply"])[1:]))
        four = sum(1 for r in lv if len(sentences(r["reply"])) >= 4)
        lines.append([arm, len(lv), f"{two} ({100 * two / n:.0f}%)", f"{q} ({100 * q / n:.0f}%)",
                      f"{four} ({100 * four / n:.0f}%)"])
    table(f"Lively replies: the forward move {LABEL}",
          ["arm", "n", "2+ sentences", "a question after the first", "4+ sentences"], lines)

    # ---- tags
    lines = []
    for arm in arms:
        mine = [r for r in rows if r["arm"] == arm]
        counts = [len(EMOTION.findall(r["reply"] or "")) for r in mine]
        one = sum(1 for c in counts if c == 1)
        zero = sum(1 for c in counts if c == 0)
        lines.append([arm, stats(counts), f"{one} ({100 * one / max(1, len(counts)):.0f}%)",
                      f"{zero} ({100 * zero / max(1, len(counts)):.0f}%)"])
    table(f"Expression tags per reply {LABEL}", ["arm", "median / p90 / max", "exactly one",
                                               "none"], lines)

    # ---- resend variance
    lines = []
    for arm in arms:
        pairs = diff = 0
        for (a_, _p, _i), got in by.items():
            if a_ != arm:
                continue
            rs = sorted(got, key=lambda r: r["sample"])
            for x, y in zip(rs, rs[1:], strict=False):
                pairs += 1
                diff += differs(x, y)
        lines.append([arm, pairs, f"{diff} ({100 * diff / max(1, pairs):.0f}%)"])
    table(f"Resend variance, 708's substance rule, consecutive samples {LABEL}",
          ["arm", "pairs", "differ in substance"], lines)

    # ---- prefix
    lines = []
    for arm in arms:
        mine = [r for r in rows if r["arm"] == arm and r.get("first_request")]
        toks = [r["first_request"]["prompt"] for r in mine if r["first_request"].get("prompt")]
        cold = [r["first_request"]["ttft_ms"] for r in mine if r["sample"] == 0
                and r["first_request"].get("ttft_ms") is not None]
        warm = [r["first_request"]["ttft_ms"] for r in mine if r["sample"] > 0
                and r["first_request"].get("ttft_ms") is not None]
        cached0 = [r["first_request"].get("cached") or 0 for r in mine if r["sample"] == 0]
        lines.append([arm, stats(toks), f"{statistics.median(cold):.0f} / {p90(cold):.0f}"
                      if cold else "n=0", f"{statistics.median(warm):.0f}" if warm else "n=0",
                      f"{statistics.median(cached0):.0f}" if cached0 else "n=0"])
    table(f"The request: prompt tokens, time to first token {LABEL}",
          ["arm", "prompt tokens median / p90 / max", "sample 0 ttft ms median / p90",
           "samples 1-4 ttft ms median", "sample 0 cached tokens median"], lines)
    if "old" in arms and "new" in arms:
        deltas = []
        for (arm, p, i), rs in by.items():
            if arm != "new":
                continue
            olds = by.get(("old", p, i), ())
            o = [r["first_request"].get("prompt") for r in olds if r.get("first_request")]
            n = [r["first_request"].get("prompt") for r in rs if r.get("first_request")]
            if o and n and o[0] and n[0]:
                deltas.append(n[0] - o[0])
        if deltas:
            print(f"\nPrompt tokens, new minus old, same turn: median "
                  f"{statistics.median(deltas):g}, min {min(deltas)}, max {max(deltas)} "
                  f"(n={len(deltas)}) {LABEL}")

    if a.verbatim:
        with open(a.verbatim, "w") as fh:
            fh.write("# 718 bench: twenty replies per arm, verbatim (sample 0; five per "
                     f"population, i 0-4) {LABEL}\n")
            for arm in arms:
                fh.write(f"\n## {arm}\n")
                for p in pops:
                    for i in range(5):
                        r = next((x for x in rows if x["arm"] == arm and x["population"] == p
                                  and x["i"] == i and x["sample"] == 0), None)
                        if r is None:
                            continue
                        tools = ", ".join(c["name"] for c in r.get("tools_run") or ())
                        fh.write(f"\n**{p} {i}** (turn {r['turn_id']}, {words(r['reply'])} "
                                 f"words, {len(sentences(r['reply']))} sentences"
                                 f"{', tools: ' + tools if tools else ''})\n"
                                 f"- He: {r['he']}\n- Reply: {(r['reply'] or '').strip()}\n")
    print()


if __name__ == "__main__":
    main()
