"""332: the two faculties that have never run are driven before they are armed.

`docs/tasks/332-replay-and-the-hypothesis-ledger-run.md`, serving
`docs/architecture/personality.md` section 4.3 under Ryan's decision 83
("There should be no hard gate on inner life ... only triggers and pressure").

Audit row 4.3 has read BUILT-OFF twice: `mind_replay` and `mind_belief` ship
`ENABLED_DEFAULT = False`, their knobs are ABSENT from the brain's environ, and
the live store carries 0 `reflective_pass` rows, 0 priors and 0 conjectures
all-time, while their nightly halves run and prune empty lists. This file is
the brief's order and the whole method: each is driven END TO END through the
REAL harness -- the real `Scheduler` and its `wall_cap_s`, the real
`JobLedger`, the real `ModelGateway`, the real store, the real `residents`
stamps -- so the flip is not the first run.

**WHAT IS A FIXTURE HERE, AND WHAT IT LEAVES UNPROVEN.** Exactly one thing is
replaced and it is the socket. `_engine()` is an `httpx.MockTransport` handed
to a REAL `ModelGateway` through its own `transport=` seam, so `_body`, the
`response_format` json_schema, `_check_ambient_hold`, the gateway ledger row
and `_parse_json` are all production code, and the reply the faculty reads has
been serialised to JSON text and parsed back by the same function a live reply
goes through. A hand-written `complete_json` double -- the shape the file next
door uses -- would have been faithful to `_pass` and blind to all of that,
which is the lesson 320 and 326 both paid for. What the transport cannot
answer, and what therefore stays unproven until gx10-1's first live pass: that
the live Tier B model, given `replay.SYSTEM` and this prompt, returns an object
satisfying `replay.SCHEMA`. This file pins the schema it was ASKED for, read
off the body the gateway actually sent, so a reply that does not satisfy it is
the engine's account to settle and not the harness's.

**BELIEF NEEDS NO FIXTURE AT ALL, AND ITS ARM IS REAL ON BOTH SIDES.**
`belief.tick` is deterministic -- "No model runs here" (`belief.py`'s own first
line), and `belief.register_faculties` records that its tier and priority "are
never used". So the belief arms below are built with `gateway=None`: nothing in
them is a double.

**THAT CORRECTS THE BRIEF AND CURRENT'S VETO BULLET, WHICH ARE WRONG AND THE
CODE IS RIGHT.** Both call these "a Tier A model call" each. Replay is Tier
**B** at priority 1 (`replay.TIER`, `replay.PRIORITY`, and 6.4 puts the LAN-Qwen
consumers there); belief is no model call on any tier. The two facts are
asserted below so the next reader of that sentence finds the arithmetic rather
than the label.

**THE REFRACTORIES ARE TWO DIFFERENT NUMBERS AND ARE DRIVEN SEPARATELY.** 600 s
for replay, 900 s for belief, and an arm that proves one says nothing about the
other -- `test_the_two_refractories_are_not_one_number` is the arm where
replay's first due moment arrives while belief is still 450 s away. And three
outcomes where there are three: declined on the refractory, ran and produced
nothing, ran and produced something. A test that collapsed the first two would
pass over a faculty that never fires, which is the condition 4.3 has been in.

**EVERY ARM HERE HAS BEEN SEEN TO FAIL.** Fourteen of the eighteen went red on
the pre-332 code, which is the flip itself. The remaining four are invariants
the flip must not break, so they were green before it and were driven red on a
planted input instead, the way `tests/test_job_grid.py` drives its clauses:
`test_the_only_double_is_the_socket` and the two arms downstream of it on a
hand-written `complete_json` double substituted for the real client;
`test_the_two_faculties_tiers_are_what_the_code_says_and_not_what_the_brief_says`
on a `TIER = "a"` added to `belief.py` (the brief's own claim, planted);
`test_the_flip_adds_no_cost_...` on `mind_belief`'s `wall_cap_s` moved from 30
to 60; and `test_the_brief_and_the_audit_row_...` on one `predict` event
stripped of its belief phrase. A check that has never been seen to fail
measures nothing.

**NO DATE LITERAL.** Every instant here is derived from the `ts` the store
itself wrote on the row the test seeded (`_seeded_now`), because the tally
window and the cursor are read against those rows; `make test-clock` moves the
clock under this file and nothing in it shifts.
"""

from __future__ import annotations

import datetime as _dt
import inspect
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.mind_loop import reflective
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.scheduler import FakeTime, JobLedger, Scheduler, load_jobs
from brain.store import Store
from mind.common import epoch, read_state

from mind import belief, replay, residents
from mind import mood as mood_engine

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------- the bench


@pytest.fixture()
def store(tmp_path):
    """A real store, and NOT named `hexapod.db`: gx10-2 has no brain store and
    must never acquire one, so nothing here can be mistaken for it."""
    with Store.open(tmp_path / "bench-332.db") as handle:
        yield handle


def _engine(*replies: dict[str, Any]) -> tuple[httpx.MockTransport, list[dict[str, Any]]]:
    """A vLLM-shaped answer at the TRANSPORT, under the real `ModelGateway`.

    The list that comes back is the bodies the gateway actually sent, which is
    what makes the request half of the contract readable from a test.
    """
    sent: list[dict[str, Any]] = []
    queue = list(replies)

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        payload = queue.pop(0) if queue else {}
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-332",
                "object": "chat.completion",
                "model": "fixture-b",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": json.dumps(payload)},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            },
        )

    return httpx.MockTransport(handle), sent


