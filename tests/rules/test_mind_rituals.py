"""Rituals' rules: the lifecycle, the claim, and the honour that needs a line.

`docs/rules/mind-faculties.md` s5 (`rituals.py`). Section references are in
each docstring as `[s5]`.

The file's centre is `test_an_unspoken_proposal_is_not_an_honoured_day`, which
is **extraction bug 2** (D9): RRRobot honoured on `res.fired or res.proposed`,
so an inner-voice proposal that was never voiced counted as a day the beat was
lived, with `said=""`. `REWRITE-PLAN.md` 6.4 as corrected: "fixed in the port,
not carried".
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.nightly import Digest as Context

from mind import rituals

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 6)


def at(hour: int, minute: int = 0, *, day: date = DAY) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls.append({"consumer": consumer, "messages": messages,
                           "deadline_s": deadline_s})
        if not self.replies:
            raise RuntimeError("no reply queued")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def ctx(gateway=None, data=None, day: date = DAY) -> Context:
    return Context(target_date=day, data=dict(data or {}), gateway=gateway)


def arrival(store, name: str, ts: float) -> None:
    """One presence snapshot with `name` in it, and one without, before it.

    `person_arrival_events` is "a name present in presence_log snapshot N but
    not N-1" (s3), so an arrival needs the empty snapshot too.
    """
    store.append("ledger", {"source": "perception",
                            "json": {"ts": iso(ts - 60), "names": [], "present": False}},
                 writer="t")
    store.append("ledger", {"source": "perception",
                            "json": {"ts": iso(ts), "names": [name], "present": True}},
                 writer="t")


def days(count: int, start: date = date(2026, 8, 1)) -> list[str]:
    return [(start + _dt.timedelta(days=i)).isoformat() for i in range(count)]


# ------------------------------------------------------------- constants


def test_the_constants():
    """[s5] every number in the section's table."""
    assert (rituals.CONFIRM_OCCASIONS, rituals.CONFIRM_SPAN_DAYS) == (3, 3)
    assert (rituals.RETIRE_BASE_DAYS, rituals.FADE_BASE_DAYS) == (21, 21)
    assert rituals.CADENCE_MULT == 1.5
    assert (rituals.RETIRE_FADED_BASE_DAYS, rituals.RETIRE_FADED_MULT) == (45, 3)
    assert rituals.HONOR_STARVATION_SKIPS == 7
    assert (rituals.EVIDENCE_DAYS, rituals.LOG_MAX, rituals.TAIL_PRUNE) == (90, 40, 20)
    #: BRIEF 590: the active cap of 12 is gone.
    assert not hasattr(rituals, "ACTIVE_CAP")
    #: BRIEF 486: was the 1800 s window
    assert (rituals.SPACING_W, rituals.SPACING_HL_S) == (2.0, 1800)
    assert rituals.RECONCILE_AFTER_S == 360        # 2 x WAKE_TIMEOUT
    assert rituals.ABSENCE_CADENCE_FRACTION == 0.7
    assert (rituals.DEFAULT_WARMTH, rituals.DEFAULT_PRIORITY) == (0.6, 40)
    assert (rituals.SAID_CHARS, rituals.HONOR_EMOTE) == (240, ("affectionate", 0.3))
    assert (rituals.AUTHOR_ARRIVAL_DAYS, rituals.AUTHOR_MIN_DAYS) == (30, 4)
    assert (rituals.AUTHOR_SPREAD_MAX_MIN, rituals.AUTHOR_PAD_MIN) == (150, 60)
    assert (rituals.AUTHOR_WINDOW_LEAD_MIN, rituals.AUTHOR_WINDOW_TAIL_MIN) == (15, 30)
    assert (rituals.RELATIONAL_HONOR_DAYS, rituals.RELATIONAL_SPAN_DAYS,
            rituals.RELATIONAL_SAID_SAMPLE) == (5, 7, 8)
    assert rituals.MODEL_TIMEOUT_S == 60.0


