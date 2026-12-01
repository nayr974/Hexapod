"""714: the voice's cloning prompt is voice.wav re-ordered to end on a comma.

`deploy/tts-qwen3-vc/reorder_prompt.py` is imported for real (its pure part
needs numpy only). The re-ordered audio must be EXACTLY the "tailother" prompt
audio Ryan chose on review/714 (bench/714/prep2.py.txt, sha pinned below), the
words must be the reference's own words in the new order, and the staged
voices.json may differ from the live one in `ref_text` alone.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import wave
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
TTS = REPO / "deploy" / "tts-qwen3-vc"
#: sha256 of bench/714/prep2.py.txt's tailother.wav (review/714, 8f7fac1bc):
#: the audio the clips Ryan heard were prompted from.
TAILOTHER_WAV_SHA = "6990abfb21deb54607b87f0b33c71c76fcf51b2da4b134f1883c8bc74d76ae26"
VOICE_WAV_SHA = "3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab"


def load():
    spec = importlib.util.spec_from_file_location("reorder_prompt", TTS / "reorder_prompt.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def voice_samples() -> np.ndarray:
    with wave.open(str(TTS / "voice.wav")) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def test_the_reordered_audio_is_the_tailother_prompt_ryan_chose(tmp_path):
    mod = load()
    mod.main(["audio", "--voice", str(TTS / "voice.wav"), "--out", str(tmp_path)])
    out = tmp_path / mod.WAV_NAME
    assert hashlib.sha256(out.read_bytes()).hexdigest() == TAILOTHER_WAV_SHA


def test_the_parts_are_voice_wav_cut_at_the_pauses_and_the_live_padding_is_kept():
    mod = load()
    a = voice_samples()
    r = mod.reorder(a)
    tail = a[40 * 1920:]
    head = a[:34 * 1920]
    gap = int(0.3 * 24000)
    assert len(r) == len(tail) + gap + len(head) + gap
    assert np.array_equal(r[:len(tail)], tail)
    assert not r[len(tail):len(tail) + gap].any()
    assert np.array_equal(r[len(tail) + gap:len(tail) + gap + len(head)], head)
    assert not r[-gap:].any()  # 674b's 0.3 s padding, kept


def test_the_ref_text_is_the_references_own_words_in_the_new_order():
    mod = load()
    live = json.loads((TTS / "voices.json").read_text())["ref_voice"]["ref_text"]
    assert sorted(mod.REF_TEXT.split()) == sorted(live.split())
    assert mod.REF_TEXT.startswith("and I'm glad to be here with you today.")
    assert mod.REF_TEXT.endswith("Hello there. I'm your robot assistant,")


def test_the_staged_voices_json_changes_ref_text_and_nothing_else(tmp_path):
    mod = load()
    mod.main(["voices", "--voices", str(TTS / "voices.json"), "--out", str(tmp_path)])
    before = json.loads((TTS / "voices.json").read_text())
    after = json.loads((tmp_path / "voices.json").read_text())
    assert after["ref_voice"]["ref_text"] == mod.REF_TEXT
    after["ref_voice"]["ref_text"] = before["ref_voice"]["ref_text"]
    assert after == before


def test_voice_wav_itself_is_unchanged():
    assert hashlib.sha256((TTS / "voice.wav").read_bytes()).hexdigest() == VOICE_WAV_SHA
