"""Task 40 Part B3: the sound card's two gains, read at start and floored.

WHAT THIS FILE HAS TO PROVE, AND WHY EACH ONE IS HERE

  1. THE PARSE IS AGAINST THE REAL CARD'S OUTPUT. Every fixture below is the
     literal text `amixer -c 0 cget` printed on the Pi at
     2026-09-17T08:54:05+01:00 = 07:54:05Z, not a shape invented here. A
     parser tested only against its own idea of the format is a parser that
     will read the robot wrong on the one night it matters -- which is the
     fault family this slice keeps finding.
  2. THE FLOOR IS A FLOOR, NOT A VALUE. Below it the control is raised and
     the raise is reported with what it found; at or above it NOTHING IS
     WRITTEN. The second half is the one with teeth: "a restart is a publish"
     in this project, and a shell that slammed a value would overwrite Ryan's
     dial on every restart. So there is a test that asserts no `cset` is
     issued, and it is seen to fail.
  3. FAIL-SOFT, EVERY WAY IT CAN FAIL, SEEN. No `amixer` on PATH, a non-zero
     exit, a call that never returns, output that will not parse, and a raise
     the card silently refuses. Each is a different string on `/status`, each
     is `state: "fault"`, and none of them stops the shell starting or
     serving.
  4. THE WIRING EXISTS. A service nobody started, or a `/status` block nobody
     filled, is the reader-with-no-writer fault asserted in prose. The block
     is asserted against an assembled `BodyShell` over its own HTTP surface.

NO MIXER IS WRITTEN ANYWHERE IN THIS FILE, and the robot is not contacted.
Every test drives `GainService` through its injected reader seam with a fake
that records the exact argv. What that CANNOT test is whether the card takes
a `cset` from this user -- that is a window on the robot and is recorded as
untested in `shell/mixer.py`.

SEEN TO FAIL. Each assertion here that could pass vacuously is run once
against input that must fail it, in the test named `..._is_seen_to_fail...`
beside it, rather than trusted because it is green.
"""

from __future__ import annotations

import http.client
import json

import pytest
from body.shell import config as configmod
from body.shell import mixer as mixermod
from body.shell.app import BodyShell

# ==========================================================================
# The fixtures: what the Pi actually printed, 2026-09-17T07:54:05Z
# ==========================================================================

CAPTURE_AT_MAX = """numid=10,iface=MIXER,name='Headset Capture Volume'
  ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
  : values=60,60
  | dBminmax-min=-60.00dB,max=0.00dB
"""

PLAYBACK_AT_MAX = """numid=5,iface=MIXER,name='PCM Playback Volume'
  ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
  : values=60,60
  | dBminmax-min=-60.00dB,max=0.00dB
"""

#: THE FAULT OF 2026-09-15T20:44:27Z: the capture control at the bottom of
#: its range. Not an attenuation -- `values=0` is `min`.
CAPTURE_AT_ZERO = CAPTURE_AT_MAX.replace(": values=60,60", ": values=0,0")

#: THE OTHER INSTANCE, 2026-09-15T20:44:25Z, two seconds earlier: 47 of 60 =
#: -13.00 dB, which Ryan heard as "quieter than before" two days later.
PLAYBACK_AT_47 = PLAYBACK_AT_MAX.replace(": values=60,60", ": values=47,47")


class FakeAmixer:
    """An `amixer` stand-in that records argv and can be broken.

    `state` is the card: numid -> the `cget` text it prints. A `cset` edits
    that text, so the service's read-back sees what a real card would --
    unless `refuse` names the numid, in which case the `cset` succeeds and
    changes nothing, which is the one failure a setter that trusted its own
    echo would call a success.
    """

    def __init__(self, state: dict[int, str], *, refuse: set[int] | None = None,
                 error: Exception | None = None) -> None:
        self.state = dict(state)
        self.refuse = set(refuse or ())
        self.error = error
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str]) -> str:
        self.calls.append(list(argv))
        if self.error is not None:
            raise self.error
        verb = argv[3]
        numid = int(argv[4].split("=", 1)[1])
        if verb == "cget":
            return self.state[numid]
        if verb == "cset":
            if numid not in self.refuse:
                value = argv[5].split(",")[0]
                text = self.state[numid]
                line = [ln for ln in text.splitlines() if ln.strip().startswith(":")][0]
                channels = len(line.split("values=")[1].split(","))
                self.state[numid] = text.replace(
                    line, "  : values=" + ",".join([value] * channels)
                )
            return self.state[numid]
        raise AssertionError(f"unexpected amixer verb {verb!r}")  # pragma: no cover

    @property
    def csets(self) -> list[list[str]]:
        return [argv for argv in self.calls if argv[3] == "cset"]


