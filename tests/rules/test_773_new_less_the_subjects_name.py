"""BRIEF 773: 742's `new` does not count the subject's own name.

049514849 found it: "what she does there" on Allison's page has one content
word, "allison", and every told line holds it, so `reach.new_of` returned its
0.5 floor and an UNANSWERED question about anyone he has spoken of was halved.
The collect's look (`agenda.look_before_asking`) now takes the words that name
the item's subject (its page's key and name, the record's topic) out of the
question's words before the share against `knows` is computed; with nothing
left, `new` is 1.0. The share against `ctx.heard` is unchanged.

Each test fails on 326c03b86.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import agenda, curiosity, reach
from tests.rules import pages_harness as H


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-773.db") as handle:
        yield handle


def _allisons_gap(store, gap: str) -> tuple[str, dict]:
    """Allison's page with two told lines and one gap armed from it; the
    collect's look run on the gap's item. The gap's key and its agenda row."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-b")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", ["Allison is his partner"]),
               ("She works at a clinic", ["Allison works at the clinic"])],
        missing=[gap], gist="Allison: his partner", summary="She is his partner.")))
    (key,) = [k for k, r in curiosity.open_rows(store) if r.get("origin") == "page"]
    now = at + 60.0
    state = agenda.load(store, now=now)
    agenda.add(state, agenda.Item(subject=key, origin="curiosity", store_key=key, work=0),
               now=now)
    assert agenda.save(store, state)
    agenda.collect(store, now=now + 1.0, writers=())
    (row,) = [r for r in store.get("state", agenda.STATE)["json"]["items"]
              if r.get("store_key") == key]
    return key, row


def test_a_gap_whose_only_word_is_her_name_is_wholly_new(store):
    """"what she does there": its one content word is "allison", which every
    told line holds. Less her name, nothing is left: `new` is 1.0. RED on
    326c03b86: 0.5, the floor."""
    _key, row = _allisons_gap(store, "what she does there")
    assert row[agenda.FORM_FIELD] == "tell_ask", row
    assert any(k["standing"] == "told" for k in row[agenda.KNOWS_FIELD]), row
    assert row[agenda.NEW_FIELD] == 1.0, row


def test_a_gap_whose_other_words_a_told_line_holds_still_falls(store):
    """"which clinic she works at": "clinic" and "works" are in "Allison works
    at the clinic" beside her name. Less her name, the overlap is whole:
    `new` is the floor. It falls on 326c03b86 too: it is the guard that only
    the subject's words are taken out and the rest still counts. RED on the
    mutation that takes every word out (`new` 1.0)."""
    _key, row = _allisons_gap(store, "which clinic she works at")
    assert row[agenda.NEW_FIELD] == pytest.approx(1.0 - reach.NEW_WEIGHT), row


def test_new_of_takes_the_subjects_words_out_of_knows_only():
    """`reach.new_of(..., subject=)`: the subject's words leave the share
    against `knows` and stay in the share against `ctx.heard`. RED on
    326c03b86: `new_of` takes no `subject`."""
    knows = ["Allison is his partner", "Allison works at the clinic"]
    ctx = reach.Context(now=1000.0)
    assert reach.new_of(ctx, "About Allison: what she does there", knows,
                        subject={"allison"}) == 1.0
    assert reach.new_of(ctx, "About Allison: which clinic she works at", knows,
                        subject={"allison"}) == pytest.approx(0.5)
    heard = reach.Context(now=1000.0, heard=((990.0, frozenset({"allison"})),))
    assert reach.new_of(heard, "About Allison: what she does there", knows,
                        subject={"allison"}) == pytest.approx(0.5)
