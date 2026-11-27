"""The filler sounds: ten banks synthesised at boot, and one that is a record.

WHERE EACH SOUND COMES FROM

  Part A's extraction corrected the brief's premise
  (`docs/rules/body-audio.md` section 13): the deployed app ships no sound
  FILES either. Every beep, chirp and thinking blip is rendered in numpy at
  subprocess start -- "Pure numpy -- building all variants together costs
  <50 ms and lives entirely in this subprocess"
  (`audio_subprocess.py:1493-1494`) -- and the only recorded clip, the tool
  chirp, is a zlib+base64 string literal inside `audio/filler_sounds.py`.

  This module is the same shape. Ten banks are SYNTHESISED here with
  `math`, `array` and `random`, for a reason of this package's own: `body` is
  stdlib-only and `dependencies = []`, so there is no numpy to synthesise
  with, and these clips are built straight to int16 little-endian bytes --
  which is exactly what the speaker stream and the wire want, so nothing
  converts anything.

  The eleventh, the TOOL CUE, is the old app's recording, ported whole in task
  77: five 3.5-inch floppy-drive seeks from a freesound.org release under
  CC0, embedded as int16 PCM in `sfx_tool_pcm.py` beside this file. That
  module's docstring carries the provenance, the licence and the two things
  the old app's comment got right and wrong; `_tool_bank` below is the only
  code that reads it.

  WHY 0.8.1 SYNTHESISED IT, AND WHY THAT WAS THE WRONG CALL. This file used
  to argue that "copying 60 kB of base64 out of a read-only checkout into
  this repo would carry a licence claim this session cannot check and a blob
  no test can read". The first half was a real constraint honestly stated and
  is now DISCHARGED: `filler_sounds.py:143-145` says the recording is
  freesound.org CC0, task 77 read it, and CC0 needs no attribution. The
  second half was simply false -- a test reads the blob fine, and two of them
  now do. What 0.8.1 shipped instead matched the sound's ENVELOPE with a
  tick burst, which is why Ryan's next report was "the tool sound worked, but
  it's not the 'disk drive sound' that should have been ported from the old
  app". An envelope is not a sound.

  What is CARRIED from section 13, with its reason:

    * the pre-render at start -- "why a beep has no disk latency and no
      missing-file failure mode";
    * the SEEDED contents (thinking `0xC0DE` 12 variants, thinking-intro
      `0xBEEF` 6, ambient `0xA1B2` 16) so the banks are reproducible across
      boots, and the UNSEEDED pick at play time, which is why a fixture-day
      replay of an `sfx` sequence cannot assert on which clip;
    * `pick()`'s modulo and its empty-bank return: "an `sfx` frame naming a
      variant out of range must wrap, not raise" (19.5 -- every caller then
      checks for an empty clip, and raising instead would take down three
      synchronous call sites with no handler);
    * the ack chirp's design constraints -- non-vocal, total under 250 ms so
      it never overlaps the reply, peak below conversational TTS level so it
      reads as a UI sound.

  What is RE-DERIVED: the volume scales. In the old app they are read at
  MODULE IMPORT (`filler_sounds.py:40-43`) so "the audio subprocess must
  restart to pick up a new value". Here they are constructor arguments of
  `SfxBanks`, so a body can re-render at runtime. The LEVELS themselves are
  the old app's and are marked for Ryan's ear on the new speaker, not
  inherited as correct.

  TASK 39 PART D.9 FINISHED THAT SENTENCE, and pinned what these scales ARE.
  They are now genuinely runtime settings -- `set_scales()` below re-renders
  every bank in place, no restart, which is the property the old app could not
  have -- and they are **balance between the families**: how loud a thinking
  blip is RELATIVE to an ack chirp. They are **not** the speaker level. The
  level is contract 4.14's `volume` frame and lives in `shell/audio.py`'s
  `Gain`, applied once in the output callback to everything on the way to the
  speaker, these clips included. Putting the level in here as well would
  multiply it twice -- a bank rendered at level 10 and then played through a
  gain of 0.10 is a beep at one percent, which is a beep nobody hears and
  nothing reports -- so `test_shell_audio.py` asserts, by AST, that the whole
  package has exactly ONE `audioop.mul` call site, and it is not in this file.

NOTHING HERE TOUCHES A DEVICE

  No socket, no stream, no thread, no clock. That is why this is its own
  file next to `audio.py` rather than inside it -- the old app splits the
  same way (`audio/filler_sounds.py` beside `audio/io.py`) and it is what
  makes every line below testable on a box with no sound card.
"""

