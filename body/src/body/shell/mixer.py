"""The sound card's own two gains: read at start, floored, and reported.

WHY THIS MODULE EXISTS, IN TWO INSTANCES ON ONE CARD

  2026-09-15 20:44:25Z and 20:44:27Z, two seconds apart, one dashboard
  session at 10.0.0.32 set the Reachy Mini Audio card's playback control to
  78 % and its capture control to 0 %. Results 40 has both:

    * The CAPTURE side cost six hours. `Headset Capture Volume` at 0 of 60 is
      -60.00 dB, the bottom of the control's range. Silero's VAD threshold is
      ABSOLUTE (0.5 on the model's own probability) while STT normalises, so
      of the two consumers of one audio stream only one went quiet: STT kept
      transcribing (90 partials, 27 finals in the fault window) and the VAD
      produced no event at all, so every turn closed by `partial_stall`
      instead of by `silence:N`. Ryan reported the robot "deaf for tens of
      minutes" and the record was read backwards from there.
    * The PLAYBACK side sat in the SAME TWO LINES of the same log, unread,
      until he mentioned two days later that the robot was quieter. 47 of 60
      is -13.00 dB.

  **Nothing in brain, body or perception read or reported either control**,
  which is why one took six hours and the other took two days. This module is
  the instrument that would have caught both within a minute of a start.

THE CARD, READ AND NOT ASSUMED (Pi, 2026-09-17T08:54:05+01:00 = 07:54:05Z)

    numid=5,iface=MIXER,name='PCM Playback Volume'
      ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
      : values=60,60
      | dBminmax-min=-60.00dB,max=0.00dB
    numid=10,iface=MIXER,name='Headset Capture Volume'
      ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
      : values=60,60
      | dBminmax-min=-60.00dB,max=0.00dB

  card 0: USB-Audio - Reachy Mini Audio (Pollen Robotics, usb-fe9c0000.xhci-1.1)

  Two controls and no others. `~/.asoundrc` is `default = type hw`, sink
  `dmix`, source `dsnoop`, and there is **no softvol and no `control` line**
  anywhere in it or in `/etc/asound.conf`: dmix and dsnoop mix and split,
  neither scales. So the only gain between this app and the air is the card's
  own USB Audio Class feature unit, one per direction, and it applies IN THE
  DEVICE -- immediately, on a stream that is already open, in both
  directions. There is no open-time path for a volume to be baked into.

  AND THE OLD APP'S OWN NOTE ABOUT THESE CONTROLS IS WRONG.
  `RRRobot/robot/src/rrrobot/config.py:241-250` says of `MIC_GAIN`: "This is
  the only working mic-level control on this robot: the USB audio card's ALSA
  mixer controls are decorative and the daemon's PipeWire-based volume UI acts
  on an empty audio graph." `docs/rules/body-audio.md` section 2 carried that
  forward as a hardware fact. It is refuted by measurement: results 40's
  before/after on Ryan's own voice is a **peak ratio of 992.9x = 59.9 dB**
  against a control that moved sixty. The belief that these controls were
  decorative is the reason no component ever read them, and it is the belief
  this module ends.

A FLOOR, NOT A VALUE -- AND WHY THAT IS THE WHOLE DESIGN

  The eyes' rule (results 38 F.28) is a KNOWN STATE ON START, NEVER
  INHERITED, and the obvious reading of it here is "set both controls to a
  hardcoded value every start". That reading is wrong in this project, for a
  reason this project has already written down: **a restart is a publish**
  (CLAUDE.md), and restarts are frequent. Ryan drives the playback control
  himself -- `POST /api/volume/set` at 07:44:35Z, 07:44:51Z and 07:44:53Z on
  2026-09-17, from the dashboard at 10.0.0.32. A shell that asserted a value
  would overwrite his dial on every publish, and the robot's volume would
  become a function of how recently something restarted.

  So what is asserted is a FLOOR. Below it the control is raised to it and
  the shell records what it found and what it did; at or above it the control
  is left alone. That keeps his intent wherever he plausibly has one, and
  still makes the silent-deafness fault impossible -- because the fault was
  the control at the BOTTOM of its range, not at a value he chose.

THE FLOOR VALUES, AND WHICH ARE MEASURED AND WHICH ARE JUDGED

  See `CAPTURE_FLOOR` and `PLAYBACK_FLOOR` below. Each carries its own
  argument at its own constant, because a floor without a checkable reason is
  a magic number in the one place this repo has already been bitten by one.

WHY `amixer` AND NOT THE DAEMON'S ROUTE

  The daemon exposes `GET /api/volume/current` and
  `GET /api/volume/microphone/current`, and they work. Four things decide
  against them and one argues for them; all five are written down because the
  brief offered both and a silent choice is not a choice.

    1. THE ROUTE IS A PROXY AND THIS IS A DIRECT READ. The route answers on a
       0-100 scale -- 47 of 60 reads as 78, 60 reads as 100 -- so it cannot
       express -13.00 dB, cannot say WHICH of the card's controls it touched,
       and rounds. The whole fault was invisible because nobody read the
       decibels. CLAUDE.md's gate rule is the same sentence: "the direct
       read, not the proxy".
    2. IT IS WHAT EVERY OTHER DEVICE READ IN THIS SHELL DOES. The eyes open
       the serial port, the camera drives GStreamer, the audio service opens
       PortAudio. The only daemon HTTP in the whole shell is `wayback.py`,
       which is an ACTION (it stops this app) and runs detached for that
       reason. There is no read-through-the-daemon precedent to match.
    3. A PYTHON ALSA BINDING IS NOT AVAILABLE AND CANNOT BE. `body`'s
       `pyproject.toml` declares `dependencies = []` on purpose: the wheel is
       installed on the robot with `pip install --no-deps` because the SD
       card is 91 % full, so a declared dependency is a promise the install
       path cannot keep. `subprocess` is the standard library;
       `pyalsaaudio` would be a dependency. `amixer` is /usr/bin/amixer,
       alsa-utils 1.2.14, already on the Pi (read 2026-09-17T07:54:05Z).
    4. IT DOES NOT DEPEND ON THE DAEMON BEING WELL. The daemon is up at app
       start by construction -- it started this app -- so "the daemon might
       be down" is a weak argument. "The daemon might be WEDGED" is not
       (task 40 Part C item 2). Either way the read is on its own thread
       under a bounded `subprocess.run(timeout=...)`, so neither a wedge nor
       a slow card can delay the start.

  AND THE ONE ARGUMENT FOR THE ROUTE, WHICH IS A REAL COST OF THIS CHOICE:
  a write through the daemon's route leaves the daemon's own state and ALSA
  agreeing afterwards, and a write through `amixer` may not -- the
  dashboard's slider could go on showing the old number until the daemon next
  reads the card. **This is UNVERIFIED**: proving it either way needs a write
  to the live robot's mixer, which this task is forbidden. It is bounded by
  the fact that a raise happens ONLY from below the floor, i.e. only in the
  fault case, and `/status` records the raise and the value it raised from.

NOTHING HERE CAN STOP THE SHELL STARTING OR SERVING

  `GainService.start()` spawns a daemon thread and returns; the reads, the
  parse and any raise happen on it. This is `EyesController.start()`'s
  contract exactly, and for the same reason: the local surface and the brain
  link must come up in the same microseconds whether the card answers, is
  slow, or is not there. Until the worker has a verdict `/status` reads
  `state: "unknown"` -- the value a checker that has not finished looking
  reports, never `ok`.

  The worker takes no teardown step. It is short-lived, daemon, and holds no
  device: the teardown plan's ELEVEN steps are unchanged on purpose, so the
  journal's teardown table keeps the same shape on the robot as it does here.
"""