def test_the_two_seeds_are_born_confirmed():
    """[s5] "`morning-greeting` (ryan, 07:30-10:30, priority 40) and
    `welcome-back` (any person, min absence 48 h, priority 60), both born
    `confirmed`" (`rituals.py:256-280`)."""
    state = rituals.empty_state(date=DAY.isoformat())
    morning = rituals.find(state, "morning-greeting")
    welcome = rituals.find(state, "welcome-back")
    assert morning["status"] == welcome["status"] == "confirmed"
    assert (morning["priority"], welcome["priority"]) == (40, 60)
    assert morning["trigger"]["window_start"] == "07:30"
    assert morning["trigger"]["window_end"] == "10:30"
    assert welcome["trigger"]["min_absence_hours"] == 48
    # "`daily` for first_presence_in_window, `per_return` otherwise"
    assert (morning["cooldown"], welcome["cooldown"]) == ("daily", "per_return")


def test_the_record_carries_every_field():
    """[s5] `rituals.py:231-244`, the field list."""
    row = rituals.new_ritual(title="x", trigger={"kind": "first_presence_in_window"})
    for field in ("id", "title", "prompt", "trigger", "status", "relationship", "origin",
                  "created_by", "warmth", "priority", "cooldown", "occasions",
                  "honor_days", "last_occasion_at", "last_honor_at", "last_demoted_at",
                  "skip_recent", "pending", "first_seen", "last_fired", "last_honored",
                  "confirmed_at", "relational_confirmed_at", "created"):
        assert field in row


def test_the_stay_quiet_clause_rides_every_claim(store):
    """[s5] "every prompt ends with `say_contract(_RITUAL_STAY_IF)`", after "the
    morning greeting drew 0 honors in 19 days ... fixed 2026-06-25"."""
    assert "genuinely unavailable" in rituals.STAY_IF
    claimed = rituals.claim(store, now=at(8), present=["ryan"])
    assert claimed is not None and claimed["say_contract"] == rituals.STAY_IF


# ------------------------------------------------------------- lifecycle


def test_confirm_needs_three_occasions_over_three_days():
    """[s5] "candidate → confirmed when occasions strictly after
    `last_demoted_at` number ≥3 on a span ≥3 calendar days" -- "anti-burst"."""
    state = {"rituals": [rituals.new_ritual(id="r", title="r", first_seen="2026-08-01",
                                            trigger={"kind": "first_presence_in_window",
                                                     "person": "ryan"})]}
    row = state["rituals"][0]
    row["occasions"] = ["2026-08-01", "2026-08-02"]
    rituals.lifecycle(state, today="2026-08-03", cadence={}, confirm=True)
    assert row["status"] == "candidate"          # three days but only two occasions
    row["occasions"] = ["2026-08-01", "2026-08-01", "2026-08-02"]
    rituals.lifecycle(state, today="2026-08-03", cadence={}, confirm=True)
    assert row["status"] == "candidate"          # a burst: two distinct days
    row["occasions"] = ["2026-08-01", "2026-08-02", "2026-08-04"]
    rituals.lifecycle(state, today="2026-08-04", cadence={}, confirm=True)
    assert row["status"] == "confirmed" and row["confirmed_at"] == "2026-08-04"


def test_only_occasions_after_the_last_demotion_count():
    """[s5] "occasions strictly after `last_demoted_at`"."""
    row = rituals.new_ritual(id="r", title="r", status="candidate",
                             trigger={"kind": "first_presence_in_window", "person": "ryan"})
    row["occasions"] = ["2026-08-01", "2026-08-02", "2026-08-05"]
    row["last_demoted_at"] = "2026-08-03"
    state = {"rituals": [row]}
    rituals.lifecycle(state, today="2026-08-06", cadence={}, confirm=True)
    assert row["status"] == "candidate"


