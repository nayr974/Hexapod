"""The inner-voice loop against `docs/rules/mind-inner-voice.md`, sections 1-4.

Task 14 Part C: "the loop's cadence, dedupe, presence gating and delivery
reconciliation with a fake clock and a stub gateway". Delivery is
`test_mind_loop_deliver.py`; this file is the brief, the appraiser contract,
the presence gate and the effects.

Nothing here reaches a model or a clock: the store is a real SQLite file in
`tmp_path`, the gateway is a stub whose reply is scripted per test, and every
`now` is a number the test chooses.
"""

from __future__ import annotations

import ast
import inspect
import json
import re
import sqlite3

import brain.mind_loop.appraise as ap
import brain.mind_loop.brief as bf
import pytest
from brain.mind_loop import residents, route_effects
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.row_keys import HIS_TURN_SOURCES
from brain.store import Store
from mind.common import iso, read_state, write_state

from mind import mood as mood_engine
from mind import route as route_engine

pytestmark = pytest.mark.asyncio

#: A fixed instant, so every wall-clock rule in here is exact.
NOW = 1_788_000_000.0  # 2026-09-07 in America/Vancouver terms


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def room(store, *, people=1, unknowns=0, ok=True, ts=NOW, names=("Ryan",)):
    store.set(
        "state",
        "room_now",
        {
            "json": {
                "ts": iso(ts),
                "camera_ok": ok,
                "people": people,
                "unknowns": unknowns,
                "names": list(names),
            }
        },
        writer="test",
    )


class StubGateway:
    """`complete_json`, scripted. One reply per call, or one exception."""

    def __init__(self, replies=None, error: Exception | None = None) -> None:
        self.replies = list(replies or [])
        self.error = error
        self.requests: list[object] = []

    async def complete_json(self, req):
        self.requests.append(req)
        if self.error is not None:
            raise self.error
        return self.replies.pop(0) if self.replies else {}


def verdict(**kw):
    base = {"salience": 5, "drive": "curiosity", "impulse": "the light changed",
            "suggest": "note", "addressed": False}
    base.update(kw)
    return base


# --------------------------------------------------------------------------
# 1. presence (1.1's gate, with the Phase 4 inversion)
# --------------------------------------------------------------------------


PRESENCE_CASES = [
    # (name, row kwargs or None, expected present)
    ("no row at all fails OPEN until Phase 4", None, True),
    ("a fresh row with a person is present", {"people": 1}, True),
    ("a fresh row with only an unknown is present", {"people": 0, "unknowns": 1}, True),
    ("an empty room is not present", {"people": 0, "unknowns": 0}, False),
    ("a dark camera is not present", {"people": 1, "ok": False}, False),
    ("a stale row is not present", {"people": 1, "ts": NOW - 400.0}, False),
]


@pytest.mark.parametrize("name,kwargs,expected", PRESENCE_CASES, ids=[c[0] for c in PRESENCE_CASES])
def test_presence_gate(store, name, kwargs, expected):
    """`IV:103-122`, and the one inversion task 14's brief asks for.

    "a dead camera or presence daemon freezes room_now.json with its last
    roster ... Blind -> False (unknown biases to quiet)" is carried for every
    row that EXISTS; a MISSING row means perception has not been built yet
    (6.3) and reads as present.
    """
    if kwargs is not None:
        room(store, **kwargs)
    assert residents.present_now(store, NOW).present is expected


# --------------------------------------------------------------------------
# 2. the brief: order, the fence, and the numeric-free reorder
# --------------------------------------------------------------------------


def test_reorder_ships_unconditionally_and_fences_the_standing_lines():
    """`brief:372-378`, `407-422`: HAPPENING under the live read, standing
    below one fence, `TIME:` last."""
    out = bf.assemble(
        [
            "NOW: Ryan present",
            "HOOKS: an open question",
            "RECENT: nothing notable",
            "BACKDROP (standing)",
            "  WHO: Ryan",
            "TIME: Sun 14:02",
            "ME: mood=content",
        ]
    ).splitlines()
    assert out[0] == "NOW: Ryan present"
    assert out[-1].startswith("TIME:")
    fence = out.index(bf.FENCE)
    assert [line for line in out[:fence] if line.startswith(bf.STANDING_PREFIXES)] == []
    assert out[fence + 1:-1] == ["HOOKS: an open question", "BACKDROP (standing)", "  WHO: Ryan"]


def test_the_fence_text_is_verbatim():
    """`brief:372-373`. The v3 override refers to it by name (`prompt_v3:3`),
    so the wording is part of the prompt contract, not decoration."""
    assert bf.FENCE == (
        "— STANDING CONTEXT (standing, not this tick's news — weigh the live read "
        "above against it) —"
    )


def test_the_reorder_adds_no_number():
    """`brief:410`: "the _brief_key skip-if-unchanged keystone"."""
    lines = ["NOW: Ryan present", "HOOKS: q", "TIME: Sun 14:02"]
    before = sum(c.isdigit() for line in lines for c in line)
    after = sum(c.isdigit() for c in bf.assemble(lines))
    assert after == before


def test_section_order_is_the_rules_order():
    """Section 2.2's 27 sections, in the emitted order, all present."""
    names = [n for n, _ in bf.SECTIONS]
    assert names[0] == "NOW" and names[-1] == "TIME"
    assert len(names) == 27 and len(set(names)) == 27
    assert names.index("HAPPENING") > names.index("SCENE")
    assert names.index("HEARD") > names.index("RECENT")
    assert names.index("ME") > names.index("HEARD")


def test_the_brief_names_who_is_present_and_what_was_heard(store):
    room(store)
    write_state(
        store,
        residents.UTTERANCE_STATE,
        {"cursor": 5, "items": [{"ts": NOW - 30, "speaker": "Ryan", "text": "where did that go"}]},
        writer="test",
    )
    text, meta = bf.build(store, NOW)
    assert "NOW: Ryan" in text and "where did that go" in text
    assert meta["present"] is True and meta["people"] == ["Ryan"]
    assert meta["flags"]["live_call"] is False  # `brief:775`, hard-coded


def test_an_empty_room_still_produces_a_brief(store):
    room(store, people=0, unknowns=0)
    text, meta = bf.build(store, NOW)
    assert "no one present — empty room" in text
    assert meta["present"] is False


# --------------------------------------------------------------------------
# 3. the brief key: a normalisation list, not a hash (D11)
# --------------------------------------------------------------------------


KEY_CASES = [
    ("a relative age churns and must not re-trigger",
     "NOW: Ryan present\nRECENT: the mug moved 3m ago",
     "NOW: Ryan present\nRECENT: the mug moved 12m ago"),
    ("the wall clock in NOW is stripped",
     "NOW: Ryan present [local_time 14:02]",
     "NOW: Ryan present [local_time 14:03]"),
    ("the whole TIME line is stripped",
     "NOW: Ryan present\nTIME: Sun 14:02",
     "NOW: Ryan present\nTIME: Sun 21:47 — QUIET HOURS (23–8)"),
    ("dwell seconds are collapsed",
     "NOW: Ryan present 41s",
     "NOW: Ryan present 900s"),
    ("(seen) clauses are object-presence churn",
     "OBJECTS: a mug (seen); a book (seen); the lamp",
     "OBJECTS: a plant (seen); the lamp"),
    ("ON MY MIND must not re-trigger on its own",
     "NOW: Ryan present\nON MY MIND: the hall light",
     "NOW: Ryan present\nON MY MIND: the kitchen tap"),
    ("RHYTHM I'VE LEARNED must not re-trigger on its own",
     "NOW: Ryan present\nRHYTHM I'VE LEARNED: he plays music after five",
     "NOW: Ryan present\nRHYTHM I'VE LEARNED: he makes tea after five"),
]


@pytest.mark.parametrize("name,a,b", KEY_CASES, ids=[c[0] for c in KEY_CASES])
def test_brief_key_normalisation(name, a, b):
    """`IV:385-395`, the seven substitutions, one test each."""
    assert bf.brief_key(a) == bf.brief_key(b)


def test_brief_key_still_sees_real_news():
    """The dedupe gates churn, not change: "while someone is PRESENT the brief
    still churns through volatile words" (`IV:378-384`)."""
    assert bf.brief_key("NOW: Ryan present\nRECENT: nothing notable") != bf.brief_key(
        "NOW: Ryan present\nRECENT: the plant is gone"
    )


# --------------------------------------------------------------------------
# 4. the appraiser's JSON output contract (3.1)
# --------------------------------------------------------------------------


CONTRACT_CASES = [
    ("the five the prompt requires are accepted", verdict(), True),
    ("a missing salience rejects the whole appraisal", {**verdict(), "salience": None}, False),
    ("salience absent rejects the whole appraisal",
     {k: v for k, v in verdict().items() if k != "salience"}, False),
    ("a drive outside the six is rejected", verdict(drive="grumpy"), False),
    ("a suggest outside the four is rejected", verdict(suggest="shout"), False),
    ("a missing drive is rejected", {k: v for k, v in verdict().items() if k != "drive"}, False),
    ("an empty impulse is allowed in code", verdict(impulse=""), True),
    ("addressed absent defaults to False",
     {k: v for k, v in verdict().items() if k != "addressed"}, True),
    ("not an object at all is rejected", ["salience", 5], False),
]