from __future__ import annotations

import logging
import re
import subprocess  # noqa: S404 -- argv is built here, never from a request
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("body.mixer")

__all__ = [
    "AMIXER",
    "CALL_TIMEOUT_S",
    "CAPTURE_FLOOR",
    "CAPTURE_NUMID",
    "CARD",
    "Control",
    "GainConfig",
    "GainService",
    "MixerError",
    "PLAYBACK_FLOOR",
    "PLAYBACK_NUMID",
    "parse_cget",
    "run_amixer",
]

#: The card the Reachy Mini Audio device is. Named, not hard-coded into the
#: argv, for `mic_device`'s reason (`config.py`): if a hardware revision or a
#: second card renumbers it, this is the edit.
CARD = 0

#: The two controls, by NUMID and by name. The numid is the address `cget`
#: takes and is stable for a given card topology; the name is what a person
#: reads and what `amixer sget` would take. Both are carried so that a
#: `/status` block or a results table can be matched against an `amixer
#: controls` listing without a second lookup.
PLAYBACK_NUMID = 5
PLAYBACK_NAME = "PCM Playback Volume"
CAPTURE_NUMID = 10
CAPTURE_NAME = "Headset Capture Volume"

#: THE CAPTURE FLOOR: 60 of 60 = 0.00 dB = the top of the control's range.
#: CHOSEN FROM MEASUREMENT, with the caveat stated below, which is part of
#: the choice and not a hedge on it.
#:
#: WHAT IS MEASURED. Exactly two operating points of this control exist on
#: the record, and they are the endpoints:
#:
#:   * 60 (0.00 dB) -- the VAD works. Results 40: three consecutive turns
#:     ending `silence:0.35` at 04:23:39-04:24:15Z on 2026-09-16, the first
#:     `silence:` ends in six and a half hours, taken minutes after the
#:     control was restored to 60. The old app ran here for its whole life
#:     ("ALSA capture pinned at max",
#:     `RRRobot/robot/docs/audio-hallucination-filtering.md:1673`, the
#:     2026-06-10 hardware audit) and `/var/lib/alsa/asound.state` of
#:     2026-09-09 saves 60/60.
#:   * 0 (-60.00 dB) -- the VAD is silent for about seven hours while STT
#:     goes on transcribing. Ryan's voice, ten minutes, peaked at 33 of
#:     32768 across the whole capture.
#:
#: WHY NOT SOMETHING LOWER, WITH A MARGIN. Because the two points do not
#: define a line and there is nothing to interpolate on. The old app's audit
#: puts quiet-room ambient peak RMS at 70-290 with the control at max; the
#: ambient probe during the fault measured 12 at -60 dB. Sixty decibels is a
#: factor of a thousand, and 70/1000 is 0.07, not 12 -- so the bottom of this
#: control's range is dominated by the converter's own noise floor and the
#: lower point is off whatever curve the upper one is on. Any floor between
#: them would be a round number wearing an argument. Silero's 0.5 is a
#: probability from a model, not a level, and nothing in this repo has ever
#: measured that probability against this room at a known attenuation.
#:
#: SO THE HONEST STATEMENT IS: 60 is the only value PROVED SUFFICIENT. It is
#: not a demonstrated MINIMUM, and this constant does not claim to be one.
#: The measurement that would let it come down is a sweep of this control
#: against VAD events on one voice in this room, and that is a window on the
#: robot, not a judgement call here.
#:
#: WHAT IT COSTS, SAID OUT LOUD. A floor at the top of the range means the
#: dashboard's microphone slider does not survive a restart below 100: the
#: shell will raise it back. That is deliberate -- nothing on the record
#: shows Ryan ever deliberately lowering the microphone, and the only
#: lowering there has ever been is the one he complained about -- and it is a
#: config key (`BODY_CAPTURE_GAIN_FLOOR`) rather than a code change, so
#: changing his mind costs an `.env` line.
#:
#: NOT A CLIPPING RISK: at 60, with him close and speaking deliberately, 72
#: samples of 1,920,000 were at or near full scale. 0.0037 %.
CAPTURE_FLOOR = 60