def test_a_candidate_that_never_recurred_retires_on_the_widened_window():
    """[s5] "never recurred and older than max(21 d, 1.5 × person cadence) →
    retired" -- "a known-monthly person's welcome-back isn't retired before
    their first visit"."""
    row = rituals.new_ritual(id="r", title="r", status="candidate", first_seen="2026-08-01",
                             trigger={"kind": "return_after_absence", "person": "sam"})
    state = {"rituals": [row]}
    rituals.lifecycle(state, today="2026-08-25", cadence={"sam": 30.0}, confirm=False)
    assert row["status"] == "candidate"          # 1.5 x 30 = 45 days
    rituals.lifecycle(state, today="2026-08-25", cadence={"sam": None}, confirm=False)
    assert row["status"] == "retired"            # the base 21
    assert rituals.window_days(21.0, 30.0) == 45.0
    assert rituals.window_days(21.0, None) == 21.0


def test_a_confirmed_beat_fades_on_occasion_quiet_and_on_honor_starvation():
    """[s5] the two fades: "last occasion older than max(21 d, 1.5 × cadence)"
    and "zero honors since confirm/demote, `skip_recent ≥ 7`" -- "no immortal
    beat" (2026-06-21)."""
    quiet = rituals.new_ritual(id="q", title="q", status="confirmed",
                               confirmed_at="2026-07-01",
                               trigger={"kind": "first_presence_in_window", "person": "ryan"})
    quiet["occasions"] = ["2026-08-01"]
    starved = rituals.new_ritual(id="s", title="s", status="confirmed",
                                 confirmed_at="2026-08-20",
                                 trigger={"kind": "first_presence_in_window",
                                          "person": "ryan"})
    starved["occasions"] = ["2026-08-25"]
    starved["skip_recent"] = 7
    state = {"rituals": [quiet, starved]}
    changes = rituals.lifecycle(state, today="2026-08-26", cadence={}, confirm=False)
    assert quiet["status"] == "faded" and quiet["last_demoted_at"] == "2026-08-26"
    assert starved["status"] == "faded"
    assert {c["why"] for c in changes} == {"occasion quiet", "honor starvation"}


def test_a_faded_beat_revives_on_a_fresh_spread_and_resets_its_skips():
    """[s5] "faded → confirmed on a fresh spread; `confirmed_at` restamped,
    `skip_recent = 0`" -- "else a starved beat re-fades instantly"."""
    row = rituals.new_ritual(id="r", title="r", status="faded",
                             trigger={"kind": "first_presence_in_window", "person": "ryan"})
    row["last_demoted_at"] = "2026-08-01"
    row["skip_recent"] = 9
    row["occasions"] = ["2026-08-02", "2026-08-03", "2026-08-05"]
    state = {"rituals": [row]}
    rituals.lifecycle(state, today="2026-08-06", cadence={}, confirm=True)
    assert row["status"] == "confirmed" and row["skip_recent"] == 0
    assert row["confirmed_at"] == "2026-08-06"


def test_a_faded_beat_retires_on_the_longer_window():
    """[s5] "faded quiet longer than max(45 d, 3 × cadence) → retired"."""
    row = rituals.new_ritual(id="r", title="r", status="faded",
                             trigger={"kind": "return_after_absence", "person": "sam"})
    row["last_demoted_at"] = "2026-07-01"
    state = {"rituals": [row]}
    rituals.lifecycle(state, today="2026-08-20", cadence={"sam": 30.0}, confirm=False)
    assert row["status"] == "faded"              # 3 x 30 = 90 days
    rituals.lifecycle(state, today="2026-08-20", cadence={}, confirm=False)
    assert row["status"] == "retired"            # the base 45


def test_review_never_confirms():
    """[s5] "`review` never confirms ... confirm needs proactive-tick-accrued
    occasions during the day" (`rituals.py:954-955`)."""
    row = rituals.new_ritual(id="r", title="r", status="candidate",
                             trigger={"kind": "first_presence_in_window", "person": "ryan"})
    row["occasions"] = ["2026-08-01", "2026-08-02", "2026-08-04"]
    state = {"rituals": [row]}
    rituals.lifecycle(state, today="2026-08-04", cadence={}, confirm=False)
    assert row["status"] == "candidate"


