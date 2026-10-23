"""262: the console lists the curiosities themselves, not only their counts.

Ryan, 2026-10-23, in the session that built this: *"the console may list my
curiosities and the other items. This is a personal hobby project for myself
and only I have access to the console"*; earlier the same day, *"why can't I
see the curiosities in the UI?"* and *"in fact all of these sub tabs don't
show the actual lists"*.

**EVERY ROW HERE IS SEEDED BY CALLING THE WRITER**, never by hand-building a
payload: `residents.arm_curiosity` is what puts a `curiosity.<slug>` row in
the store, and a fixture that spelled the payload itself would be asserting
this file's idea of the schema rather than the writer's. That is how 262
found that the sentence lives under `question` and not `text`.

The seeded text is synthetic and is not anything he said.
"""

from __future__ import annotations

import logging

import pytest
from brain.console import domain_views
from brain.store import Store

from tests.contract.test_console_api import auth

#: Synthetic, and deliberately sentence-shaped so a length-only route would be
#: visibly wrong against it.
Q1 = "why does the kettle click twice before it boils"
Q2 = "what makes the hallway light flicker only in the evening"


@pytest.fixture
def seeded(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


def arm(store, *, arm_id, question, faculty="loom", now):
    """The WRITER, called as production calls it (`residents.arm_curiosity`)."""
    from mind.residents import arm_curiosity

    return arm_curiosity(store, now=now, faculty=faculty, arm_id=arm_id,
                         question=question, watch_terms=["kettle"],
                         refractory_s=600.0)


def test_THE_ROUTE_RETURNS_THE_QUESTION_THE_WRITER_STORED(seeded):
    """**THE FIELD IS `question` AND NOT `text`, AND ONLY CALLING THE WRITER
    SHOWS THAT.** `residents.arm_curiosity` writes the sentence under
    `question` (`residents.py:474`); `preoccupation`, `belief` and `opinions`
    use `text`. `_text_shape` read only `text` before 262 -- which cost
    nothing while the answer was discarded for its length, and would have
    shown him an empty column for every armed curiosity on the day the text
    started being returned.
    """
    arm(seeded, arm_id="loom-kettle", question=Q1, now=1_790_000_000.0)

    body = domain_views.curiosity_items(seeded, now=1_790_000_100.0)

    assert body["n"] == 1
    item = body["items"][0]
    assert item["text"] == Q1, "the writer's sentence did not reach the route"
    assert item["chars"] == len(Q1), "the length is kept beside the text"
    assert item["slug"] == "loom-kettle"
    assert item["key"] == "curiosity.loom-kettle"
    assert item["bucket"] == "loom"
    #: THE ROW'S OWN AGE, from the store's column and not from the payload.
    assert item["row_age_s"] is not None


def test_AN_EMPTY_STORE_IS_AN_EMPTY_PAGE_AND_NOT_AN_ERROR(seeded):
    """Rendered against the empty store, which is CLAUDE.md's rule for the
    renderer and is just as much the route's: a faculty he has never used
    answers with a list of nothing, and `more` is False so the page draws no
    control he cannot use."""
    body = domain_views.curiosity_items(seeded)

    assert body["items"] == []
    assert body["n"] == 0
    assert body["returned"] == 0
    assert body["more"] is False
    assert body["absent"] == {}, "an empty store is not a failed read"


def test_NEWEST_FIRST_AND_AN_UNDATED_ROW_SORTS_LAST(seeded):
    """The order is the state row's `updated_at`, which the store stamps on
    every write -- so no writer can backdate one into the top of his list.

    **AN UNDATED ROW SORTS LAST AND THAT IS THE POINT.** An unknown age is
    not a fresh one; sorting it first would put a row nobody can date at the
    head of the list for ever, which is this layer's "absent is not zero" in
    its ordering form.
    """
    arm(seeded, arm_id="loom-old", question=Q1, now=1_790_000_000.0)
    arm(seeded, arm_id="loom-new", question=Q2, now=1_790_000_000.0)
    #: The store stamps `updated_at` itself, so the second write is the newer
    #: row whatever `now` the writer was handed.
    body = domain_views.curiosity_items(seeded)

    assert [it["slug"] for it in body["items"]][0] == "loom-new"

    #: A row with no stamp at all, written straight to the store because no
    #: writer produces one -- which is why it is built here and said so.
    seeded.set("state", "curiosity.undated", {"json": {"question": "no stamp"}},
               writer="test-262")
    ordered = [it["slug"] for it in domain_views.curiosity_items(seeded)["items"]]
    assert ordered[-1] == "undated", ordered


def test_THE_PAGE_IS_BOUNDED_AND_more_SAYS_WHETHER_ANOTHER_EXISTS(seeded):
    """`more` is computed from the population and not from
    `len(items) == limit`, which is wrong on the exact boundary -- a list of
    exactly `limit` items would offer a "more" control over nothing."""
    for i in range(5):
        arm(seeded, arm_id=f"loom-{i}", question=f"{Q1} {i}",
            now=1_790_000_000.0 + i)

    first = domain_views.curiosity_items(seeded, limit=2)
    assert first["returned"] == 2 and first["n"] == 5 and first["more"] is True

    last = domain_views.curiosity_items(seeded, limit=2, offset=4)
    assert last["returned"] == 1 and last["more"] is False, "the exact boundary"

    #: An offset past the end is an empty page, not an error: a "more"
    #: control walking off a list that shrank under it must not 500.
    past = domain_views.curiosity_items(seeded, limit=2, offset=99)
    assert past["items"] == [] and past["more"] is False


def test_UNKNOWN_KEYS_ARE_DUMPED_BY_NAME_AND_TYPE_NOT_WHITELISTED(seeded):
    """A key whitelist drops the field that answers the question (CLAUDE.md,
    task 112 C.1): a reader cannot tell "this item has no trigger" from
    "`trigger` is not on the list". The writer's own fields therefore arrive
    by name and type without this route being edited to know them."""
    arm(seeded, arm_id="loom-kettle", question=Q1, now=1_790_000_000.0)

    fields = domain_views.curiosity_items(seeded)["items"][0]["fields"]

    #: `arm_curiosity`'s own schema, none of it named in `domain_views`.
    assert fields["trigger"] == "dict"
    assert fields["salience"] == "float"
    assert fields["origin"] == "str"
    assert fields["times"] == "int"
    #: AND THE TYPE, NOT THE VALUE: the question this answers is "what else
    #: is on this item", which a type answers without a second uncontrolled
    #: surface growing here by accident.
    assert all(isinstance(v, str) for v in fields.values())


# ------------------------------------------------------------------ the route


def test_THE_TOKEN_IS_CHECKED_BEFORE_THE_STORE_IS_TOUCHED(client, monkeypatch):
    """401 before any read. Asserted by making the view EXPLODE if it is
    reached: a test that only checked the status would pass against a route
    that read the store and then refused, which is the thing being ruled out.
    """
    def never(*a, **kw):
        raise AssertionError("the store was read before the token was checked")

    monkeypatch.setattr(domain_views, "curiosity_items", never)

    r = client.get("/api/mind/curiosities/items")

    assert r.status_code == 401


@pytest.mark.parametrize("query", ["limit=0", "limit=501", "limit=abc",
                                   "offset=-1", "offset=abc"])
def test_A_BAD_LIMIT_OR_OFFSET_IS_REFUSED_AND_NOT_CLAMPED(client, query):
    """Out of range is a refusal, never a silent clamp: a caller asking for
    501 should be told, not quietly given 500.

    **422 AND NOT THE BRIEF'S 400.** `_int_param` is the one spelling this
    API already refuses bounded integers with, and its docstring argues the
    case; a second status for a sibling route would be a second convention
    for a reader to learn. Recorded in results 262 rather than silently
    diverging.
    """
    r = client.get(f"/api/mind/curiosities/items?{query}", headers=auth())

    assert r.status_code == 422, r.text


def test_THE_ROUTE_WRITES_NOTHING_AND_LOGS_NO_ITEM(client, seeded, caplog):
    """262 step 5. The route is a READ: it writes no row, and nothing it logs
    carries an item's text. Not a privacy test any more (decision 107) --
    ordinary logging discipline, because a route that logged every item would
    put the whole store in `brain.log` on every page he opens.
    """
    arm(seeded, arm_id="loom-kettle", question=Q1, now=1_790_000_000.0)
    before = len(seeded.query("ledger", limit=1000))

    with caplog.at_level(logging.DEBUG):
        domain_views.curiosity_items(seeded)

    assert len(seeded.query("ledger", limit=1000)) == before, "the read wrote a row"
    assert Q1 not in caplog.text
