#!/usr/bin/env python3
"""Task 72 Part B: what chunk_size buys, on gx10-2, under today's load.

Bench session only. Every request holds the service's _model_lock for its whole
synthesis, so this must run only inside a window the planning session has called.

Reads its own truth from two places and mixes neither:
  * the SERVICE's timing lines (task 72 A.1) for prefill/decode/audio per chunk
    and the lock wait -- the engine's own numbers;
  * this box's clock for first byte and last byte -- what a caller sees.

The keep rule is Tier B idle for the WHOLE request on a 1 Hz record sampled here,
because no such sampler runs on this box otherwise. A row that fails it is kept
in the raw table and excluded from the summary; both counts are reported.
"""
from __future__ import annotations
import argparse, json, pathlib, re, subprocess, sys, threading, time, urllib.request, wave
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[3]
VOICES = ROOT / "deploy/tts-qwen3-vc/voices.json"
CLAUSES = ROOT / "bench/72/clauses.txt"
OUT = ROOT / "bench/72/gx10-2"
ARCHIVE = pathlib.Path.home() / "bench-archive/72/listening"
URL = "http://127.0.0.1:8013/v1/audio/speech"
TIERB_METRICS = "http://192.168.200.2:8004/metrics"
SR = 24000            # openai_server.py:74; NOT the body's 16 kHz sink
GAP_S = 30.0          # brief: at least 30 s apart from any other request
CONTAINER = "qwen3-tts-vc"


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def api_key() -> str:
    """Non-executing parse. The value is never printed or logged."""
    p = pathlib.Path.home() / ".config/hexapod/speech-box.env"
    for line in p.read_text().splitlines():
        m = re.fullmatch(r"\s*([A-Z_][A-Z0-9_]*)=(.*)", line.strip())
        if m and m.group(1) == "TTS_API_KEY":
            v = m.group(2).strip()
            return v[1:-1] if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'" else v
    return ""


class TierBSampler(threading.Thread):
    """1 Hz record of Tier B's own load. The keep rule reads this, not a guess."""
    def __init__(self, path: pathlib.Path):
        super().__init__(daemon=True)
        self.path, self.rows, self.stop = path, [], threading.Event()

    def run(self):
        while not self.stop.is_set():
            t = time.time()
            running = waiting = None
            try:
                with urllib.request.urlopen(TIERB_METRICS, timeout=2) as r:
                    for line in r.read().decode().splitlines():
                        if line.startswith("vllm:num_requests_running{"):
                            running = float(line.rsplit(" ", 1)[1])
                        elif line.startswith("vllm:num_requests_waiting{"):
                            waiting = float(line.rsplit(" ", 1)[1])
            except Exception:
                pass
            self.rows.append((t, running, waiting))
            self.stop.wait(1.0)

    def idle_between(self, t0: float, t1: float):
        """(idle, samples_seen). Unknown counts as NOT idle -- absence of a
        reading is not evidence of quiet."""
        seen = [r for r in self.rows if t0 <= r[0] <= t1]
        if not seen:
            return False, 0
        ok = all(r[1] == 0.0 and r[2] == 0.0 for r in seen)
        return ok, len(seen)

    def write(self):
        with self.path.open("w") as f:
            f.write("# epoch\tutc\tnum_requests_running\tnum_requests_waiting\n")
            for t, run, wait in self.rows:
                f.write(f"{t:.3f}\t{datetime.fromtimestamp(t, timezone.utc).strftime('%H:%M:%S.%f')[:-3]}Z"
                        f"\t{'' if run is None else run}\t{'' if wait is None else wait}\n")


LINE = re.compile(
    r"tts\.chunk rid=(\w+) at=(\S+) idx=(\d+) steps=(\d+) prefill_ms=([\d.]+) "
    r"decode_ms=([\d.]+) pcm_bytes=(\d+) audio_ms=([\d.]+) is_final=(\w+) since_accept_ms=([\d.]+)")
ACC = re.compile(r"tts\.accepted rid=(\w+) at=(\S+) voice=(\S+) chars=(\d+)")
LOCK = re.compile(r"tts\.lock_acquired rid=(\w+) at=(\S+) lock_wait_ms=([\d.]+) since_accept_ms=([\d.]+)")
FIN = re.compile(r"tts\.finished rid=(\w+) at=(\S+) since_accept_ms=([\d.]+)")


def log_lines(since_n: int) -> list[str]:
    out = subprocess.run(["docker", "logs", CONTAINER], capture_output=True, text=True)
    all_lines = (out.stdout + out.stderr).splitlines()
    return all_lines[since_n:], len(all_lines)


