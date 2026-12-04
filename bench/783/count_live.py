"""Brief 783 step 3 item 2: token counts of each Tier B family's prompt on the LIVE
model's tokenizer + chat template, offline (no engine). Run with -I from the vllm venv."""
import json, sys, glob
from transformers import AutoTokenizer
snap = glob.glob("/home/ryan/.cache/huggingface/hub/models--unsloth--Qwen3.6-35B-A3B-NVFP4/snapshots/739af1e7aac320af1682ed1e0cce369af4c5265d")[0]
tok = AutoTokenizer.from_pretrained(snap, trust_remote_code=False)
fam = json.load(open(sys.argv[1]))
user = open(sys.argv[2]).read()
out = {}
for k, v in fam.items():
    msgs = [{"role": "system", "content": v["system"]}, {"role": "user", "content": user}]
    ids = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, enable_thinking=False)
    if isinstance(ids, dict) or hasattr(ids, "keys"): ids = ids["input_ids"]
    out[k] = {"prompt_tokens": len(ids), "system_text_tokens": len(tok.encode(v["system"], add_special_tokens=False))}
    print(k, out[k])
json.dump(out, open(sys.argv[3], "w"), indent=1)
