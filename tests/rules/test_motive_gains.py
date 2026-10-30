"""BRIEF 325: what was answered is worth more tomorrow.

**EVERY FIXTURE HERE IS BUILT BY CALLING THE WRITER.** The outcome rows come from
`perform.rows_act` (the production writer of a raise's act row), `Answerer.register`
and `Answerer.score`; the agenda rows from `Item.as_row`; the candidates from
`agenda.to_candidate`. A hand-written dict shaped like an outcome row would share
this reader's invented spelling with its own mutant and pass for the wrong reason.

**AND EVERY DAY IS DERIVED FROM THE ROW THE TEST SEEDED.** No date literal, and the
discount arm takes its number from `NIGHTLY_DISCOUNT` and not from a clock -- the
rule is the factor, and a test that aged a row by seven real nights would be
measuring `time.time()` instead of the rule.

Two arms reproduce a trap the first cut of 325 walked into and one that was live:

* `test_a_stored_items_gain_is_SPENT_and_value_asked_is_not_how_you_tell`: `from_row`
  sets `value_asked` from the stored `value` on EVERY row, so exempting on
  `value_asked is not None` exempts every item in production and turns 3.8 off --
  while an `item(value_asked=40.0)` arm still passes. Both halves are asserted here.
* `test_a_NON_AGENDA_acts_outcome_carries_the_empty_ORIGIN` and its raise twin: before
  325 the outcome row had no `origin` key at all, so the fold's only join was `ts`
  across two clock domains.
"""

from __future__ import annotations

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

from mind import agenda, candidates, faculties, motive_gains

BASE_WALL = 1_760_000_000.0


class _Relay:
    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


class _Hub:
    def __init__(self, clients: int = 1) -> None:
        self.clients = clients
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def build(store, *, clock, clients: int = 1):
    relay = _Relay()
    hub = _Hub(clients)
    wall = lambda: BASE_WALL + clock() - 1000.0  # noqa: E731
    m = moment_mod.Moment(store, relay=relay, clock=clock, wall=wall)
    answerer = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                                clock=clock, wall=wall)
    return m, answerer, hub, relay


def opening(kind: str, *, who: str | None = "id:Ryan"):
    return scene_mod.opening_row(kind=kind, strength=1.0, detector="test",
                                 window_s=5.0, who=who,
                                 ts="2026-10-05T14:00:00.000Z")


def raise_act(*, origin: str, who: str | None, at: float) -> dict:
    """A delivered rung-4 RAISE's act row, through the production writer.

    `perform.rows_act` is what writes a spoken act's row in production, and it is
    what puts the DECISION's origin on it -- which is the field 325's outcome row
    carries forward. Built here rather than by hand so the act the answerer scores
    has production's own shape and production's own `origin`.
    """
    return perform_mod.rows_act(
        rung=rows.RUNG_WORDS, who=who, why="gate", opening=None, delivered=True,
        decision={"origin": origin, "subject": "s", "value": 4.0},
        run_id="r1", at=at, openness="open")


def drive_raises(store, *, origin: str, attentive: bool | None, n: int,
                 who: str | None = "id:Ryan") -> list[dict]:
    """`n` delivered raises at `origin`, each scored on the LEVEL. Returns the rows."""
    now = [1000.0]
    _m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    written: list[dict] = []
    for _ in range(n):
        now[0] += 100.0
        act = raise_act(origin=origin, who=who, at=BASE_WALL + now[0] - 1000.0)
        answerer.register(act, posterior=rows.POSTERIOR_INITIATED)
        now[0] += rows.OUTCOME_WINDOW_S + 1.0
        got = answerer.score(
            attentive={} if attentive is None else {str(who): attentive})
        assert len(got) == 1
        written.extend(got)
    return written


def agenda_row(*, origin: str, value_asked: float | None = None,
               must_by: float | None = None, subject: str = "s") -> dict:
    """One stored agenda row, THROUGH `Item.as_row` -- the production writer."""
    item = agenda.Item(subject=f"{origin}-{subject}", origin=origin,
                       value_asked=value_asked, must_by=must_by)
    return item.as_row(now=BASE_WALL)


