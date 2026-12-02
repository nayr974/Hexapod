"""BRIEF 740's bench, step 2: 737's 36 sampled reflective outputs (12 each of
loom, reverie, preoccupation) re-run on 740's prompts, old against new.

A harness, not a test (no `test_` prefix). OLD is the output as the live pass
wrote it (737's `outputs/*.jsonl`: the realisation or concern, and the line
its arm was asked by), verbatim. NEW is one call with THIS TREE's system text
and schema (`loom.SYSTEM`/`reverie.SYSTEM`/`preoccupation.SYSTEM`, `about`
required) over the beats the pass was shown, rebuilt from the rows before it
(`dump.py`): the same substrate (`residents.substrate`), loom's cut (his turns
first, the rest to 16) or preoccupation's slice (`preoccupation.window`),
rendered by `residents.render_beats`. What is NOT rebuilt: the "raised" and
"told" blocks loom's `prepare` appends (they read state as it was then), and
the preoccupation's second read. Then THIS TREE's judgment on the new answer:
`residents.about_machinery` (kept as a row) and `to_him_line(origin=faculty)`.

Tier A: gx10-1's live engine, port and served name from the live argv, by `ssh
ryan@192.168.88.1 curl`, priority 2, one call at a time, THINKING's sampling
(`sampling.request_kwargs`), the schema as `response_format`, thinking off. No
session: the calls are direct, and nothing is written to any store.

Usage: run.py DUMP.json OUTPUTS_DIR(737) PORT MODEL OUT.jsonl
"""
import json
import subprocess
import sys
import time
from datetime import datetime

from brain.turn import sampling

from mind import loom, preoccupation, residents, reverie

PRIORITY = 2
FACULTIES = ("loom", "reverie", "preoccupation")
HIS = ("voice", "web")


def epoch(ts):
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()


class Snapshot:
    """The rows before one pass, answering the three reads the substrate makes."""

    def __init__(self, got):
        self.ledger = []
        for r in got["memory"]:
            self.ledger.append({**r, "json": json.loads(r["json"])})
        self.turns = list(got["turns"]) + list(got["replies"])

    def query(self, table, where=None, order="id", limit=None):
        rows = self.ledger if table == "ledger" else self.turns if table == "turns" else []
        out = [r for r in rows if all(r.get(k) == v for k, v in (where or {}).items())]
        out.sort(key=lambda r: r["id"], reverse=str(order).endswith("desc"))
        return out[:limit] if limit else out


def beats_for(faculty, store, now):
    if faculty == "preoccupation":
        return preoccupation.window(store, now, session_id="reachy", his_sources=HIS)
    beats = residents.substrate(store, now, moments_s=loom.MOMENTS_S, lived_s=loom.LIVED_S,
                                session_id="reachy", his_sources=HIS)
    turns = [b for b in beats if b.kind == residents.TURN_KIND]
    others = [b for b in beats if b.kind != residents.TURN_KIND]
    return sorted(turns + others[-(loom.SUBSTRATE_MAX - len(turns)):], key=lambda b: b.ts)


def call(port, model, system, user, schema, max_tokens):
    body = {"model": model, "priority": PRIORITY, "stream": False, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "reflection", "schema": schema,
                                                "strict": True}},
            **sampling.request_kwargs(sampling.THINKING)}
    remote = (f"curl -sS -m 240 -H 'Content-Type: application/json' -H 'Expect:' "
              f"--data-binary @- http://127.0.0.1:{port}/v1/chat/completions")
    got = subprocess.run(["ssh", "ryan@192.168.88.1", remote], input=json.dumps(body),
                         capture_output=True, text=True, timeout=300, check=True)
    return str(json.loads(got.stdout)["choices"][0]["message"]["content"] or "")


def main(dump_path, outputs_dir, port, model, out_path):
    rows = json.load(open(dump_path))["rows"]
    old = {}
    for f in FACULTIES:
        for line in open(f"{outputs_dir}/{f}.jsonl"):
            r = json.loads(line)
            old[str(r["id"])] = (f, r)
    spec = {"loom": (loom.SYSTEM, loom.SCHEMA, loom.MAX_TOKENS, "realization"),
            "reverie": (reverie.SYSTEM, loom.SCHEMA, loom.MAX_TOKENS, "realization"),
            "preoccupation": (preoccupation.SYSTEM, preoccupation.SCHEMA,
                              preoccupation.MAX_TOKENS, "concern")}
    with open(out_path, "w") as out:
        for i, (ident, got) in enumerate(rows.items()):
            faculty, was = old[ident]
            system, schema, max_tokens, field = spec[faculty]
            now = epoch(got["row"]["ts"])
            beats = beats_for(faculty, Snapshot(got), now)
            user = residents.render_beats(beats)
            t0 = time.time()
            text = call(port, model, system, user, schema, max_tokens)
            try:
                reply = json.loads(text)
            except ValueError:
                reply = {}
            line, why = residents.to_him_line(reply.get(residents.TO_HIM_FIELD), origin=faculty)
            machinery = residents.about_machinery(reply)
            row = {"i": i + 1, "id": int(ident), "faculty": faculty, "ts": got["row"]["ts"],
                   "beats": len(beats), "old_text": was["text"], "old_to_him": was.get("to_him"),
                   "new_raw": text, "new_text": reply.get(field), "new_about": reply.get("about"),
                   "new_to_him": reply.get(residents.TO_HIM_FIELD),
                   "new_kept_as_row": machinery, "new_line": "" if machinery else line,
                   "new_refused": residents.WHY_MACHINERY if machinery else why,
                   "s": round(time.time() - t0, 1)}
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(i + 1, ident, faculty, row["new_about"], bool(row["new_line"]), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
