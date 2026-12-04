"""Brief 685: Silero VAD 6 against 5, through the gateway's own SileroVad.

Off-line, one thread. Every clip is fed to `brain.gateway_voice.vad.SileroVad`
-- the class the voice session builds, imported from THIS worktree -- in the
contract's 32 ms frames (1,024 bytes), with the live gateway's knobs
(`deploy`'s live brain.env on gx10-1 2026-11-28: only BRAIN_VOICE_MIN_SILENCE_S
is overridden, to 0.5; the rest are `turn_end`'s defaults). A fresh instance
per clip per model, state zeroed as at construction. The model order
alternates clip by clip.

Usage (gx10-2, one thread, under nice):
  OMP_NUM_THREADS=1 nice -n 10 python -I bench/685/compare.py \
      --v5 <v5.onnx> --v6 <v6.onnx> --clips <ring copy> --joined <joined.json> \
      --heads <clause-head copy> --archive103 ~/bench-archive/103 --out <dir>

Writes <out>/per-clip.jsonl (events per clip per model, no audio, no text)
and <out>/cpu.json. Prints nothing it does not also write.
"""

from __future__ import annotations

import argparse
import array
import json
import pathlib
import random
import sys
import time
import wave

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "brain" / "src"))

import numpy as np  # noqa: E402

from brain.gateway_voice import turn_end  # noqa: E402
from brain.gateway_voice import vad as VAD  # noqa: E402

assert str(pathlib.Path(VAD.__file__).resolve()).startswith(str(REPO)), VAD.__file__

RATE = 16000
FRAME = 1024
PAD_S = 1.0  # digital zeros after every clip so a close can resolve
#: The live gateway's knobs (server.make_vad_factory's arguments).
LIVE = dict(
    threshold=turn_end.VAD_THRESHOLD,
    strong_threshold=turn_end.VAD_STRONG_THRESHOLD,
    min_speech_s=turn_end.VAD_MIN_SPEECH_S,
    min_silence_s=0.5,  # BRAIN_VOICE_MIN_SILENCE_S=0.5 in the live brain.env
    max_silence_s=turn_end.TURN_MAX_SILENCE_S,
    max_turn_s=turn_end.TURN_MAX_SPEECH_S,
    num_threads=1,
)
PAUSE_WINDOWS = 4  # 4 x 32 ms = 0.128 s


def wav_pcm(path: pathlib.Path) -> tuple[bytes, int]:
    with wave.open(str(path)) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2, path
        return w.readframes(w.getnframes()), w.getframerate()


# --- results 297's fixture helpers, verbatim (bench/297/gx10-2/b1_onset.py)
def room(seconds: float, seed: int, peak: int = 60) -> bytes:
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


def resample_24k_16k(pcm: bytes) -> bytes:
    """x2 up, 63-tap Hann-windowed sinc at 7.6 kHz, /3 down."""
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
    up = np.zeros(len(x) * 2)
    up[::2] = x * 2.0
    n = np.arange(-31, 32)
    fc = 7600.0 / 48000.0
    h = 2 * fc * np.sinc(2 * fc * n) * np.hanning(63)
    y = np.convolve(up, h, mode="same")[::3]
    return np.clip(np.round(y), -32768, 32767).astype("<i2").tobytes()


def build(args) -> list[dict]:
    clips: list[dict] = []
    joined = {o["clip"]: o for o in json.loads(pathlib.Path(args.joined).read_text())}
    for p in sorted(pathlib.Path(args.clips).glob("*.wav")):
        o = joined.get(p.name)
        if o is None:
            kind = "unknown"
        elif o["src"] == "second_pass_no_speech":
            kind = "no_speech"
        elif (o["sp_chars"] or 0) > 0 or (o["st_chars"] or 0) > 0:
            kind = "speech"
        else:
            kind = "unknown"  # second pass errored and streaming had no text
        pcm, sr = wav_pcm(p)
        assert sr == RATE, p
        clips.append({"id": p.name, "kind": kind, "pcm": pcm,
                      "bound": o and o["bound"], "user_src": o and o["user_src"]})
    # results 297's own-voice spans: the robot's reply at -20 dB (heard) and
    # -50 dB (not heard) inside 62 s of room, seeds as 297's; the robot part
    # only (his sentence after it is 297's, not his).
    index = json.loads((REPO / "bench/103/gx10-2/B4-index.json").read_text())
    robot, _ = wav_pcm(pathlib.Path(args.archive103) / "len-p90-108c.wav")
    rs = len(robot) / (2.0 * RATE)
    for i, b in enumerate(index):
        clips.append({"id": f"297:{b['id']}:tail60", "kind": "own_voice_297", "level": -20,
                      "pcm": room(5.4, 3000 + i) + attenuate(robot, -20.0)
                      + room(62.0 - 5.4 - rs, 3500 + i)})
        clips.append({"id": f"297:{b['id']}:tail60faint", "kind": "own_voice_297", "level": -50,
                      "pcm": room(5.4, 4000 + i) + attenuate(robot, -50.0)
                      + room(62.0 - 5.4 - rs, 4500 + i)})
        clips.append({"id": f"297:{b['id']}:room44", "kind": "no_speech_297", "pcm": room(43.7, 1000 + i)})
        clips.append({"id": f"297:{b['id']}:room60", "kind": "no_speech_297", "pcm": room(62.0, 2000 + i)})
    # the live voice's own clause heads (brief 662d's ring), as a mic would
    # hear them across the room at four levels.
    for k, p in enumerate(sorted(pathlib.Path(args.heads).glob("slot-*.wav"))):
        pcm, sr = wav_pcm(p)
        assert sr == 24000, p
        head = resample_24k_16k(pcm)
        for db in (-20, -30, -40, -50):
            clips.append({"id": f"head:{p.stem}:{db}", "kind": "own_voice_head", "level": db,
                          "pcm": room(2.0, 7000 + k) + attenuate(head, float(db)) + room(2.0, 7500 + k)})
    return clips