# ------------------------------------------- the two vocabularies' one seam


def test_the_source_and_the_event_are_spelled_THE_SAME_in_both_packages():
    """A DELIBERATE DUPLICATE, held equal here, because `mind` cannot import `brain`.

    `receptivity.SOCIAL_SOURCE` is the same pair held the same way. The PRIOR and
    the DISCOUNT are deliberately NOT asserted equal to receptivity's: those are
    two windows over one kind of row, one about a person and one about an origin,
    equal today by design and not required to move together.
    """
    assert rows.SOURCE == motive_gains.SOCIAL_SOURCE
    assert rows.OUTCOME == motive_gains.OUTCOME_EVENT
    assert rows.OUTCOME_POSITIVE == motive_gains.POSITIVE
    assert rows.OUTCOME_NEUTRAL == motive_gains.NEUTRAL
    assert rows.OUTCOME_NEGATIVE == motive_gains.NEGATIVE


# ------------------------------------------------- clause 1: the row carries it


def test_a_delivered_agenda_raises_outcome_row_carries_its_decisions_ORIGIN(store):
    """**THE JOIN IS A FIELD AND NEVER A TIMESTAMP.**

    Before 325 `OUTCOME_KEYS` had no `origin` and `score` wrote none, so the only
    way to learn which origin an outcome belonged to was the `social.act` row
    nearest in `ts` -- across two clock domains. MUTATION: drop `origin=` from
    `score`'s `outcome_row` call, or drop the key from `OUTCOME_KEYS`; either reds.
    """
    written = drive_raises(store, origin="reverie", attentive=True, n=1)
    assert written[0]["origin"] == "reverie"
    assert written[0]["verdict"] == rows.OUTCOME_POSITIVE
    assert set(written[0]) == rows.OUTCOME_KEYS
    #: And it is the row that LANDED, not only the dict that was returned.
    found = store.query("ledger", where={"source": rows.SOURCE,
                                         "event": rows.OUTCOME}, order="id asc")
    assert [r["json"]["origin"] for r in found] == ["reverie"]


def test_a_NON_AGENDA_acts_outcome_carries_the_empty_ORIGIN(store):
    """A glance is not about an agenda item, and `""` is a READING not an absence.

    The key is PRESENT on the row, which is `ACT_KEYS`' own rule for its `origin`:
    a field that appears only sometimes is a parser surprise. MUTATION: make
    `outcome_row`'s `origin` required, or omit the key for a non-raise.
    """
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0) is not None
    now[0] += rows.OUTCOME_WINDOW_S + 0.1
    written = answerer.score(attentive={"id:Ryan": True})
    assert len(written) == 1
    assert "origin" in written[0]
    assert written[0]["origin"] == ""
    assert set(written[0]) == rows.OUTCOME_KEYS


def test_OUTCOME_KEYS_EQUALS_WHAT_THE_WRITER_EMITS(store):
    """The existing shape test, widened: both kinds of act, one declared set.

    MUTATION: add a key to `OUTCOME_KEYS` that the writer does not emit (or the
    reverse) and this reds on whichever side is short.
    """
    assert "origin" in rows.OUTCOME_KEYS
    raise_row = drive_raises(store, origin="loom", attentive=False, n=1)[0]
    direct = bid_mod.outcome_row(
        ts="2026-10-30T11:00:00.000Z", act="gate", kind=rows.ACT_GLANCE, rung=0,
        who=None, verdict=rows.OUTCOME_NEUTRAL, level=None,
        window_s=rows.OUTCOME_WINDOW_S, posterior=rows.POSTERIOR_ANSWERED,
        window_from=rows.OUTCOME_FROM_ACT, verdict_by=rows.OUTCOME_BY_LEVEL)
    assert set(raise_row) == set(direct) == rows.OUTCOME_KEYS
    assert direct["origin"] == ""