def service(fake, **kw) -> mixermod.GainService:
    cfg = mixermod.GainConfig(**kw)
    return mixermod.GainService(
        cfg, reader=mixermod.AmixerReader(cfg.card, amixer=cfg.amixer, run=fake)
    )


def run(fake, **kw) -> mixermod.GainService:
    svc = service(fake, **kw)
    svc.start()
    svc.join(5.0)
    assert svc.finished, "the gain worker did not finish inside 5 s"
    return svc


def both_at_max() -> FakeAmixer:
    return FakeAmixer({10: CAPTURE_AT_MAX, 5: PLAYBACK_AT_MAX})


# ==========================================================================
# 1. The parse, against the card's own output
# ==========================================================================


def test_the_parse_reads_the_cards_own_cget_output() -> None:
    control = mixermod.parse_cget(CAPTURE_AT_MAX, numid=10, source="cmd")
    assert control.name == "Headset Capture Volume"
    assert control.values == (60, 60)
    assert (control.min_value, control.max_value) == (0, 60)
    assert (control.db_min, control.db_max) == (-60.0, 0.0)
    assert control.db() == 0.0


def test_the_db_mapping_reproduces_the_two_values_the_pi_reported() -> None:
    """-13.00 dB at 47 and -60.00 dB at 0, which is what the card printed.

    These are not arithmetic this file invented: 47 of 60 is the playback
    value the Pi reported as `[78%] [-13.00dB]` on 2026-09-17T07:41Z, and 0 is
    what the capture control read as `[0%] [-60.00dB]` on 2026-09-16.
    """
    playback = mixermod.parse_cget(PLAYBACK_AT_47, numid=5)
    assert playback.db() == -13.0
    capture = mixermod.parse_cget(CAPTURE_AT_ZERO, numid=10)
    assert capture.db() == -60.0


def test_the_other_alsa_db_spelling_is_read_too() -> None:
    """ALSA prints `dBscale-min=...,step=...` for some controls. Same answer."""
    text = PLAYBACK_AT_47.replace(
        "| dBminmax-min=-60.00dB,max=0.00dB",
        "| dBscale-min=-60.00dB,step=1.00dB,mute=0",
    )
    assert mixermod.parse_cget(text, numid=5).db() == -13.0


def test_a_control_with_no_db_information_reports_none_and_not_zero() -> None:
    """An absent measurement is absent. A 0.0 dB here would be a claim."""
    text = "\n".join(
        line for line in CAPTURE_AT_MAX.splitlines() if not line.strip().startswith("|")
    )
    control = mixermod.parse_cget(text, numid=10)
    assert control.db_min is None and control.db() is None
    assert control.values == (60, 60)


def test_output_that_will_not_parse_raises_rather_than_inventing_a_value() -> None:
    with pytest.raises(mixermod.MixerError) as caught:
        mixermod.parse_cget("numid=10,iface=MIXER,name='x'\n", numid=10)
    assert "could not parse numid=10" in str(caught.value)


def test_a_values_line_that_disagrees_with_the_channel_count_is_refused() -> None:
    """A floor applied to a misread control is worse than no floor at all."""
    text = CAPTURE_AT_MAX.replace(": values=60,60", ": values=60")
    with pytest.raises(mixermod.MixerError) as caught:
        mixermod.parse_cget(text, numid=10)
    assert "declares 2 channels and reported 1" in str(caught.value)


def test_the_quiet_channel_is_the_one_the_floor_asks_about() -> None:
    """One channel down is still a microphone that is half off."""
    text = CAPTURE_AT_MAX.replace(": values=60,60", ": values=60,0")
    assert mixermod.parse_cget(text, numid=10).value == 0


# ==========================================================================
# 2. The floor is a floor, not a value
# ==========================================================================


def test_a_capture_control_at_the_floor_is_read_reported_and_left_alone() -> None:
    fake = both_at_max()
    svc = run(fake)
    snap = svc.snapshot()
    assert snap["state"] == "ok"
    assert snap["capture"]["values"] == [60, 60]
    assert snap["capture"]["db"] == 0.0
    assert snap["capture"]["below_floor"] is False
    assert snap["capture"]["raised"] is False
    assert snap["raised"] == []
    assert fake.csets == [], "nothing at or above its floor may be written"