def _gateway(transport: httpx.MockTransport | None) -> ModelGateway | None:
    """The real client. `None` is belief's arm, which needs no client at all."""
    if transport is None:
        return None
    return ModelGateway(
        GatewayConfig(
            a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
            b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b"),
        ),
        transport=transport,
    )


def _turn(store, role: str, text: str, *, seq: int, session: str = "reachy",
          source: str | None = None) -> int:
    row = {"session_id": session, "turn_seq": seq, "role": role, "text": text}
    if source is not None:
        row["source"] = source
    return store.append("turns", row, writer="test")


def _seeded_now(store, *, after_s: float = 1.0) -> float:
    """The instant the test works from, DERIVED FROM THE ROWS IT SEEDED.

    `Store.append` stamps `ts` with its own `utcnow()` and takes no `ts` from
    the caller, so the only honest `now` for a window test is one read back off
    the newest row. A date literal here would be a fuse: `belief.tally`'s
    window is `[now - 900, now)` over `turns.ts`, and a literal `now` would put
    every seeded turn outside it the day the suite is run under a clock shift.
    """
    rows = store.query("turns", order="id desc", limit=1)
    assert rows, "nothing was seeded"
    ts = epoch(rows[0].get("ts"))
    assert ts is not None, rows[0]
    return float(ts) + float(after_s)


class _Bench:
    """One real scheduler, one real mind loop, the nine jobs registered.

    `register_jobs` is the production call site (`MindLoop.attach`'s one
    additive call), and it is what seeds the refractory stamps -- so every
    `due()` arithmetic below starts from the seed the real wiring wrote, at the
    instant this bench was built, and not from a number a test chose.
    """

    def __init__(self, store, *, transport=None, config=None, start: float):
        self.store = store
        self.time = FakeTime(_dt.datetime.fromtimestamp(start, _dt.UTC))
        self.gateway = _gateway(transport)
        self.loop = MindLoop(
            store=store,
            gateway=self.gateway,
            config=MindConfig(enabled=True),
            clock=lambda: self.time.now().timestamp(),
        )
        # The config under test is the DATACLASS DEFAULT unless the arm says
        # otherwise: the flip is the thing being driven, so the harness must
        # read it the way the brain will.
        self.loop.reflective = reflective.ReflectiveJobs(
            self.loop, config or reflective.ReflectiveConfig()
        )
        self.scheduler = Scheduler(
            jobs=load_jobs(), handlers={}, ledger=JobLedger(store), time=self.time
        )
        self.registered = reflective.register_jobs(self.scheduler, self.loop)

    @property
    def jobs(self) -> reflective.ReflectiveJobs:
        return self.loop.reflective

    def now(self) -> float:
        return self.time.now().timestamp()

    async def at(self, when: float) -> None:
        await self.time.advance(when - self.now())

    async def fire(self, job: str):
        """One fire through the REAL dispatcher: the one-instance guard, the
        hold, `wall_cap_s` and the `jobs` row, not just the handler."""
        return await self.scheduler.run_job(job)

    def passes(self, source: str) -> list[dict[str, Any]]:
        return [
            row["json"]
            for row in self.store.query("ledger", where={"source": source}, order="id")
            if isinstance(row.get("json"), dict)
            and row["json"].get("event") == "reflective_pass"
        ]

    def outcomes(self, faculty: str) -> dict[str, int]:
        return dict(self.jobs.counters.get(faculty, {}))


# ------------------------------------------- 1. the defaults and the way back


def test_both_faculties_default_on_and_the_knob_still_turns_each_off():
    """Brief 332 build step (1), and decision 83's authority for it.

    The engines carry their own `ENABLED_DEFAULT` beside the constants they
    belong to, and `ReflectiveConfig` reads them rather than repeating them --
    so the flip has one owner per faculty and the dataclass cannot disagree
    with the module. The knobs keep their ALLOWLIST form, which is the whole
    way back: `=0` turns either off, and a word from Ryan is `=0`.
    """
    assert replay.ENABLED_DEFAULT is True
    assert belief.ENABLED_DEFAULT is True

    default = reflective.ReflectiveConfig()
    assert default.enabled["replay"] is True
    assert default.enabled["belief"] is True
    # The dataclass READS the engines; it does not carry a second copy.
    assert default.replay is replay.ENABLED_DEFAULT
    assert default.belief is belief.ENABLED_DEFAULT

    for knob, field in (("BRAIN_MIND_REPLAY", "replay"), ("BRAIN_MIND_BELIEF", "belief")):
        assert getattr(reflective.ReflectiveConfig.from_env({knob: "0"}), field) is False
        assert getattr(reflective.ReflectiveConfig.from_env({knob: "1"}), field) is True
        # An ABSENT knob is the live case (18 of 22 `BRAIN_MIND_*` unset) and
        # is what this brief changes the meaning of.
        assert getattr(reflective.ReflectiveConfig.from_env({}), field) is True


