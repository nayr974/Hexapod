#!/usr/bin/env bash
# Task 24 B.2, after fetch-from-gx10-2.sh: the template, the Hub-side verification,
# and what config.json actually says. Run once the fetch reports its index.txt check.
set -uo pipefail
BENCH="$(cd "$(dirname "$0")" && pwd)"
DEST=/var/tmp/glm-5.3-flash-nvfp4
CLONE=/home/ryan/Repos/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark
PY=/home/ryan/.venvs/hf24/bin/python
LOG="$BENCH/checkpoint-verify.txt"
WANT=e5762d409477a68783c262719330ee9b72790d124c3cf1baf2398985f2596d95

{
echo "===== B.2 post-fetch: template, Hub verification, config.json ====="
echo "host gx10-1  $(date -Is)"
echo
echo "--- 1. chat_template_mm.jinja into the weights dir ---"
echo "the launcher serves --chat-template /models/glm-5.3-flash-nvfp4/chat_template_mm.jinja"
echo "(launch-glm53-vllm-tp2-dflash2.sh:98), a path inside the read-only model mount,"
echo "so it has to live beside the weights. It is NOT in gx10-2's index.txt -- it comes"
echo "from the recipe repo, not the checkpoint -- so it is verified against the clone."
echo "clone source : $CLONE/chat_template_mm.jinja"
sha256sum "$CLONE/chat_template_mm.jinja"
echo "expected     : $WANT"
GOT=$(sha256sum "$CLONE/chat_template_mm.jinja" | cut -d' ' -f1)
if [ "$GOT" != "$WANT" ]; then echo "  MISMATCH -- refusing to copy"; exit 4; fi
echo "  clone copy matches the expected sha256"
echo "the checkpoint's own templates are NOT touched:"
ls -l "$DEST"/chat_template.jinja "$DEST"/chat_template.thinking-off.jinja 2>&1
cp -n "$CLONE/chat_template_mm.jinja" "$DEST/chat_template_mm.jinja"
echo "landed       :"
sha256sum "$DEST/chat_template_mm.jinja"
ls -l "$DEST/chat_template_mm.jinja"
echo "gx10-2 also serves a copy; for the record, is it the same file?"
curl -fsS -m 20 "http://192.168.200.2:8099/chat_template_mm.jinja" | sha256sum | sed 's/-$/(served by gx10-2)/'
echo
echo "--- 2. what config.json says (uv venv, never system python3) ---"
$PY - <<'PYEOF'
import json
c = json.load(open("/var/tmp/glm-5.3-flash-nvfp4/config.json"))
q = c.get("quantization_config", {})
print("architectures      :", c.get("architectures"))
print("model_type         :", c.get("model_type"))
print("quant_method       :", q.get("quant_method"))
print("format             :", q.get("format"))
print("ignore             :", q.get("ignore"))
groups = q.get("config_groups", {}) or {}
for name, g in groups.items():
    w = (g or {}).get("weights") or {}
    a = (g or {}).get("input_activations")
    print(f"  group {name}: weights num_bits={w.get('num_bits')} type={w.get('type')} "
          f"strategy={w.get('strategy')} | input_activations="
          + ("None (weight-only, W4A16)" if a is None else
             f"num_bits={a.get('num_bits')} type={a.get('type')} strategy={a.get('strategy')}"))
    print("    targets:", (g or {}).get("targets"))
bits = sorted({(g or {}).get("input_activations", {}).get("num_bits")
               for g in groups.values() if (g or {}).get("input_activations")})
print("input_activations num_bits seen:", bits if bits else "none -- weight-only")
if bits == [4]:
    print("=> W4A4: activations are quantised to 4 bit as well as the weights.")
    print("   The recipe prices that as 'a few points lower on hard reasoning' than a")
    print("   W4A16 weight-only build, in exchange for correct (uncorrupted) output")
    print("   and a ~2x faster load (README.md:22).")
PYEOF
echo
echo "--- 3. the Hub's own sha256, every file, independent of gx10-2's index.txt ---"
} > "$LOG" 2>&1

( set -a; . /home/ryan/.config/hexapod/hf.env; set +a
  $PY "$BENCH/verify_shards.py" \
    drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock "$DEST"
) >> "$LOG" 2>&1
RC=$?
{ echo "verify_shards exit=$RC"
  echo "note: chat_template_mm.jinja is not in the Hub's file list (it is the recipe's),"
  echo "so verify_shards.py does not see it; its hash is checked in step 1."
  echo "done $(date -Is)"; } >> "$LOG"
tail -45 "$LOG"
exit $RC
