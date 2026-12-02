"""Brief 737: near-repeats per faculty with the repo's own embedder (uncollected bench script).

Embeds every output of bench/737/outputs/<faculty>.jsonl with brain.gateway.embed.BgeSmallEmbedder
(bge-small-en-v1.5, the model ModelGateway.embed runs; text as mind.feed embeds a title, no query
prefix) and calls an output a near-repeat when its cosine (mind.feed.cosine) to any EARLIER output of
the same faculty is >= mind.subject.MEANING_BAR (0.78, the 716 same-subject bar). Distinct subjects =
outputs that are not near-repeats (greedy, in time order). Batches of 16, two ORT threads.

run on gx10-2 from the worktree:
UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
PYTHONPATH=brain/src:mind/src:body/src:perception/src uv run python bench/737/near_repeat.py bench/737
"""
import json
import sys

from brain.gateway.embed import BgeSmallEmbedder
from mind.feed import cosine
from mind.subject import MEANING_BAR

OUT = sys.argv[1]
FACS = ["mull", "subconscious", "loom", "reverie", "preoccupation", "curiosity", "research", "belief"]
emb = BgeSmallEmbedder(threads=2)
emb.load()
res = {"bar": MEANING_BAR, "model_dir": str(emb.model_dir), "faculties": {}}
pairs_out = open(f"{OUT}/near_repeat_pairs.jsonl", "w")
for fac in FACS:
    rows = [json.loads(x) for x in open(f"{OUT}/outputs/{fac}.jsonl")]
    texts = [(r.get("to_him") or r["text"] or "")[:600] if fac in ("loom", "reverie") else (r["text"] or "")[:600]
             for r in rows]
    vecs = []
    for i in range(0, len(texts), 16):
        vecs.extend(emb.encode(texts[i:i + 16]))
    rep = 0
    for i, v in enumerate(vecs):
        best, bj = 0.0, -1
        for j in range(i):
            c = cosine(v, vecs[j])
            if c > best:
                best, bj = c, j
        if best >= MEANING_BAR:
            rep += 1
            pairs_out.write(json.dumps({"faculty": fac, "id": rows[i]["id"], "earlier": rows[bj]["id"],
                                        "cos": round(best, 3), "text": texts[i][:200],
                                        "earlier_text": texts[bj][:200]}) + "\n")
    res["faculties"][fac] = {"outputs": len(rows), "near_repeats": rep, "distinct_subjects": len(rows) - rep}
    print(fac, res["faculties"][fac], flush=True)
json.dump(res, open(f"{OUT}/near_repeat.json", "w"), indent=1)