#: THE PLAYBACK FLOOR: 0, which is the control's own minimum, so this floor
#: NEVER RAISES ANYTHING. Playback is READ AND REPORTED and not asserted.
#: CHOSEN FROM JUDGEMENT, and labelled as such: there is no measurement that
#: says a playback floor is unnecessary. There is an argument.
#:
#: THE ARGUMENT IS THE ASYMMETRY OF THE TWO FAULT SHAPES. A capture gain at
#: the bottom is SILENT: the robot answers sometimes, nothing in any log says
#: "gain", and the only instrument is a person asking "is it hearing me" --
#: it ran seven hours. A playback gain down is AUDIBLE to anyone in the room:
#: Ryan noticed thirteen decibels himself and said so. An instrument is worth
#: most where a person is not already one.
#:
#: AND HE DRIVES THIS DIAL. Three `POST /api/volume/set` at 07:44:35Z,
#: 07:44:51Z, 07:44:53Z on 2026-09-17. A floor here would fight him on the
#: one control he actually uses, and results 40 already took the view that
#: matters: "if that turns out to be *too* loud, then 78 % was a deliberate
#: choice worth keeping rather than a fault to correct."
#:
#: The mechanism is the same for both directions -- no special case, no
#: second code path -- so raising this in `.env`
#: (`BODY_PLAYBACK_GAIN_FLOOR`) is all it takes if a mute robot ever turns
#: out to have cost an evening the way a deaf one cost a night.
PLAYBACK_FLOOR = 0