@pytest.mark.parametrize("name,obj,ok", CONTRACT_CASES, ids=[c[0] for c in CONTRACT_CASES])
def test_json_contract(name, obj, ok):
    """`model:594-646`: only salience, drive and suggest are required in code."""
    assert (ap.validate(obj) is not None) is ok


def test_salience_is_clamped_not_rejected():
    """`model:643`: `int()`, then clamp 0..10."""
    assert ap.validate(verdict(salience=42)).salience == 10


def test_felt_unnamed_needs_both_fields():
    """`model:621-629`: the gist is kept only with a valid confidence."""
    assert ap.validate(verdict(felt_unnamed_gist="the quiet after he leaves")).felt_unnamed_gist \
        is None
    got = ap.validate(verdict(felt_unnamed_gist="the quiet after", felt_unnamed_conf=0.9))
    assert got.felt_unnamed_gist == "the quiet after" and got.felt_unnamed_conf == 0.9


def test_instantiates_id_must_be_in_this_ticks_kinds():
    """`IV:1899-1903`: "the orchestrator rejects any id not in this tick's
    candidate set"."""
    obj = verdict(instantiates_id="being shown to someone new", instantiates_conf=0.9)
    assert ap.validate(obj, kinds=("something else",)).instantiates_id is None
    assert ap.validate(obj, kinds=("being shown to someone new",)).instantiates_id == \
        "being shown to someone new"


def test_the_schema_requires_the_prompts_five_and_no_more():
    """The measured decision in `appraise.SCHEMA` (`bench/14/partC/02-schema-shape.txt`)."""
    assert ap.SCHEMA["required"] == ["salience", "drive", "impulse", "suggest", "addressed"]
    assert ap.SCHEMA["additionalProperties"] is False
    assert set(ap.SCHEMA["properties"]) == {
        "salience", "drive", "impulse", "suggest", "addressed",
        "felt_unnamed_gist", "felt_unnamed_conf", "instantiates_id", "instantiates_conf",
    }
    # `model:65-76`, the flat-only rule, now a schema constraint.
    assert all(p["type"] != "object" for p in ap.SCHEMA["properties"].values())


async def test_a_transport_failure_becomes_hold_and_still_writes_a_row(store):
    """`IV:2714-2736` (W3, 2026-06-13): "DON'T go dark"."""
    got, telemetry = await ap.appraise(
        StubGateway(error=RuntimeError("tier a refused")), "NOW: x", prompt="p"
    )
    assert got is None and telemetry["ok"] is False
    synthetic = ap.unreachable()
    assert (synthetic.salience, synthetic.drive, synthetic.suggest) == (0, "calm", "hold")
    assert synthetic.impulse == "(appraiser unreachable — holding)"


async def test_the_call_carries_the_rules_header(store):
    """3.3: Tier A, priority 1, the 10 s timeout, 90 max tokens; since brief
    721 the sampling table's JUDGING row (it was temperature 0.3)."""
    from brain.turn import sampling as table

    gateway = StubGateway([verdict()])
    await ap.appraise(gateway, "NOW: x", prompt="the prompt")
    req = gateway.requests[0]
    assert (req.tier, req.priority, req.deadline_s) == ("a", 1, ap.TIMEOUT_S)
    assert req.max_tokens == ap.MAX_TOKENS
    assert {k: getattr(req, k) for k in ("temperature", "top_p", "top_k",
                                         "presence_penalty")} == {
        **table.TABLE[table.JUDGING], "presence_penalty": None}
    assert req.messages[0] == {"role": "system", "content": "the prompt"}
    # `model:598-599`, verbatim.
    assert req.messages[1]["content"].endswith("\n\nRespond with ONLY the JSON.")


def test_the_recorded_eval_bank_validates_under_the_contract():
    """Task 14 Part C: "the JSON contract against recorded appraiser outputs
    from the evals directory if any are usable".

    There are none. `inner_voice_evals/` at `fae7481` holds `README.md`,
    `run_eval.py`, `scenario_bank.json` (26) and `holdout.json` (16), and
    `run_eval.py --out` writes its results to a path outside the repository --
    so no appraiser OUTPUT was ever committed. What the bank does carry is the
    `ideal_drive` / `ideal_suggest` / `ideal_salience` triple per scenario,
    which is an appraisal in the contract's own vocabulary. This asserts the
    contract accepts every one of them, so a triple the bank considers correct
    can never be rejected by `validate`. The live half -- the same 16 briefs
    through the real Tier A -- is `bench/14/partC/appraiser_probe.py`.
    """
    path = _holdout_path()
    if path is None:
        pytest.skip("RRRobot's holdout bank is not on this box")
    bank = json.loads(path.read_text(encoding="utf-8"))
    assert len(bank) == 16
    for scenario in bank:
        got = ap.validate(
            {
                "salience": scenario["ideal_salience"],
                "drive": scenario["ideal_drive"],
                "suggest": scenario["ideal_suggest"],
                "impulse": scenario.get("ideal_impulse_qualities", "")[:120],
                "addressed": False,
            }
        )
        assert got is not None, scenario["id"]
        assert got.drive == scenario["ideal_drive"]
        assert got.suggest == scenario["ideal_suggest"]


def _holdout_path():
    import pathlib
    import subprocess

    path = pathlib.Path(__file__).resolve().parents[2] / "bench" / "14" / "partC" / "holdout.json"
    if path.is_file():
        return path
    repo = pathlib.Path.home() / "Repos" / "RRRobot"
    if not (repo / ".git").exists():
        return None
    try:
        raw = subprocess.run(
            ["git", "-C", str(repo), "show",
             "fae7481:workspace-engines/scripts/inner_voice_evals/holdout.json"],
            capture_output=True, check=True, timeout=20,
        ).stdout
    except Exception:  # noqa: BLE001
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return path


# --------------------------------------------------------------------------
# 5. route and effects (4.1, 4.2, D8)
# --------------------------------------------------------------------------


def seed_mood(store, **kw):
    state = mood_engine.fresh_state(NOW, alone=False)
    state.update(kw)
    write_state(store, mood_engine.STATE, state, writer="test")
    return state


def test_a_feel_verdict_raises_the_drives_episode_at_the_salience_intensity(store):
    """4.2 + `IV:2298-2301`: tag from `_DRIVE_AFFECT`, intensity from salience."""
    seed_mood(store)
    got = ap.validate(verdict(drive="social", suggest="feel", salience=5))
    ctx = route_effects.LoopContext(now=NOW)
    done = route_effects.apply(store, got, {"tier": "feel", "lane": "connection"}, ctx)
    assert done["feel"] == {"tag": "affectionate", "intensity": 0.4}
    episodes = read_state(store, mood_engine.STATE)["episodes"]
    assert episodes["affectionate"]["nuance"] == "the light changed"
    assert episodes["affectionate"]["source"] == "inner_voice"


def test_the_feel_deltas_are_computed_and_ignored(store):
    """D8: `_decision_for` computes `dvalence`/`darousal`; `execute()` never
    reads them. They are recorded on the row so the fact is queryable."""
    seed_mood(store)
    got = ap.validate(verdict(drive="play", suggest="feel", salience=5))
    before = mood_engine.slow_layer(read_state(store, mood_engine.STATE))
    done = route_effects.apply(store, got, {"tier": "feel"}, route_effects.LoopContext(now=NOW))
    assert done["feel_deltas_ignored"] == {"dv": 0.2, "da": 0.15}
    # The valence did not move by dv: only the episode was raised. BRIEF 627:
    # the episode moves the FAST layer by its own push (627's tests); the slow
    # layer, where a dv would land, is untouched.
    after = read_state(store, mood_engine.STATE)
    assert mood_engine.slow_layer(after) == before
    tag = done["feel"]["tag"]
    k = mood_engine.FAST_EPISODE_GAIN * done["feel"]["intensity"]
    assert after["fast_valence"] == pytest.approx(
        k * mood_engine.EPISODE_DIRECTION[tag][0], abs=1e-3)
    row = store.query("ledger", where={"source": "route"}, order="id desc", limit=1)[0]
    assert row["json"]["effects"]["feel_deltas_ignored"] == {"dv": 0.2, "da": 0.15}


FEEL_INTENSITY_CASES = [(0, 0.2), (1, 0.24), (5, 0.4), (10, 0.6), (20, 0.6)]


@pytest.mark.parametrize("salience,expected", FEEL_INTENSITY_CASES)
def test_feel_intensity_curve(salience, expected):
    """`IV:2298-2301`: `clamp(0.2 + 0.04 * salience, 0.2, 0.6)`."""
    assert round(route_effects.feel_intensity(salience), 3) == expected


