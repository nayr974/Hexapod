"""Brief 704b step 2, the proof: his last 50 spoken replies through a BENCH voice
server, the brain's real buffer logic fed by the stream at wire pace, and the
Pi's real speaker buffer played out behind it. Uncollected (bench/).

Runs INSIDE a client container on the bench server's network namespace
(`--network container:<bench>`; the bench is `--network none`, so this is the
only way in), started by bench/704b2/arm.py, which holds tools/benchguard.py on
the host and stops this container by name at his onset.

    python replay.py <arm> <cushion.py> <texts.json> <out.jsonl>

Per reply, the session's path for each clause in order (one request at a time,
as `VoiceSession`'s one worker):
  * the text: `[...]` tags stripped, cut by the brain's own cutter
    (`presynth.reply_cutter` on `VoiceConfig.from_env({})`, the defaults),
    `shape_text`, `pause_ms_for`; no `instruct` (the same on both arms);
  * the brain's own engine client, `Qwen3TtsEngine.stream` (httpx
    `aiter_bytes`, the odd byte carried, 834's retry): each piece it yields is
    an engine chunk: `cushion.arrived`, `trim.feed`,
    `hold_for_next` on a cut head, `cushion.offer` with the Pi's audio in hand
    from the pacer's model (`_pace_deadline`), all at `time.monotonic()`;
  * the send-ahead bound (`protocol.SEND_AHEAD_MAX_S`, 2.0 s) is slept as the
    session's `_send_frames` waits, so the stream is read no faster than the
    session reads it; the clause's owed pause (`trim.pause_after`) is sent as
    zeros, as the session does;
  * the DryCushion is `<cushion.py>` loaded by path (main's or the branch's);
    the trim, cutter and pacer are the branch's, unchanged by 704b.
Then, offline on the recorded send times, the body's `LinearResampler` (24 to
16 kHz, one per reply) and `SpeakerBuffer` (prefill, reprime, its underrun
rule) pulled in 512-sample blocks every 32 ms from the first send:
  * underruns = the buffer's own `underruns_speech` for the reply;
  * first audible = clause 0's first released piece less its request, plus the
    trim's `sent_onset_ms`;
  * the level feed (840): `speech_level` after each block; a piece is fed when
    the level is above 0 on a block that played any of its samples.
"""
import asyncio
import importlib.util
import json
import re
import sys
import time

from body.shell.audio import BLOCKSIZE, SPEAKER_RATE, LinearResampler, SpeakerBuffer
from brain.gateway_voice import protocol
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.presynth import reply_cutter
from brain.gateway_voice.tts import (
    ClauseSilenceTrim,
    Qwen3TtsEngine,
    pause_ms_for,
    shape_text,
    strip_reasoning_tags,
)

URL = "http://127.0.0.1:8000"
RATE = 24000
BPS = 2.0 * RATE
BOUND = protocol.SEND_AHEAD_MAX_S
TAG = re.compile(r"\[[^\]]*\]?")
WARM = ["Hello there.", "Okay, let me think about that for a second, then.",
        "That one I know. It is the second song on the record."]


class _Engine:
    sample_rate = RATE


