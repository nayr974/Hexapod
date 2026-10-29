#!/usr/bin/env python3
"""Brief 303: the 18:40:25Z fixture on the PRE-FIX code and on the fixed code.

A fix with no pre-fix reproduction is a claim, not a cure. The PRE-FIX module
is not a re-implementation and not a mutation: it is the committed text of
`brain/src/brain/gateway_voice/second_pass.py` at the tree this work started
from, read out with `git show` and imported under a private name. Nothing is
written to the tree and nothing is patched in place.

Two inputs, both real rows:

  fixture  the 18:40:25.984Z capture -- `streaming_chars` 0, an empty partial,
           a clip of 2.944 s, VAD peak 0.0018 against a 0.5 threshold, 113 ms
           after the 18:40:22.706Z unmute (results 301; the peak and the
           threshold are its own `turn_cut` row, 18:40:25.740Z).
  control  the same two words SPOKEN -- streaming text "thank you" and the
           peak off his real 18:40:27.907Z clip, 0.9972.

The verdict column is the gateway's, not this script's: `has_speech(text)` is
the last content test `_emit_final` applies before `chat.send`, and the second
pass runs above it.

Usage: python3 bench/303/prefix_reproduction.py [<pre-fix git ref>]
"""

from __future__ import annotations

import asyncio
import importlib.util
import subprocess
import sys
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODULE = "brain/src/brain/gateway_voice/second_pass.py"
SAMPLE_RATE = 16000

FIXTURE_CLIP_S = 2.944
FIXTURE_PEAK = 0.0018
FIXTURE_THRESHOLD = 0.5
CONTROL_PEAK = 0.9972
GRANITE_ANSWER = "Thank you."


def _load_prefix(ref: str) -> types.ModuleType:
    """The committed pre-fix module, imported without touching the tree.

    `from .turn_end import VAD_THRESHOLD` is the fixed module's import and the
    pre-fix one has none, so the loader needs no package context either way;
    the module is given a synthetic name so it cannot shadow the real one in
    `sys.modules`.
    """
    text = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{MODULE}"],
                          check=True, capture_output=True, text=True).stdout
    name = "_prefix_second_pass"
    spec = importlib.util.spec_from_loader(name, loader=None)
    mod = importlib.util.module_from_spec(spec)
    mod.__file__ = f"{ref}:{MODULE}"
    sys.modules[name] = mod
    exec(compile(text, mod.__file__, "exec"), mod.__dict__)
    return mod


def _granite(url, pcm, key, timeout, model):
    """What the engine returned at 18:40:25Z, with production's signature."""
    return GRANITE_ANSWER


def _has_speech(text: str) -> bool:
    """`session.has_speech`, imported from the tree rather than re-spelled."""
    sys.path.insert(0, str(REPO / "brain/src"))
    from brain.gateway_voice.session import has_speech
    return has_speech(text)


def _run(mod, *, streaming: str, peak: float, fixed: bool):
    pcm = b"\x00\x00" * int(FIXTURE_CLIP_S * SAMPLE_RATE)
    kw = {"url": "http://unused", "post": _granite}
    if fixed:
        kw["peak_prob"] = peak
        kw["vad_threshold"] = FIXTURE_THRESHOLD
    return asyncio.run(mod.transcribe(pcm, streaming, **kw))


def main() -> int:
    ref = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
    pre = _load_prefix(ref)
    sys.path.insert(0, str(REPO / "brain/src"))
    from brain.gateway_voice import second_pass as fixed

    print(f"pre-fix module : {pre.__file__}")
    print(f"fixed module   : {fixed.__file__}")
    print(f"clip           : {FIXTURE_CLIP_S} s of PCM16 silence "
          f"({int(FIXTURE_CLIP_S * SAMPLE_RATE) * 2} bytes)")
    print(f"engine answer  : {GRANITE_ANSWER!r}")
    print()
    header = (f"{'arm':<10} {'code':<8} {'stream':<7} {'peak':<7} "
              f"{'stt_source':<24} {'text':<13} {'has_speech':<10} turn?")
    print(header)
    print("-" * len(header))
    rc = 0
    for arm, streaming, peak in (("fixture", "", FIXTURE_PEAK),
                                 ("control", "thank you", CONTROL_PEAK)):
        for code, mod, is_fixed in (("pre-fix", pre, False),
                                    ("fixed", fixed, True)):
            res = _run(mod, streaming=streaming, peak=peak, fixed=is_fixed)
            speech = _has_speech(res.text)
            reason = getattr(res, "reason", None)
            print(f"{arm:<10} {code:<8} {len(streaming):<7} {peak:<7} "
                  f"{res.source:<24} {res.text!r:<13} {str(speech):<10} "
                  f"{'YES' if speech else 'no'}"
                  + (f"   ({reason})" if reason else ""))
            if arm == "fixture" and code == "pre-fix" and not speech:
                print("  !! the pre-fix code did not reproduce the defect")
                rc = 1
            if arm == "fixture" and code == "fixed" and speech:
                print("  !! the fixed code still produces a turn")
                rc = 1
            if arm == "control" and not speech:
                print("  !! the control stopped committing")
                rc = 1
    print()
    print("fixture: pre-fix YES / fixed no  -- the defect and its cure")
    print("control: YES on both             -- a real short reply is untouched")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
