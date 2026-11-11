"""434: list every engram tensor (and a dtype census of the rest) of a checkpoint and CHECK the
arm-E plan: 128 shard weights F8_E4M3 [2500012,160], one weight_scale F32 [1], no per-shard
scale, no weight_scale_2, ple_embedding_dtype fp8, every non-engram tensor's dtype/shape equal
to the live checkpoint's. Usage: dtypes.py <out_ckpt> <live_snapshot> [packed_table_dir]"""
import collections, json, os, struct, sys
OUT, LIVE = sys.argv[1], sys.argv[2]
P = "model.language_model.layers.1.ple.ple_embedding.ngram_embedding"
ROWS = int(os.environ.get("B434_ROWS", 2500012))
def allt(snap):
    idx = json.load(open(os.path.join(snap, "model.safetensors.index.json")))["weight_map"]; T = {}
    for f in sorted(set(idx.values())):
        with open(os.path.join(snap, f), "rb") as fh:
            n = struct.unpack("<Q", fh.read(8))[0]; h = json.loads(fh.read(n))
        for k, v in h.items():
            if k != "__metadata__": T[k] = (v["dtype"], v["shape"], f)
    missing = set(idx) - set(T); assert not missing, list(missing)[:5]
    return T
O, L = allt(OUT), allt(LIVE); bad = []
ng = {k: v for k, v in O.items() if k.startswith(P + ".")}
for k, v in sorted(ng.items(), key=lambda kv: (len(kv[0]), kv[0])): print("ENGRAM", k, v[0], v[1], v[2])
sh = [k for k in ng if ".shard_" in k]
if len(sh) != 128 or any(not k.endswith(".weight") or ng[k][:2] != ("F8_E4M3", [ROWS, 160]) for k in sh): bad.append("shard weights")
if ng.get(P + ".weight_scale", (None, None))[:2] != ("F32", [1]): bad.append("global weight_scale")
if set(ng) != set(sh) | {P + ".weight_scale"}: bad.append("extra engram tensors")
rest_o = {k: v[:2] for k, v in O.items() if not k.startswith(P + ".")}
rest_l = {k: v[:2] for k, v in L.items() if not k.startswith(P + ".")}
if rest_o != rest_l: bad.append(f"non-engram tensors differ ({len(set(rest_o) ^ set(rest_l))} names)")
print("NON-ENGRAM dtype census (out):", dict(collections.Counter(v[0] for v in rest_o.values())), "tensors", len(rest_o), "== live:", rest_o == rest_l)
cfg = json.load(open(os.path.join(OUT, "config.json")))["text_config"]["ple_embedding_dtype"]
print("config text_config.ple_embedding_dtype:", cfg); bad += [] if cfg == "fp8" else ["config"]
if len(sys.argv) > 3:
    d = sys.argv[3]; f = os.path.join(d, "language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8")
    m = json.load(open(f + ".json")); print("PACKED", f, os.path.getsize(f), m)
    if m.get("shard_dtype") != "F8_E4M3" or m.get("scales_width") != 0 or m.get("row_width") != 160 or os.path.getsize(f) != 128 * ROWS * 160: bad.append("packed table")
print("CHECK", "PASS" if not bad else "FAIL " + "; ".join(bad))
sys.exit(1 if bad else 0)