from __future__ import annotations

import array
import math
import random
import threading

from . import sfx_tool_pcm

#: The speaker's rate, and therefore the banks'. 16 kHz is the robot's native
#: capture rate and the rate the old app opens both streams at
#: (`audio/io.py`, `audio_subprocess.py:127`). Passed in rather than assumed
#: so a body with a different speaker re-renders instead of resampling.
DEFAULT_RATE = 16000

#: int16 full scale. The old app renders float32 in [-1, 1] and converts at
#: the write (`audio_subprocess.py:888`); this renders straight to int16, so
#: the peaks below are the same numbers in the same units.
FULL_SCALE = 32767

#: Section 13, carried: the global scale, then a per-family one. Both are
#: arguments now (see the module docstring) and both default to the old app's
#: `config.py` values. BALANCE, not level: contract 4.14's `volume` is applied
#: once, in `shell/audio.py`'s output callback, over everything these clips
#: share the speaker with.
DEFAULT_BEEP_VOLUME = 1.0
DEFAULT_CHIRP_VOLUME = 1.0
DEFAULT_THINKING_VOLUME = 1.0

#: Section 13, carried verbatim: the contents are seeded per bank so the banks
#: are reproducible across boots. The CHOICE at play time is not (see `pick`).
SEED_THINKING = 0xC0DE
SEED_THINKING_INTRO = 0xBEEF
SEED_AMBIENT = 0xA1B2

#: How many variants each seeded bank holds -- the old app's counts.
N_THINKING = 12
N_THINKING_INTRO = 6
N_AMBIENT = 16

#: "Total duration <250 ms so it never overlaps with the actual TTS reply"
#: (`filler_sounds.py:10-20`). Asserted by a test, not just written here.
ACK_MAX_S = 0.25

#: "Still below conversational TTS level (~0.3-0.5 peak) so it reads as a UI
#: sound rather than the robot trying to talk" (`filler_sounds.py:53-56`),
#: after the user-requested bump 0.10 -> 0.18.
ACK_PEAK = 0.18

#: THE MUTE CUE'S TWO TONES. Body 0.8.6, Ryan's ruling: "the double tap action
#: should make a sound". The sound is on the mute STATE CHANGE and not on the
#: tap, because the body never sees a tap -- it reports raw `touch` edges and
#: the brain decides (`shell/audio.py`'s `_is_muted`). So these two are played
#: by the body itself when the `mute` frame changes the state it holds, which
#: is the one pair of banks in this file the brain never sends.
#:
#: DESCENDING for the mute and ASCENDING for the unmute, which is the direction
#: `ack` (ascending) and `clobber` (descending, "we cancelled what we were
#: saying") already establish here. An OCTAVE apart rather than `ack`'s minor
#: third, and a register below it, so the pair cannot be mistaken for the
#: acknowledgement chirp the brain sends on every admitted turn: the two sounds
#: mean different things and must not be confusable.
#:
#: The LENGTH bound is the ack chirp's, for the ack chirp's reason: a cue that
#: outlasts 250 ms can land inside a reply. A test asserts it off the rendered
#: bytes rather than trusting this comment.
#:
#: THE PEAK IS NOT THE ACK'S, AND THE DESIGN SAID IT SHOULD BE. 0.8.6 was
#: specified at `ACK_PEAK` parity, and at 0.18 the ascending `mute_off` clip
#: satisfied all three properties `tests/rules/test_body_sfx.py:518` uses to
#: IDENTIFY the ack bank off the PCM (peak 0.18 within 0.005, ascending in
#: every clip, at most `ACK_MAX_S`), so that test -- whose docstring says the
#: near misses are "named so a future bank cannot quietly join them" -- went
#: red, and it was right to. That predicate is how this package tells one
#: sound from another, so two banks matching it means two sounds a listener
#: has no reliable way to tell apart, and the ack is sent on every admitted
#: turn while this reports a state. 0.16 is out of the ack's band in the same
#: direction and by the same margin as `greeting`'s, which is already excluded
#: that way, and it keeps the cue quieter than the ack rather than louder.
MUTE_CUE_PEAK = 0.16
#:
#: THE TONES ARE FOR RYAN'S EAR AND ARE NOT INHERITED AS CORRECT. Nothing in
#: the old app made a sound on a mute, so unlike every other bank here there is
#: no previous value to carry: these two frequencies are this session's first
#: guess at "the robot stopped listening" and "the robot is listening again",
#: chosen to be unmistakable from each other and from `ack`. They are the one
#: judgement in the mute cue that belongs to his ear on this speaker, and
#: changing them is changing two numbers.
MUTE_CUE_LOW_HZ = 392.0
MUTE_CUE_HIGH_HZ = 784.0