def test_ryans_dial_is_left_alone_and_that_is_seen_to_fail() -> None:
    """THE HALF WITH TEETH, run against input that must break it.

    A restart is a publish in this project, so a shell that asserted a VALUE
    would overwrite his dial on every restart. The control here sits at 47 of
    60 -- the -13.00 dB he was at on 2026-09-16, above the playback floor of
    0 -- and the assertion is that no `cset` is issued.

    Seen to fail: the SAME service with a playback floor of 60, which is what
    "assert a value" would have been, writes one. If the floor logic ever
    silently became an assert, the second half of this test goes green and
    the first goes red, in one run.
    """
    fake = FakeAmixer({10: CAPTURE_AT_MAX, 5: PLAYBACK_AT_47})
    svc = run(fake)
    assert svc.snapshot()["playback"]["db"] == -13.0
    assert fake.csets == []

    asserting = FakeAmixer({10: CAPTURE_AT_MAX, 5: PLAYBACK_AT_47})
    run(asserting, playback_floor=60)
    assert [argv[4:] for argv in asserting.csets] == [["numid=5", "60,60"]]


def test_the_capture_fault_of_2026_09_15_is_raised_and_reported() -> None:
    """The control at 0 is raised to 60, and BOTH facts are on the surface.

    What it found and what it did are separate fields: a reader six hours
    later needs "it was at -60 dB" as much as "it is at 0 dB now", and one
    boolean cannot carry both.
    """
    fake = FakeAmixer({10: CAPTURE_AT_ZERO, 5: PLAYBACK_AT_MAX})
    svc = run(fake)
    snap = svc.snapshot()
    assert snap["state"] == "ok"
    capture = snap["capture"]
    assert capture["below_floor"] is True
    assert capture["raised"] is True
    assert capture["found"] == [0, 0]
    assert capture["found_db"] == -60.0
    assert capture["values"] == [60, 60]
    assert capture["db"] == 0.0
    assert snap["raised"] == ["capture"]
    assert [argv[4:] for argv in fake.csets] == [["numid=10", "60,60"]]


def test_the_raise_is_seen_to_fail_when_the_control_is_already_at_the_floor() -> None:
    """The same assertions against a card at 60: every one of them flips."""
    svc = run(both_at_max())
    capture = svc.snapshot()["capture"]
    assert capture["below_floor"] is False
    assert capture["raised"] is False
    assert capture["found"] is None and capture["found_db"] is None


def test_a_raise_the_card_silently_refuses_is_a_fault_and_not_a_success() -> None:
    """The read-back is the check. A setter that believed its own echo would
    report `raised: true` over a microphone still at -60 dB."""
    fake = FakeAmixer({10: CAPTURE_AT_ZERO, 5: PLAYBACK_AT_MAX}, refuse={10})
    svc = run(fake)
    snap = svc.snapshot()
    assert snap["state"] == "fault"
    assert snap["capture"]["raised"] is False
    assert "did not take" in snap["capture"]["error"]
    assert snap["capture"]["values"] == [0, 0]
    assert snap["faults"] == [f"capture: {snap['capture']['error']}"]


def test_the_floors_are_the_documented_ones_and_say_which_is_which() -> None:
    """The numbers AND their basis, because a floor is exactly the kind of
    value that acquires authority by being written down."""
    assert mixermod.CAPTURE_FLOOR == 60
    assert mixermod.PLAYBACK_FLOOR == 0
    snap = run(both_at_max()).snapshot()
    assert snap["capture"]["floor"] == 60
    assert snap["capture"]["floor_db"] == 0.0
    assert snap["capture"]["floor_basis"] == "measurement"
    assert snap["playback"]["floor"] == 0
    assert snap["playback"]["floor_basis"] == "judgement"
    # A floor moved from an `.env` is neither of those and must not borrow
    # the label of the one it replaced.
    moved = run(both_at_max(), capture_floor=48).snapshot()
    assert moved["capture"]["floor_basis"] == "configured"


def test_a_floor_read_from_the_env_file_reaches_the_service() -> None:
    """Through `pick`, for `BODY_CAMERA`'s reason: the daemon starts the app
    with its own environment, so a key readable only from `os.environ` could
    not be set on the robot at all."""
    cfg = configmod.load(
        environ={}, env_file=_env(
            "BODY_CAPTURE_GAIN_FLOOR=48\nBODY_PLAYBACK_GAIN_FLOOR=54\n"
        )
    )
    assert (cfg.capture_gain_floor, cfg.playback_gain_floor) == (48, 54)
    assert "BODY_CAPTURE_GAIN_FLOOR" in cfg.env_keys_used


