"""BRIEF 730's bench, step 1: 728's read-only dump, plus what 730's producers read.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

728's dump (`tests/bench728/dump.py`: every `state` row, the `memory` ledger,
the goals' lookups and curiosity findings, every turn of `reachy`, the newest
live reply request, Tier A's port and served name from the live argv), read
through ONE `ssh ryan@192.168.88.1 'timeout 240 python3 -'` call, READ-ONLY
(`mode=ro`, `query_only`), and beside it, the last seven days of:

  * FOUND: the inner life's `inner_life.resolved` and `inner_life.detailed`
    rows (source `route`) and its pass rows (`mind.inner_life`: trigger, at),
    by which the bench names the pass that wrote each row (the stamp 730 adds
    is not on rows written before it);
  * FEED and FOLLOW-UPS: the briefing's fetch and summary rows (counts only,
    source `integration`) and the summarize call's `prompt_text` rows
    (`gateway`), which kept the headlines it was given.

Nothing on gx10-1 is written. Usage: dump.py OUT.json
"""
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench728"))

import dump as dump728  # noqa: E402

EXTRA = r'''
route = rows("select id, ts, writer, source, json from ledger where source='route' and ts > ? "
             "and json_extract(json,'$.event') in ('inner_life.resolved','inner_life.detailed',"
             "'mind.inner_life')", (since,))
integration = rows("select id, ts, json from ledger where source='integration' and ts > ?",
                   (since,))
prompts = [r for r in rows("select id, ts, json from ledger where source='gateway' and ts > ? "
                           "and json_extract(json,'$.event')='prompt_text'", (since,))
           if "briefing" in r["json"][:4000].lower()]
'''


def main() -> None:
    out = sys.argv[1]
    remote = dump728.REMOTE
    head, sep, tail = remote.rpartition("json.dump(")
    assert sep, "728's dump changed shape"
    tail = tail.replace('"live_request": live}', '"live_request": live, "route": route, '
                        '"integration": integration, "prompts": prompts}', 1)
    assert '"route": route' in tail
    remote = head + EXTRA + sep + tail
    got = subprocess.run(["ssh", "ryan@192.168.88.1", "timeout 240 python3 -"], input=remote,
                         capture_output=True, text=True, timeout=300)
    if got.returncode != 0:
        sys.exit(f"dump failed ({got.returncode}): {got.stderr[-2000:]}")
    data = json.loads(got.stdout)
    with open(out, "w") as fh:
        json.dump(data, fh)
    print("read_at", data["read_at"], "tier_a", data["tier_a"],
          {k: len(data[k]) for k in ("state", "ledger", "turns", "route", "integration",
                                     "prompts")},
          "live request", (data.get("live_request") or {}).get("ts"))


if __name__ == "__main__":
    main()
