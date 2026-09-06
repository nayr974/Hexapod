#!/usr/bin/env python3
"""bench/10/mic_feed.py -- the microphone stand-in for task 10 Parts C.3 and D.

The brief (`docs/tasks/10-turn-latency-and-hardening.md`, Part C.3): "ten
spoken turns if Ryan is at the robot; otherwise feed ten recorded LibriSpeech
utterances from task 04's manifest into the gateway with the task 04 harness as
the microphone, with the Pi's real TTS socket left in place, and take the
timings from the new ledger rows."

This is that harness. It is `bench/04/stream_feed.py`'s chunker and pacing
(80 ms PCM16 frames at wall-clock rate) pointed at the *gateway's* microphone
socket instead of an STT adapter, plus the two things task 04 never needed: it
waits for the whole turn to finish speaking, and it reads the turn back out of
the store.

    # what it will do, without touching the network
    uv run python bench/10/mic_feed.py --dry-run

    # the chunker's own timing, one file, no server
    uv run python bench/10/mic_feed.py --check-chunker \
        /home/ryan/corpora/librispeech/wav/1089-134686-0037.wav

    # the measurement (see bench/10/README.md, "Part C.3 / D measurement")
    uv run python bench/10/mic_feed.py --out bench/10/partC/c3 --label c3

WHY `?drive=1`, AND WHAT IT COSTS
---------------------------------
`brain/src/brain/gateway_voice/server.py` reads `?drive=` off the query and
`session.py` acts on it. As of Part C.2 the deployed brain runs
`BRAIN_VOICE_DRIVE_TURNS=0`, which means a microphone socket's `final` is
**not** submitted -- the Pi's own `/robot` client submits the turn it heard.
This harness's audio never reaches the Pi, so with `drive=0` nothing would ever
be submitted and there would be no turn to measure. `?drive=1` makes the
gateway submit this socket's `final` itself (`session.py:_emit_final` ->
`submit_turn`), which is the only way a harness-fed turn exists at all.

The Pi still speaks it. `driven.RunObserver` is registered **per session**, for
as long as any voice socket on that session is open, and it begins a new run on
any `user_message_ack` the hub broadcasts -- it never looks at who submitted
(`driven.py:RunObserver.on_frame`, and its docstring: "the socket is then
handed 'the current unspoken text' and every later delta ... 'the session's
current *or next* run'"). So the Pi, which is watching the same session over
`/robot`, sees the reply start, opens its per-reply TTS socket, sends the one
`{"type":"tts","driven":true}` request, and the gateway hands that socket the
reply. That is the deployed path, and it is what Part D's Pi journal lines come
from.

**The cost, recorded here because the numbers have to be read knowing it.** A
`drive=1` socket does not only submit: it *also* speaks. `session.py` registers
a hub client for it (`start()`), pumps the deltas (`_pump_brain`), cuts them
(`_on_delta` -> `ClauseCutter`) and synthesises them down this socket. So while
this harness is driving, **the reply is synthesised twice**: once for the
harness socket and once for the Pi's driven socket. Both hit the same
`tts-qwen3-vc` engine. The harness receives that PCM and counts it into
`socket_pcm_bytes` rather than dropping it, because there is no way to ask the
gateway not to send it. Two consequences:

* Every `eos -> first audio` number in this run carries the engine contention
  of a second, simultaneous synthesis of the same reply. It is a *pessimistic*
  bound on the deployed single-speaker path, not the deployed path itself.
* Part D's underrun counts on the Pi are measured under that same doubled TTS
  load.

`--drive-speak 0` is the fix for that, and it is what the C.3 and D runs use:
it adds contract 4.2's `?speak=0`, so the gateway submits this socket's `final`
and speaks none of the reply. The Pi's driven socket is then the only speaker,
the reply is synthesised **once**, and the mic row keeps its run id and its
whole submit chain (`speech_end`, `commit`, `final`, `submit`, `first_delta`)
with no `first_clause` / `first_audio` on it, because this socket sent no
audio. The default is `1`, which is the doubled behaviour described above.

`--close-at-final` is the older escape hatch and it is not the default: it closes the
socket the moment the `final` frame arrives, before the first delta, so the gateway's
drive-side speaker is torn down and the Pi is the only speaker. The price is
that the socket's own `turn_marks` row is then written by `aclose()` with
`reason='closed'` and **no run id** (the row's run id is filled in from
`user_message_ack`, which has not arrived yet), so the transcript half of the
chain has to be joined to the Pi's row on `anchor_ts` rather than on the run
id, and a new socket is opened for the next utterance. `bench/10/README.md`
has the trade in the measurement section.

WHAT ENDS A TURN
----------------
Nothing is sent to end it. `turn_end.py` path 1: the VAD sees speech stop,
waits `min_silence_s` (0.35 s in service), emits `speech_end`, and the
endpointer finalises if the turn had at least `min_turn_s` (0.45 s) of voice.
So the harness appends `--tail-silence` seconds of digital silence (1.0 s by
default, ~3x the hold) after each utterance and keeps streaming silence after
that, exactly as the Pi streams 20 ms of zeros when nobody is talking
(voice contract 2.1). A `commit` frame (contract 4.1, path 6) would also end
the turn immediately, but it would end it *without* the VAD `speech_end` event,
and that event is what anchors the ledger row to the true end of speech
(`marks.py`: `anchor='speech_end'` vs `anchor='commit'`, which is EOS **plus**
the hold). Committing by hand would therefore make every row in the run short
by 0.35 s against task 09's numbers. `--commit` is available and off.

WHAT THE HARNESS SEES ON THE WIRE
---------------------------------
Under `drive=1`, in order: `partial` frames (contract 5.1), one `final`, one
`turn_end`, then -- because the drive socket speaks -- `audio.start`, binary
PCM16 at 24 kHz in 20 ms frames, `audio.end`, once per clause. It never sees a
run id: no frame on `/v1/realtime` carries one. The run id comes from the
store, which is also how the harness knows the turn is over.

HOW IT KNOWS THE TURN IS DONE
-----------------------------
`ledger`, `source='gateway'`, `json.event='turn_marks'`, one row per turn per
socket (`brain/src/brain/gateway_voice/marks.py`). The harness notes `max(id)`
before it starts and polls for rows newer than that, read-only
(`file:...?mode=ro`), which is safe against the live brain:

* the **drive row** (`json.drive = 1`) is written by `_maybe_finish_turn` once
  the run has terminated *and* this socket's clause queue has drained. It
  carries the run id, and it is the harness's "the turn is over" signal.
* the **driven row** (`json.driven = 1`, same run id) is the Pi's per-reply
  socket, written when that socket closes. It carries `first_audio` and
  `last_audio` for the audio the Pi actually got, which is the number Part C.3
  reports and the row Part D joins to the Pi's journal.

Outputs, in `--out DIR`
-----------------------
  feed.jsonl      one record per utterance: the wav, the feed's start and end
                  walls, every partial with its wall time, the final and its
                  wall, the frames the socket received, the run id, and the two
                  ledger rows.
  run_ids.txt     the run ids, one per line, in feed order.
  inputs.tsv      copied from `--inputs` so the run is self-contained.
  store-snapshot.sqlite   a consistent read-only copy of the store.
  chain.json      `turn_chain.py --json` over that snapshot, filtered to those
                  run ids.
  chain.txt       the same rows as `turn_chain.py`'s table.
  measure.md      the C.3 table (EOS -> first TTS request, EOS -> first audio,
                  TTFT; p50/p95), written by `pi_summary.py` with no journal.
                  Re-run `pi_summary.py` with `--ssh` to add the Pi's side.
  summary.json    argv, versions, the settings, the pacing check.

The ten inputs are a seeded pick of task 04's manifest (2 to 6 s,
`--seed 20260906`) written to `bench/10/inputs.tsv` on the first run and
**read back** on every later run, so Part D's two arms feed the same ten WAVs
byte for byte. `--refresh-inputs` is the only thing that rewrites that file.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import csv
import json
import math
import os
import pathlib
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
import wave
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

SCHEMA_UTT = "bench10-mic-utterance/1"
SCHEMA_SUM = "bench10-mic-summary/1"

DEFAULT_ENV_FILE = "~/.config/hexapod/brain.env"
DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"
DEFAULT_MANIFEST = str(HERE.parent / "04" / "corpus" / "manifest.tsv")
DEFAULT_INPUTS = str(HERE / "inputs.tsv")
DEFAULT_URL = "ws://127.0.0.1:18800/v1/realtime"

#: Contract 2.1: PCM16LE, 16 kHz, mono, up the microphone socket.
MIC_RATE = 16000
#: `bench/04/stream_feed.py` feeds 80 ms chunks; the same cadence is kept so
#: the STT engine sees exactly the shape task 04 measured it with.
CHUNK_MS = 80


# ---------------------------------------------------------------- utilities


def now() -> float:
    return time.monotonic()


def iso(epoch_s: float | None = None) -> str:
    """UTC ISO 8601 with milliseconds -- the store's own timestamp format."""
    stamp = datetime.fromtimestamp(time.time() if epoch_s is None else epoch_s, timezone.utc)
    return stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(text: str | None) -> float | None:
    """The store's `anchor_ts` back to a POSIX timestamp."""
    if not text:
        return None
    value = text.strip().replace("Z", "+00:00")
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.timestamp()