def load_cushion(path):
    spec = importlib.util.spec_from_file_location("cushion_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clauses(text, cfg):
    cut = reply_cutter(cfg, _Engine())
    plain = TAG.sub("", strip_reasoning_tags(text))
    out = []
    for c in cut.feed(plain) + cut.flush():
        shaped = shape_text(str(c)).strip()
        if shaped:
            out.append((shaped, pause_ms_for(str(c))))
    return out


class Reply:
    """One reply on the session's path; `sends` is [(t, pcm, is_piece)]."""

    def __init__(self, cushion):
        self.cushion = cushion
        self.deadline = None
        self.sends = []
        self.t_request0 = None
        self.first_release = None
        self.onset_ms = None
        self.chunks = []

    def left(self, now):
        return 0.0 if self.deadline is None else max(0.0, self.deadline - now)

    async def send(self, pcm, piece=True):
        now = time.monotonic()
        if self.first_release is None and piece:
            self.first_release = now
        start = now if self.deadline is None or self.deadline < now else self.deadline
        end = start + len(pcm) / BPS
        # `_send_frames`: a frame waits while the Pi holds more than BOUND; the
        # last frame of this piece leaves at end - frame - BOUND at the latest.
        leave = max(now, end - BOUND)
        self.sends.append((leave if leave > now else now, pcm, piece))
        self.deadline = end
        if leave > now:
            await asyncio.sleep(leave - now)

    async def clause(self, engine, text, pause_ms, index):
        trim = ClauseSilenceTrim(sample_rate=RATE, enabled=True, head=True, bed=True)
        gate = self.cushion.DryCushion(bytes_per_s=BPS)
        t_req = time.monotonic()
        if index == 0:
            self.t_request0 = t_req
        sizes = []
        async for raw in engine.stream(text, None):
            now = time.monotonic()
            if not raw:
                continue
            sizes.append((round((now - t_req) * 1000.0, 1), len(raw)))
            gate.arrived(len(raw), now)
            holding = trim.head_holding
            pieces = trim.feed(raw)
            if holding and pieces and trim.head_trim_ms > 0.0:
                gate.hold_for_next()
            for piece in pieces:
                for out in gate.offer(piece, now=time.monotonic(),
                                      pi_left_s=self.left(time.monotonic())):
                    await self.send(out)
        for piece in trim.flush():
            for out in gate.offer(piece, now=time.monotonic(),
                                  pi_left_s=self.left(time.monotonic())):
                await self.send(out)
        for out in gate.flush(time.monotonic()):
            await self.send(out)
        gate.close()
        if index == 0:
            self.onset_ms = trim.sent_onset_ms
        self.chunks.append(sizes)
        pause = trim.pause_after(pause_ms)
        if pause:
            await self.send(b"\x00\x00" * int(RATE * pause / 1000), piece=False)


def play(sends):
    """The Pi's speaker behind the sends: underruns, and the level per piece."""
    res = LinearResampler(RATE, SPEAKER_RATE)
    sb = SpeakerBuffer(SPEAKER_RATE)
    sb.arm_first_speech()
    queue = []
    for t, pcm, piece in sends:
        queue.append((t, res.feed(pcm), piece))
    t0 = queue[0][0]
    block_s = BLOCKSIZE / float(SPEAKER_RATE)
    spans = []  # (first, last) speaker sample of each piece, in written order
    written = 0
    consumed = 0
    levels = []  # (consumed_before, consumed_after, level) per block
    i = k = 0
    while i < len(queue) or sb.buffered_samples > 0:
        at = t0 + k * block_s
        while i < len(queue) and queue[i][0] <= at:
            n = len(queue[i][1]) // 2
            if n:
                sb.write(queue[i][1], speech=True)
                if queue[i][2]:
                    spans.append((written, written + n))
                written += n
            i += 1
        before = sb.buffered_samples
        sb.pull(BLOCKSIZE)
        took = before - sb.buffered_samples
        levels.append((consumed, consumed + took, sb.speech_level))
        consumed += took
        k += 1
        if k > 200000:
            break
    unfed = 0
    j = 0
    for a, b in spans:
        while j < len(levels) and levels[j][1] <= a:
            j += 1
        jj, fed = j, False
        while jj < len(levels) and levels[jj][0] < b:
            if levels[jj][1] > levels[jj][0] and levels[jj][2] > 0.0:
                fed = True
                break
            jj += 1
        unfed += 0 if fed else 1
    return sb.underruns_speech, len(spans), unfed


async def run():
    arm, cushion_path, texts_path, out_path = sys.argv[1:5]
    cushion = load_cushion(cushion_path)
    cfg = VoiceConfig.from_env({})
    engine = Qwen3TtsEngine(url=URL)
    rows = json.load(open(texts_path))
    rows = sorted(rows, key=lambda r: r["ts"])
    with open(out_path, "w") as out:
        for n, text in enumerate(WARM):
            rep = Reply(cushion)
            for k, (t, p) in enumerate(clauses(text, cfg)):
                await rep.clause(engine, t, p, k)
            print(f"STEP {arm} warm {n + 1}/{len(WARM)}", flush=True)
        for n, row in enumerate(rows):
            rep = Reply(cushion)
            cl = clauses(row["text"], cfg)
            for k, (t, p) in enumerate(cl):
                await rep.clause(engine, t, p, k)
            if rep.first_release is None:
                rec = {"id": row["id"], "clauses": len(cl), "empty": True}
            else:
                under, pieces, unfed = play(rep.sends)
                first = (rep.first_release - rep.t_request0) * 1000.0 + (rep.onset_ms or 0.0)
                rec = {"id": row["id"], "clauses": len(cl), "first_audible_ms": round(first, 1),
                       "first_release_ms": round((rep.first_release - rep.t_request0) * 1000.0, 1),
                       "onset_ms": rep.onset_ms, "underruns": under, "pieces": pieces,
                       "unfed": unfed, "chunks0": rep.chunks[0][:4]}
            out.write(json.dumps(rec) + "\n")
            out.flush()
            print(f"STEP {arm} reply {n + 1}/{len(rows)} id={row['id']} "
                  f"first={rec.get('first_audible_ms')} under={rec.get('underruns')} "
                  f"unfed={rec.get('unfed')}", flush=True)
    print(f"DONE {arm}", flush=True)


def main():
    asyncio.run(run())


if __name__ == "__main__":
    main()
