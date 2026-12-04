"""Soma's rules: the transition machine verbatim, the readers re-derived.

`docs/rules/mind-affect.md` section 2 (rules 72-96). Rule ids are named in each
docstring as `[rules N, M]`, and the coverage table in
`docs/results/14-mind-slice-1.md` is built from those markers.

The machine is driven by hand: `run()` feeds a scripted list of readings
through `soma.tick` on a fake clock, ten minutes apart, which is the cadence
`jobs.yaml:41` gives it. Nothing here runs `systemctl`, reads `/proc` or
sleeps; the three live readers get their own tests against the real box, which
are assertions about *shape*, not about this box's current health.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.vitals import Reading

from mind import soma, vitals

TZ = ZoneInfo("America/Vancouver")
TICK = 600.0  # soma ticks every 10 min


def at(hour: int, minute: int = 0, *, day: int = 7) -> float:
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


AT = at(12)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def run(store, script, *, start=AT, step=TICK, quiet=False, vital="disk", others="ok"):
    """Feed one vital a scripted sequence of readings, one tick per entry."""
    out = []
    now = start
    for entry in script:
        reading = entry if isinstance(entry, Reading) else Reading(entry)
        readings = {name: Reading(others) for name in vitals.VITALS}
        readings[vital] = reading
        state = soma.tick(
            store, now,
            inputs=soma.SomaInputs(readings=readings, quiet=quiet),
            intent=soma.Intent(True, start),
        )
        out.append((now, state["vitals"][vital], list(state["beats"])))
        now += step
    return out


# ------------------------------------------------------------- constants


def test_vitals_set_and_order():
    """[rule 72] "The 5 vitals ... No more in v1" (Ryan, 2026-07-03); brief 656
    (decision 257) appends the body's `motion` and brief 655 its motors' `heat`
    and `motor-fault` and its `head-follow`, the five keeping their order."""
    assert vitals.VITALS == ("sight", "room-sense", "mind", "memory-pressure", "disk",
                             "motion", "heat", "motor-fault", "head-follow")


def test_constants():
    """[rules 73, 74, 75, 76, 77, 80, 81, 82, 83, 96] the machine's numbers."""
    assert vitals.SIGHT_DARK_S == 1800
    assert soma.INTENT_OFF_MAX_S == 86400
    #: BRIEF 745 (3): twelve of the room writer's 5 s periods, not rule 75's 360 s.
    assert vitals.ROOM_UNKNOWN_AFTER_S == 60 == 12 * vitals.ROOM_WRITER_PERIOD_S
    assert vitals.ROOM_STALE_S == 1800
    assert (vitals.MIND_SLOW_S, vitals.MIND_TIMEOUT_S) == (5.0, 6.0)
    assert (soma.BAD_TICKS, soma.GOOD_TICKS) == (3, 2)
    assert soma.TICK_GAP_MAX_S == 1500
    assert soma.REBOUND_S == 14400 == soma.REBOUND_HL_S   # BRIEF 486: a half-life
    assert soma.SOMA_STALE_S == 1500
    assert soma.STATE_VERSION == 3


# --------------------------------------------------------------- readers


def test_memory_reader_reports_memfree_and_judges_memavailable(tmp_path):
    """[rule 78] re-derived: `/proc/meminfo`, and the CUDA finding it rests on.

    `docs/results/07-phase2-box-kickoff.md` Finding 2 (third confirmation,
    after task 04 Finding 6 and `bench/05` section 6): "With Tier A and Tier B
    up, `MemFree` is ~1 GiB and `MemAvailable` ~20-27 GiB, and CUDA's free
    figure follows `MemFree`". So `MemFree` is on the row -- it is the number
    that decides whether another CUDA context can be created -- and the
    threshold is on `MemAvailable`, because 1 GiB free is *healthy* here.
    """
    healthy = tmp_path / "healthy"
    healthy.write_text("MemTotal: 127000000 kB\nMemFree: 1000000 kB\nMemAvailable: 20000000 kB\n")
    reading = vitals.read_memory(str(healthy))
    assert reading.status == "ok"
    assert reading.value["mem_free_gb"] == pytest.approx(1.0, abs=0.01)

    tight = tmp_path / "tight"
    tight.write_text("MemFree: 200000 kB\nMemAvailable: 4000000 kB\n")
    assert vitals.read_memory(str(tight)).status == "bad"
    assert vitals.read_memory(str(tmp_path / "missing")).status == "unknown"
    assert vitals.MEM_AVAILABLE_MIN_GB == 8.0