def test_felt_unnamed_admits_a_moment_at_conf_08_regardless_of_tier(store):
    """`IV:1830-1844`, `IV:1838`: "Record-only; never behaviour"."""
    got = ap.validate(
        verdict(suggest="hold", felt_unnamed_gist="the quiet after he leaves",
                felt_unnamed_conf=0.85)
    )
    route_effects.apply(store, got, {"tier": "hold"}, route_effects.LoopContext(now=NOW))
    rows = store.query("ledger", where={"source": "memory"}, order="id desc", limit=1)
    assert rows[0]["json"]["event"] == "mark_moment"
    assert rows[0]["json"]["source"] == "felt_unnamed"
    assert rows[0]["json"]["moment"] == "the quiet after he leaves"


def test_a_low_confidence_felt_unnamed_admits_nothing(store):
    got = ap.validate(
        verdict(felt_unnamed_gist="a kind of moment", felt_unnamed_conf=0.5)
    )
    route_effects.apply(store, got, {"tier": "note"}, route_effects.LoopContext(now=NOW))
    assert store.query("ledger", where={"source": "memory"}) == []


def test_the_curiosity_bubble_is_off_by_default_and_gated_when_on(store):
    """`IV:58-69`, `IV:2934-2957`: env default off; floor 4, 90 s attempt
    cooldown, 1200 s create refractory -- and rule 144's cold start, which
    seeds `last_curiosity_create_at` to `now` so nothing bubbles for the first
    twenty minutes after a restart."""
    got = ap.validate(verdict(suggest="note", salience=6, impulse="why does that flicker"))
    route_effects.apply(store, got, {"tier": "note"}, route_effects.LoopContext(now=NOW))
    assert store.query("state", where={"key": {"like": "curiosity.%"}}) == []

    # On, but inside the cold start's own refractory: still nothing.
    cold = route_effects.apply(
        store, got, {"tier": "note"}, route_effects.LoopContext(now=NOW), curiosity_create=True
    )
    #: BRIEF 486: the windows are pressure; salience 6 is held by it.
    assert cold["curiosity"]["skipped"].startswith(route_effects.CURIOSITY_HELD_BY), cold

    later = NOW + route_effects.CURIOSITY_CREATE_REFRACT_S + 1.0
    done = route_effects.apply(
        store, got, {"tier": "note"}, route_effects.LoopContext(now=later), curiosity_create=True
    )
    assert done["curiosity"] == "curiosity.why-does-that-flicker"
    rows = residents.read_curiosities(store)
    assert rows[0]["question"] == "why does that flicker" and rows[0]["status"] == "open"

    # The create's pressure then holds the next plain one off (BRIEF 486).
    again = route_effects.apply(
        store, got, {"tier": "note"},
        route_effects.LoopContext(now=later + 100.0), curiosity_create=True,
    )
    assert again["curiosity"]["skipped"].startswith(route_effects.CURIOSITY_HELD_BY), again


def test_below_the_curiosity_floor_nothing_is_attempted(store):
    write_state(store, route_engine.STATE, route_engine.cold_start(), writer="test")
    got = ap.validate(verdict(suggest="note", salience=3, impulse="a small thing"))
    done = route_effects.apply(
        store, got, {"tier": "note"}, route_effects.LoopContext(now=NOW), curiosity_create=True
    )
    assert done["curiosity"] == {"skipped": "salience 3 < floor 4"}


def test_a_dup_impulse_downgrades_a_note_to_hold(store):
    """`IV:2856-2859`: "a `note` verdict on a dup impulse is downgraded to
    `hold` and not filed"."""
    got = ap.validate(verdict(suggest="note"))
    ctx = route_effects.LoopContext(now=NOW, dup_impulse=True)
    assert route_effects.resolve(store, got, ctx)["tier"] == "hold"


def test_an_act_marks_the_lane_and_writes_a_route_row(store):
    write_state(
        store, residents.NEED_STATE,
        {"lane": "connection", "levels": {"connection": 0.9}, "bands": {"connection": "high"}},
        writer="test",
    )
    got = ap.validate(verdict(drive="social", suggest="act", salience=8))
    ctx = route_effects.LoopContext(now=NOW, lane="connection")
    route_effects.apply(store, got, {"tier": "act", "lane": "connection"}, ctx)
    assert read_state(store, residents.NEED_STATE)["acted_at"]["connection"] == NOW
    row = store.query("ledger", where={"source": "route"}, order="id desc", limit=1)[0]
    assert row["json"]["tier"] == "act" and row["json"]["drive"] == "social"


def test_told_silent_is_captured_from_what_was_heard(store):
    """`IV:2134-2157`: the regex over utterances within two ticks."""
    write_state(
        store, residents.UTTERANCE_STATE,
        {"cursor": 1, "items": [{"ts": NOW - 5, "speaker": "Ryan", "text": "not now please"}]},
        writer="test",
    )
    assert route_effects.capture_told_silent(store, NOW) is True
    assert read_state(store, route_engine.STATE)["told_silent_at"] == NOW


# --------------------------------------------------------------------------
# 6. the residents (1.2)
# --------------------------------------------------------------------------


def add_turn(store, text, *, role="user", source="voice", speaker="Ryan", session="reachy"):
    return store.append(
        "turns",
        {"session_id": session, "role": role, "text": text, "speaker": speaker, "source": source},
        writer="test",
    )


def test_mining_never_replays_history_on_first_sight(store):
    """`RU:94-142`: "first sight starts at MAX(id) (never replays history)"."""
    for i in range(3):
        add_turn(store, f"old line {i}")
    first = residents.mine_utterances(store, NOW)
    assert first["items"] == [] and first["cursor"] == 3
    add_turn(store, "something new")
    second = residents.mine_utterances(store, NOW)
    assert [i["text"] for i in second["items"]] == ["something new"]
    assert second["cursor"] == 4


# -- task 185 step 2: the source filter is seen to KEEP, not only to drop ----
#
# `residents.py:197` has been measured dropping 0 of 3 and had never been seen
# to KEEP anything: a zero from a working filter and a zero from an empty
# population read identically. So this drives EVERY state the `turns.source`
# CHECK allows -- read off the store's own schema, not retyped -- and asserts
# the kept set as an EQUALITY over the whole set.
#
# THE DESIGN LINE, for `overheard` specifically: `docs/rules/mind-inner-voice.md:75`,
# "Utterance mining | every spin: tail ... `turns` (role user, VIA VOICE/WEB)
# above an id cursor". The design is NOT silent -- it names the two channels --
# and it carries `overheard` elsewhere on purpose: `mind-inner-voice.md:148`
# and `:424` surface "OVERHEARD (nearby talk, not addressed to me)" as its own
# brief block, fed from `overheard.jsonl`, not from the utterance tail.
# `overheard` is another human; mining it here would file somebody else's
# sentence as a thing Ryan said.
# ---------------------------------------------------------------------------


def _turns_source_check_values(store) -> set[str]:
    """The `turns.source` CHECK, read off the running schema.

    Not retyped: an eighth value appended by a later migration lands in this
    set, is driven through the filter below, and fails the equality naming
    itself -- which is the only way this test can stay a census.
    """
    conn = sqlite3.connect(f"file:{store.path}?mode=ro", uri=True)
    try:
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='turns'"
        ).fetchone()[0]
    finally:
        conn.close()
    body = sql.split("source", 1)[1].split("IN", 1)[1].split(")", 1)[0]
    found = set(re.findall(r"'([a-z_]+)'", body))
    assert found, f"the turns.source CHECK was not parsed out of: {body!r}"
    return found


def test_mining_keeps_voice_and_web_and_drops_every_other_source(store):
    """TASK 185 STEP 2. Nine states (brief 429), a closed enumeration, an exact keep set.

    `docs/rules/mind-inner-voice.md:75` ("role user, via voice/web") is the
    design; `row_keys.HIS_TURN_SOURCES` is its one spelling.
    """
    allowed = _turns_source_check_values(store)
    assert allowed == {"voice", "web", "overheard", "social",
                       "presence", "iv_proposal", "iv_proposal_deliver",
                       "inner_life", "timer"}, allowed
    # NINE VALUES, TEN STATES: NULL is legal and is its own case (task 163);
    # brief 429's migration 0023 appended `inner_life`, brief 535's 0025 `timer`.
    states = sorted(allowed) + [None]
    assert len(states) == 10

    residents.mine_utterances(store, NOW)  # first sight: the cursor, no items
    written = {}
    for source in states:
        label = source or "null"
        text = f"a synthesised line written on the {label} path"
        written[text] = source
        add_turn(store, text, source=source)
    assert len(written) == 10, "the population is ten distinct rows, not zero"

    got = residents.mine_utterances(store, NOW)
    kept = {i["text"] for i in got["items"]}

    expected = {t for t, src in written.items() if src in HIS_TURN_SOURCES}
    assert len(expected) == 2, "the denominator: two of the nine could be kept"
    assert kept == expected, (
        f"kept {sorted(kept)}; expected exactly the voice and web rows"
    )
    assert {written[t] for t in kept} == set(HIS_TURN_SOURCES)
    assert got["mined"] == 2
    # and the drop side, as a count with its denominator rather than a shape
    assert len(written) - len(kept) == 8


