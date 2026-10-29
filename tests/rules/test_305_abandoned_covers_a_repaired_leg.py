"""305: `abandoned` is widened in words to cover a leg a named repair retired.

**WHAT THIS PINS IS A DEFINITION, so it is pinned twice.** 249's repair wrote
`abandoned` onto two legs that predate 232's retry mechanism and were never
offered once (`nightly:becoming@2026-09-28`, `nightly:people@2026-09-12`,
written 2026-10-29T20:30:28.583Z), so each carries `abandoned_after: 0` and a
per-leg `abandoned_reason` naming the repair. `abandon_exhausted`'s docstring
defined the state as a leg that USED ITS LAST OFFER, which was false for two
of its own rows (results 249 section 9.2, the open item this closes).

So one arm reads the WORDS at both sites -- the `STATUS` comment block and
`abandon_exhausted`'s docstring -- and fails if either case is missing: the
narrower original sentence (kept deliberately, as the before-picture) or the
repair case. That arm reds on the pre-305 tree. The other arms read the ROWS:
a row in the repair's own shape, built by calling the repair's own writer, is
terminal to the retry walk, untouched by the abandon walk, and still a gap to
the dependants -- each against a control proving the walk reached that date.

No date here is a fuse: every target date comes out of the leg's own key and
every walk is handed a `today` derived from it, so nothing reads a clock and
no window moves with the calendar.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import inspect
import json
import pathlib
import re

import pytest
from brain.store import Store

from mind import faculties as faculties_mod
from mind import nightly as n

#: `<repo>/mind/src/mind/nightly.py` -> `<repo>`. Derived, never spelled.
REPO = pathlib.Path(n.__file__).resolve().parents[3]
REPAIR = REPO / "bench" / "249" / "repair_frozen_legs.py"

#: The two legs and the status each was frozen at (results 249 section 9.1).
#: `ts` is seeded from the leg's own target date: results 249 publishes the
#: pre-repair `updated_at`, not `ts`, and a fixture may not invent a reading.
#: Only the ABSENCE of an `attempts` key is load-bearing here, and that is
#: what the results file establishes.
FROZEN = {
    "nightly:becoming@2026-09-28": "error",
    "nightly:people@2026-09-12": "timeout",
}

#: Controls, at the SAME date as the leg under test and of other faculties:
#: one the retry walk must still offer, one the abandon walk must still
#: retire. They are what makes a negative about the repaired leg a reading
#: rather than a walk that never arrived.
RETRY_CONTROL = "mood_integrate"
ABANDON_CONTROL = "curiosity"


@pytest.fixture(scope="module", autouse=True)
def _registry():
    faculties_mod.assemble()


@pytest.fixture
def store(tmp_path):
    #: NOT named `hexapod.db`: this box has no store and must never grow a
    #: file by that name, not even under `tmp_path`.
    with Store.open(tmp_path / "nightly-305.db") as handle:
        yield handle


def legs(*names):
    return [f for f in n.registry() if f.name in names]


def _repair_writer():
    """The repair's OWN writer, loaded from `bench/249/` by path.

    `bench/` is uncollected and is not a package, so the fixture row is built
    by importing the file that wrote the live rows rather than by re-spelling
    its arithmetic here -- the same reason the repair imports `mind.nightly`
    instead of re-spelling `attempts_of`.
    """
    assert REPAIR.is_file(), f"the repair's writer is missing: {REPAIR}"
    spec = importlib.util.spec_from_file_location("repair249_for_305", REPAIR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hasattr(mod, "proposed"), "bench/249/repair_frozen_legs.py has no writer"
    return mod


def put_repaired(store, key):
    """Seed the row 249's repair wrote for `key`, composed BY that repair."""
    mod = _repair_writer()
    faculty = key.split("@")[0].split(":", 1)[1]
    day = dt.date.fromisoformat(key.split("@")[1])
    before = {
        "key": key,
        "last_status": FROZEN[key],
        "ts": f"{day.isoformat()}T08:45:00.000Z",
        #: A pre-232 stamp: no `attempts` key at all.
        "after_guards": {"faculty": faculty, "target_date": day.isoformat(),
                         "cadence": "nightly"},
    }
    assert "attempts" not in before["after_guards"]
    written = mod.proposed(before, "abandoned-ruled", n)
    #: The repair hands sqlite a JSON string; `Store.set` owns the encoding
    #: and refuses an already-serialised one, so it is decoded once here.
    guards = json.loads(written["after_guards"])
    store.set("jobs", key, {
        "schedule": "01:45-05:00",
        "after_guards": guards,
        "last_status": written["last_status"],
        "wall_cap_s": 900.0,
        "running_pid": None,
    }, writer="mind.nightly.repair249")
    assert store.get("jobs", key)["after_guards"] == guards
    return faculty, day, guards