def pct(values, q: float):
    """Linear-interpolated percentile -- `bench/04/stream_feed.py`'s `pct()`.

    Note that `turn_chain.py` reports **nearest rank**, which is what
    `bench/09` used. Both are printed where they differ, and `measure.md` is
    the one that carries the comparison against task 09.
    """
    ordered = sorted(v for v in values if v is not None)
    if not ordered:
        return None
    if len(ordered) == 1:
        return round(float(ordered[0]), 6)
    k = (len(ordered) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return round(float(ordered[int(k)]), 6)
    return round(ordered[lo] * (hi - k) + ordered[hi] * (k - lo), 6)


def load_env_file(path: pathlib.Path) -> dict[str, str]:
    """`KEY=value`, `#` comments, no interpolation.

    The same shape `brain.app.load_env_file` and systemd's `EnvironmentFile=`
    read, restated here rather than imported so this script stays stdlib and
    runs against a store from a box that has no brain installed.
    """
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def read_token(env_file: pathlib.Path) -> str | None:
    """`BRAIN_VOICE_TOKEN`, else `BRAIN_TOKEN`, else the process environment.

    The order is `VoiceConfig.from_env`'s. The value is never printed, never
    put in the URL (the header carrier is used precisely because the query
    carrier is what uvicorn writes into the log -- `server.py`, contract 1) and
    never written to any output file.
    """
    env = load_env_file(env_file)
    for key in ("BRAIN_VOICE_TOKEN", "BRAIN_TOKEN"):
        value = env.get(key) or os.environ.get(key)
        if value:
            return value
    return None


# ------------------------------------------------------------ the ten inputs


def read_manifest(path: pathlib.Path) -> list[dict]:
    """Task 04 Part A's manifest TSV, by header name."""
    rows: list[dict] = []
    with open(path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if not reader.fieldnames or "id" not in reader.fieldnames:
            raise SystemExit(f"{path}: not a task 04 manifest (no 'id' column)")
        for row in reader:
            try:
                duration = float(row.get("duration_s") or 0.0)
            except ValueError:
                duration = 0.0
            rows.append(
                {
                    "id": (row.get("id") or "").strip(),
                    "path": os.path.expanduser((row.get("path") or "").strip()),
                    "duration_s": duration,
                    "reference": (row.get("reference") or "").strip(),
                    "sha256": (row.get("sha256") or "").strip(),
                }
            )
    return rows


def pick_inputs(manifest: list[dict], *, seed: int, count: int, lo: float, hi: float) -> list[dict]:
    """The seeded pick, and it must be reproducible from the arguments alone.

    Sorted by id before sampling so the manifest's own row order cannot change
    the answer, then `random.Random(seed).sample`, and the sample order is the
    feed order.
    """
    import random

    pool = sorted(
        (row for row in manifest if lo <= row["duration_s"] <= hi),
        key=lambda row: row["id"],
    )
    if len(pool) < count:
        raise SystemExit(
            f"only {len(pool)} manifest rows are {lo}-{hi}s; asked for {count}"
        )
    return random.Random(seed).sample(pool, count)


INPUT_COLUMNS = ("order", "id", "path", "duration_s", "reference", "sha256")


def write_inputs(path: pathlib.Path, rows: list[dict], *, seed: int, lo: float, hi: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(
            f"# task 10 Parts C.3 and D: the ten inputs, seed={seed}, "
            f"{lo}-{hi}s, from bench/04/corpus/manifest.tsv.\n"
            "# Written once and read back thereafter so both decode modes see "
            "the same ten WAVs.\n"
        )
        writer = csv.DictWriter(handle, fieldnames=list(INPUT_COLUMNS), delimiter="\t")
        writer.writeheader()
        for index, row in enumerate(rows, start=1):
            writer.writerow({"order": index, **{k: row[k] for k in INPUT_COLUMNS[1:]}})


def read_inputs(path: pathlib.Path) -> list[dict]:
    rows: list[dict] = []
    with open(path, "r", encoding="utf-8", newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    reader = csv.DictReader(lines, delimiter="\t")
    for row in reader:
        rows.append(
            {
                "id": (row.get("id") or "").strip(),
                "path": os.path.expanduser((row.get("path") or "").strip()),
                "duration_s": float(row.get("duration_s") or 0.0),
                "reference": (row.get("reference") or "").strip(),
                "sha256": (row.get("sha256") or "").strip(),
            }
        )
    return rows


def resolve_inputs(args: argparse.Namespace) -> tuple[list[dict], str]:
    """Read `inputs.tsv` if it exists, else derive it from the seed and write it."""
    path = pathlib.Path(args.inputs).expanduser()
    if path.exists() and not args.refresh_inputs:
        rows = read_inputs(path)
        if len(rows) != args.count:
            raise SystemExit(
                f"{path} has {len(rows)} rows, --count is {args.count}; "
                "pass --refresh-inputs to rewrite it"
            )
        return rows, f"read from {path}"
    manifest = read_manifest(pathlib.Path(args.manifest).expanduser())
    rows = pick_inputs(
        manifest, seed=args.seed, count=args.count, lo=args.min_s, hi=args.max_s
    )
    if not args.dry_run:
        write_inputs(path, rows, seed=args.seed, lo=args.min_s, hi=args.max_s)
        return rows, f"picked with seed {args.seed} and written to {path}"
    return rows, f"picked with seed {args.seed} (dry run: {path} not written)"


# ------------------------------------------------------------------- the wav


def read_wav_pcm16(path: str) -> tuple[bytes, int, float]:
    """(pcm, sample_rate, seconds). Mono PCM16 only -- task 04's corpus is."""
    with wave.open(path, "rb") as handle:
        channels, width, rate, frames = (
            handle.getnchannels(),
            handle.getsampwidth(),
            handle.getframerate(),
            handle.getnframes(),
        )
        if width != 2:
            raise ValueError(f"{path}: sample width {width} bytes, expected 2 (PCM16)")
        if channels != 1:
            raise ValueError(f"{path}: {channels} channels, expected mono")
        if rate != MIC_RATE:
            raise ValueError(f"{path}: {rate} Hz, contract 2.1 wants {MIC_RATE}")
        pcm = handle.readframes(frames)
    return pcm, rate, frames / float(rate)


def chunks_of(pcm: bytes, sample_rate: int, chunk_ms: int):
    """Yield (chunk, audio_time_end_s). `bench/04/stream_feed.py:chunks_of`."""
    per = max(1, int(round(sample_rate * chunk_ms / 1000.0))) * 2
    off, total = 0, len(pcm)
    while off < total:
        end = min(off + per, total)
        chunk = pcm[off:end]
        off = end
        yield chunk, off / 2.0 / float(sample_rate)


def silence(seconds: float, sample_rate: int = MIC_RATE) -> bytes:
    return b"\x00\x00" * int(round(sample_rate * max(0.0, seconds)))


# ----------------------------------------------------------------- the store


def store_uri(path: pathlib.Path) -> str:
    return f"file:{path}?mode=ro"


def store_max_id(path: pathlib.Path) -> int:
    conn = sqlite3.connect(store_uri(path), uri=True)
    try:
        row = conn.execute("select coalesce(max(id), 0) from ledger").fetchone()
    finally:
        conn.close()
    return int(row[0] if row else 0)


MARKS_SQL = """
select id, ts, json
  from ledger
 where source = 'gateway'
   and json_extract(json,'$.event') = 'turn_marks'
   and id > ?
 order by id asc
"""


def new_marks(path: pathlib.Path, after_id: int) -> list[dict]:
    """Every `turn_marks` row newer than `after_id`, decoded.

    Read-only (`mode=ro`), which is what makes it safe to poll while the brain
    owns the file for writing -- the same argument `turn_chain.py` makes.
    """
    conn = sqlite3.connect(store_uri(path), uri=True)
    try:
        rows = conn.execute(MARKS_SQL, (after_id,)).fetchall()
    finally:
        conn.close()
    out: list[dict] = []
    for row_id, ts, payload in rows:
        try:
            body = json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if not isinstance(body, dict):
            continue
        body["_id"] = int(row_id)
        body["_ts"] = ts
        out.append(body)
    return out


def snapshot_store(src: pathlib.Path, dst: pathlib.Path) -> None:
    """A consistent copy, WAL included, without asking the brain for anything.

    `shutil.copy` of a WAL database copies the main file and loses whatever is
    still in `-wal`; the backup API replays it, and a `mode=ro` source needs no
    write access.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    source = sqlite3.connect(store_uri(src), uri=True)
    target = sqlite3.connect(str(dst))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def last_audio_wall(row: dict) -> float | None:
    """The row's `last_audio` mark as a POSIX timestamp, or None."""
    anchor = parse_iso(row.get("anchor_ts"))
    mark = (row.get("marks_ms") or {}).get("last_audio")
    if anchor is None or mark is None:
        return None
    return anchor + float(mark) / 1000.0


# ------------------------------------------------------------- the feed loop


class Feeder:
    """One microphone socket, one 80 ms cadence, ten utterances on it.

    The pump is the only thing that writes to the socket, and it never stops:
    when no utterance is queued it sends silence, which is what the Pi does
    (contract 2.1, "20 ms of zeros as a keepalive"). That keeps the VAD's audio
    clock continuous across the gap between utterances, so utterance N+1's
    `speech_start` is a real onset and not the first frame after a hole.
    """

    def __init__(self, ws, args: argparse.Namespace) -> None:
        self.ws = ws
        self.args = args
        self.chunk_bytes = max(1, int(round(MIC_RATE * args.chunk_ms / 1000.0))) * 2
        self._pending: list[tuple[bytes, dict | None]] = []
        self._sent_audio_s = 0.0
        self._t0 = now()
        self._late: list[float] = []
        self.frames: list[dict] = []  #: every inbound frame, with its wall time
        self.pcm_in_bytes = 0
        self.audio_events: list[dict] = []
        self.closed = False
        self._final = asyncio.Event()
        self._final_text: str | None = None

    # -- outbound ---------------------------------------------------------

    def enqueue(self, pcm: bytes, mark_first: dict | None = None) -> None:
        """Queue audio at the 80 ms grain; `mark_first` stamps its first chunk."""
        first = True
        for chunk, _ in chunks_of(pcm, MIC_RATE, self.args.chunk_ms):
            self._pending.append((chunk, mark_first if first else None))
            first = False

    def queued_seconds(self) -> float:
        return sum(len(c) for c, _ in self._pending) / 2.0 / MIC_RATE

    async def pump(self) -> None:
        """The chunk whose last sample is at audio time t leaves at t0 + t."""
        while not self.closed:
            if self._pending:
                chunk, mark = self._pending.pop(0)
            else:
                chunk, mark = silence(self.args.chunk_ms / 1000.0), None
            target = self._t0 + self._sent_audio_s
            slack = target - now()
            if slack > 0:
                await asyncio.sleep(slack)
            else:
                self._late.append(-slack)
            if self.closed:
                return
            try:
                await self.ws.send(chunk)
            except Exception:  # noqa: BLE001 - a dead socket ends the run
                self.closed = True
                return
            stamp = now()
            self._sent_audio_s += len(chunk) / 2.0 / MIC_RATE
            if mark is not None:
                mark["wall"] = time.time()
                mark["mono"] = stamp
            self._last_sent = stamp

    @property
    def last_sent(self) -> float:
        return getattr(self, "_last_sent", self._t0)

    @property
    def max_late_s(self) -> float:
        return max(self._late) if self._late else 0.0

    # -- inbound ----------------------------------------------------------

    async def reader(self) -> None:
        try:
            async for message in self.ws:
                stamp_mono, stamp_wall = now(), time.time()
                if isinstance(message, (bytes, bytearray)):
                    self.pcm_in_bytes += len(message)
                    self.audio_events.append(
                        {"type": "pcm", "bytes": len(message), "wall": stamp_wall}
                    )
                    continue
                try:
                    frame = json.loads(message)
                except ValueError:
                    continue
                if not isinstance(frame, dict):
                    continue
                kind = frame.get("type")
                record = {"type": kind, "wall": stamp_wall, "mono": stamp_mono}
                if kind == "partial":
                    record["text"] = frame.get("text") or ""
                elif kind == "final":
                    record["text"] = frame.get("text") or ""
                    self._final_text = record["text"]
                    self._final.set()
                elif kind == "error":
                    record["error"] = frame.get("error")
                    record["message"] = frame.get("message")
                elif kind == "audio.start":
                    record["sample_rate"] = frame.get("sample_rate")
                self.frames.append(record)
        except Exception:  # noqa: BLE001 - close is the normal end
            pass
        finally:
            self.closed = True

    def arm(self) -> None:
        """Re-arm the `final` latch **before** the utterance is queued.

        The turn can end while the trailing silence is still being fed -- the
        VAD's hold is 0.35 s and the tail is 1.0 s -- so the frame can arrive
        before anything waits for it. Clearing the latch at wait time would
        drop exactly those turns, which is every turn.
        """
        self._final.clear()
        self._final_text = None

    async def wait_final(self, timeout: float) -> str | None:
        try:
            await asyncio.wait_for(self._final.wait(), timeout)
        except asyncio.TimeoutError:
            return None
        return self._final_text

    def frames_since(self, mono: float) -> list[dict]:
        return [f for f in self.frames if f["mono"] >= mono]

    def audio_since(self, wall: float) -> list[dict]:
        return [e for e in self.audio_events if e["wall"] >= wall]


async def wait_for_turn(
    args: argparse.Namespace,
    store: pathlib.Path,
    after_id: int,
    started_wall: float,
) -> tuple[dict | None, dict | None, int, list[dict]]:
    """Poll the ledger for this turn's two rows. Returns (drive, driven, id, all).

    Bounded by `--turn-timeout`. One of the two rows means "the turn is over"
    and the other is then waited for a further `--driven-grace` seconds:

    * normally that is the **drive** row, written by `_maybe_finish_turn` once
      the run terminated and the driving socket's clause queue drained;
    * under `--close-at-final` the drive row lands immediately (the socket was
      closed on purpose, `reason='closed'`, no run id), so the **driven** row
      -- the Pi's -- is what says the reply finished.
    """
    deadline = now() + args.turn_timeout
    seen: list[dict] = []
    drive_row: dict | None = None
    driven_row: dict | None = None
    last_id = after_id
    grace_until: float | None = None
    while now() < deadline:
        for row in new_marks(store, last_id):
            last_id = max(last_id, int(row["_id"]))
            anchor = parse_iso(row.get("anchor_ts"))
            if anchor is not None and anchor < started_wall - 1.0:
                continue  # a row from a turn that started before this one
            seen.append(row)
            if row.get("driven"):
                driven_row = row
            elif drive_row is None or (row.get("run_id") and not drive_row.get("run_id")):
                drive_row = row
        if drive_row is not None and driven_row is not None:
            break
        primary = driven_row if args.close_at_final else drive_row
        if primary is not None and grace_until is None:
            grace_until = now() + args.driven_grace
        if grace_until is not None and now() >= grace_until:
            break
        await asyncio.sleep(args.poll_s)
    return drive_row, driven_row, last_id, seen


class Mic:
    """The socket, its two tasks, and the ability to hang up and redial.

    One socket for the whole run is the default and the deployed shape (the
    Pi's microphone socket is long-lived). `--close-at-final` needs a second
    shape -- hang up as soon as the turn's transcript is out, so the gateway's
    drive-side speaker is torn down before it speaks -- and that means a fresh
    socket per utterance.
    """

    def __init__(self, args: argparse.Namespace, url: str, headers: dict) -> None:
        self.args = args
        self.url = url
        self.headers = headers
        self.ws = None
        self.feeder: Feeder | None = None
        self._tasks: list[asyncio.Task] = []
        self.max_late_s = 0.0

    async def open(self) -> Feeder:
        from websockets.asyncio.client import connect

        self.ws = await connect(self.url, additional_headers=self.headers, max_size=2**22)
        self.feeder = Feeder(self.ws, self.args)
        self._tasks = [
            asyncio.create_task(self.feeder.reader(), name="mic:reader"),
            asyncio.create_task(self.feeder.pump(), name="mic:pump"),
        ]
        # A moment of silence before the first word: the STT session is opened
        # by the first binary frame (Part A.2) and the VAD wants a non-speech
        # floor before an onset means anything.
        await asyncio.sleep(self.args.lead_silence)
        return self.feeder

    async def close(self) -> None:
        if self.feeder is not None:
            self.max_late_s = max(self.max_late_s, self.feeder.max_late_s)
            self.feeder.closed = True
        for task in self._tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks = []
        if self.ws is not None:
            with contextlib.suppress(Exception):
                await self.ws.close()
        self.ws = None
        self.feeder = None

    async def ensure(self) -> Feeder:
        if self.feeder is None or self.feeder.closed:
            await self.close()
            return await self.open()
        return self.feeder


def socket_url(args: argparse.Namespace) -> str:
    """The socket's URL, with task 10's `?speak=0` when it was asked for.

    `--drive-speak 0` splits the two halves of `drive=1`: the gateway still
    submits this socket's `final`, and it speaks none of the reply, so the
    Pi's driven socket is the only speaker and the reply is synthesised once.
    """
    url = f"{args.url}?session={args.session}&drive={'1' if args.drive else '0'}"
    if args.drive and not args.drive_speak:
        url += "&speak=0"
    return url


async def feed_all(args: argparse.Namespace, inputs: list[dict], out: pathlib.Path) -> dict:
    token = read_token(pathlib.Path(args.env_file).expanduser())
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = socket_url(args)
    store = pathlib.Path(args.store).expanduser()
    if not store.exists():
        raise SystemExit(f"no store at {store}")

    records: list[dict] = []
    jsonl = open(out / "feed.jsonl", "w", encoding="utf-8")
    last_id = store_max_id(store)
    print(f"store: {store} (ledger max id {last_id})")
    print(f"connect: {url}  auth: {'Bearer header' if token else 'none'}")

    mic = Mic(args, url, headers)
    try:
        for index, utt in enumerate(inputs, start=1):
            feeder = await mic.ensure()
            record = await feed_one(
                args, feeder, utt, index, len(inputs), store, last_id, mic
            )
            last_id = record.pop("_last_id", last_id)
            records.append(record)
            jsonl.write(json.dumps(record) + "\n")
            jsonl.flush()
            if index < len(inputs):
                await gap(args, record)
    finally:
        await mic.close()
        jsonl.close()
    return {"records": records, "max_late_s": mic.max_late_s, "last_id": last_id}


async def feed_one(
    args: argparse.Namespace,
    feeder: Feeder,
    utt: dict,
    index: int,
    total: int,
    store: pathlib.Path,
    after_id: int,
    mic: "Mic | None" = None,
) -> dict:
    pcm, rate, audio_s = read_wav_pcm16(utt["path"])
    start_mark: dict = {}
    end_mark: dict = {}
    record: dict = {
        "schema": SCHEMA_UTT,
        "order": index,
        "id": utt["id"],
        "path": utt["path"],
        "duration_s": round(audio_s, 6),
        "reference": utt.get("reference", ""),
        "chunk_ms": args.chunk_ms,
        "tail_silence_s": args.tail_silence,
        "started_iso": iso(),
    }
    print(f"[{index}/{total}] {utt['id']}  {audio_s:.2f}s  ...", flush=True)
    before_wall = time.time()
    feeder.arm()
    feeder.enqueue(pcm, mark_first=start_mark)
    # The tail's first chunk is the first sample after end of speech, so its
    # send time is end of speech on the harness's clock.
    feeder.enqueue(silence(args.tail_silence), mark_first=end_mark)
    # Wait for the queue to drain: the pump is the clock.
    while feeder._pending and not feeder.closed:
        await asyncio.sleep(0.02)
    record["feed_start_wall"] = start_mark.get("wall")
    record["eos_wall"] = end_mark.get("wall")
    record["feed_end_wall"] = time.time()
    record["feed_overrun_s"] = (
        round((end_mark.get("mono", 0.0) - start_mark.get("mono", 0.0)) - audio_s, 4)
        if start_mark.get("mono") and end_mark.get("mono")
        else None
    )
    if args.commit:
        with contextlib.suppress(Exception):
            await feeder.ws.send(json.dumps({"type": "commit"}))
        record["client_commit"] = True

    final_text = await feeder.wait_final(args.final_timeout)
    record["final_text"] = final_text
    frames = feeder.frames_since(start_mark.get("mono", 0.0))
    record["partials"] = [
        {"text": f.get("text", ""), "wall": f["wall"]} for f in frames if f["type"] == "partial"
    ]
    finals = [f for f in frames if f["type"] == "final"]
    record["final_wall"] = finals[0]["wall"] if finals else None
    record["eos_to_final_s"] = (
        round(record["final_wall"] - record["eos_wall"], 4)
        if record["final_wall"] and record["eos_wall"]
        else None
    )
    if final_text is None:
        record["error"] = "no final frame within --final-timeout"
        print("    no final; the turn never ended", file=sys.stderr)

    # The escape hatch of the module docstring: hang up before the first delta
    # so this socket never becomes a second speaker. The row it leaves behind
    # is written by `aclose()` with `reason='closed'` and no run id.
    if args.close_at_final and mic is not None:
        record["closed_at_final"] = True
        await mic.close()

    drive_row, driven_row, last_id, seen = await wait_for_turn(
        args, store, after_id, before_wall
    )
    record["_last_id"] = last_id
    record["drive_row"] = drive_row
    record["driven_row"] = driven_row
    record["other_rows"] = [
        row for row in seen if row is not drive_row and row is not driven_row
    ]
    record["run_id"] = (drive_row or {}).get("run_id") or (driven_row or {}).get("run_id")
    # What this socket itself was sent, which under drive=1 is the gateway's
    # own duplicate synthesis of the same reply (see the module docstring).
    socket_frames = feeder.frames_since(start_mark.get("mono", 0.0))
    record["socket_frames"] = [
        {k: v for k, v in f.items() if k != "mono"} for f in socket_frames
    ]
    audio = feeder.audio_since(before_wall)
    record["socket_pcm_bytes"] = sum(e["bytes"] for e in audio)
    record["socket_first_pcm_wall"] = audio[0]["wall"] if audio else None
    record["socket_last_pcm_wall"] = audio[-1]["wall"] if audio else None
    record["ended_iso"] = iso()
    say = record["run_id"] or "-"
    print(
        f"    final={final_text!r} run={say} "
        f"drive_row={'y' if drive_row else 'n'} driven_row={'y' if driven_row else 'n'}",
        flush=True,
    )
    return record


async def gap(args: argparse.Namespace, record: dict) -> None:
    """The pause before the next utterance. The pump keeps sending silence."""
    if args.gap_mode == "after-audio":
        row = record.get("driven_row") or record.get("drive_row")
        target = last_audio_wall(row) if row else None
        if target is not None:
            wait = max(0.0, target + args.gap_after - time.time())
            await asyncio.sleep(min(wait, args.gap))
            return
    await asyncio.sleep(args.gap)


# --------------------------------------------------------------- the writeups


def run_turn_chain(snapshot: pathlib.Path, runs_file: pathlib.Path, out: pathlib.Path) -> dict:
    """`turn_chain.py` over the snapshot, filtered to this run's run ids."""
    script = HERE / "turn_chain.py"
    base = [sys.executable, str(script), str(snapshot), "--runs", str(runs_file)]
    results: dict = {}
    for name, extra in (("chain.json", ["--json"]), ("chain.txt", [])):
        proc = subprocess.run(base + extra, capture_output=True, text=True)
        (out / name).write_text(
            ("$ " + " ".join(base + extra) + "\n" + proc.stdout + proc.stderr)
            if name.endswith(".txt")
            else proc.stdout,
            encoding="utf-8",
        )
        results[name] = proc.returncode
        if name == "chain.json" and proc.returncode == 0:
            with contextlib.suppress(ValueError):
                results["rows"] = json.loads(proc.stdout or "[]")
    return results


def finish(args: argparse.Namespace, out: pathlib.Path, result: dict, inputs: list[dict]) -> None:
    store = pathlib.Path(args.store).expanduser()
    snapshot = out / "store-snapshot.sqlite"
    snapshot_store(store, snapshot)
    run_ids = [r["run_id"] for r in result["records"] if r.get("run_id")]
    runs_file = out / "run_ids.txt"
    runs_file.write_text("\n".join(run_ids) + ("\n" if run_ids else ""), encoding="utf-8")
    chain = run_turn_chain(snapshot, runs_file, out) if run_ids else {}
    summary = {
        "schema": SCHEMA_SUM,
        "label": args.label,
        "started_iso": result.get("started_iso"),
        "ended_iso": iso(),
        "argv": sys.argv,
        "host": platform.node(),
        "python": sys.version.split()[0],
        "url": socket_url(args),
        "session": args.session,
        "drive": bool(args.drive),
        "drive_speak": bool(args.drive_speak),
        "chunk_ms": args.chunk_ms,
        "tail_silence_s": args.tail_silence,
        "lead_silence_s": args.lead_silence,
        "gap_mode": args.gap_mode,
        "gap_s": args.gap,
        "inputs": [{"id": r["id"], "duration_s": r["duration_s"]} for r in inputs],
        "utterances": len(result["records"]),
        "run_ids": run_ids,
        "max_pacing_late_s": round(result.get("max_late_s", 0.0), 4),
        "store": str(store),
        "snapshot": str(snapshot),
        "chain_rows": len(chain.get("rows") or []),
        "note": (
            "drive=1 makes the gateway speak this socket too; the reply is "
            "synthesised twice while the Pi is attached as a driven speaker. "
            "See mic_feed.py's docstring."
        )
        if args.drive
        else None,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(pathlib.Path(args.inputs).expanduser(), out / "inputs.tsv")
    try:
        import pi_summary
    except Exception as exc:  # noqa: BLE001
        print(f"pi_summary not importable ({exc}); measure.md not written", file=sys.stderr)
        return
    rows = chain.get("rows") or []
    pi_summary.write_measure(
        out / "measure.md",
        chain_rows=rows,
        pi_rows=[],
        label=args.label,
        source=f"{snapshot} (no Pi journal; re-run pi_summary.py --ssh)",
    )
    print(f"\nwrote {out}/measure.md")


# ------------------------------------------------------------------ dry runs


def dry_run(args: argparse.Namespace, inputs: list[dict], origin: str) -> int:
    token = read_token(pathlib.Path(args.env_file).expanduser())
    url = socket_url(args)
    store = pathlib.Path(args.store).expanduser()
    total = sum(row["duration_s"] for row in inputs)
    print("THE TEN INPUTS")
    print(f"  source: {args.manifest}")
    print(f"  pick:   {origin}")
    print(f"  filter: {args.min_s}-{args.max_s}s, seed {args.seed}, count {args.count}")
    print()
    print(f"  {'#':>2}  {'id':<20}{'sec':>7}  {'wav':<5} reference")
    for index, row in enumerate(inputs, start=1):
        ok = "ok" if os.path.exists(row["path"]) else "MISS"
        print(
            f"  {index:>2}  {row['id']:<20}{row['duration_s']:>7.3f}  {ok:<5} "
            f"{row['reference'][:52]}"
        )
    print(f"\n  {len(inputs)} utterances, {total:.2f} s of speech, "
          f"{len(inputs) * args.tail_silence:.1f} s of trailing silence")
    missing = [row["id"] for row in inputs if not os.path.exists(row["path"])]
    print()
    print("THE CONNECTION PLAN")
    print(f"  url:            {url}")
    print(f"  auth:           Authorization: Bearer  ({'token found in ' + args.env_file if token else 'NO TOKEN FOUND - the socket will be refused if one is set'})")
    print(f"  up-path:        PCM16 mono {MIC_RATE} Hz, {args.chunk_ms} ms chunks, real time")
    print("  sockets:        "
          + (f"one, all {len(inputs)} utterances, silence between them"
             if not args.close_at_final
             else f"one per utterance ({len(inputs)}), closed at `final`"))
    print(f"  turn end:       {args.tail_silence:.2f} s of silence "
          f"(VAD hold is 0.35 s in service){'; plus an explicit commit frame' if args.commit else ''}")
    print(f"  gap:            {args.gap_mode} "
          + (f"{args.gap:.1f} s" if args.gap_mode == "fixed"
             else f"last_audio + {args.gap_after:.1f} s, capped at {args.gap:.1f} s"))
    print("  turn done when: a gateway turn_marks row with a run id lands in")
    print(f"                  {store} (poll {args.poll_s:.2f} s, bound {args.turn_timeout:.0f} s)")
    print(f"  store:          {'present' if store.exists() else 'MISSING'}")
    print()
    print("WHAT THE GATEWAY WILL DO WITH drive=1" if args.drive else "WITH drive=0 NOTHING IS SUBMITTED")
    if args.drive:
        print("  - session.py:_emit_final -> submit_turn: this socket's final becomes the turn")
        print("  - driven.py:RunObserver begins on any user_message_ack for the session, so")
        print("    the Pi's driven TTS socket speaks the reply whoever submitted it")
        if not args.drive_speak:
            print("  - --drive-speak 0 (?speak=0): this socket submits the turn and speaks")
            print("    none of it, so the Pi's driven socket is the only speaker and the")
            print("    reply is synthesised ONCE. The mic row keeps its run id and its")
            print("    submit chain, and carries no first_clause/first_audio.")
        elif args.close_at_final:
            print("  - --close-at-final: this socket is gone before the first delta, so the")
            print("    gateway speaks the reply ONCE, to the Pi. The mic row has no run id.")
        else:
            print("  - the same socket ALSO speaks the reply (it registers a hub client and")
            print("    cuts the deltas), so the harness receives audio.start/PCM/audio.end")
            print("    frames: the reply is synthesised TWICE per turn. See --close-at-final.")
    else:
        print("  - the deployed brain runs BRAIN_VOICE_DRIVE_TURNS=0, so the final is not")
        print("    submitted by the gateway and the Pi never hears this audio: no turn happens")
    print()
    print("OUTPUTS")
    for name in (
        "feed.jsonl", "run_ids.txt", "inputs.tsv", "store-snapshot.sqlite",
        "chain.json", "chain.txt", "measure.md", "summary.json",
    ):
        print(f"  {pathlib.Path(args.out) / name}")
    if missing:
        print(f"\nWAVs missing: {', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


def check_chunker(args: argparse.Namespace, path: str) -> int:
    """The pacing loop against a null sink: no socket, no server, no engine."""
    pcm, rate, audio_s = read_wav_pcm16(path)
    chunk_bytes = max(1, int(round(rate * args.chunk_ms / 1000.0))) * 2
    pieces = list(chunks_of(pcm, rate, args.chunk_ms))
    expected = math.ceil(len(pcm) / chunk_bytes)
    assert len(pieces) == expected, (len(pieces), expected)
    assert b"".join(c for c, _ in pieces) == pcm, "chunker lost or duplicated bytes"
    assert abs(pieces[-1][1] - audio_s) < 1e-9, (pieces[-1][1], audio_s)

    tail = silence(args.tail_silence, rate)
    stream = pieces + list(chunks_of(tail, rate, args.chunk_ms))
    t0 = now()
    sent_s = 0.0
    late: list[float] = []
    sends: list[float] = []
    eos_at = None
    for offset, (chunk, _) in enumerate(stream):
        target = t0 + sent_s
        slack = target - now()
        if slack > 0:
            time.sleep(slack)
        else:
            late.append(-slack)
        stamp = now()
        sends.append(stamp - t0)
        sent_s += len(chunk) / 2.0 / rate
        if offset == len(pieces) - 1:
            eos_at = stamp - t0
    wall = now() - t0
    print(f"wav:              {path}")
    print(f"  audio           {audio_s:.3f} s, {len(pcm)} bytes, {rate} Hz")
    print(f"  chunks          {len(pieces)} of {args.chunk_ms} ms "
          f"({chunk_bytes} bytes; last {len(pieces[-1][0])})")
    print("  round trip      bytes rejoin to the original: yes")
    print(f"  tail silence    {args.tail_silence:.2f} s "
          f"({len(stream) - len(pieces)} chunks)")
    print(f"  wall            {wall:.3f} s for {audio_s + args.tail_silence:.3f} s of audio")
    print(f"  feed overrun    {wall - (audio_s + args.tail_silence):+.4f} s")
    print(f"  end of speech   sent at {eos_at:.3f} s (audio time {audio_s:.3f} s, "
          f"error {eos_at - audio_s:+.4f} s)")
    print(f"  chunk lateness  n={len(late)} max {max(late) if late else 0.0:.4f} s "
          f"mean {(sum(late) / len(late)) if late else 0.0:.4f} s")
    print(f"  p95 lateness    {pct(late, 0.95) if late else 0.0} s")
    budget = 0.020
    ok = abs(eos_at - audio_s) <= budget and (max(late) if late else 0.0) <= budget
    print(f"\n{'PASS' if ok else 'FAIL'}: end of speech and every chunk within "
          f"{budget * 1000:.0f} ms of its audio time")
    return 0 if ok else 1


# ------------------------------------------------------------------- the CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--session", default="reachy")
    drive = parser.add_mutually_exclusive_group()
    drive.add_argument("--drive", dest="drive", action="store_true", default=True,
                       help="?drive=1 (default): the gateway submits this socket's final")
    drive.add_argument("--no-drive", dest="drive", action="store_false",
                       help="?drive=0: nothing submits the turn (see the docstring)")
    parser.add_argument("--drive-speak", type=int, choices=(0, 1), default=1,
                        help="0 adds ?speak=0: the drive socket submits the turn and "
                             "leaves the speech to the Pi, so the reply is synthesised "
                             "once (default 1, which speaks it twice)")
    parser.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--inputs", default=DEFAULT_INPUTS,
                        help="the ten inputs; read if it exists, else written")
    parser.add_argument("--refresh-inputs", action="store_true",
                        help="rewrite inputs.tsv from the seed even if it exists")
    parser.add_argument("--seed", type=int, default=20260906)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--min-s", type=float, default=2.0)
    parser.add_argument("--max-s", type=float, default=6.0)
    parser.add_argument("--out", default="bench/10/partC/c3")
    parser.add_argument("--label", default="c3")
    parser.add_argument("--chunk-ms", type=int, default=CHUNK_MS)
    parser.add_argument("--lead-silence", type=float, default=1.0,
                        help="silence before the first utterance")
    parser.add_argument("--tail-silence", type=float, default=1.0,
                        help="silence after each utterance; the VAD hold is 0.35 s")
    parser.add_argument("--commit", action="store_true",
                        help="also send a `commit` frame (costs the speech_end anchor)")
    parser.add_argument("--close-at-final", action="store_true",
                        help="hang up as soon as the final arrives, so the gateway's "
                             "drive-side speaker never runs and the Pi is the only "
                             "speaker; the mic row then carries no run id")
    parser.add_argument("--gap", type=float, default=8.0)
    parser.add_argument("--gap-mode", choices=("fixed", "after-audio"), default="fixed")
    parser.add_argument("--gap-after", type=float, default=2.0)
    parser.add_argument("--final-timeout", type=float, default=20.0)
    parser.add_argument("--turn-timeout", type=float, default=180.0)
    parser.add_argument("--driven-grace", type=float, default=10.0,
                        help="how long to keep waiting for the Pi's row after the drive row")
    parser.add_argument("--poll-s", type=float, default=0.25)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--write-inputs", action="store_true",
                        help="write inputs.tsv from the seed and exit; touches nothing else")
    parser.add_argument("--check-chunker", metavar="WAV",
                        help="time the chunker on one file and exit; no server")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.check_chunker:
        return check_chunker(args, os.path.expanduser(args.check_chunker))
    if args.write_inputs:
        args.dry_run = False
        inputs, origin = resolve_inputs(args)
        print(origin)
        for index, row in enumerate(inputs, start=1):
            print(f"  {index:>2}  {row['id']:<20}{row['duration_s']:>7.3f}")
        return 0
    inputs, origin = resolve_inputs(args)
    if args.dry_run:
        return dry_run(args, inputs, origin)
    missing = [row["id"] for row in inputs if not os.path.exists(row["path"])]
    if missing:
        print(f"WAVs missing: {', '.join(missing)}", file=sys.stderr)
        return 2
    out = pathlib.Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    started = iso()
    result = asyncio.run(feed_all(args, inputs, out))
    result["started_iso"] = started
    finish(args, out, result, inputs)
    spoke = sum(1 for r in result["records"] if r.get("run_id"))
    print(f"\n{spoke}/{len(inputs)} utterances produced a run. Output in {out}")
    return 0 if spoke == len(inputs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