#: The reader. A name and not a path: `amixer` is resolved on `PATH`, which
#: is what the daemon gives the app, and a wrong absolute path would be a
#: fault this module reports rather than one it can fix.
AMIXER = "amixer"

#: Every `amixer` call is bounded. A USB card whose endpoint has gone away
#: can leave a control read blocked in the driver, and the whole contract of
#: this module is that it cannot delay anything; 2 s is far above the
#: measured cost of a `cget` (milliseconds) and far below anything a person
#: would notice on a start that is already asynchronous.
CALL_TIMEOUT_S = 2.0

#: `; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0`
_INFO_RE = re.compile(
    r"values=(?P<count>\d+).*?,min=(?P<min>-?\d+),max=(?P<max>-?\d+)"
)
#: `: values=60,60`
_VALUES_RE = re.compile(r"^\s*:\s*values=(?P<values>-?\d+(?:\s*,\s*-?\d+)*)\s*$")
#: `| dBminmax-min=-60.00dB,max=0.00dB` and the `dBscale-` spelling beside it.
_DB_MINMAX_RE = re.compile(
    r"dBminmax-min=(?P<min>-?[\d.]+)dB,max=(?P<max>-?[\d.]+)dB"
)
_DB_SCALE_RE = re.compile(
    r"dBscale-min=(?P<min>-?[\d.]+)dB,step=(?P<step>-?[\d.]+)dB"
)
#: `numid=10,iface=MIXER,name='Headset Capture Volume'`
_NAME_RE = re.compile(r"name='(?P<name>[^']*)'")


class MixerError(RuntimeError):
    """A control could not be read or could not be set.

    Carried as a string on `/status` and never raised at anyone: the shell's
    ears and mouth being at the wrong level is a fault to REPORT, and a robot
    that refused to start over a volume would be a worse one than a robot
    that is loud.
    """


@dataclass(frozen=True)
class Control:
    """One mixer control as `amixer cget` reports it, with its dB mapping.

    `values` is per channel and is kept as a tuple rather than reduced to one
    number, because the fault this module exists for arrived on BOTH channels
    at once and a per-channel drift would be a different fault that a single
    number would hide. `min_value`/`max_value` are the control's own range,
    read from the card and not assumed to be 0..60 -- the numbers in this
    module's docstring are what this card reports today, not a contract.
    """

    numid: int
    name: str
    values: tuple[int, ...]
    min_value: int
    max_value: int
    db_min: float | None = None
    db_max: float | None = None
    source: str = ""

    @property
    def value(self) -> int:
        """The channel that would go quiet first. `min` of the channels.

        A floor asks "is any part of this control below the line", so the
        quiet channel is the one that answers it. `values` carries the rest.
        """
        return min(self.values) if self.values else self.min_value

    def db(self, value: int | None = None) -> float | None:
        """Linear interpolation across the control's own dB range.

        `None` when the card reported no dB information, which is the honest
        answer: a decibel figure derived from a range nobody published would
        be a measurement this module invented.
        """
        if self.db_min is None or self.db_max is None:
            return None
        if self.max_value == self.min_value:
            return self.db_min
        at = self.value if value is None else int(value)
        span = (self.db_max - self.db_min) / (self.max_value - self.min_value)
        return round(self.db_min + (at - self.min_value) * span, 2)