def log_len() -> int:
    out = subprocess.run(["docker", "logs", CONTAINER], capture_output=True, text=True)
    return len((out.stdout + out.stderr).splitlines())


def speak(clause: str, key: str, want_pcm: bool = False):
    body = {"model": "tts-1", "input": clause, "voice": "ref_voice", "response_format": "pcm"}
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})},
        method="POST")
    buf = bytearray()
    t0 = time.perf_counter(); w0 = time.time(); first = None
    with urllib.request.urlopen(req, timeout=180) as r:
        while True:
            b = r.read(4096)
            if not b:
                break
            if first is None:
                first = time.perf_counter()
            buf += b
    t1 = time.perf_counter()
    return {
        "wall_start": w0, "wall_end": time.time(),
        "first_byte_ms": round((first - t0) * 1000, 1) if first else None,
        "last_byte_ms": round((t1 - t0) * 1000, 1),
        "pcm_bytes": len(buf), "audio_s": round(len(buf) / 2 / SR, 3),
    }, (bytes(buf) if want_pcm else b"")


def parse_request(lines: list[str]) -> dict:
    """The service's own account of the most recent request in these lines."""
    acc = lock = fin = None
    chunks = []
    for ln in lines:
        m = ACC.search(ln)
        if m: acc = {"rid": m.group(1), "at": m.group(2), "chars": int(m.group(4))}
        m = LOCK.search(ln)
        if m: lock = {"lock_wait_ms": float(m.group(3)), "since_accept_ms": float(m.group(4))}
        m = LINE.search(ln)
        if m:
            chunks.append({"idx": int(m.group(3)), "steps": int(m.group(4)),
                           "prefill_ms": float(m.group(5)), "decode_ms": float(m.group(6)),
                           "pcm_bytes": int(m.group(7)), "audio_ms": float(m.group(8)),
                           "is_final": m.group(9) == "True", "since_accept_ms": float(m.group(10))})
        m = FIN.search(ln)
        if m: fin = {"since_accept_ms": float(m.group(3))}
    out = {"accepted": acc, "lock": lock, "chunks": chunks, "finished": fin}
    if chunks:
        c0 = chunks[0]
        # A.3's 91.5 ms, as its own column: everything before generation that is
        # neither prefill nor chunk-0 decode (seed, text split, voice-clone prompt).
        out["setup_before_generation_ms"] = round(
            c0["since_accept_ms"] - c0["prefill_ms"] - c0["decode_ms"], 3)
        out["first_chunk_ms"] = c0["since_accept_ms"]
        out["prefill_ms"] = c0["prefill_ms"]
        out["chunk0_decode_ms"] = c0["decode_ms"]
        aud = sum(c["audio_ms"] for c in chunks)
        dec = sum(c["decode_ms"] for c in chunks)
        out["audio_ms_total"] = round(aud, 1)
        out["decode_ms_total"] = round(dec, 1)
        out["cadence_wall_per_audio"] = round(dec / aud, 4) if aud else None
        # an underrun by the engine's own clock: a chunk that took longer to make
        # than the audio already delivered would take to play
        worst = None
        for i, c in enumerate(chunks[1:], start=1):
            played = chunks[i - 1]["audio_ms"]
            slack = played - c["decode_ms"]
            worst = slack if worst is None else min(worst, slack)
        out["min_slack_ms"] = None if worst is None else round(worst, 1)
        out["engine_underrun"] = (worst is not None and worst < 0)
    return out