def test_disk_reader_floor_is_a_model(tmp_path):
    """[rule 79] re-derived: 25 GB, not the Mac's 10.

    The largest single file `deploy/models.lock` pins is Tier A's
    `model.safetensors` at 21.0 GiB; a floor under it only fires once
    re-pulling a model has already become impossible.
    """
    assert vitals.DISK_MIN_GB == 25.0
    reading = vitals.read_disk(str(tmp_path))
    assert reading.status in {"ok", "bad"}
    assert isinstance(reading.value, float)
    assert vitals.read_disk("/nonexistent/path/for/soma").status == "unknown"


def test_mind_probe_is_a_read_only_self_probe():
    """[rule 77] re-derived: the four engine units, cached, never started.

    6.4: "the 'mind' vital becomes a self-probe of the brain's own engines".
    The probe is driven with a stub runner here; nothing in this test shells
    out.
    """
    units = ("tier-a-vllm.service", "tier-b-vllm.service",
             "tts-qwen3-vc.service", "stt-nemo-speech.service")
    calls = []

    def runner(unit):
        calls.append(unit)
        return "active" if unit != "tts-qwen3-vc.service" else "failed"

    clock = iter([0.0, 1.0, 100.0])
    probe = vitals.MindProbe(units, runner=runner, clock=lambda: next(clock))
    first = probe()
    assert first.status == "bad"
    assert "tts-qwen3-vc" in first.reason
    assert probe() is first          # cached inside MIND_CACHE_S
    assert len(calls) == 4
    probe()                          # past the cache: probed again
    assert len(calls) == 8

    assert vitals.MindProbe(
        units, runner=lambda unit: None, clock=lambda: 0.0)().status == "unknown"
    assert vitals.MindProbe(
        units, runner=lambda unit: "active", clock=lambda: 0.0)().status == "ok"


def test_the_mind_probe_reads_nothing_by_default_and_so_claims_nothing():
    """TASK 77 PART B: the four units `MIND_UNITS` used to name are not what
    the brain talks to on gx10-1.

    Tier A is the `qwen38-flash` container on `BRAIN_TIER_A_URL`
    (127.0.0.1:18300); Tier B, TTS and STT are on **gx10-2**
    (`BRAIN_TIER_B_URL`, `BRAIN_VOICE_TTS_URL`, `BRAIN_VOICE_STT_URL` all
    name that box -- 192.168.200.2 over the 200G fabric when this was written,
    10.0.0.45 on the LAN since the cable came out on 2026-10-07/08, task 147;
    the keys are named rather than their values because the reason below does
    not depend on the address -- units under `deploy/gx10-2/`). The local units are
    installed, disabled and dead, so the probe returned
    `bad, "unreachable: tier-a-vllm, tier-b-vllm, tts-qwen3-vc,
    stt-nemo-speech"` on every tick from 2026-09-07 to 2026-09-23 and the Self
    block's `Body:` line told the model its thinking was offline on turns the
    engine was serving.

    A probe with nothing to read says `unknown` -- **not** `ok`, which is what
    the loop returned when it was handed an empty tuple, and not `bad`.
    """
    assert vitals.MIND_UNITS == ()
    reading = vitals.MindProbe(clock=lambda: 0.0)()
    assert reading.status == "unknown"
    assert "unreachable" not in reading.reason
    assert reading.reason == "no engine units are probed on this box"


def test_a_vital_the_probe_cannot_read_writes_no_body_line(store):
    """The stale case, end to end: an `unknown` mind vital contributes no
    `line`, so nothing about the engines reaches the model.

    Rule 94: "the Body line exists iff the vital is degraded". Before task 77
    the same tick wrote
    `line = "Part of my thinking is offline (unreachable: ...), a day now."`
    and `brain/context/self_block.py:_body` put it in front of the model.
    """
    reading = vitals.MindProbe(clock=lambda: 0.0)()
    now = AT
    for _ in range(4):
        readings = {name: Reading("ok") for name in vitals.VITALS}
        readings["mind"] = reading
        state = soma.tick(
            store, now,
            inputs=soma.SomaInputs(readings=readings),
            intent=soma.Intent(True, AT),
        )
        now += TICK
    mind_vital = state["vitals"]["mind"]
    assert mind_vital["status"] == "unknown"
    assert mind_vital["line"] is None
    assert not state.get("line")


