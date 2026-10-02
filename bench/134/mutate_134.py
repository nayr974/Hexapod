"""Task 134's mutation audit: the three rulings' guards.

`bench/131/mutate_131b1.py`'s shape, which is `bench/112/gx10-2/c6_mutate.py`'s:
baseline first and a red one STOPS the run, the `.pyc` dropped and the source
mtime pushed on every write, each file diffed against this harness's own snapshot
at the end.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"audio": pathlib.Path("body/src/body/shell/audio.py"),
     "frames": pathlib.Path("body/src/body/frames.py"),
     "voices": pathlib.Path("body/src/body/motion/voices.py"),
     "idle": pathlib.Path("body/src/body/motion/idle.py")}
SNAP = pathlib.Path(sys.argv[1])
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.134").write_text(OK[k])

TA = "tests/body/test_shell_audio.py"
TV = "tests/body/motion/test_voices_phase_c.py"
TI = "tests/body/motion/test_idle_and_rest.py"


def write(f: pathlib.Path, text: str) -> None:
    f.write_text(text)
    cache = f.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(f"{f.stem}.*.pyc"):
            pyc.unlink()
    stamp = time.time() + 2.0
    os.utime(f, (stamp, stamp))


def run(tf, test):
    return subprocess.run([".venv/bin/python", "-m", "pytest", f"{tf}::{test}",
                           "-p", "no:warnings", "-q"], capture_output=True, text=True)


M = [
 # ---- item 1: silent and still at rest -------------------------------------
 ("breathing is exempt from rest again", "voices",
  '        "SpeechWobbleVoice",\n        "BreathingVoice",\n    )',
  '        "SpeechWobbleVoice",\n    )',
  TV, "test_breathing_voice_contributes_NOTHING_at_full_REST_DEPTH"),
 ("the partition and the voice disagree", "idle",
  '    "BreathingVoice",\n)',
  ')',
  TI, "test_the_rest_suppression_list_is_the_voices_own"),
 # The anchor is BreathingVoice's own two lines, because `if my_factor <= 0.0:
 # return` appears in several voices and the first version of this mutant
 # silently patched a different one -- which scored as a HOLE and was really a
 # mutant applied somewhere no test was watching.
 ("breathing stops before she is asleep", "voices",
  '        if my_factor <= 0.0:\n            return\n        d = self._rest_depth',
  '        if my_factor <= 1.0:\n            return\n        d = self._rest_depth',
  TV, "test_breathing_still_breathes_on_the_way_DOWN_and_the_sway_fades_first"),
 # ---- item 2: the tap tone deferred ---------------------------------------
 ("the cue is dropped while speaking, as 0.8.6 did", "audio",
  '            self._mute_cue_pending = muted\n            self.mute_cue_deferred += 1',
  '            self.mute_cue_deferred += 1',
  TA, "test_a_tap_DURING_a_reply_plays_its_tone_AFTER_the_audio_drains"),
 ("the drain does not pay the deferred cue", "audio",
  '                self._flush_mute_cue("drain")',
  '                pass',
  TA, "test_a_tap_DURING_a_reply_plays_its_tone_AFTER_the_audio_drains"),
 # Driven against the test that asserts the TAKE itself (`pending is None` after
 # the drain) AND against the one that sees its consequence. The first version
 # named only the second test, which passed under the mutant because the `heard`
 # guard caught the stale value -- a hole produced by my own test asserting a
 # symptom two guards prevent.
 ("the pending value is READ, not taken", "audio",
  '        pending, self._mute_cue_pending = self._mute_cue_pending, None',
  '        pending = self._mute_cue_pending',
  TA, "test_a_tap_DURING_a_reply_plays_its_tone_AFTER_the_audio_drains"),
 ("the pending value is READ, not taken (its consequence a reply later)", "audio",
  '        pending, self._mute_cue_pending = self._mute_cue_pending, None',
  '        pending = self._mute_cue_pending',
  TA, "test_the_tone_is_NOT_deferred_past_the_reply_it_belongs_to"),
 ("a tap and an untap chirp anyway", "audio",
  '        if pending == self._mute_cue_heard:',
  '        if False:',
  TA, "test_a_tap_AND_AN_UNTAP_in_one_reply_say_NOTHING_to_the_ear"),
 ("the heard state never moves, so every drain chirps", "audio",
  '        self._mute_cue_heard = pending\n        log.info("deferred mute cue played',
  'log.info("deferred mute cue played',
  TA, "test_the_tone_is_NOT_deferred_past_the_reply_it_belongs_to"),
 ("a barge swallows the tone", "audio",
  '        self._flush_mute_cue("cancel")',
  '        pass',
  TA, "test_a_BARGE_also_pays_the_deferred_tone"),
 ("the renamed counter comes back under its old name", "audio",
  '                    "deferred": self.mute_cue_deferred,',
  '                    "suppressed_speaking": self.mute_cue_deferred,',
  TA, "test_the_three_counters_are_on_the_status_surface"),
 # ---- item 3: what reached the room ---------------------------------------
 ("the row loses the playback field", "frames",
  '        "samples_out": int(samples_out),',
  '',
  TA, "test_the_record_carries_WHAT_REACHED_THE_ROOM_in_samples_and_seconds"),
 ("played_s is derived on the gateway's axis, not the device's", "frames",
  '        "played_s": round(int(samples_out) / float(device_rate), 3)',
  '        "played_s": round(int(samples_out) / 24000.0, 3)',
  TA, "test_the_record_carries_WHAT_REACHED_THE_ROOM_in_samples_and_seconds"),
 ("the row carries the LIFETIME total instead of the delta", "audio",
  '                samples_out=end.samples_out - start.samples_out,',
  '                samples_out=end.samples_out,',
  TA, "test_the_record_carries_WHAT_REACHED_THE_ROOM_in_samples_and_seconds"),
 ("a late abort reports nothing played", "audio",
  '                samples_out=end.samples_out - start.samples_out,',
  '                samples_out=(end.cleared_samples - start.cleared_samples),',
  TA, "test_an_abort_AFTER_the_audio_FINISHED_says_the_full_length_not_zero"),
]

holes = broken = 0
for name, which, a, b, tf, test in M:
    r0 = run(tf, test)
    if r0.returncode != 0:
        print(f"BASELINE RED for {test}\n" +
              "\n".join(ln for ln in r0.stdout.splitlines()
                        if ln.startswith(("FAILED ", "ERROR "))))
        sys.exit(2)
    if a not in OK[which]:
        print(f"BROKEN  {name}: anchor not found in {which}")
        broken += 1
        continue
    write(F[which], OK[which].replace(a, b, 1))
    r = run(tf, test)
    write(F[which], OK[which])
    print(("HOLE    " if r.returncode == 0 else "caught  ") + name)
    holes += r.returncode == 0

for k, f in F.items():
    write(f, OK[k])
    assert f.read_text() == (SNAP / f"{k}.134").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s), {broken} broken")
sys.exit(1 if holes or broken else 0)
