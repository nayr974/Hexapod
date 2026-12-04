"""Brief 774 step 0: is the gist's `interruptible` steady on the current model?

Run ON gx10-1 (Tier A listens on 127.0.0.1 only), fed on stdin over ssh by its
launcher, which prepends `tools/benchguard.py`'s `preamble()` (DB_URI,
LAST_TURN_SQL, QUIET_S: the ONE copy of the quiet check's query):

    python3 bench/774/run.py --pairs 19 > bench/774/run-<UTC>.json

Sent without the launcher it stops before any read (NameError on DB_URI).

THE FRAME is taken the way the gist takes it: one GET of the robot's
`/camera/latest.jpg` (`perception.ingest_head.DEFAULT_CAMERA_URL`), decoded,
then `perception.gist.downscale_jpeg` (640 px, q85). It is held IN MEMORY for
the whole run and never written to any file on either box; only its sha256 and
sizes are recorded. Every call is sent the same bytes.

THE BODY is `gist.TierBClient.complete`'s, key for key: the live tree's
`GIST_SYSTEM` (arm `number`) or that prompt with the `interruptible` line asking
for a word (arm `word`), `QUESTION`, priority 1, thinking off, `GIST_MAX_TOKENS`,
and the JUDGING sampling row read from the store's knobs (mode=ro). One request
at a time. No turn, no row and no session is written anywhere: an engine
completion carries no session_id, and this script opens the store read-only.

QUIET: before each arm and before each call, his newest live voice/web turn
(benchguard's LAST_TURN_SQL) must be more than QUIET_S old by this box's clock;
otherwise the arm stops and says so.

Recorded per call: the parsed activity, the parsed interruptible (number or
word), completion tokens, finish_reason, latency, answer length. No sentence.
"""

import argparse
import hashlib
import io
import json
import re
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime, timezone

LIVE = "/home/ryan/Repos/Hexapod"
sys.path.insert(0, LIVE + "/perception/src")

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import perception.gist as gist  # noqa: E402
import perception.ingest_head as ingest  # noqa: E402
import perception.sampling as sampling  # noqa: E402

# DB_URI, LAST_TURN_SQL and QUIET_S come from benchguard.preamble(), prepended by run.py.
STORE = DB_URI  # noqa: F821
TIER_A = "http://127.0.0.1:18300"   # the live container's argv: --host 127.0.0.1 --port 18300
MODEL = "qwen3.8-flash-next"        # the live container's --served-model-name

NUMBER_LINE = ("interruptible: a number from 0 to 1, how free the person looks to be "
               "interrupted right now (1 is free, 0 is deeply occupied)")
WORD_LINE = ("interruptible: one of free, partly, occupied, how free the person looks "
             "to be interrupted right now")
WORDS = ("free", "partly", "occupied")
_WORD = re.compile(r"^\s*[-*]?\s*interruptible\s*[:=]\s*([A-Za-z]+)", re.I | re.M)


class RoStore:
    """`sampling.request_fields`' one read: `get("knobs", name)`, mode=ro."""

    def __init__(self, conn):
        self.conn = conn

    def get(self, table, key):
        assert table == "knobs"
        row = self.conn.execute("select value from knobs where key=?", (key,)).fetchone()
        return {"value": row[0]} if row else None


def quiet(conn) -> dict:
    ts = conn.execute(LAST_TURN_SQL).fetchone()[0]  # noqa: F821
    now = time.time()
    last = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
    return {"last_turn": ts, "now": datetime.fromtimestamp(now, timezone.utc).isoformat(),
            "age_s": round(now - last, 1), "quiet": now - last > QUIET_S}  # noqa: F821


def frame() -> tuple[bytes, dict]:
    with urllib.request.urlopen(ingest.DEFAULT_CAMERA_URL, timeout=4) as reply:
        raw = reply.read()
        etag = reply.headers.get("ETag")
    rgb = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"))
    jpeg = gist.downscale_jpeg(rgb[:, :, ::-1].copy())
    return jpeg, {"etag": etag, "source_bytes": len(raw), "source_px": list(rgb.shape[1::-1]),
                  "jpeg_bytes": len(jpeg), "jpeg_sha256": hashlib.sha256(jpeg).hexdigest()}


def call(messages, fields) -> tuple[str, dict, str | None, float]:
    body = json.dumps({"model": MODEL, "messages": messages, "priority": gist.PRIORITY,
                       "chat_template_kwargs": {"enable_thinking": False},
                       "max_tokens": gist.GIST_MAX_TOKENS, **fields}).encode()
    req = urllib.request.Request(TIER_A + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=gist.DEADLINE_S) as reply:
        data = json.loads(reply.read())
    ms = (time.monotonic() - t0) * 1000
    choice = data["choices"][0]
    return ((choice["message"].get("content") or "").strip(), data.get("usage") or {},
            choice.get("finish_reason"), ms)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=19)
    args = ap.parse_args()
    conn = sqlite3.connect(STORE, uri=True)
    fields = sampling.request_fields(sampling.JUDGING, RoStore(conn))
    out = {"started": datetime.now(timezone.utc).isoformat(), "live_head": None,
           "model": MODEL, "sampling": fields, "max_tokens": gist.GIST_MAX_TOKENS,
           "pairs": args.pairs, "arms": {}}
    try:
        import subprocess
        out["live_head"] = subprocess.check_output(
            ["git", "-C", LIVE, "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    jpeg, meta = frame()
    out["frame"] = meta
    if gist.GIST_SYSTEM.count(NUMBER_LINE) != 1:
        out["error"] = "the live prompt's interruptible line is not the one this bench replaces"
        print(json.dumps(out, indent=1))
        return 2
    prompts = {"number": gist.GIST_SYSTEM,
               "word": gist.GIST_SYSTEM.replace(NUMBER_LINE, WORD_LINE)}
    for arm, system in prompts.items():
        check = quiet(conn)
        rec = {"quiet_before": check, "calls": []}
        out["arms"][arm] = rec
        if not check["quiet"]:
            rec["stopped"] = "not quiet"
            continue
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": [
                        {"type": "text", "text": gist.QUESTION},
                        {"type": "image_url", "image_url": {
                            "url": "data:image/jpeg;base64,"
                                   + __import__("base64").b64encode(jpeg).decode()}}]}]
        for i in range(2 * args.pairs):
            check = quiet(conn)
            if not check["quiet"]:
                rec["stopped"] = f"not quiet before call {i}: {check}"
                break
            text, usage, finish, ms = call(messages, fields)
            answer = gist.parse_answer(text)
            word = _WORD.search(text)
            rec["calls"].append({
                "i": i, "activity": answer.activity, "activity_raw": answer.activity_raw,
                "number": answer.interruptible,
                "word": (word.group(1).lower() if word else None),
                "people_in_frame": answer.people_in_frame,
                "completion_tokens": usage.get("completion_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "finish_reason": finish, "call_ms": round(ms, 1), "chars": len(text)})
    out["ended"] = datetime.now(timezone.utc).isoformat()
    out["quiet_after"] = quiet(conn)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