def test_mining_drops_overheard_because_it_is_another_human(store):
    """The one the brief would not let me guess. `mind-inner-voice.md:75` names
    voice/web; `:148` and `:424` give `overheard` its own brief block fed from
    `overheard.jsonl`. So it is DROPPED here -- and the control beside it is a
    `voice` row through the same call, so the drop is not an empty read."""
    residents.mine_utterances(store, NOW)
    add_turn(store, "someone else in the room mentioned the back door",
             source="overheard")
    add_turn(store, "the control line, spoken straight at the robot", source="voice")
    got = residents.mine_utterances(store, NOW)
    assert [i["text"] for i in got["items"]] == [
        "the control line, spoken straight at the robot"
    ]
    assert "overheard" not in HIS_TURN_SOURCES


def test_the_cursor_advances_past_a_rejected_row(store):
    """`residents.py:188` stamps `fresh_cursor` BEFORE the source test, so a
    dropped row is never re-offered. Asserted because it is the behaviour that
    makes a filter bug permanent rather than self-healing."""
    residents.mine_utterances(store, NOW)
    dropped = add_turn(store, "the robot's own impulse", source="social")
    got = residents.mine_utterances(store, NOW)
    assert got["items"] == []
    assert got["cursor"] == dropped, "the cursor moved past the row it dropped"
    assert residents.mine_utterances(store, NOW)["mined"] == 0


def test_the_filter_has_one_spelling_not_three(store):
    """TASK 185 STEP 2. `test_inner_life.py:237` pins `HIS_TURN_SOURCES` to
    `quiet_gate.RYAN_SOURCES` -- two literals, which cannot see a THIRD copy,
    and `residents.py` held one until this task. This asserts the filter reads
    the constant rather than a tuple that happens to match today.
    """
    # `ast.unparse` round-trips the CODE and drops every comment, so the
    # explanatory comment at the filter -- which quotes the old literal -- is
    # not what this passes or fails on.
    code = ast.unparse(ast.parse(inspect.getsource(residents.mine_utterances)))
    assert "HIS_TURN_SOURCES" in code
    assert "'voice'" not in code and "'web'" not in code, "the third copy is back"


def test_mining_drops_system_shaped_lines(store):
    """`RU:42-62`."""
    residents.mine_utterances(store, NOW)  # set the cursor
    for text in ("[laughs]", "## a heading", "HEARTBEAT", "STAY_SILENT", "a real thing"):
        add_turn(store, text)
    got = residents.mine_utterances(store, NOW)
    assert [i["text"] for i in got["items"]] == ["a real thing"]


def test_mining_is_forward_only_across_calls(store):
    residents.mine_utterances(store, NOW)
    add_turn(store, "one")
    residents.mine_utterances(store, NOW)
    assert residents.mine_utterances(store, NOW)["mined"] == 0


def test_the_heard_window_is_1200_s_and_four_items(store):
    """`RU:145-150`."""
    items = [{"ts": NOW - 60 * n, "speaker": "Ryan", "text": f"line {n}"} for n in range(10, 0, -1)]
    write_state(store, residents.UTTERANCE_STATE, {"cursor": 1, "items": items}, writer="test")
    got = residents.heard_window(store, NOW)
    assert len(got) == 4 and got[-1]["text"] == "line 1"
    old = [{"ts": NOW - 3000, "speaker": "Ryan", "text": "ancient"}]
    write_state(store, residents.UTTERANCE_STATE, {"cursor": 1, "items": old}, writer="test")
    assert residents.heard_window(store, NOW) == []


BACKCHANNELS = ["ok", "yeah", "thanks", "mm", "right", "hi"]


@pytest.mark.parametrize("text", BACKCHANNELS)
def test_backchannels_are_not_sent_to_the_intent_extractor(text):
    """`IV:2475-2493`: "skipped for backchannels"."""
    assert residents.extractable(text) is False


def test_a_real_statement_is_sent_to_the_intent_extractor():
    assert residents.extractable("I'll water the plants tonight") is True


async def test_intent_extraction_is_capped_at_three_per_spin(store):
    """`IV:2480`: "cap fan-out: <=3 extract calls/tick (anti-wedge)"."""
    items = [
        {"ts": NOW, "speaker": "Ryan", "text": f"I'll do the thing number {n}", "seen": False}
        for n in range(6)
    ]
    write_state(store, residents.UTTERANCE_STATE, {"cursor": 1, "items": items}, writer="test")
    gateway = StubGateway([{"intent": f"do thing {n}", "fulfilling": []} for n in range(6)])
    got = await residents.extract_intents(store, gateway, NOW)
    assert got["considered"] == 3 and got["called"] == 3
    assert len(read_state(store, route_engine.STATE)["intents"]) == 3


async def test_a_deferred_cue_also_lands_in_the_durable_ledger(store):
    """Rule 147 / review #16: "a deferred commitment would die there unseen"."""
    write_state(
        store, residents.UTTERANCE_STATE,
        {"cursor": 1,
         "items": [{"ts": NOW, "speaker": "Ryan",
                    "text": "I'll water the plants tomorrow", "seen": False}]},
        writer="test",
    )
    gateway = StubGateway([{"intent": "water the plants", "fulfilling": ["watering can"]}])
    got = await residents.extract_intents(store, gateway, NOW)
    assert got["durable"] == 1
    durable = read_state(store, route_engine.DURABLE_STATE)["intents"]
    assert durable[0]["when_hint"] == "tomorrow" and durable[0]["status"] == "open"


LANE_CASES = [
    ("below the floor elects nothing", {"social": 0.1}, None),
    ("above the floor elects the lane", {"social": 0.5}, "connection"),
    ("restless is the stimulation lane", {"restless": 0.6}, "stimulation"),
    ("competence is the growth lane", {"competence": 0.8}, "growth"),
]


@pytest.mark.parametrize("name,levels,lane", LANE_CASES, ids=[c[0] for c in LANE_CASES])
def test_lane_election(name, levels, lane):
    """`IV:1731-1792`: floor 0.30."""
    assert residents.elect_lane(levels, {}, NOW)["lane"] == lane


def test_a_lane_is_held_until_025_and_stolen_only_after_the_dwell():
    """`IV:1695-1700`: hold until 0.25, steal margin 0.15, dwell 300 s."""
    first = residents.elect_lane({"social": 0.5}, {}, NOW)
    assert first["lane"] == "connection"
    # A stronger rival inside the dwell does not steal it.
    held = residents.elect_lane({"social": 0.4, "restless": 0.9}, first, NOW + 100.0)
    assert held["lane"] == "connection" and held["why"] == "held"
    # After the dwell, with the margin, it does.
    stolen = residents.elect_lane({"social": 0.4, "restless": 0.9}, first, NOW + 400.0)
    assert stolen["lane"] == "stimulation" and stolen["why"] == "stolen"


BAND_CASES = [(0.75, None, "high"), (0.68, "high", "high"), (0.68, "low", "moderate"),
              (0.1, None, "low"), (0.64, "high", "moderate")]


@pytest.mark.parametrize("level,was,expected", BAND_CASES)
def test_the_high_band_has_hysteresis(level, was, expected):
    """`IV:1644`: on at 0.7, off at 0.65."""
    assert residents.band(level, was) == expected


# --------------------------------------------------------------------------
# 7. the loop: presence gating, the dedupe, and one whole tick
# --------------------------------------------------------------------------


def make_loop(store, gateway, **kw):
    cfg = MindConfig(enabled=True, prompts_root="prompts", **kw)
    loop = MindLoop(store=store, gateway=gateway, config=cfg, clock=lambda: NOW)
    loop._prompt = "the appraiser prompt"
    return loop


async def test_the_appraise_job_makes_no_model_call_when_nobody_is_present(store):
    """`IV:2583-2590`: "the alone branch only persists ... no model calls"."""
    room(store, people=0, unknowns=0)
    gateway = StubGateway([verdict()])
    got = await make_loop(store, gateway).tick_appraise()
    assert got["skipped"] == "absent" and gateway.requests == []


async def test_the_brief_key_dedupe_skips_the_second_identical_tick(store):
    """`IV:2709-2713`, D11: equal key, no model call."""
    room(store)
    seed_mood(store)
    gateway = StubGateway([verdict(), verdict()])
    loop = make_loop(store, gateway)
    first = await loop.tick_appraise()
    assert "skipped" not in first and len(gateway.requests) == 1
    second = await loop.tick_appraise()
    assert second["skipped"] == "brief-key unchanged" and len(gateway.requests) == 1
    assert loop.counters.deduped == 1


async def test_a_changed_brief_appraises_again(store):
    room(store)
    seed_mood(store)
    gateway = StubGateway([verdict(), verdict()])
    loop = make_loop(store, gateway)
    residents.mine_utterances(store, NOW)  # first sight: the cursor, no items
    await loop.tick_appraise()
    add_turn(store, "the plant is gone")
    residents.mine_utterances(store, NOW)
    await loop.tick_appraise()
    assert len(gateway.requests) == 2 and loop.counters.appraised == 2


async def test_a_held_loop_does_not_appraise(store):
    """Part D's valve, reported by Part C and set by Part D."""
    room(store)
    loop = make_loop(store, StubGateway([verdict()]))
    loop.hold(True, "speaking")
    got = await loop.tick_appraise()
    assert got == {"skipped": "held"} and loop.counters.held == 1
    assert loop.health()["hold"]["held"] is True


