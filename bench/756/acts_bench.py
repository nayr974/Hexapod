"""756 offline: the act the slim pass would have named on fifty of his
utterances. Tier B on gx10-2 (http://192.168.88.3:8004, served name tier-b),
one request at a time, priority 2, its own bench tag (no session; never
'reachy'), thinking off. Run only after his last voice turn on gx10-1 is
10 minutes old (read in the call before this one).

The slim-pass prompt is NOT builder A's (751's branch was not available on
gx10-2); it is written here from the follower design's F2/F3 (section 3.6).
The partial is a stand-in: STT's stable partials are not stored, so the
first PARTIAL_SHARE of his words is used as "what he has said so far".

usage: python3 -I acts_bench.py <utterances.json> <out.jsonl>
"""
import json
import sys
import time
import urllib.request

URL = "http://192.168.88.3:8004/v1/chat/completions"
PARTIAL_SHARE = 0.6
EMOTIONS = ["affectionate", "angry", "confused", "curious", "excited", "focused",
            "happy", "sad", "sleepy", "thinking"]
SYSTEM = (
    "I am a small desk robot listening to Ryan while he is still speaking. I see the "
    "words he has said so far; he has not finished. I may make ONE small wordless "
    "movement right now, in the middle of his sentence, to show I am following: "
    "'look' (turn my eyes to him), 'tilt' (tilt my head, with a feeling), 'antenna' "
    "(move my antennas, with a feeling), or 'none'. 'none' is the default and needs "
    "no reason; a movement is only for a moment that clearly calls for one (a "
    "question coming, something surprising, funny, sad, or about me). I never make "
    "a sound. Reply with JSON: {\"act\": ..., \"emotion\": ...}; emotion is '' for "
    "none and look."
)
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["act", "emotion"],
          "properties": {"act": {"type": "string", "enum": ["none", "look", "tilt", "antenna"]},
                         "emotion": {"type": "string", "enum": ["", *EMOTIONS]}}}


def partial(text: str) -> str:
    words = text.split()
    return " ".join(words[: max(3, int(len(words) * PARTIAL_SHARE))])


def call(words: str) -> tuple[dict, float]:
    body = {"model": "tier-b", "priority": 2, "max_tokens": 40, "temperature": 0.0,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"He has said so far: \"{words}\""}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "react", "schema": SCHEMA}},
            "chat_template_kwargs": {"enable_thinking": False},
            "user": "bench-756"}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=30) as resp:
        got = json.load(resp)
    ms = (time.monotonic() - t0) * 1000
    return json.loads(got["choices"][0]["message"]["content"]), ms


def main() -> None:
    data = json.load(open(sys.argv[1]))
    with open(sys.argv[2], "w") as out:
        for tid, ts, text in reversed(data["utterances"]):
            p = partial(text)
            try:
                act, ms = call(p)
            except Exception as exc:  # noqa: BLE001 - a failure is a row
                act, ms = {"error": type(exc).__name__}, None
            out.write(json.dumps({"turn": tid, "ts": ts, "text": text, "partial": p,
                                  "act": act, "ms": ms}) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