def put(store, faculty, day, status, attempts):
    store.set("jobs", n.stamp_name(faculty, day), {
        "schedule": "01:45-05:00",
        "after_guards": {"attempts": attempts, "faculty": faculty,
                         "target_date": day.isoformat()},
        "last_status": status, "wall_cap_s": 900.0, "running_pid": None,
    }, writer="mind.nightly")


# ------------------------------------------------------------ the vocabulary


def test_STATUS_IS_EXACTLY_ITS_SIX_WORDS_AND_RETIRED_IS_NOT_ONE(store):
    """The closed vocabulary, listed. 249's amendment proposed a seventh word
    (`retired`) and was WITHDRAWN at `f048d2d27`: the rows stay `abandoned`
    and `abandoned_reason` carries the difference, so a seventh word arriving
    here is a design change and reds this arm on its way in."""
    assert n.STATUS == {
        n.DONE: "success",
        n.FAILED: "error",
        n.TIMEOUT: "timeout",
        n.SKIPPED: "skipped",
        n.DEFERRED: "deferred",
        n.ABANDONED: "abandoned",
    }
    assert sorted(n.STATUS.values()) == [
        "abandoned", "deferred", "error", "skipped", "success", "timeout"]
    assert len(set(n.STATUS.values())) == 6
    assert "retired" not in set(n.STATUS.values()) | set(n.STATUS)


def _status_comment() -> str:
    """The `#:` block immediately above `STATUS = {`, by SYMBOL not by line."""
    src = pathlib.Path(n.__file__).read_text()
    head, sep, _ = src.partition("STATUS = {DONE:")
    assert sep, "the STATUS assignment moved or was re-spelled"
    block: list[str] = []
    for line in reversed(head.splitlines()):
        if not line.startswith("#:"):
            break
        block.append(line)
    assert block, "the comment block above STATUS is gone"
    return "\n".join(reversed(block))


def _needs(text: str, phrases: tuple[str, ...], where: str) -> None:
    missing = [p for p in phrases if p.lower() not in text.lower()]
    assert not missing, f"{where} no longer names: {missing}"


def test_BOTH_SITES_DEFINE_ABANDONED_AS_BOTH_CASES(store):
    """**THE DEFINITION MAY NOT NARROW AGAIN, IN EITHER DIRECTION.**

    Each site must carry the NARROWER ORIGINAL CASE (a leg that spent its
    offers) *and* the second case (a one-off repair naming its reason in
    `abandoned_reason`, with `abandoned_after` reading 0 for a leg never
    offered). Deleting the original sentence would lose the before-picture
    that made the widening legible; deleting the second would put the tree
    back where two live rows were false by their own definition.
    """
    doc = inspect.getdoc(n.abandon_exhausted) or ""
    _needs(doc, ("used its last offer", "narrower original case",
                 "exhausted by attempts", "retired by a one-off repair",
                 "abandoned_reason", "never offered", "attempts_of",
                 "terminal and not success"),
           "abandon_exhausted's docstring")
    #: The zero reading is named as a reading and not as a count.
    assert re.search(r"abandoned_after.{0,200}\b0\b", doc, re.S), doc[-400:]

    comment = _status_comment()
    _needs(comment, ("owed for RETRY_MAX_ATTEMPTS", "narrower original case",
                     "terminal and not success", "exhausted by attempts",
                     "retired by a one-off repair", "abandoned_reason",
                     "abandoned_after: 0", "never offered"),
           "the STATUS comment block")
    #: And the state it is NOT: no seventh word is hinted at as a future home
    #: for these rows.
    _needs(comment, ("there is no `retired` state",), "the STATUS comment block")


