"""Brief 744 (from 704) host side: render texts on the bench copy with several arms
INTERLEAVED (for each text, every arm in turn), so whatever else runs on the box
(Tier B, another session's suite) falls on all arms alike. One job per render;
each row keeps its job's start/end so the side sampler can say what ran beside it.
usage: python3 -I arms.py <scratch> <texts.json> <prefix> '<arms json>' [reps] [pcm]
arms: {"tag": {"schedule": [8], "ref_ctx": null}, ...}; texts.json: {"texts": [...], "ids": [...]}
Writes <scratch>/out/res/<prefix>_<tag>.json as {"spec": {"ids": [...]}, "rows": [...]}."""
import json, os, subprocess, sys, time
S, tp, prefix, arms = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
reps = int(sys.argv[5]) if len(sys.argv) > 5 else 1
pcm = len(sys.argv) > 6 and sys.argv[6] == "pcm"
T = json.load(open(tp))
texts, ids = T["texts"], T["ids"]
rows = {a: [] for a in arms}
for i, t in enumerate(texts):
    for rep in range(reps):
        for a, cfg in arms.items():
            name = f"{prefix}_{a}_{i:03d}_{rep}"
            spec = {"job": "render", "texts": [t], "ids": [ids[i]], "tag": a, "reps": 1,
                    "schedule": cfg.get("schedule", [8]), "ref_ctx": cfg.get("ref_ctx", 50),
                    "path": cfg.get("path", "mine"), "parity": cfg.get("parity", False),
                    "pcm": pcm and rep == 0, "wav": False, "offline": cfg.get("offline", False)}
            res = f"{S}/out/res/{name}.json"
            json.dump(spec, open(f"{S}/out/cmd/.{name}.tmp", "w"))
            os.rename(f"{S}/out/cmd/.{name}.tmp", f"{S}/out/cmd/{name}.json")
            while not os.path.exists(res):
                time.sleep(0.05)
            r = json.load(open(res))
            if not r.get("ok"):
                sys.exit(r.get("error"))
            row = r["rows"][0]
            row.update(i=i, rep=rep, id=ids[i], started=r["started"], ended=r["ended"])
            rows[a].append(row)
            os.remove(res)
    print(i, {a: round(rows[a][-1]["first_byte_ms"]) for a in arms}, flush=True)
for a in arms:
    json.dump({"spec": {"ids": ids, "arm": arms[a]}, "rows": rows[a]},
              open(f"{S}/out/res/{prefix}_{a}.json", "w"))