def run_amixer(argv: list[str], *, timeout: float = CALL_TIMEOUT_S) -> str:
    """Run one `amixer` call and return its stdout. THE ONLY SUBPROCESS HERE.

    Raises `MixerError` for every failure mode -- not installed, non-zero
    exit, timed out -- with the argv in the message, so `/status` carries the
    command that produced the reading exactly as CLAUDE.md asks of a count.
    """
    try:
        proc = subprocess.run(  # noqa: S603 -- argv is built in this module
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise MixerError(f"{argv[0]} is not on PATH: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise MixerError(
            f"{' '.join(argv)} did not return inside {timeout:.1f}s"
        ) from exc
    except Exception as exc:  # noqa: BLE001 -- whatever it is, name it
        raise MixerError(f"{' '.join(argv)}: {type(exc).__name__}: {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise MixerError(
            f"{' '.join(argv)} exited {proc.returncode}: "
            f"{detail[0] if detail else 'no output'}"
        )
    return proc.stdout


def parse_cget(text: str, *, numid: int, source: str = "") -> Control:
    """Parse `amixer cget` output into a `Control`.

    The four lines this card produces are the four this parses: the `numid=`
    header (the name), the `;` info line (channel count and range), the `:`
    values line, and the `|` dB line. The dB line is OPTIONAL -- a control
    with no dB information yields `db() is None` rather than a fabricated
    zero, which is the same rule `X-Frame-Intake-Ms` follows on the camera
    route: an absent measurement is absent, never defaulted.

    Both dB spellings are handled. This card reports `dBminmax-`; ALSA also
    emits `dBscale-min=...,step=...`, from which the top of the range is
    `min + step * (max_value - min_value)`.
    """
    name = ""
    count: int | None = None
    lo: int | None = None
    hi: int | None = None
    values: tuple[int, ...] = ()
    db_min: float | None = None
    db_max: float | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("numid="):
            found = _NAME_RE.search(stripped)
            if found:
                name = found.group("name")
            continue
        if stripped.startswith(";"):
            found = _INFO_RE.search(stripped)
            if found:
                count = int(found.group("count"))
                lo = int(found.group("min"))
                hi = int(found.group("max"))
            continue
        found_values = _VALUES_RE.match(line)
        if found_values:
            try:
                values = tuple(
                    int(part) for part in found_values.group("values").split(",")
                )
            except ValueError:  # pragma: no cover -- the regex forbids it
                values = ()
            continue
        if stripped.startswith("|"):
            minmax = _DB_MINMAX_RE.search(stripped)
            if minmax:
                db_min = float(minmax.group("min"))
                db_max = float(minmax.group("max"))
                continue
            scale = _DB_SCALE_RE.search(stripped)
            if scale and lo is not None and hi is not None:
                db_min = float(scale.group("min"))
                db_max = db_min + float(scale.group("step")) * (hi - lo)
    if lo is None or hi is None or not values:
        raise MixerError(
            f"could not parse numid={numid} from amixer output "
            f"({len(text.splitlines())} lines; "
            f"range={'yes' if lo is not None else 'no'}, "
            f"values={'yes' if values else 'no'})"
        )
    if count is not None and len(values) != count:
        # Said rather than silently accepted: a control whose value line
        # disagrees with its own channel count is a parse this module got
        # wrong, and a floor applied to a misread control is worse than none.
        raise MixerError(
            f"numid={numid} declares {count} channels and reported "
            f"{len(values)} values"
        )
    return Control(
        numid=numid,
        name=name,
        values=values,
        min_value=lo,
        max_value=hi,
        db_min=db_min,
        db_max=db_max,
        source=source,
    )


class AmixerReader:
    """`cget` and `cset` on one card, through `amixer`. The device seam.

    Injected into `GainService` so every test in this repo -- all of which
    run on a box with no sound card -- drives the whole floor logic against a
    fake that returns recorded `amixer` text. The production path is the
    default, so nothing has to remember to wire it.
    """

    def __init__(
        self,
        card: int = CARD,
        *,
        amixer: str = AMIXER,
        timeout_s: float = CALL_TIMEOUT_S,
        run: Callable[[list[str]], str] | None = None,
    ) -> None:
        self.card = int(card)
        self.amixer = amixer
        self.timeout_s = float(timeout_s)
        self._run = run or (lambda argv: run_amixer(argv, timeout=self.timeout_s))

    def argv(self, *rest: str) -> list[str]:
        return [self.amixer, "-c", str(self.card), *rest]

    def read(self, numid: int) -> Control:
        argv = self.argv("cget", f"numid={numid}")
        return parse_cget(self._run(argv), numid=numid, source=" ".join(argv))

    def write(self, control: Control, value: int) -> Control:
        """Set every channel of `control` to `value` and READ IT BACK.

        The read-back is the point. `amixer cset` prints the new state itself,
        but a setter that believes its own echo is a checker that reads the
        key the writer used -- CLAUDE.md's "a check is seen to fail before it
        is trusted", one layer down. The returned `Control` is a fresh `cget`,
        so a raise that the card silently refused reports as a raise that did
        not take.
        """
        joined = ",".join(str(int(value)) for _ in control.values)
        argv = self.argv("cset", f"numid={control.numid}", joined)
        self._run(argv)
        return self.read(control.numid)


@dataclass
class GainSpec:
    """One control's identity, its floor, and why the floor is that number."""

    key: str
    numid: int
    name: str
    floor: int
    #: `"measurement"` or `"judgement"`. On `/status` verbatim, because this
    #: repo separates what is proved from what merely fits and a floor is
    #: exactly the kind of number that acquires authority by being written
    #: down. See `CAPTURE_FLOOR` and `PLAYBACK_FLOOR` for the arguments.
    floor_basis: str
    floor_reason: str


@dataclass
class GainConfig:
    enabled: bool = True
    card: int = CARD
    amixer: str = AMIXER
    timeout_s: float = CALL_TIMEOUT_S
    capture_floor: int = CAPTURE_FLOOR
    playback_floor: int = PLAYBACK_FLOOR
    specs: tuple[GainSpec, ...] = field(default_factory=tuple)

    def resolved_specs(self) -> tuple[GainSpec, ...]:
        if self.specs:
            return self.specs
        return (
            GainSpec(
                key="capture",
                numid=CAPTURE_NUMID,
                name=CAPTURE_NAME,
                floor=int(self.capture_floor),
                floor_basis=(
                    "measurement"
                    if int(self.capture_floor) == CAPTURE_FLOOR
                    else "configured"
                ),
                floor_reason=(
                    "60 of 60 = 0.00 dB is the only value of this control "
                    "proved to let the VAD fire (results 40, 2026-09-16 "
                    "04:23Z); 0 is the value proved to silence it for seven "
                    "hours while STT kept transcribing. Nothing between the "
                    "two has ever been measured, so it is not a demonstrated "
                    "minimum."
                ),
            ),
            GainSpec(
                key="playback",
                numid=PLAYBACK_NUMID,
                name=PLAYBACK_NAME,
                floor=int(self.playback_floor),
                floor_basis=(
                    "judgement"
                    if int(self.playback_floor) == PLAYBACK_FLOOR
                    else "configured"
                ),
                floor_reason=(
                    "read and reported, never raised: a quiet robot is "
                    "audible to the room and Ryan reported 13 dB himself, "
                    "while a quiet microphone is silent and took six hours. "
                    "He also drives this dial (three POST /api/volume/set on "
                    "2026-09-17 at 07:44Z), and a floor would fight him on "
                    "the one control he uses."
                ),
            ),
        )


class GainService:
    """Read both gains at start, hold each at its floor, report all of it.

    Fail-soft in every direction. A card that is not there, an `amixer` that
    is not installed, a control that will not parse and a raise the card
    refuses are four different strings on `/status`, none of them an
    exception anyone sees and none of them a reason the shell does not serve.
    """

    def __init__(
        self,
        cfg: GainConfig | None = None,
        *,
        reader: Any = None,
        iso: Callable[[], str] | None = None,
        monotonic: Callable[[], float] | None = None,
    ) -> None:
        self.cfg = cfg or GainConfig()
        self.reader = reader or AmixerReader(
            self.cfg.card, amixer=self.cfg.amixer, timeout_s=self.cfg.timeout_s
        )
        self._iso = iso or _iso_now
        self._monotonic = monotonic or time.monotonic
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.started = False
        self.finished = False
        #: One record per spec, keyed by `spec.key`. Empty until the worker
        #: has produced one, which is what makes `state()` say `unknown`
        #: rather than `ok` while it is still looking.
        self.controls: dict[str, dict[str, Any]] = {}
        self.read_at: str | None = None
        self.elapsed_s: float | None = None

    # --- lifecycle --------------------------------------------------------

    def start(self) -> None:
        """Spawn the worker and return. NOTHING HERE TOUCHES THE CARD."""
        if self._thread is not None or not self.cfg.enabled:
            self.started = self.cfg.enabled
            return
        self.started = True
        self._thread = threading.Thread(
            target=self._run, name="body-gains", daemon=True
        )
        self._thread.start()

    def join(self, timeout: float | None = None) -> None:
        """For tests and for `main()`'s own curiosity. The shell never waits."""
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        began = self._monotonic()
        for spec in self.cfg.resolved_specs():
            record = self.apply(spec)
            with self._lock:
                self.controls[spec.key] = record
        with self._lock:
            self.read_at = self._iso()
            self.elapsed_s = round(self._monotonic() - began, 3)
            self.finished = True
        log.info("audio gains: %s", self.snapshot())
        for key, record in sorted(self.controls.items()):
            if record.get("error"):
                log.error(
                    "audio gain %s (numid=%d %r) could not be read or set: %s "
                    "-- /status carries it under gains.%s",
                    key, record["numid"], record["name"], record["error"], key,
                )
            elif record.get("raised"):
                log.warning(
                    "audio gain %s (numid=%d %r) was BELOW its floor at start: "
                    "%s (%s dB), raised to %s (%s dB). Something set it there "
                    "and nothing of ours did; see docs/rules/body-audio.md "
                    "section 21.",
                    key, record["numid"], record["name"],
                    record["found"], record["found_db"],
                    record["values"], record["db"],
                )

    # --- the floor --------------------------------------------------------

    def apply(self, spec: GainSpec) -> dict[str, Any]:
        """Read one control, raise it to its floor if it is below, report.

        Never raises. Every failure is a string in the record it returns.
        """
        record: dict[str, Any] = {
            "numid": spec.numid,
            "name": spec.name,
            "floor": spec.floor,
            "floor_basis": spec.floor_basis,
            "floor_reason": spec.floor_reason,
            "source": None,
            "values": None,
            "db": None,
            "floor_db": None,
            "min": None,
            "max": None,
            #: `below_floor` is the READING; `raised` is what was DONE about
            #: it. They differ in exactly one case and it is the one that
            #: matters -- the control was low and the raise did not take --
            #: so they are separate fields and never one boolean.
            "below_floor": None,
            "raised": False,
            "found": None,
            "found_db": None,
            "error": None,
        }
        try:
            control = self.reader.read(spec.numid)
        except MixerError as exc:
            record["error"] = str(exc)
            return record
        except Exception as exc:  # noqa: BLE001 -- a reader fault is a string
            record["error"] = f"{type(exc).__name__}: {exc}"
            return record
        self._fill(record, control)
        if control.name != spec.name:
            # A NUMID IS AN ADDRESS, NOT AN IDENTITY, and this is not
            # hypothetical: on gx10-1, `amixer -c 0 cget numid=10` exits 0 and
            # returns `'IEC958 Playback Default'` -- card 0 there is the HDMI
            # audio (read 2026-09-17). If a firmware update, a second card or
            # a different enumeration order moved the Reachy's controls, a
            # floor applied by numid alone would write to whatever now sits at
            # that address. So the name is checked before the value is judged
            # and long before anything is set, and a mismatch is a FAULT -- the
            # card's gains are then unknown, which is the state this service
            # exists to make loud.
            record["error"] = (
                f"numid={spec.numid} is {control.name!r} on card "
                f"{self.cfg.card}, not {spec.name!r}: the control this floor "
                f"is for is not at that address, so nothing was read or set"
            )
            return record
        record["floor_db"] = control.db(spec.floor)
        record["below_floor"] = control.value < spec.floor
        if not record["below_floor"]:
            return record
        record["found"] = list(control.values)
        record["found_db"] = control.db()
        try:
            after = self.reader.write(control, spec.floor)
        except MixerError as exc:
            record["error"] = str(exc)
            return record
        except Exception as exc:  # noqa: BLE001
            record["error"] = f"{type(exc).__name__}: {exc}"
            return record
        self._fill(record, after)
        if after.value < spec.floor:
            # The raise was attempted, the card took the call, and the
            # read-back still says low. That is a FAULT and not a success with
            # a footnote.
            record["error"] = (
                f"raise to {spec.floor} did not take: numid={spec.numid} still "
                f"reads {list(after.values)}"
            )
            return record
        record["raised"] = True
        return record

    @staticmethod
    def _fill(record: dict[str, Any], control: Control) -> None:
        record["source"] = control.source
        record["values"] = list(control.values)
        record["db"] = control.db()
        record["min"] = control.min_value
        record["max"] = control.max_value
        if not record["name"]:  # pragma: no cover -- the spec always names it
            record["name"] = control.name

    # --- the surface ------------------------------------------------------

    def state(self) -> str:
        """`unknown` | `disabled` | `ok` | `fault`. `eyes.state`'s vocabulary.

        `unknown` is the value a checker that has not finished looking
        reports: never started, or started and still reading. `disabled` is
        `BODY_MIXER=0` -- looked at nothing, on purpose. `fault` is any
        control that could not be read, or a raise that was attempted and did
        not take; the robot's ears or mouth are then at a level nobody knows,
        which is the whole fault this service exists to make visible.
        """
        if not self.cfg.enabled:
            return "disabled"
        with self._lock:
            if not self.finished:
                return "unknown"
            records = list(self.controls.values())
        if not records:  # pragma: no cover -- finished implies at least one
            return "unknown"
        if any(record.get("error") for record in records):
            return "fault"
        return "ok"

    def snapshot(self) -> dict[str, Any]:
        """What a window reads on the local `/status` under `gains`.

        ON THE LOCAL SURFACE ONLY, and deliberately not a field on the frozen
        v2 `status` frame -- `eyes_detail` and `audio_detail`'s argument
        exactly. `health()`'s `audio` field stays what it is: whether a DEVICE
        OPENED. A card that opened at -60 dB is a healthy device at a useless
        level, and collapsing those two facts into one word is how the fault
        stayed invisible for seven hours in the first place.

            curl -s http://192.168.88.2:8765/status | \\
                python3 -c 'import json,sys; print(json.load(sys.stdin)["gains"])'
        """
        with self._lock:
            controls = {key: dict(value) for key, value in self.controls.items()}
            read_at, elapsed_s, finished = self.read_at, self.elapsed_s, self.finished
        payload: dict[str, Any] = {
            "enabled": bool(self.cfg.enabled),
            "state": self.state(),
            "started": self.started,
            "finished": finished,
            "card": self.cfg.card,
            #: THE SOURCE, at the top and again per control. The brief asked
            #: for "the value and its source" and a mechanism name is not a
            #: source: per control this is the exact argv that produced the
            #: reading, so a reader can run it and get the same number.
            "reader": self.cfg.amixer,
            "read_at": read_at,
            "elapsed_s": elapsed_s,
            "faults": sorted(
                f"{key}: {record['error']}"
                for key, record in controls.items()
                if record.get("error")
            ),
            "raised": sorted(
                key for key, record in controls.items() if record.get("raised")
            ),
        }
        if not self.cfg.enabled:
            payload["error"] = (
                "BODY_MIXER is off; the card's gains were not read. Nothing "
                "else reads them either, so their value is unknown."
            )
        payload.update(controls)
        return payload


def _iso_now() -> str:
    """UTC ISO 8601 with milliseconds -- `frames.iso_ms`'s format.

    Local to this module rather than imported from `..frames`, because this
    module is imported by `app.py` before anything else and has no reason to
    reach across the package for four lines.
    """
    import datetime as _dt  # noqa: PLC0415 -- one call, at most twice a start

    return (
        _dt.datetime.now(_dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
