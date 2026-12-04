"""Brief 783 step 5: build the frozen Tier B request set from frozen_exchanges.json
(real exchanges streamed read-only from gx10-1's store) with the brain's own
builders at this worktree's HEAD. The store holds no Tier B request bodies (the
ledger has counts, turn rows have digests), so the requests are REBUILT from his
real turns. Families rebuilt: afterthought, late_context, late_context_partial,
thread_note (12 each). Sampling is each family's own `request_kwargs`.
Writes frozen_requests.json. Sends nothing."""
import json, re, sys, pathlib
from brain.turn import afterthought, late_context
from brain.social import thread_note
D = pathlib.Path(sys.argv[1])
ex = json.loads((D / "frozen_exchanges.json").read_text())["exchanges"]
TAG = re.compile(r"\[[A-Z]+:[^\]]*\]\s*")
def clean(t): return " ".join(TAG.sub("", t or "").split())
def samp(mod):
    return dict(mod._sampling.request_kwargs(mod._sampling.JUDGING)) if hasattr(mod, "_sampling") else None
from brain.turn import sampling as S
JUDGING = {k: v for k, v in S.request_kwargs(S.JUDGING).items() if v is not None}
out = []
for i, e in enumerate(ex):
    heard, said = clean(e["user"]["text"]), clean(e["assistant"]["text"])
    lines = [("Ryan" if c["role"] == "user" else "robot") + ": " + clean(c["text"]) for c in e["context"]]
    rows = [dict(c, text=clean(c["text"])) for c in e["context"]] + \
           [{"id": e["user"]["id"], "role": "user", "source": "voice", "speaker": "Ryan", "text": heard},
            {"id": e["assistant"]["id"], "role": "assistant", "text": said}]
    fam = {
        "afterthought": (afterthought.SYSTEM, afterthought.user_message(heard, said, [], [], calls=[]), afterthought.schema(), afterthought.MAX_TOKENS),
        "late_context": (late_context.SYSTEM, late_context.user_message(heard, lines), late_context.schema(), late_context.MAX_TOKENS),
        "late_context_partial": (late_context.SLIM_SYSTEM, late_context.user_message(heard, lines), late_context.slim_schema(), late_context.SLIM_MAX_TOKENS),
        "thread_note": (thread_note.SYSTEM, thread_note.user_message(rows, None), thread_note.schema([int(r["id"]) for r in rows]), thread_note.MAX_TOKENS),
    }
    for name, (system, user, schema, mt) in fam.items():
        out.append({"id": f"{name}-{i:02d}", "family": name, "exchange_ts": e["user"]["ts"],
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "schema": schema, "max_tokens": mt, "sampling": JUDGING})
(D / "frozen_requests.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(len(out), "requests; sampling", JUDGING)