async def test_one_whole_tick_writes_an_appraiser_row_and_a_route_row(store):
    room(store)
    seed_mood(store)
    # Rule 144's cold start seeds `last_feel_at = now`, so a fresh route would
    # turn this feel into a hold on the 45 s refractory (rule 136). This test
    # is about the tick's two rows, so the route is seeded already warm.
    write_state(store, route_engine.STATE, route_engine.cold_start(), writer="test")
    loop = make_loop(store, StubGateway([verdict(suggest="feel", drive="curiosity")]))
    got = await loop.tick_appraise()
    assert got["tier"] == "feel"
    assert store.query("ledger", where={"source": "appraiser"})[0]["json"]["event"] == "appraisal"
    assert store.query("ledger", where={"source": "route"})[0]["json"]["tier"] == "feel"
    health = loop.health()
    # Defect D-D2 (`docs/results/14-mind-slice-1.md` D.9.6, fixed in D.10):
    # `tier` is the tier the call ran on and `route` is the verdict. The live
    # value was `{"tier": "hold", ...}`, and `hold` is not a tier.
    assert health["last_appraisal"]["route"] == "feel"
    assert health["last_appraisal"]["tier"] == "a"
    row = store.get("state", "mind.appraisal")["json"]
    assert row["tier"] == "a" and row["route"] == "feel"
    assert health["counters"]["appraised"] == 1


async def test_an_unreachable_appraiser_still_writes_a_status_row(store):
    """`IV:2714-2736`, again, through the job."""
    room(store)
    loop = make_loop(store, StubGateway(error=RuntimeError("tier a is down")))
    got = await loop.tick_appraise()
    assert got == {"tier": "hold", "why": "appraiser unreachable"}
    row = store.query("ledger", where={"source": "appraiser"}, order="id desc", limit=1)[0]
    assert row["json"]["appraisal"]["impulse"] == "(appraiser unreachable — holding)"
    # D-D2: an unreachable appraiser still ran on a tier, and the verdict is
    # the hold. Both names, both true.
    health = loop.health()["last_appraisal"]
    assert health["route"] == "hold" and health["tier"] == "a"


async def test_the_route_job_decays_pressure_with_no_bid(store):
    """1.1's alone branch: "decays pressure, sleeps"."""
    state = route_engine.cold_start(NOW)
    state["pressure"] = {"social": 8.0}
    state["last_tick_at"] = NOW
    write_state(store, route_engine.STATE, state, writer="test")
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                    clock=lambda: NOW + route_engine.PRESSURE_HALFLIFE_S)
    got = await loop.tick_route()
    assert got["why"] == "no bid"
    assert round(got["pressure"]["social"], 3) == 4.0


async def test_the_residents_job_mines_and_elects(store):
    add_turn(store, "seed")
    residents.mine_utterances(store, NOW)
    add_turn(store, "I'll get to that")
    write_state(store, residents.DRIVES_STATE, {"levels": {"social": 0.8}}, writer="test")
    loop = make_loop(store, StubGateway([{"intent": "", "fulfilling": []}]))
    got = await loop.tick_residents()
    assert got["mined"] == 1 and got["lane"] == "connection"
    assert got["push"] == "spool empty"


def test_health_reports_the_loop_state_and_the_hold(store):
    loop = make_loop(store, StubGateway())
    health = loop.health()
    assert health["enabled"] is True
    assert health["appraiser"] == {"tier": "a", "priority": 1, "timeout_s": 10.0,
                                   "max_tokens": 90}
    #: CARRIED (task 171's follow-up): the two sleep counters joined this
    #: block, and they are asserted BY NAME here rather than loosened to a
    #: subset -- a key-set assertion that stops being exact stops being the
    #: thing that caught this.
    assert health["proposals"] == {"pending": {}, "made": 0, "delivered": 0,
                                   "consumed": 0, "declined": 0,
                                   "asleep": 0, "asleep_unreadable": 0}
    # Task 14 Part D filled the placeholder this used to assert. The valve is
    # `brain.scheduler.hold.SpeechHold`; `tests/rules/test_yield.py` is its
    # own suite, and what this file still owns is that `/health.mind` reports
    # it and that an idle loop is not held.
    assert health["hold"]["held"] is False
    assert health["hold"]["active"] is False
    assert health["hold"]["since"] is None and health["hold"]["reason"] == ""
    assert health["hold"]["held_count"] == 0
    assert set(health) >= {"last_appraisal", "last_tick", "need_lane", "counters"}


def test_the_job_table_is_the_rules_cadences():
    """1.1's `TICK_INTERVAL_S`, 1.2's rhythm cap, and the mind-affect preamble."""
    from brain.mind_loop.loop import JOB_SPECS

    by_name = {s.name: s for s in JOB_SPECS}
    assert by_name["mind_appraise"].every_s == 10  # `IV:83`
    assert by_name["mind_route"].every_s == 10  # 1.1, the alone branch
    assert by_name["mind_residents"].every_s == 10  # 1.2, "every spin"
    assert by_name["mind_rhythm"].every_s == 60  # `IV:2501-2507`
    assert by_name["mind_mood"].every_s == 900  # jobs.yaml:35
    assert by_name["mind_soma"].every_s == 600  # jobs.yaml:41
    assert by_name["mind_drives"].every_s == 600
    #: TASK 300: `mind_taste` is no longer in `JOB_SPECS`. It moved to
    #: `knob_jobs` with the classifier it was always waiting for, so the
    #: cadence is asserted on the knob-gated spec below and the job's ABSENCE
    #: without the knob is asserted in task 300's own arms.
    assert "mind_taste" not in by_name
    # The armed jobs have no schedule of their own (task 12 Part D's shape).
    assert by_name["mind_propose"].scheduled is False
    assert by_name["mind_deliver"].scheduled is False
    # Quiet where the rules say the job ticks often (contract rule 2).
    quiet = {s.name for s in JOB_SPECS if s.quiet}
    # `mind_presence` joined them in task 31 Part B.6: a frequent job whose `jobs`
    # row says everything its scheduler history would.
    assert quiet == {"mind_rhythm", "mind_route", "mind_appraise", "mind_residents",
                     "mind_propose", "mind_deliver", "mind_presence"}
    #: **TASK 143 ITEM 2: ONE SECOND, AND NO LONGER `TICK_S`.** It read 10 here
    #: with the other three, and 6.0 s of the 16.5 s arrival greeting of
    #: 2026-10-05 06:16 was this poll (`wake` 06:16:25.268Z,
    #: `wake_delivered` 06:16:31.249Z). The period is a DELIVERY LATENCY on
    #: something Ryan is waiting for, which none of the other three are, so it is
    #: the only one that moved; `tests/rules/test_presence_greeting_latency.py`
    #: holds the pair (its own period, the other three on `TICK_S`) and the cost.
    assert by_name["mind_presence"].every_s == 1
    assert by_name["mind_presence"].every_s != by_name["mind_route"].every_s
    # Every one of them has a handler.
    loop = MindLoop(store=None, gateway=None, config=MindConfig(enabled=True))
    assert set(by_name) <= set(loop.handlers())
    #: TASK 137 E1: the handler table also carries the KNOB-GATED jobs, which are
    #: not in `JOB_SPECS` because they are not registered unconditionally. The
    #: equality this line used to assert was the right check while every job was
    #: unconditional; widened to a subset it would stop noticing a spec with no
    #: handler, so the extras are named instead and the set is still exact.
    #: EVERY knob on, so the set is the whole of the knob-gated jobs rather than one
    #: knob's share: with only `social_speech` set this read `{mind_agenda}` and
    #: task 138's `social_interpret` broke it, which is the assertion doing its job.
    armed = MindLoop(store=None, gateway=None,
                     config=MindConfig(enabled=True, social_speech=True,
                                       social_interpret=True,
                                       taste_verdicts=True))
    assert set(loop.handlers()) - set(by_name) == {
        spec.name for spec in armed.knob_jobs()}
    assert set(loop.handlers()) - set(by_name) == {
        "mind_agenda", "social_interpret", "mind_taste",
        "mind_activities"}
    #: TASK 300: the cadence the mind-affect preamble gives, asserted where
    #: the spec now lives (`jobs.yaml:53`), with the wall cap brief 300 step 3
    #: names.
    taste_spec = next(s for s in armed.knob_jobs() if s.name == "mind_taste")
    assert taste_spec.cron == "*/15 6-22 * * *"
    assert taste_spec.misfire == "skip" and taste_spec.wall_cap_s == 60
    # The appraiser's wall cap must exceed its own deadline.
    assert by_name["mind_appraise"].wall_cap_s > ap.TIMEOUT_S


