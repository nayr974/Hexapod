"""BRIEF 697c (3): 697 B's 25 grounded lines its to-him check refused as
"about me" (bench/697b/reflective_new.jsonl: a thought kept, no arm, why
`the line is about me, not his world`), read again by this tree's
`residents.to_him_line`. No model call. Uncollected (bench/).

Usage: refused25.py > refused25.json
"""
import json
import pathlib
import sys

from mind import residents

HERE = pathlib.Path(__file__).resolve().parent
rows = [json.loads(x) for x in open(HERE.parent / "697b" / "reflective_new.jsonl")]
refused = [r for r in rows if r.get("why") == residents.WHY_TO_HIM_ABOUT_ME
           and r.get("thought") and not r.get("armed")]
out = []
for r in refused:
    line = r["reply"][residents.TO_HIM_FIELD]
    got, why = residents.to_him_line(line)
    out.append({"pass_id": r["pass_id"], "faculty": r["faculty"], "line": line,
                "passes": bool(got), "why": why})
json.dump({"refused_697b": len(out), "pass_now": sum(r["passes"] for r in out), "lines": out},
          sys.stdout, indent=1, ensure_ascii=False)
