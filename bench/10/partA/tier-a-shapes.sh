#!/usr/bin/env bash
# Task 10 Part A.1: the two message shapes, straight at live Tier A.
#
# The old shape is what brain/src/brain/turn/engine.py:562-564 sent before this
# task: the per-turn `system_context` appended as a trailing `system` message.
# Qwen3's chat template refuses it. The new shape is what the brain sends now:
# one system message, the directive as a delimited final section.
#
#   bash bench/10/partA/tier-a-shapes.sh
set -u
BASE="${TIER_A:-http://127.0.0.1:8000}"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

echo "--- old shape: [system(prefix), user, system(directive)] -- what engine.py:562-564 sent before task 10"
curl -s -o "$OUT/old.json" -w 'HTTP %{http_code}\n' "$BASE/v1/chat/completions" \
  -H 'Content-Type: application/json' -d '{
  "model": "tier-a", "max_tokens": 8, "stream": false,
  "chat_template_kwargs": {"enable_thinking": false},
  "messages": [{"role":"system","content":"You are Reachy."},
               {"role":"user","content":"## Now\nSunday\n\nsorry, what did you say about the light?"},
               {"role":"system","content":"[The user spoke again while you were replying, so your reply was cut off.]"}]}'
cat "$OUT/old.json"; echo
echo
echo "--- new shape: [system(prefix + delimited section), user] -- what the brain sends now"
curl -s -o "$OUT/new.json" -w 'HTTP %{http_code}\n' "$BASE/v1/chat/completions" \
  -H 'Content-Type: application/json' -d '{
  "model": "tier-a", "max_tokens": 8, "stream": false,
  "chat_template_kwargs": {"enable_thinking": false},
  "messages": [{"role":"system","content":"You are Reachy.\n\n--- system_context ---\n[The user spoke again while you were replying, so your reply was cut off.]"},
               {"role":"user","content":"## Now\nSunday\n\nsorry, what did you say about the light?"}]}'
python3 -c "import json;d=json.load(open('$OUT/new.json'));print(json.dumps({'id':d.get('id'),'choices':[{'finish_reason':c['finish_reason'],'content':c['message']['content']} for c in d['choices']],'usage':d.get('usage')},indent=1))"
