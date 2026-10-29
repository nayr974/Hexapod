"""Sum token usage from a Claude Code transcript (.jsonl) for one UTC day.

usage: python usage_audit.py <YYYY-MM-DD> <transcript.jsonl> [more.jsonl ...]
With several files: one line per file (turns, cache_read, cache_create, output) and a total.
With one file, prints: per-hour totals (input, cache_create, cache_read, output, turns), day totals,
the ten largest tool results by bytes with their tool name, and tool-call counts by name.
"""
import json, sys, collections, io

day, paths = sys.argv[1], sys.argv[2:]
if len(paths) > 1:
    import os
    grand = [0, 0, 0, 0, 0]
    for p in paths:
        t = [0, 0, 0, 0, 0]
        with io.open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if o.get("type") != "assistant" or not o.get("timestamp", "").startswith(day):
                    continue
                u = (o.get("message") or {}).get("usage") or {}
                if u:
                    for i, k in enumerate(("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")):
                        t[i] += u.get(k, 0)
                    t[4] += 1
        if t[4]:
            print(f"{t[4]:>5} turns  cache_rd {t[2]:>11}  cache_cr {t[1]:>9}  out {t[3]:>8}  {os.path.basename(p)[:40]}")
        for i in range(5):
            grand[i] += t[i]
    print(f"{grand[4]:>5} turns  cache_rd {grand[2]:>11}  cache_cr {grand[1]:>9}  out {grand[3]:>8}  TOTAL")
    sys.exit(0)
path = paths[0]
hours = collections.defaultdict(lambda: [0, 0, 0, 0, 0])
tool_names = {}
results = []
calls = collections.Counter()
tot = [0, 0, 0, 0, 0]
with io.open(path, encoding="utf-8", errors="replace") as f:
    for line in f:
        try:
            o = json.loads(line)
        except Exception:
            continue
        ts = o.get("timestamp", "")
        if not ts.startswith(day):
            continue
        hour = ts[11:13]
        m = o.get("message") or {}
        if o.get("type") == "assistant":
            u = m.get("usage") or {}
            if u:
                row = hours[hour]
                vals = [u.get("input_tokens", 0), u.get("cache_creation_input_tokens", 0),
                        u.get("cache_read_input_tokens", 0), u.get("output_tokens", 0), 1]
                for i, v in enumerate(vals):
                    row[i] += v; tot[i] += v
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    tool_names[c.get("id")] = c.get("name")
                    calls[c.get("name")] += 1
        elif o.get("type") == "user":
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    content = c.get("content")
                    n = len(json.dumps(content)) if not isinstance(content, str) else len(content)
                    results.append((n, tool_names.get(c.get("tool_use_id"), "?"), ts[11:16]))
print(f"{'hour':>4} {'input':>8} {'cache_cr':>9} {'cache_rd':>10} {'output':>7} {'turns':>5}")
for h in sorted(hours):
    r = hours[h]
    print(f"{h:>4} {r[0]:>8} {r[1]:>9} {r[2]:>10} {r[3]:>7} {r[4]:>5}")
print(f"{'DAY':>4} {tot[0]:>8} {tot[1]:>9} {tot[2]:>10} {tot[3]:>7} {tot[4]:>5}")
print("largest tool results (bytes, tool, time):")
for n, name, t in sorted(results, reverse=True)[:10]:
    print(f"  {n:>8} {name} {t}")
print("tool calls by name:", dict(calls.most_common(12)))
print("tool-result bytes total:", sum(r[0] for r in results), "over", len(results))