@pytest.mark.parametrize(
    ("room", "sample_age", "expected", "reason"),
    [
        ({"ts": 0}, 60, "ok", "room sense live"),
        ({"ts": 400}, 60, "bad", "my room stage has written nothing for 7 minutes"),
        ({"ts": 0}, 2000, "bad", "sampling is frozen"),
        # daemon-dead dominates (BRIEF 745 (3): its reason names the stage)
        ({"ts": 400}, 2000, "bad", "my room stage has written nothing for 7 minutes"),
        (None, 60, "unknown", "no room row"),
    ],
)
def test_room_sense(room, sample_age, expected, reason):
    """[rules 75, 76] heartbeat first, sampling second, absence unknown."""
    now = AT
    payload = None if room is None else {"ts": _iso(now - room["ts"])}
    reading = vitals.read_room_sense(payload, now - sample_age, now)
    assert (reading.status, reading.reason) == (expected, reason)


def test_room_sense_without_perception_rows_is_unknown():
    """[rule 76, fail open] no `source = "perception"` rows until Phase 4."""
    reading = vitals.read_room_sense({"ts": _iso(AT)}, None, AT)
    assert reading.status == "unknown"


@pytest.mark.parametrize(
    ("effective_on", "camera_ok", "dark_s", "expected"),
    [
        (False, True, 0, "off"),
        (True, True, 0, "ok"),
        (True, False, 60, "unknown"),
        (True, False, 1900, "bad"),
        (True, None, 1900, "bad"),
    ],
)
def test_sight_bands(effective_on, camera_ok, dark_s, expected):
    """[rule 85] ok is checked before the dark clock, "at the 03:45 kickstart"."""
    room = None if camera_ok is None and dark_s == 0 else {"camera_ok": camera_ok}
    reading = vitals.read_sight(
        room, AT, effective_on=effective_on, anchor_ts=AT - 10 * 3600,
        dark_since=AT - dark_s if dark_s else None,
    )
    assert reading.status == expected


def test_sight_is_unknown_without_a_room_row():
    """[rule 85] "unknown if `room_now` unreadable" -- the Phase 4 fail-open."""
    assert vitals.read_sight(None, AT, effective_on=True, anchor_ts=None,
                             dark_since=None).status == "unknown"


def test_eff_dark_is_bounded_by_the_anchor():
    """[rule 85] `eff_dark = max(0, min(camera_dark_s, now - anchor_ts))`."""
    reading = vitals.read_sight(
        {"camera_ok": False}, AT, effective_on=True, anchor_ts=AT - 100,
        dark_since=AT - 5000)
    assert reading.status == "unknown"      # 100 s of effective dark, not 5000
    assert reading.value == pytest.approx(100.0)


# ---------------------------------------------------------------- intent


def test_effective_intent():
    """[rule 84] absent reads on, a stale off reads on once, the anchor holds.

    "A-F9: a per-tick re-anchor pins EFF_DARK at ~0 forever = the
    silent-blindness class this feature exists to kill".
    """
    absent = soma.effective_intent(None, None, AT)
    assert (absent.effective_on, absent.anchor_ts) == (True, AT)

    seen = {"intended": "on", "anchor_ts": AT - 5000}
    held = soma.effective_intent({"intended": "on", "ts": AT}, seen, AT)
    assert held.anchor_ts == AT - 5000        # not re-anchored

    off = soma.effective_intent({"intended": "off", "ts": AT - 60}, seen, AT)
    assert off.effective_on is False

    stale = soma.effective_intent({"intended": "off", "ts": AT - 90000}, seen, AT)
    assert (stale.effective_on, stale.override) == (True, True)
    # The override is remembered as `intended: on`, so the next stale tick
    # cannot re-anchor: feed the state soma would have written.
    again = soma.effective_intent({"intended": "off", "ts": AT - 90000},
                                  {"intended": "on", "anchor_ts": stale.anchor_ts}, AT + 600)
    assert again.anchor_ts == stale.anchor_ts

    unparseable = soma.effective_intent({"intended": "off"}, seen, AT)
    assert (unparseable.effective_on, unparseable.stale) == (False, True)


