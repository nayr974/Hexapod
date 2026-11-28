"""BRIEF 603: the night's work can be read in the morning.

TWO THINGS SEEN on gx10-1's 11-23 window (target 11-22).

First: the brain's own legs after the pool (`page_vectors`,
`finding_vectors` and 592's `scene_vectors`) kept their result only in
`NightlyWindow.last`, in the brain's memory: the window's 30 `jobs` rows
(28 `nightly:<leg>@2026-11-22`, 2 `weekly:`) end with `page_cards` at
09:15:29.315Z and the `nightly_window` scheduler row says success at
09:28:35.547Z, so thirteen minutes of those legs left no row, and the 13:02Z
restart erased what they did. Each is now stamped where the pool's legs are
(`mind.nightly.stamp`, the `jobs` row `nightly:<leg>@<date>`), at its end,
whether it completed, yielded at the window's end, or failed.

Second: one card failed EmptyCard. The cause, read in the store: the page
`conversation-context` was minted that night (08:47:27Z) holding ONE row, the
told fact `fact.ryan.state.asked-is-the-green-tint-...` moved off
`green-light` by green-light's own card ("page.unfiled ... to
conversation-context"), filed as a matched candidate. Its card call (09:13:56,
491 prompt tokens, one row shown) came back ruling that row r1 `not_about`
the page while resting known line 1, and the gist, on it: read over the rows
the reply's rulings leave (`_left`), r1 is no member ("r1 (gone)"), line 1 is
refused, the gist with it, and the reply is no card. No time was left to ask
again (the pass yielded at once), so the night recorded it failed, the
ruling unapplied and the page due again. A row that leaves the page -- by the
reply's own ruling, or retracted or superseded while the call ran
(`pages.withdraw`, read again at the write) -- now takes its lines with it:
the rulings are applied, the page is asked again from what remains, or is
not due at all when nothing remains, and it is never a nightly failure.

11-22's EmptyCard (the-briefing) was NOT this: its two calls named known
lines 5 and 6 that the reply did not have, then a gist resting on no line,
with every row on the page; a reply the model got wrong, which stays one.

No timer, counter or cap: a page is asked again only after a row left it,
so it can be asked again at most once for each row it holds, and the leg's
own wall bounds the pass as before.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from typing import Any

import pytest
from brain.scheduler.nightly import NightlyConfig, NightlyWindow
from brain.store import Store

from mind import nightly as n
from mind import page_cards, pages
from tests.rules import pages_harness as H

DIM = 384
SAID = "Someone just brought a large potted fern into the room."
EVENT = "A woman walks in carrying a large potted fern."
DOING = "a woman carrying a large potted fern"
LEGS = ("page_vectors", "finding_vectors", "scene_vectors")

#: The 11-23 page, its one row, and the reply's shape (read on gx10-1).
CONTEXT = "conversation-context"
TINT = ('Asked "Is the green tint tonight the same lamp he works under most evenings, '
        'or a different light than usual?", he said: "What\'s up, robot?"')
#: The live log line of 2026-11-23 09:13:56 (brain.log), word for word.
LIVE_WHY = ("EmptyCard: the reply's gist was refused (the gist rests on known lines 1, "
            "none of which was kept); refused: known line 1 (rests only on r1 (gone): "
            "heard and thought rows never hold a known line alone)")
PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"


class Embedder:
    """`Gateway.embed`'s shape: one unit vector a text."""

    def __init__(self) -> None:
        self.calls = 0

    async def embed(self, texts, *, query=False, deadline_s=None, priority=1, tags=None):
        self.calls += 1
        return [[1.0] + [0.0] * (DIM - 1) for _ in texts]


@pytest.fixture()
def path(tmp_path):
    return tmp_path / "hexapod-603.db"


@pytest.fixture()
def store(path):
    with Store.open(path) as handle:
        yield handle


# ------------------------------------------------- the scene-vector leg's row


def seed_scenes(store) -> None:
    """One stored scene (EVENT and DOING) and one spoken line: three vectors due."""
    store.append("ledger", {"source": "perception", "json": {
        "event": "sev_event", "text": EVENT, "doing": DOING}}, writer="perception.sev")
    store.append("turns", {"session_id": H.SESSION, "role": "assistant", "text": SAID},
                 writer="test")


def window_at(store) -> _dt.datetime:
    """02:00 UTC on the store's own day: inside the 01:45-04:45 window."""
    wall = _dt.datetime.fromtimestamp(H.wall(store), _dt.UTC)
    return _dt.datetime.combine(wall.date(), _dt.time(2, 0), tzinfo=_dt.UTC)


