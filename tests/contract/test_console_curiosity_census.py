"""Task 112 C.6: the `curiosity.` prefix census.

**Every fixture here is built by CALLING THE WRITER.** `mind.curiosity.add`
writes a plain `curiosity.<slug>`; `mind.residents.arm_curiosity` writes an
arm, reached in production through `mind.loom.apply` and
`mind.preoccupation`; `mind.reverie.nightly` writes `mind.reverie`. A dict
hand-shaped like a curiosity row would let the reader's invented spelling and
the fixture agree, which is how eleven console reads passed over shapes no
writer has ever written (task 112, gx10-1's card plan).

The one deliberate exception is the `curiosity.belief-` row, written with a bare
`store.set`: no writer exists for that prefix, which is the whole point of the
bucket, so there is nothing to call.
"""

from __future__ import annotations

import datetime as _dt
import time

from brain.console import domain_views

from tests.contract.test_console_api import auth

from . import test_console_api as _console_api

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

#: The question a curiosity is made of is HIS, and the key is slugified from
#: it, so the census must not carry either. Distinctive enough that a fragment
#: in a response is unmistakable.
SECRET = "why does the hallway lamp flicker when the kettle runs"


def _bucket(body: dict, name: str) -> dict:
    for row in body["buckets"]:
        if row["bucket"] == name:
            return row
    raise AssertionError(f"no {name} bucket in {[b['bucket'] for b in body['buckets']]}")