def test_the_absent_knob_is_reported_as_a_default_and_not_as_a_setting():
    """TASK 100 D's provenance line, on the two names that flipped.

    The reason it matters here more than anywhere: these knobs are ABSENT from
    the brain's environ, so after this brief `/health` and the start-up line
    will say `on` for a faculty nobody set. `on(default)` is the readable form
    of "this is 332's flip, not an operator's", and `on(env)` of the opposite.
    """
    line = reflective.ReflectiveConfig.from_env({}).describe()
    assert "replay=on(default)" in line
    assert "belief=on(default)" in line
    line = reflective.ReflectiveConfig.from_env(
        {"BRAIN_MIND_REPLAY": "0", "BRAIN_MIND_BELIEF": "1"}
    ).describe()
    assert "replay=off(env)" in line
    assert "belief=on(env)" in line


#: The header table's columns, from `reflective.py`'s own docstring:
#: `| job | cad. | refract | phase | cap | knob | default | tier/pri |`.
_TABLE_ROW = re.compile(r"^\|\s*`(mind_[a-z_]+)`\s*\|(.*)\|\s*$")


def _header_table() -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for line in (reflective.__doc__ or "").splitlines():
        found = _TABLE_ROW.match(line.strip())
        if found:
            rows[found.group(1)] = [c.strip() for c in found.group(2).split("|")]
    return rows


def test_the_header_knob_table_reads_on_for_both_and_agrees_with_the_code():
    """**THE BRIEF SAID THIS TABLE WAS ALREADY PINNED BY AN EXISTING TEST. IT
    WAS NOT.** Nothing in the tree read `reflective.py`'s docstring before this
    function: `test_every_faculty_module_agrees_with_the_job_table` pins the
    engines against `PHASES`, and `test_the_knob_defaults_are_the_recorded_live_values`
    pins the dataclass, but the TABLE -- the thing a reader of this module
    believes -- was prose nobody checked, which is how it came to say `off` for
    two faculties while this brief turned them on.

    So the pin is built here, over every row the table has rather than the two
    that moved, and it is generated FROM the table rather than written beside
    it: the table is parsed and each cell compared with the code it claims to
    describe. A row that drifts goes red whichever side moved.
    """
    rows = _header_table()
    #: 344: `mind_relief` is in the table and has no `JobSpec` -- it is asked
    #: by the activity picker, never scheduled -- and `ON_DEMAND` is the one
    #: place that says so, so the two sets differ by exactly that name.
    assert set(rows) == {spec.name for spec in reflective.JOB_SPECS} | set(
        reflective.ON_DEMAND), "the header table and JOB_SPECS name different jobs"

    enabled = reflective.ReflectiveConfig().enabled
    #: The three residents are not faculties and are not in `KNOB_OF`, so the
    #: `default` column is checked against the field `from_env` actually sets.
    FIELD = {"curiosity_decay": "curiosity_decay", "rest_beats": "rest_beats",
             "writeback": "writeback"}
    for job, cells in rows.items():
        faculty = job[len("mind_"):]
        _cadence, refract, phase, _cap, knob, default, _tier = cells
        assert knob.startswith("`") and knob.endswith("`"), f"{job}: {knob}"
        name = knob.strip("`")
        if faculty in reflective.KNOB_OF:
            assert name == reflective.KNOB_OF[faculty], \
                f"{job}: the table names {name}, KNOB_OF says {reflective.KNOB_OF[faculty]}"
        field = faculty if faculty in enabled else FIELD[faculty]
        # **The knob column is driven, not read.** The name in the table is
        # handed to the real `from_env` and must be the name that moves this
        # row's field -- which is how a table naming `BRAIN_MIND_REPLAYS` is
        # caught, and `from_env` is the only reader that can say so.
        assert getattr(reflective.ReflectiveConfig.from_env({name: "0"}), field) is False, \
            f"{job}: {name} did not turn {field} off"
        assert getattr(reflective.ReflectiveConfig.from_env({name: "1"}), field) is True
        # And the `default` column is the dataclass default, absent that knob.
        want = getattr(reflective.ReflectiveConfig.from_env({}), field)
        assert default == ("on" if want else "off"), \
            f"{job}: the table says {default!r}, the code says {want!r}"
        if faculty in reflective.PHASES or job in reflective.ON_DEMAND:
            phases = reflective.PHASES.get(faculty, reflective.RELIEF_PHASE)
            assert (refract, phase) == (
                f"{phases[0]:.0f} s",
                "0" if phases[1] == 0 else f"{phases[1]:.0f} s",
            ), f"{job}: the table says {refract}/{phase}, PHASES says {phases}"

    # And the two the brief moved, named, so the diff is readable.
    assert rows["mind_replay"][5] == "on"
    assert rows["mind_belief"][5] == "on"


# ----------------------------------- 2. the stand-in is the real client's shape


def test_the_only_double_is_the_socket():
    """The brief's "REAL reflective harness ... with a stub engine client", read
    as strictly as it can be read: the client is real and the SOCKET is the
    stub, so nothing in this file imitates `complete_json`.

    Driven rather than asserted on a reading: the object the faculty calls is a
    `ModelGateway`, its `complete_json` is the production function, and the one
    injected thing is the transport the real `client()` builds its pool on.
    """
    transport, _sent = _engine()
    gateway = _gateway(transport)
    assert type(gateway) is ModelGateway
    assert gateway.complete_json.__func__ is ModelGateway.complete_json
    assert gateway._transport is transport
    # The signature the harness calls through, read off the real client: one
    # positional `JsonRequest` and a dict back. If this moves, every stub in
    # the tree that was written beside it goes stale silently -- which is the
    # 320 defect in one line.
    signature = inspect.signature(ModelGateway.complete_json)
    assert list(signature.parameters) == ["self", "req"]
    assert signature.parameters["req"].annotation == "JsonRequest"


