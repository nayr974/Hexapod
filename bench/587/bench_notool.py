#!/usr/bin/env python3
"""BRIEF 587: the bench's spans on turns with no tool call (the live table's
population leaves tool turns out too). `python3 bench_notool.py run1/turns.jsonl`"""
import json
import statistics as s
import sys

rows = [json.loads(line) for line in open(sys.argv[1])]


def st(v):
    v = sorted(x for x in v if x is not None)
    return (len(v), round(s.median(v), 1), round(v[min(len(v) - 1, int(.9 * len(v)))], 1))


nt = [r for r in rows if not r["tool_calls"]]
print("turns", len(rows), "tool turns", len(rows) - len(nt))
print("no speech", [(r["run"], r["step"], r["text"][:40]) for r in rows if not r["tts"]["calls"]])
print("ttft", st([r["ttft_ms"] for r in nt]))
print("to_clause", st([r["tts"]["to_clause_ms"] for r in nt]))
print("clause0_queue", st([r["tts"]["clause0_queue_ms"] for r in nt]))
print("tts_first_byte", st([r["tts"]["tts_first_byte_ms"] for r in nt]))
print("ttft+to_clause+queue+fb", st([r["ttft_ms"] + r["tts"]["to_clause_ms"]
      + r["tts"]["clause0_queue_ms"] + r["tts"]["tts_first_byte_ms"]
      for r in nt if r["tts"]["to_clause_ms"] is not None]))
print("clauses/turn", st([r["tts"]["calls"] for r in rows]))
for key in ("dry_ms", "text_wait_ms"):
    print(key, ">0 / >5:", [(r["run"], r["step"], c.get(key), "tool" if r["tool_calls"] else "")
                            for r in rows for c in r["tts"]["clauses"] if (c.get(key) or 0) > 5])
