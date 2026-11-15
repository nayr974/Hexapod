"""BRIEF 493: four small defects left open (personality.md sections 4 and 7, tools).

One test per item, each seen to fail on the pre-493 tree:

(1) the `goals.pass` row's `ts` was the target day's noon, not the clock the
    pass ran at; it now carries the run clock as `at`/`ts` and the day it was
    for as `goals.PASS_DAY_AT_FIELD`.
(2) `tools/brain_env_set.py` refused a value with a comma; it now takes any
    value the env file can hold, quoted as the file needs, and still refuses a
    newline. Temp files only; no value here is secret-shaped.
(3) 473's addressing claim on the head was spent at a flat 180 s; it is now
    released by what ends it (the speech end, his answer, his leaving) and
    otherwise fades as a pressure against the next claimant, 180 s its
    half-life.
(4) the `mint_crops` fault-count test read the allocator state the tests
    before it left; it now seeds its own process.

EVERY DAY IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS). Doubles and temp
files only; nothing touches a box or the live store.
"""

from __future__ import annotations

import datetime as _dt
import os
import pathlib
import subprocess
import sys
from types import SimpleNamespace

import pytest
from brain.app import Brain, load_env_file
from brain.body import gaze_policy
from brain.body.gaze_policy import Explore, Follow, Glance
from brain.body.gaze_relay import CLAIM_ADDRESSING, GazeRelay
from brain.body.hub import Hub
from brain.social.bid import Answerer
from brain.speaking_state import CEILING_S
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch
from mind.nightly import Digest as Context

from mind import goals, reach_out

REPO = pathlib.Path(__file__).resolve().parents[2]
TOOL = REPO / "tools" / "brain_env_set.py"
SESSION = "reachy"
WHO = "id:Ryan"
HOUR = 3600.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _his_turn(store, text: str = "I went to the market for the good bread.") -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": text}, writer="test.493")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


# ------------------------------------------------- (1) the goals.pass row's clock


class _Gateway:
    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        return {"new": [], "update": []}


def test_1_the_GOALS_PASS_row_carries_the_RUN_CLOCK_as_ts_and_its_DAY_as_a_field(
        store, monkeypatch):
    """RED on the pre-493 tree: the row's `at`/`ts` were the target day's noon
    (`ref_epoch`), so a pass run at 03:00 the next morning read as written
    fifteen hours before it ran, and nothing named the day it was for."""
    turn = _his_turn(store)
    at = epoch(turn["ts"])
    day = _dt.date.fromisoformat(reach_out.robot_day(at, DEFAULT_TZ))
    from mind.becoming import ref_epoch

    noon = ref_epoch(day, tz=DEFAULT_TZ)
    ran = noon + 15 * HOUR                       # the 03:00 slot after the day
    monkeypatch.setattr(goals, "run_clock", lambda: ran)
    goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                 gateway=_Gateway(), session_id=SESSION), day)
    rows = [r["json"] for r in store.query("ledger", where={"source": goals.LEDGER_SOURCE},
                                           order="id desc", limit=50)
            if r["json"].get("event") == goals.PASS_EVENT]
    assert rows, "no goals.pass row was written"
    row = rows[0]
    assert epoch(row["ts"]) == pytest.approx(ran, abs=0.01), row
    assert float(row["at"]) == pytest.approx(ran, abs=0.01), row
    assert row["date"] == day.isoformat()
    assert epoch(row[goals.PASS_DAY_AT_FIELD]) == pytest.approx(noon, abs=0.01), row
    #: The consumer: `correspond.gather` reads the pass by the row's writing
    #: (`written=True`), which is the run's clock too -- the window that holds
    #: the run holds the row, and the day's own noon is not what it reads.
    from mind import correspond

    found = correspond._rows(store, *correspond.GOAL_PASS_EVENT, start=ran - HOUR,
                             end=ran + HOUR, written=False)
    assert found, "a reader of the row's own stamp did not find the pass at its run"