# ------------------------------------------------------------ hysteresis


def test_hysteresis_three_in_two_out(store):
    """[rule 80] "≈30 min in / ≈20 min out" at a ten-minute tick."""
    ticks = run(store, ["bad", "bad", "bad", "ok", "ok"])
    assert [row["status"] for _, row, _ in ticks] == [
        "unknown", "unknown", "degraded", "degraded", "ok",
    ]


def test_sight_degrades_immediately(store):
    """[rules 80, 85] sight is the one vital that does not wait three ticks."""
    ticks = run(store, ["bad"], vital="sight")
    assert ticks[0][1]["status"] == "degraded"


def test_unknown_never_advances_streak_good(store):
    """[rule 80] an unknown reading zeroes both streaks and holds."""
    ticks = run(store, ["bad", "bad", "bad", "ok", "unknown", "ok", "ok"])
    statuses = [row["status"] for _, row, _ in ticks]
    assert statuses[2] == "degraded"
    assert statuses[4] == "unknown"
    assert statuses[5] == "unknown"      # the streak restarted
    assert statuses[6] == "ok"


def test_off_clears_everything(store):
    """[rules 80, 88] "->off (sight power-down): CLEAR"."""
    run(store, ["bad", "bad", "bad"], vital="sight")
    ticks = run(store, ["off"], start=AT + 3 * TICK, vital="sight")
    row = ticks[0][1]
    assert row["status"] == "off"
    assert row["last_beat"] is None
    assert row["pending"] is None
    assert row["owed_degrade_ts"] is None
    assert row["line"] is None
    assert (row["streak_bad"], row["streak_good"]) == (0, 0)


# ------------------------------------------------------- beats and arcs


def test_degrade_then_recover_is_one_beat_each(store):
    """[rules 86, 90, 92, 93, 94] the arc, its duration, and the Body line."""
    ticks = run(store, ["bad", "bad", "bad", "ok", "ok"])
    beats = [(now, beat) for now, _, bs in ticks for beat in bs]
    assert len(beats) == 2
    assert beats[0][1]["kind"] == "degraded"
    assert beats[1][1]["kind"] == "recovered"
    # 40 minutes, not 20: the vital was unknown before it degraded, and rule 87
    # advances `since_ts` only when leaving **ok or off**, so the outage is
    # measured from when this vital was first seen rather than from the tick
    # the hysteresis confirmed it.
    assert "40 minutes" in beats[1][1]["text"]
    degraded_row = ticks[2][1]
    assert degraded_row["line"] is not None
    assert ticks[4][1]["line"] is None             # rule 94: the line is iff degraded


def test_a_second_degrade_is_not_a_second_beat(store):
    """[rule 92] a degrade with a degraded `last_beat` is a duplicate."""
    ticks = run(store, ["bad", "bad", "bad", "unknown", "bad", "bad", "bad"])
    beats = [beat for _, _, bs in ticks for beat in bs]
    assert len([b for b in beats if b["kind"] == "degraded"]) == 1


def test_refractory_owes_a_degrade_and_pays_it_once(store):
    """[rules 82, 92] "one-shot owed keeps sustained faults felt exactly once".

    A degrade inside four hours of a recovery beat is suppressed and *owed*;
    the owed re-arm fires from `last_beat.ts + REBOUND_S`, "NOT from
    suppression time (which would silence a fault up to 2xREBOUND)".
    """
    run(store, ["bad", "bad", "bad", "ok", "ok"])                       # arc 1
    after = AT + 5 * TICK
    suppressed = run(store, ["bad", "bad", "bad"], start=after)
    assert [b for _, _, bs in suppressed for b in bs] == []
    row = suppressed[-1][1]
    assert row["owed_degrade_ts"] is not None
    assert row["status"] == "degraded"

    # Still degraded, and still ticking -- a gap would be anesthesia (rule 81)
    # and would clear the owed rather than pay it. Exactly one beat, at the
    # first tick where the recovery's pressure is under the owed want (BRIEF
    # 486; was `last_beat.ts + REBOUND_S`), and never again.
    recovery_ts = row["last_beat"]["ts"]
    late = run(store, ["bad"] * 30, start=after + 3 * TICK)
    beats = [(now, b) for now, _, bs in late for b in bs]
    assert len(beats) == 1
    assert beats[0][1]["kind"] == "degraded"
    paid = late[[now for now, _, _ in late].index(beats[0][0]) - 1][1]
    assert soma.rebound_pressure(paid, beats[0][0] - TICK) > \
        soma.degrade_want(paid, beats[0][0] - TICK)
    assert beats[0][0] - recovery_ts < soma.REBOUND_S
    assert late[-1][1]["owed_degrade_ts"] is None