async def test_the_request_the_gateway_sends_is_replays_own_schema(store):
    """The request half, read off the body that went to the transport.

    This is the half a hand-written double cannot check at all: `_pass` builds
    a `JsonRequest` and the GATEWAY turns it into `response_format`, so a
    faculty whose schema never reaches the engine would look identical from
    inside `_pass`. Tier and priority are asserted here too, because the brief
    and CURRENT's veto bullet both say "Tier A" and the body says `tier-b`.
    """
    _turn(store, "user", "can you find my keys", seq=1)
    _turn(store, "assistant", "I looked on the table", seq=2)
    start = _seeded_now(store)
    transport, sent = _engine({"better_way": "I could have asked which room", "felt": 0.4})
    bench = _Bench(store, transport=transport, start=start)
    await bench.at(start + replay.OFFSET_S)
    await bench.fire(reflective.REPLAY_JOB)

    assert len(sent) == 1, "one pass, one call"
    body = sent[0]
    assert body["response_format"]["json_schema"]["schema"] == replay.SCHEMA
    assert body["response_format"]["json_schema"]["name"] == "replay"
    assert body["model"] == "tier-b", "replay is Tier B, not Tier A"
    assert body["priority"] == replay.PRIORITY == 1
    assert body["max_tokens"] == replay.MAX_TOKENS
    assert replay.SYSTEM == body["messages"][0]["content"]
    assert "can you find my keys" in body["messages"][1]["content"]


def test_the_two_faculties_tiers_are_what_the_code_says_and_not_what_the_brief_says():
    """**A DISAGREEMENT, AND THE BRIEF IS THE ONE THAT IS WRONG.**

    Brief 332 and CURRENT's veto bullet of 2026-10-30 17:26Z both read "each is
    a Tier A call on its own refractory (600 s and 900 s)". Replay is Tier B at
    priority 1 and belief is not a model call at all -- `belief.py`'s first
    paragraph says "No model runs here", `register_faculties` registers its
    nightly half with no tier, and `run_belief` has no `model unreachable`
    outcome because there is nothing to be unreachable. Asserted rather than
    corrected in prose, because the cost the veto window was offered against
    is Tier B's and not Tier A's.
    """
    assert (replay.TIER, replay.PRIORITY) == ("b", 1)
    assert not hasattr(belief, "TIER")
    assert not hasattr(belief, "PRIORITY")
    source = inspect.getsource(reflective.ReflectiveJobs._belief_once)
    assert "_ask" not in source, "belief reached a model and the docstrings deny it"
    assert "belief" not in inspect.getsource(reflective.ReflectiveJobs._pass)


# --------------------------------------------- 3. replay, end to end, for real


async def test_a_replay_pass_leaves_its_row_its_prior_and_its_mood_residue(store):
    """Brief 332 build step (2), replay's half, through the real harness.

    The arming (`register_jobs` seeds the stamp and arms the job at its 150 s
    phase), the refractory, the per-pass cap (`run_job` under `wall_cap_s`),
    the row and the two shared hooks -- a primed prior and a mood residue --
    in one fire, on the dataclass defaults the flip just changed.
    """
    _turn(store, "user", "can you find my keys", seq=1)
    last = _turn(store, "assistant", "I looked on the table", seq=2)
    start = _seeded_now(store)
    mood_engine.tick(store, start)
    before = read_state(store, mood_engine.STATE)
    felt = 0.4

    transport, sent = _engine({"better_way": "I could have asked which room", "felt": felt})
    bench = _Bench(store, transport=transport, start=start)
    assert reflective.REPLAY_JOB in bench.registered
    # The arming is the rules': the first fire is one phase offset out.
    armed = bench.scheduler.next_fire(reflective.REPLAY_JOB)
    assert armed is not None
    assert armed.timestamp() == pytest.approx(start + replay.OFFSET_S, abs=0.01)

    await bench.at(start + replay.OFFSET_S)
    at = bench.now()
    result = await bench.fire(reflective.REPLAY_JOB)
    assert result.status == "success", result.detail
    assert len(sent) == 1

    # The row: one `reflective_pass` on replay's own ledger source, where the
    # live store has had none all-time.
    rows = bench.passes(replay.LEDGER_SOURCE)
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["family"] == replay.FAMILY
    assert row["outcome"] == "new"
    assert row["seen"] == 1
    assert row["armed"] is False, "a first sighting is not armed: ARM_AT_SEEN is 2"
    assert row["felt"] == pytest.approx(felt)
    assert row["cursor"] == last

    # The state write: one prior, primed and not yet armed, and the cursor
    # advanced past the exchange it judged.
    state = replay.load(store)
    assert len(state["priors"]) == 1
    prior = state["priors"][0]
    assert prior["better_way"] == "I could have asked which room"
    assert prior["seen"] == 1 and prior["armed"] is False
    assert state["cursor"] == last

    # The residue, at the documented size and through mood's own hook.
    assert row["residue"] == pytest.approx(replay.RESIDUE_GAIN * felt, abs=1e-4)
    after = read_state(store, mood_engine.STATE)
    assert after["recent_nudges"][-1]["source"] == replay.RESIDUE_SOURCE
    assert after["valence"] > before["valence"]
    # Rule 18's firewall: the residue moves the mood and never the day's felt.
    # `nudge` creates the `day_felt` bucket for the hour and leaves it at zero,
    # so the assertion is on the VALUES and not on the key's absence -- an
    # assertion that the dict stays empty would pass for a nudge that never
    # happened at all.
    assert before["day_felt"] == {}
    assert after["day_felt"] != {}
    assert set(after["day_felt"].values()) == {0.0}, after["day_felt"]
    assert replay.RESIDUE_SOURCE in mood_engine.REFLECTIVE_SOURCES

    # And the harness's own record of a pass that HAPPENED (264's two keys).
    health = bench.jobs.health()
    assert health["fired"]["replay"] == pytest.approx(at)
    assert health["last"]["replay"] == pytest.approx(at)
    assert bench.outcomes("replay") == {reflective.RAN: 1}


