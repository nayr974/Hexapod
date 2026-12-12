"""The shell's configuration, and where it is allowed to come from.

THE ENV FILE IS NAMED, NEVER DERIVED

  results 37 B.1.3 found that the live `.env` at
  `/venvs/apps_venv/lib/python3.12/.env` is at that path by ACCIDENT: the
  deployed app does `Path(__file__).parent.parent.parent` (`config.py:15-16`)
  and that happens to land two directories above `site-packages`. The read's
  own warning is "any package installed into the same venv that copies this
  idiom loads the same file" -- which is true of this package, installed into
  exactly that venv, and it would be true of the NEXT one at a different
  depth for a different file.

  So the path is a literal here (`DEFAULT_ENV_FILE`), overridable by
  `BODY_ENV_FILE`, and the shell logs which file it read and how many keys it
  took. It never walks up from `__file__`.

PROCESS ENVIRONMENT WINS

  Same precedence `python-dotenv`'s `load_dotenv` gives the deployed app: a
  value already in the environment is not overwritten by the file. That is
  what lets the orchestrator run the shell with one value changed, from one
  command line, without editing the robot's `.env` -- and editing the
  robot's `.env` is a change to the robot with a way back to write first.

NO SECRET IS EVER LOGGED OR RETURNED IN A STATUS

  `token` is carried in the config object and masked by `masked_summary()`,
  which is the only thing that goes to the journal or the local surface.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from . import mixer as mixermod

#: results 37 B.1.3, verified on the Pi 2026-09-14: the live file, 12,934
#: bytes, sha256 63cd6722...  Named, not derived (see the module docstring).
DEFAULT_ENV_FILE = "/venvs/apps_venv/lib/python3.12/.env"

#: results 37 B.1.5: free the moment the old app stops, and taking it means
#: perception's `DEFAULT_CAMERA_URL` (`perception/src/perception/ingest_head.py`,
#: `http://192.168.88.2:8765/camera/latest.jpg`) needs no change.
DEFAULT_HTTP_PORT = 8765

#: THE TWO ADDRESSES THE LOCAL SURFACE MAY BIND, AND WHY IT IS NOT `0.0.0.0`.
#:
#: Through slice 4 the shell bound the wildcard, which put `GET /status`,
#: `GET /camera/latest.jpg` -- a live picture of Ryan's room -- and
#: `POST /app/restart-previous`, the one state-changing route and the one that
#: stops this app, on every interface the Pi has, including its WiFi LAN
#: address, with no authentication of any kind. The daemon's own API is
#: unauthenticated too (results 37 B.1.1) and that is the daemon's choice;
#: this is ours.
#:
#: Both live consumers already use the head link and neither is affected:
#: `PERCEPTION_CAMERA_URL` and `BRAIN_CAMERA_URL` are both
#: `http://192.168.88.2:8765/camera/latest.jpg` in `~/.config/hexapod/*.env`
#: on gx10-1. The head link is a point-to-point cable, so it carries no
#: bearer token: the brain's token is the brain's, and a second secret on a
#: two-ended cable is a key nobody would rotate.
HTTP_LOOPBACK = "127.0.0.1"
#: The Pi's end of the head link (`DESIGN-SUMMARY.md`; it is the address
#: perception and the brain already fetch frames from).
HTTP_HEAD_LINK = "192.168.88.2"
DEFAULT_HTTP_HOSTS = (HTTP_LOOPBACK, HTTP_HEAD_LINK)

#: Refused, not accepted-with-a-warning. `""` is what `bind` treats as the
#: wildcard, `0.0.0.0` is the IPv4 one and `::` the IPv6 one; all three put the
#: camera route on the LAN. A `.env` on the robot that still names one -- and
#: one will, because `BODY_HTTP_HOST=0.0.0.0` was the documented way to do
#: this before today -- must not be able to reopen it silently.
WILDCARD_HOSTS = ("", "0.0.0.0", "::", "0.0.0.0.0.0", "*")


def http_host_fault(host: str) -> str | None:
    """Why this address may not be bound, or `None` if it may be.

    A function and not a set membership, because the REASON is what a
    `/status` fault and a log line need, and because the check has to be
    callable from a test without building a `Config`.
    """
    name = (host or "").strip()
    if name.lower() in WILDCARD_HOSTS:
        return (
            f"{host!r} is a wildcard bind: it would put /camera/latest.jpg "
            f"and POST /app/restart-previous on every interface this Pi has, "
            f"including the LAN, with no authentication. The local surface "
            f"binds {HTTP_LOOPBACK} and {HTTP_HEAD_LINK} only."
        )
    return None


#: results 37 B.1.1: the daemon's own API, unauthenticated, one app at a time.
DEFAULT_DAEMON_BASE = "http://127.0.0.1:8000"

#: The app the way-back route restarts (results 37 B.1.7).
DEFAULT_PREVIOUS_APP = "rrrobot"

#: Keys read from the robot's `.env` as the deployed app spells them
#: (results 37 B.1, `15-env.txt`: REACHYD_URL and REACHYD_TOKEN are keys 1
#: and 2 of the 40 active ones).
ENV_BRAIN_URL = "REACHYD_URL"
ENV_BRAIN_TOKEN = "REACHYD_TOKEN"

#: New in this slice. Contract 2.0: "the body checks ... `brain_id` against
#: the one value its env file names". Unset means the value is logged and
#: reported but not enforced -- see `Config.brain_id`.
ENV_BRAIN_ID = "REACHYD_BRAIN_ID"

#: The OLD app's four camera keys, spelled once each, read only so the shell
#: can SAY what the robot is set to. `docs/rules/body-camera.md` section 11
#: read them from `body/env/robot.env` (results 37 B.1.8, pulled from the Pi
#: 2026-09-14T03:02:50Z, 12,934 bytes, sha256
#: 63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31) and the
#: useful result was which are ABSENT: `RRROBOT_OWN_CAMERA=1` is set,
#: `REACHY_CAMERA_MODE` is commented out on the line above it (so the old app
#: discovers the mode from the daemon's `/api/camera/specs`), and
#: `RRROBOT_LORES_FPS` / `RRROBOT_JPEG_FPS` are not in the file at all, so the
#: robot runs the code defaults 15 and 8.
#:
#: NONE of them is the shell's switch. Section 11's port note: "carry the
#: reading method, not the values ... the one that must not be inherited by
#: accident is `RRROBOT_OWN_CAMERA` -- a shell that owns the camera while the
#: daemon still does is the two-sided switch half-reverted", which section 1
#: names as "a camera nobody owns". The shell's own switch is `BODY_CAMERA`
#: and its own rates are `BODY_CAMERA_LORES_FPS` / `BODY_CAMERA_JPEG_FPS`,
#: whose DEFAULTS are the numbers above -- carried as a starting point with
#: their provenance written down, not read out of the robot at runtime.
ENV_OWN_CAMERA = "RRROBOT_OWN_CAMERA"
ENV_CAMERA_MODE = "REACHY_CAMERA_MODE"
ENV_LORES_FPS = "RRROBOT_LORES_FPS"
ENV_JPEG_FPS = "RRROBOT_JPEG_FPS"
OLD_APP_CAMERA_KEYS: tuple[str, ...] = (
    ENV_OWN_CAMERA,
    ENV_CAMERA_MODE,
    ENV_LORES_FPS,
    ENV_JPEG_FPS,
)


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _as_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _as_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def parse_env_file(path: str | Path) -> dict[str, str]:
    """`KEY=value` lines, `#` comments, optional `export `, quotes stripped.

    Twenty lines instead of `python-dotenv` (which IS in apps_venv, as a
    declared dependency of the deployed rrrobot wheel) because this package
    imports the standard library only and the format is this small. Anything
    it cannot parse is skipped rather than raised on: a malformed line in the
    robot's `.env` must not be the reason the robot has no app.
    """
    out: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        if not key or not (key[0].isalpha() or key[0] == "_"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        out[key] = value
    return out


@dataclass
class Config:
    """Everything the shell reads, with the default it uses when nothing says."""

    # --- the brain link ----------------------------------------------------
    brain_url: str = ""
    token: str = ""
    #: Contract 2.0. None means "no value is named, so nothing is enforced":
    #: the identity offered is logged and put on the local surface, and the
    #: connection is kept. Enforcing an unset value would mean a body that
    #: cannot connect until someone edits the robot's `.env`, which is a
    #: change to the robot inside a measurement window that exists to change
    #: nothing. With a value set, a mismatch closes the socket and sends no
    #: frame, which is what the contract asks for and what the tests exercise.
    brain_id: str | None = None
    #: Contract 2.0 says `hello` is first on every connection. The DEPLOYED
    #: brain does not send it: v2 is not wired into `brain/body/server.py`
    #: yet (results 37 A.6, "v2 becomes live when the v2 server path is wired
    #: and the brain is restarted"). A body that BLOCKED on `hello` would
    #: therefore never talk to today's brain, so the wait is bounded and its
    #: lapse is a logged fact, not a failure.
    hello_timeout_s: float = 5.0

    # --- the local surface -------------------------------------------------
    #: EVERY address the surface binds, in the order it binds them, and NOT a
    #: wildcard -- see `DEFAULT_HTTP_HOSTS`. The first entry is the one whose
    #: bind failure is fatal (`httpapi.serve`); the rest are best-effort and
    #: their absence is a `/status` fault, not a refusal to start.
    http_hosts: tuple[str, ...] = DEFAULT_HTTP_HOSTS
    #: Why the configured hosts were not used, when `BODY_HTTP_HOST` named a
    #: wildcard and the default pair was kept instead. `None` on every healthy
    #: start; on `/status` under `http.config_fault`.
    http_hosts_fault: str | None = None
    http_port: int = DEFAULT_HTTP_PORT
    #: The deployed debug server is `BaseHTTPRequestHandler` at its default
    #: HTTP/1.0, so perception's `HeadFetcher` probes it and settles on
    #: per-frame connections (`perception/ingest_head.py` `_note_connection`).
    #: Defaulting to the same shape keeps Part C.2's link measurement
    #: comparable with results 31 C.5.2 instead of measuring a new connection
    #: mode and a new timestamp at once. Set to 1 to measure keep-alive.
    http_keepalive: bool = False

    # --- the frame source --------------------------------------------------
    #: `none`, `dir:<path>` or `file:<path>`. See `framesource.py`; `none` is
    #: the default and it is the honest one on this robot today (the daemon
    #: runs `--no-media` and owns no camera tee).
    frame_source: str = "none"
    #: A frame older than this makes `status.camera` a fault rather than ok.
    camera_stale_s: float = 3.0

    # --- the camera (brief C.1) --------------------------------------------
    #: `BODY_CAMERA`. ON by default since task 40 B.1, and the reversal is as
    #: much a decision as the OFF was. What the OFF said, and it was true for
    #: as long as it held: gx10-1 has no camera and no `gi`, every test in
    #: this repo runs there, and a shell that owns the camera is a step on
    #: Ryan's robot that gets announced with a way back. Windows 1 to 5 and
    #: task 39's each turned it on by hand, for one window at a time.
    #:
    #: WHAT CHANGED IS NOT THE RISK, IT IS WHAT THIS PROGRAM IS. On
    #: 2026-09-15 Ryan's word made the shell the robot's app BETWEEN windows
    #: rather than a window's (task 40's goal: "the shell stays as the
    #: running app"), and an app that is the robot's app but starts blind is
    #: not a cautious app -- it is one whose sight depends on somebody having
    #: remembered a key. Results 38 F.28 names that fault in the eyes' words:
    #: a board "shows whatever the last app left", so the rule is "set a
    #: known state on start and leave a known state on stop". A camera that
    #: is on unless something says otherwise is that rule applied to sight,
    #: and it is the eyes' precedent B.1 cites.
    #:
    #: The off case did not disappear; it moved to the key, which is now the
    #: direction that matters. `BODY_CAMERA=0` is the kill switch, read
    #: through `pick` so the robot's `.env` can set it -- the mistake window
    #: 1 lost an hour to (results 38 C.3) -- and a box with no camera still
    #: starts: the `gi` import is inside a function in `shell/camera.py`, so
    #: on gx10-1 the service reports `camera: unknown` (contract 3.10's value
    #: for a checker that could not run) and opens nothing. Every test that
    #: cares names the value it wants rather than leaning on this one.
    camera_enabled: bool = True
    #: The shell's own rates. They are now the SAME NUMBER for two DIFFERENT
    #: reasons, which is worth saying because it looks like one fact and is
    #: two.
    #:
    #: `camera_lores_fps` is still the old app's 15, from
    #: `docs/rules/body-camera.md` section 11 -- see `OLD_APP_CAMERA_KEYS`
    #: for the reading and the digest. The RULE is "each branch >= its
    #: consumer, with margin", and 15 is what that rule produced on the old
    #: app.
    #:
    #: `camera_jpeg_fps` is NOT that any more. 8.0 was the old app's code
    #: default, carried as a starting point with its provenance written down;
    #: task 40 B.1 makes it 15.0, which is what task 39's windows actually ran
    #: (`BODY_CAMERA_JPEG_FPS=15` in the robot's `.env`, results 39 G.2's four
    #: `BODY_` lines) and therefore what every figure in results 38, 39 and 40
    #: describes. Setting the default to what the robot already runs is what
    #: lets the key come out of the `.env` as a NO-OP rather than as a change
    #: nobody measured.
    #:
    #: READ THIS BEFORE "FIXING" THE 14 NEXT DOOR. This number and
    #: perception's `PERCEPTION_PULL_HZ` now sit ONE APART in two files, and
    #: neither is a typo, because they are rates of two different things:
    #:
    #:   `BODY_CAMERA_JPEG_FPS` is what the PRODUCER is asked to make.
    #:   `PERCEPTION_PULL_HZ` (14, live since 2026-09-16T06:05:10.353Z) is how
    #:   often the CONSUMER fetches.
    #:
    #: Task 40 Part A's three rows -- 8, 15 and 14 Hz capturing 7.32, 11.11
    #: and 10.77 frames a second (`fresh_hz`) for 1, 58 and 7 overruns per ten
    #: minutes -- are PULL rates, measured over ten minutes each in one
    #: session on one shell (`body` 0.5.1) with the sink pinned at 15
    #: THROUGHOUT. NO ROW OF THAT TABLE MEASURED A 14 FPS SINK. 14 is the
    #: pull because the gate is captured frames a second at overruns near
    #: zero (never the fresh FRACTION, which rewards polling slowly -- results
    #: 40 A.2/A.3), and 14 buys an eighth of 15's overruns for three percent
    #: fewer frames. None of that is an argument about this number.
    #:
    #: WHY THE PRODUCER IS ASKED FOR MORE THAN IT CAN DO. Under full load the
    #: sink was read at 13.0 to 16.4 Hz over 10 s windows, median about 14.4
    #: (results 38 window 4 had 14.70 Hz on an idle shell). Asked for 15 it
    #: delivers ~14.4 and wastes nothing; asked for 14 it would deliver ~13.5
    #: and the consumer at 14 would be polling a source slower than itself,
    #: which is the worst case Part A's own jitter argument names. Erring
    #: above the sustained rate is the right side to err on.
    #:
    #: `shell/camera.py`'s `DEFAULT_JPEG_FPS` is the same 15.0 and
    #: `tests/body/test_shell_camera.py` asserts the two are equal. Five
    #: places agreed on 8 with nothing holding them together and Part A paid
    #: for that once already on 2026-09-16.
    camera_lores_fps: float = 15.0
    camera_jpeg_fps: float = 15.0
    camera_jpeg_quality: int = 65
    #: A branch silent for this long is a fault. See `camera.STALL_S`.
    camera_stall_s: float = 3.0
    #: How long after start a branch may deliver nothing before that is a
    #: fault. The device reopen takes ~29 s after a switch (results 37 C.9).
    camera_first_frame_grace_s: float = 45.0
    #: What the OLD app's `.env` says, read for the log line only. A shell
    #: that owns the camera while `RRROBOT_OWN_CAMERA` is also on is only
    #: safe because the daemon runs one app at a time; saying so out loud is
    #: cheaper than the day it stops being true.
    old_app_camera: dict[str, str] = field(default_factory=dict)

    # --- the neck (brief D) ------------------------------------------------
    #: `BODY_MOTION`. ON by default since task 40 B.1. The OFF default said:
    #: with it on this app COMMANDS THE SERVOS, gx10-1 has no robot, every
    #: test in this repo runs there, and turning it on is a step on Ryan's
    #: robot inside an announced window with a way back. All of that is still
    #: true of the STEP. None of it is still true of the PROGRAM: since
    #: 2026-09-15, on Ryan's word, the shell is the robot's app between
    #: windows and not a window's, and a robot's app whose neck moves only if
    #: somebody remembered a key is exactly the fault results 38 F.28 names
    #: -- the robot's state inherited from whatever ran last, which is what
    #: made Ryan doubt a measurement, correctly. Results 39 F.1 is the same
    #: finding from the other side: motion off leaves the head where the
    #: daemon left it, and a freshly restarted daemon starts limp.
    #:
    #: THE BOX WITH NO ROBOT IS COVERED BY CONSTRUCTION, NOT BY THIS
    #: DEFAULT. `main()` builds the SDK seam through `motion/sdk.py`'s
    #: guarded import and nowhere else; with no seam the shell logs one
    #: ERROR, starts no manager, no tick and no `pose` thread, and leaves
    #: `status.motion` `unknown` (`main.main`'s "why a failed seam does not
    #: exit"). On gx10-1 that is what `BODY_MOTION=1` has always done, and it
    #: is what this default does there now.
    #:
    #: Read through `pick`, so it can be set in the robot's `.env` -- the
    #: mistake window 1 lost an hour to (results 38 C.3) -- and the direction
    #: that matters is now OFF: `BODY_MOTION=0` is the body-side kill switch
    #: `docs/rules/body-motion.md` section 16 asks for on every brain-driven
    #: behaviour.
    motion_enabled: bool = True
    #: `BODY_RIGHT_ANTENNA`. ON by default since brief 966, decision 413
    #: (Ryan, 12-12: "both antennas should run"; the new servos are fitted
    #: and answer): the right antenna is driven like the left, torque on, its
    #: target slot the voices' own. `BODY_RIGHT_ANTENNA=0` in the robot's
    #: `.env` still takes it offline as brief 629b / decision 236 did: the
    #: body releases that motor's torque at start and after a daemon
    #: reconnect and gives it no new target (`motion/sdk.py`
    #: `RIGHT_ANTENNA_HOLD_RAD`). Read through `pick`, `BODY_MOTION`'s reason.
    right_antenna_enabled: bool = True
    #: `BODY_ANTENNAS_PRESENT`. BRIEF 894: whether the antennas are fitted at
    #: all. OFF by default (he runs the robot without them while they are
    #: replaced): no torque release at start or at a reconnect, and no antenna
    #: target in what the body sends; the head is unchanged. This is only the
    #: value the body STARTS with -- the console setting
    #: `body.antennas_present` reaches it as the v2 `antennas` frame (4.17) on
    #: every connect and on every write, and that frame wins from then on.
    antennas_present: bool = False
    #: The `pose` frame's rate. Contract 3.5: 10 Hz AND every completion; the
    #: completion is not a rate and is not configurable.
    pose_period_s: float = 0.1

    #: `BODY_TOUCH`. Contract 3.6's producer (`motion/touch.py`), from Ryan's
    #: 2026-09-25 decision "I want the head tap to mute and unmute". OFF in
    #: code, which is deliberate and not timidity: this is the first body
    #: feature whose whole job is to fire on a physical event nobody has yet
    #: reproduced on this hardware through THIS code, and its failure mode is
    #: the robot muting itself while looking like a robot that is not
    #: listening. It goes on at a deploy Ryan is present for, in one env line,
    #: and `snapshot()` on /status is how that window is read.
    touch_enabled: bool = False

    #: `BODY_TOUCH_HZ`. The daemon publishes feedback at 50 Hz, so polling
    #: faster only re-reads the same cached sample.
    touch_hz: float = 50.0

    # --- the eyes (task 38 window 5) ---------------------------------------
    #: `BODY_EYES`. ON by default, and until task 40 B.1 it was the ONLY
    #: switch in this shell that was -- a decision made against the camera's
    #: and the neck's, on the grounds that those two take exclusive hardware
    #: and change what the robot DOES (the camera owns v4l2, the neck
    #: commands the servos) while the eyes take neither: a CDC-ACM port
    #: nothing else on the robot uses, two LEDs, and on a box with no board
    #: (gx10-1, every developer machine) a controller that disables itself so
    #: the shell is bit-identical to one built without it.
    #:
    #: B.1 did not overturn that argument; it found the argument's other half
    #: had become true of the camera, the neck and the ears as well, once the
    #: shell stopped being a window and became the robot's app. So this is
    #: the PRECEDENT the three now follow rather than the exception to them,
    #: and the sentence below is the whole of it.
    #:
    #: The cost of the other default is the one window 1 already paid: a key
    #: that had to be set correctly, in the right file, for the window to
    #: measure anything (results 38 C.3). Window 5 asks Ryan to judge how
    #: natural the head looks, and black eyes are the confound this exists to
    #: remove -- so the eyes must not depend on a key being remembered.
    #: `BODY_EYES=0` is the body-side kill switch, which
    #: `docs/rules/body-motion.md` section 16 asks for on every brain-driven
    #: behaviour. Read through `pick` for `BODY_CAMERA`'s reason.
    eyes_enabled: bool = True
    #: `auto` resolves the board by USB VID/PID, which survives `ttyACM*`
    #: renumbering; an explicit `/dev/ttyACMx` overrides. The old app's
    #: default and its recorded reason (`RRRobot config.py:173-176`).
    eyes_port: str = "auto"
    #: The resting glow, and the emotion envelope. The old app's numbers
    #: (`RRRobot config.py:177-180`), carried unchanged so window 5 judges the
    #: eyes Ryan already knows rather than a new tuning.
    eyes_idle_rgb: str = "0,65,170"
    eyes_fade_in_s: float = 0.5
    eyes_hold_s: float = 3.0
    eyes_decay_s: float = 5.0
    #: TASK 356: the overheard shade, raw. Empty is the default (the midpoint
    #: of the idle colour and white; 0.9 of the base INTENSITY); the
    #: controller parses both once at start and a bad value falls back with
    #: one log line.
    eyes_overheard_rgb: str = ""
    eyes_overheard_intensity_scale: str = ""

    # --- the ears and the voice (task 39 Part D) ---------------------------
    #: `BODY_AUDIO`. ON by default since task 40 B.1, and of the three
    #: switches this is the one whose OFF argument was strongest: with it on
    #: this app OPENS THE MICROPHONE AND STREAMS THE ROOM to the gateway.
    #: That is still exactly what it does. What changed is that it is now the
    #: POINT: since 2026-09-15 the shell is the robot's app between windows,
    #: the robot that hears and answers is the robot Ryan has been judging
    #: since task 39 Part F, and an app that goes deaf unless somebody
    #: remembered a key is results 38 F.28's fault wearing a third hat -- a
    #: robot whose senses depend on what ran before it. `BODY_AUDIO` was the
    #: key that had to be set correctly, in the right file, for a window to
    #: measure anything (results 38 C.3); a default is what stops that being
    #: true of every restart.
    #:
    #: TWO THINGS KEEP THIS FROM BEING A DEFAULT THAT HIDES. The microphone
    #: is teardown step ONE, ahead of every frame and every socket, because
    #: "the microphone is the most privacy-carrying thing this app owns and a
    #: stop should close it at the first opportunity" (`app.TEARDOWN_BOUNDS_S`);
    #: and `BODY_AUDIO=0` is the kill switch, read through `pick` for
    #: `BODY_CAMERA`'s reason -- the daemon starts the app with its own
    #: environment, so a key readable only from `os.environ` could not be set
    #: on the robot at all (results 38 C.3). The console's mute is the other
    #: half and is not this key: `MuteGate.send` honours the flag and
    #: `silent_s` on the brain's `/health` is the discriminator between a
    #: muted microphone and a quiet room (results 39 D.5).
    #:
    #: gx10-1 has no sound card and no `sounddevice`. There the service is
    #: built, opens nothing and reports `audio: unknown` -- contract 3.10's
    #: value for a checker that could not run -- which is the guarantee that
    #: makes this default safe in the place every test in this repo runs.
    audio_enabled: bool = True
    #: Where the gateway's duplex realtime socket is. The deployed app spells
    #: these two keys exactly this way (`RRRobot config.py:28-29`), so a robot
    #: whose `.env` already has them needs no edit.
    voice_url: str = ""
    voice_token: str = ""
    #: The ALSA aliases, NAMED and not hard-coded. `.asoundrc` is written by
    #: the SDK (`reachy_mini.media.audio_utils.write_asoundrc_to_home`) and
    #: patched out of band by `robot/tools/patch_asoundrc.py`; if a hardware
    #: revision renames them, this is the edit, not a code change
    #: (`docs/rules/body-audio.md` section 2, and `io.py:42-44`'s own note).
    #: NO DEPTH IS CLAIMED HERE, DELIBERATELY, and the pointer is the whole of
    #: what this needs (body 0.8.3, 2026-09-24): three docstrings in `audio.py`
    #: claimed the patch gives a 256 ms playback buffer and the running app
    #: reads 0.064 s (`/status`, `audio_detail.backend.output_latency_s`,
    #: 2026-09-24T00:0xZ). `PortAudioBackend`'s docstring carries the
    #: correction and says what it does and does not settle about whether the
    #: patch is applied at all. A number added to this comment would be a
    #: fourth copy of a figure that was wrong in three places.
    mic_device: str = "reachymini_audio_src"
    speaker_device: str = "reachymini_audio_sink"
    #: 16 kHz both ways: the gateway's VAD and STT engine are hard-wired to it
    #: (voice protocol v1 2.1) and the robot's sink runs at it. The gateway
    #: SYNTHESISES at 24 kHz and says so on `audio.start`, which is read off
    #: the frame, never from here.
    mic_rate: int = 16000
    speaker_rate: int = 16000
    #: 512 samples = 32 ms = one Silero window (`io.py:48-51`).
    audio_blocksize: int = 512
    #: Whether to look for the microphone array's bearing at all. On, because
    #: "recorded as absent if not" (Part D.7) needs the look to happen.
    doa_enabled: bool = True

    # --- the sound card's own gains (task 40 Part B3) -----------------------
    #: Whether to read -- and floor -- the card's two mixer controls at start.
    #: ON by default, and the key that must work on the robot is therefore the
    #: OFF switch, exactly as `BODY_AUDIO`'s is. `BODY_MIXER=0` leaves the
    #: gains unread and says so on `/status` rather than reporting a zero.
    #:
    #: On gx10-1 there is no sound card and `amixer` may not exist at all;
    #: there the service reports `state: "fault"` with the reason, which is
    #: the honest reading -- nothing here can know what the robot's card is
    #: set to -- and nothing about the shell's start or its surface changes.
    mixer_enabled: bool = True
    mixer_card: int = mixermod.CARD
    mixer_amixer: str = mixermod.AMIXER
    mixer_timeout_s: float = mixermod.CALL_TIMEOUT_S
    #: The two floors. See `shell/mixer.py`'s `CAPTURE_FLOOR` (chosen from
    #: measurement) and `PLAYBACK_FLOOR` (chosen from judgement); each carries
    #: its whole argument at its own constant. They are config keys so that
    #: changing a floor is an `.env` line and not a redeploy -- which is the
    #: half of "a floor, not a value" that keeps Ryan's dial his.
    capture_gain_floor: int = mixermod.CAPTURE_FLOOR
    playback_gain_floor: int = mixermod.PLAYBACK_FLOOR

    # --- cadence -----------------------------------------------------------
    status_period_s: float = 5.0
    #: How long the link loop sleeps between polls of its inbound queue.
    tick_s: float = 0.1

    # --- the way back ------------------------------------------------------
    daemon_base: str = DEFAULT_DAEMON_BASE
    previous_app: str = DEFAULT_PREVIOUS_APP

    # --- logging -----------------------------------------------------------
    syslog_identifier: str = "hexapod-body"
    journal_socket: str = "/run/systemd/journal/socket"
    log_level: str = "INFO"

    # --- provenance --------------------------------------------------------
    env_file: str | None = None
    env_keys_read: int = 0
    #: Keys this config actually took from the file, names only.
    env_keys_used: tuple[str, ...] = field(default_factory=tuple)

    def masked_summary(self) -> dict[str, object]:
        """What may be logged. The token is a length, never a value."""
        return {
            "brain_url": self.brain_url or None,
            "token_len": len(self.token),
            "brain_id_expected": self.brain_id,
            "http": f"{','.join(self.http_hosts)}:{self.http_port}",
            "http_hosts": list(self.http_hosts),
            "http_hosts_fault": self.http_hosts_fault,
            "http_keepalive": self.http_keepalive,
            "frame_source": self.frame_source,
            "camera_enabled": self.camera_enabled,
            "motion_enabled": self.motion_enabled,
            "right_antenna_enabled": self.right_antenna_enabled,
            "antennas_present": self.antennas_present,
            "eyes_enabled": self.eyes_enabled,
            "audio_enabled": self.audio_enabled,
            "touch_enabled": self.touch_enabled,
            # The CONFIGURED rate, beside the flag. `touch_enabled` says the
            # loop is on and not how fast, and the ACHIEVED rate is already
            # readable from `touch_out.poll_s` -- so publishing this one makes
            # the pair comparable and "touch is on" stop meaning "touch is on at
            # the rate we meant". Configured against achieved, which is the only
            # form in which either number says whether the loop is keeping up.
            "touch_hz": self.touch_hz,
            # The URL, never the token. `voice_token_len` is the same masking
            # the brain token gets: enough to tell "unset" from "set to
            # something" without putting a secret in the journal.
            "voice_url": self.voice_url or None,
            "voice_token_len": len(self.voice_token),
            "mic_device": self.mic_device,
            "speaker_device": self.speaker_device,
            "mixer_enabled": self.mixer_enabled,
            "mixer_card": self.mixer_card,
            "capture_gain_floor": self.capture_gain_floor,
            "playback_gain_floor": self.playback_gain_floor,
            "eyes_port": self.eyes_port,
            "camera_lores_fps": self.camera_lores_fps,
            "camera_jpeg_fps": self.camera_jpeg_fps,
            "old_app_camera": dict(self.old_app_camera),
            "status_period_s": self.status_period_s,
            "daemon_base": self.daemon_base,
            "previous_app": self.previous_app,
            "syslog_identifier": self.syslog_identifier,
            "env_file": self.env_file,
            "env_keys_read": self.env_keys_read,
            "env_keys_used": list(self.env_keys_used),
        }


def load(environ: dict[str, str] | None = None, *, env_file: str | None = None) -> Config:
    """Build a `Config` from the process environment plus the robot's `.env`.

    `environ` and `env_file` are injectable so every branch of this is
    testable off-robot with no file on this box named like the Pi's.
    """
    environ = dict(os.environ if environ is None else environ)
    path = env_file or environ.get("BODY_ENV_FILE") or DEFAULT_ENV_FILE
    file_values = parse_env_file(path)

    used: list[str] = []

    def pick(key: str) -> str | None:
        """Process environment first, then the file -- `load_dotenv`'s order."""
        if environ.get(key):
            return environ[key]
        if file_values.get(key):
            used.append(key)
            return file_values[key]
        return None

    cfg = Config()
    cfg.env_file = path if file_values else None
    cfg.env_keys_read = len(file_values)

    cfg.brain_url = pick(ENV_BRAIN_URL) or (pick("BODY_BRAIN_URL") or "")
    cfg.token = pick(ENV_BRAIN_TOKEN) or (pick("BODY_BRAIN_TOKEN") or "")
    cfg.brain_id = pick(ENV_BRAIN_ID) or pick("BODY_BRAIN_ID") or None

    cfg.hello_timeout_s = _as_float(pick("BODY_HELLO_TIMEOUT_S"), cfg.hello_timeout_s)
    # A COMMA-SEPARATED LIST, and a wildcard in it is REFUSED rather than
    # bound. The key keeps its old name because a robot `.env` may already
    # carry it, and the one value that `.env` is most likely to carry is
    # exactly the one that must no longer work.
    hosts = pick("BODY_HTTP_HOST")
    if hosts:
        wanted = tuple(part.strip() for part in hosts.split(",") if part.strip())
        faults = [f for f in (http_host_fault(h) for h in wanted) if f]
        if faults or not wanted:
            cfg.http_hosts_fault = (
                "; ".join(faults)
                or f"BODY_HTTP_HOST={hosts!r} named no address"
            ) + f" -- keeping the default {list(cfg.http_hosts)}"
        else:
            cfg.http_hosts = wanted
    cfg.http_port = _as_int(pick("BODY_HTTP_PORT"), cfg.http_port)
    cfg.http_keepalive = _as_bool(pick("BODY_HTTP_KEEPALIVE"), cfg.http_keepalive)
    cfg.frame_source = pick("BODY_FRAME_SOURCE") or cfg.frame_source
    cfg.camera_stale_s = _as_float(pick("BODY_CAMERA_STALE_S"), cfg.camera_stale_s)
    # THROUGH `pick`, NOT `environ.get`: the daemon starts the app with its OWN
    # environment, so a BODY_* key read only from the process environment cannot
    # be set on the robot at all -- the robot's config travels in the `.env` file
    # (that is how REACHYD_URL and REACHYD_TOKEN arrive). Found on 2026-09-14
    # while preparing window 1: the camera could not have been switched on.
    # Process environment still wins, so a hand-run shell overrides the file.
    cfg.camera_enabled = _as_bool(pick("BODY_CAMERA"), cfg.camera_enabled)
    cfg.camera_lores_fps = _as_float(
        pick("BODY_CAMERA_LORES_FPS"), cfg.camera_lores_fps
    )
    cfg.camera_jpeg_fps = _as_float(
        pick("BODY_CAMERA_JPEG_FPS"), cfg.camera_jpeg_fps
    )
    cfg.camera_jpeg_quality = _as_int(
        pick("BODY_CAMERA_JPEG_QUALITY"), cfg.camera_jpeg_quality
    )
    cfg.camera_stall_s = _as_float(pick("BODY_CAMERA_STALL_S"), cfg.camera_stall_s)
    cfg.camera_first_frame_grace_s = _as_float(
        pick("BODY_CAMERA_FIRST_FRAME_GRACE_S"), cfg.camera_first_frame_grace_s
    )
    # Read, never obeyed: the four keys are the OLD app's, and the shell's
    # switch is `BODY_CAMERA`. A key absent from the file is absent here too,
    # so "the robot does not set it" and "the robot sets it to empty" do not
    # collapse into the same thing.
    cfg.old_app_camera = {
        key: file_values[key] for key in OLD_APP_CAMERA_KEYS if key in file_values
    }
    # `pick`, for `BODY_CAMERA`'s reason: the daemon does not pass the
    # process environment, so a motion switch readable only from `os.environ`
    # could not be set on the robot at all.
    cfg.motion_enabled = _as_bool(pick("BODY_MOTION"), cfg.motion_enabled)
    cfg.right_antenna_enabled = _as_bool(
        pick("BODY_RIGHT_ANTENNA"), cfg.right_antenna_enabled
    )
    cfg.antennas_present = _as_bool(
        pick("BODY_ANTENNAS_PRESENT"), cfg.antennas_present
    )
    cfg.touch_enabled = _as_bool(pick("BODY_TOUCH"), cfg.touch_enabled)
    cfg.touch_hz = _as_float(pick("BODY_TOUCH_HZ"), cfg.touch_hz)
    cfg.pose_period_s = _as_float(
        pick("BODY_POSE_PERIOD_S"), cfg.pose_period_s
    )
    # `pick` again, and for the same reason: the daemon starts the app with
    # its OWN environment, so a BODY_* key read only from `os.environ` cannot
    # be set on the robot at all. This one defaults ON, so the key that must
    # work is the OFF switch -- which is the direction that matters. Since
    # task 40 B.1 that is true of every switch in this function.
    cfg.eyes_enabled = _as_bool(pick("BODY_EYES"), cfg.eyes_enabled)
    cfg.eyes_port = pick("BODY_EYES_PORT") or cfg.eyes_port
    cfg.eyes_idle_rgb = pick("BODY_EYES_IDLE_RGB") or cfg.eyes_idle_rgb
    cfg.eyes_fade_in_s = _as_float(pick("BODY_EYES_FADE_IN_S"), cfg.eyes_fade_in_s)
    cfg.eyes_hold_s = _as_float(pick("BODY_EYES_HOLD_S"), cfg.eyes_hold_s)
    cfg.eyes_decay_s = _as_float(pick("BODY_EYES_DECAY_S"), cfg.eyes_decay_s)
    cfg.eyes_overheard_rgb = pick("BODY_EYES_OVERHEARD_RGB") or cfg.eyes_overheard_rgb
    cfg.eyes_overheard_intensity_scale = (
        pick("BODY_EYES_OVERHEARD_INTENSITY_SCALE") or cfg.eyes_overheard_intensity_scale
    )
    # `pick` for `BODY_CAMERA`'s reason. The direction that matters here is
    # now OFF: since task 40 B.1 the shell ships with audio ON, so the key
    # that must work on the robot is `BODY_AUDIO=0`, the one that closes the
    # microphone without a redeploy.
    cfg.audio_enabled = _as_bool(pick("BODY_AUDIO"), cfg.audio_enabled)
    # The deployed app's own spellings first, then a BODY_-prefixed override,
    # exactly as `REACHYD_URL` / `BODY_BRAIN_URL` pair above -- so a robot
    # whose `.env` already points at the gateway needs no edit, and a window
    # can still point one run somewhere else from a command line.
    cfg.voice_url = pick("CORTEX_WS_URL") or pick("BODY_VOICE_URL") or ""
    cfg.voice_token = pick("CORTEX_AUTH_TOKEN") or pick("BODY_VOICE_TOKEN") or ""
    cfg.mic_device = pick("BODY_MIC_DEVICE") or cfg.mic_device
    cfg.speaker_device = pick("BODY_SPEAKER_DEVICE") or cfg.speaker_device
    cfg.mic_rate = _as_int(pick("BODY_MIC_RATE"), cfg.mic_rate)
    cfg.speaker_rate = _as_int(pick("BODY_SPEAKER_RATE"), cfg.speaker_rate)
    cfg.audio_blocksize = _as_int(pick("BODY_AUDIO_BLOCKSIZE"), cfg.audio_blocksize)
    cfg.doa_enabled = _as_bool(pick("BODY_DOA"), cfg.doa_enabled)
    # `pick` for `BODY_CAMERA`'s reason, and the direction that matters is
    # OFF: this ships on, so the key that must work on the robot is
    # `BODY_MIXER=0`.
    cfg.mixer_enabled = _as_bool(pick("BODY_MIXER"), cfg.mixer_enabled)
    cfg.mixer_card = _as_int(pick("BODY_MIXER_CARD"), cfg.mixer_card)
    cfg.mixer_amixer = pick("BODY_AMIXER") or cfg.mixer_amixer
    cfg.mixer_timeout_s = _as_float(
        pick("BODY_MIXER_TIMEOUT_S"), cfg.mixer_timeout_s
    )
    cfg.capture_gain_floor = _as_int(
        pick("BODY_CAPTURE_GAIN_FLOOR"), cfg.capture_gain_floor
    )
    cfg.playback_gain_floor = _as_int(
        pick("BODY_PLAYBACK_GAIN_FLOOR"), cfg.playback_gain_floor
    )
    cfg.status_period_s = _as_float(pick("BODY_STATUS_PERIOD_S"), cfg.status_period_s)
    cfg.tick_s = _as_float(pick("BODY_TICK_S"), cfg.tick_s)
    cfg.daemon_base = pick("BODY_DAEMON_BASE") or cfg.daemon_base
    cfg.previous_app = pick("BODY_PREVIOUS_APP") or cfg.previous_app
    cfg.syslog_identifier = pick("BODY_SYSLOG_IDENTIFIER") or cfg.syslog_identifier
    cfg.journal_socket = pick("BODY_JOURNAL_SOCKET") or cfg.journal_socket
    cfg.log_level = (pick("BODY_LOG_LEVEL") or cfg.log_level).upper()
    cfg.env_keys_used = tuple(used)
    return cfg