def run_window(store, at: _dt.datetime, clock: float, monkeypatch) -> dict[str, Any]:
    """The brain's real window over a pool with no legs, so only the brain's
    own legs run; the window's end is read against `clock`."""
    monkeypatch.setattr(page_cards, "window_clock", lambda: clock)
    window = NightlyWindow(store=store, gateway=Embedder(),
                           pool=n.NightlyPool(faculties=[], size=1),
                           config=NightlyConfig(gateway=True), session_id=H.SESSION)
    return asyncio.run(window.run_window(at=at))


def leg_rows(store, leg: str) -> list[dict[str, Any]]:
    return [dict(r) for r in store.query("jobs", where={"key": {"like": f"nightly:{leg}@%"}})]


def test_the_scene_vector_leg_is_stamped_when_it_completes(store, monkeypatch) -> None:
    """RED before: the leg's result lived only in `NightlyWindow.last`; no row.
    MUTATION: drop the stamp in `_brain_leg`."""
    seed_scenes(store)
    at = window_at(store)
    payload = run_window(store, at, at.timestamp(), monkeypatch)
    assert payload["scene_vectors"]["embedded"] == 3, payload["scene_vectors"]
    rows = leg_rows(store, "scene_vectors")
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["last_status"] == n.STATUS[n.DONE]
    outcome = row["after_guards"]["outcome"]
    assert (outcome["missing"], outcome["embedded"], outcome["yielded"]) == (3, 3, False)
    assert row["after_guards"]["target_date"] == row["key"].rsplit("@", 1)[1]
    #: Its two siblings are stamped the same way.
    for leg in LEGS:
        assert len(leg_rows(store, leg)) == 1, leg


def test_the_scene_vector_leg_is_stamped_when_it_yields(store, monkeypatch) -> None:
    """The window's end already passed: the leg starts no batch and yields;
    its row says so. RED before: no row."""
    seed_scenes(store)
    at = window_at(store)
    past_the_end = at.timestamp() + 6 * 3600.0
    payload = run_window(store, at, past_the_end, monkeypatch)
    assert payload["scene_vectors"]["yielded"] is True, payload["scene_vectors"]
    rows = leg_rows(store, "scene_vectors")
    assert len(rows) == 1, rows
    outcome = rows[0]["after_guards"]["outcome"]
    assert (outcome["missing"], outcome["embedded"], outcome["yielded"]) == (3, 0, True)


def test_the_scene_vector_legs_row_survives_a_restart(path, monkeypatch) -> None:
    """The store closed and opened again, a new window built over it (the
    brain after a restart, `last` empty): the night's result is still read.
    RED before: it was only ever in the old window's `last`."""
    with Store.open(path) as first:
        seed_scenes(first)
        at = window_at(first)
        run_window(first, at, at.timestamp(), monkeypatch)
    with Store.open(path) as again:
        fresh = NightlyWindow(store=again, pool=n.NightlyPool(faculties=[]),
                              config=NightlyConfig(gateway=False), session_id=H.SESSION)
        assert fresh.last == {}
        rows = leg_rows(again, "scene_vectors")
        assert len(rows) == 1, rows
        day = _dt.date.fromisoformat(rows[0]["key"].rsplit("@", 1)[1])
        stamped = n.stamp_row(again, "scene_vectors", day) or {}
        assert stamped["after_guards"]["outcome"]["embedded"] == 3


# ------------------------------------------------- a card whose row is gone


def context_page(store, at: float) -> str:
    """The 11-23 page: minted holding one told fact about him, filed as a
    matched candidate (it came from another page's card)."""
    key = H.told_fact(store, "ryan", TINT, kind="state")
    page = pages.empty_page(CONTEXT, name="Conversation/Context")
    assert pages.file(store, page, key, kind=pages.K_FACT, via=pages.VIA_MATCHED,
                      standing=pages.TOLD, now=at, of=at, moved_from="green-light")
    pages.save_page(store, page, now=at)
    return key


def the_live_reply(messages: Any) -> dict[str, Any]:
    """The reply's shape: its one row ruled off the page, and the gist resting
    on the known line that row holds."""
    return H.card_reply(known=[("He asked about the green tint and said what's up", ["green"])],
                        not_about=[("green", "about the light, not the conversation", "")],
                        gist="Conversation/Context: a greeting", gist_from=(1,),
                        summary="He greeted the robot when asked about the green tint.",
                        summary_from=(1,))(messages)