def test_the_retired_tail_is_pruned_but_never_a_live_row():
    """[s5] "faded/retired tail pruned to 20 (never a live one)"."""
    state = {"rituals": [rituals.new_ritual(id=f"r{i}", title="r", status="retired")
                         for i in range(30)]
             + [rituals.new_ritual(id="live", title="live", status="confirmed")]}
    rituals.prune_tail(state)
    assert len(state["rituals"]) == rituals.TAIL_PRUNE + 1
    assert rituals.find(state, "live") is not None
    assert rituals.find(state, "r0") is None      # the oldest went first


def test_occasions_accrue_unconditionally_and_cap_at_ninety_days():
    """[s5] "unconditional, every tick, for candidate/confirmed/faded whose
    occasion is live" -- "decoupled from the FIRE predicate, so a confirmed beat
    keeps accruing and never fades while live". And the 90-day evidence cap."""
    state = rituals.empty_state(date="2026-08-01")
    touched = rituals.accrue(state, person="ryan", kind="first_presence_in_window",
                             today="2026-08-02", now=at(8))
    assert touched == ["morning-greeting"]
    again = rituals.accrue(state, person="ryan", kind="first_presence_in_window",
                           today="2026-08-02", now=at(9))
    assert again == []                            # one occasion per day
    row = rituals.find(state, "morning-greeting")
    row["occasions"] = days(rituals.EVIDENCE_DAYS + 5)
    rituals.accrue(state, person="ryan", kind="first_presence_in_window",
                   today="2026-12-01", now=at(8))
    assert len(row["occasions"]) == rituals.EVIDENCE_DAYS


def test_a_retired_beat_does_not_accrue():
    state = rituals.empty_state(date="2026-08-01")
    rituals.find(state, "morning-greeting")["status"] = "retired"
    assert rituals.accrue(state, person="ryan", kind="first_presence_in_window",
                          today="2026-08-02", now=at(8)) == []


# ------------------------------------------------------------ the claim


def test_only_confirmed_beats_fire_and_the_window_is_respected(store):
    """[s5] "only `confirmed`; first_presence: person present, in window, not
    fired on this calendar day" -- "Candidates never fire"."""
    state = rituals.empty_state(date=DAY.isoformat())
    rituals.find(state, "morning-greeting")["status"] = "candidate"
    rituals.save(store, state)
    assert rituals.claim(store, now=at(8), present=["ryan"]) is None

    state = rituals.load(store)
    rituals.find(state, "morning-greeting")["status"] = "confirmed"
    rituals.save(store, state)
    assert rituals.claim(store, now=at(11, 30), present=["ryan"]) is None   # out of window
    assert rituals.claim(store, now=at(8), present=["ryan"])["id"] == "morning-greeting"


def test_a_beat_fires_once_a_calendar_day(store):
    """[s5] "not fired on this calendar day", and the corollary the reconcile
    rule adds: a claim nobody honoured reverts after 360 s and the day is free
    again ("proactive-tick crashed mid/post-wake, outcome unknown")."""
    claimed = rituals.claim(store, now=at(8), present=["ryan"])
    assert claimed is not None
    rituals.honor(store, claimed["fire_id"], now=at(8, 1), spoken="Good morning.")
    assert rituals.claim(store, now=at(9), present=["ryan"]) is None
    tomorrow = date(2026, 9, 7)
    assert rituals.claim(store, now=at(8, day=tomorrow), present=["ryan"]) is not None


def test_no_claim_within_the_social_beat_spacing(store):
    """[s5] "no claim if any ritual fired within 1800 s"; BRIEF 486: the
    spacing is pressure, and a default beat waits about the old 30 min."""
    state = rituals.load(store, date=DAY.isoformat())
    rituals.find(state, "welcome-back")["last_fired"] = at(7, 50)
    rituals.save(store, state)
    assert rituals.claim(store, now=at(8), present=["ryan"]) is None
    assert rituals.claim(store, now=at(8, 21), present=["ryan"]) is not None