# ------------------------------------------------------- clause 2: the fold


def test_TEN_POSITIVES_AND_TEN_NEGATIVES_MOVE_THE_GAIN_EITHER_WAY(store):
    """Ten answered raises for `reverie` and ten dropped ones for `loom`.

    MUTATION: make `gain_from` return 1.0, or drop the `PER_ORIGIN_ROWS` test's
    complement; the first reds both directions, the second reds the `held` arm.
    """
    drive_raises(store, origin="reverie", attentive=True,
                 n=motive_gains.PER_ORIGIN_ROWS)
    drive_raises(store, origin="loom", attentive=False,
                 n=motive_gains.PER_ORIGIN_ROWS)
    got = motive_gains.fold(store, now=BASE_WALL)
    assert got["ok"] and got["folded"] == 2 * motive_gains.PER_ORIGIN_ROWS
    published = motive_gains.published(store)
    assert published["reverie"]["gain"] > 1.0
    assert published["loom"]["gain"] < 1.0
    assert published["reverie"]["held"] is False
    assert published["loom"]["held"] is False
    assert published["reverie"]["rows"] == float(motive_gains.PER_ORIGIN_ROWS)
    #: The bounds hold, and they are what stop a learned number reordering
    #: section 7's spread.
    for cell in published.values():
        assert motive_gains.GAIN_MIN <= cell["gain"] <= motive_gains.GAIN_MAX


def test_NINE_OF_EITHER_IS_HELD_AT_1_POINT_0_AND_THE_ROW_SAYS_SO(store):
    """One short of the threshold: the gain is 1.0 and the cell says `held`.

    `mean` is still published, so a reader can see what the gain is about to be --
    the figure and the hold are two facts and the row carries both. MUTATION: use
    `>` instead of `>=` against `PER_ORIGIN_ROWS` (or drop the hold entirely).
    """
    nine = motive_gains.PER_ORIGIN_ROWS - 1
    drive_raises(store, origin="reverie", attentive=True, n=nine)
    drive_raises(store, origin="loom", attentive=False, n=nine)
    motive_gains.fold(store, now=BASE_WALL)
    published = motive_gains.published(store)
    for origin in ("reverie", "loom"):
        assert published[origin]["held"] is True
        assert published[origin]["gain"] == 1.0
        assert published[origin]["rows"] == float(nine)
    #: The held cell's own mean is NOT 0.5 -- it is the reading the gain is
    #: withheld from, which is the thing that makes `held` worth printing.
    assert published["reverie"]["mean"] > 0.5
    assert published["loom"]["mean"] < 0.5
    #: And the tenth closes it.
    drive_raises(store, origin="reverie", attentive=True, n=1)
    motive_gains.fold(store, now=BASE_WALL)
    assert motive_gains.published(store)["reverie"]["held"] is False


def test_A_NEUTRAL_ROW_MOVES_NOTHING(store):
    """3.8's "answered moments" and `receptivity.update`'s own rule.

    A neutral outcome is the robot raising something and the person carrying on.
    It does not even increment `rows`, so it cannot carry an origin over the
    threshold and un-hold a gain nothing has answered. MUTATION: count neutral as
    a loss, or as a row; both red here and the second reds the `held` arm too.
    """
    #: `attentive=None` is the roster not carrying the person, which
    #: `verdict_for` reads as NEUTRAL -- the production path to a neutral row.
    written = drive_raises(store, origin="reverie", attentive=None,
                           n=motive_gains.PER_ORIGIN_ROWS + 2)
    assert {row["verdict"] for row in written} == {rows.OUTCOME_NEUTRAL}
    got = motive_gains.fold(store, now=BASE_WALL)
    assert got["folded"] == 0
    assert got["neutral"] == motive_gains.PER_ORIGIN_ROWS + 2
    #: Nothing learned: no cell at all, so the reader answers 1.0 by absence.
    assert motive_gains.published(store) == {}
    assert motive_gains.gain_for(motive_gains.read(store), "reverie") == 1.0