# ==========================================================================
# 3. Fail-soft, every way it can fail
# ==========================================================================


def test_no_amixer_on_path_is_a_fault_with_the_reason_and_not_an_exception() -> None:
    fake = FakeAmixer({}, error=FileNotFoundError("no amixer"))
    svc = run(fake)
    snap = svc.snapshot()
    assert snap["state"] == "fault"
    assert len(snap["faults"]) == 2
    assert snap["capture"]["values"] is None, "no value may be invented"
    assert snap["capture"]["db"] is None


def test_the_real_runner_reports_each_failure_mode_as_a_mixer_error() -> None:
    """The production `run_amixer`, exercised on this box rather than mocked.

    gx10-1 has no Reachy card, so this is the only place the real subprocess
    path runs -- and it is the path the robot takes. CLAUDE.md: the production
    entry point is run once against the target's shape.
    """
    with pytest.raises(mixermod.MixerError) as missing:
        mixermod.run_amixer(["definitely-not-a-binary-4021", "cget"])
    assert "is not on PATH" in str(missing.value)

    with pytest.raises(mixermod.MixerError) as timed_out:
        mixermod.run_amixer(["sleep", "5"], timeout=0.2)
    assert "did not return inside 0.2s" in str(timed_out.value)

    with pytest.raises(mixermod.MixerError) as failed:
        mixermod.run_amixer(["false"])
    assert "exited 1" in str(failed.value)


def test_output_that_will_not_parse_is_a_fault_on_status_and_nothing_worse() -> None:
    fake = FakeAmixer({10: "nonsense\n", 5: PLAYBACK_AT_MAX})
    svc = run(fake)
    snap = svc.snapshot()
    assert snap["state"] == "fault"
    assert "could not parse numid=10" in snap["capture"]["error"]
    # The OTHER control was still read. One broken control is not two.
    assert snap["playback"]["error"] is None
    assert snap["playback"]["values"] == [60, 60]


def test_a_reader_that_raises_something_unexpected_is_still_only_a_string() -> None:
    fake = FakeAmixer({}, error=RuntimeError("boom"))
    svc = run(fake)
    assert svc.snapshot()["capture"]["error"] == "RuntimeError: boom"


def test_the_switch_off_reports_disabled_and_not_a_zero() -> None:
    """"Nobody looked" and "looked and found nothing wrong" are different
    readings, and collapsing them is how this fault stayed invisible."""
    svc = service(both_at_max(), enabled=False)
    svc.start()
    snap = svc.snapshot()
    assert snap["state"] == "disabled"
    assert snap["enabled"] is False
    assert "BODY_MIXER is off" in snap["error"]
    assert "capture" not in snap


def test_a_service_that_has_not_finished_reads_unknown_and_never_ok() -> None:
    """The value a checker that has not finished looking reports."""
    svc = service(both_at_max())
    assert svc.state() == "unknown"
    assert svc.snapshot()["state"] == "unknown"
    assert svc.snapshot()["finished"] is False


# ==========================================================================
# 4. The wiring: the shell builds it, starts it, and serves it
# ==========================================================================


def _env(text: str) -> str:
    import tempfile

    handle = tempfile.NamedTemporaryFile("w", suffix=".env", delete=False)
    handle.write(text)
    handle.close()
    return handle.name


def test_the_shell_serves_the_gains_block_on_its_own_status(tmp_path) -> None:
    """Over the surface, not off the object: a block the HTTP route does not
    carry is a block nobody can read from gx10-1."""
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1",),
        http_port=0,
        camera_enabled=False,
        audio_enabled=False,
        eyes_enabled=False,
        status_period_s=60.0,
        tick_s=0.02,
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    fake = FakeAmixer({10: CAPTURE_AT_ZERO, 5: PLAYBACK_AT_47})
    shell.gains.reader = mixermod.AmixerReader(0, run=fake)
    shell.start()
    try:
        shell.gains.join(5.0)
        port = shell.http_server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/status")
        payload = json.loads(conn.getresponse().read())
        conn.close()
        gains = payload["gains"]
        assert gains["state"] == "ok"
        assert gains["raised"] == ["capture"]
        assert gains["capture"]["found_db"] == -60.0
        assert gains["playback"]["db"] == -13.0
        # THE SOURCE, beside the value: the exact command that produced it.
        assert gains["capture"]["source"] == "amixer -c 0 cget numid=10"
        assert gains["read_at"].endswith("Z")
    finally:
        shell.stop()


