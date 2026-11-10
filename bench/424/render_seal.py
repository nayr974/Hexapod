"""424: render the robot's sealed prefix (system message) offline, read-only.

Runs on gx10-1 against the LIVE tree's code (PYTHONPATH) and a mode=ro store;
nothing is written to the store and no turn is sent anywhere. Token counts come
from Tier A's /tokenize (the live engine, port from the live argv), no tools.
Usage: python render_seal.py <out.txt> <meta.json>
"""
import json, pathlib, sys, time
from brain.store import Store
from brain.context import ContextAssembler, LiveBlockSource, HistorySource, tier_a_counter
from brain.context.prelude import prelude_for_store

out, meta = sys.argv[1], sys.argv[2]
store = Store.open_read_only("/home/ryan/.local/share/hexapod/hexapod.db")
asm = ContextAssembler(pathlib.Path("/home/ryan/Repos/Hexapod/prompts"), block=1600,
                       live=LiveBlockSource(store), history=HistorySource(store),
                       history_robot_label="Reachy", history_layout="per_turn")
prelude = prelude_for_store(store, None, count_tokens=asm.count_tokens)
asm.set_prelude(prelude.text)
counter = tier_a_counter("http://127.0.0.1:18300", "qwen3.8-flash-next", enable_thinking=False)
aligned = asm.align(counter)
sid = prelude.session_id
try:
    region = asm.refresh_history(sid)
    asm.seal_history(sid, counter)
except Exception as e:  # noqa: BLE001
    region = f"history not sealed: {type(e).__name__}: {e}"
built = asm.build("x", session_id=sid, sealed_only=True)
system = built.messages[0]["content"]
pathlib.Path(out).write_text(system, encoding="utf-8")
json.dump({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "session_id": sid,
           "service_day": str(prelude.service_day), "prelude_tokens_approx": prelude.tokens,
           "prelude_sources": len(prelude.sources), "aligned_tokens_after": getattr(aligned, "tokens_after", None),
           "built_prefix_tokens": built.prefix_tokens, "history_tokens": built.history_tokens,
           "history_turns": built.history_turns, "tier_a_count_system": counter(system),
           "chars": len(system), "n_messages": len(built.messages), "roles": [m["role"] for m in built.messages],
           "history_note": str(region)[:200]}, open(meta, "w"), indent=1)
print(open(meta).read())
