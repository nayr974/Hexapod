"""BRIEF 789: an observation the robot makes about itself gets its evidence.

The read (12-04): 181 non-seed `mind.self.*` rows on 0 distinct days, 205
`self.offered` rows all `days: 0`. Each of the three writers handed
`selfhood.offer` a ref nothing resolved to a lived row:

* the inner life's `SELF` line cites HIS turn (`turn 47985`, the robot's
  reply in its run) or a plural range (`turns 48040-48046`, which the old
  `turn|t` parse did not match at all);
* loom hands its beat ids, `t51309` being his turn with the reply beside it;
* `offer_tastes` made a receipt's `moment_id` -- the TURN of the voiced
  verdict -- into `ledger:<id>`.

Each test offers the source's real ref shape against a store seeded with the
row it names, on three distinct days, and failed on main with `days: 0`.
Days derive from the rows seeded (`t0` is the clock read once).
"""

from __future__ import annotations

import importlib.util
import pathlib
import time

import pytest
from brain.mind_loop import deliver, inner_life
from brain.store import Store
from brain.store import store as store_mod
from mind.common import iso, read_state, write_state

from mind import own_word, selfhood, taste
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _at(monkeypatch, at: float) -> None:
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at))


def _exchange(store, monkeypatch, at: float, k: int) -> tuple[int, int]:
    """His spoken turn and the robot's reply said aloud, in one run."""
    run = f"r789-{int(at)}-{k}"
    _at(monkeypatch, at)
    his = store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                                 "text": f"Tell me what you did, part {k}.", "run_id": run},
                       writer="test")
    _at(monkeypatch, at + 5)
    reply = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                   "text": f"I listed them all, part {k}.", "run_id": run,
                                   "speech_outcome": "spoken"}, writer="test")
    return his, reply


def _three_days(store, monkeypatch, t0: float) -> list[tuple[int, int]]:
    return [_exchange(store, monkeypatch, t0 - d * DAY, d) for d in (3, 2, 1)]


def _self_line(store, now: float, line: str) -> None:
    #: BRIEF 957: a SELF line says what it rests on; here a turn of his that
    #: asked (seeded), its cited rows kept as the evidence.
    if "[rests" not in line:
        his = store.append("turns", {"session_id": "reachy", "role": "user",
                                     "source": "voice", "text": "What are you like?"},
                           writer="test")
        line = f"{line} [rests: he_said turn {his}]"
    kind, rest = line.split(" ", 1)
    effect = deliver.parse_self_effect(kind, rest)
    assert effect is not None and effect["kind"] == "SELF"
    inner_life.apply_effects(store, [effect], now=now)


def _obs(store, sentence: str) -> dict:
    return next(o for o in selfhood.observations(store).values() if o["sentence"] == sentence)


def _offered(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "becoming"}, order="id")
            if (r.get("json") or {}).get("event") == selfhood.EVENT_OFFERED]


SENTENCE = "I read my own list aloud in one breath when he asks for it."


# ------------------------------------------------------------- inner life


def test_a_self_line_citing_his_turns_rests_on_the_replies_it_said(store, monkeypatch):
    """Live: `SELF ... | turn 47985 "Tell me all the things you're curious
    about" -> I listed them`. His turn; the evidence is the reply in its run."""
    t0 = time.time()
    pairs = _three_days(store, monkeypatch, t0)
    refs = ", ".join(f'turn {his} "Tell me" -> I listed them' for his, _ in pairs)
    _self_line(store, t0, f"SELF {SENTENCE} | {refs}")
    obs = _obs(store, SENTENCE)
    assert len({e["day"] for e in obs["evidence"]}) == 3, obs
    assert {e["ref"] for e in obs["evidence"]} == {f"turns:{r}" for _, r in pairs}
    assert obs["id"] in selfhood.standing(selfhood.observations(store), t0)
    assert _offered(store)[-1]["days"] == 3


def test_a_self_line_citing_a_range_of_turns_counts_each(store, monkeypatch):
    """Live: `turns 48040-48046` (7 SELF lines on 12-01..12-04)."""
    t0 = time.time()
    pairs = _three_days(store, monkeypatch, t0)
    lo, hi = pairs[0][0], pairs[-1][1]
    _self_line(store, t0, f"SELF {SENTENCE} | turns {lo}-{hi}")
    assert len({e["day"] for e in _obs(store, SENTENCE)["evidence"]}) == 3


