"""The filler sounds: synthesised at boot, in the standard library, no asset.

WHY THERE IS NO AUDIO FILE ANYWHERE IN THIS PACKAGE

  Part A's extraction corrected the brief's premise
  (`docs/rules/body-audio.md` section 13): the deployed app ships no sound
  files either. Every beep, chirp and thinking blip is rendered in numpy at
  subprocess start -- "Pure numpy -- building all variants together costs
  <50 ms and lives entirely in this subprocess"
  (`audio_subprocess.py:1493-1494`) -- and the only recorded clip, the tool
  chirp, is a zlib+base64 string literal inside `audio/filler_sounds.py`.

  Its stated reason is FALSE and section 17 records the check: the comment
  says "this wheel build declares no package_data ... verified:
  prompts/default.txt is absent from the deployed wheel"
  (`filler_sounds.py:146-150`), but `robot/pyproject.toml:120` declares
  `rrrobot = ["prompts/*.txt", ...]` and `rrrobot/prompts/default.txt` IS in
  wheels 0.2.565 and 0.2.566. So "a resource file does not travel" is not a
  reason for anything here.

  This module therefore SYNTHESISES, and declares no asset -- for two
  reasons of its own, neither of them the false one:

    * `body` is stdlib-only and `dependencies = []`. There is no numpy to
      synthesise WITH, so every clip below is built with `math`, `array` and
      `random`, as int16 little-endian bytes -- which is also exactly what
      the speaker stream and the wire want, so nothing converts anything.
    * The tool chirp in the old app is five real floppy-drive recordings
      (freesound.org, CC0). Copying 60 kB of base64 out of a read-only
      checkout into this repo would carry a licence claim this session
      cannot check and a blob no test can read. A synthesised tick costs
      nothing, is deterministic, and is inspectable as arithmetic.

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

#: THE TOOL CUE'S ENVELOPE, and it is the OLD APP'S, measured, not invented.
#: Ryan, 2026-09-23: "the tool call worked, but did not play the sound effect."
#: The bank he could not hear was five clips of 0.030 s at 0.0995 full scale;
#: the sound it replaced -- `RRRobot robot/src/rrrobot/audio/filler_sounds.py`,
#: `_TOOL_SAMPLES_B64`, five floppy-drive seek bursts -- decodes to 0.360,
#: 0.640, 0.380, 0.360 and 0.360 s, every one of them peaking at 0.2510 (read
#: off the blob on gx10-1, 2026-09-23). So the cue was 12-21x shorter and
#: about 8 dB quieter than the thing it stood in for, and then the body's
#: output `Gain` of 0.75 takes it to roughly -22 dBFS for thirty milliseconds:
#: a sound that plays, is counted, and is not heard.
#:
#: These three numbers are the envelope a test asserts the rendered bytes
#: into. `TOOL_PEAK` is the LEVEL KNOB and the one judgement here that is
#: Ryan's: 0.25 is parity with the sound he already knows, chosen rather than
#: a new aesthetic invented by a session that cannot hear his room. It is
#: above `ACK_PEAK` on purpose -- the ack plays into silence before the reply,
#: and the tool cue is the one clip that plays UNDER a thinking loop.
TOOL_MIN_S = 0.30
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
        for all nine banks, so it can happen between two beeps. It must not
        happen on the output callback's thread, and it does not -- no caller of
        this method is on one.

        WHO CALLS IT, said plainly rather than left to be discovered: nothing
        on the wire does, today. Contract 4.14 carries a LEVEL and no balance,
        so the console's slider reaches these clips through `shell/audio.py`'s
        single `Gain` in the output callback, like every other sound. This
        method is what makes the scales settings rather than constants -- the
        property the old app's restart requirement denied -- and it is what a
        balance knob would call if Ryan ever wants the thinking blips quieter
        relative to the chirps. It is exercised by `test_shell_audio.py`.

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
        """The tool cue: five variants, each a BURST of 8-11 ticks. MEASURED.

        Rendered at 16 kHz, `vol` 1.0, and asserted by
        `test_the_tool_cue_is_inside_the_envelope_of_the_sound_it_replaced`:
        **0.392, 0.445, 0.522, 0.541 and 0.447 s, every one peaking at 0.2500
        full scale**
        (`TOOL_PEAK`), against the old app's 0.360-0.640 s at 0.2510.

        SET AGAINST THE OLD APP'S ENVELOPE, and that is the whole design.
        What was here before was five clips of 0.030 s at 0.0995 -- 12 to 21
        times shorter and about 8 dB quieter than the five floppy-drive seek
        bursts it stood in for -- which is why Ryan reported on 2026-09-23
        that "the tool call worked, but did not play the sound effect". It did
        play. Through the body's 0.75 output gain it was about -22 dBFS for
        thirty milliseconds, under a thinking loop, and there is no level at
        which that is a cue.

        WHY A BURST AND NOT ONE LONGER TONE. A 3.5-inch drive seeking is a
        rapid stutter of clicks, not a beep, and the old docstring's "five
        short ticks" described five CLIPS of one tick each. Several ticks per
        variant is the honest shape of the thing being imitated, and it keeps
        the property the module docstring wanted: synthesised, deterministic,
        inspectable as arithmetic, with no 60 kB of someone else's base64 and
        no licence claim this session cannot check.

        The numbers are bounded by construction rather than by luck: 8 to 11
        ticks, each 9-13 ms on and 30-42 ms off, plus a 20 ms settling click,
        so the shortest possible variant is 0.332 s and the longest 0.625 s --
        inside `TOOL_MIN_S`/`TOOL_MAX_S` for every draw the seeded `Random`
        can make, not merely for the five it happens to make today.
        """
        clips = []
        rng = random.Random(0x7001)
        for _ in range(5):
            base = rng.uniform(1400.0, 2100.0)
            samples: list[float] = []
            ticks = rng.randint(8, 11)
            for index in range(ticks):
                # Descending, like a head stepping out across the platter, and
                # jittered so no two ticks ring at exactly one pitch.
                freq = base * (1.0 - 0.04 * index) * rng.uniform(0.94, 1.06)
                samples += _tone(
                    freq,
                    rng.uniform(0.009, 0.013),
                    TOOL_PEAK * vol,
                    rate,
                    attack_s=0.0008,
                    release_s=0.0025,
                )
                samples += _silence(rng.uniform(0.030, 0.042), rate)
            # The settle: one lower, softer click, so the burst ENDS rather
            # than stops. `_envelope`'s release already keeps it off the
            # click, this keeps it off the cliff.
            samples += _tone(
                base * 0.55, 0.020, 0.6 * TOOL_PEAK * vol, rate,
                attack_s=0.002, release_s=0.008,
            )
            clips.append(_to_pcm16(samples))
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
            return clips[random.randrange(len(clips))]  # noqa: S311 -- not crypto
        return clips[int(variant) % len(clips)]

    def total_bytes(self) -> int:
        return sum(len(clip) for clips in self.banks.values() for clip in clips)


__all__ = [
    "ACK_MAX_S",
    "ACK_PEAK",
    "DEFAULT_RATE",
    "FULL_SCALE",
    "N_AMBIENT",
    "N_THINKING",
    "N_THINKING_INTRO",
    "SEED_AMBIENT",
    "SEED_THINKING",
    "SEED_THINKING_INTRO",
    "SfxBanks",
]