# ------------------------------------------------- (2) brain_env_set takes a comma


def _run_tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, check=False)


#: Knob values only (no credential-shaped key), so nothing printed is a secret.
HOLDABLE = (
    "interests,goals,correspond",                 # the 471 once-run, by hand before
    "two words",
    "  padded  ",
    "a#hash;semi",
    "it's here",
    'say "hi"',
    "$HOME/`x`\\y",
    "tab\there",
    "",
)


@pytest.mark.parametrize("value", HOLDABLE)
def test_2_brain_env_set_takes_ANY_VALUE_THE_FILE_HOLDS_and_still_refuses_a_NEWLINE(
        tmp_path, value):
    """RED on the pre-493 tree: `VALUE_RE` refused the comma (and every other
    value but `[A-Za-z0-9._:+/-]{1,64}`). Each value is written as the file
    needs it and READ BACK THE SAME by `brain.app.load_env_file`, the repo's
    reader of the file; the newline is still refused."""
    path = tmp_path / "brain.env"
    path.write_text("BRAIN_PORT=18792\n", encoding="utf-8")
    path.chmod(0o600)
    out = _run_tool("BRAIN_NIGHTLY_ONCE_ONLY", value, "--path", str(path))
    assert out.returncode == 0, (out.returncode, out.stderr)
    assert "reads requested value=yes" in out.stdout
    assert load_env_file(path) == {"BRAIN_PORT": "18792", "BRAIN_NIGHTLY_ONCE_ONLY": value}
    line = path.read_text(encoding="utf-8").splitlines()[-1]
    if value == "interests,goals,correspond":
        assert line == f"BRAIN_NIGHTLY_ONCE_ONLY={value}", "a plain value is written bare"
    #: Replaced in place, the same reading again.
    out = _run_tool("BRAIN_NIGHTLY_ONCE_ONLY", value + "x", "--path", str(path))
    assert out.returncode == 0, (out.returncode, out.stderr)
    assert load_env_file(path)["BRAIN_NIGHTLY_ONCE_ONLY"] == value + "x"
    before = path.read_bytes()
    for bad in ("a,b\nBRAIN_X=1", "a,b\n", "a\rb", "it's $x"):
        out = _run_tool("BRAIN_NIGHTLY_ONCE_ONLY", bad, "--path", str(path))
        assert out.returncode == 3, (repr(bad), out.returncode)
        assert path.read_bytes() == before, repr(bad)


# ------------------------------------------------- (3) the claim fades