async def test_a_second_sighting_of_the_same_shape_arms_the_prior(store):
    """`replay.py:32,123-141`, "anti one-off-glib", driven through the harness
    rather than through `apply` directly: the arm is the faculty's whole
    output, so a brief that turns replay on and never sees one has not seen
    replay work. Two passes, one prior, armed on the second.
    """
    _turn(store, "user", "can you find my keys", seq=1)
    _turn(store, "assistant", "I looked on the table", seq=2)
    start = _seeded_now(store)
    mood_engine.tick(store, start)
    better = "I could have asked which room"
    transport, _sent = _engine(
        {"better_way": better, "felt": 0.4}, {"better_way": better, "felt": 0.4}
    )
    bench = _Bench(store, transport=transport, start=start)

    await bench.at(start + replay.OFFSET_S)
    await bench.fire(reflective.REPLAY_JOB)
    # A fresh exchange of the same shape, and a `now` past replay's refractory
    # DERIVED from the stamp the first pass wrote.
    _turn(store, "user", "can you find my keys again", seq=3)
    _turn(store, "assistant", "I looked on the table again", seq=4)
    fired = residents.load_reflective(store)[residents.run_key("replay")]
    await bench.at(float(fired) + replay.REFRACTORY_S)
    await bench.fire(reflective.REPLAY_JOB)

    state = replay.load(store)
    assert len(state["priors"]) == 1, "the same shape is one prior, matched by Jaccard"
    assert state["priors"][0]["seen"] == replay.ARM_AT_SEEN
    assert state["priors"][0]["armed"] is True
    rows = bench.passes(replay.LEDGER_SOURCE)
    assert [r["outcome"] for r in rows] == ["new", "seen again"]
    assert [r["armed"] for r in rows] == [False, True]
    # Still banked, never actuated: replay has no arm in the reflective budget.
    assert residents.read_curiosities(store) == []


# --------------------------------------------- 4. belief, end to end, for real


async def test_a_belief_pass_adds_its_conjecture_with_its_tally_and_graduates_nothing(store):
    """Brief 332 build step (2), belief's half -- and NO DOUBLE ANYWHERE.

    `gateway=None`, because belief makes no model call. Everything in this arm
    is production code over a real store, which is the "at least one arm
    through the real path on both sides" the method asks for.

    The window is the reason `now` is derived: `belief.tally` tiles
    `[now - 900, now)` over `turns.ts`, so the seeded turn has to fall inside
    it, and it does because `now` is read off that turn's own stamp.
    """
    #: 739: `exchange` is HIS words on the live session (`belief.truth`), so
    #: the turn carries his source.
    _turn(store, "user", "did you sleep well", seq=1, source="voice")
    start = _seeded_now(store)
    bench = _Bench(store, transport=None, start=start)
    assert bench.gateway is None
    assert reflective.BELIEF_JOB in bench.registered

    await bench.at(start + belief.OFFSET_S)
    at = bench.now()
    result = await bench.fire(reflective.BELIEF_JOB)
    assert result.status == "success", result.detail

    state = belief.load(store)
    bucket = belief.bucket_of(at - belief.WINDOW_S)
    # `exchange` and `quiet` are the two events observable with no perception
    # and no scrobbler (`belief.truth`), so the floor is TWO cells and not the
    # brief's "one conjecture": the seeded user turn makes `exchange` a hit and
    # `quiet` a miss in the same window.
    assert set(state["conjectures"]) == {
        belief.cell_key(bucket, "exchange"),
        belief.cell_key(bucket, "quiet"),
    }
    hit = state["conjectures"][belief.cell_key(bucket, "exchange")]
    miss = state["conjectures"][belief.cell_key(bucket, "quiet")]
    assert (hit["alpha"], hit["beta"]) == (1.0, 0.0)
    assert (miss["alpha"], miss["beta"]) == (0.0, 1.0)
    assert hit["status"] == miss["status"] == belief.EARNING
    assert state["marginals"]["exchange"] == {"occ": 1.0, "tot": 1.0}
    assert state["last_tally_at"] == pytest.approx(at)

    # Nothing graduates: one sample against a 48-sample bar. The bar is
    # measured inert and the brief says so; this is that fact, driven.
    rows = bench.passes(belief.LEDGER_SOURCE)
    assert len(rows) == 1, rows
    assert rows[0]["graduated"] == [] and rows[0]["demoted"] == []
    assert rows[0]["family"] == belief.FAMILY
    assert rows[0]["tally"]["bucket"] == bucket
    assert sorted(rows[0]["tally"]["observable"]) == ["exchange", "quiet"]
    assert hit["alpha"] + hit["beta"] < belief.MIN_SAMPLES
    assert belief.graduations(store, "2026-01-01") == []
    assert bench.outcomes("belief") == {reflective.RAN: 1}
    assert bench.jobs.health()["fired"]["belief"] == pytest.approx(at)