def test_UPDATE_ITSELF_REFUSES_A_NEUTRAL_no_matter_who_calls_it():
    """`update`'s own contract, driven directly.

    **AND THE MUTATION SWEEP IS WHY THIS ARM EXISTS.** `fold` skips a neutral row
    before it ever calls `update`, so "neutral counts as a loss" and "neutral
    counts as a row" applied to `update` reded NOTHING -- two mutations with no
    arm over a rule stated in two places. The rule belongs to both and now both
    are pinned: this one, and `test_A_NEUTRAL_ROW_MOVES_NOTHING` for `fold`.
    """
    fresh = motive_gains.empty_counts(since="t")
    for verdict in (motive_gains.NEUTRAL, "", "unknown"):
        counts = motive_gains.empty_counts(since="t")
        assert motive_gains.update(counts, verdict=verdict) == fresh
    wins = motive_gains.update(motive_gains.empty_counts(since="t"),
                               verdict=motive_gains.POSITIVE)
    assert (wins["wins"], wins["losses"], wins["rows"]) == (1.0, 0.0, 1.0)
    losses = motive_gains.update(motive_gains.empty_counts(since="t"),
                                 verdict=motive_gains.NEGATIVE)
    assert (losses["wins"], losses["losses"], losses["rows"]) == (0.0, 1.0, 1.0)


def test_MOTIVE_GAIN_EXEMPTS_AN_OBLIGATION_ON_ITS_OWN_TERMS():
    """`motive_gain` directly, on an `Item` that never went through a row.

    **THE SWEEP FOUND THIS ONE TOO.** Through `to_candidate` the obligation clause
    is unreachable: `as_row` stores an obligation's `value` as 30, `from_row`
    brings it back as `value_asked`, and 30 is not any origin's table entry -- so
    `self_priced` already answers 1.0 and dropping `item.obligation` reded
    nothing. The clause is still the RULE and not a redundancy (an in-process item
    carries no `value_asked` at all), so it is pinned where it is reachable.
    """
    plain = agenda.Item(subject="s", origin="reverie")
    assert plain.value_asked is None
    assert agenda.self_priced(plain) is False
    assert agenda.motive_gain(plain, {"reverie": 1.4}) == pytest.approx(1.4)

    promise = agenda.Item(subject="s", origin="reverie", must_by=BASE_WALL + 60.0)
    assert promise.obligation is True and promise.value_asked is None
    assert agenda.self_priced(promise) is False, "the obligation clause is the only guard"
    assert agenda.motive_gain(promise, {"reverie": 1.4}) == 1.0
    assert agenda.motive_gain(promise, {"reverie": motive_gains.GAIN_MIN}) == 1.0


def test_AN_ACT_ABOUT_THE_ROOM_IS_NOT_EVIDENCE_ABOUT_AN_ORIGIN(store):
    """Non-empty `who` is "somebody received it", and an empty one never did.

    It is NOT `receptivity.identified`: that faculty refuses an `anon:`/`tr:` key
    because the history would be the wrong person's tomorrow, and here the
    subject is the ORIGIN, so an act received by a face the tracker has not named
    is still a lived, answered moment. An EMPTY `who` is excluded for the other
    reason -- nobody received it. MUTATION: drop the `who` test and these rows
    fall through to the verdict check and are counted `neutral` instead, with
    `no_who` at 0.
    """
    written = drive_raises(store, origin="reverie", attentive=True,
                           n=motive_gains.PER_ORIGIN_ROWS, who=None)
    assert [row["who"] for row in written] == [None] * motive_gains.PER_ORIGIN_ROWS
    got = motive_gains.fold(store, now=BASE_WALL)
    assert got["no_who"] == motive_gains.PER_ORIGIN_ROWS
    assert got["neutral"] == 0 and got["folded"] == 0
    assert motive_gains.published(store) == {}
    #: A tracker's key IS evidence here, which is the half that parts company
    #: with receptivity -- same rows, same count, folded.
    drive_raises(store, origin="reverie", attentive=True,
                 n=motive_gains.PER_ORIGIN_ROWS, who="anon:ab12")
    after = motive_gains.fold(store, now=BASE_WALL)
    assert after["folded"] == motive_gains.PER_ORIGIN_ROWS
    assert motive_gains.published(store)["reverie"]["held"] is False