def test_the_shell_still_serves_when_every_gain_read_fails(tmp_path) -> None:
    """The robot being loud or quiet is not a reason for it to be dead.

    This is the production default path on gx10-1: there is no Reachy card
    here, so the real `amixer` is what runs and the reads fail for real.
    """
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1",),
        http_port=0,
        camera_enabled=False,
        audio_enabled=False,
        eyes_enabled=False,
        mixer_amixer="definitely-not-a-binary-4021",
        status_period_s=60.0,
        tick_s=0.02,
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    shell.start()
    try:
        shell.gains.join(5.0)
        port = shell.http_server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/healthz")
        assert conn.getresponse().status == 200
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/status")
        payload = json.loads(conn.getresponse().read())
        conn.close()
        assert payload["gains"]["state"] == "fault"
        assert len(payload["gains"]["faults"]) == 2
        # And the gain fault did NOT leak into the frozen health contract.
        assert payload["health"]["audio"] == "unknown"
    finally:
        shell.stop()


def test_the_gain_fault_is_seen_to_fail_when_the_card_answers(tmp_path) -> None:
    """The same shell with a card that answers: `ok`, no faults, no raise."""
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1",),
        http_port=0,
        camera_enabled=False,
        audio_enabled=False,
        eyes_enabled=False,
        status_period_s=60.0,
        tick_s=0.02,
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    shell.gains.reader = mixermod.AmixerReader(0, run=both_at_max())
    shell.start()
    try:
        shell.gains.join(5.0)
        assert shell.snapshot()["gains"]["state"] == "ok"
        assert shell.snapshot()["gains"]["faults"] == []
    finally:
        shell.stop()


def test_the_switch_reads_through_pick_like_every_other_one() -> None:
    cfg = configmod.load(environ={}, env_file=_env("BODY_MIXER=0\n"))
    assert cfg.mixer_enabled is False
    assert "BODY_MIXER" in cfg.env_keys_used
    assert configmod.load(environ={}, env_file="/nope").mixer_enabled is True


# ==========================================================================
# 5. A numid is an address, not an identity
# ==========================================================================

#: WHAT `amixer -c 0 cget numid=10` ACTUALLY RETURNS ON gx10-1, read
#: 2026-09-17: card 0 there is the HDMI audio, the call exits 0, and numid=10
#: is a completely different control. The Reachy's card is not the only card
#: in this project and a numid is not a name.
GX10_NUMID_10 = """numid=10,iface=MIXER,name='IEC958 Playback Default',index=1
  ; type=IEC958,access=rw------,values=1
  : values=[AES0=0x04 AES1=0x00 AES2=0x00 AES3=0x00]
"""


def test_a_numid_holding_another_control_is_a_fault_and_nothing_is_written() -> None:
    """The gx10-1 text above, verbatim. It must not parse into a gain."""
    fake = FakeAmixer({10: GX10_NUMID_10, 5: PLAYBACK_AT_MAX})
    svc = run(fake)
    snap = svc.snapshot()
    assert snap["state"] == "fault"
    assert "could not parse numid=10" in snap["capture"]["error"]
    assert fake.csets == []


def test_a_renamed_control_at_the_right_numid_is_refused_before_any_write() -> None:
    """THE DANGEROUS CASE, which the parse alone does NOT catch.

    A different control that happens to be INTEGER 0..60 at numid=10 parses
    perfectly. Only the NAME separates it from the microphone, and it is
    checked before the value is judged and long before anything is set --
    otherwise the shell would raise a stranger's control to 60.

    Seen to fail: the same card with the right name raises, as test
    `..._raised_and_reported` shows; here the value is identical and the only
    difference is the name.
    """
    impostor = CAPTURE_AT_ZERO.replace(
        "name='Headset Capture Volume'", "name='Mic Boost'"
    )
    fake = FakeAmixer({10: impostor, 5: PLAYBACK_AT_MAX})
    svc = run(fake)
    capture = svc.snapshot()["capture"]
    assert svc.snapshot()["state"] == "fault"
    assert "is 'Mic Boost' on card 0, not 'Headset Capture Volume'" in capture["error"]
    assert capture["raised"] is False
    assert capture["below_floor"] is None, "the value was never judged"
    assert fake.csets == [], "NOTHING may be written to a control we cannot name"
