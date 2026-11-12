"""`docs/rules/mind-faculties.md` s11: curiosity, rule by rule.

Table-driven where the rule is a table, which is most of s11. Every row of s11's
rule table has a test here or a reason recorded beside it; task 20 Part B.4.

The decay commit and the three budgets moved here from `residents.py` and their
existing tests stayed in `test_mind_residents.py`, which is why this file
asserts the constants and the operations rather than re-testing the decay
arithmetic those already cover.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import curiosity, faculties

NOW = 1_788_000_000.0
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def add(store, question, **kw):
    return curiosity.add(store, question, now=NOW, **kw)


# ------------------------------------------------------------ the constants


@pytest.mark.parametrize(
    ("name", "value", "rule"),
    [
        ("ACTIVE_CAP", 8, "Budgets: durable ACTIVE_CAP=8"),
        ("REFLECTIVE_CAP", 10, "Budgets: reflective REFLECTIVE_CAP=10"),
        ("EPHEMERAL_CAP", 10, "Budgets: ephemeral EPHEMERAL_CAP=10"),
        ("SPIKE_SALIENCE", 0.95, "Ephemeral: spike to 0.95"),
        ("PROMOTE_SPIKES", 2, "Ephemeral: promoted to durable at 2 spikes"),
        ("NEAR_DUP_MIN_KEYWORDS", 2, "Near-dup: >= 2 content keywords"),
        ("NEAR_DUP_CONTAINMENT", 0.6, "Near-dup: containment >= 0.6"),
        ("PROGRESS_LOG", 4, "Progress: log ring 4"),
        ("REFRACTORY_CAP", 40, "Resolved-frivolous refractory: cap 40"),
        ("TRIGGER_REFRACTORY_S", 3600.0, "Triggers: refractory_s default 3600"),
    ],
)
def test_s11_constants_are_carried_verbatim(name, value, rule):
    assert getattr(curiosity, name) == value, rule


# ------------------------------------------------------------------- add


def test_add_writes_an_open_row(store):
    out = add(store, "Why does the fridge hum at night?")
    assert out["action"] == "added"
    row = store.get("state", out["key"])["json"]
    assert row["status"] == "open"
    assert row["spikes"] == 0
    assert row["log"] == []


def test_an_empty_question_is_refused(store):
    assert add(store, "   ")["action"] == "dropped"


@pytest.mark.parametrize(
    ("first", "second", "expect"),
    [
        # >= 2 shared content keywords AND containment >= 0.6.
        ("Why does the fridge hum at night?", "Why does the fridge hum?", "reinforced"),
        # Shares "fridge" only: one keyword, below the floor.
        ("Why does the fridge hum at night?", "Where is the fridge manual?", "added"),
        # Nothing in common at all.
        ("Why does the fridge hum at night?", "What key is this song in?", "added"),
    ],
)
def test_near_duplicate_reinforce_on_ephemeral_adds(store, first, second, expect):
    """[s11 Near-dup] "an ephemeral add sharing >= 2 content keywords at
    containment >= 0.6 with an open question reinforces it instead of adding" --
    review 3.5's "4 slots = 1 question"."""
    add(store, first, ephemeral=True)
    assert add(store, second, ephemeral=True)["action"] == expect


def test_a_durable_add_does_not_reinforce(store):
    """The rule says "an ephemeral add": a durable add is never SPIKED as a
    reinforce. BRIEF 445 (7) ruled 443's overlap check onto this writer, so a
    near-duplicate of an open row now RE-ARMS it (`times` + 1, no spike)
    instead of standing beside it; a question that shares too little is still
    added."""
    first = add(store, "Why does the fridge hum at night?")
    out = add(store, "Why does the fridge hum?")
    assert out == {"action": "rearmed", "key": first["key"]}, out
    assert store.get("state", first["key"])["json"]["spikes"] == 0
    assert add(store, "Why does the kettle click?")["action"] == "added"


# ----------------------------------------------------------------- spike


def test_spike_sets_the_salience_and_counts(store):
    key = add(store, "What is that sound?", ephemeral=True)["key"]
    out = curiosity.spike(store, key, now=NOW)
    assert out["spikes"] == 1 and out["promoted"] is False
    assert store.get("state", key)["json"]["salience"] == curiosity.SPIKE_SALIENCE


