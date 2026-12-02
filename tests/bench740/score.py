"""BRIEF 740's bench, step 3: old against new, verbatim, with the shares.

Usage: score.py LINES.jsonl SAMPLES.md(737) OUT.md

THE SHARES, by code, the same rule on old and new:
* MACHINERY: 737's own pattern (`bench/737/audit.py` `MACHINERY`, copied
  verbatim) on the realisation or the line; for NEW also its own `about`
  ("its machinery") or the hearing check (`residents.about_machinery`).
* WRONG FORM: the realisation names him or itself in the third person as "the
  user", "the man", "the human", "the robot" or "the subject"; or the line to
  him (when there is one) speaks of him as "he"/"his"/"him"/"Ryan" or uses
  those names (`residents._OF_HIM_RE`, `residents._NAMED_RE`).
737's reading of the same 36 (its rubric's M and P, by eye) is quoted beside.
"""
import json
import re
import sys

from mind import residents

MACHINERY = re.compile(
    r"nowhere in my|in my (memory|record|notes|findings|ledger)|"
    r"my (record|records) (hold|show|has)|"
    r"neither candidate|no record|nothing in my|the lookup|my search|search(es)? (came|come) back|"
    r"came back empty|could not (find|confirm|read|verify)|couldn.t (find|confirm|verify)|"
    r"transcri|my (camera|describer|tools?|prompt|pipeline)|the describer|recall tool|"
    r"my own (line|words|record)|"
    r"I made (it|that|the whole thing) up|misread|mis-heard|misheard", re.I)
NAMED = re.compile(r"\b(?:the\s+(?:user|man|human|robot|subject)|user'?s|robot'?s)\b", re.I)


def is_line(text):
    t = " ".join(str(text or "").split())
    return bool(t) and t.strip(" .").upper() != "NONE"


def machinery(text, line):
    return bool(MACHINERY.search(str(text or "")) or MACHINERY.search(str(line or "")))


def wrong_form(text, line):
    if NAMED.search(str(text or "")):
        return True
    if is_line(line):
        addressed = re.sub(r"^(?:hey\s+)?ryan\s*[,:—-]\s*", "", str(line), flags=re.I)
        return bool(residents._OF_HIM_RE.search(addressed) or NAMED.search(addressed))
    return False


def main(lines_path, _samples, out_path):
    rows = [json.loads(x) for x in open(lines_path)]
    n = len(rows)
    om = sum(machinery(r["old_text"], r["old_to_him"]) for r in rows)
    ow = sum(wrong_form(r["old_text"], r["old_to_him"]) for r in rows)
    nm_code = sum(machinery(r["new_text"], r["new_to_him"]) for r in rows)
    nm_about = sum(bool(r["new_kept_as_row"]) for r in rows)
    nw = sum(wrong_form(r["new_text"], r["new_to_him"]) for r in rows)
    armed = sum(bool(r["new_line"]) for r in rows)
    armed_wrong = sum(bool(r["new_line"]) and wrong_form("", r["new_line"]) for r in rows)
    about = {}
    for r in rows:
        about[r["new_about"] or "(none)"] = about.get(r["new_about"] or "(none)", 0) + 1
    out = [
        "# 740's bench: 737's 36 sampled reflective outputs, old against new",
        "",
        "Commands and versions: `bench/740/commands.txt`. OLD is the live output verbatim "
        "(737's `outputs/*.jsonl`: the realisation or concern, and the line its arm was "
        "asked by). NEW is one Tier A call on this tree's prompts over the beats the pass "
        "was shown, rebuilt from the rows before it (no raised/told blocks, no second read).",
        "",
        "## Shares",
        "",
        "| | old | new |",
        "|---|---|---|",
        f"| about its machinery, 737's code pattern | {om}/{n} | {nm_code}/{n} |",
        f"| about its machinery, kept as a row (new: its `about` or the hearing check) | - "
        f"| {nm_about}/{n} |",
        f"| wrong form by code (\"the user\"/\"the robot\" in it, or a line of him in the "
        f"third person) | {ow}/{n} | {nw}/{n} |",
        "| 737's reading (M machinery, P wrong person or form), by eye | M 19/36, P 23/36 | - |",
        f"| a line to him this tree keeps (would arm) | - | {armed}/{n} |",
        f"| of those, a line in the wrong form | - | {armed_wrong}/{armed} |",
        "",
        "NEW `about`: " + ", ".join(f"{k} {v}" for k, v in sorted(about.items())) + ".",
        "",
        "## The 36, verbatim",
        "",
    ]
    for r in rows:
        out += [
            f"### {r['i']}. {r['faculty']} {r['id']} ({r['ts']})",
            "",
            f"- OLD thought: {r['old_text']}",
            f"- OLD line: {r['old_to_him']}",
            f"- NEW thought ({r['new_about']}): {r['new_text']}",
            f"- NEW line: {r['new_to_him']}",
            f"- NEW fate: {'armed' if r['new_line'] else (r['new_refused'] or 'no line')}"
            f"; machinery old/new {machinery(r['old_text'], r['old_to_him'])}/"
            f"{machinery(r['new_text'], r['new_to_him']) or r['new_kept_as_row']}"
            f"; wrong form old/new {wrong_form(r['old_text'], r['old_to_him'])}/"
            f"{wrong_form(r['new_text'], r['new_to_him'])}",
            "",
        ]
    open(out_path, "w").write("\n".join(out))
    print(f"machinery old {om}/{n} new code {nm_code}/{n} kept {nm_about}/{n}; "
          f"wrong form old {ow}/{n} new {nw}/{n}; armed {armed} wrong {armed_wrong}")


if __name__ == "__main__":
    main(*sys.argv[1:])