# -------------------------------- 5. three outcomes where there are three


async def test_replays_three_outcomes_are_three_and_not_two(store):
    """A faculty that DECLINED, a faculty that RAN AND FOUND NOTHING, and a
    faculty that RAN AND PRODUCED SOMETHING are three facts.

    A test that collapsed the first two would pass over a faculty that never
    fires, which is exactly the state 4.3 has been in for 53 days: `outcomes`
    read `{"knob off": 2}` and `last` carried a seed stamp, so every reader
    that looked at the stamp alone saw a faculty that had run.
    """
    _turn(store, "user", "can you find my keys", seq=1)
    _turn(store, "assistant", "I looked on the table", seq=2)
    start = _seeded_now(store)
    mood_engine.tick(store, start)
    transport, _sent = _engine({"better_way": "I could have asked which room", "felt": 0.4})
    bench = _Bench(store, transport=transport, start=start)

    # (a) DECLINED: the seed puts the first fire one phase out, so a fire now
    # is refused on the refractory and the row count stays at zero.
    declined = await bench.fire(reflective.REPLAY_JOB)
    assert declined.status == "success", "a refusal is not a failure"
    assert bench.outcomes("replay") == {reflective.REFRACTORY: 1}
    assert bench.passes(replay.LEDGER_SOURCE) == []
    assert "replay" not in bench.jobs.health()["fired"], "a decline is not a fire"

    # (b) RAN AND PRODUCED SOMETHING.
    await bench.at(start + replay.OFFSET_S)
    await bench.fire(reflective.REPLAY_JOB)
    assert len(bench.passes(replay.LEDGER_SOURCE)) == 1

    # (c) RAN AND FOUND NOTHING: the cursor is past the only exchange, so
    # `prepare` returns None, the stamp still moves -- and NO ROW IS WRITTEN,
    # which is the half that makes (b) and (c) different facts.
    fired = residents.load_reflective(store)[residents.run_key("replay")]
    await bench.at(float(fired) + replay.REFRACTORY_S)
    await bench.fire(reflective.REPLAY_JOB)
    assert len(bench.passes(replay.LEDGER_SOURCE)) == 1, "nothing to do writes no row"

    assert bench.outcomes("replay") == {
        reflective.REFRACTORY: 1,
        reflective.RAN: 1,
        reflective.NOTHING_TO_DO: 1,
    }
    assert {reflective.REFRACTORY, reflective.RAN, reflective.NOTHING_TO_DO} <= set(
        reflective.OUTCOMES
    )


async def test_beliefs_three_outcomes_are_three_and_not_two(store):
    """The same three for belief, whose "produced nothing" has a second shape
    its sibling does not: `tick` runs, `tally` refuses the window under the
    450 s floor, and `_belief_once` still returns `ran` and still stamps -- so
    a `ran` with no row is a real and reachable outcome here and a reader
    counting `ran` as "a conjecture was tallied" would be wrong.
    """
    _turn(store, "user", "did you sleep well", seq=1)
    start = _seeded_now(store)
    bench = _Bench(store, transport=None, start=start)

    # (a) DECLINED on the refractory: belief's phase is 600 s out.
    await bench.fire(reflective.BELIEF_JOB)
    assert bench.outcomes("belief") == {reflective.REFRACTORY: 1}
    assert bench.passes(belief.LEDGER_SOURCE) == []

    # (b) RAN AND PRODUCED SOMETHING.
    await bench.at(start + belief.OFFSET_S)
    await bench.fire(reflective.BELIEF_JOB)
    assert len(bench.passes(belief.LEDGER_SOURCE)) == 1
    cells = len(belief.load(store)["conjectures"])
    assert cells == 2

    # (c) RAN AND PRODUCED NOTHING: a fire one refractory later would tile, so
    # the floor is driven where it bites -- a pass whose window is under
    # `MIN_GAP_S`. `run_belief` re-arms and the handler returns `ran`.
    tallied = belief.load(store)["last_tally_at"]
    await bench.at(float(tallied) + belief.MIN_GAP_S - 1.0)
    residents.stamp(store, "belief", bench.now() - belief.REFRACTORY_S)
    out = await bench.fire(reflective.BELIEF_JOB)
    assert out.status == "success"
    assert len(bench.passes(belief.LEDGER_SOURCE)) == 1, "a refused tally writes no row"
    assert len(belief.load(store)["conjectures"]) == cells, "and tallies nothing"

    assert bench.outcomes("belief") == {reflective.REFRACTORY: 1, reflective.RAN: 2}