async def test_the_jobs_register_on_a_real_scheduler(store):
    """`Scheduler.add_job`, the integration probes' own path (task 12 Part D)."""
    import datetime as _dt
    from zoneinfo import ZoneInfo

    from brain.mind_loop.loop import JOB_SPECS
    from brain.scheduler import FakeTime, JobLedger, Scheduler, load_jobs

    time = FakeTime(_dt.datetime(2026, 9, 7, 9, 0, tzinfo=ZoneInfo("America/Vancouver")))
    scheduler = Scheduler(
        jobs=load_jobs(), handlers={}, ledger=JobLedger(store), time=time
    )
    loop = make_loop(store, StubGateway())
    registered = loop.attach(scheduler)
    # Eleven here (ten, plus task 31 Part B.6's `mind_presence`), then task 18
    # Part C's nine (`brain/mind_loop/reflective.py`) and Part D's one
    # (`brain/mind_loop/briefing_music.py`, the scrobble), each registered from
    # its own additive call site at the end of `attach`.
    assert registered[:len(JOB_SPECS)] == [spec.name for spec in JOB_SPECS]
    #: 318: TWENTY-ONE. `mind_activities` is registered from `knob_jobs` and
    #: its knob DEFAULTS ON (RYAN-DECISIONS 26 answer 4), so it is in every
    #: arm whose config does not turn it off -- the first knob job that is.
    #: 364: TWENTY-TWO. `mind_say` is registered from its own additive call
    #: site in `attach` and has NO knob (decision 83), so it is in every arm.
    #: 535: TWENTY-THREE. `mind_timers`, the timers' firing, with no knob.
    #: 538: TWENTY-FOUR. `mind_room_tasks`, the room raise, with no knob.
    #: 739: one fewer: `mind_predict` is retired.
    assert len(registered) == 23
    assert "mind_timers" in registered
    assert "mind_room_tasks" in registered
    assert "mind_say" in registered
    assert "mind_music_scrobble" in registered
    names = {j["name"] for j in scheduler.health()["jobs"]}
    assert {"mind_appraise", "mind_deliver", "mind_loom"} <= names
    assert "mind_predict" not in names, "739: retired"
    # A job with no schedule is not in the due table until something arms it.
    assert scheduler.next_fire("mind_deliver") is None
    loop._arm("mind_deliver", 0.0)
    assert scheduler.next_fire("mind_deliver") is not None


# ---------------------------------------------- task 20 Part B.2 and B.3


def test_on_my_mind_renders_the_strongest_live_preoccupation(store):
    """[rule 21] "`ON MY MIND:` | a live preoccupation | 120 chars".

    Task 18 Part C.5 built `preoccupation.alive()` and left the call owed, so
    the section emitted nothing while the concerns existed. Task 20 Part B.2 is
    the one call in `brief.read_inputs`.
    """
    import time

    from mind import preoccupation

    now = time.time()
    write_state(
        store,
        preoccupation.STATE,
        {"concerns": [
            {"text": "the quiet one", "strength": 0.3, "ts": now},
            {"text": "whether the new voice sounds like me", "strength": 0.95, "ts": now},
        ]},
        writer="test",
    )
    lines = bf._on_my_mind_line(bf.read_inputs(store, now))
    assert lines == ["ON MY MIND: whether the new voice sounds like me"]


def test_on_my_mind_is_silent_with_no_live_concern(store):
    """A section with no producer emits nothing, as it did before B.2."""
    import time

    assert bf._on_my_mind_line(bf.read_inputs(store, time.time())) == []


def test_on_my_mind_is_capped_at_120_chars(store):
    """[rule 21] "120 chars"."""
    import time

    from mind import preoccupation

    now = time.time()
    write_state(store, preoccupation.STATE,
                {"concerns": [{"text": "x" * 400, "strength": 0.9, "ts": now}]}, writer="test")
    line = bf._on_my_mind_line(bf.read_inputs(store, now))[0]
    assert len(line) <= len("ON MY MIND: ") + bf.ON_MY_MIND_CHARS


def test_mark_moment_and_admit_moment_write_the_same_payload(store):
    """[task 18 C9, done in task 20 B.3] "the moment and curiosity writers exist
    once".

    The two callers are different processes -- a nightly faculty spawned with
    only a store, and the loop inside the brain -- so they keep different
    `writer` values on the row. What must not diverge is the payload, and it
    cannot now: `mark_moment` calls `admit_moment`.
    """
    from mind.residents import admit_moment

    route_effects.mark_moment(store, "a thing happened", now=1000.0, source="rest")
    admit_moment(store, "a thing happened", now=1000.0, source="rest", significance="high")

    rows = [r for r in store.query("ledger", where={"source": "memory"}, order="id")
            if (r.get("json") or {}).get("event") == "mark_moment"]
    assert len(rows) == 2
    assert rows[0]["json"] == rows[1]["json"], "the payload is shaped in one place"
    # The attribution is what tells them apart, and it is preserved.
    assert rows[0]["writer"] == "brain.mind_loop"
    assert rows[1]["writer"] == "mind.residents"


def test_mark_moment_keeps_its_own_high_default(store):
    """`mark_moment` defaults to `high`, `admit_moment` to `normal`. Delegating
    must not quietly change what the loop records."""
    route_effects.mark_moment(store, "a big thing", now=1000.0, source="felt_unnamed")
    rows = store.query("ledger", where={"source": "memory"}, order="id desc", limit=1)
    row = rows[0]
    assert row["json"]["significance"] == "high"


class _FakeScheduler:
    """`Scheduler.add_job`'s surface and nothing else, so the registration is
    observable without a real due table. The real scheduler is driven by
    `test_the_jobs_register_on_a_real_scheduler` above; this one exists to make
    the DIFFERENCE between the knob's two arms readable."""

    def __init__(self) -> None:
        self.added: list[tuple] = []

    def add_job(self, spec, handler, *, delay_s=None) -> None:
        #: `delay_s` because the reflective faculties' own registration passes it
        #: (`reflective.py:989`). A double that lacked it swallowed nine jobs into
        #: `attach`'s own `except` and the count came out wrong -- the stand-in
        #: has to carry the WHOLE signature its caller uses, which is task 112
        #: C.13's hand-written-stub lesson in a scheduler's clothing.
        self.added.append((spec, handler))

    def mark_ambient(self, name: str) -> None:
        pass


# ================================================================ TASK 136 D2
#
# The moment's gate supersedes two of these jobs when `BRAIN_SOCIAL_MOMENT=1`.
# BOTH ARMS ARE DRIVEN, and the knob-OFF arm is the one that matters tonight:
# with the knob off this must register exactly what it registered before task 136,
# and "it is a no-op by construction" is not a test. Task 84 B is the precedent --
# twenty test files exercised a pipeline the robot was not running, because the
# dataclass default picked the branch and nobody drove the other one.


async def test_the_knob_OFF_registers_exactly_the_jobs_it_always_did(store):
    """The no-op arm, driven. This is every box today."""
    from brain.mind_loop.loop import APPRAISE_JOB, JOB_SPECS, ROUTE_JOB

    loop = make_loop(store, StubGateway())
    assert loop.config.social_moment is False, "the default must be off"
    assert loop.superseded_jobs() == frozenset()

    scheduler = _FakeScheduler()
    registered = loop.attach(scheduler)
    assert registered[:len(JOB_SPECS)] == [spec.name for spec in JOB_SPECS]
    assert ROUTE_JOB in registered and APPRAISE_JOB in registered
    #: 318: TWENTY-ONE. `mind_activities` is registered from `knob_jobs` and
    #: its knob DEFAULTS ON (RYAN-DECISIONS 26 answer 4), so it is in every
    #: arm whose config does not turn it off -- the first knob job that is.
    #: 535: and `mind_timers`. 538: and `mind_room_tasks`.
    assert len(registered) == 23, "the knob-off arm changed the registration count"  # 739


async def test_the_knob_ON_withholds_route_and_appraise_and_NOTHING_ELSE(store):
    """The gate has those two; `mind_presence` and `mind_residents` it does not.

    Presence is what tells the gate a person is there, and the residents'
    bookkeeping is nobody's duplicate -- so a knob that took them too would
    remove the gate's own inputs. The assertion is therefore on the DIFFERENCE
    between the two arms, not on a list.
    """
    from brain.mind_loop.loop import (
        APPRAISE_JOB,
        DELIVER_JOB,
        PRESENCE_JOB,
        PROPOSE_JOB,
        RESIDENTS_JOB,
        ROUTE_JOB,
    )

    off = make_loop(store, StubGateway())
    off_names = set(off.attach(_FakeScheduler()))

    on = make_loop(store, StubGateway())
    on.config.social_moment = True
    assert on.superseded_jobs() == frozenset({ROUTE_JOB, APPRAISE_JOB, PROPOSE_JOB})
    on_names = set(on.attach(_FakeScheduler()))

    #: CARRIED (brief 173): `mind_propose` leaves TOO, because the only job
    #: that can arm it is `mind_appraise` and that is one of the two. This
    #: assertion read `== {ROUTE_JOB, APPRAISE_JOB}` and was the test that
    #: should have caught the orphan and instead pinned it.
    assert off_names - on_names == {ROUTE_JOB, APPRAISE_JOB, PROPOSE_JOB}
    assert on_names - off_names == set()
    assert {PRESENCE_JOB, RESIDENTS_JOB} <= on_names, "the gate's own inputs went"
    #: AND `mind_deliver` STAYS, which is the half brief 173 had the other way
    #: round: `tick_residents` arms it on its own `due` path and residents is
    #: registered by design.
    assert DELIVER_JOB in on_names