def test_A_NON_RAISE_IS_COUNTED_AND_NEVER_FILED_UNDER_AN_EMPTY_ORIGIN(store):
    """The mixed fold: 2,489 of the live store's 2,489 outcome rows are rung 0 or 2.

    So this is not a corner -- it is almost the whole ledger, and an unfiltered
    fold would mint one posterior keyed `""` out of it and learn an "origin" that
    is every wordless act pooled. MUTATION: drop the `origin` test and `published`
    grows a `""` key while `no_origin` reads 0.
    """
    #: One real raise, and one glance -- both through their own writers.
    drive_raises(store, origin="reverie", attentive=True, n=1)
    now = [5000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    assert answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0) is not None
    now[0] += rows.OUTCOME_WINDOW_S + 0.1
    glance = answerer.score(attentive={"id:Ryan": True})
    assert len(glance) == 1 and glance[0]["origin"] == ""

    got = motive_gains.fold(store, now=BASE_WALL)
    assert got["no_origin"] == 1, "the glance was not counted"
    assert got["folded"] == 1
    assert set(motive_gains.published(store)) == {"reverie"}
    assert "" not in motive_gains.published(store)


def test_THE_DISCOUNT_HALVES_A_SEVEN_NIGHT_OLD_ROWS_WEIGHT(store):
    """The number comes from THE RULE and not from a clock.

    `NIGHTLY_DISCOUNT ** 7` is below half and `** 6` is above it, so the window is
    a week of answered moments. Seven nights with no new rows also push the origin
    back below `PER_ORIGIN_ROWS`, which is the behaviour the discount exists for:
    ten outcomes from a month ago are not ten outcomes about today. MUTATION: set
    `NIGHTLY_DISCOUNT = 1.0`, or discount `wins`/`losses` and not `rows`.
    """
    fresh = float(motive_gains.PER_ORIGIN_ROWS)
    drive_raises(store, origin="reverie", attentive=True,
                 n=motive_gains.PER_ORIGIN_ROWS)
    motive_gains.fold(store, now=BASE_WALL)
    assert motive_gains.published(store)["reverie"]["rows"] == fresh

    def weight() -> float:
        return float(motive_gains.published(store)["reverie"]["rows"])

    #: SIX nights: still worth more than half of itself.
    for _ in range(6):
        motive_gains.fold(store, now=BASE_WALL, nightly_discount=True)
    assert weight() > fresh / 2.0
    assert weight() == pytest.approx(fresh * motive_gains.NIGHTLY_DISCOUNT ** 6,
                                     rel=1e-3)
    #: THE SEVENTH takes it under half -- and under the threshold, so the gain
    #: is held again.
    motive_gains.fold(store, now=BASE_WALL, nightly_discount=True)
    assert weight() < fresh / 2.0
    assert weight() == pytest.approx(fresh * motive_gains.NIGHTLY_DISCOUNT ** 7,
                                     rel=1e-3)
    assert motive_gains.published(store)["reverie"]["held"] is True
    assert motive_gains.published(store)["reverie"]["gain"] == 1.0