#: The two bank names, as constants because the renderer and the one play site
#: in `shell/audio.py` must share the spelling rather than each hold a string:
#: a reader and a writer that agree by transcription are the fault family this
#: repo has paid for more than once. `brain/body/v2.py`'s `SFX_BANKS` is a
#: third copy by necessity (the brain does not import the body) and a test
#: asserts it against `SfxBanks().names()`.
MUTE_ON_BANK = "mute_on"
MUTE_OFF_BANK = "mute_off"

#: THE TOOL CUE'S BOUNDS, and they are the OLD APP'S RECORDING'S, measured.
#: Ryan, 2026-09-23, twice. First: "the tool call worked, but did not play the
#: sound effect" -- the bank he could not hear was five clips of 0.030 s at
#: 0.0995 full scale, 12-21x shorter and ~8 dB quieter than what it stood in
#: for, which through the body's 0.75 output `Gain` is about -22 dBFS for
#: thirty milliseconds: a sound that plays, is counted, and is not heard.
#: Then, of 0.8.1's fix: "the tool sound worked, but it's not the 'disk drive
#: sound' that should have been ported from the old app." 0.8.1 matched these
#: numbers with a synthesis; task 77 ported the sound.
#:
#: So these are now a RANGE THE RECORDING ITSELF SITS IN, not a target
#: something else is shaped to: `sfx_tool_pcm.CLIP_LENGTHS` is 0.380, 0.640,
#: 0.380, 0.360 and 0.360 s at 16 kHz, read off the blob on gx10-1 2026-09-23
#: and identical to what results 73 measured off the old app.
#:
#: `TOOL_PEAK` is the LEVEL KNOB and the one judgement here that is Ryan's.
#: The recording's own peak is 0.25098 (`sfx_tool_pcm.SOURCE_PEAK`) and
#: `_tool_bank` normalises to this number, so 0.25 is parity with the sound he
#: already knows to within one int16 step, and turning this knob moves the
#: whole cue without touching the samples. It is above `ACK_PEAK` on purpose:
#: the ack plays into silence before the reply, and the tool cue is the one
#: clip that INTERRUPTS the ambient thinking loop (one serial FIFO -- the old
#: app's "mixed over the loop" is not true here and was not ported).
TOOL_MIN_S = 0.36
TOOL_MAX_S = 0.64
TOOL_PEAK = 0.25


def _envelope(n: int, attack: int, release: int) -> list[float]:
    """A linear attack and release, so no clip starts or ends on a click.

    A square-edged tone through a 256 ms dmix buffer is a click at both ends,
    and a click is the one artefact a listener reads as a fault rather than a
    sound. Linear rather than raised-cosine because the difference is
    inaudible at these lengths and this one is arithmetic anyone can check.
    """
    env = [1.0] * n
    for i in range(min(attack, n)):
        env[i] = i / attack if attack else 1.0
    for i in range(min(release, n)):
        env[n - 1 - i] = min(env[n - 1 - i], i / release if release else 1.0)
    return env


def _tone(
    freq_hz: float,
    seconds: float,
    peak: float,
    rate: int,
    *,
    attack_s: float = 0.004,
    release_s: float = 0.010,
) -> list[float]:
    """One sine burst in [-1, 1], enveloped. The only oscillator in the file.

    `attack_s` and `release_s` are arguments for the tool cue's ticks and for
    nothing else, with the defaults every other bank was rendered at. A 10 ms
    tick under the 4/10 ms default never reaches `peak` at all -- the attack
    and the release overlap and the envelope tops out near 0.57 -- so a bank
    whose level is asserted against a constant has to be able to say how fast
    its own ticks open and close. The shape is unchanged: linear both ends,
    no clip starting or ending on a click.
    """
    n = max(1, int(seconds * rate))
    attack = max(1, int(attack_s * rate))
    release = max(1, int(release_s * rate))
    env = _envelope(n, attack, release)
    step = 2.0 * math.pi * freq_hz / rate
    return [peak * env[i] * math.sin(step * i) for i in range(n)]