def test_two_spikes_promote_an_ephemeral_to_durable(store):
    """[s11 Ephemeral] "promoted to durable at 2 spikes" -- 3 -> 2 on
    2026-06-13, "so a genuinely RECURRING wondering sticks sooner"."""
    key = add(store, "What is that sound?", ephemeral=True)["key"]
    curiosity.spike(store, key, now=NOW)
    assert curiosity.spike(store, key, now=NOW + 60)["promoted"] is True
    assert store.get("state", key)["json"]["ephemeral"] is False


def test_spiking_a_closed_curiosity_does_nothing(store):
    key = add(store, "What is that sound?")["key"]
    curiosity.resolve(store, key, "it was the fan", now=NOW)
    assert curiosity.spike(store, key, now=NOW + 1)["ok"] is False


# -------------------------------------------------------------- progress


def test_progress_moves_the_status_and_rings_the_log(store):
    """[s11 Progress] "note -> status pursuing, log ring 4"."""
    key = add(store, "Where does the draft come from?")["key"]
    for i in range(6):
        curiosity.progress(store, key, f"step {i}", now=NOW + i)
    row = store.get("state", key)["json"]
    assert row["status"] == "pursuing"
    assert len(row["log"]) == curiosity.PROGRESS_LOG
    assert [entry["note"] for entry in row["log"]] == ["step 2", "step 3", "step 4", "step 5"]


def test_progress_emotes_curious_only_on_a_real_step(store):
    """[s11 Progress] "a real step emotes curious 0.15"."""
    seen: list[tuple[str, float]] = []
    key = add(store, "Where does the draft come from?")["key"]
    curiosity.progress(store, key, "", now=NOW, emote=lambda t, s: seen.append((t, s)))
    assert seen == []
    curiosity.progress(store, key, "looked behind the door", now=NOW,
                       emote=lambda t, s: seen.append((t, s)))
    assert seen == [("curious", 0.15)]


def test_a_salience_adjust_is_applied_and_clamped_to_the_unit_range(store):
    key = add(store, "Why is it colder here?", salience=0.9)["key"]
    curiosity.progress(store, key, now=NOW, salience_delta=0.3)
    assert store.get("state", key)["json"]["salience"] == 1.0


# --------------------------------------------------------------- resolve


def test_resolve_archives_and_fires_the_three_side_effects(store):
    """[s11 Resolve] "nudges mood (0.15, 0.05), emotes happy 0.2 ... a
    person-about curiosity notes into `people.py` with warm 0.05"."""
    nudges: list[tuple] = []
    emotes: list[tuple] = []
    warms: list[tuple] = []
    key = add(store, "What does Ryan think of the new voice?", about="Ryan")["key"]
    curiosity.progress(store, key, "asked him", now=NOW)
    out = curiosity.resolve(
        store, key, "he likes it", now=NOW,
        mood=lambda v, a, why: nudges.append((v, a)),
        emote=lambda t, s: emotes.append((t, s)),
        people=lambda who, warm: warms.append((who, warm)),
    )
    assert out["ok"] and out["frivolous"] is False
    assert store.get("state", key)["json"]["status"] == "resolved"
    assert nudges == [(0.15, 0.05)]
    assert emotes == [("happy", 0.2)]
    assert warms == [("Ryan", 0.05)]


def test_a_side_effect_that_raises_never_fails_the_resolve(store):
    def boom(*_args):
        raise RuntimeError("no")

    key = add(store, "What is that?")["key"]
    assert curiosity.resolve(store, key, "a thing", now=NOW, mood=boom, emote=boom)["ok"]


# ---------------------------------------- the resolved-frivolous refractory


def test_a_resolve_with_no_pursuit_log_is_stamped_frivolous(store):
    """[s11 #31] "a resolve with an empty pursuit log stamps a slug+tokens
    entry (cap 40)". Stamped whether or not the knob is on, so that turning it
    on later has a history to work from."""
    key = add(store, "Why is the light flickering?")["key"]
    assert curiosity.resolve(store, key, "", now=NOW)["frivolous"] is True
    entries = store.get("state", curiosity.RENDER_STATE)["json"]["resolved_refractory"]
    assert key in entries
    assert "flickering" in entries[key]["tokens"]


def test_the_refractory_is_inert_by_default(store):
    """[s11 #31] "knob default 0 = off"; s11's port note: "Default branch: off".

    This is the shipped behaviour and it is the one that matters: a re-add of a
    frivolously-resolved question goes straight through unless Ryan turns the
    knob on.
    """
    key = add(store, "Why is the light flickering?")["key"]
    curiosity.resolve(store, key, "", now=NOW)
    assert add(store, "Why is the light flickering?", ephemeral=True)["action"] == "added"