def _age_row(store, key: str, when: float) -> None:
    """Move one row's stamp columns back. The store stamps its own clock on
    every write, so this is the only way an old row exists in a test, and the
    row's payload is still the writer's."""
    stamp = _dt.datetime.fromtimestamp(when, _dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    store._conn.execute(  # noqa: SLF001
        "UPDATE state SET ts = ?, updated_at = ? WHERE key = ?", (stamp, stamp, key))
    store._conn.commit()  # noqa: SLF001


def _writer_built(store, now: float) -> None:
    """Six rows, every one through the writer that writes it in production."""
    from mind import curiosity as curiosity_engine
    from mind import residents, reverie

    #: A plain live curiosity, through `add`'s own slugging.
    curiosity_engine.add(store, SECRET, now=now)
    #: THE DISCRIMINATING ROW: a plain slug whose body BEGINS with an arm
    #: faculty's name and is not an arm, because the prefix is `loom-` with the
    #: hyphen. A matcher written `startswith("loom")` files this under the loom
    #: bucket and agrees with a correct one on every tidy row.
    curiosity_engine.add(store, "looming deadlines in the calendar", now=now)
    #: One arm per faculty that has an arm site.
    for faculty, arm_id in (("loom", "loom-1a"), ("reverie", "reverie-2b"),
                            ("preoccupation", "preoccupation-3c")):
        residents.arm_curiosity(
            store, now=now, faculty=faculty, kind=faculty, arm_id=arm_id,
            question=f"{SECRET} ({faculty})", watch_terms=["lamp"],
            refractory_s=60.0,
        )
    #: An arm two days old, so `last_day` is smaller than `n` and a broken day
    #: filter cannot pass by agreeing with the total.
    #:
    #: THE WRITER CANNOT BACKDATE A ROW: `store.set` stamps `ts` and
    #: `updated_at` from the store's own clock, so `arm_curiosity(now=...)`
    #: moves only the payload's own fields. That is exactly why the census
    #: reads the COLUMN -- a row's age cannot be forged from its payload -- and
    #: it is also why the column has to be aged here by hand. Calling the
    #: writer first and then moving only the stamp keeps the row's shape the
    #: writer's.
    residents.arm_curiosity(
        store, now=now, faculty="loom", kind="loom", arm_id="loom-old",
        question=f"{SECRET} (old)", watch_terms=["lamp"], refractory_s=60.0,
    )
    _age_row(store, "curiosity.loom-old", now - 2 * 86400.0)
    #: The row the faculty writes about ITSELF, through its own nightly.
    reverie.nightly(store, None, _dt.date(2026, 9, 26))


def test_the_census_counts_by_prefix_and_returns_no_key(store):
    now = time.time()
    _writer_built(store, now)
    body = domain_views.mind_curiosities(store, now=now)

    blob = repr(body)
    assert SECRET not in blob, "the question reached the response"
    assert "hallway" not in blob and "flicker" not in blob, "nor a fragment"
    assert "looming" not in blob, "nor a slug"
    #: The one thing a census must never be is a listing.
    assert "curiosity.loom-1a" not in blob

    assert body["total"]["n"] == 6
    assert _bucket(body, "plain")["n"] == 2
    assert _bucket(body, "loom")["n"] == 2
    assert _bucket(body, "reverie")["n"] == 1
    assert _bucket(body, "preoccupation")["n"] == 1


def test_a_plain_slug_beginning_with_a_faculty_name_is_not_an_arm(store):
    """`curiosity.looming-deadlines...` is a plain curiosity: the arm prefix is
    `loom-`, with the hyphen (`residents.ARM_PREFIXES`). A bucketer that
    dropped the hyphen would agree with this one on all five tidy rows.

    **THIS ARGUMENT HOLDS FOR ONE WORD ONLY, AND 295 IS THE REPAIR.** Results
    289's 6.1 part: `slug` joins his words on hyphens, so a TWO-word question
    whose first word is a faculty name supplies the hyphen itself and
    `loom weaving` keys `curiosity.loom-weaving`. Brief 295 moved the test to
    a `kind` FIELD the writer sets, so this bucketer reads that field first
    and only falls back to the prefix for a row written before it existed --
    which is the population these rows are, since they are written through
    `arm_curiosity` and `curiosity.add` and therefore carry the field. The
    collision cases are pinned in
    `tests/rules/test_295_a_glance_has_its_own_budget.py`.
    """
    now = time.time()
    _writer_built(store, now)
    body = domain_views.mind_curiosities(store, now=now)
    assert _bucket(body, "loom")["n"] == 2, "the two real arms, not three"
    assert _bucket(body, "plain")["n"] == 2


def test_the_ages_and_the_last_day_count(store):
    now = time.time()
    _writer_built(store, now)
    body = domain_views.mind_curiosities(store, now=now)

    total = body["total"]
    assert total["newest_age_s"] is not None and total["newest_age_s"] < 60
    assert total["oldest_age_s"] > 86400, "the two-day-old arm is the oldest"
    #: Five of the six were written now; the sixth is two days old.
    assert total["last_day"] == 5
    assert total["n"] == 6, "the old row is counted, just not in the day"

    loom = _bucket(body, "loom")
    assert loom["n"] == 2 and loom["last_day"] == 1
    assert loom["oldest_age_s"] > 86400 > loom["newest_age_s"]
    assert "updated_at" in body["age_from"]


def test_a_prefix_with_no_writer_answers_null_and_the_reason(store):
    """**A badge reading 0 because nobody writes the number is worse than one
    reading nothing, because 0 is a reading.**

    `residents.ARM_PREFIXES` holds neither `belief-` nor `replay-` and its own
    comment says "`replay` and `belief` never arm a curiosity"; `belief.py` and
    `replay.py` call `arm_curiosity` zero times. Source establishes the absence
    -- a census could not, because a prefix nobody has armed YET counts 0 the
    same way.

    **289: THE CLAIM IS MEMBERSHIP, NOT A COUNT.** This docstring and the two
    `reason` strings it reads said "holds three" until `view.` joined the
    tuple, at which point a true sentence about these two buckets had become
    a false one about a third. The membership form cannot go stale that way,
    and `test_289_...`'s bridge arm asserts it against the imported tuple
    rather than against this prose.

    **295: AND THE SAME CLAIM ABOUT THE FIELD.** Arm-ness is now a `kind`
    the writer sets; no writer sets `belief` or `replay`, so the two reasons
    name `residents.CURIOSITY_KINDS` as well as the dated prefix fallback.
    `test_295_...` asserts both halves against the imported vocabulary.
    """
    now = time.time()
    _writer_built(store, now)
    body = domain_views.mind_curiosities(store, now=now)

    for name in ("belief", "replay"):
        got = _bucket(body, name)
        assert got["n"] is None, f"{name} must not report a count"
        assert got["last_day"] is None and got["oldest_age_s"] is None
        assert got["faculty"] is None
        assert "nothing writes this prefix" in got["reason"]
        assert "arm_curiosity" in got["reason"], "the reason names what it read"

    #: And the buckets that DO have a writer name their arm site, so a reader
    #: can check the claim the way it was made.
    for name in ("plain", "loom", "reverie", "preoccupation"):
        got = _bucket(body, name)
        assert got["faculty"], name
        assert ".py:" in got["writes"], (name, got["writes"])
        assert "reason" not in got, f"{name} has a writer and needs no reason"


def test_a_row_under_a_writerless_prefix_is_surfaced_not_swallowed(store):
    """If one ever appears, the reason above has become wrong and the response
    says so. Written with a bare `store.set` on purpose: there is no writer to
    call, which is precisely the claim being guarded."""
    now = time.time()
    _writer_built(store, now)
    store.set("state", "curiosity.belief-somehow", {"json": {"question": SECRET}},
              writer="not-a-faculty")

    body = domain_views.mind_curiosities(store, now=now)
    got = _bucket(body, "belief")
    assert got["n"] is None, "still not a count: source says nobody writes it"
    assert got["unexpected_rows"] == 1
    assert "the reason is now wrong" in body["absent"]["belief.reason"]
    assert SECRET not in repr(body)


def test_the_two_render_rows_are_read_and_reverie_has_a_writer(store):
    """`mind.reverie` EXISTS. The comment that stood in `MIND_DOMAINS` saying it
    had no state row was a no-writer claim made from a census: `reverie.py:87`
    hands `REVERIE` to `loom.nightly_for`, whose `write_state` at `loom.py:287`
    writes `mind.reverie` with `spec.writer`. Built by calling that nightly."""
    now = time.time()
    _writer_built(store, now)
    body = domain_views.mind_curiosities(store, now=now)

    rows = {r["key"]: r for r in body["render_rows"]}
    assert set(rows) == {"mind.curiosity", "mind.reverie"}

    rev = rows["mind.reverie"]
    assert rev["present"] is True, "the nightly wrote it"
    assert rev["writer"] == "mind.reverie"
    assert rev["fields"] == ["last_nightly"], "a count against the cap, not items"
    assert "items" not in rev["fields"]
    assert rev["age_s"] is not None

    cur = rows["mind.curiosity"]
    assert cur["present"] is True, "`add` publishes the render"
    assert "top_question" in cur["fields"], "the field NAME is the writer's"
    #: ...and its VALUE is his. Nothing below the top level is carried, because
    #: `resolved_refractory` is a dict keyed BY SLUG.
    assert SECRET not in repr(cur)


def test_the_census_over_an_empty_store(store):
    """**An instrument that checks for emptiness is shown an empty input.**

    Zero is the honest answer for a prefix that has a writer and no rows yet,
    and `null` stays `null` for one that has no writer -- the two absences are
    different and the empty store is where a view that conflates them shows it.
    """
    now = time.time()
    body = domain_views.mind_curiosities(store, now=now)

    assert body["total"]["n"] == 0
    assert body["total"]["newest_age_s"] is None
    assert body["total"]["oldest_age_s"] is None
    assert body["total"]["last_day"] == 0

    for name in ("plain", "loom", "reverie", "preoccupation"):
        got = _bucket(body, name)
        assert got["n"] == 0, f"{name} has a writer and no rows: that is a 0"
        assert got["newest_age_s"] is None and got["oldest_age_s"] is None
    for name in ("belief", "replay"):
        assert _bucket(body, name)["n"] is None, f"{name} is still not a 0"

    for key in ("mind.curiosity", "mind.reverie"):
        assert body["absent"][key].endswith("has no row yet")
    assert body["scan"]["scanned"] == 0 and body["scan"]["capped"] is False


def test_a_row_with_an_unreadable_stamp_is_counted_and_not_aged(store):
    """The count and the age population are not the same set, and the response
    says how they differ rather than letting the ages shrink in silence."""
    now = time.time()
    store.set("state", "curiosity.no-stamp", {"json": {"question": SECRET}},
              writer="test")
    #: Overwrite the stamps the store wrote, the one thing a writer cannot do.
    store._conn.execute(  # noqa: SLF001
        "UPDATE state SET ts = 'not a date', updated_at = 'not a date' "
        "WHERE key = ?", ("curiosity.no-stamp",))
    store._conn.commit()  # noqa: SLF001

    body = domain_views.mind_curiosities(store, now=now)
    assert body["total"]["n"] == 1
    assert body["total"]["no_stamp"] == 1
    assert body["total"]["newest_age_s"] is None, "no age from an unreadable stamp"
    assert body["total"]["last_day"] == 0


def test_the_writer_column_is_not_the_faculty(store):
    """Every `curiosity.` row goes through `mind.residents`' writers (BRIEF
    547: `common.cas_row`, a `set_if`) with `writer="mind.residents"` so the key keeps the memory
    tool's grammar (`residents.py:449-455`). So the writer COLUMN reads
    `mind.residents` for a loom arm, a reverie arm and a live curiosity alike,
    and a page that labelled the faculty from it would be wrong on all three."""
    now = time.time()
    _writer_built(store, now)
    body = domain_views.mind_curiosities(store, now=now)
    assert body["total"]["row_writers"] == ["mind.residents"]
    for name in ("plain", "loom", "reverie", "preoccupation"):
        assert _bucket(body, name)["row_writers"] == ["mind.residents"], name
        assert _bucket(body, name)["faculty"] != "mind.residents", name


def test_the_route_is_guarded_and_answers_the_census(client, store):
    now = time.time()
    _writer_built(store, now)
    assert client.get("/api/mind/curiosities").status_code == 401
    body = client.get("/api/mind/curiosities", headers=auth()).json()
    assert body["total"]["n"] == 6
    assert _bucket(body, "belief")["n"] is None
    assert SECRET not in repr(body)
    assert "privacy" in body and "never returned" in body["privacy"]


def test_a_capped_scan_says_so_instead_of_passing_off_a_count(store, monkeypatch):
    """**A cap read as a count is the fault this says out loud.** A 5,000-row cap
    reported as a population is one of the eleven wrong console readings task
    112 found, so when the scan hits its cap the response says every count below
    it is the scan's. Driven by lowering the cap rather than by writing 5,001
    rows: the cap is the thing under test, not the number."""
    now = time.time()
    monkeypatch.setattr(domain_views, "CURIOSITY_SCAN", 3)
    _writer_built(store, now)

    body = domain_views.mind_curiosities(store, now=now)
    assert body["scan"] == {"cap": 3, "scanned": 3, "capped": True}
    assert body["total"]["n"] == 3, "the scan's count, and the response says so"
    assert "not the population's" in body["absent"]["scan"]


def test_an_uncapped_scan_says_it_was_not_capped(store, monkeypatch):
    """The other side of the same clause: a cap that reported `capped` always,
    or never, would pass the test above on its own."""
    now = time.time()
    monkeypatch.setattr(domain_views, "CURIOSITY_SCAN", 6)
    _writer_built(store, now)
    body = domain_views.mind_curiosities(store, now=now)
    assert body["scan"] == {"cap": 6, "scanned": 6, "capped": False}, "6 rows, cap 6"
    assert "scan" not in body["absent"]
