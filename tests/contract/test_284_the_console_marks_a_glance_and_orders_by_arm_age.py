"""Brief 284 step 3: the console marks each curiosity's kind and orders by arm age.

Ryan, 2026-10-25: *"I'm still seeing a bunch of object curiosities in the
console"*. Two things on that card made them hard to tell apart from the
questions he actually asked:

  * **No kind marker.** `curiosity.view.object.<label>` and
    `curiosity.<slug-of-his-question>` are one list under one prefix, and the
    card's own census counted both as `plain` -- so the page had no word for
    the thing he was complaining about.
  * **The age was not the arm's.** The list sorted on the state row's
    `updated_at`, and `mind.curiosity.decay_curiosities` rewrites EVERY open
    row every 300 s (`curiosity.py`'s decay writes `last_decay_ts` and calls
    `_write_row` on each live row). So the top of his list was whichever row
    the decay pass happened to touch last, and "3d ago" was the age of a
    write he never made.

**EVERY ROW HERE IS SEEDED BY CALLING ITS WRITER** -- the view arm through
`Moment._note_view`, which is what builds the `view.object.<label>` arm id;
the reflective arm through `residents.arm_curiosity`; the free-text one
through `mind.curiosity.note`; and the decay through
`mind.curiosity.decay_curiosities`. A fixture that spelled these payloads
would be asserting this file's idea of them.

The seeded text is synthetic and is not anything he said.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.console import domain_views
from brain.store import Store

from tests.contract.test_console_api import auth

from . import test_console_api as _console_api

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

#: Synthetic. Sentence-shaped so a length-only route would be visibly wrong.
Q_FREE = "why does the kettle click twice before it boils"
Q_ARM = "what makes the hallway light flicker only in the evening"

#: Wall seconds. Every window below is derived from these three and from the
#: read's own `now`; no calendar date is written into this file.
T_ARM = 1_790_000_000.0
HOUR_S = 3600.0
READ_AFTER_S = 3.0 * 86400.0


@pytest.fixture
def store(tmp_path):
    #: NOT `hexapod.db`: that name belongs to the live store, and no file on
    #: the speech box may carry it.
    with Store.open(tmp_path / "console-284.db") as made:
        yield made


def _view_arm(store: Any, *, subject: str, why: str, now: float) -> None:
    """A glance, through the writer that arms one: `Moment._note_view`.

    Built with `__new__` and the four attributes that method touches. Calling
    the production writer is what pins the `view.<why>.<subject>` arm id and
    the question's wording to this test, instead of a second spelling of
    both.
    """
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store                      # noqa: SLF001
    made._wall = lambda: now                 # noqa: SLF001
    made._view_noted = None                  # noqa: SLF001
    made.curiosities_noted = 0
    made._note_view(why=why, subject=subject)   # noqa: SLF001


def _reflective_arm(store: Any, *, arm_id: str, now: float) -> None:
    from mind.residents import arm_curiosity

    arm_curiosity(store, now=now, faculty="mind.loom", kind="loom", arm_id=arm_id,
                  question=Q_ARM, watch_terms=["hallway"], refractory_s=600.0)


def _free_text(store: Any, *, now: float) -> None:
    """`mind.curiosity.add` is the live path's writer for a question he or
    the inner voice raised -- `curiosity.py:253`, the `curiosity.<slug>` row
    this card's `plain` bucket counts."""
    from mind.curiosity import add

    out = add(store, Q_FREE, now=now)
    assert out["action"] == "added", out


@pytest.fixture
def three_kinds(store):
    """One of each kind, armed an hour apart, then DECAYED.

    The arming order is deliberately the reverse of the key order, which is
    what the pre-284 reader fell back on once the decay pass had given every
    row the same `updated_at`:

        key order   loom-apple < view.object.mouse < why-does-the-kettle...
        arm order   view.object.mouse (newest) > why... > loom-apple (oldest)

    The decay is the instrument, not scenery: it is the thing that rewrites
    every open row and makes the column useless as an arm age.
    """
    from mind.curiosity import decay_curiosities

    _reflective_arm(store, arm_id="loom-apple", now=T_ARM)
    _free_text(store, now=T_ARM + HOUR_S)
    _view_arm(store, subject="mouse", why="object", now=T_ARM + 2 * HOUR_S)
    decay_curiosities(store, now=T_ARM + 3 * HOUR_S)
    return store


def _items(store, *, now: float) -> list[dict[str, Any]]:
    return domain_views.curiosity_items(store, now=now)["items"]


def test_the_writer_puts_a_glance_where_this_card_reads_it(three_kinds) -> None:
    """The fixture's own control: three rows, and the view arm is the key
    `Moment._note_view` builds rather than one this file invented."""
    keys = sorted(r["key"] for r in
                  three_kinds.query("state", where={"key": {"like": "curiosity.%"}},
                                    order="key", limit=50))
    assert "curiosity.view.object.mouse" in keys
    assert "curiosity.loom-apple" in keys
    assert len(keys) == 3, keys


def test_EACH_ITEM_CARRIES_ITS_KIND(three_kinds) -> None:
    """Step 3's marker. Six kinds live under one prefix and the page had a
    word for none of them.

    **295 RENAMED THE PLAIN KIND FROM `free-text` TO `question`.** The word
    was this file's own label while the kind was computed from the key's
    prefix; brief 295 made `kind` a field the WRITER sets, and the writer of
    a plain row (`mind.curiosity.add`) sets `question`. The console shows the
    field, so the console shows that word -- a display label the row itself
    does not carry is the "second speller" this card was built to end. The
    two arm kinds are unchanged because they were already the writer's.
    """
    kinds = {it["slug"]: it["kind"] for it in
             _items(three_kinds, now=T_ARM + READ_AFTER_S)}

    assert kinds["view.object.mouse"] == "view.object"
    assert kinds["loom-apple"] == "loom"
    assert kinds[next(s for s in kinds if s.startswith("why"))] == "question"