def test_the_spool_guard_blocks_the_claim(store):
    """[s5] "no claim while an `iv_proposals/*.json` with `shape ==
    'ritual-beat'` exists" -- "a second claim would double-greet; the spool TTL
    is 15 min" (act-shapes §4.4, 2026-07-03)."""
    store.set("state", rituals.SPOOL_STATE,
              {"json": {"id": "p1", "row": "ritual", "shape": "ritual-beat",
                        "expires_at": at(8, 15)}}, writer="t")
    assert rituals.spool_blocked(store) is True
    assert rituals.claim(store, now=at(8), present=["ryan"]) is None
    store.set("state", rituals.SPOOL_STATE, {"json": {}}, writer="t")
    assert rituals.spool_blocked(store) is False
    assert rituals.claim(store, now=at(8), present=["ryan"]) is not None


def test_quiet_hours_stop_the_claim_unless_forced(store):
    """[s5] "skipped in quiet hours and on `--force`"
    (brief 137's `[s5]`; `proactive-tick.py` names no file in this tree,
    measured 2026-10-26 against `git ls-files`). The window is
    `mind/src/mind/common.py`'s `quiet_hours`."""
    assert rituals.claim(store, now=at(2), present=["ryan"]) is None
    assert rituals.claim(store, now=at(2), present=["ryan"], force=True) is None  # no window
    state = rituals.load(store, date=DAY.isoformat())
    assert rituals.find(state, "morning-greeting")["pending"] is None


def test_the_claim_transaction_stamps_the_pending_row(store):
    """[s5] "stamp `pending {at, fire_id, person, kind, prev_last_fired,
    prev_last_present_at, prev_last_welcomed_at}`, `last_fired = now`,
    `seen[p].last_welcomed_at = now`, log `claimed`" -- "a recoverable
    transaction"."""
    claimed = rituals.claim(store, now=at(8), present=["ryan"])
    state = rituals.load(store)
    row = rituals.find(state, "morning-greeting")
    pending = row["pending"]
    assert set(pending) == {"at", "fire_id", "person", "kind", "prev_last_fired",
                            "prev_last_present_at", "prev_last_welcomed_at"}
    assert pending["fire_id"] == claimed["fire_id"] and pending["person"] == "ryan"
    assert row["last_fired"] == at(8)
    assert state["seen"]["ryan"]["last_welcomed_at"] == at(8)
    assert state["log"][-1]["event"] == "claimed"
    assert [r["json"]["event"] for r in store.query("ledger", where={"source": "rituals"})] \
        == ["claimed"]


def test_a_return_needs_the_absence_gap_widened_by_cadence(store):
    """[s5] "return: gap ≥ threshold", the threshold being
    `max(min_absence_hours, 0.7 × cadence)` (`rituals.py:69-70,204-208`)."""
    state = rituals.empty_state(date=DAY.isoformat())
    rituals.find(state, "morning-greeting")["status"] = "retired"
    state["seen"] = {"sam": {"last_present_at": at(8) - 60 * 3600, "last_present_day":
                             "2026-09-03"}}
    rituals.save(store, state)
    assert rituals.claim(store, now=at(8), present=["sam"])["id"] == "welcome-back"


def test_a_pending_older_than_the_reconcile_window_reverts(store):
    """[s5] "a `pending` older than 360 s → REVERT and log `reconciled`" --
    "proactive-tick crashed mid/post-wake, outcome unknown"."""
    rituals.claim(store, now=at(8), present=["ryan"])
    state = rituals.load(store)
    before = rituals.find(state, "morning-greeting")["pending"]["prev_last_fired"]
    rituals.reconcile(state, now=at(8) + rituals.RECONCILE_AFTER_S + 1, blocked=False)
    row = rituals.find(state, "morning-greeting")
    assert row["pending"] is None and row["last_fired"] == before
    assert state["log"][-1]["event"] == "reconciled"


def test_reconcile_skips_while_the_spool_holds_a_beat(store):
    """[s5] "reconcile also skips" under the spool guard."""
    rituals.claim(store, now=at(8), present=["ryan"])
    state = rituals.load(store)
    rituals.reconcile(state, now=at(9), blocked=True)
    assert rituals.find(state, "morning-greeting")["pending"] is not None


# --------------------------------------------------- the honour (bug 2)


