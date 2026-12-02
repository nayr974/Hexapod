"""BRIEF 728's bench, step 5: twenty pairs for his ear, shuffled and unlabelled.

A harness, not a test. Twenty items chosen by seed (728) among those whose
line was spoken in BOTH arms; each line rendered through the bench voice
route (a bench copy of the live voice: the live image by id, the live voice
store COPIED, the live server files, 127.0.0.1:8017 only; `voice_start.sh`)
as the robot's voice says it with no mood instruct. Within each pair the old
and the new line are put in a seeded order as `pair-NN-A.wav` and
`pair-NN-B.wav`; which is which is written only to the key file.

Usage: voice.py OLD.jsonl NEW.jsonl OUTDIR KEY.md [--url http://127.0.0.1:8017]
"""
import argparse
import io
import json
import pathlib
import random
import urllib.request
import wave

SEED = 728
PAIRS = 20


def load(path: str) -> dict[int, dict]:
    return {int(r["i"]): r for r in (json.loads(x) for x in open(path) if x.strip())}


def line(r: dict) -> str:
    att = r.get("attempts") or []
    return (att[-1].get("speech") or "").strip() if att else ""


def speak(url: str, text: str) -> bytes:
    body = json.dumps({"model": "tts-1", "input": text, "voice": "ref_voice",
                       "response_format": "pcm"}).encode()
    req = urllib.request.Request(f"{url}/v1/audio/speech", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return resp.read()


def as_wav(pcm: bytes, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm[: len(pcm) - len(pcm) % 2])
    return buf.getvalue()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("outdir")
    ap.add_argument("key")
    ap.add_argument("--url", default="http://127.0.0.1:8017")
    a = ap.parse_args()
    old, new = load(a.old), load(a.new)
    both = sorted(k for k in set(old) & set(new)
                  if (old[k].get("l4") or {}).get("outcome") == "spoken"
                  and (new[k].get("l4") or {}).get("outcome") == "spoken"
                  and line(old[k]) and line(new[k]))
    rng = random.Random(SEED)
    chosen = sorted(rng.sample(both, min(PAIRS, len(both))))
    out = pathlib.Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    key = ["# Brief 728's twenty pairs: the key", "",
           "Which file of each pair is the old frame's line and which the new (the telling "
           "frame). Listen first; read this after. Seed 728, chosen among the "
           f"{len(both)} items spoken in both arms.", "",
           "| pair | item | kind | A | B | old line | new line |", "|---|---|---|---|---|---|---|"]
    for n, k in enumerate(chosen, 1):
        order = ["old", "new"]
        rng.shuffle(order)
        texts = {"old": line(old[k]), "new": line(new[k])}
        for slot, arm in zip("AB", order, strict=True):
            (out / f"pair-{n:02d}-{slot}.wav").write_bytes(as_wav(speak(a.url, texts[arm])))
        key.append(f"| {n:02d} | {k} | {old[k]['kind']} | {order[0]} | {order[1]} | "
                   f"{texts['old']} | {texts['new']} |")
        print("pair", n, "item", k, order, flush=True)
    pathlib.Path(a.key).write_text("\n".join(key) + "\n")


if __name__ == "__main__":
    main()
