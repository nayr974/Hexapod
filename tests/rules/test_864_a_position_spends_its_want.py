"""BRIEF 864 riders: a position pass spends its want; a question of fact is no view.

`docs/architecture/personality.md` section 7 (the 7.2 position row). The
position want (`position:<page id>`) is a held want of the mull
(`inner_life.held_wants`, 481/495/859c): a mull that ran spends it
(`spend_held`), it recovers as the other held wants do (`HELD_RECOVER_S`), and
it is ONE want whatever page it names. 06:06Z-06:45Z 12-07 the live brain ran
98 position passes, mulls every ~5 s at the end: `spend_held` left the
position kind out, and the next page's key was a new key, so the want stood
at full value on every tick. The page just worked is passed over by the next
want. A position want and an ask of his due together go by the higher want,
so they alternate and neither starves.

The replay prices each tick as the launcher does (`moment._mull_candidates`:
the held wants' sum against the mull's rung, `RUNG_COST[RUNG_MULL]`), one tick
every 5 s across the 39 minutes, with 75 eligible pages. Every clock is the
store's own (`H.wall`) plus offsets.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.mind_loop import inner_life, position_pass
from brain.social import rows
from brain.social.moment import RUNG_COST
from brain.store import Store

from mind import asked, pages
from mind import position as P
from tests.rules import pages_harness as H

TICK_S = 5.0
WINDOW_S = 39 * 60.0
ELIGIBLE = 75
RUNG = RUNG_COST[rows.RUNG_MULL]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-864b.db") as handle:
        yield handle


class Wanted:
    """The position want over `ELIGIBLE` pages: the first not yet worked."""

    def __init__(self, n: int = ELIGIBLE) -> None:
        self.left = [f"page-{k:02d}" for k in range(n)]

    def keys(self, _store: Any, _now: float) -> list[str]:
        return [f"{position_pass.WANT_KIND}:{self.left[0]}"] if self.left else []

    def worked(self, wants: list[str]) -> None:
        pid = next(w.partition(":")[2] for w in wants
                   if w.startswith(f"{position_pass.WANT_KIND}:"))
        self.left.remove(pid)


def _launcher(store, t: float) -> list[str]:
    """One tick as the launcher prices it: the mull's wants, or [] (no mull)."""
    held = inner_life.held_wants(store, t)
    if sum(v for _k, v in held) < RUNG:
        return []
    return [k for k, v in held if v > 0.0]


def test_the_window_replayed_allows_single_figures_of_passes_an_hour(store,
                                                                    monkeypatch) -> None:
    want = Wanted()
    monkeypatch.setattr(position_pass, "want_keys", want.keys)
    t0 = H.wall(store)
    passes = []
    ticks = int(WINDOW_S / TICK_S)
    for k in range(ticks):
        t = t0 + k * TICK_S
        wants = _launcher(store, t)
        if not any(w.startswith(f"{position_pass.WANT_KIND}:") for w in wants):
            continue
        want.worked(wants)
        passes.append(t)
        inner_life.spend_held(store, wants, now=t)
    per_hour = len(passes) * 3600.0 / WINDOW_S
    assert per_hour < 10.0, f"{len(passes)} passes in {ticks} ticks (06:06Z-06:45Z)"
    assert passes, "the want still raises a pass"
    assert len(passes) == 2, len(passes)


def test_a_position_pass_and_an_ask_alternate_by_want(store, monkeypatch) -> None:
    want = Wanted()
    monkeypatch.setattr(position_pass, "want_keys", want.keys)
    t0 = H.wall(store)
    outcome, item = asked.ask(store, what="what's the best way to descale a kettle",
                              now=t0 - 3600.0)
    assert item is not None, outcome
    key = f"{asked.KEY_PREFIX}{item['id']}"
    done = []
    for k in range(int(4 * 3600 / TICK_S)):
        t = t0 + k * TICK_S
        wants = _launcher(store, t)
        if not wants:
            continue
        if inner_life.position_goes(store, wants, t):
            want.worked(wants)
            done.append("position")
        elif any(w.startswith(asked.WANT_PREFIX) for w in wants):
            asked.note_pass(store, key, now=t, gist="a pass on it")
            done.append("ask")
        else:
            continue
        inner_life.spend_held(store, wants, now=t)
    assert done.count("position") >= 2 and done.count("ask") >= 2, done
    changes = sum(1 for a, b in zip(done, done[1:], strict=False) if a != b)
    assert changes >= 3, done


def test_the_page_just_worked_is_passed_over_by_the_next_want(store, monkeypatch) -> None:
    at = H.wall(store)
    for pid in ("aa-page", "bb-page"):
        pages.save_page(store, pages.empty_page(pid, name=pid), now=at)
    monkeypatch.setattr(P, "legacy_hosts", lambda _s: {})
    monkeypatch.setattr(P, "eligible", lambda page, legacy: ["a.example", "b.example"])
    monkeypatch.setitem(P._LAST, "pid", "")
    assert P.want(store, at, fresh=True) == "aa-page"
    monkeypatch.setitem(P._LAST, "pid", "aa-page")
    assert P.want(store, at, fresh=True) == "bb-page"


# ------------------------------------------------- a question of fact


def test_the_verdict_line_holds_a_question_of_fact_open_or_settled() -> None:
    line = P.FORM_SYSTEM
    assert "WHETHER OR NOT" in line and "what something is or refers to" in line
    assert "worth, quality, choice or meaning" in line
    assert P.VERDICTS == (P.A_VIEW, P.A_FACT, P.TOO_THIN)


def test_a_stubbed_fact_reply_forms_no_view() -> None:
    got, why = P.read_form({"verdict": P.A_FACT, "claim": "", "reasons": [],
                            "against": {"text": "", "refs": []}, "would_change": ""}, [], [])
    assert got is None and why == P.A_FACT


def test_rearm_fact_moves_the_claim_to_history_with_one_row(store) -> None:
    at = H.wall(store)
    page = pages.empty_page("gaming-boat", name="gaming boat")
    page[P.FIELD] = {"claim": "I hold that the boat game is John's.", "call": "pos-x",
                     "state": P.HELD, "formed_at": "then", "reasons": []}
    pages.save_page(store, page, now=at)
    n = len(H.events(store, pages.EV_POSITION))
    assert P.rearm_fact(store, "gaming-boat", now=at + 1.0, by="test")
    after = pages.load_page(store, "gaming-boat")
    assert after.get(P.FIELD) is None
    (moved,) = after[P.HISTORY_FIELD]
    assert moved["claim"] == "I hold that the boat game is John's."
    assert moved["why"] == P.WHY_FACT == "a question of fact"
    rows_ = H.events(store, pages.EV_POSITION)
    assert len(rows_) == n + 1 and rows_[-1]["what"] == "rearmed"
    assert rows_[-1]["position"]["claim"] == moved["claim"]
    assert not P.rearm_fact(store, "gaming-boat", now=at + 2.0, by="test")


def test_the_rearm_tool_refuses_while_the_brain_runs(store, tmp_path, monkeypatch) -> None:
    from tools import catch_up_864_rearm_facts as T

    monkeypatch.setattr(T, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        T.apply(str(tmp_path / "x.db"), expect=3, now=1.0)
    monkeypatch.setattr(T, "brain_active", lambda: "inactive")
    with pytest.raises(SystemExit, match="--expect"):
        T.apply(str(tmp_path / "x.db"), expect=3, now=1.0)