def test_the_cause_the_reply_rules_out_the_row_its_gist_rests_on(store) -> None:
    """THE REPRODUCTION. The reply, read as `ask`'s check reads it, gave the
    live line word for word before; now it is the reply's rulings taking its
    own row, which is no failed card. RED before: `card_refused` gave
    LIVE_WHY."""
    at = H.wall(store)
    context_page(store, at)
    page = pages.load_page(store, CONTEXT)
    shown = page_cards.rows_shown(store, page, day=H.day_of(at).isoformat())
    assert [r["token"] for r in shown] == ["r1"]
    messages = page_cards.card_messages(page, shown)
    reply = the_live_reply(messages)
    why = page_cards.card_refused(page, reply, shown)
    assert why != LIVE_WHY
    assert why.startswith(page_cards.ROWS_GONE), why
    assert "r1" in why
    #: The check `ask` makes is passed: the reply is an answer, not a failed call.
    assert page_cards.not_a_card(page, reply, shown) == ""


def test_a_card_whose_only_row_its_reply_rules_out_is_not_due(store) -> None:
    """The 11-23 night, on the real card leg: the ruling is applied, nothing
    is left on the page, it is not due, and the leg reports no failure.
    RED before: `failed` held the page (EmptyCard) and the row stayed."""
    at = H.wall(store)
    key = context_page(store, at)
    #: The model would answer the same way if asked again; it is not asked.
    gateway = H.Gateway(the_live_reply, the_live_reply)
    out = H.run_cards(store, at, gateway)
    assert out["failed"] == {}, out["failed"]
    assert out["night"]["failed"] == 0
    assert out["ok"] is True
    assert CONTEXT in out["gone"], out
    assert CONTEXT not in out["written"]
    #: BRIEF 669: the fact is on his own page too, which is asked once itself.
    assert len([c for c in gateway.calls
                if "Page: Conversation/Context" in c["messages"][-1]["content"]]) == 1
    page = pages.load_page(store, CONTEXT)
    assert pages.members(page) == []
    assert key in page["unfiled"]
    assert not page_cards.wants_card(page)
    assert not page.get("card_failed_at")
    assert CONTEXT not in [p["id"] for p in page_cards.due_pages(store, now=H.night_now(at))]


def test_a_card_whose_known_lines_row_is_retracted_mid_call_is_written_without_it(store) -> None:
    """A told fact on her page is forgotten while the card call runs (his
    `forget_fact`, which `pages.withdraw`s it from every page); the reply's
    gist rested on its line. The page is asked again from what remains and
    written without that line; the leg reports no failure. RED before: the
    write refused the reply (EmptyCard) and the night recorded it failed."""
    at = H.wall(store)
    partner = H.told_fact(store, "Allison", PARTNER)
    H.told_fact(store, "Allison", CLINIC)
    H.run_pages(store, at)
    assert partner in H.refs(pages.load_page(store, "allison"))

    def forgotten_meanwhile(messages: Any) -> dict[str, Any]:
        reply = H.card_reply(known=[("She is his partner", [PARTNER]),
                                    ("She works at the clinic", [CLINIC])],
                             gist="Allison: his partner", gist_from=(1,),
                             summary="Allison is his partner.", summary_from=(1,))(messages)
        assert H.call(store, "forget_fact", {"key": partner})["ok"]
        return reply

    remains = H.card_reply(known=[("She works at the clinic", [CLINIC])],
                           gist="Allison: she works at a clinic", gist_from=(1,),
                           summary="Allison works at the clinic.", summary_from=(1,))
    gateway = H.Gateway(forgotten_meanwhile, remains)
    out = H.run_cards(store, at, gateway)
    assert out["failed"] == {}, out["failed"]
    assert "allison" in out["written"]
    assert "allison" in out["gone"]
    assert len(gateway.calls) == 2
    assert PARTNER not in "\n".join(str(m.get("content")) for m in gateway.calls[1]["messages"])
    page = pages.load_page(store, "allison")
    assert [k["text"] for k in page["known"]] == ["She works at the clinic"]
    assert all(partner not in k["refs"] for k in page["known"])
    assert page["gist"] == "Allison: she works at a clinic"


def test_a_reply_the_model_got_wrong_still_fails(store) -> None:
    """The control, 11-22's the-briefing: every row on the page, the gist
    naming a known line the reply does not have. Still EmptyCard, still
    failed: a gone row is the only thing this brief excuses."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER)
    H.run_pages(store, at)
    wrong = H.card_reply(known=[("She is his partner", [PARTNER])],
                         gist="Allison: his partner", gist_from=(5, 6),
                         summary="Allison is his partner.", summary_from=(1,))
    out = H.run_cards(store, at, H.Gateway(wrong, wrong))
    assert out["failed"].get("allison", "").startswith(page_cards.EMPTY_CARD), out["failed"]
    assert "allison" not in out.get("gone", {})