def test_with_the_knob_on_a_frivolous_question_is_dropped_inside_the_window(store):
    key = add(store, "Why is the light flickering?")["key"]
    curiosity.resolve(store, key, "", now=NOW)
    store.set("knobs", curiosity.REFRACTORY_KNOB, {"value": 3600}, writer="test")
    inside = curiosity.add(store, "Why is the light flickering?", now=NOW + 60, ephemeral=True)
    assert inside["action"] == "dropped"
    outside = curiosity.add(store, "Why is the light flickering?", now=NOW + 7200, ephemeral=True)
    assert outside["action"] == "added"


def test_the_refractory_also_matches_by_the_overlap_rule(store):
    """[s11 #31] "matching by slug **or** the same overlap rule"."""
    key = add(store, "Why is the kitchen light flickering?")["key"]
    curiosity.resolve(store, key, "", now=NOW)
    store.set("knobs", curiosity.REFRACTORY_KNOB, {"value": 3600}, writer="test")
    assert curiosity.add(store, "Why is the light flickering?", now=NOW + 60,
                         ephemeral=True)["action"] == "dropped"


# ---------------------------------------------------------------- render


def test_the_render_is_the_highest_effective_salience_among_open(store):
    """[s11 Render] "`top_question`/`top_salience` = highest effective salience
    among open/pursuing"."""
    add(store, "The quiet one", salience=0.2)
    add(store, "The loud one", salience=0.9)
    key = add(store, "The resolved one", salience=1.0)["key"]
    curiosity.resolve(store, key, "done", now=NOW)
    out = curiosity.render(store, NOW)
    assert out["top_question"] == "The loud one"
    assert out["top_salience"] == pytest.approx(0.9)


def test_the_render_decays_without_committing(store):
    """Effective salience, not the stored number: the render and the budgets
    have to agree with what the next commit will write."""
    key = add(store, "An old question", salience=1.0)["key"]
    #: ONE DURABLE HALF-LIFE, READ OFF THE CONSTANT. It was the literal `10 *
    #: DAY`, which is the half-life written a second time; Ryan halved it to
    #: five on 2026-10-29 (decision 120, task 310 step 8) and this went red
    #: although the behaviour it pins -- the render decays and commits nothing
    #: -- had not changed. `t = half-life` is the DEFINITION, so 0.5 is the
    #: expectation and the horizon is derived.
    from mind import residents

    half = residents.SALIENCE_HALFLIFE_D * DAY
    later = curiosity.render(store, NOW + half)
    assert later["top_salience"] == pytest.approx(0.5, abs=1e-6)
    assert store.get("state", key)["json"]["salience"] == 1.0  # uncommitted


# --------------------------------------------------------------- the faculty


def test_the_curiosity_faculty_is_registered_at_order_48():
    """[s4.4] the `curiosity` slot, after goals and before people."""
    assert "curiosity" in faculties.ENGINE_MODULES
    live = {f.name: f for f in faculties.assemble()}
    assert live["curiosity"].order == 48
    assert live["curiosity"].deps == ("becoming",)


def test_the_integrator_is_skipped_with_nothing_to_work_from(store):
    """[s4.5] "skipped if no questions, events, or existing curiosities"."""
    import datetime as _dt

    out = curiosity.nightly(store, None, _dt.date(2026, 9, 6))
    assert out.get("skipped")


def test_the_decay_runs_last_even_when_the_model_call_fails(store):
    """[s4.5] "then `decay` LAST", and becoming's reason: "running it before
    the adds let the queue drift over cap".

    With no gateway the call fails, and the decay must still run: it is
    deterministic and the queue still needs its budgets enforced.
    """
    import datetime as _dt

    add(store, "Something open")
    out = curiosity.nightly(store, None, _dt.date(2026, 9, 6))
    assert out["decay"]["decayed"] >= 1


# ------------------------------------------- 195: the decay pass leaves a row


def _rows(store, event):
    """The ledger rows of one event, as the store holds them."""
    import json as _json

    out = []
    for row in store.query("ledger", where={"source": curiosity.LEDGER_SOURCE},
                           order="id asc"):
        payload = row["json"]
        if isinstance(payload, str):
            payload = _json.loads(payload)
        if isinstance(payload, dict) and payload.get("event") == event:
            out.append(payload)
    return out