FUSE = {
    # 685b: both models score every window; one probability goes to the
    # gateway's own `decide`. `v6min`: v6 alone while closed (the open), the
    # MIN of the two while open (staying open).
    "mean": lambda p5, p6, open_: (p5 + p6) / 2.0,
    "min": lambda p5, p6, open_: min(p5, p6),
    "max": lambda p5, p6, open_: max(p5, p6),
    "v6min": lambda p5, p6, open_: min(p5, p6) if open_ else p6,
}


class FusedVad(VAD.SileroVad):
    """685b: the gateway's SileroVad on v5, plus a v6 session; per window the
    two probabilities are fused by `rule` and handed to the unchanged
    `decide`, one window at a time so `v6min` reads the state that window
    meets."""

    def __init__(self, v5: str, v6: str, rule: str, **knobs) -> None:
        super().__init__(v5, **knobs)
        self.rule = FUSE[rule]
        self._six = VAD.SileroVad(v6, **knobs)

    def feed(self, pcm16: bytes) -> list:
        a, b = self.score(pcm16), self._six.score(pcm16)
        out = []
        for (w, p5), (_, p6) in zip(a, b, strict=True):
            out += self.decide([(w, self.rule(p5, p6, self._triggered))])
        return out


def run(model, pcm: bytes, cpu: list[int], threshold: float | None = None) -> dict:
    series: list[tuple[float, bool]] = []
    v: VAD.SileroVad
    knobs = dict(LIVE)
    if threshold is not None:
        # The gateway has ONE threshold: `decide` treats prob >= threshold as
        # voiced (open run) and anything below as silence (close run), so the
        # close threshold moves 1:1 with the open one. `strong_threshold`
        # (0.70, the weak-run backstop) is its own constant and is not scaled.
        knobs["threshold"] = threshold

    def tap(at_s: float, prob: float, rms: float) -> None:
        series.append((prob, v._triggered))

    if isinstance(model, tuple):  # (rule, v5 path, v6 path)
        v = FusedVad(model[1], model[2], model[0], on_frame=tap, **knobs)
    else:
        v = VAD.SileroVad(model, on_frame=tap, **knobs)
    events = []
    data = pcm + b"\x00" * int(PAD_S * RATE * 2)
    for i in range(0, len(data) - len(data) % 2, FRAME):
        t0 = time.thread_time_ns()
        out = v.feed(data[i:i + FRAME])
        cpu.append(time.thread_time_ns() - t0)
        events += [[e.kind, round(e.at_s, 3), e.source] for e in out]
    # pauses inside an utterance: a sub-threshold run of >= 4 windows while
    # open that ends with the VAD still open and the next window voiced.
    pauses = []
    run_n = 0
    for prob, open_before in series:
        if open_before and prob < knobs["threshold"]:
            run_n += 1
        else:
            if open_before and run_n >= PAUSE_WINDOWS:
                pauses.append(run_n)
            run_n = 0
    return {"events": events, "windows": len(series), "pauses": pauses,
            "peak": round(max((p for p, _ in series), default=0.0), 4)}


def main() -> int:
    ap = argparse.ArgumentParser()
    for a in ("--v5", "--v6", "--clips", "--joined", "--heads", "--archive103", "--out"):
        ap.add_argument(a, required=True)
    #: The threshold arm: `--arm v6@0.60` adds an arm named so, on the v6
    #: (or v5) file, at that threshold. Without `--arm`: v5 and v6 at 0.5.
    #: 685b: `mean@`, `min@`, `max@`, `v6min@` run BOTH files fused (FUSE).
    ap.add_argument("--arm", action="append", default=[])
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    clips = build(args)
    files = {"v5": args.v5, "v6": args.v6}
    arms = {"v5": (args.v5, None), "v6": (args.v6, None)}
    if args.arm:
        arms = {}
        for spec in args.arm:
            name, thr = spec.split("@")
            src = files[name] if name in files else (name, args.v5, args.v6)
            arms[spec] = (src, float(thr))
    models = {k: v[0] for k, v in arms.items()}
    cpu = {k: [] for k in arms}
    # warm every session's first-run costs out of the timing
    for m in models.values():
        run(m, b"\x00" * RATE * 2, [])
    labels = list(arms)
    with (out / "per-clip.jsonl").open("w") as f:
        for n, c in enumerate(clips):
            r = n % len(labels)  # rotate the order clip by clip
            order = labels[r:] + labels[:r]
            row = {k: c.get(k) for k in ("id", "kind", "level", "bound", "user_src")}
            row["clip_s"] = round(len(c["pcm"]) / (2.0 * RATE), 3)
            row["order"] = order
            for name in order:
                row[name] = run(arms[name][0], c["pcm"], cpu[name], arms[name][1])
            f.write(json.dumps(row) + "\n")
    summary = {}
    for name, xs in cpu.items():
        a = np.array(xs, dtype=np.int64)
        summary[name] = {"feeds": int(len(a)), "total_ns": int(a.sum()),
                         "mean_us": round(float(a.mean()) / 1e3, 2),
                         "p50_us": round(float(np.percentile(a, 50)) / 1e3, 2),
                         "p95_us": round(float(np.percentile(a, 95)) / 1e3, 2),
                         "p99_us": round(float(np.percentile(a, 99)) / 1e3, 2)}
    summary["live_knobs"] = LIVE
    summary["models"] = {k: list(m) if isinstance(m, tuple) else m for k, m in models.items()}
    summary["thresholds"] = {k: v[1] for k, v in arms.items()}
    (out / "cpu.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
