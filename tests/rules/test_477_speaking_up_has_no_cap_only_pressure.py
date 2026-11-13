"""Brief 477: speaking up has no daily cap; what it has said is pressure in the gate.

Decision 187 (Ryan, of 472: "This shouldn't be a limit, we previously decided on
no hard limits just pressure gates") and decision 83 (no hard counters or
timers). 472 made `reach_out.spend` a refusal at `used >= cap`; here nothing is
refused by a count. Each unprompted line raises the bar the next one must clear
in the ONE gate (`moment.Gate.decide`), the raise decays continuously, and it
falls faster once he takes the line up. `proactivity.reach_out` keeps `used` as
a fact, with no `cap` beside it.

Every instant here is derived from the clock (`_local`) or from the row a test
seeds, never a date literal.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import re
import time
from pathlib import Path

import pytest
from brain.social import l4, last_bid, perform, rows
from brain.social import moment as moment_mod
from brain.store import Store
from brain.store import store as store_mod
from mind.candidates import Candidate
from mind.common import DEFAULT_TZ, iso

from mind import agenda, reach_out

ROOT = Path(__file__).resolve().parents[2]
SESSION = "reachy"


def _local(hour: int, minute: int = 0, *, days: int = 0) -> float:
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(DEFAULT_TZ)
    today = _dt.datetime.fromtimestamp(time.time(), zone).date() + _dt.timedelta(days=days)
    return _dt.datetime.combine(today, _dt.time(hour, minute), zone).timestamp()


AFTERNOON = _local(14)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def spoken(monkeypatch):
    """`l4.words` replaced by a run that SPEAKS; the list holds each call."""
    calls: list[dict] = []

    async def words(engine, store, **kw):
        calls.append(kw)
        await asyncio.sleep(0)
        return {"admitted": True, "reason": "", "text": "A line of its own.",
                "run_id": f"run-477-{len(calls)}"}

    monkeypatch.setattr(l4, "words", words)
    return calls


def _decision(store, subject: str, *, at: float, origin: str = "becoming") -> dict:
    item = agenda.Item(subject=subject, origin=origin, target=None, why=origin)
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    return {"act": True, "rung": rows.RUNG_WORDS, "agenda_id": item.ident(),
            "origin": origin, "subject": subject, "why": origin}


def _say(store, subject: str, *, at: float) -> dict:
    out = asyncio.run(perform.perform(_decision(store, subject, at=at), store=store,
                                      speech_enabled=True, now=at))
    return out


def _three_lines(store, spoken) -> float:
    """Three unprompted lines spoken a minute apart; returns the last one's
    instant, read back off the act row the words path wrote."""
    for k in range(3):
        out = _say(store, f"thing {k}", at=AFTERNOON + 60.0 * k)
        assert out["performed"] is True, out
    assert len(spoken) == 3
    assert store.get("state", reach_out.STATE)["json"]["used"] == 3
    acts = [r["json"] for r in store.query("ledger", {"source": rows.SOURCE})
            if (r.get("json") or {}).get("event") == rows.ACT]
    from mind.common import epoch

    return max(float(epoch(a["ts"])) for a in acts)


def _gate(store, wall0: float):
    """The real gate on a real moment; the wall clock moves with `now[0]`."""
    now = [wall0]
    m = moment_mod.Moment(store, relay=None, rest=None, clock=lambda: now[0],
                          wall=lambda: now[0])
    g = moment_mod.Gate(store, m, clock=lambda: now[0], wall=lambda: now[0], rng=None)
    return g, now


def _want(value: float) -> Candidate:
    return Candidate(source="agenda", target=None, value=value,
                     lowest_rung=rows.RUNG_WORDS, why="becoming")


# ---------------------------------------------- (1) no refusal by count


def test_AFTER_THREE_UNPROMPTED_LINES_A_FOURTH_WITH_A_HIGH_ENOUGH_BID_IS_SPOKEN(store, spoken):
    last = _three_lines(store, spoken)
    gate, _now = _gate(store, last + 90.0)
    decided = gate.decide(_want(60.0), episode="e-477-strong", present=[])
    assert decided["act"] is True, decided
    out = _say(store, "the fourth thing", at=last + 90.0)
    assert out["performed"] is True, out
    assert len(spoken) == 4
    assert store.get("state", reach_out.STATE)["json"]["used"] == 4


def test_A_SPEND_AT_ANY_COUNT_IS_TAKEN_AND_THE_ROW_HAS_NO_CAP(store):
    for k in range(7):
        got = reach_out.spend(store, now=AFTERNOON + k, caller="becoming", ref=f"r{k}")
        assert got is not None and got.get("spent") is True, got
    row = store.get("state", reach_out.STATE)["json"]
    assert row["used"] == 7 and "cap" not in row, row
    assert "cap" not in (reach_out.budget(row, now=AFTERNOON + 10.0) or {})


# ------------------------------------------------- (2) pressure in the gate


def test_A_WEAK_FOURTH_RIGHT_AFTER_THREE_IGNORED_IS_HELD_BY_THE_GATE_and_passes_once_decayed(
        store, spoken):
    last = _three_lines(store, spoken)
    gate, now = _gate(store, last + 90.0)
    weak = _want(10.0)
    held = gate.decide(weak, episode="e-477-weak", present=[])
    assert held["act"] is False and held["why"] == "cost", held
    #: The term is named on the decision beside the other pressures: its value,
    #: what it added to the bar, and that it is what held the bid.
    assert held["said"] > 0.0, held
    assert held["said_added"] == pytest.approx(held["said"]), held
    assert held["held_by"] == "said", held
    #: Without it the same bid clears its rung.
    assert held["act_p"] > held["floor"] - held["said_added"], held

    now[0] = last + 6 * 3600.0
    later = gate.decide(weak, episode="e-477-weak-later", present=[])
    assert later["act"] is True, later
    assert later["said"] < held["said"], (held, later)


def test_THE_PRESSURE_DECAYS_CONTINUOUSLY_AND_NOT_AT_A_DAY_BOUNDARY(store):
    at = _local(3, 50, days=1)
    reach_out.spend(store, now=at, caller="becoming", ref="r")
    row = store.get("state", reach_out.STATE)["json"]
    before = reach_out.pressure(row, now=at + 5 * 60.0)
    after = reach_out.pressure(row, now=at + 15 * 60.0)     # 04:05, the next robot-day
    assert reach_out.robot_day(at + 15 * 60.0) != reach_out.robot_day(at)
    assert 0.0 < after < before, (before, after)
    #: A new robot-day's `used` starts again as a fact; the pressure carries on.
    reach_out.spend(store, now=at + 15 * 60.0, caller="becoming", ref="s")
    row = store.get("state", reach_out.STATE)["json"]
    assert row["used"] == 1 and len(row["lines"]) == 2, row


def test_A_WORDLESS_RUNG_PAYS_NOTHING_FOR_LINES_SAID(store, spoken):
    last = _three_lines(store, spoken)
    gate, _now = _gate(store, last + 90.0)
    glance = Candidate(source="curiosity", target=None, value=10.0,
                       lowest_rung=rows.RUNG_COMPOSED, why="q")
    decided = gate.decide(glance, episode="e-477-glance", present=[])
    assert decided["said"] > 0.0 and decided["said_added"] == 0.0, decided


# --------------------------------------- (2) answered costs less than ignored


def _take_up(store, monkeypatch, *, at: float, answer: bool) -> dict:
    out = _say(store, "a thing he may answer", at=at)
    assert out["performed"] is True, out
    if answer:
        monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at + 20.0))
        run_id = "run-477-reply"
        store.append("turns", {"session_id": SESSION, "role": "user", "text": "oh, nice",
                               "source": "voice", "run_id": run_id},
                     writer="brain.turn.engine")
        assert last_bid.take_up_run(store, run_id, session_id=SESSION) is True
    return store.get("state", reach_out.STATE)["json"]


def test_AN_ANSWERED_LINE_LEAVES_LESS_PRESSURE_THAN_AN_IGNORED_ONE(tmp_path, spoken,
                                                                   monkeypatch):
    with Store.open(tmp_path / "a.db") as answered, Store.open(tmp_path / "i.db") as ignored:
        a = _take_up(answered, monkeypatch, at=AFTERNOON, answer=True)
        i = _take_up(ignored, monkeypatch, at=AFTERNOON, answer=False)
    said_at = float(a["lines"][0]["at"])
    assert a["lines"][0].get("answered_at") is not None, a
    assert i["lines"][0].get("answered_at") is None, i
    for later in (60.0, 600.0, 1800.0):
        pa = reach_out.pressure(a, now=said_at + later)
        pi = reach_out.pressure(i, now=said_at + later)
        assert pa < pi, (later, pa, pi)
    #: The same at the moment of the answer: it is the fall after that differs.
    assert reach_out.pressure(a, now=said_at + 20.0) == pytest.approx(
        reach_out.pressure(i, now=said_at + 20.0))


# -------------------------------------------------- (4) no count refuses


CAP_WORD = re.compile(r"\bcap\b|\bCAP\b|reach_out_spent|reach_out\.refused|REFUSAL_REACH_OUT")


def test_NO_CODE_PATH_REFUSES_ON_A_COUNT():
    text = (ROOT / "mind/src/mind/reach_out.py").read_text(encoding="utf-8")
    assert not CAP_WORD.search(text), CAP_WORD.search(text)
    for rel in ("brain/src/brain/social/perform.py", "brain/src/brain/context/self_block.py",
                "brain/src/brain/context/blocks.py", "brain/src/brain/mind_loop/loop.py",
                "brain/src/brain/social/last_bid.py", "brain/src/brain/social/moment.py"):
        for n, line in enumerate((ROOT / rel).read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"reach[_ -]out", line, re.IGNORECASE):
                assert not CAP_WORD.search(line), f"{rel}:{n}: {line}"
    assert not hasattr(reach_out, "CAP")
    assert "reach_out_spent" not in perform.REFUSALS
