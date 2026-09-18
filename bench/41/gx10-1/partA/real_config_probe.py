# Task 41 Part A: the PROPOSED checkpoint's real hf_quant_config.json fed to the
# installed vLLM's ModelOpt dispatch. Metadata only -- no weights, no model.
import json, collections, torch
d = json.load(open("/probe/proposed-hf_quant_config.json"))
print("quant_method =", d["quant_method"], "| quant_algo =", d["quant_algo"],
      "| producer =", d["producer"])
print("quantized_layers entries:", len(d["quantized_layers"]),
      "| config_groups:", list(d["config_groups"].keys()))
algos = collections.Counter(v["quant_algo"] for v in d["quantized_layers"].values())
print("declared algos:", dict(algos))

from vllm.model_executor.layers.quantization import modelopt as mo
MP = mo.ModelOptMixedPrecisionConfig
print("\noverride_quantization_method(real config) ->",
      MP.override_quantization_method(d, None))
cfg = MP.from_config(d)
print("from_config(real config) -> ", type(cfg).__name__, "|", cfg.get_name())
print("  sub-configs:",
      type(cfg.fp8_config).__name__, type(cfg.nvfp4_config).__name__,
      type(cfg.w4a16_nvfp4_config).__name__, type(cfg.mxfp8_config).__name__)
print("  nvfp4 group_size resolved to", cfg.nvfp4_config.group_size)

print("\nresolving every one of the", len(d["quantized_layers"]),
      "declared layer prefixes through the engine's own _resolve_quant_algo:")
res = collections.Counter()
misses = []
for k in d["quantized_layers"]:
    a = cfg._resolve_quant_algo(k)
    res[a] += 1
    if a is None:
        misses.append(k)
print("  resolved:", dict(res))
print("  unresolved:", len(misses), misses[:5])

print("\nunknown algo check: every declared algo is in QUANT_ALGOS?")
print("  QUANT_ALGOS =", mo.QUANT_ALGOS)
unknown = [a for a in algos if a.upper() not in mo.QUANT_ALGOS]
print("  declared-but-unknown:", unknown, "(empty = every one dispatches)")

print("\nnegative control: an algo the table does not carry")
bad = json.loads(json.dumps(d))
k0 = next(iter(bad["quantized_layers"]))
bad["quantized_layers"][k0] = {"quant_algo": "MXFP6", "group_size": 32}
cfg2 = MP.from_config(bad)
print("  _resolve_quant_algo on the doctored entry ->", cfg2._resolve_quant_algo(k0),
      "-> get_quant_method would fall through to UnquantizedLinearMethod")

print("\nn-gram / PLE tables in this config?")
ng = [k for k in d["quantized_layers"] if "ngram" in k.lower() or ".ple" in k.lower()]
print("  quantized_layers entries naming ngram/ple:", len(ng), ng[:5])
cj = json.load(open("/probe/proposed-config.json"))
def find(o, key, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if key in k.lower(): yield f"{path}.{k}", v
            yield from find(v, key, f"{path}.{k}")
for p, v in find(cj, "ple"): print("  config.json", p, "=", json.dumps(v)[:120])
for p, v in find(cj, "ngram"): print("  config.json", p, "=", json.dumps(v)[:120])
print("\nDONE")