# ================================================================= BRIEF 173
#
# THE INNER-VOICE PROPOSER WAS LEFT REGISTERED WITH ITS ONLY ARMING HAND
# REMOVED. gx10-1's live read, 2026-10-14: `mind_propose` has `schedule=None`
# and is armed only by an `act` verdict in `tick_appraise`; `superseded_jobs()`
# drops `mind_appraise` under `BRAIN_SOCIAL_MOMENT=1`; so from
# 2026-10-12T22:39:50Z the job stayed registered, armed, `last_status='success'`
# and unable to fire. Its last run is 2026-10-06T15:01:16.712Z, ten
# milliseconds after the last `act` verdict of all time, and `quiet=True` meant
# no ledger row, no error row and no `/health` key said so.
#
# The three tests are: the job goes with its hand, the declared graph matches
# the SOURCE, and no registered armed job is orphaned under any arm of the knob.


async def test_the_knob_ON_supersedes_THE_PROPOSER_WITH_ITS_HAND_and_says_so(store, caplog):
    """The orphan, closed. RED ON THE PRE-FIX `superseded_jobs()`, which
    returned `{ROUTE_JOB, APPRAISE_JOB}` and left `mind_propose` registered.
    """
    import logging

    from brain.mind_loop.loop import APPRAISE_JOB, DELIVER_JOB, PROPOSE_JOB, ROUTE_JOB

    on = make_loop(store, StubGateway())
    on.config.social_moment = True
    assert on.superseded_jobs() == frozenset({ROUTE_JOB, APPRAISE_JOB, PROPOSE_JOB})

    with caplog.at_level(logging.INFO, logger="brain.mind_loop"):
        registered = set(on.attach(_FakeScheduler()))

    assert PROPOSE_JOB not in registered, "a job nothing can arm stayed registered"
    assert DELIVER_JOB in registered, "a job `tick_residents` still arms was taken"
    #: SAID OUT LOUD ONCE, naming the job and the hand, because these jobs
    #: leave no row at all and the boot log is where a reader will be.
    #: BRIEF 390: at INFO, on the job's own `not registered` line -- the
    #: supersede is the cure for the orphan, not the orphan, and a WARNING at
    #: every boot made the first-minute count unreadable.
    said = [r for r in caplog.records
            if r.getMessage().startswith(f"mind: {PROPOSE_JOB} not registered")]
    assert len(said) == 1, [r.getMessage() for r in said]
    assert APPRAISE_JOB in said[0].getMessage()
    assert said[0].levelno == logging.INFO
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


async def test_the_arming_graph_matches_the_SOURCE(store):
    """`MindLoop.ARMED_BY` is DECLARED; this reads the `_arm(` call sites out of
    the module and asserts the declaration against them.

    So a new armed job, or a new hand for an existing one, reds this test
    instead of silently changing what a knob orphans. Self-arms are subtracted
    first and that is the point of the comment on the map: `run_propose`
    re-arms `mind_propose` and `run_deliver` re-arms `mind_deliver`, but a job
    that only re-arms itself can never START, so a self-arm is not a hand.
    """
    import ast
    import pathlib

    from brain.mind_loop import loop as loop_mod

    source = pathlib.Path(loop_mod.__file__).read_text()
    cls = next(n for n in ast.parse(source).body
               if isinstance(n, ast.ClassDef) and n.name == "MindLoop")
    #: job name -> the method that handles it, off the live mapping rather than
    #: a second copy of it.
    handler_of = {name: fn.__name__
                  for name, fn in make_loop(store, StubGateway()).handlers().items()}
    job_of_method = {method: job for job, method in handler_of.items()}

    sites: dict[str, set[str]] = {}
    for fn in cls.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(fn):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "_arm" and node.args
                    and isinstance(node.args[0], ast.Name)):
                armed = getattr(loop_mod, node.args[0].id)
                arming = job_of_method.get(fn.name)
                assert arming is not None, (
                    f"`_arm({node.args[0].id})` sits in {fn.name}, which handles no "
                    "job: the graph cannot name its hand")
                if arming != armed:          # a self-arm is not a hand
                    sites.setdefault(armed, set()).add(arming)

    assert {job: set(hands) for job, hands in loop_mod.MindLoop.ARMED_BY.items()} == sites, (
        f"declared {loop_mod.MindLoop.ARMED_BY} against the source's {sites}")


async def test_NO_REGISTERED_ARMED_JOB_IS_ORPHANED_under_either_knob(store):
    """THE INVARIANT, over the job table and both arms of the knob.

    Every registered job with `schedule=None` must have at least one REGISTERED
    job that can arm it. This is the assertion that makes the next knob safe:
    a configuration that removes an arming job without removing what it arms
    goes red here rather than retiring a faculty in silence eight days before
    anybody notices.
    """
    from brain.mind_loop.loop import JOB_SPECS, MindLoop

    armed_jobs = {spec.name for spec in JOB_SPECS
                  if getattr(spec, "every_s", None) is None
                  and getattr(spec, "cron", None) is None}
    assert armed_jobs, "no `schedule=None` job found: the selector is wrong"

    for social_moment in (False, True):
        loop = make_loop(store, StubGateway())
        loop.config.social_moment = social_moment
        registered = set(loop.attach(_FakeScheduler()))
        for job in sorted(armed_jobs & registered):
            hands = MindLoop.ARMED_BY.get(job, frozenset())
            assert hands, f"{job} is armed and the graph names no hand for it"
            assert hands & registered, (
                f"{job} is registered with no registered hand "
                f"(its hands are {sorted(hands)}) at social_moment={social_moment}")


async def test_health_publishes_WHAT_WAS_REGISTERED_AND_WHAT_WAS_WITHHELD(store):
    """BRIEF 173 STEP 2: the detector is a key, not a `jobs.updated_at`
    comparison against the brain's start.

    Disjoint, and together the module's table -- asserted both ways, because a
    list that merely contains the right names cannot say whether a job went
    missing on the way (a job that RAISED in `add_job` is in neither list,
    which is the honest answer and the reason there are two).
    """
    from brain.mind_loop.loop import JOB_SPECS

    table = {spec.name for spec in JOB_SPECS}

    off = make_loop(store, StubGateway())
    off.attach(_FakeScheduler())
    off_block = off.health()["jobs"]
    assert set(off_block["superseded"]) == set()
    assert table <= set(off_block["registered"])

    on = make_loop(store, StubGateway())
    on.config.social_moment = True
    on.attach(_FakeScheduler())
    block = on.health()["jobs"]
    registered, superseded = set(block["registered"]), set(block["superseded"])
    assert registered & superseded == set(), "a job cannot be both"
    assert table <= registered | superseded, (
        f"the table is not accounted for: {sorted(table - (registered | superseded))}")
    assert superseded == {"mind_route", "mind_appraise", "mind_propose"}



# ================================================================ TASK 137 E1
#
# The agenda's collect is an ADDITIVE job behind `BRAIN_SOCIAL_SPEECH` -- the
# mirror of the two jobs 136 withholds. Both arms are driven for the same reason
# and the OFF arm is still the one that matters tonight.


async def test_the_SPEECH_KNOB_OFF_registers_NO_agenda_job(store):
    """The no-op arm, driven, and the count that catches an accidental arrival.

    This is every box today. `knob_jobs()` is empty, the registration count is the
    same 21 the knob-off arm has had since 136 -- 22 since 364's `mind_say`,
    which has no knob -- and `mind_agenda` is nowhere.
    """
    from brain.mind_loop.loop import ACTIVITIES_JOB, AGENDA_JOB, JOB_SPECS

    loop = make_loop(store, StubGateway())
    assert loop.config.social_speech is False, "the default must be off"
    #: 318: NO LONGER EMPTY, and the arm says what is in it. `mind_activities`
    #: arrives with its own default-ON knob; `mind_agenda` is still nowhere,
    #: which is what this arm is about.
    assert [spec.name for spec in loop.knob_jobs()] == [ACTIVITIES_JOB]

    scheduler = _FakeScheduler()
    registered = loop.attach(scheduler)
    assert AGENDA_JOB not in registered
    assert {spec.name for spec, _handler in scheduler.added}.isdisjoint({AGENDA_JOB})
    #: 318: TWENTY-ONE. `mind_activities` is registered from `knob_jobs` and
    #: its knob DEFAULTS ON (RYAN-DECISIONS 26 answer 4), so it is in every
    #: arm whose config does not turn it off -- the first knob job that is.
    #: 535: and `mind_timers`. 538: and `mind_room_tasks`.
    assert len(registered) == 23, "the knob-off arm changed the registration count"  # 739
    assert registered[:len(JOB_SPECS)] == [spec.name for spec in JOB_SPECS]