class _Clock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def _relay(tmp_path, clock) -> GazeRelay:
    hub = Hub()
    hub.register("reachy", "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=tmp_path / "gaze.json", clock=clock)
    relay.set_policy(Explore(), now=clock())
    return relay


def _claim(relay) -> None:
    assert relay.claim_head(WHO, reason=CLAIM_ADDRESSING, half_life_s=CEILING_S)


def test_3_the_ADDRESSING_CLAIM_has_NO_TIMER_it_FADES_and_ENDS_ON_WHAT_ENDS_IT(
        tmp_path, store):
    """RED on the pre-493 tree: the claim was spent at a flat 180 s
    (`ttl_s=CEILING_S`), so at 181 s the room's explore took the head from
    him; no claimant could bid; his leaving and his answer did nothing."""
    import time

    clock = _Clock(time.time())
    relay = _relay(tmp_path, clock)
    thing = Glance(who=None, dwell_s=2.5, label="shelf", yaw_deg=-60.0)

    # PAST 473's 180 s: pressure 0.5 ** (181 / 180) -- a weak claimant (the
    # room's explore) is still refused; a glance at a thing out-bids it.
    _claim(relay)
    clock.t += CEILING_S + 1.0
    assert relay.set_policy(Explore(), now=clock()) is False
    assert relay.claim is not None
    assert relay.set_policy(thing, now=clock()) is True
    assert relay.claim is None and relay.counters.claim_expired == 1

    # A STRONG WANT CLEARS IT AT ANY TIME; a weaker one at the same instant not.
    _claim(relay)
    clock.t += 10.0
    pressure = relay.claim.pressure(clock())
    assert pressure == pytest.approx(0.5 ** (10.0 / CEILING_S))
    assert relay.set_policy(Follow("id:Someone"), now=clock(), want=pressure - 0.01) is False
    assert relay.set_policy(Follow("id:Someone"), now=clock(), want=pressure + 0.01) is True
    assert relay.claim is None

    # AND IT DECAYS: with nobody bidding, the room's explore is let in once
    # the pressure is below its want (two half-lives), not before.
    _claim(relay)
    clock.t += 2 * CEILING_S - 1.0
    assert relay.set_policy(Explore(), now=clock()) is False
    clock.t += 2.0
    assert relay.set_policy(Explore(), now=clock()) is True

    # HE LEAVES: a `person.leave` naming him since the claim ends it at once.
    left = {"yes": False}
    relay.policy.room_hold = (lambda who, since, at:
                              gaze_policy.ROOM_LEFT if left["yes"] else gaze_policy.ROOM_HOLDS)
    _claim(relay)
    clock.t += 2.0
    assert relay.set_policy(Explore(), now=clock()) is False
    left["yes"] = True
    clock.t += 2.0
    released = relay.counters.claim_released
    assert relay.set_policy(Explore(), now=clock()) is True
    assert relay.claim is None and relay.counters.claim_released == released + 1
    relay.policy.room_hold = None

    # HE ANSWERS: his turn on the live session releases it (`app`'s hook ->
    # `Answerer.note_answered`), and a bench session's turn does not.
    answerer = Answerer(store, None, hub=Hub(), relay=relay, session_id=SESSION,
                        clock=lambda: 5.0)
    _claim(relay)
    answerer._address_run = "run-493"
    brain = SimpleNamespace(social_answerer=answerer, gaze_relay=relay, store=store,
                            config=SimpleNamespace(session_id=SESSION),
                            _answered_loop=SimpleNamespace(
                                call_soon_threadsafe=lambda fn, *a: fn(*a)))
    store.append("turns", {"session_id": "bench-493", "role": "user", "source": "voice",
                           "text": "a bench line"}, writer="test.493")
    assert Brain._addressing_answered(brain, "turns") is False
    assert relay.claim is not None
    _his_turn(store, "Yes, I heard you.")
    assert Brain._addressing_answered(brain, "turns") is True
    assert relay.claim is None


# ------------------------------------------------- (4) the fault count's own state


def test_4_the_MINT_CROPS_FAULT_COUNT_reads_the_same_WHATEVER_RAN_BEFORE_IT(tmp_path):
    """RED on the pre-493 tree: the crop-cost test counted its own process's
    minor faults, so a predecessor that fixed glibc's mmap threshold (here,
    one `mallopt`, the state a library or a `MALLOC_*` variable leaves) made
    every capture a fresh `mmap`: 560 faults a capture against a ceiling of
    10, where alone it reads 0. Run in a child so this process is untouched."""
    code = (
        "import ctypes, pathlib, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "libc = ctypes.CDLL('libc.so.6')\n"
        "assert libc.mallopt(-3, 128 * 1024) == 1  # M_MMAP_THRESHOLD, fixed\n"
        "import test_perception_mint_crops as t\n"
        "t.test_the_crop_costs_the_tick_no_more_than_the_copies_it_promises("
        "pathlib.Path(sys.argv[2]))\n"
        "print('PASSED')\n")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    done = subprocess.run([sys.executable, "-c", code, str(pathlib.Path(__file__).parent),
                           str(tmp_path)], env=env, capture_output=True, text=True,
                          timeout=300, check=False)
    tail = (done.stderr or "")[-600:]
    assert done.returncode == 0 and "PASSED" in done.stdout, tail

