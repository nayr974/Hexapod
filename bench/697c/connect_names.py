"""BRIEF 697c (2): the subconscious's CONNECT items named by the want each
met. The connect's prompt and input are unchanged by 697c, so 697 B's `new`
replay (bench/697b/connect_new.jsonl: 41 passes of 2026-11-25..27 on Tier B)
is the same replay; only what its item is NAMED by changes. Each minted
connect's name is the want its reply `meets`, by this tree's
`subconscious.want_name` over the wants 697 B's connect.py rebuilt
(`want_lines`, imported; the pull's curiosity, goal and intention rows,
pull697c.py). No model call. Uncollected (bench/).

Usage: connect_names.py PULL.json.gz > connect_names.jsonl
"""
import gzip
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "697b"))
from connect import want_lines  # noqa: E402

from brain.mind_loop import subconscious as sc  # noqa: E402

pull = json.load(gzip.open(sys.argv[1]))
lines = want_lines(pull["state"])
for line in open(HERE.parent / "697b" / "connect_new.jsonl"):
    r = json.loads(line)
    if not r.get("minted"):
        continue
    meets = r["reply"]["meets"]
    wants = {"wants": [{"id": meets, "line": lines.get(meets, "")}]}
    print(json.dumps({"thought_id": r["thought_id"], "ts": r["ts"], "meets": meets,
                      "thought": r["reply"]["thought"], "name": sc.want_name(wants, meets)},
                     ensure_ascii=False))
