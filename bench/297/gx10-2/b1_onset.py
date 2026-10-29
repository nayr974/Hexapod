"""Task 297 step 2: does bounding the clip at the speech onset remove the
phantom head, and is the head guard (route b) still needed afterwards?

**THE ENGINE IS THE LIVE ONE AND THE CODE IS THE SHIPPED ONE.** The clips are
built by calling `second_pass.UtteranceBuffer` itself -- the writer, not a
re-implementation -- and the onset is marked by the real `vad.SileroVad`
reading the real `silero_vad.onnx`, so the POST arm's clip is the clip the
gateway would send and not one this file composed. `transcribe()` is
production's own, loaded by path out of THIS worktree and asserted to be.

**THE TWO ARMS ARE INTERLEAVED AND THEIR ORDER ALTERNATES**, because an
engine measured in two blocks is an engine measured twice (CLAUDE.md: "a
bench control is INTERLEAVED").

**A ZERO ONLY COUNTS WHERE THE SUBJECT WAS OBSERVABLE.** The POST arm's
denominator is not "every fixture": it is the fixtures whose PRE twin was
READ (a 200 with a non-empty transcript) AND carried a phantom head in the
same run. A POST clip that could not be read is recorded as UNREADABLE and
is never counted as "no phantom" -- those are different states, and the
Parakeet control in results 297 section 2 counts for exactly this reason.

**NOTHING HERE TOUCHES THE ROBOT.** gx10-1's brain is not dialled, not
restarted and not reconfigured; this drives gx10-2's own
`stt-granite.service` on :18806, which this box owns. No live session, no
replay, no turn.

THE KEY NEVER REACHES AN ARGV OR A RECORD: `bench/82/gx10-2/secrets_read.py`
parses the gitignored env file without executing it, and the value goes
straight into an Authorization header. The JSON this writes carries
transcripts of SYNTHESISED bench sentences and latencies only.
"""
from __future__ import annotations

import argparse
import array
import asyncio
import hashlib
import json
import pathlib
import random
import re
import struct
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "bench" / "82" / "gx10-2"))
sys.path.insert(0, str(REPO / "brain" / "src"))
import secrets_read  # noqa: E402

from brain.gateway_voice import second_pass as SP  # noqa: E402
from brain.gateway_voice import vad as VAD  # noqa: E402
#: THE ENDPOINTER'S OWN PATH-1 RULE, imported and not retyped. `complete` is
#: what decides a pause is a turn, and `VAD_MIN_TURN_S` is the guard it
#: measures against; the clip model below calls them rather than describing
#: them, so a change to either moves this bench with it.
from brain.gateway_voice.turn_end import VAD_MIN_TURN_S, complete  # noqa: E402

for _m in (SP, VAD):
    assert str(pathlib.Path(_m.__file__).resolve()).startswith(str(REPO)), _m.__file__

RATE = 16000
FRAME = 512 * 2                     # the contract's 32 ms socket frame
ARCHIVE = pathlib.Path.home() / "bench-archive" / "103"
VAD_MODEL = "/home/ryan/build/silero-vad/silero_vad.onnx"
URL = "http://192.168.88.3:18806/v1/audio/transcriptions"
MODELS = "http://192.168.88.3:18806/v1/models"
MODEL = "granite-speech-4.1-2b"


# ------------------------------------------------------------------ audio

def pcm_of(path: pathlib.Path) -> bytes:
    raw = path.read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"{path}: not RIFF/WAVE")
    fmt, nch = struct.unpack("<HH", raw[20:24])
    rate = struct.unpack("<I", raw[24:28])[0]
    bits = struct.unpack("<H", raw[34:36])[0]
    if (fmt, nch, rate, bits) != (1, 1, RATE, 16):
        raise ValueError(f"{path}: fmt={fmt} ch={nch} rate={rate} bits={bits}")
    if raw[36:40] != b"data":
        raise ValueError(f"{path}: header is not the canonical 44 bytes")
    return raw[44:]


