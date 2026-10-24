"""Task 279 step 3's keyword arm: CAN this model be told the house words?

**THIS IS THE BRIEF'S TITLE QUESTION.** Granite was chosen over better-known
models because it "takes a KEYWORD LIST in its prompt, which is the lever
results 103 found inert on the streaming model". Everything else measured in
this task is secondary to whether that lever actually moves anything, and
results 103 B.4 is the standing warning about exactly this shape: there, the
`speech_contexts` field was accepted, validated, swept across four boost
values on every route -- and produced transcripts identical to the unbiased
arm in 10 of 10 cases. "The interface EXISTS, is VALIDATED, and DOES
NOTHING."

So the null hypothesis here is that the field is inert, and the arms are
built to be able to show that rather than to avoid showing it:

  * CONTROL      -- no prompt, no hotwords.
  * PROMPT       -- the house words in `prompt`.
  * HOTWORDS     -- the house words in `hotwords`.
  * BOTH         -- in case either alone is ignored and the pair is not.
  * DECOY        -- a list of words that are NOT in the audio at all. If the
                    transcripts move toward the decoys, the field works but
                    is dangerous; if nothing anywhere moves, the decoy arm is
                    what separates "inert field" from "already correct".

The route advertises BOTH `prompt` and `hotwords` in its OpenAPI schema
(read from the live server, 2026-10-24), which is precisely the condition
results 103 warns is not evidence of anything.

**EVERY ARM RUNS TWICE** and the transcripts must match, per THRESHOLDS.md
R1, before any of it is quoted.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import b1_latency as b1  # noqa: E402

#: Results 103 B.4's own list, plus the two the brief adds: the robot's name
#: (`reserved_names.ROBOT_NAMES[0]`, misheard as Richie and Reggie) and
#: Ryan's.
HOUSE_WORDS = ["Sortformer", "Nemotron", "Parakeet", "coxa", "femur",
               "tibia", "Hexapod", "tripod gait", "Tier B", "gist",
               "Reachy", "Ryan"]

#: Words that do not occur in any clip of the set. Chosen to be phonetically
#: near the references so that a working biasing field would have something
#: to pull toward: `cocksa` near `coxa`, `tripod gate` the exact error the
#: streaming model makes, `Nematron` likewise.
DECOY_WORDS = ["cocksa", "tripod gate", "Nematron", "Sort Former",
               "Hexapent", "Reggie", "Brian", "fibula"]


def post_with(url, model, pcm, key, *, prompt=None, hotwords=None,
              timeout_s=120.0):
    """`b1.post`'s request with optional `prompt` / `hotwords` parts.

    Kept here rather than folded into `b1.post` because `b1.post` is what
    sends PRODUCTION'S shape, and production sends neither field. A latency
    table and a biasing table must not be able to drift into each other.
    """
    b = "----hexapod-second-pass"
    parts = [("model", model)]
    if prompt is not None:
        parts.append(("prompt", prompt))
    if hotwords is not None:
        parts.append(("hotwords", hotwords))
    body = b""
    for k, v in parts:
        body += (f"--{b}\r\nContent-Disposition: form-data; "
                 f"name=\"{k}\"\r\n\r\n{v}\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode()
    body += b1._wav(pcm) + b"\r\n" + f"--{b}--\r\n".encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    req.add_header("Authorization", f"Bearer {key}")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            payload = r.read().decode()
            return ((time.monotonic() - t0) * 1000.0, r.status,
                    str(json.loads(payload).get("text") or ""), None)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode()[:300]
        except OSError:
            pass
        #: THE BODY OF A 4xx IS KEPT. A biasing field that the server
        #: REJECTS and one it silently ignores are opposite findings, and
        #: a bare status code cannot tell them apart.
        return ((time.monotonic() - t0) * 1000.0, int(e.code), "",
                f"HTTP {e.code}: {detail}")
    except (urllib.error.URLError, OSError, ValueError,
            json.JSONDecodeError) as e:
        return ((time.monotonic() - t0) * 1000.0, None, "", type(e).__name__)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    key = b1.secrets_read.yaml_api_key()
    if not key:
        print("no api key; refusing to run", file=sys.stderr)
        return 2
    clips = json.loads((b1.REPO / "bench/103/gx10-2/B4-index.json").read_text())
    pcm = {c["id"]: b1.pcm_of(c["file"]) for c in clips}
    url, model = b1.ENGINES["granite"]

    words = ", ".join(HOUSE_WORDS)
    decoys = ", ".join(DECOY_WORDS)
    arms = {
        "control": dict(),
        "prompt": dict(prompt=words),
        "hotwords": dict(hotwords=words),
        "both": dict(prompt=words, hotwords=words),
        #: The sentence form, in case a bare comma list reads to the decoder
        #: as text to transcribe rather than as guidance. Named separately so
        #: a null on one is not reported as a null on the other.
        "prompt_sentence": dict(
            prompt=f"The speaker may use these words: {words}."),
        "decoy_prompt": dict(prompt=decoys),
    }

    recs = []
    for arm, kw in arms.items():
        for rep in range(a.repeats):
            for c in clips:
                ms, st, text, err = post_with(url, model, pcm[c["id"]], key, **kw)
                recs.append(dict(arm=arm, clip=c["id"], rep=rep,
                                 latency_ms=round(ms, 2), status=st,
                                 text=text, error=err,
                                 reference=c["text"], shape=c["shape"]))
            print(f"  {arm:16s} rep {rep + 1}/{a.repeats} done", file=sys.stderr)
    pathlib.Path(a.out).write_text(json.dumps(recs, indent=1) + "\n")

    bad = [r for r in recs if r["status"] != 200]
    if bad:
        print(f"\n{len(bad)} non-200 responses; first: {bad[0]['arm']} "
              f"{bad[0]['error']}\n")

    by = collections.defaultdict(dict)
    for r in recs:
        if r["status"] == 200:
            by[r["arm"]].setdefault(r["clip"], []).append(r["text"])

    ctrl = {c: v[0] for c, v in by.get("control", {}).items()}
    print(f"\n{'arm':16s} {'n':>4s} {'determ':>7s} {'clips differing from control':>30s}")
    for arm, cl in by.items():
        diff = [c for c, v in cl.items() if ctrl.get(c) != v[0]]
        det = all(len(set(v)) == 1 for v in cl.values())
        print(f"{arm:16s} {sum(len(v) for v in cl.values()):4d} "
              f"{'yes' if det else 'NO':>7s} "
              f"{(', '.join(sorted(diff)) if diff else 'none -- IDENTICAL'):>30s}")

    print("\nthe four known misrecognitions, per arm:")
    targets = [("Sortformer", "n01"), ("Nemotron", "n02"),
               ("coxa", "n04"), ("tripod gait", "n05")]
    print(f"  {'arm':16s} " + "  ".join(f"{w:<22s}" for w, _ in targets))
    for arm, cl in by.items():
        cells = []
        for w, clip in targets:
            got = cl.get(clip, [""])[0].lower()
            cells.append(("YES " if w.lower() in got else "no  ") +
                         f"{got[:17]:<17s}")
        print(f"  {arm:16s} " + "  ".join(cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