# --------------------------------------------- the rows the words now cover


@pytest.mark.parametrize("key", sorted(FROZEN))
def test_A_REPAIRED_LEG_IS_TERMINAL_TO_BOTH_WALKS_AND_STILL_A_GAP(store, key):
    """The three readers, each against a control at the same date.

    A negative from a walk that never reached the date would prove nothing,
    so a sibling faculty is seeded on that same date in a state the walk must
    act on, and the control's positive result is asserted FIRST.
    """
    faculty, day, guards = put_repaired(store, key)
    today = day + dt.timedelta(days=1)
    put(store, RETRY_CONTROL, day, "deferred", 1)
    put(store, ABANDON_CONTROL, day, "deferred", n.RETRY_MAX_ATTEMPTS)
    chosen = legs(faculty, RETRY_CONTROL, ABANDON_CONTROL)
    assert len(chosen) == 3

    #: The reading of the row itself: a written integer 0, the `attempts` key
    #: still absent, and a reason that names the repair.
    assert guards["abandoned_after"] == 0
    assert isinstance(guards["abandoned_after"], int)
    assert "attempts" not in guards
    assert n.attempts_of(store.get("jobs", key)) == 0
    assert "249 step 2's data repair" in guards["abandoned_reason"]

    #: 1. THE RETRY WALK. The control is offered; the repaired leg is not,
    #: and `attempts_of` reading 0 is exactly why its status must decide.
    owed = n.owed_dates(store, today, faculties=chosen)
    assert owed.get(day.isoformat()) == [RETRY_CONTROL], owed
    assert n.retryable(store, RETRY_CONTROL, day) is True
    assert n.retryable(store, faculty, day) is False

    #: 2. THE ABANDON WALK. It reaches this date -- it retires the control in
    #: the same call -- and leaves the repaired row byte for byte alone.
    retired = n.abandon_exhausted(store, today, writer="mind.nightly",
                                  faculties=chosen)
    assert retired == {day.isoformat(): [ABANDON_CONTROL]}, retired
    after = store.get("jobs", key)
    assert after["last_status"] == n.STATUS[n.ABANDONED]
    assert after["after_guards"] == guards
    assert after["writer"] == "mind.nightly.repair249"

    #: 3. THE DEPENDANTS' GAP VIEW. Not a success, so the gap stays visible.
    assert n.stamped(store, faculty, day) is False


def test_A_FOLD_OVER_EVERY_NIGHTLY_ROW_KNOWS_EVERY_STATE(store):
    """`unknown == 0` over the whole `nightly:%` population, the shape the
    repo already uses for `social.*`. The two repaired rows are the whole of
    `abandoned` here, as they are in production (1,014 success, 2 abandoned,
    1,016 legs at the repair's read-back)."""
    for key in FROZEN:
        put_repaired(store, key)
    day = dt.date.fromisoformat(sorted(FROZEN)[0].split("@")[1])
    put(store, RETRY_CONTROL, day, "success", 1)
    put(store, ABANDON_CONTROL, day, "deferred", 2)

    rows = store.query("jobs", where={"key": {"like": "nightly:%"}})
    known = set(n.STATUS.values())
    counts: dict[str, int] = {"unknown": 0}
    for row in rows:
        state = row["last_status"]
        counts[state if state in known else "unknown"] = 1 + counts.get(
            state if state in known else "unknown", 0)
    #: The fold ASSERTS it reduced its input: a fold over nothing has no
    #: unknowns either.
    assert len(rows) == 4
    assert sum(counts.values()) == len(rows)
    assert counts["unknown"] == 0, counts
    assert counts["abandoned"] == 2, counts
