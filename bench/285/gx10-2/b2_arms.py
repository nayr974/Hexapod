"""Task 285 step 5: the speed levers, each an arm against the stock recipe.

Ryan, 2026-10-25 19:40Z: "any options to speed granite up?". Results 279 3.2
found Granite's latency tracks OUTPUT CHARACTERS (r 0.83) and not audio
duration, which is the signature of an autoregressive decoder bound by weight
bandwidth. The arms this file drives test that: a lever that cuts weight bytes
should cut **ms per output token**, and one that does not is refuted.

Thresholds were written to `bench/285/gx10-2/THRESHOLDS.md` BEFORE any arm
ran, and that file discloses the outcome knowledge that existed (results
279's own figures).

**THE CONTROL IS INTERLEAVED AND ITS ORDER ALTERNATES**, as 279's was: back-
to-back granite/parakeet pairs remove the box's drift, and alternating which
engine leads removes the 58 ms advantage 279 measured for the second of a
pair.

**TOKENS ARE COUNTED BY THE ENGINE, NOT BY THIS CLIENT.** `ms per output
token` divides by the count `POST /tokenize` returns for the transcript the
engine produced (CLAUDE.md: "a token count is rendered through the ENGINE's
`/tokenize`"). A client-side `len(text.split())` would make the headline
number of this step a property of my tokeniser.

**THE LIVE PARAKEET IS THE ROBOT'S EAR.** It is dialled as a client at
production's own concurrency of one, which is a load it already serves on
every turn. Nothing here stops, restarts or reconfigures it, and no arm ever
posts to the brain.

**THE KEY NEVER REACHES AN ARGV OR A RECORD**: read by
`bench/82/gx10-2/secrets_read.py`, placed in an `Authorization` header, never
printed.

Record shape is results 279's `b1_latency.py`'s, deliberately, so
`bench/279/gx10-2/b2_accuracy.py` scores these transcripts unchanged against
the 0.0679 baseline.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "bench" / "82" / "gx10-2"))

import secrets_read  # noqa: E402

sys.path.insert(0, str(REPO / "bench" / "285" / "gx10-2"))
from b1_drive import load_second_pass, pcm_of  # noqa: E402

second_pass = load_second_pass()
_wav = second_pass._wav

#: Production's literal for the incumbent (`second_pass.MODEL` since task
#: 285), NOT the server's catalogue id.
PARAKEET_MODEL = second_pass.MODEL
GRANITE_MODEL = "granite-speech-4.1-2b"

#: Results 279 3.3's ladder, in CLIPS rather than characters: the character
#: and second columns are measured per run and reported, never assumed.
RUNGS = (1, 2, 4, 7, 10, 14)
#: Threshold E1's ladder. 120 s is the top because a keep-warm request every
#: N s only earns its place if the effect is still there at a gap longer than
#: any plausible pause in a conversation.
IDLE_GAPS_S = (0.15, 5.0, 30.0, 120.0)


def post_audio(url: str, model: str, pcm: bytes, key: str, timeout_s: float):
    """One transcription in the gateway's own multipart shape.

    The body is built from production's `_wav` and production's boundary,
    field for field with `second_pass._post`. Returns
    `(latency_ms, status, text, error)`.
    """
    b = "----hexapod-second-pass"
    body = (f"--{b}\r\nContent-Disposition: form-data; "
            f"name=\"model\"\r\n\r\n{model}\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n"
             ).encode()
    body += _wav(pcm) + b"\r\n" + f"--{b}--\r\n".encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    req.add_header("Authorization", f"Bearer {key}")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            payload = r.read().decode()
            ms = (time.monotonic() - t0) * 1000.0
            return ms, r.status, str(json.loads(payload).get("text") or ""), None
    except urllib.error.HTTPError as e:
        return ((time.monotonic() - t0) * 1000.0, int(e.code), "",
                f"HTTPError {e.code}")
    except (urllib.error.URLError, OSError, ValueError,
            json.JSONDecodeError) as e:
        return ((time.monotonic() - t0) * 1000.0, None, "", type(e).__name__)


def tokenize(base: str, model: str, text: str, key: str):
    """`POST /tokenize` on the engine that produced `text`; `None` on failure.

    A failure is reported as `None` and never as a guess: ms/token with a
    silently substituted count is the kind of number this step exists to
    avoid.
    """
    req = urllib.request.Request(
        f"{base}/tokenize", method="POST",
        data=json.dumps({"model": model, "prompt": text}).encode())
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode())
        n = d.get("count")
        return int(n) if isinstance(n, int) else (
            len(d["tokens"]) if isinstance(d.get("tokens"), list) else None)
    except (urllib.error.URLError, OSError, ValueError,
            json.JSONDecodeError, KeyError):
        return None


def pct(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    #: Nearest-rank, results 103 stage 1(a)'s convention, so these numbers sit
    #: beside 279's and 103's without a second definition of p95.
    k = max(1, min(len(s), int(-(-p * len(s) // 100))))
    return s[k - 1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, help="the arm's label, e.g. S or F")
    ap.add_argument("--granite-base", default="http://192.168.88.3:18806")
    ap.add_argument("--parakeet-base", default="http://192.168.88.3:18804")
    ap.add_argument("--phases", default="clips,rungs",
                    help="comma list of clips,rungs,idle")
    ap.add_argument("--index", default=str(REPO / "bench/103/gx10-2/B4-index.json"))
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--rung-repeats", type=int, default=5)
    ap.add_argument("--idle-repeats", type=int, default=3)
    ap.add_argument("--idle-clip", default="n01")
    ap.add_argument("--warmup", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--gap-ms", type=float, default=150.0)
    ap.add_argument("--out-prefix", required=True)
    a = ap.parse_args()

    key = secrets_read.yaml_api_key()
    if not key:
        print("no api key from the yaml parser; refusing to run", file=sys.stderr)
        return 2

    engines = {
        "granite": (f"{a.granite_base}/v1/audio/transcriptions", GRANITE_MODEL,
                    a.granite_base),
        "parakeet": (f"{a.parakeet_base}/v1/audio/transcriptions",
                     PARAKEET_MODEL, a.parakeet_base),
    }
    clips = json.loads(pathlib.Path(a.index).read_text())
    pcm = {c["id"]: pcm_of(c["file"]) for c in clips}
    phases = [p.strip() for p in a.phases.split(",") if p.strip()]
    prefix = pathlib.Path(a.out_prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    rc = 0

    # ---------------------------------------------------------- clips
    if "clips" in phases:
        records = []
        for name, (url, model, _base) in engines.items():
            for i in range(a.warmup):
                c = clips[i % len(clips)]
                ms, st, text, err = post_audio(url, model, pcm[c["id"]], key,
                                               a.timeout)
                records.append(dict(phase="warmup", arm=a.arm, engine=name,
                                    clip=c["id"], rep=i, latency_ms=round(ms, 2),
                                    status=st, text=text, error=err,
                                    duration_s=c["duration_s"]))
                print(f"  warmup {name:9s} {c['id']} {ms:8.1f} ms status={st}",
                      file=sys.stderr)
        order_flip = 0
        for rep in range(a.repeats):
            for c in clips:
                names = list(engines)
                if order_flip % 2:
                    names.reverse()
                order_flip += 1
                for name in names:
                    url, model, _base = engines[name]
                    t_send = time.time()
                    ms, st, text, err = post_audio(url, model, pcm[c["id"]],
                                                   key, a.timeout)
                    records.append(dict(
                        phase="measure", arm=a.arm, engine=name, clip=c["id"],
                        rep=rep, t_send_unix=round(t_send, 3),
                        t_send_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                 time.gmtime(t_send)),
                        latency_ms=round(ms, 2), status=st, text=text,
                        error=err, duration_s=c["duration_s"],
                        shape=c["shape"], reference=c["text"],
                        led=(name == names[0])))
                    time.sleep(a.gap_ms / 1000.0)
            print(f"  clips rep {rep + 1}/{a.repeats}", file=sys.stderr)
        _annotate_tokens(records, engines, key)
        out = prefix.with_name(prefix.name + "-clips.json")
        out.write_text(json.dumps(records, indent=1) + "\n")
        print(f"\nwrote {len(records)} records to {out}")
        _report_latency(records, a.arm)

    # ---------------------------------------------------------- rungs
    if "rungs" in phases:
        records = []
        for n_clips in RUNGS:
            joined = b"".join(pcm[c["id"]] for c in
                              [clips[i % len(clips)] for i in range(n_clips)])
            secs = len(joined) / 32000.0
            if secs > second_pass.MAX_BUFFER_S:
                print(f"  rung {n_clips} clips = {secs:.1f}s exceeds "
                      f"MAX_BUFFER_S {second_pass.MAX_BUFFER_S}; stopping",
                      file=sys.stderr)
                break
            for rep in range(a.rung_repeats):
                for name, (url, model, _base) in engines.items():
                    ms, st, text, err = post_audio(url, model, joined, key,
                                                   a.timeout)
                    records.append(dict(
                        phase="rung", arm=a.arm, engine=name,
                        n_clips=n_clips, rep=rep, audio_s=round(secs, 2),
                        latency_ms=round(ms, 2), status=st, text=text,
                        chars=len(text), error=err))
                    time.sleep(a.gap_ms / 1000.0)
            print(f"  rung {n_clips} clips ({secs:.1f} s) done",
                  file=sys.stderr)
        _annotate_tokens(records, engines, key)
        out = prefix.with_name(prefix.name + "-rungs.json")
        out.write_text(json.dumps(records, indent=1) + "\n")
        print(f"\nwrote {len(records)} rung records to {out}")
        _report_rungs(records, a.arm)

    # ---------------------------------------------------------- idle
    if "idle" in phases:
        records = []
        c = next(x for x in clips if x["id"] == a.idle_clip)
        url, model, _base = engines["granite"]
        for gap in IDLE_GAPS_S:
            for rep in range(a.idle_repeats):
                #: THE GAP IS BEFORE THE REQUEST, so the measured call is the
                #: one that has waited. A gap taken afterwards would time the
                #: warm call and sleep off the cooling it was meant to cause.
                time.sleep(gap)
                ms, st, text, err = post_audio(url, model, pcm[c["id"]], key,
                                               a.timeout)
                records.append(dict(phase="idle", arm=a.arm, engine="granite",
                                    clip=c["id"], gap_s=gap, rep=rep,
                                    latency_ms=round(ms, 2), status=st,
                                    text=text, error=err))
            print(f"  idle gap {gap:6.2f} s done", file=sys.stderr)
        out = prefix.with_name(prefix.name + "-idle.json")
        out.write_text(json.dumps(records, indent=1) + "\n")
        print(f"\nwrote {len(records)} idle records to {out}")
        print(f"\n{'gap_s':>8s} {'n':>3s} {'median_ms':>10s} "
              f"{'min':>8s} {'max':>8s}")
        for gap in IDLE_GAPS_S:
            v = [r["latency_ms"] for r in records
                 if r["gap_s"] == gap and r["status"] == 200]
            if v:
                print(f"{gap:8.2f} {len(v):3d} {statistics.median(v):10.1f} "
                      f"{min(v):8.1f} {max(v):8.1f}")
    return rc


def _annotate_tokens(records, engines, key):
    """`out_tokens` per record, from the engine that produced the text."""
    cache: dict[tuple[str, str], int | None] = {}
    for r in records:
        if r.get("status") != 200 or not r.get("text"):
            r["out_tokens"] = None
            continue
        _url, model, base = engines[r["engine"]]
        k = (r["engine"], r["text"])
        if k not in cache:
            cache[k] = tokenize(base, model, r["text"], key)
        r["out_tokens"] = cache[k]


def _ms_per_token(rows):
    pairs = [(r["latency_ms"], r["out_tokens"]) for r in rows
             if r.get("out_tokens")]
    if not pairs:
        return None
    return round(sum(m for m, _ in pairs) / sum(t for _, t in pairs), 2)


def _report_latency(records, arm):
    print(f"\narm {arm}: the ten clips")
    print(f"{'engine':10s} {'n':>4s} {'ok':>4s} {'p50':>8s} {'p95':>8s} "
          f"{'p99':>8s} {'max':>8s} {'>250':>6s} {'>1000':>6s} {'ms/tok':>8s}")
    for name in ("granite", "parakeet"):
        rows = [r for r in records
                if r["phase"] == "measure" and r["engine"] == name]
        ok = [r["latency_ms"] for r in rows if r["status"] == 200]
        if not ok:
            continue
        print(f"{name:10s} {len(rows):4d} {len(ok):4d} {pct(ok, 50):8.1f} "
              f"{pct(ok, 95):8.1f} {pct(ok, 99):8.1f} {max(ok):8.1f} "
              f"{sum(1 for v in ok if v > 250.0):6d} "
              f"{sum(1 for v in ok if v > 1000.0):6d} "
              f"{str(_ms_per_token([r for r in rows if r['status'] == 200])):>8s}")


def _report_rungs(records, arm):
    print(f"\narm {arm}: the length ladder")
    print(f"{'clips':>6s} {'audio_s':>8s} {'engine':10s} {'chars':>6s} "
          f"{'median':>9s} {'spread':>8s} {'ms/tok':>8s}")
    for n_clips in sorted({r["n_clips"] for r in records}):
        for name in ("granite", "parakeet"):
            rows = [r for r in records if r["n_clips"] == n_clips
                    and r["engine"] == name and r["status"] == 200]
            if not rows:
                continue
            v = [r["latency_ms"] for r in rows]
            print(f"{n_clips:6d} {rows[0]['audio_s']:8.1f} {name:10s} "
                  f"{rows[0]['chars']:6d} {statistics.median(v):9.1f} "
                  f"{max(v) - min(v):8.1f} {str(_ms_per_token(rows)):>8s}")


if __name__ == "__main__":
    sys.exit(main())