def test_A_FOLD_RUN_TWICE_OVER_THE_SAME_ROWS_IS_IDEMPOTENT(store):
    """The CURSOR, and `update` ADDS -- so a re-read would count the night twice.

    MUTATION: start the query from 0 instead of the cursor, or stop writing the
    cursor; either doubles `rows` on the second call.
    """
    drive_raises(store, origin="reverie", attentive=True,
                 n=motive_gains.PER_ORIGIN_ROWS)
    first = motive_gains.fold(store, now=BASE_WALL)
    after_first = motive_gains.published(store)
    second = motive_gains.fold(store, now=BASE_WALL)
    assert second["folded"] == 0
    assert second["cursor"] == first["cursor"] > 0
    assert motive_gains.published(store) == after_first
    #: A third fold after NEW rows moves it, so the idempotence is about the
    #: rows already read and not about the fold refusing to work twice.
    drive_raises(store, origin="reverie", attentive=True, n=1)
    third = motive_gains.fold(store, now=BASE_WALL)
    assert third["folded"] == 1
    assert (motive_gains.published(store)["reverie"]["rows"]
            == float(motive_gains.PER_ORIGIN_ROWS + 1))


def test_the_faculty_sits_at_its_OWN_ORDER_SLOT_AFTER_RECEPTIVITY():
    """Registered, deterministic, Tier A, and `deps` is for ORDER only.

    MUTATION: drop `motive_gains` from `ENGINE_MODULES`, or rename
    `register_faculties`; `assemble()` does not raise for either, so a registry
    read is the only thing that catches it (the unwired-entry-point shape).
    """
    assembled = {f.name: f for f in faculties.assemble()}
    assert faculties.skipped() == {}
    got = assembled["motive_gains"]
    assert got.order == faculties.ORDER["motive_gains"]
    assert got.order > assembled["receptivity"].order
    assert got.deps == ("receptivity",)
    assert got.tier == "a"
    assert got.run is motive_gains.nightly


# ------------------------------------------------------ clause 3: the reader


def test_a_stored_items_gain_is_SPENT_and_value_asked_is_not_how_you_tell(store):
    """**THE TRAP THE FIRST CUT OF 325 WALKED INTO, BOTH HALVES IN ONE ARM.**

    `from_row` sets `value_asked` from the stored `value` on EVERY row, so a gain
    exempted on `value_asked is not None` exempts every item in production and
    turns 3.8 off -- while an `item(value_asked=40.0)` arm goes on passing. The
    discriminator is the comparison with the table, so both halves are asserted
    through `as_row`/`to_candidate`, the only path a candidate is built on.

    MUTATION: exempt on `value_asked is not None` and the first half reds; drop
    `self_priced` entirely and the second does.
    """
    row = agenda_row(origin="reverie")
    #: The premise, stated so the arm cannot be read as being about `Item`.
    item = agenda.from_row(row)
    assert item is not None and item.value_asked == agenda.VALUE_BY_ORIGIN["reverie"]
    assert agenda.self_priced(item) is False

    base = agenda.to_candidate(row, now=BASE_WALL)
    gained = agenda.to_candidate(row, now=BASE_WALL, gains={"reverie": 1.4})
    assert base is not None and gained is not None
    assert base.value == pytest.approx(agenda.VALUE_BY_ORIGIN["reverie"])
    assert gained.value == pytest.approx(base.value * 1.4)
    assert gained.gain == pytest.approx(1.4)

    #: The other half: a faculty that named its OWN price is not re-priced.
    asked = agenda_row(origin="reverie", value_asked=11.0)
    asked_item = agenda.from_row(asked)
    assert asked_item is not None and agenda.self_priced(asked_item) is True
    unmoved = agenda.to_candidate(asked, now=BASE_WALL, gains={"reverie": 1.4})
    assert unmoved is not None
    assert unmoved.value == pytest.approx(11.0)
    assert unmoved.gain == 1.0


def test_an_OBLIGATION_IS_30_UNDER_ANY_GAIN(store):
    """A must-by is a promise, and the design prices promises, not faculties.

    `cooling_factor` states the same exemption in the same words. MUTATION: drop
    `item.obligation` from `motive_gain` and the 1.4 arm reads 42.0.
    """
    row = agenda_row(origin="reverie", must_by=BASE_WALL + 600.0)
    for gain in (motive_gains.GAIN_MIN, 1.0, motive_gains.GAIN_MAX):
        got = agenda.to_candidate(row, now=BASE_WALL, gains={"reverie": gain})
        assert got is not None
        assert got.obligation is True
        assert got.value == pytest.approx(agenda.OBLIGATION_VALUE)
        assert got.gain == 1.0