def _silence(seconds: float, rate: int) -> list[float]:
    return [0.0] * max(0, int(seconds * rate))


def _resample(samples, src_rate: int, dst_rate: int):
    """Linear interpolation between two rates. Identity when they are equal.

    Exists for `_tool_bank` and for nothing else: every other bank is
    SYNTHESISED at whatever rate it is asked for, and only a recording has a
    rate of its own to disagree with the speaker's. `DEFAULT_RATE` equals
    `sfx_tool_pcm.SOURCE_RATE`, so the robot takes the first branch and the
    samples reach the speaker untouched; a body with another speaker gets an
    honest resample rather than the same bytes played at the wrong speed.
    """
    if dst_rate == src_rate or not samples:
        return samples
    count = max(1, int(round(len(samples) * dst_rate / src_rate)))
    if count == 1:
        return [float(samples[0])]
    step = (len(samples) - 1) / (count - 1)
    out = []
    for index in range(count):
        position = index * step
        left = int(position)
        right = min(left + 1, len(samples) - 1)
        frac = position - left
        out.append(samples[left] + (samples[right] - samples[left]) * frac)
    return out


def _to_pcm16(samples: list[float]) -> bytes:
    """Clip to [-1, 1] and pack little-endian int16.

    `array('h')` is native-endian, so the byte order is pinned explicitly with
    `byteswap` on a big-endian host rather than assumed -- the same discipline
    `filler_sounds.py:944-958` applies to its embedded payload, and for the
    same reason: the build host being little-endian is not a property of the
    code.
    """
    out = array.array("h")
    for value in samples:
        clipped = -1.0 if value < -1.0 else (1.0 if value > 1.0 else value)
        out.append(int(round(clipped * FULL_SCALE)))
    if array.array("h", [1]).tobytes()[0] == 0:  # big-endian host
        out.byteswap()
    return out.tobytes()