def test_a_spoken_line_is_an_honoured_day(store):
    """[s5] "append honor day, `skip_recent=0`, log `honored` with `said` =
    first 240 chars of `iv_spoken`, emote affectionate 0.3"."""
    claimed = rituals.claim(store, now=at(8), present=["ryan"])
    outcome = rituals.honor(store, claimed["fire_id"], now=at(8, 1),
                            spoken="Good morning. " + "x" * 400)
    assert outcome["outcome"] == "honored"
    row = rituals.find(rituals.load(store), "morning-greeting")
    assert row["honor_days"] == [DAY.isoformat()] and row["skip_recent"] == 0
    assert row["pending"] is None and row["last_honored"] == at(8, 1)
    entry = rituals.load(store)["log"][-1]
    assert entry["event"] == "honored" and len(entry["said"]) == rituals.SAID_CHARS
    assert entry["emote"] == list(rituals.HONOR_EMOTE)


def test_an_unspoken_proposal_is_not_an_honoured_day(store):
    """[D9] **extraction bug 2, fixed.**

    RRRobot: "`res.fired or res.proposed` → append honor day ... `said` = first
    240 chars of `iv_spoken` only when `fired`" (`rituals.py:595-632`), so a
    proposal the inner voice never voiced was an honoured day with `said=""`.
    `REWRITE-PLAN.md` 6.4 as corrected calls it a bug and the brief gives the
    rule: an honoured day needs a spoken line. Here the same outcome is
    `silent`: the skip counter moves toward the seven that fade the beat, and
    no `said` row reaches the relational judge -- which agrees with the
    upstream half-fix, "the durable-mint content-judge must not learn from a
    draft" (2026-06-30).
    """
    claimed = rituals.claim(store, now=at(8), present=["ryan"])
    outcome = rituals.honor(store, claimed["fire_id"], now=at(8, 1), proposed=True)
    assert outcome["outcome"] == "silent"
    row = rituals.find(rituals.load(store), "morning-greeting")
    assert row["honor_days"] == []
    assert row["skip_recent"] == 1
    assert row["pending"] is None
    entry = rituals.load(store)["log"][-1]
    assert entry["event"] == "silent" and entry["why"] == "unspoken proposal"
    assert "said" not in entry


def test_staying_quiet_counts_a_skip(store):
    """[s5] "`was_silent` → `skip_recent += 1`, log `silent`"."""
    claimed = rituals.claim(store, now=at(8), present=["ryan"])
    outcome = rituals.honor(store, claimed["fire_id"], now=at(8, 1), was_silent=True)
    assert outcome["outcome"] == "silent"
    assert rituals.find(rituals.load(store), "morning-greeting")["skip_recent"] == 1


def test_any_other_outcome_reverts(store):
    """[s5] "anything else → REVERT (restore `last_fired`, and the presence
    heartbeat only if the person is still present) and log `reverted`"."""
    claimed = rituals.claim(store, now=at(8, 5), present=["ryan"])
    state = rituals.load(store)
    before = rituals.find(state, "morning-greeting")["pending"]["prev_last_fired"]
    outcome = rituals.honor(store, claimed["fire_id"], now=at(8, 6))
    assert outcome["outcome"] == "reverted"
    row = rituals.find(rituals.load(store), "morning-greeting")
    assert row["last_fired"] == before and row["honor_days"] == []


def test_a_fire_id_mismatch_is_a_no_op(store):
    """[s5] "no-op on fire_id mismatch"."""
    rituals.claim(store, now=at(8), present=["ryan"])
    outcome = rituals.honor(store, "not-a-fire-id", now=at(8, 1), spoken="hello")
    assert outcome["ok"] is False and outcome["outcome"] == "no-op"
    assert rituals.find(rituals.load(store), "morning-greeting")["pending"] is not None


# ------------------------------------------------ propose and reinforce