def test_THE_CANDIDATE_ROW_CARRIES_GAIN_BESIDE_VALUE(store):
    """So a census can tell the learned part from the asked part.

    MUTATION: drop `"gain"` from `Candidate.as_row`, or stop restoring it in
    `from_row`; the second reds the round-trip arm, which is what a candidate
    held through an opening and flushed later goes through.
    """
    row = agenda_row(origin="loom")
    got = agenda.to_candidate(row, now=BASE_WALL, gains={"loom": 0.6})
    assert got is not None
    held = got.as_row()
    assert held["gain"] == pytest.approx(0.6)
    assert held["value"] == pytest.approx(agenda.VALUE_BY_ORIGIN["loom"] * 0.6)
    #: The two are SEPARATE fields: the value alone cannot say which it is.
    assert held["gain"] != held["value"]
    back = candidates.from_row(held)
    assert back is not None and back.gain == pytest.approx(0.6)
    #: Every other producer is ungained and says so, rather than leaving a gap.
    assert candidates.Candidate(source="curiosity", target=None, value=3.0,
                                lowest_rung=4).as_row()["gain"] == 1.0
    #: A row written before 325 carries no `gain`, and that row meant 1.0.
    assert candidates.from_row({k: v for k, v in held.items()
                                if k != "gain"}).gain == 1.0


# -------------------------------------------------------- clause 4: the knob


def test_THE_KNOB_OFF_READS_1_POINT_0_EVERYWHERE_AND_THE_ROW_STILL_UPDATES(store):
    """A reader that can be turned off is cheaper to trust than a writer that can.

    MUTATION: gate `register_faculties` on the knob instead of `read`, and the
    "still writes" arm reds; drop the `enabled()` test from `read` and the 1.0
    arm reds.
    """
    off = {motive_gains.ENABLED_ENV: "0"}
    drive_raises(store, origin="reverie", attentive=True,
                 n=motive_gains.PER_ORIGIN_ROWS)
    #: THE WRITER STILL RUNS: the fold does not consult the knob at all.
    got = motive_gains.fold(store, now=BASE_WALL)
    assert got["folded"] == motive_gains.PER_ORIGIN_ROWS
    assert motive_gains.published(store)["reverie"]["gain"] > 1.0

    #: THE READER READS NOTHING, so every gain is 1.0 and no candidate moves.
    assert motive_gains.enabled(off) is False
    assert motive_gains.read(store, env=off) == {}
    assert motive_gains.gain_for(motive_gains.read(store, env=off), "reverie") == 1.0
    row = agenda_row(origin="reverie")
    quiet = agenda.to_candidate(row, now=BASE_WALL,
                               gains=motive_gains.read(store, env=off))
    live = agenda.to_candidate(row, now=BASE_WALL,
                              gains=motive_gains.read(store, env={}))
    assert quiet is not None and live is not None
    assert quiet.value == pytest.approx(agenda.VALUE_BY_ORIGIN["reverie"])
    assert quiet.gain == 1.0
    assert live.value > quiet.value


def test_the_knob_is_an_ALLOWLIST_and_defaults_ON():
    """A typo must leave the knob where it was and never turn it on."""
    assert motive_gains.ENABLED_ENV == "BRAIN_MIND_MOTIVE_GAINS"
    assert motive_gains.ENABLED_DEFAULT is True
    assert motive_gains.enabled({}) is True
    for word in ("1", "true", "yes", "on", "ON", " True "):
        assert motive_gains.enabled({motive_gains.ENABLED_ENV: word}) is True
    for word in ("0", "false", "no", "off", "ture", "maybe"):
        assert motive_gains.enabled({motive_gains.ENABLED_ENV: word}) is False