def room(seconds: float, seed: int, peak: int = 60) -> bytes:
    """A QUIET ROOM, not digital silence. `peak` 60 of 32768 is about -55
    dBFS, which is what a still room reads as on this microphone's scale and
    is far below Silero's threshold -- the point being that the VAD does not
    open on it, which is the condition route (a) depends on."""
    rng = random.Random(seed)
    n = int(seconds * RATE)
    a = array.array("h", (rng.randint(-peak, peak) for _ in range(n)))
    return a.tobytes()


def attenuate(pcm: bytes, db: float) -> bytes:
    g = 10.0 ** (db / 20.0)
    a = array.array("h")
    a.frombytes(pcm)
    for i, v in enumerate(a):
        a[i] = max(-32768, min(32767, int(v * g)))
    return a.tobytes()


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:16]


# ------------------------------------------------------------- the fixtures

def build_fixtures(bases, robot_pcm):
    """Each fixture is ONE INTER-FINAL SPAN: the head the buffer accumulated
    since the previous final, then his sentence. The shapes are the ones
    results 297 measured, not invented ones.
    """
    out = []
    for i, b in enumerate(bases):
        utt = pcm_of(pathlib.Path(b["file"]))
        for head_id, head in (
            # the within-run control: what an utterance alone looks like
            ("none", b""),
            # results 297 section 4.1's own turn: 43.7 s of span, under the cap
            ("room44", room(43.7, 1000 + i)),
            # the capped class: 20 of 22 of these carried the phantom
            ("room60", room(62.0, 2000 + i)),
            # SECTION 4's NEGATIVE-GAP HALF, in its two levels. The robot's
            # own reply through the microphone, inside a 62 s span, laid out
            # as section 4.1's turn was: 5.4 s of room, the reply, then the
            # rest of the span, then his sentence.
            #
            # -20 dB is an echo the VAD HEARS: `speech_start` fires on the
            # robot at 6.37 s, so the endpointer's path 1 finalises when it
            # stops and the span is TWO clips, not one. -50 dB is below this
            # model's floor (measured here: it opens at -40 and not at -45),
            # and that is results 297 section 4.1's measured case exactly --
            # "the streaming pass recognised nothing in those 31.87 s".
            # Which of the two the room produces decides whether route (a)
            # is exposed at all, so both are driven.
            ("tail60", room(5.4, 3000 + i) + attenuate(robot_pcm, -20.0)
             + room(62.0 - 5.4 - len(robot_pcm) / (2.0 * RATE), 3500 + i)),
            ("tail60faint", room(5.4, 4000 + i) + attenuate(robot_pcm, -50.0)
             + room(62.0 - 5.4 - len(robot_pcm) / (2.0 * RATE), 4500 + i)),
        ):
            out.append({
                "id": f"{b['id']}:{head_id}",
                "base": b["id"],
                "head": head_id,
                "reference": b["text"],
                "head_s": round(len(head) / (2.0 * RATE), 3),
                "utt_s": round(len(utt) / (2.0 * RATE), 3),
                "sha_span": sha(head + utt),
                "_pcm": head + utt,
            })
    return out