# ------------------------------------------------------------------- loom


def test_a_loom_offer_on_his_beats_rests_on_the_replies(store, monkeypatch):
    """Live: loom pass 8449383, `beat_ids: ['t51309', 't51311']`. The offer
    is the one `loom._pass` makes: `parse_refs(" ".join(b.id for b in beats))`."""
    t0 = time.time()
    pairs = _three_days(store, monkeypatch, t0)
    cited = " ".join(f"t{his}" for his, _ in pairs)
    on, ref = own_word.ground_of(store, cited)  # BRIEF 957: as `loom._pass` sets it
    assert (on, ref) == ("he_said", f"turns:{pairs[0][0]}")
    got = selfhood.offer(store, SENTENCE, origin=selfhood.ORIGIN_LOOM, now=t0,
                         refs=selfhood.parse_refs(cited), rests_on=on, rests_ref=ref)
    assert got["days"] == 3, got
    assert "raw=cited" in (REPO / "mind" / "src" / "mind" / "loom.py").read_text(encoding="utf-8")


# ------------------------------------------------------------------ taste


def _concept(store, label: str, turn_ids: list[int], days: list[str]) -> None:
    state = {"targets": {}}
    for tid, day in zip(turn_ids, days, strict=True):
        state = dict(state, targets=dict(state["targets"]))
        taste.note_concept(state, label, now_date=day, felt=0.9, moment_id=tid, label=label)
    write_state(store, taste.STATE, state, writer="test")


def test_a_stood_taste_rests_on_its_voiced_verdicts(store, monkeypatch):
    """Live: `concept::this loop` receipts `moment_id` 2954, 12090 -- spoken
    assistant TURNS; `ledger:2954` is a `model_gateway` row."""
    t0 = time.time()
    pairs = _three_days(store, monkeypatch, t0)
    replies = [r for _, r in pairs]
    days = [selfhood.resolve(store, f"turns:{r}")["day"] for r in replies]
    _concept(store, "quiet mornings", replies, days)
    assert all(taste.gated(row) > 0 for row in read_state(store, taste.STATE)["targets"].values())
    assert selfhood.offer_tastes(store, now=t0) == 1
    obs = _obs(store, "I'm drawn to quiet mornings.")
    assert len({e["day"] for e in obs["evidence"]}) == 3, obs


# ---------------------------------------------------- (2) the offered row


def test_the_offered_row_keeps_its_raw_refs_and_the_count_shows(store, monkeypatch):
    t0 = time.time()
    _his, reply = _exchange(store, monkeypatch, t0 - DAY, 1)
    _self_line(store, t0, f"SELF {SENTENCE} | turn {reply}, tool 999999 and this pass")
    _self_line(store, t0, "SELF I keep a list of what I mean to ask. | the list at 22:44")
    rows = _offered(store)
    assert rows[0]["refs_raw"] == f"turn {reply}, tool 999999 and this pass"
    assert rows[0]["resolved"] == [f"turns:{reply}"]
    assert rows[0]["unresolved"] == ["tool_calls:999999"]
    assert rows[1]["refs_raw"] == "the list at 22:44" and rows[1]["unresolved"] == [""]
    counts = selfhood.describe(store, now=t0)["refs"]
    assert {k: counts[k] for k in ("offered", "resolved", "unresolved")} == \
        {"offered": 3, "resolved": 1, "unresolved": 2}
    assert "r.refs.unresolved" in (REPO / "console" / "index.html").read_text(encoding="utf-8")


def test_a_thinking_pass_is_never_evidence(store, monkeypatch):
    """Live: the inner life's passes run on `reachy-iv`, most with no source;
    a tool it called there is a thought, not an act."""
    assert selfhood.THINKING_SESSION == deliver.PROPOSER_SESSION
    t0 = time.time()
    _at(monkeypatch, t0 - DAY)
    store.append("turns", {"session_id": deliver.PROPOSER_SESSION, "role": "assistant",
                           "text": "FEEL calm 0.3", "run_id": "riv-1"}, writer="test")
    tool = store.append("tool_calls", {"run_id": "riv-1", "name": "recall_memory",
                                       "arguments": {}, "result": {}, "ms": 3}, writer="test")
    assert selfhood.resolve(store, f"tool_calls:{tool}") is None


# ------------------------------------------------------- (3) the repair