async def test_the_SPEECH_KNOB_ON_adds_the_agenda_job_and_NOTHING_ELSE(store):
    """The assertion is on the DIFFERENCE between the two arms, not on a list, so a
    knob that took something else with it is caught."""
    from brain.mind_loop.loop import ACTIVITIES_JOB, AGENDA_JOB, AGENDA_S

    off = make_loop(store, StubGateway())
    off_names = set(off.attach(_FakeScheduler()))

    on = make_loop(store, StubGateway())
    on.config.social_speech = True
    assert [spec.name for spec in on.knob_jobs()] == [AGENDA_JOB, ACTIVITIES_JOB]
    scheduler = _FakeScheduler()
    on_names = set(on.attach(scheduler))

    assert on_names - off_names == {AGENDA_JOB}
    assert off_names - on_names == set()
    #: 318: TWENTY-TWO, one more than before, because `mind_activities` is in
    #: BOTH arms -- its knob defaults ON. The assertion that matters here is
    #: the DIFFERENCE two lines up, which is unchanged.
    assert len(on_names) == 24  # 535: `mind_timers`; 538: `mind_room_tasks`; 739: no predict
    #: And it reached the SCHEDULER, not merely the returned list: a job that is
    #: registered-but-unscheduled is a different state (`mind_deliver` lives in it),
    #: and the inverse mistake would be a job nothing ever fires.
    spec = next(spec for spec, _h in scheduler.added if spec.name == AGENDA_JOB)
    assert spec.every_s == AGENDA_S == 600
    assert spec.misfire == "skip"


async def test_the_TWO_KNOBS_are_INDEPENDENT_of_each_other(store):
    """`BRAIN_SOCIAL_MOMENT` withholds two jobs and `BRAIN_SOCIAL_SPEECH` adds one,
    and neither reads the other's field. Arming speech must not withhold the
    router, and arming the moment must not start collecting an agenda nothing can
    raise -- a knob with a side effect on another knob's jobs is the fault this
    pair of tests exists to prevent."""
    from brain.mind_loop.loop import AGENDA_JOB, APPRAISE_JOB, ROUTE_JOB

    speech = make_loop(store, StubGateway())
    speech.config.social_speech = True
    names = set(speech.attach(_FakeScheduler()))
    assert AGENDA_JOB in names
    assert {ROUTE_JOB, APPRAISE_JOB} <= names, "the speech knob withheld the router"

    moment = make_loop(store, StubGateway())
    moment.config.social_moment = True
    names = set(moment.attach(_FakeScheduler()))
    assert AGENDA_JOB not in names, "the moment knob started the agenda's collect"


async def test_the_INTERPRET_KNOB_OFF_registers_NO_interpret_job(store):
    """TASK 138's knob-off arm, driven. 21 jobs, as every box has today."""
    from brain.mind_loop.loop import INTERPRET_JOB, JOB_SPECS

    loop = make_loop(store, StubGateway())
    assert loop.config.social_interpret is False, "the default must be off"
    registered = loop.attach(_FakeScheduler())
    assert INTERPRET_JOB not in registered
    #: 318: TWENTY-ONE. `mind_activities` is registered from `knob_jobs` and
    #: its knob DEFAULTS ON (RYAN-DECISIONS 26 answer 4), so it is in every
    #: arm whose config does not turn it off -- the first knob job that is.
    #: 364: TWENTY-TWO. `mind_say` is registered from its own additive call
    #: site in `attach` and has NO knob (decision 83), so it is in every arm.
    #: 535: TWENTY-THREE. `mind_timers`, the timers' firing, with no knob.
    #: 538: TWENTY-FOUR. `mind_room_tasks`, the room raise, with no knob.
    #: 739: one fewer: `mind_predict` is retired.
    assert len(registered) == 23
    assert "mind_timers" in registered
    assert "mind_room_tasks" in registered
    assert "mind_say" in registered
    assert registered[:len(JOB_SPECS)] == [spec.name for spec in JOB_SPECS]


async def test_the_INTERPRET_KNOB_ON_adds_ONE_job_at_a_cadence_UNDER_its_cap(store):
    """The cadence is 300 s against the job's pressure (484; was an hourly cap of
    6), which is DELIBERATE: the pressure is read by query, and a cadence the
    pressure never held would make the schedule the limit instead."""
    from brain.mind_loop.loop import INTERPRET_JOB, INTERPRET_S
    from brain.social import rows as social_rows

    off = set(make_loop(store, StubGateway()).attach(_FakeScheduler()))
    on = make_loop(store, StubGateway())
    on.config.social_interpret = True
    scheduler = _FakeScheduler()
    names = set(on.attach(scheduler))
    assert names - off == {INTERPRET_JOB}
    assert off - names == set()
    spec = next(s for s, _h in scheduler.added if s.name == INTERPRET_JOB)
    assert spec.every_s == INTERPRET_S == 300
    assert spec.quiet is True
    #: BRIEF 484 (11): no cap; at this cadence the job's own pressure (the
    #: steady sum of its calls, `w r / (1 - r)`) is over a plain want, so the
    #: pressure and not the schedule is what holds some fires.
    r = 0.5 ** (INTERPRET_S / social_rows.L4_HL_S)
    weight = social_rows.L4_W[social_rows.L4_INTERPRET]
    assert weight * r / (1.0 - r) > 1.0


async def test_the_SPEECH_AND_INTERPRET_KNOBS_are_INDEPENDENT(store):
    """Arming the robot's voice must not start a second model consumer, and arming a
    reader of the room must not let it talk."""
    from brain.mind_loop.loop import AGENDA_JOB, INTERPRET_JOB

    speech = make_loop(store, StubGateway())
    speech.config.social_speech = True
    names = set(speech.attach(_FakeScheduler()))
    assert AGENDA_JOB in names and INTERPRET_JOB not in names

    interpret = make_loop(store, StubGateway())
    interpret.config.social_interpret = True
    names = set(interpret.attach(_FakeScheduler()))
    assert INTERPRET_JOB in names and AGENDA_JOB not in names

    both = make_loop(store, StubGateway())
    both.config.social_speech = True
    both.config.social_interpret = True
    #: 318: TWENTY-ONE. `mind_activities` is registered from `knob_jobs` and
    #: its knob DEFAULTS ON (RYAN-DECISIONS 26 answer 4), so it is in every
    #: arm whose config does not turn it off -- the first knob job that is.
    assert len(set(both.attach(_FakeScheduler()))) == 25  # 535, 538: timers, room tasks; 739


async def test_the_INTERPRET_HANDLER_reads_the_SCENE_ROW_and_refuses_an_empty_store(store):
    """The handler, driven. With no scene row it refuses with `nothing_to_read`
    rather than interpreting nothing -- 131's rule that never having seen the room is
    not an empty room."""
    from brain.social import rows as social_rows

    loop = make_loop(store, StubGateway())
    loop.config.social_interpret = True
    out = await loop.tick_interpret()
    assert out["admitted"] is False and out["reason"] == "nothing_to_read"

    #: With a scene row it gets as far as the call, which the stub gateway answers
    #: however it answers -- what matters here is that the job READ the row.
    store.set("state", social_rows.SCENE_STATE, {"json": {
        "event": social_rows.SCENE_STATE, "ts": "2026-10-03T04:00:00.000Z",
        "people": [{"who": "id:Ryan", "attentive": True}],
        "conversation": {"state": "quiet"}, social_rows.SCENE_ACTIVITY: "reading",
    }}, writer="brain.social.scene")
    out = await loop.tick_interpret()
    assert out["reason"] != "nothing_to_read"


async def test_the_AGENDA_HANDLER_collects_through_the_five_FACULTIES(store):
    """The handler, driven -- a registered job whose handler nobody called is the
    reader-with-no-writer fault from the other side.

    The agenda is EMPTY before and holds the seeded rituals after, which is the
    cheapest honest assertion: `rituals.load` returns `empty_state()` for a store
    with no ritual row, and that seeds the two rituals `rituals.SEEDS` calls "both
    born `confirmed`" -- so a fresh robot's first collect finds exactly those two.
    """
    from mind import agenda

    loop = make_loop(store, StubGateway())
    loop.config.social_speech = True
    assert agenda.count(agenda.load(store)) == 0

    row = await loop.tick_agenda()
    assert row["event"] == "agenda_collect"
    assert row["writers_failed"] == 0
    assert row["added"] == 2 and row["items"] == 2
    kept = agenda.load(store)["items"]
    assert {item["origin"] for item in kept} == {"ritual"}
    #: And it is IDEMPOTENT: a second collect upserts rather than appending, so a
    #: job firing every 600 s does not grow the agenda without bound.
    again = await loop.tick_agenda()
    assert again["items"] == 2 and agenda.count(agenda.load(store)) == 2


async def test_a_withheld_job_is_not_merely_unscheduled(store):
    """It must not reach the scheduler at all. A registered job with no schedule
    is a different state -- `mind_deliver` lives in it deliberately -- and a
    withheld job that was registered could still be armed by anything that calls
    `_arm`, which is exactly the double-decider this knob exists to prevent."""
    from brain.mind_loop.loop import APPRAISE_JOB, ROUTE_JOB

    loop = make_loop(store, StubGateway())
    loop.config.social_moment = True
    scheduler = _FakeScheduler()
    loop.attach(scheduler)
    added = {spec.name for spec, _handler in scheduler.added}
    assert ROUTE_JOB not in added and APPRAISE_JOB not in added