def drive(span: bytes, *, mark: bool) -> dict:
    """One inter-final span through the shipped buffer and the real VAD.

    **BOTH ARMS TAKE AT EVERY FINAL**, because both do in production:
    `take` has always emptied the buffer in `_maybe_second_pass`, so the
    clip was never unbounded on the RIGHT. The arms differ in one call --
    `mark_onset` on `speech_start` -- and `mark=False` is the pre-fix call
    graph exactly, which is how results 297's 336 Granite rows were
    produced.

    The final is the ENDPOINTER'S path 1, called and not retyped: at each
    `speech_end`, `complete(voiced_span, engine_eou=False, VAD_MIN_TURN_S)`.
    `voiced_span` is `turn_end._voiced_span`'s own formula, the audio clock
    now less this turn's `_speech_start_at`.

    The clip the measurement is about is the LAST one, the one carrying his
    sentence; the earlier ones are the turns the robot's own echo opened,
    counted and reported rather than discarded.
    """
    vad = VAD.SileroVad(VAD_MODEL)
    buf = SP.UtteranceBuffer()
    onsets: list[float] = []
    clips: list[dict] = []
    start_at: float | None = None

    def take(reason: str) -> None:
        lead = buf.lead_s
        clips.append({"pcm": buf.take(), "truncated": buf.truncated,
                      "lead_s": round(lead, 3), "reason": reason})
        buf.truncated = False

    for i in range(0, len(span), FRAME):
        frame = span[i:i + FRAME]
        buf.add(frame)
        for ev in vad.feed(frame):
            if ev.kind == "speech_start":
                onsets.append(round(ev.at_s, 3))
                start_at = ev.at_s
                if mark:
                    buf.mark_onset()
            elif ev.kind == "speech_end":
                voiced = max(0.0, ev.at_s - (start_at if start_at is not None
                                             else ev.at_s))
                done, _conf = complete(voiced, False, VAD_MIN_TURN_S)
                start_at = None
                if done:
                    take("silence")
            elif ev.kind == "turn_timeout":
                start_at = None
                take(ev.source or "turn_timeout")
    #: The span ends at HIS final: that is what an inter-final span is.
    take("final")
    last = clips[-1]
    return {"pcm": last["pcm"], "truncated": last["truncated"],
            "lead_s": last["lead_s"], "onsets": onsets,
            "finals_before": len(clips) - 1,
            "clip_reasons": [c["reason"] for c in clips]}


# -------------------------------------------------------------- the checker

_WORD = re.compile(r"[a-z0-9']+")


def words(text: str) -> list[str]:
    return _WORD.findall((text or "").lower())


def head_verdict(transcript: str, reference: str) -> dict:
    """A PHANTOM HEAD is leading text the clip's own sentence does not
    contain -- step 1's definition, which is deliberately not a word list:
    `loon`, `bfwatch tv 2021` and `thats okay` are the same defect as
    `thank you`.
    """
    t, r = words(transcript), words(reference)
    if not t:
        return {"readable": False, "phantom": None, "head": None,
                "first_word_found": False}
    rset = set(r)
    head = []
    for w in t:
        if w in rset:
            break
        head.append(w)
    return {
        "readable": True,
        #: The checker's own positive control, per fixture: the reference's
        #: first word has to be IN the transcript, or this reading says
        #: nothing about a head -- an unreadable clip and a clean one are
        #: different states.
        "first_word_found": bool(r) and r[0] in t,
        "phantom": bool(head),
        "head": " ".join(head)[:120],
        "thank_you": " ".join(t[:2]) == "thank you",
    }


# ------------------------------------------------------------------ driving

def http_code(url: str, key: str | None) -> int:
    req = urllib.request.Request(url, method="GET")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except Exception as e:  # noqa: BLE001
        return int(getattr(e, "code", 0) or 0)