# ------------------------------------- 6. the refractories are two numbers


async def test_the_two_refractories_are_not_one_number(store):
    """600 s and 900 s, so an arm that proves one says nothing about the other.

    Driven at the one instant that makes the difference readable: replay's
    first due moment, where belief is still 450 s away. Every number here is
    derived from the stamps `register_jobs` seeded at this bench's own start.
    """
    _turn(store, "user", "did you sleep well", seq=1)
    start = _seeded_now(store)
    bench = _Bench(store, transport=None, start=start)
    assert replay.REFRACTORY_S != belief.REFRACTORY_S
    assert (replay.REFRACTORY_S, replay.OFFSET_S) == reflective.PHASES["replay"]
    assert (belief.REFRACTORY_S, belief.OFFSET_S) == reflective.PHASES["belief"]

    seeded = residents.load_reflective(store)
    for faculty, engine in (("replay", replay), ("belief", belief)):
        # `seed` writes `now - refractory + offset`, so the first fire lands
        # one offset out. This is the arithmetic, read off the row.
        assert seeded[residents.run_key(faculty)] == pytest.approx(
            start - engine.REFRACTORY_S + engine.OFFSET_S
        )

    # At replay's first due moment belief has 450 s left, and declines.
    await bench.at(start + replay.OFFSET_S)
    ready_replay, left_replay = residents.due(
        residents.load_reflective(store), "replay", bench.now(),
        refractory_s=replay.REFRACTORY_S, offset_s=replay.OFFSET_S,
    )
    ready_belief, left_belief = residents.due(
        residents.load_reflective(store), "belief", bench.now(),
        refractory_s=belief.REFRACTORY_S, offset_s=belief.OFFSET_S,
    )
    assert (ready_replay, ready_belief) == (True, False)
    assert left_belief == pytest.approx(belief.OFFSET_S - replay.OFFSET_S)
    assert left_replay == 0.0
    out = await bench.fire(reflective.BELIEF_JOB)
    assert out.status == "success"
    assert bench.outcomes("belief") == {reflective.REFRACTORY: 1}

    # And belief's own due moment arrives 450 s later, not at replay's.
    await bench.at(start + belief.OFFSET_S)
    await bench.fire(reflective.BELIEF_JOB)
    assert bench.outcomes("belief") == {reflective.REFRACTORY: 1, reflective.RAN: 1}


@pytest.mark.parametrize(
    "faculty,job,engine",
    [("replay", reflective.REPLAY_JOB, replay), ("belief", reflective.BELIEF_JOB, belief)],
    ids=["replay 600 s", "belief 900 s"],
)
async def test_each_faculty_comes_back_at_its_own_refractory_and_not_its_siblings(
    store, faculty, job, engine
):
    """One second before its own refractory it declines; at it, it runs. Both
    driven, because the numbers are different and a parametrised arm is the
    only honest way to say so.

    The clock is moved relative to the stamp the previous pass WROTE, read back
    out of `state.mind.reflective`, so nothing here depends on a literal.
    """
    _turn(store, "user", "can you find my keys", seq=1)
    _turn(store, "assistant", "I looked on the table", seq=2)
    start = _seeded_now(store)
    mood_engine.tick(store, start)
    transport, _sent = _engine(
        *[{"better_way": f"a better way {n}", "felt": 0.4} for n in range(3)]
    )
    bench = _Bench(store, transport=transport, start=start)

    await bench.at(start + engine.OFFSET_S)
    await bench.fire(job)
    assert bench.outcomes(faculty).get(reflective.RAN) == 1
    stamped = float(residents.load_reflective(store)[residents.run_key(faculty)])

    await bench.at(stamped + engine.REFRACTORY_S - 1.0)
    await bench.fire(job)
    assert bench.outcomes(faculty).get(reflective.REFRACTORY) == 1, \
        f"{faculty} ran one second early"
    # The sibling's refractory is NOT this faculty's: at the other's interval
    # the answer would have been different, and that is the whole point.
    other = belief.REFRACTORY_S if engine is replay else replay.REFRACTORY_S
    assert other != engine.REFRACTORY_S

    _turn(store, "user", "and the other thing", seq=3)
    _turn(store, "assistant", "I had a look", seq=4)
    await bench.at(stamped + engine.REFRACTORY_S)
    await bench.fire(job)
    assert bench.outcomes(faculty).get(reflective.RAN) == 2


# ------------------------------------------------- 7. health, and the cost


async def test_health_lists_both_as_enabled_with_their_refractories(store):
    """Brief 332 build step (3)'s reader: `/health.mind.reflective` says the two
    are on and at what interval, so the flip is readable from outside the
    process without `/proc/<pid>/environ` -- which is how 2026-09-24's
    "did `turn them on` take?" had to be answered."""
    _turn(store, "user", "did you sleep well", seq=1)
    bench = _Bench(store, transport=None, start=_seeded_now(store))
    health = bench.jobs.health()
    assert health["enabled"]["replay"] is True
    assert health["enabled"]["belief"] is True
    assert health["phases"]["replay"] == {"refractory_s": 600.0, "offset_s": 150.0}
    assert health["phases"]["belief"] == {"refractory_s": 900.0, "offset_s": 600.0}
    # The seed is published and the fire is absent: 264's readable form of
    # "armed but has not run yet", which is what the two will read until
    # gx10-1's restart.
    assert set(health["last"]) >= {"replay", "belief"}
    assert "replay" not in health["fired"] and "belief" not in health["fired"]
    # Neither is in the writeback map: a replay prior and a conjecture are
    # banked, never voiced, so the drain has nothing of theirs to fold.
    assert set(health["writeback"]) == {"loom", "reverie", "preoccupation"}


