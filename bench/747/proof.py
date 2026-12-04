"""Brief 747 proof at the landing, run by the parent around the voice restart
(as decision 301's option 1 was proved). Uncollected (bench/).

    python3 -I bench/747/proof.py before    # before the restart
    python3 -I bench/747/proof.py after     # after it; compares with before

Each phase, against the LIVE voice unit on 127.0.0.1:8013:
  1. REFUSES unless his last voice turn (turns, source 'voice', session 'reachy',
     read with mode=ro on gx10-1) is at least 10 minutes old.
  2. The four sentences (744's three listening sentences and "I will back you
     up.") x5 runs: sha256 of each render's PCM, which must agree across runs.
  3. First byte alone: those 20 renders.
  4. First byte beside a bench Tier B call: one call at a time to the live Tier B
     (user `bench-747`, priority 10, never session reachy), s0 asked 0.2 s after
     a ~5.9k-token prompt leaves (x3), and 1.5 s into a 600-token decode (x2).
  5. `after` only: the restart's times (systemd's own timestamps and the
     container's start), the live log's 747 line after that start, and the
     before/after byte identity per sentence.
Raw results: bench/747/raw/<phase>.json. The TTS key is read from the running
container's process environment (that one name) and the Tier B key from
speech-box.env by a parser; neither is printed.
"""
import hashlib
import json
import os
import random
import statistics as st
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
TTS_URL = "http://127.0.0.1:8013"
TIERB_URL = "http://192.168.88.3:8004/v1/chat/completions"
LOG = os.path.expanduser("~/.local/state/hexapod/log/tts-qwen3-vc.log")
TEXTS = [
    "Karaoke. I have been sitting here philosophizing about a goose while you were warming up your voice.",
    "I would pick something with a chorus I could get wrong convincingly.",
    "I will back you up. But I am doing it lying down.",
    "I will back you up.",
]
RUNS = 5
QUIET_S = 600


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def his_last_turn_age_s():
    q = ("import sqlite3,datetime as D\n"
         "c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)\n"
         "r=c.execute(\"select ts from turns where source='voice' and session_id='reachy' "
         "order by id desc limit 1\").fetchone()\n"
         "print(r[0] if r else '')\n")
    out = subprocess.run(["ssh", "ryan@192.168.88.1", "timeout 60 python3 -"], input=q,
                         capture_output=True, text=True, timeout=90, check=True).stdout.strip()
    if not out:
        return None, float("inf")
    ts = datetime.fromisoformat(out.replace("Z", "+00:00"))
    return out, (datetime.now(timezone.utc) - ts).total_seconds()


def tts_key():
    """TTS_API_KEY from the running container's main process: that one name only."""
    pid = subprocess.run(["sg", "docker", "-c", "docker inspect qwen3-tts-vc --format '{{.State.Pid}}'"],
                         capture_output=True, text=True, check=True).stdout.strip()
    with open(f"/proc/{int(pid)}/environ", "rb") as f:
        for item in f.read().split(b"\0"):
            if item.startswith(b"TTS_API_KEY="):
                return item.split(b"=", 1)[1].decode()
    return ""


def tierb_key():
    for line in open(os.path.expanduser("~/.config/hexapod/speech-box.env")):
        if line.startswith("BRAIN_TIER_B_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def render(key, text):
    body = json.dumps({"model": "tts-1", "input": text, "voice": "ref_voice",
                       "response_format": "pcm"}).encode()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"{TTS_URL}/v1/audio/speech", data=body, headers=headers)
    t_send = time.time()
    t0 = time.perf_counter()
    first, pcm = None, b""
    with urllib.request.urlopen(req, timeout=120) as r:
        while True:
            b = r.read(4096)
            if not b:
                break
            if first is None:
                first = (time.perf_counter() - t0) * 1000.0
            pcm += b
    total = (time.perf_counter() - t0) * 1000.0
    return {"t_send": t_send, "first_byte_ms": first, "total_ms": total,
            "audio_s": len(pcm) / 48000.0, "sha256": hashlib.sha256(pcm).hexdigest()}