def test_a_suppressed_degrade_gets_no_recovery(store):
    """[rule 92] "the suppressed degrade was never felt -> no recovery beat"."""
    run(store, ["bad", "bad", "bad", "ok", "ok"])
    after = AT + 5 * TICK
    run(store, ["bad", "bad", "bad"], start=after)             # owed, unspoken
    healed = run(store, ["ok", "ok"], start=after + 3 * TICK)
    assert [b for _, _, bs in healed for b in bs] == []


def test_anesthesia_resets_but_keeps_the_last_beat(store):
    """[rule 81] "owed surviving a gap would fabricate the very persistence the
    gap guard forbids (A-F3)"."""
    run(store, ["bad", "bad", "bad"])
    gap = run(store, ["ok"], start=AT + 3 * TICK + soma.TICK_GAP_MAX_S + 1)
    row = gap[0][1]
    assert row["status"] == "unknown"
    assert row["owed_degrade_ts"] is None
    assert row["pending"] is None
    assert row["last_beat"]["kind"] == "degraded"   # survives


def test_recovery_after_a_gap_is_durationless(store):
    """[rule 86] unknown -> ok with a degraded last beat recovers with no duration.

    The gap is not an outage and the beat may not claim it as one.
    """
    run(store, ["bad", "bad", "bad"])
    start = AT + 3 * TICK + soma.TICK_GAP_MAX_S + 1
    ticks = run(store, ["ok", "ok"], start=start)
    beats = [b for _, _, bs in ticks for b in bs]
    assert len(beats) == 1
    assert beats[0]["text"] == soma.BEAT_TEMPLATES["disk"]["spanning"]


def test_since_ts_advances_only_on_leaving_ok(store):
    """[rule 87] the ok re-anchor happens *after* the recovery beat renders."""
    ticks = run(store, ["ok", "ok", "bad", "bad", "bad", "ok", "ok"])
    assert [row["status"] for _, row, _ in ticks] == [
        "unknown", "ok", "ok", "ok", "degraded", "degraded", "ok",
    ]
    since_at_degrade = ticks[4][1]["since_ts"]
    assert since_at_degrade == ticks[4][0]                  # advanced on leaving ok
    assert ticks[5][1]["since_ts"] == since_at_degrade      # held through the outage
    assert ticks[6][1]["since_ts"] == ticks[6][0]           # re-anchored after the beat
    beats = [b for _, _, bs in ticks for b in bs]
    assert "20 minutes" in beats[-1]["text"]                # the outage, not the tick count


# ------------------------------------------------------------ quiet hours


def test_quiet_hours_park_and_drain(store):
    """[rules 89, 90, 91] a parked degrade is spoken when the quiet ends."""
    ticks = run(store, ["bad", "bad", "bad"], start=at(2), quiet=True)
    assert [b for _, _, bs in ticks for b in bs] == []
    assert ticks[-1][1]["pending"]["kind"] == "degraded"
    # The next tick is one cadence later: a seven-hour jump to the end of the
    # window would be anesthesia (rule 81), which clears the park by design.
    drained = run(store, ["bad"], start=at(2) + 3 * TICK, quiet=False)
    beats = [b for _, _, bs in drained for b in bs]
    assert len(beats) == 1 and beats[0]["kind"] == "degraded"


def test_quiet_recovery_cancels_a_never_felt_degrade(store):
    """[rule 89] "a recovery ... cancels a never-felt parked degrade"."""
    run(store, ["bad", "bad", "bad"], start=at(2), quiet=True)
    healed = run(store, ["ok", "ok"], start=at(2) + 3 * TICK, quiet=True)
    assert healed[-1][1]["pending"] is None
    awake = run(store, ["ok"], start=at(2) + 5 * TICK, quiet=False)
    assert [b for _, _, bs in awake for b in bs] == []


