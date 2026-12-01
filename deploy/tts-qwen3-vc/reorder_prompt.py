"""714: the voice's cloning prompt, re-ordered so it ends on a mid-phrase comma.

Ryan, on the clips of brief 714 (review/714, bench/714/clips3): "tailother is
the best of the three". A short first sentence sounded unlike the reference;
the prompt the voice continues from ended on the sentence-final "...to help.".
This builds the same reference, RE-ORDERED, so the prompt ends on "Hello there.
I'm your robot assistant," instead. Nothing is re-recorded or re-synthesised,
and voice.wav itself is not changed.

The prompt audio, from voice.wav (24 kHz mono, 9.68 s; 80 ms codec frames of
1,920 samples):
  1. voice.wav from frame 40 (3.20 s) to its end: "and I'm glad to be here
     with you today. Let me know what you'd like to do, and I'll do my best to
     help."
  2. 0.3 s of zeros;
  3. voice.wav from 0 to frame 34 (2.72 s): "Hello there. I'm your robot
     assistant,"
  4. 0.3 s of zeros: the live padding (674b), kept.
Its ref_text is those words in that order (`REF_TEXT`). The prompt is built as
the live one was: qwen-tts's `create_voice_clone_prompt` (in-context mode, not
x-vector) on the re-ordered audio, then `_prompt_items_to_voice_clone_prompt`,
saved with torch.save (upstream `openai_server._load_voice_clone_prompt`).

The prompt is a dict-form ICL prompt, so the server takes its ref_text from
voices.json (faster_qwen3_tts `model.py` `_resolve_precomputed_voice_clone_prompt`):
the staged voices.json is the live one with `ref_text` alone replaced.

Two steps, both writing only where told:
  host:       python3 reorder_prompt.py audio --voice <voice.wav> --out <dir>
              python3 reorder_prompt.py voices --voices <voices.json> --out <dir>
  container:  python3 /srv/reorder_prompt.py prompt --model <snapshot> --out <dir>
              (the live image by id; reads <dir>/voice-reordered.wav, writes
              <dir>/ref_voice.pt)
The pure part (`reorder`, `REF_TEXT`, `with_ref_text`) needs numpy only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import wave

import numpy as np

SR = 24000
FRAME = 1920  # one 12.5 Hz codec frame, in samples
TAIL_FROM_FRAME = 40  # 3.20 s: after "...robot assistant," and its pause
HEAD_TO_FRAME = 34  # 2.72 s: the end of "...robot assistant,"
GAP_S = 0.3
PAD_S = 0.3  # the live padding (674b)
PART_1 = ("and I'm glad to be here with you today. Let me know what you'd like to do, "
          "and I'll do my best to help.")
PART_2 = "Hello there. I'm your robot assistant,"
REF_TEXT = f"{PART_1} {PART_2}"
WAV_NAME = "voice-reordered.wav"
PT_NAME = "ref_voice.pt"


def reorder(samples: np.ndarray) -> np.ndarray:
    """voice.wav's int16 samples, re-ordered as the module says."""
    gap = np.zeros(int(GAP_S * SR), dtype=samples.dtype)
    pad = np.zeros(int(PAD_S * SR), dtype=samples.dtype)
    return np.concatenate([samples[TAIL_FROM_FRAME * FRAME:], gap,
                           samples[:HEAD_TO_FRAME * FRAME], pad])


def with_ref_text(voices: dict) -> dict:
    """The voices.json with `ref_voice.ref_text` replaced and nothing else."""
    out = json.loads(json.dumps(voices))
    out["ref_voice"]["ref_text"] = REF_TEXT
    return out


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _read_wav(path: str) -> np.ndarray:
    with wave.open(path) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SR, 1, 2):
            raise SystemExit(f"{path}: expected 24 kHz mono 16-bit")
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def _write_wav(path: str, samples: np.ndarray) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(samples.astype(np.int16).tobytes())


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("audio", "voices", "prompt"))
    ap.add_argument("--voice", help="voice.wav (audio)")
    ap.add_argument("--voices", help="the live voices.json (voices)")
    ap.add_argument("--model", help="the model snapshot (prompt, inside the image)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    if a.step == "audio":
        p = os.path.join(a.out, WAV_NAME)
        _write_wav(p, reorder(_read_wav(a.voice)))
        print(p, sha256(p))
    elif a.step == "voices":
        p = os.path.join(a.out, "voices.json")
        with open(a.voices) as f:
            v = with_ref_text(json.load(f))
        with open(p, "w") as f:
            f.write(json.dumps(v, indent=2) + "\n")
        print(p, sha256(p))
    else:
        import soundfile as sf
        import torch
        from faster_qwen3_tts import FasterQwen3TTS

        tts = FasterQwen3TTS.from_pretrained(a.model, device="cuda", dtype=torch.bfloat16,
                                             max_seq_len=1024)
        audio, sr = sf.read(os.path.join(a.out, WAV_NAME), dtype="float32", always_2d=False)
        items = tts.model.create_voice_clone_prompt(ref_audio=(audio, sr), ref_text=REF_TEXT,
                                                    x_vector_only_mode=False)
        vcp = tts.model._prompt_items_to_voice_clone_prompt(items)
        p = os.path.join(a.out, PT_NAME)
        torch.save(vcp, p)
        print(p, sha256(p), "ref_code", tuple(vcp["ref_code"][0].shape), "icl", vcp["icl_mode"][0])


if __name__ == "__main__":
    main()