def test_the_flip_adds_no_cost_the_other_faculties_do_not_already_pay():
    """Brief 332 build step (3): "nothing new".

    **AND IT NAMES THE BOUND MORE CAREFULLY THAN THE BRIEF DOES.** The brief
    says both "ride the reflective budget's existing per-pass cap". They do
    not: the reflective budget is the ARM budget in `curiosity.py`, keyed on
    `residents.FACULTY_PREFIXES`, and neither faculty is in it -- replay banks
    its prior in its own state row and belief writes conjectures, so neither
    mints a curiosity and neither can crowd loom, reverie or preoccupation out
    of their caps. What actually bounds them is the pair asserted here: the
    refractory, and the job's own `wall_cap_s` under `Scheduler._run_capped`.
    Both numbers predate this brief, which is the sense in which the flip is
    free.
    """
    assert residents.FACULTY_PREFIXES == ("loom-", "reverie-", "preoccupation-")
    assert not any(p.startswith(("replay", "belief")) for p in residents.ARM_PREFIXES)

    specs = {s.name: s for s in reflective.JOB_SPECS}
    # The pre-332 caps, unchanged: replay rides the 90 s the other model-calling
    # faculties ride, belief the 30 s of a deterministic pass.
    assert specs[reflective.REPLAY_JOB].wall_cap_s == 90
    assert specs[reflective.BELIEF_JOB].wall_cap_s == 30
    assert specs[reflective.REPLAY_JOB].quiet and specs[reflective.BELIEF_JOB].quiet
    # No new knob, and the way back is still one name each.
    assert reflective.KNOB_OF["replay"] == "BRAIN_MIND_REPLAY"
    assert reflective.KNOB_OF["belief"] == "BRAIN_MIND_BELIEF"
    #: 344 added the eighth, `BRAIN_MIND_RELIEF`, and this count is the pin
    #: that makes a new knob a deliberate act rather than a quiet one.
    assert reflective.KNOB_OF["relief"] == "BRAIN_MIND_RELIEF"
    #: 739 took `BRAIN_MIND_PREDICT` out with the retired faculty: seven.
    assert len(reflective.KNOB_OF) == 7
    # Both stay ARMED rather than ambient: `Scheduler.run_job` refuses a held
    # ambient job's fire BEFORE the handler runs, and an armed job that does
    # not run does not re-arm -- so marking either ambient would stop it for
    # the life of the process on the first reply. The yield rule is applied one
    # layer in, at the tier call, which `test_a_speaking_robot_still_stops_a_
    # replay_pass` drives.
    assert set(reflective.ARMED) == {
        reflective.LOOM_JOB, reflective.REVERIE_JOB, reflective.REPLAY_JOB,
        reflective.PREOCCUPATION_JOB, reflective.BELIEF_JOB,
    }


async def test_a_speaking_robot_still_stops_a_replay_pass(store):
    """The yield rule, on a faculty that is about to start firing for the first
    time. 6.1: "ambient consumers yield while the robot is speaking", and these
    jobs are armed rather than ambient, so the valve is asked at the tier call
    -- which means the hold has to be driven through `_pass` and not through
    `Scheduler.run_job`'s own `held()` gate to prove anything.

    A held pass does NOT stamp and does NOT reach the transport, so turning
    replay on cannot put a model call in front of Ryan's voice.
    """
    _turn(store, "user", "can you find my keys", seq=1)
    _turn(store, "assistant", "I looked on the table", seq=2)
    start = _seeded_now(store)
    transport, sent = _engine({"better_way": "a better way", "felt": 0.4})
    bench = _Bench(store, transport=transport, start=start)
    await bench.at(start + replay.OFFSET_S)
    bench.loop._hold.hold("speaking")
    await bench.fire(reflective.REPLAY_JOB)
    assert sent == [], "a held faculty reached the engine"
    assert bench.outcomes("replay") == {reflective.HELD: 1}
    assert "replay" not in bench.jobs.health()["fired"]
    assert bench.passes(replay.LEDGER_SOURCE) == []


def test_the_brief_and_the_audit_row_name_the_same_two_faculties():
    """A cheap guard on the one thing a reader of 4.3 has to get right: the
    two flipped names. `personality.md`'s audit row is the record a landing
    moves, and the brief moves it twice."""
    row = Path("docs/architecture/personality.md").read_text(encoding="utf-8")
    assert "BRAIN_MIND_REPLAY" in row and "BRAIN_MIND_BELIEF" in row
    assert set(reflective.ReflectiveConfig().enabled) == {
        "loom", "reverie", "replay", "preoccupation", "belief",
        "relief",
    }
    assert sorted(belief.EVENTS) == sorted(belief.PHRASES), \
        "belief renders a phrase per tallied event"