def test_THE_KNOB_AND_THE_ORIGINS_ARE_ON_THE_HEALTH_SURFACE(store):
    """`/health.mind.motive_gains`, read from the RUNNING CHILD.

    CLAUDE.md's evidence rule: a knob's state is read from the child, never a
    brief or a default -- and `BRAIN_MIND_MOTIVE_GAINS` is ABSENT from the environ
    when it takes the code default. MUTATION: drop the block from `health()`, or
    gate it on the knob (the faculty writes either way, so an off reader must
    still be able to show what the night folded).
    """
    from brain.mind_loop.loop import MindConfig, MindLoop

    drive_raises(store, origin="reverie", attentive=True,
                 n=motive_gains.PER_ORIGIN_ROWS)
    motive_gains.fold(store, now=BASE_WALL)

    on = MindLoop(store=store, gateway=None, engine=None,
                  config=MindConfig.from_env({}))
    block = on.health()["motive_gains"]
    assert block["enabled"] is True
    assert set(block["origins"]) == {"reverie"}
    assert block["origins"]["reverie"]["gain"] > 1.0
    assert block["origins"]["reverie"]["rows"] == float(motive_gains.PER_ORIGIN_ROWS)
    assert block["origins"]["reverie"]["held"] is False

    off = MindLoop(store=store, gateway=None, engine=None,
                   config=MindConfig.from_env({motive_gains.ENABLED_ENV: "0"}))
    off_block = off.health()["motive_gains"]
    assert off_block["enabled"] is False
    #: STILL LISTED with the knob off: the night still folded it.
    assert off_block["origins"]["reverie"]["gain"] > 1.0


def test_the_health_block_is_ABSENT_shaped_before_the_first_nightly(store):
    """No row yet is an EMPTY list of origins and not a missing key.

    The first gains row belongs to the next nightly pass, so this is the state
    every box is in at the landing -- and `{}` with `enabled: true` is what says
    "the reader is armed and the night has not run", which a missing key cannot.
    """
    from brain.mind_loop.loop import MindConfig, MindLoop

    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig.from_env({}))
    assert loop.health()["motive_gains"] == {"enabled": True, "origins": {}}
    assert motive_gains.published(store) == {}
    assert motive_gains.read(store) == {}


# ---------------------------------------------- clause 3: the WIRING at the tick


def test_THE_TICK_READS_THE_ROW_ONCE_AND_PASSES_THE_GAINS_IN(store):
    """**THE ONE ARM THAT PINS THE WIRING.** `MomentTask._agenda_candidates`.

    Every other reader arm above calls `to_candidate` with a mapping the test
    built, so all of them stay green with the production tick site never reading
    the row at all -- the unwired-entry-point shape this repo has found eight
    times. This drives the real candidate build against a real folded row.

    MUTATION: drop `gains=gains` from the `to_candidate` call in
    `_agenda_candidates`, or drop the `motive_gains.read` line; either reds here
    and NOWHERE else in this file.
    """
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    drive_raises(store, origin="reverie", attentive=True,
                 n=motive_gains.PER_ORIGIN_ROWS)
    motive_gains.fold(store, now=BASE_WALL)
    gain = motive_gains.published(store)["reverie"]["gain"]
    assert gain > 1.0

    #: The item goes in through the agenda's own writer, and the row it is read
    #: back out of is the row the tick reads.
    state = agenda.empty_state()
    state["items"] = [agenda_row(origin="reverie")]
    store.set("state", agenda.STATE, {"json": state}, writer="test")

    task = moment_mod.MomentTask(store, m, answerer=answerer,
                                 clock=lambda: now[0])
    got = task._agenda_candidates({"people": []}, now[0])
    assert len(got) == 1
    assert got[0].gain == pytest.approx(gain)
    assert got[0].value == pytest.approx(
        agenda.VALUE_BY_ORIGIN["reverie"] * gain)
