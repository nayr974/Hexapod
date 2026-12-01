"""BRIEF 646's bench, step 5: the afterthought arms (spec section 10) from
`arms.py`'s lines -- the share of exchanges whose check answered other than
`none`, by kind; how many yeses the one decider would speak on their own value
WITH the gate's skip of the his-turn damper for an afterthought (as built) and
WITHOUT it; and the FIRST twenty yeses in the order the bench ran them (not
the best), written in full (Ryan ruled on them: decision 260, corrections only).

The results section goes to a markdown file of its own:
`docs/results/645-late-context.md` is at its 200-line bound already, so the
section is `docs/results/646-afterthought.md` (planning's alternative).

A harness, not a test.
Usage: pairs646.py ARMS.jsonl [OUT.md] [--n 20] [--command "the bench command"]"""
import json
import sys
from collections import Counter, defaultdict

from brain.turn.afterthought import drop_reason

try:  #: BRIEF 724 (c): every figure carries its label
    import live_shape
except ImportError:  # pragma: no cover
    from tests.bench645 import live_shape

argv = sys.argv[1:]


def opt(name, default):
    if name in argv:
        i = argv.index(name)
        value = argv[i + 1]
        del argv[i:i + 2]
        return value
    return default


n = int(opt("--n", "20"))
command = opt("--command", "")
rows = [json.loads(line) for line in open(argv[0]) if line.strip()]
rows = [r for r in rows if r.get("arm") in ("afterthought", "both")]
print = live_shape.printer(rows)  # noqa: A001 - BRIEF 724 (c): every figure labelled
out = argv[1] if len(argv) > 1 else ""


def heard(rs) -> int:
    """Offered follow-ups the drop lets through."""
    return sum(1 for r in rs if (r.get("afterthought") or {}).get("outcome") == "offered"
               and not drop_of(r))


def drop_of(r) -> str:
    """BRIEF 646's mechanical drop, applied offline to what the words job
    wrote (`afterthought.drop_reason`, the rule the remark hold applies)."""
    a = r.get("afterthought") or {}
    if a.get("outcome") != "offered":
        return ""
    return drop_reason(str(a.get("follow_up") or ""), str(r.get("reply") or ""))

lines = ["## 646: the afterthought (spec section 10, arms `afterthought` and `both`)", "",
         "Audit row: `docs/architecture/personality.md` section 14, row 9 \"early "
         "lookups, the fold and the afterthought\".", "",
         "**The ruling (decision 260, Ryan, on these pairs): 646 lands with ONLY "
         "corrections live.** A `correction` is offered and spoken straight after the "
         "reply, in the afterthought's own frame, unless the mechanical drop withholds "
         "it; an `addition` or a `question` is still judged and recorded on its "
         "`afterthought` row (outcome `not_live`: its kind, its words, what the drop "
         "would have done) and is never spoken. Improving additions and questions is "
         "brief 660. The pairs below were measured before the ruling, with every kind "
         "offered.", ""]
if command:
    lines += [f"Command: `{command}`; scored by `tests/bench645/pairs646.py`.", ""]
lines += ["Share of exchanges whose check answered other than `none`, by kind; "
          "how many yeses the decider would speak on their own value against rung "
          "4's cost, with the his-turn damper skipped for an afterthought (as built) "
          "and without the skip. The gate's other terms are the live room's and are "
          "not on the bench.", "",
          "| arm | population | n | correction | addition | question | any | "
          "speak (skip) | speak (no skip) | failed | heard after the drop |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
groups = defaultdict(list)
for r in rows:
    groups[(r["arm"], r["population"])].append(r)


def pct(k, total):
    return f"{k} ({100.0 * k / total:.0f} %)" if total else "0"


for (arm, pop), rs in sorted(groups.items()):
    recs = [r.get("afterthought") or {} for r in rs]
    kinds = Counter(x.get("kind") for x in recs if x.get("kind") not in (None, "none"))
    yes = sum(kinds.values())
    lines.append(
        f"| {arm} | {pop} | {len(rs)} | {pct(kinds['correction'], len(rs))} | "
        f"{pct(kinds['addition'], len(rs))} | {pct(kinds['question'], len(rs))} | "
        f"{pct(yes, len(rs))} | {sum(1 for x in recs if x.get('would_speak'))} | "
        f"{sum(1 for x in recs if x.get('would_speak_damped'))} | "
        f"{sum(1 for x in recs if x.get('outcome') == 'failed')} | "
        f"{pct(heard(rs), len(rs))} |")
#: THE FIRST twenty yeses, in the order the bench ran them.
yeses = [r for r in rows if (r.get("afterthought") or {}).get("outcome") == "offered"]
picked = yeses[:n]
drops = Counter(drop_of(r) for r in yeses if drop_of(r))
lines += ["", "After the drop (a follow-up that is empty, a tag alone, a greeting or "
          "farewell, or mostly a repeat of the reply is not spoken: "
          "`afterthought.drop_reason`, applied offline): "
          f"{len(yeses) - sum(drops.values())} of {len(yeses)} offered follow-ups would be "
          "heard; dropped " + (", ".join(f"{k} {v}" for k, v in sorted(drops.items()))
                               or "none") + ".",
          "", f"The first {len(picked)} of {len(yeses)} yeses, in the order run, each as "
          "produced and as he would have heard it.", ""]
for k, r in enumerate(picked, 1):
    a = r["afterthought"]
    lines += [f"**{k}.** {r['arm']}, {r['population']} {r['i']} (turn {r['turn_id']}): "
              f"{a.get('kind')}; decider would speak: "
              f"{'yes' if a.get('would_speak') else 'no'} with the skip, "
              f"{'yes' if a.get('would_speak_damped') else 'no'} without",
              f"- He: {' '.join(str(r['text']).split())}",
              f"- Reply: {' '.join(str(r['reply']).split())}",
              f"- Follow-up: {' '.join(str(a.get('follow_up') or '').split()) or '(silent)'}",
              "- He would hear: " + (f"nothing (dropped: {drop_of(r)})" if drop_of(r)
                                      else "the follow-up"), ""]
text = "\n".join(lines).rstrip() + "\n"
print(text)
if out:
    with open(out, "w") as fh:
        fh.write(text)