def tierb_call(key, words, max_tokens, rec):
    rng = random.Random()
    vocab = ("the clock tower river morning engine garden letter window harbour signal "
             "copper lantern meadow orbit pencil thunder valley whistle anchor bridge").split()
    text = f"[{rng.getrandbits(64):016x}] Notes follow. " + " ".join(rng.choice(vocab) for _ in range(words))
    body = {"model": "tier-b", "priority": 10, "user": "bench-747", "max_tokens": max_tokens,
            "temperature": 0.7, "stream": True, "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": text + "\n\nSummarise the notes above at length."}],
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(TIERB_URL, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    rec["t_send"] = time.time()
    toks = []
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            for raw in r:
                line = raw.decode().strip()
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                d = json.loads(line[6:])
                if d.get("usage"):
                    rec["usage"] = d["usage"]
                for c in d.get("choices", []):
                    delta = c.get("delta") or {}
                    if delta.get("content") or delta.get("reasoning_content"):
                        toks.append(time.time())
    except Exception as e:  # noqa: BLE001
        rec["err"] = f"{type(e).__name__}: {e}"[:200]
    rec["t_end"] = time.time()
    rec["ttft_ms"] = (toks[0] - rec["t_send"]) * 1000.0 if toks else None
    rec["tokens"] = len(toks)


def beside(tts_k, tb_k, words, max_tokens, lead_s):
    rec = {"words": words, "max_tokens": max_tokens, "lead_s": lead_s}
    th = threading.Thread(target=tierb_call, args=(tb_k, words, max_tokens, rec))
    th.start()
    time.sleep(lead_s)
    rec["tts"] = render(tts_k, TEXTS[0])
    th.join()
    return rec


def unit_times():
    props = subprocess.run(["systemctl", "--user", "show", "tts-qwen3-vc.service", "-p",
                            "MainPID,NRestarts,ActiveState,ExecMainStartTimestamp,ActiveEnterTimestamp,"
                            "InactiveEnterTimestamp,InactiveExitTimestamp,ActiveExitTimestamp"],
                           capture_output=True, text=True).stdout
    started = subprocess.run(["sg", "docker", "-c",
                              "docker inspect qwen3-tts-vc --format '{{.State.StartedAt}}'"],
                             capture_output=True, text=True).stdout.strip()
    return dict(line.split("=", 1) for line in props.splitlines() if "=" in line), started


def log_lines_since(marker_utc, needle):
    out = []
    for line in open(LOG, errors="replace"):
        if needle in line:
            out.append(line.rstrip()[:300])
    return out[-5:]


def brain_requests(t_from, t_to):
    """Live (brain) speech requests in the log while this ran: they share the lock."""
    n = 0
    for line in open(LOG, errors="replace"):
        if "tts.accepted" in line and "at=" in line:
            at = line.split("at=", 1)[1].split()[0]
            if t_from <= at <= t_to:
                n += 1
    return n


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else ""
    if phase not in ("before", "after"):
        sys.exit("usage: proof.py before|after")
    os.makedirs(RAW, exist_ok=True)
    last, age = his_last_turn_age_s()
    print(f"his last voice turn {last} ({age:.0f} s ago)")
    if age < QUIET_S:
        sys.exit(f"REFUSED: his last voice turn is {age:.0f} s old (< {QUIET_S} s); nothing was sent")
    out = {"phase": phase, "started": utc(), "his_last_voice_turn": last, "age_s": age}
    if phase == "after":
        out["unit"], out["container_started"] = unit_times()
        out["log_747"] = log_lines_since(out["container_started"], "747: fast_generate_streaming rebound")
    tk, bk = tts_key(), tierb_key()
    if not tk or not bk:
        sys.exit("a key was not found (TTS_API_KEY in the container, BRAIN_TIER_B_KEY in speech-box.env)")
    render(tk, "Warm up.")  # the first request after a restart pays a mask-table rebuild
    runs = []
    for run in range(RUNS):
        for i, t in enumerate(TEXTS):
            r = render(tk, t)
            r.update(run=run, s=f"s{i}")
            runs.append(r)
            print(f"run {run} s{i}: first byte {r['first_byte_ms']:.0f} ms, {r['audio_s']:.2f} s, {r['sha256'][:16]}")
    out["alone"] = runs
    out["sha256"] = {f"s{i}": sorted({r["sha256"] for r in runs if r["s"] == f"s{i}"}) for i in range(4)}
    out["stable"] = all(len(v) == 1 for v in out["sha256"].values())
    out["beside_prefill"] = [beside(tk, bk, 5600, 150, 0.2) for _ in range(3)]
    out["beside_decode"] = [beside(tk, bk, 200, 600, 1.5) for _ in range(2)]
    out["ended"] = utc()
    out["brain_requests_during"] = brain_requests(out["started"], out["ended"])
    fb = [r["first_byte_ms"] for r in runs]
    summary = {"first_byte_alone_p50": st.median(fb),
               "first_byte_beside_prefill": [round(b["tts"]["first_byte_ms"]) for b in out["beside_prefill"]],
               "tierb_ttft_beside_prefill": [round(b["ttft_ms"] or -1) for b in out["beside_prefill"]],
               "first_byte_beside_decode": [round(b["tts"]["first_byte_ms"]) for b in out["beside_decode"]],
               "stable_across_runs": out["stable"]}
    if phase == "after":
        before = json.load(open(os.path.join(RAW, "before.json")))
        summary["byte_identical_to_before"] = {s: before["sha256"][s] == out["sha256"][s] for s in out["sha256"]}
    out["summary"] = summary
    json.dump(out, open(os.path.join(RAW, f"{phase}.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))
    if phase == "after":
        print("unit:", json.dumps(out["unit"]), "container started:", out["container_started"])
        print("747 line in the live log:", out["log_747"][-1:] or "MISSING")


if __name__ == "__main__":
    main()