def _tool():
    path = REPO / "tools" / "repair_789_self_evidence.py"
    spec = importlib.util.spec_from_file_location("repair_789_self_evidence", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _old_obs(store, oid: str, origin: str, sentence: str, at: float) -> None:
    """An observation as main wrote it: no evidence, strength 0."""
    write_state(store, selfhood.OBS_PREFIX + oid, {
        "id": oid, "sentence": sentence, "section": "become", "origin": origin,
        "his_view": False, "evidence": [], "strength": 0.0, "strength_at": round(at, 3),
        "created": iso(at), "contradicts": [], "history": [
            {"at": iso(at), "event": "noticed", "strength": 0.0, "origin": origin,
             "days": 0}]}, writer="test")


def test_the_repair_re_resolves_from_the_source_rows(store, monkeypatch):
    t0 = time.time()
    pairs = _three_days(store, monkeypatch, t0)
    # inner life: the pass turn on reachy-iv that wrote the SELF line
    _at(monkeypatch, t0 - 0.5 * DAY)
    store.append("turns", {"session_id": deliver.PROPOSER_SESSION, "role": "assistant",
                           "run_id": "riv-2", "text": "FEEL calm 0.4\nSELF " + SENTENCE
                           + " | turns " + f"{pairs[0][0]}-{pairs[-1][1]}\nTHOUGHT done."},
                 writer="test")
    _old_obs(store, "inne-1", "inner_life", SENTENCE, t0 - 0.5 * DAY)
    # loom: the pass row with its beat ids
    loom_line = "I realized I answer him at once when he asks me for a list."
    store.append("ledger", {"source": "loom", "json": {
        "event": "reflective_pass", "family": "loom", "self_offer": "new",
        "thought": loom_line, "beat_ids": [f"t{pairs[0][0]}", f"t{pairs[1][0]}"]}},
        writer="test")
    _old_obs(store, "loom-1", "loom", loom_line, t0 - 0.5 * DAY)
    # loom, armed-and-joined: no beat ids kept on the pass row
    lost = "I realized I go quiet when the room is dark."
    store.append("ledger", {"source": "loom", "json": {
        "event": "reflective_pass", "family": "loom", "self_offer": "new", "thought": lost}},
        writer="test")
    _old_obs(store, "loom-2", "loom", lost, t0 - 0.5 * DAY)
    # taste: receipts are the replies
    _concept(store, "quiet mornings", [r for _, r in pairs],
             [selfhood.resolve(store, f"turns:{r}")["day"] for _, r in pairs])
    _old_obs(store, "tast-1", "taste", "I'm drawn to quiet mornings.", t0 - 0.5 * DAY)
    # an inner-life line whose pass is gone
    _old_obs(store, "inne-2", "inner_life", "I like the hum of the fan.", t0 - 0.5 * DAY)

    tool = _tool()
    dry = tool.plan(store, now=t0)
    assert dry["counts"] == [1, 1, 1], dry
    assert dry["by_source"]["inner_life"]["not_found"] == 1
    assert dry["by_source"]["loom"]["nothing_lived"] == 1
    assert set(dry["own_would_stand"]) == {"inne-1", "tast-1"}  # loom: two days only
    before = len(store.query("state", where={"key": {"like": "mind.self.%"}}))

    out = tool.apply(store, dry=dry, expect=(1, 1, 1), now=t0)
    assert out["written"] and out["moved"] == 3
    every = selfhood.observations(store)
    assert len(every) == before  # nothing deleted, nothing added
    assert len({e["day"] for e in every["inne-1"]["evidence"]}) == 3
    assert every["inne-1"]["history"][0]["event"] == "noticed"  # kept
    assert every["inne-1"]["history"][-1]["event"] == "re-resolved"
    assert set(selfhood.standing(every, t0)) >= {"inne-1", "tast-1"}
    repaired = [r for r in store.query("ledger", where={"source": "becoming"})
                if r["json"].get("event") == tool.EVENT]
    assert len(repaired) == 1
    # a second run has nothing to do
    assert tool.plan(store, now=t0)["counts"] == [0, 0, 0]
    assert not tool.apply(store, now=t0)["written"]


def test_the_repair_refuses_when_the_store_moved(store, monkeypatch):
    t0 = time.time()
    tool = _tool()
    with pytest.raises(SystemExit):
        tool.apply(store, dry={"counts": [1, 0, 0]}, now=t0)