def test_AN_ACTIVITY_GLANCE_IS_ITS_OWN_KIND_AND_NOT_THE_OBJECT_ONE(store) -> None:
    """The two glance families answer different questions about the room and
    277 scoped its repair to one of them, so the console must not merge
    them."""
    _view_arm(store, subject="cooking", why="activity", now=T_ARM)

    item = _items(store, now=T_ARM + 1.0)[0]
    assert item["slug"] == "view.activity.cooking"
    assert item["kind"] == "view.activity"


def test_THE_LIST_ORDERS_ON_THE_ARM_AND_NOT_ON_THE_DECAYED_ROW(three_kinds) -> None:
    """**THE ARM THAT IS RED ON THE PRE-FIX CODE.**

    All three rows were rewritten by one decay pass, so their `updated_at`
    stamps are within a millisecond of each other and the pre-284 sort --
    stable, on a tie -- returned them in KEY order, oldest arm first. The
    fixture's key order is the reverse of its arm order precisely so that a
    tie cannot pass for a correct answer.
    """
    items = _items(three_kinds, now=T_ARM + READ_AFTER_S)

    assert [it["slug"] for it in items] == [
        "view.object.mouse",
        next(it["slug"] for it in items if it["slug"].startswith("why")),
        "loom-apple",
    ]
    #: and the ages are the ARM's, an hour apart, not three rows written in
    #: one pass three hours after the last of them
    assert items[0]["arm_age_s"] == pytest.approx(READ_AFTER_S - 2 * HOUR_S, abs=1.0)
    assert items[1]["arm_age_s"] == pytest.approx(READ_AFTER_S - HOUR_S, abs=1.0)
    assert items[2]["arm_age_s"] == pytest.approx(READ_AFTER_S, abs=1.0)


def test_EVERY_ITEM_SAYS_WHICH_STAMP_DATED_IT(three_kinds) -> None:
    """An age whose source is invisible is what this card was already wrong
    about. All three writers stamp `last_touched_ts`, and the decay pass
    reads it without writing it -- which is the property that makes it the
    arm's own stamp."""
    items = _items(three_kinds, now=T_ARM + READ_AFTER_S)

    assert {it["arm_stamp_from"] for it in items} == {"last_touched_ts"}


def test_THE_ROW_AGE_IS_KEPT_BESIDE_IT_AND_IS_A_DIFFERENT_NUMBER(three_kinds) -> None:
    """`row_age_s` is not removed: "when was this row last written" is a real
    question and the console's own writes are read through it. It is simply
    not the one the list is about."""
    items = _items(three_kinds, now=T_ARM + READ_AFTER_S)

    assert all(it["row_age_s"] is not None for it in items)
    assert {it["arm_age_s"] for it in items} != {it["row_age_s"] for it in items}


def test_A_ROW_THAT_NO_PAYLOAD_FIELD_CAN_DATE_FALLS_BACK_AND_SAYS_SO() -> None:
    """The fallback is the pre-284 behaviour, kept and labelled.

    A row written before any of these fields existed still sorts, by the
    column, and the item names the column rather than letting it pass for an
    arm stamp.
    """
    rows = [{"key": "curiosity.ancient", "updated_at": "2020-01-01T00:00:00Z",
             "json": {"question": "q"}}]

    class _RowsOnly:
        def query(self, *_a, **_k):
            return list(rows)

    item = domain_views.curiosity_items(_RowsOnly())["items"][0]
    assert item["arm_stamp_from"] == domain_views.ARM_STAMP_FALLBACK
    assert item["arm_age_s"] is not None


def test_THE_CENSUS_COUNTS_THE_GLANCES_AS_THEIR_OWN_BUCKETS(three_kinds) -> None:
    """The count card beside the list learns the same two families, off the
    same table -- a list that calls a row a glance while the census counts it
    as free text is the second-speller fault pointed at one card."""
    body = domain_views.mind_curiosities(three_kinds, now=T_ARM + READ_AFTER_S)
    by_name = {b["bucket"]: b for b in body["buckets"]}

    assert by_name["view.object"]["n"] == 1
    assert by_name["view.activity"]["n"] == 0
    assert by_name["plain"]["n"] == 1, "the free-text row left the view bucket"
    assert by_name["view.object"]["faculty"] == "brain.social.moment"
    assert "_note_view" in by_name["view.object"]["writes"]


def test_THE_ROUTE_CARRIES_THE_KIND_AND_THE_ARM_AGE_THROUGH_THE_CLIENT(
        client) -> None:
    """A field picker is checked against the ROUTE's answer through the
    client, never against the view function alone: the page reads what the
    route serialises.

    Seeded into the APP's OWN STORE through the same writer, rather than by
    swapping a store onto the console object -- a double of the dependency
    would be a second spelling of the thing being checked.
    """
    _view_arm(client.app.state.console.store, subject="mouse", why="object",
              now=T_ARM)

    r = client.get("/api/mind/curiosities/items?limit=50", headers=auth())

    assert r.status_code == 200, r.text
    body = r.json()
    glance = next(it for it in body["items"]
                  if it["slug"] == "view.object.mouse")
    assert glance["kind"] == "view.object"
    assert glance["arm_age_s"] is not None
    assert glance["arm_stamp_from"] == "last_touched_ts"
    assert "arm's own stamp" in body["order"].lower() or "arm" in body["order"]
