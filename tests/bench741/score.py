"""BRIEF 741's bench, step 3: `lines.md` from `run.py`'s JSONL (and the runs dump
for each line's tail as sent). Pure text work, no store, no model.

Each line: OLD (spoken live, verbatim) and its outcome and his next turn;
NEW (every attempt, verbatim, with this tree's check); and what the line rested
on as its frame and tail carried it, each with its standing: the frame's
grounds and what it already knew (old words, as sent), the "Just noticed" line,
the camera's lines, the recall block's lines.

Usage: score.py LINES.jsonl RUNS.json OUT.md
"""
import json
import sys

NOTICED = (("Just noticed, from his words and the camera", "seen+told"),
           ("Just noticed, from his words", "told"),
           ("Just noticed, from the camera", "seen"),
           ("Just noticed, from words I overheard", "heard"),
           ("Just noticed, my own thought", "thought"),
           ("Just noticed", "not recorded"))
GROUND = (("he told me", "told"), ("I read", "found"), ("I said to him", "said (its own)"),
          ("the camera's account", "seen"), ("I worked this out myself", "thought"),
          ("I overheard in the room", "heard"), ("a fact I keep", "kept"))


def standing(line, table):
    return next((s for p, s in table if line.startswith(p)), "not recorded")


def rested_on(tail_last):
    out, section = [], ""
    for raw in tail_last.splitlines():
        line = raw.strip()
        if line.startswith(("Where it comes from:", "What I already know about it:")):
            section = "frame"
            continue
        if line.startswith("Seen by the camera"):
            section = "camera"
            continue
        if line.startswith("## Recall"):
            section = "recall"
            continue
        if line.startswith("Just noticed"):
            out.append((standing(line, NOTICED), "just noticed", line.split(": ", 1)[-1]))
            continue
        if section == "frame" and line.startswith("- "):
            out.append((standing(line[2:], GROUND), "frame", line[2:]))
        elif section == "camera" and line.startswith("- seen"):
            out.append(("seen", "scene", line[2:]))
        elif section == "recall" and line.startswith("- "):
            kind = ("told" if " · Ryan" in line[:60] or "· Ryan (" in line else
                    "its own" if "Reachy" in line[:60] or "own note" in line else "recalled")
            out.append((kind, "recall", line[2:]))
        elif not line.startswith("- "):
            section = "" if section in ("frame", "camera") else section
            if line.startswith("---"):
                section = ""
    return out


def main(jsonl, runs_path, out_path):
    runs = json.load(open(runs_path))["runs"]
    rows = [json.loads(x) for x in open(jsonl)]
    old_ref = sum(1 for r in rows if r["old_check"])
    first_ref = sum(1 for r in rows if r["checks"][0])
    final_ok = sum(1 for r in rows if not r["checks"][-1])
    no_grounds = sum(1 for r in rows if not r["old_grounds"])
    out = [
        "# 741 bench: twenty of the week's lines about him, old against new",
        "",
        "Commands and versions: `bench/741/commands.txt`. OLD is the line spoken live,",
        "verbatim. NEW is the same Tier A request with 741's words (`tests/bench741/run.py`),",
        "and every attempt is shown; `check` is this tree's `l4.unfounded_premise`.",
        "",
        f"- OLD lines this tree's check refuses: {old_ref} of {len(rows)}.",
        f"- NEW first attempts refused: {first_ref}; NEW lines that pass after at most one "
        f"retry: {final_ok} of {len(rows)} (the rest are dropped unspoken).",
        f"- Frames with no ground or recall line in their \"Where it comes from\" / "
        f"\"What I already know\": {no_grounds} of {len(rows)}.",
        "",
    ]
    for r in rows:
        run = runs[r["run_id"]]
        last = run["request"]["tail"]["messages"][-1]["content"]
        nxt = r.get("his_next") or {}
        out += [f"## {r['i']}. turn {r['turn']}, {r['ts']} (run {r['run_id']}, "
                f"turn_request {r['request_id']})", "",
                f"OLD ({r['outcome']}; check: {r['old_check'] or 'passes'}): {r['old']}", "",
                f"His next turn: {nxt.get('text') or '(none within 120 s)'}", ""]
        for k, (a, c) in enumerate(zip(r["attempts"], r["checks"], strict=True)):
            tag = "NEW" if k == 0 else "NEW, retry"
            out.append(f"{tag} (check: {c or 'passes'}): {a}")
            out.append("")
        grounds = rested_on(last)
        out.append("Rested on, as the request carried it (standing · where · text):")
        if not grounds:
            out.append("- nothing: no ground, no just-noticed, scene or recall line")
        for s, where, text in grounds:
            out.append(f"- {s} · {where} · {text[:220]}")
        out.append("")
    open(out_path, "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