def test_ONE_DECAY_ROW_PER_PASS_AND_ITS_COUNTS_EQUAL_THE_STATE_ROWS(store):
    """**195 step 1.** The state row is overwritten every 300 s; the ledger is
    the history.

    On 2026-10-16 the pass at 02:21:50Z was never read and is unrecoverable --
    the series reads 02:16:50 `over_cap 5` / NOT READ / 02:26:50 `over_cap 0`,
    and a claim about how `over_cap` behaves over time was a spot reading. A
    state row keyed by name has no history.

    The counts are asserted EQUAL to the state row's rather than merely
    present, so the two surfaces cannot drift into two different answers about
    one pass.
    """
    add(store, "a durable question")
    add(store, "an ephemeral one", ephemeral=True)

    counts = curiosity.decay_curiosities(store, NOW + 60.0)

    rows = _rows(store, curiosity.DECAY_EVENT)
    assert len(rows) == 1, rows
    row = rows[0]
    state = curiosity.read_state(store, curiosity.DECAY_STATE) or {}
    for k in ("decayed", "abandoned", "over_cap"):
        assert row[k] == counts[k] == state[k], (k, row, state, counts)
    #: the denominator, so one row can tell "nothing to do" from "nothing there"
    assert row["open_before"] == 2, row
    assert row["open_after"] == 2, row


def test_A_PASS_THAT_ARCHIVES_NOTHING_STILL_WRITES_ITS_ROW(store):
    """**The row's ABSENCE must mean the job did not run**, never that it had
    nothing to do.

    This is the distinction the whole brief turns on: a faculty that writes
    only when something happened is indistinguishable from one that is not
    running, which is the fail-open family (`sev.py`'s low-fire decline
    returning with no row; `second_pass.transcribe` at `log.info`).
    """
    rows = _rows(store, curiosity.DECAY_EVENT)
    assert rows == []
    curiosity.decay_curiosities(store, NOW)
    rows = _rows(store, curiosity.DECAY_EVENT)
    assert len(rows) == 1, rows
    assert rows[0]["decayed"] == 0 and rows[0]["abandoned"] == 0
    assert rows[0]["over_cap"] == 0 and rows[0]["open_before"] == 0
    assert rows[0]["archived"] == {}


def test_AN_EXPIRED_ARM_IS_COUNTED_BY_ITS_KIND_not_by_its_key(store):
    add(store, "an arm that expires", ephemeral=True)
    key = next(k for k, _r in curiosity.read_curiosities(store))
    raw = store.get("state", key)["json"]
    raw["expires_at"] = curiosity.iso(NOW - 1.0)
    store.set("state", key, {"json": raw}, writer="test")

    curiosity.decay_curiosities(store, NOW + 1.0)

    row = _rows(store, curiosity.DECAY_EVENT)[0]
    assert row["abandoned"] == 1, row
    assert row["archived"] == {"expired": 1}, row
    drops = _rows(store, "curiosity.drop")
    assert len(drops) == 1 and drops[0]["kind"] == "expired", drops


@pytest.mark.parametrize("forbidden", ["slug", "subject", "text", "question", "key"])
def test_NO_ROW_CARRIES_A_KEY_THAT_COULD_HOLD_HIS_CONTENT(store, forbidden):
    """**THE MUST-FAIL (195 step 4).**

    A `curiosity.<slug>` key IS his content -- which is why the `state`
    table's keys are counted by prefix and never listed -- so these rows carry
    counts and closed kinds and nothing else. Parametrised over the names a
    future hand would reach for, because the risk is not today's row, it is
    the field somebody adds to it.
    """
    add(store, "a question whose words must not travel")
    key = next(k for k, _r in curiosity.read_curiosities(store))
    curiosity.decay_curiosities(store, NOW + 1.0)
    for event in (curiosity.DECAY_EVENT, "curiosity.drop"):
        for row in _rows(store, event):
            assert forbidden not in row, (event, forbidden, sorted(row))
            #: and the slug itself appears in NO value, at any key
            for k, v in row.items():
                assert key not in str(v), (event, k, v)


def test_THE_DROP_ROW_FOLDS_A_BUDGET_OVERFLOW_TO_THE_BUDGET_NAME(store):
    """The cap's VALUE is in the writer's sentence (`over the ephemeral budget
    (10)`), so a kind taken from it would make the cap part of the series key
    -- and changing a cap would split one series into two with nothing saying
    so. Asserted on the folding function, with an unknown reason landing in
    `other` rather than travelling."""
    from mind import residents

    assert residents.drop_kind("over the ephemeral budget (10)") == "over_cap:ephemeral"
    assert residents.drop_kind("over the durable budget (8)") == "over_cap:durable"
    assert residents.drop_kind("expired") == "expired"
    assert residents.drop_kind("a reason nobody declared") == "other"