def test_propose_dedupes_and_no_count_refuses(store):
    """[s5] "dedup by (kind, person, slug of prompt); active cap 12; new rows
    are `candidate`". BRIEF 590 (was
    `test_propose_dedupes_and_respects_the_active_cap`): no active cap; the
    two seeded beats, "Tea" and twelve more all stand."""
    first = rituals.propose(store, title="Tea", prompt="Offer tea.",
                            kind="first_presence_in_window", person="sam", now=at(9))
    assert first["status"] == "candidate"
    assert rituals.propose(store, title="Tea again", prompt="Offer tea.",
                           kind="first_presence_in_window", person="sam", now=at(9)) is None
    for i in range(12):
        assert rituals.propose(store, title=f"t{i}", prompt=f"p{i}",
                               kind="first_presence_in_window", person="sam",
                               now=at(9)) is not None
    #: BRIEF 678: three seeds now (the morning briefing beside the two).
    assert len(rituals.active(rituals.load(store))) == 3 + 1 + 12


def test_reinforce_appends_an_occasion_and_never_mints(store):
    """[s5] "appends today's occasion to an existing live ritual only; never
    mints" -- "a mint is structurally impossible"."""
    assert rituals.reinforce(store, "no-such-ritual", now=at(9)) is False
    assert rituals.reinforce(store, "morning-greeting", now=at(9)) is True
    row = rituals.find(rituals.load(store), "morning-greeting")
    assert row["occasions"] == [DAY.isoformat()] and row["origin"] == "s1-reinforced"


# --------------------------------------------------------- the review


def test_the_nightly_author_gate_and_its_window(store):
    """[s5] "people with ≥4 distinct arrival days whose minute-of-day 10-90
    percentile spread ≤150 min and no existing first_presence beat; window =
    median − max(60, spread) − 15 to median + max(60, spread) + 30" -- "arrival
    here is really first-DETECTION (the camera is off pre-6am), so a tight
    window would skew late"."""
    events = {"sam": [at(9, 0, day=date(2026, 9, d)) for d in (1, 2, 3, 4)]}
    state = rituals.empty_state(date=DAY.isoformat())
    candidates = rituals.author_candidates(events, state)
    assert [c["person"] for c in candidates] == ["sam"]
    # median 09:00, spread 0 -> pad 60: 09:00-60-15 = 07:45, 09:00+60+30 = 10:30
    assert candidates[0]["window_start"] == "07:45"
    assert candidates[0]["window_end"] == "10:30"

    three = {"sam": [at(9, 0, day=date(2026, 9, d)) for d in (1, 2, 3)]}
    assert rituals.author_candidates(three, state) == []
    wide = {"sam": [at(h, 0, day=date(2026, 9, d))
                    for d, h in ((1, 6), (2, 12), (3, 18), (4, 20))]}
    assert rituals.author_candidates(wide, state) == []
    ryan = {"ryan": [at(9, 0, day=date(2026, 9, d)) for d in (1, 2, 3, 4)]}
    assert rituals.author_candidates(ryan, state) == []   # already has a beat


def test_the_review_authors_only_what_the_model_names(store):
    """[s5] the model gate `{author:[names]}`, and the row it mints: "id
    `arrival-<name>`, origin `nightly`, candidate"."""
    for day in (1, 2, 3, 4):
        arrival(store, "sam", at(9, 0, day=date(2026, 9, day)))
    gateway = Gateway({"author": ["sam"]})
    outcome = rituals.nightly(store, ctx(gateway), DAY)
    assert outcome["authored"] == ["arrival-sam"]
    row = rituals.find(rituals.load(store), "arrival-sam")
    assert row["status"] == "candidate" and row["origin"] == "nightly"
    # Task 20 D.1: sized from this call's own input, with the rules' 60 s as
    # the floor -- never below it.
    assert gateway.calls[0]["deadline_s"] >= rituals.MODEL_TIMEOUT_S == 60.0
    assert rituals.STAY_IF in gateway.calls[0]["messages"][0]["content"]

    # and a name the model did not return is not authored
    for day in (1, 2, 3, 4):
        arrival(store, "kim", at(9, 0, day=date(2026, 9, day)))
    assert rituals.nightly(store, ctx(Gateway({"author": []})), DAY)["authored"] == []


