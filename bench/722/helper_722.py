"""722: the helper's top thirty on the live rows, by the shipped code
(`brain.console.word_bias.helper`), over a read-only pull of session 'reachy'.

Pull (gx10-1, read-only URI, under timeout 120):
  ssh ryan@192.168.88.1 'timeout 120 python3 -c "...select id, ts, role, source,
  speech_outcome, text, superseded_by from turns where session_id=reachy and
  ts >= now-30 days..."' > corpus30.json
Run: UV_PROJECT_ENVIRONMENT=... UV_NO_SYNC=1 PYTHONPATH=brain/src:mind/src:body/src:perception/src \
  uv run python bench/722/helper_722.py corpus30.json NOW_ISO > bench/722/helper_722.out.json
"""
import datetime as dt
import json
import sys

from brain.console import word_bias as wbmod
from brain.context.emotion_tags import strip_tags
from brain.row_keys import is_his_words

rows = json.load(open(sys.argv[1]))
now = dt.datetime.fromisoformat(sys.argv[2].replace("Z", "+00:00"))
corpus = {"its": [{"ts": r["ts"], "text": strip_tags(r["text"] or "")} for r in rows
                  if r["role"] == "assistant" and r["speech_outcome"] == "spoken"],
          "his": [{"ts": r["ts"], "text": r["text"] or ""} for r in rows if is_his_words(r)]}
out = wbmod.helper(corpus, now, [])
out["now"] = sys.argv[2]
print(json.dumps(out, indent=1))