def test_drain_holds_on_unknown_and_cancels_on_mismatch(store):
    """[rule 91] unknown holds the pending; a mismatch cancels it.

    "a {dur} render would claim the QUIET-WINDOW length as darkness ... a
    spoken lie".
    """
    run(store, ["bad", "bad", "bad"], start=at(2), quiet=True)
    held = run(store, ["unknown"], start=at(2) + 3 * TICK, quiet=False)
    assert held[0][1]["pending"] is not None
    assert [b for _, _, bs in held for b in bs] == []
    healed = run(store, ["ok", "ok"], start=at(2) + 4 * TICK, quiet=False)
    assert healed[-1][1]["pending"] is None
    assert [b for _, _, bs in healed for b in bs] == []


# ------------------------------------------------------------- templates


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "under a minute"), (89, "under a minute"), (90, "5 minutes"),
        (400, "5 minutes"), (1800, "30 minutes"), (3599, "60 minutes"),
        (3600, "an hour"), (9000, "2 and a half hours"), (86399, "24 hours"),
        (86400, "a day"), (200000, "2 and a half days"),
    ],
)
def test_coarse_durations(seconds, text):
    """[rule 93] a beat never speaks a precision it did not measure."""
    assert soma.coarse(seconds) == text


@pytest.mark.parametrize("vital", vitals.VITALS)
def test_every_vital_has_all_three_templates(vital):
    """[rule 93] "every template must be TRUE under its exact trigger"."""
    assert set(soma.BEAT_TEMPLATES[vital]) == {"degraded", "recovered", "spanning"}
    assert "{dur}" not in soma.beat_text(vital, "recovered", duration=None)
    assert "under a minute" in soma.beat_text(vital, "degraded", duration=10)


# ------------------------------------------------------- rows and readers


def test_tick_writes_the_state_row_and_the_ledger(store):
    """[rules 90, 96] one `state` row, `source = "soma"` for the beats."""
    run(store, ["bad", "bad", "bad"])
    row = store.get("state", "mind.soma")
    assert row["writer"] == "mind.soma"
    assert row["json"]["version"] == 3
    assert set(row["json"]["vitals"]) == set(vitals.VITALS)
    rows = store.query("ledger", where={"source": "soma"})
    ledger = [entry for entry in rows if entry["json"].get("event") == "beat"]
    assert [entry["json"]["kind"] for entry in ledger] == ["degraded"]
    assert ledger[0]["json"]["admitted"] is False   # `soma_enabled` default False
    #: BRIEF 745: and one `soma.tick` row per tick beside the beats.
    assert sum(entry["json"].get("event") == soma.TICK_EVENT for entry in rows) == 3


def test_body_lines_are_gated_on_freshness(store):
    """[rules 72, 83, 94] the Self block's Body row: order, staleness, degraded-only."""
    run(store, ["bad", "bad", "bad"])
    state = store.get("state", "mind.soma")["json"]
    now = state["updated"]
    assert len(soma.body_lines(state, now)) == 1
    assert soma.body_lines(state, now + soma.SOMA_STALE_S + 1) == []
    assert soma.body_lines(None, now) == []


def test_read_inputs_fails_open_on_an_empty_store(store):
    """[rules 75, 85] with no room row and no perception rows, nothing is bad."""
    inputs, intent, dark = soma.read_inputs(
        store, AT, state={}, probe=lambda: Reading("unknown"))
    assert intent.effective_on is True
    assert inputs.readings["sight"].status == "unknown"
    assert inputs.readings["room-sense"].status == "unknown"
    assert dark is None


def test_soma_has_no_nightly_half(store):
    """[section 2 cadences] soma has one cadence, `tick` every 10 min, and no
    becoming integrator.

    Task 20 Part B.1 removed the task 15 stub that raised here. A function that
    exists only to refuse is not the shape the rules describe: the absence is.
    """
    assert not hasattr(soma, "nightly")


def _iso(epoch: float) -> str:
    return (
        _dt.datetime.fromtimestamp(epoch, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