def test_the_relational_mint_needs_five_honoured_days_over_seven_with_said():
    """[s5] "eligible when ≥5 distinct honor days spanning ≥7 days, not yet
    minted, has a relationship, and has honored log rows with `said`" -- "guards
    against fired≠beat (it greeted the new mug, not the person)".

    The `said` clause is where D9 bit hardest: with unspoken proposals counted
    as honours, a beat could reach five honoured days with no said line at all.
    """
    row = rituals.new_ritual(id="r", title="r", status="confirmed", relationship="ryan")
    row["honor_days"] = ["2026-08-01", "2026-08-03", "2026-08-05", "2026-08-07",
                         "2026-08-09"]
    state = {"rituals": [row], "log": [
        {"event": "honored", "id": "r", "said": "good morning"},
        {"event": "silent", "id": "r"},
    ]}
    assert [c["id"] for c in rituals.relational_candidates(state, today="2026-08-10")] == ["r"]

    state["log"] = [{"event": "silent", "id": "r"}]
    assert rituals.relational_candidates(state, today="2026-08-10") == []

    state["log"] = [{"event": "honored", "id": "r", "said": "hi"}]
    row["honor_days"] = ["2026-08-01", "2026-08-02", "2026-08-03", "2026-08-04",
                         "2026-08-05"]
    assert rituals.relational_candidates(state, today="2026-08-10") == []   # span 4 days
    row["honor_days"] = ["2026-08-01", "2026-08-03", "2026-08-05", "2026-08-07",
                         "2026-08-09"]
    row["relationship"] = None
    assert rituals.relational_candidates(state, today="2026-08-10") == []


def test_the_review_confirms_a_relational_mint(store):
    """[s5] "confirmed → `relational_confirmed_at`"."""
    state = rituals.empty_state(date=DAY.isoformat())
    row = rituals.find(state, "morning-greeting")
    row["relationship"] = "ryan"
    row["honor_days"] = ["2026-08-01", "2026-08-03", "2026-08-05", "2026-08-07",
                         "2026-08-09"]
    row["occasions"] = [DAY.isoformat()]
    state["log"] = [{"event": "honored", "id": "morning-greeting", "said": "good morning"}]
    rituals.save(store, state)
    outcome = rituals.nightly(store, ctx(Gateway({"confirm": [0]})), DAY)
    assert outcome["minted"] == ["morning-greeting"]
    assert rituals.find(rituals.load(store), "morning-greeting")["relational_confirmed_at"] \
        == DAY.isoformat()


def test_the_review_grounds_on_the_target_date_and_stamps_becoming(store):
    """[D3] "`rituals.py review` ... also use[s] now" is the bug; the review
    takes the scheduler's target date and every window is measured from it."""
    state = rituals.empty_state(date="2026-07-01")
    row = rituals.find(state, "morning-greeting")
    row["occasions"] = ["2026-07-01"]
    row["confirmed_at"] = "2026-07-01"
    rituals.save(store, state)
    outcome = rituals.nightly(store, ctx(Gateway()), DAY)
    assert outcome["date"] == DAY.isoformat()
    assert [c["to"] for c in outcome["changes"]] == ["faded"]   # 67 days quiet
    from mind import becoming

    assert "rituals" in becoming.load_row(store)["integrated"]


def test_the_review_records_a_gap_when_the_model_is_absent(store):
    """[D1] "run with what exists and record the gap"."""
    for day in (1, 2, 3, 4):
        arrival(store, "sam", at(9, 0, day=date(2026, 9, day)))
    outcome = rituals.nightly(store, ctx(None), DAY)
    assert outcome["ok"] is True and outcome["authored"] == []
    from mind import becoming

    assert becoming.load_row(store)["gaps"]["rituals.author"].startswith("no gateway")


def test_the_digest_people_are_printed_not_acted_on(store):
    """[s4.3] rituals' entry in the "Consumed by" column is "(printed only)"."""
    outcome = rituals.nightly(store, ctx(Gateway(), {"people": [{"name": "kim", "note": "hi"}],
                                                     "day_summary": "a day"}), DAY)
    assert outcome["people_in_digest"] == ["kim"]
    assert rituals.find(rituals.load(store), "arrival-kim") is None