def set_chunk_size(n: int) -> str:
    d = json.loads(VOICES.read_text())
    d["ref_voice"]["chunk_size"] = n
    VOICES.write_text(json.dumps(d, indent=2) + "\n")
    return subprocess.run(["sha256sum", str(VOICES)], capture_output=True, text=True).stdout.split()[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="validate inputs and send nothing")
    ap.add_argument("--sizes", default="4,6,8")
    ap.add_argument("--gap", type=float, default=GAP_S)
    a = ap.parse_args()

    clauses = [c for c in CLAUSES.read_text().splitlines() if c.strip()]
    sizes = [int(x) for x in a.sizes.split(",")]
    key = api_key()
    print(f"  clauses: {len(clauses)}  sizes: {sizes}  gap: {a.gap}s  key present: {bool(key)}")
    for i, c in enumerate(clauses):
        print(f"    {i+1:>2}. {len(c):>2} chars  {c}")
    if a.dry_run:
        print(f"  DRY RUN — nothing sent. voices.json currently chunk_size="
              f"{json.loads(VOICES.read_text())['ref_voice']['chunk_size']}")
        print(f"  would take ~{len(sizes)*(len(clauses)+3)*a.gap/60:.0f} min at {a.gap}s spacing")
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    sampler = TierBSampler(OUT / "B-tierb-1hz.tsv"); sampler.start()
    time.sleep(3)
    rows, stability, listening = [], [], []
    original = json.loads(VOICES.read_text())["ref_voice"]["chunk_size"]
    print(f"  voices.json chunk_size at start: {original}")
    try:
        for n in sizes:
            sha = set_chunk_size(n)
            print(f"\n  === arm chunk_size={n}  voices.json sha256 {sha[:16]}...  {utc()}")
            reload_seen = False
            for i, clause in enumerate(clauses):
                time.sleep(a.gap)
                before = log_len()
                cli, _ = speak(clause, key)
                new, _ = log_lines(before)
                svc = parse_request(new)
                if any("Hot-reloaded" in ln for ln in new):
                    reload_seen = True
                idle, nsamp = sampler.idle_between(cli["wall_start"], cli["wall_end"])
                row = {"chunk_size": n, "clause_index": i + 1, "chars": len(clause),
                       "voices_sha256": sha, "hot_reload_line_on_this_request":
                           any("Hot-reloaded" in ln for ln in new),
                       **{k: v for k, v in cli.items() if k not in ("wall_start", "wall_end")},
                       **{k: v for k, v in svc.items() if k != "chunks"},
                       "chunks": svc.get("chunks", []),
                       "tierb_idle": idle, "tierb_samples": nsamp}
                rows.append(row)
                print(f"    [{n}] {i+1:>2}/12 first={cli['first_byte_ms']}ms "
                      f"setup={svc.get('setup_before_generation_ms')} pre={svc.get('prefill_ms')} "
                      f"dec0={svc.get('chunk0_decode_ms')} cad={svc.get('cadence_wall_per_audio')} "
                      f"idle={idle}")
            print(f"    hot-reload line seen on an arm request: {reload_seen}")

            # B.3 seed stability: the same clause three times at the pinned seed
            c = clauses[-1]
            digs = []
            for k in range(3):
                time.sleep(a.gap)
                _, pcm = speak(c, key, want_pcm=True)
                import hashlib
                digs.append(hashlib.sha256(pcm).hexdigest())
            stability.append({"chunk_size": n, "clause": c, "sha256": digs,
                              "identical": len(set(digs)) == 1})
            print(f"    [{n}] seed stability: {'IDENTICAL' if len(set(digs))==1 else 'DIFFERS'}")

            # B.4 listening set
            long_clause = clauses[-4]
            time.sleep(a.gap)
            _, pcm = speak(long_clause, key, want_pcm=True)
            p1 = ARCHIVE / f"chunk{n}-single.wav"
            with wave.open(str(p1), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
            three, gaps = [], []
            for c3 in clauses[-3:]:
                time.sleep(a.gap)
                t_prev = time.perf_counter()
                cli3, pcm3 = speak(c3, key, want_pcm=True)
                three.append(pcm3); gaps.append(cli3["first_byte_ms"])
            joined = b""
            for j, pcm3 in enumerate(three):
                if j:
                    joined += b"\x00\x00" * int(SR * gaps[j] / 1000)
                joined += pcm3
            p2 = ARCHIVE / f"chunk{n}-three-clause.wav"
            with wave.open(str(p2), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(joined)
            import hashlib
            listening.append({"chunk_size": n,
                              "single": {"path": str(p1), "sha256": hashlib.sha256(p1.read_bytes()).hexdigest(),
                                         "seconds": round(len(pcm)/2/SR, 3), "clause": long_clause},
                              "three_clause": {"path": str(p2), "sha256": hashlib.sha256(p2.read_bytes()).hexdigest(),
                                               "seconds": round(len(joined)/2/SR, 3),
                                               "measured_gaps_ms": gaps}})
            print(f"    [{n}] listening set written")
    finally:
        sha_end = set_chunk_size(original)
        print(f"\n  voices.json restored to chunk_size={original}, sha256 {sha_end}")
        sampler.stop.set(); sampler.join(timeout=5); sampler.write()
        (OUT / "B1-raw-rows.json").write_text(json.dumps(rows, indent=2) + "\n")
        (OUT / "B3-seed-stability.json").write_text(json.dumps(stability, indent=2) + "\n")
        (OUT / "B4-listening-index.json").write_text(json.dumps(listening, indent=2) + "\n")
        print(f"  wrote {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