class SfxBanks:
    """Every bank, rendered once at construction. Keys are `sfx.bank` names.

    `bank` is an OPEN set on the wire (contract 4.12: "it is the body's asset
    list, not the wire's, and a body drops a bank it does not have"), so this
    class is the asset list, `names()` is what `/status` publishes, and an
    unknown bank is a counted drop rather than an error.
    """

    def __init__(
        self,
        rate: int = DEFAULT_RATE,
        *,
        beep_volume: float = DEFAULT_BEEP_VOLUME,
        chirp_volume: float = DEFAULT_CHIRP_VOLUME,
        thinking_volume: float = DEFAULT_THINKING_VOLUME,
    ) -> None:
        self.rate = rate
        self.beep_volume = beep_volume
        self.chirp_volume = chirp_volume
        self.thinking_volume = thinking_volume
        #: How many times the banks have been re-rendered since construction.
        #: On `/status` beside the scales, so "the balance was changed at
        #: runtime" is a number a window can read rather than an inference.
        self.renders = 0
        self.banks: dict[str, list[bytes]] = self._render()
        #: BRIEF 655: WHICH CLIP WAS PLAYED. `pick` chose a variant and
        #: recorded none, so a tone was a counter with no name. Every clip
        #: handed to a play site is counted here with its bank and the
        #: variant RESOLVED (a `cue: null` pick's random index included), and
        #: `played()` is `status.tone_detail`. A pick that returns no bytes
        #: (an absent bank) plays nothing and is not recorded.
        self._played_lock = threading.Lock()
        self.plays = 0
        self.last_played: dict[str, object] | None = None

    # -- the balance, at runtime --------------------------------------------

    def scales(self) -> dict[str, float]:
        """The three family scales, for `/status`. BALANCE, never the level."""
        return {
            "beep": self.beep_volume,
            "chirp": self.chirp_volume,
            "thinking": self.thinking_volume,
        }

    def set_scales(
        self,
        *,
        beep: float | None = None,
        chirp: float | None = None,
        thinking: float | None = None,
    ) -> dict[str, float]:
        """Re-render every bank under new balance. No restart, no device.

        THE HALF THE OLD APP COULD NOT DO. `filler_sounds.py:40-43` reads its
        scales at module import, so "the audio subprocess must restart to pick
        up a new value" -- and a setting that needs a restart is a setting
        nobody changes. Here the render is `math`, `array` and `random` over a
        few seconds of 16 kHz audio: MEASURED on gx10-1 2026-09-15 at ~30 ms
        for the nine banks there were then, and 0.8.6's two mute cues are one
        enveloped sine burst each, so it can happen between two beeps. It must not
        happen on the output callback's thread, and it does not -- no caller of
        this method is on one.

        WHO CALLS IT: since body 0.8.20 (brief 536), contract 4.16's
        `sfx_levels` frame, through `shell/audio.py`'s `AudioService.handle` --
        the console's three knobs `robot.beep_volume`, `robot.chirp_volume`
        and `robot.thinking_volume`, re-pushed at every connect. They are
        BALANCE between the families and against speech; the level itself is
        still 4.14's single `Gain` in the output callback, like every other
        sound. `scales()` is what `status.sfx_levels` reports back.

        It is a NO-OP when nothing actually changed, which matters because the
        caller is free to push the same balance repeatedly: re-rendering picks
        new seeded contents for nothing and, more to the point, swaps the
        `bytes` objects a concurrently-playing `pick()` result came from.
        (That swap is safe -- `pick` returns an immutable `bytes` and
        `SpeakerBuffer` already holds its own reference -- but doing it for no
        reason is still churn on a real-time path's neighbour.)

        Each scale is clamped to [0, 4]: 0 silences a family, and the upper
        bound exists because these are multiplied into peaks that are already
        fractions of full scale and `_to_pcm16` clips -- an unbounded scale
        would turn a UI tick into a square wave at full scale with nothing
        erroring, which is the shape of fault this file's `ACK_PEAK` comment
        exists to prevent.
        """
        def _clamp(value, current):
            if value is None:
                return current
            try:
                return min(4.0, max(0.0, float(value)))
            except (TypeError, ValueError):
                return current

        beep_v = _clamp(beep, self.beep_volume)
        chirp_v = _clamp(chirp, self.chirp_volume)
        think_v = _clamp(thinking, self.thinking_volume)
        if (beep_v, chirp_v, think_v) == (
            self.beep_volume,
            self.chirp_volume,
            self.thinking_volume,
        ):
            return self.scales()
        self.beep_volume, self.chirp_volume, self.thinking_volume = (
            beep_v,
            chirp_v,
            think_v,
        )
        self.banks = self._render()
        self.renders += 1
        return self.scales()

    # -- the banks ----------------------------------------------------------

    def _render(self) -> dict[str, list[bytes]]:
        rate = self.rate
        chirp = self.beep_volume * self.chirp_volume
        think = self.beep_volume * self.thinking_volume
        return {
            "ack": self._ack_bank(chirp, rate),
            "tool": self._tool_bank(chirp, rate),
            "clobber": self._clobber_bank(chirp, rate),
            "reject": self._reject_bank(chirp, rate),
            "greeting": self._greeting_bank(chirp, rate),
            "face_lock": self._face_lock_bank(chirp, rate),
            MUTE_ON_BANK: self._mute_cue_bank(chirp, rate, falling=True),
            MUTE_OFF_BANK: self._mute_cue_bank(chirp, rate, falling=False),
            "thinking": self._blip_bank(SEED_THINKING, N_THINKING, think, rate),
            "thinking_intro": self._blip_bank(
                SEED_THINKING_INTRO, N_THINKING_INTRO, think * 1.6, rate, longer=True
            ),
            "ambient": self._blip_bank(SEED_AMBIENT, N_AMBIENT, think * 0.6, rate),
        }

    @staticmethod
    def _ack_bank(vol: float, rate: int) -> list[bytes]:
        """Two-tone ascending, under `ACK_MAX_S`, peak `ACK_PEAK` x volume.

        Section 13's constraints carried whole: non-vocal, no network call, no
        voice-consistency burden, and short enough that it cannot land inside
        the reply it acknowledges.
        """
        clips = []
        for low, high in ((660.0, 880.0), (700.0, 990.0), (620.0, 830.0)):
            peak = ACK_PEAK * vol
            clips.append(
                _to_pcm16(
                    _tone(low, 0.07, peak, rate)
                    + _silence(0.02, rate)
                    + _tone(high, 0.09, peak, rate)
                )
            )
        return clips

    @staticmethod
    def _tool_bank(vol: float, rate: int) -> list[bytes]:
        """The tool cue: the old app's five floppy-drive seeks, ported whole.

        THE ONLY BANK IN THIS FILE THAT IS NOT SYNTHESISED, and the only one
        that could not be. Ryan, 2026-09-23, on 0.8.1: "the tool sound
        worked, but it's not the 'disk drive sound' that should have been
        ported from the old app." 0.8.1 rendered five tick bursts inside the
        recording's envelope -- right length, right level, right shape on a
        plot, and not the sound he asked for. The samples now come from
        `sfx_tool_pcm.decode_tool_pcm()`: a freesound.org CC0 recording of
        3.5-inch seeks, embedded as int16 PCM, provenance and licence in that
        module's docstring (`filler_sounds.py:143-145`).

        WHAT THIS FUNCTION DOES TO THEM IS ONE MULTIPLY, and that is the
        design. The recording peaks at `sfx_tool_pcm.SOURCE_PEAK` (0.25098);
        every sample is scaled by `TOOL_PEAK / SOURCE_PEAK`, then by the
        family `vol`. So `TOOL_PEAK` still means "peak full scale" and is
        still Ryan's knob, the default 0.25 is parity with the old app to
        within one int16 step, and nothing else is done to the audio --
        no envelope, no filter, no trim. A test re-derives that multiply from
        the decode and compares sample for sample, which is what makes "this
        is the port and not something like it" a check rather than a claim.

        THE RESAMPLE IS FOR A SPEAKER THIS ROBOT DOES NOT HAVE. The clips are
        stored at `sfx_tool_pcm.SOURCE_RATE`, which is `DEFAULT_RATE`, which
        is what the robot opens, so the common path takes the identity branch
        and copies the recording. A body at another rate gets linear
        interpolation rather than a reinterpretation of the bytes; it is the
        one place resampling could hide, so it is named.

        COST: about 34,000 samples of pure-Python multiply per render, ~25 ms
        on gx10-1, against the ~30 ms `set_scales` already spends on the other
        banks. It is still nowhere near an output callback -- see
        `set_scales` on who may call it.
        """
        gain = (TOOL_PEAK / sfx_tool_pcm.SOURCE_PEAK) * vol
        clips = []
        for pcm in sfx_tool_pcm.decode_tool_pcm():
            samples = _resample(pcm, sfx_tool_pcm.SOURCE_RATE, rate)
            out = array.array("h")
            for value in samples:
                scaled = int(round(value * gain))
                if scaled > FULL_SCALE:
                    scaled = FULL_SCALE
                elif scaled < -FULL_SCALE:
                    scaled = -FULL_SCALE
                out.append(scaled)
            if array.array("h", [1]).tobytes()[0] == 0:  # big-endian host
                out.byteswap()
            clips.append(out.tobytes())
        return clips

    @staticmethod
    def _clobber_bank(vol: float, rate: int) -> list[bytes]:
        """Descending: "we cancelled what we were saying". One variant.

        Queued AFTER the speaker clear by its caller, which is section 13's
        rule and the ordering is the whole of it -- play it first and the
        clear eats it.
        """
        return [
            _to_pcm16(
                _tone(760.0, 0.06, 0.16 * vol, rate)
                + _tone(500.0, 0.09, 0.14 * vol, rate)
            )
        ]

    @staticmethod
    def _reject_bank(vol: float, rate: int) -> list[bytes]:
        """One low blip: "that sound was considered and dismissed"."""
        return [_to_pcm16(_tone(320.0, 0.10, 0.10 * vol, rate))]

    @staticmethod
    def _greeting_bank(vol: float, rate: int) -> list[bytes]:
        """The first sound the app makes. Three rising tones, ~0.4 s."""
        return [
            _to_pcm16(
                _tone(523.25, 0.10, 0.16 * vol, rate)
                + _tone(659.25, 0.10, 0.16 * vol, rate)
                + _tone(783.99, 0.16, 0.16 * vol, rate)
            )
        ]

    @staticmethod
    def _face_lock_bank(vol: float, rate: int) -> list[bytes]:
        """A single short high tick for "I have you"."""
        return [_to_pcm16(_tone(1200.0, 0.045, 0.10 * vol, rate))]

    @staticmethod
    def _mute_cue_bank(vol: float, rate: int, *, falling: bool) -> list[bytes]:
        """The mute cue, one direction. ONE VARIANT, and that is the design.

        Every other short bank here holds several variants and `pick` chooses
        at random, so the robot does not sound mechanical when it chirps
        repeatedly. This one must not: it reports a STATE, and the same state
        change has to make the same sound every time or the sound carries no
        information. `pick`'s random branch is therefore never exercised for
        these two banks -- a one-clip bank returns its one clip for any
        variant, including the wire's `cue: null`.

        The shape is `_ack_bank`'s, with the interval widened to an octave and
        the pair swapped end for end by `falling`: two enveloped sine bursts
        with 20 ms of silence between them, 0.20 s in total, which is inside
        `ACK_MAX_S` with room. `MUTE_CUE_LOW_HZ` and `MUTE_CUE_HIGH_HZ` carry
        why these frequencies and whose ear they are for, and `MUTE_CUE_PEAK`
        carries why the level is not the ack chirp's.
        """
        peak = MUTE_CUE_PEAK * vol
        first, second = (
            (MUTE_CUE_HIGH_HZ, MUTE_CUE_LOW_HZ)
            if falling
            else (MUTE_CUE_LOW_HZ, MUTE_CUE_HIGH_HZ)
        )
        return [
            _to_pcm16(
                _tone(first, 0.08, peak, rate)
                + _silence(0.02, rate)
                + _tone(second, 0.10, peak, rate)
            )
        ]

    @staticmethod
    def _blip_bank(
        seed: int, count: int, vol: float, rate: int, *, longer: bool = False
    ) -> list[bytes]:
        """The thinking families: seeded contents, so boots are reproducible.

        `random.Random(seed)` and not the module `random`: the seeded RENDER
        is the carried property (section 13), and it must not be disturbed by
        -- or disturb -- the unseeded `pick` below.
        """
        rng = random.Random(seed)
        clips = []
        for _ in range(count):
            span = 0.34 if longer else 0.22
            freq = rng.uniform(240.0, 520.0)
            gap = rng.uniform(0.02, 0.09)
            clips.append(
                _to_pcm16(
                    _tone(freq, span * 0.4, 0.07 * vol, rate)
                    + _silence(gap, rate)
                    + _tone(freq * rng.uniform(1.1, 1.5), span * 0.3, 0.05 * vol, rate)
                    + _silence(span * 0.3, rate)
                )
            )
        return clips

    # -- the surface --------------------------------------------------------

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self.banks))

    def has(self, bank: str) -> bool:
        return bank in self.banks

    def pick(self, bank: str, variant: int | None = None) -> bytes:
        """One clip. Carried from `filler_sounds.pick` including both edges.

        `variant is None` (the wire's `cue: null`) is `random.randrange`, which
        is the old app's `variant < 0`; a given variant WRAPS with `%` rather
        than raising; an absent or empty bank returns zero bytes rather than
        raising, because every caller checks for an empty clip and a raise
        would take down the play sites that have no handler (19.5).

        The pick is UNSEEDED on purpose, and that is why a fixture-day replay
        of an `sfx` sequence cannot assert on which clip came out -- only on
        that one did.
        """
        clips = self.banks.get(bank) or []
        if not clips:
            return b""
        if variant is None:
            index = random.randrange(len(clips))  # noqa: S311 -- not crypto
        else:
            index = int(variant) % len(clips)
        with self._played_lock:
            self.plays += 1
            self.last_played = {"bank": bank, "variant": index, "of": len(clips)}
        return clips[index]

    def played(self) -> dict[str, object]:
        """BRIEF 655: `status.tone_detail` -- how many clips were handed to a
        play site, and the last one's bank and variant (`of` is the bank's
        size). `last` is None until the first."""
        with self._played_lock:
            last = None if self.last_played is None else dict(self.last_played)
            return {"plays": self.plays, "last": last}

    def total_bytes(self) -> int:
        return sum(len(clip) for clips in self.banks.values() for clip in clips)


__all__ = [
    "ACK_MAX_S",
    "ACK_PEAK",
    "DEFAULT_RATE",
    "FULL_SCALE",
    "MUTE_CUE_HIGH_HZ",
    "MUTE_CUE_LOW_HZ",
    "MUTE_CUE_PEAK",
    "MUTE_OFF_BANK",
    "MUTE_ON_BANK",
    "N_AMBIENT",
    "N_THINKING",
    "N_THINKING_INTRO",
    "SEED_AMBIENT",
    "SEED_THINKING",
    "SEED_THINKING_INTRO",
    "SfxBanks",
]