def transcribe(pcm: bytes, key: str, deadline_ms: float) -> dict:
    t0 = time.monotonic()
    res = asyncio.run(SP.transcribe(pcm, "", url=URL, api_key=key,
                                    deadline_ms=deadline_ms, model=MODEL))
    return {"source": res.source, "text": res.text,
            "latency_ms": res.latency_ms,
            "wall_ms": round((time.monotonic() - t0) * 1000.0, 1),
            "http_status": res.http_status}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    #: NOT production's 1,000 ms. The question here is WHAT the engine
    #: writes, not whether it answers in time; a deadline that fired would
    #: turn a phantom into a fail-open and hide the thing being counted. The
    #: real latency is recorded per call so the production budget can be
    #: read off this run anyway.
    ap.add_argument("--deadline-ms", type=float, default=120000.0)
    args = ap.parse_args()

    key = secrets_read.env_value("STT_API_KEY") or secrets_read.yaml_api_key()
    if not key:
        print("FAILED: no STT key; refusing to run", file=sys.stderr)
        return 2
    unkeyed = http_code(MODELS, None)
    if unkeyed != 401:
        print(f"FAILED: unkeyed /v1/models answered {unkeyed}, want 401",
              file=sys.stderr)
        return 2
    keyed = http_code(MODELS, key)
    if keyed != 200:
        print(f"FAILED: keyed /v1/models answered {keyed}, want 200",
              file=sys.stderr)
        return 2

    index = json.loads((REPO / "bench/103/gx10-2/B4-index.json").read_text())
    bases = [b for b in index if pathlib.Path(b["file"]).is_file()]
    if len(bases) < 8:
        print(f"FAILED: only {len(bases)} base clips found under {ARCHIVE}",
              file=sys.stderr)
        return 2
    #: The robot's own voice for the `tail60` head: a clip from the SAME
    #: synthesised set, which is the voice the TTS speaks with, attenuated as
    #: a microphone would hear it across the room.
    robot = pcm_of(ARCHIVE / "len-p90-108c.wav")

    fixtures = build_fixtures(bases, robot)
    rows = []
    for n, f in enumerate(fixtures):
        span = f.pop("_pcm")
        pre, post = drive(span, mark=False), drive(span, mark=True)
        arms = [("pre", pre), ("post", post)]
        if n % 2:                      # the order alternates, fixture by fixture
            arms.reverse()
        row = dict(f)
        row["order"] = [a for a, _ in arms]
        for name, clip in arms:
            r = transcribe(clip["pcm"], key, args.deadline_ms)
            v = head_verdict(r["text"], f["reference"])
            row[name] = {
                "clip_s": round(len(clip["pcm"]) / (2.0 * RATE), 3),
                "truncated": clip["truncated"],
                "onsets": clip["onsets"],
                "lead_s": clip.get("lead_s"),
                "finals_before": clip["finals_before"],
                "clip_reasons": clip["clip_reasons"],
                **r, **v,
            }
        rows.append(row)
        print(f"[{n + 1}/{len(fixtures)}] {f['id']:>18}  "
              f"pre {row['pre']['clip_s']:>6.2f}s phantom={row['pre']['phantom']}  "
              f"post {row['post']['clip_s']:>6.2f}s phantom={row['post']['phantom']}",
              flush=True)

    def tally(rs):
        read = [r for r in rs if r["readable"] and r["first_word_found"]]
        return {"n": len(rs), "readable_and_observable": len(read),
                "unreadable": sum(1 for r in rs if not r["readable"]),
                "read_but_no_anchor": sum(
                    1 for r in rs if r["readable"] and not r["first_word_found"]),
                "phantom": sum(1 for r in read if r["phantom"]),
                "thank_you": sum(1 for r in read if r.get("thank_you"))}

    #: THE DENOMINATOR THAT MAKES A POST ZERO MEAN SOMETHING: fixtures whose
    #: PRE twin was observable AND carried a phantom in this same run.
    cured, still, lost = [], [], []
    for r in rows:
        p, q = r["pre"], r["post"]
        if not (p["readable"] and p["first_word_found"] and p["phantom"]):
            continue
        if not q["readable"]:
            lost.append(r["id"])
        elif q["phantom"]:
            still.append({"id": r["id"], "head": q["head"]})
        else:
            cured.append(r["id"])

    summary = {
        "box": "gx10-2", "task": 297, "engine": MODEL, "url": URL,
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pre_roll_s": SP.ONSET_PRE_ROLL_S,
        "fixtures": len(rows),
        "pre": tally([r["pre"] for r in rows]),
        "post": tally([r["post"] for r in rows]),
        "by_head": {h: {"pre": tally([r["pre"] for r in rows if r["head"] == h]),
                        "post": tally([r["post"] for r in rows if r["head"] == h])}
                    for h in ("none", "room44", "room60", "tail60",
                              "tail60faint")},
        "pre_phantom_population": len(cured) + len(still) + len(lost),
        "cured_by_route_a": len(cured),
        "phantom_survives_route_a": still,
        "post_unreadable_on_a_pre_phantom": lost,
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
