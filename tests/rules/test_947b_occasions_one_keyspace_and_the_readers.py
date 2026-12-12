"""BRIEF 947b (design 3.2 Part B, 3.4, 3.5): occasions, the one keyspace, the
readers on the new scale, and the inert landing.

THE BUILD LANDS INERT: before the migration's apply (`depth_on`) every
reader reads the old fields and the miner keeps each row's occasions
(and one `taste.occasion` row each) but writes no depth. The apply replays
the occasions into each row's depth and the readers read `felt` / `pull`
over one keyspace, with the thresholds re-set from the replayed week.
"""

from __future__ import annotations

import datetime as dt
import time

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import becoming, mood, taste, taste_depth, taste_join

NOW = time.time()
DAY = 86400.0
SESSION = MindConfig().session_id
KEY = taste.CONCEPT_PREFIX + "jazz"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste947b.db") as handle:
        yield handle


def turn(store, role: str, text: str, *, at: float, voiced: bool = False) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (dt.datetime.fromtimestamp(at, dt.UTC).isoformat(), turn_id))
    store._conn.commit()
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def exchange(store, *, at: float, lines: int) -> int:
    first = turn(store, "user", "what do you make of jazz?", at=at)
    #: BRIEF 970: each exchange's line its own words (the same line again in a
    #: later exchange is a repeat, not a return)
    own = " ".join(f"w{int(at)}x{i}" for i in range(12))
    for n in range(lines):
        turn(store, "assistant", f"I really like jazz, that is my take number {n}. {own}",
             at=at + 10 * (n + 1), voiced=True)
    return first


def likes_jazz(text, candidates):
    return taste.Verdict(target="jazz", polarity=1, sincere=True, kind="topic",
                         answer="likes")


def mine(store, *, limit: int = 500) -> dict:
    return taste.tick(store, NOW, session_id=SESSION, classify=likes_jazz, limit=limit)


def occasion_rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "taste"}, limit=10_000)
            if r["json"].get("event") == taste.OCCASION_EVENT]


def switch_on(store) -> None:
    """What the apply does, on a store: the occasions replayed, the mark."""
    state = taste.load(store)
    taste.replay_all(state)
    state[taste.DEPTH_ON] = {"at": "t", "by": "test"}
    taste.refresh_lines(state)
    taste.save(store, state)


# ------------------------------------------------------------ occasions

def test_ten_lines_in_one_exchange_are_one_occasion(store):
    exchange(store, at=NOW - 3600, lines=10)
    mine(store)
    row = taste.load(store)["targets"][KEY]
    assert len(row[taste.OCCASIONS]) == 1
    assert len(occasion_rows(store)) == 1


def test_a_backlog_of_twenty_exchanges_is_twenty_occasions_at_their_own_times(store):
    starts = {exchange(store, at=NOW - (30 - n) * DAY, lines=2): NOW - (30 - n) * DAY
              for n in range(20)}
    mine(store)                                    # one scan, at NOW
    occ = taste.load(store)["targets"][KEY][taste.OCCASIONS]
    assert len(occ) == 20
    assert {o["exchange"] for o in occ} == set(starts)
    for o in occ:
        assert o["at"] == pytest.approx(starts[o["exchange"]], abs=1.0)
    logged = occasion_rows(store)
    assert len(logged) == 20
    assert sorted(o["at"] for o in logged) == sorted(o["at"] for o in occ)


def test_before_the_apply_the_miner_writes_no_depth_and_the_readers_are_today_s(store):
    exchange(store, at=NOW - 3600, lines=2)
    mine(store)
    state = taste.load(store)
    row = state["targets"][KEY]
    assert taste.DEPTH not in row and not taste.depth_on(state)
    assert len(row[taste.OCCASIONS]) == 1
    assert row["charge"] == pytest.approx(taste.VERDICT_MAG)   # the old fields, as today
    assert taste.gated(row) == 0.0          # one night: under the concept gate, as today
    assert taste.concept_line(state) == ""
    assert taste.taste_line(state) == taste._old_line(state)


def test_after_the_apply_an_occasion_moves_the_depth_by_one_fixed_step(store):
    exchange(store, at=NOW - 10 * DAY, lines=2)
    mine(store)
    switch_on(store)
    row = taste.load(store)["targets"][KEY]
    assert taste.felt(row, NOW - 10 * DAY) == pytest.approx(taste_depth.A * taste_depth.S,
                                                             abs=0.01)
    exchange(store, at=NOW - 3600, lines=3)
    mine(store)
    row = taste.load(store)["targets"][KEY]
    assert row[taste.DEPTH]["n"] == 2
    assert row[taste.DEPTH]["K"] > 0.0           # a return ten days on keeps some
    assert taste.gated(row) == pytest.approx(taste.felt(row), abs=1e-3)


def test_one_keyspace_a_second_wording_finds_its_row_and_a_neighbour_does_not():
    targets = {"concept::jazz": {"label": "jazz"}, "rain": {"label": "rain"}}
    assert taste.home_key(targets, "jazz") == "concept::jazz"
    assert taste.home_key(targets, "concept::rain") == "rain"
    assert taste.home_key(targets, "concept::jazz") == "concept::jazz"
    assert taste.home_key(targets, "jazz fusion") == "jazz fusion"


def test_join_then_unjoin_restores_both_rows_after_the_apply(store):
    state = taste.empty_state()
    occ = lambda key, at, ex: {"key": key, "at": at, "sign": 1, "exchange": ex,  # noqa: E731
                               "turns": [ex], "words": key, "from": "ledger"}
    state["targets"] = {
        "concept::being called robot": {"label": "being called robot", "charge": 0.5,
                                        taste.OCCASIONS: [occ("a", NOW - 20 * DAY, 1)]},
        "concept::getting called robotic": {"label": "getting called robotic",
                                            "charge": 0.5,
                                            taste.OCCASIONS: [occ("b", NOW - 2 * DAY, 2)]}}
    taste.replay_all(state)
    state[taste.DEPTH_ON] = {"at": "t"}
    taste.save(store, state)
    before = taste.load(store)["targets"]
    taste_join.join(store, "concept::getting called robotic", "concept::being called robot",
                    now=NOW)
    joined = taste.load(store)["targets"]
    assert joined["concept::being called robot"][taste.DEPTH]["n"] == 2
    assert taste.felt(joined["concept::getting called robotic"]) == 0.0
    taste_join.unjoin(store, "concept::getting called robotic", now=NOW)
    after = taste.load(store)["targets"]
    for key in before:
        assert after[key][taste.DEPTH] == before[key][taste.DEPTH]


def test_the_promotion_mints_no_taste_row_after_the_apply(store):
    state = taste.empty_state()
    state[taste.DEPTH_ON] = {"at": "t"}
    taste.save(store, state)
    becoming._promote_onto_taste(store, [{"target": "tea", "kind": "opinion", "stance": 0.7,
                                          "ref": 5}], now=NOW)
    assert "tea" not in (taste.load(store).get("targets") or {})


# ------------------------------------------------------------ the readers

def _depth_state(now: float) -> dict:
    """Twelve tastes: kept ones, a fresh one, a stale one, two dislikes."""
    state = taste.empty_state()
    rows = {}
    plan = {"coffee": [1] * 6, "the owl": [1] * 4, "rain": [1] * 3, "jazz": [1] * 2,
            "the kettle": [1], "tea": [1], "radio": [1], "lamps": [1], "the desk": [1],
            "butter": [-1] * 3, "being called a robot": [-1] * 2, "noise": [-1]}
    for i, (label, signs) in enumerate(plan.items()):
        key = (taste.CONCEPT_PREFIX + label) if i % 2 else label
        times = [now - (len(signs) - n) * 9 * DAY - i * 3600 for n in range(len(signs))]
        occ = [{"key": key, "at": t, "sign": s, "exchange": 1000 * i + n, "turns": [n],
                "words": label} for n, (t, s) in enumerate(zip(times, signs, strict=True))]
        rows[key] = {"label": label, "charge": 0.7 * signs[0], "conf": 0.9,
                     taste.OCCASIONS: occ}
    state["targets"] = rows
    taste.replay_all(state)
    state[taste.DEPTH_ON] = {"at": "t"}
    taste.refresh_lines(state, now=now)
    return state


def _names(line: str) -> list[str]:
    out = []
    for half in line.removeprefix("Taste: ").split(" · "):
        part = half
        for lead in ("you're drawn to ", "you're cool on "):
            part = part.removeprefix(lead)
        out += [p.split(" (")[0] for p in part.split(", ") if p]
    return out


def test_the_line_is_bounded_not_silent_and_holds_each_sign():
    state = _depth_state(NOW)
    names = _names(state["line"])
    assert 1 <= len(names) <= taste.DEPTH_LINE_MAX
    assert "coffee" in names and "butter" in names
    assert state["concept_line"] == ""
    liked = _names(taste.liked_line(state, now=NOW))
    assert 1 <= len(liked) <= taste.TASTE_BLOCK_MAX


def test_a_taste_not_met_for_a_long_while_is_marked_on_the_line():
    state = _depth_state(NOW)
    later = NOW + 200 * DAY
    assert taste.STALE_MARK in taste.taste_line(state, now=later)
    assert taste.STALE_MARK not in taste.taste_line(state, now=NOW)


def test_rule_52_fires_on_the_new_scale_and_today_s_floor_would_silence_it():
    state = _depth_state(NOW)
    felt = taste.resolve_state(state, "jazz")
    assert 0.0 < felt < mood.OBJECT_MIN_CHARGE    # today's 0.30 would never fire
    floors = taste.floors(state, old_object=mood.OBJECT_MIN_CHARGE,
                          old_music=mood.MUSIC_MIN_CHARGE)
    ms = {"last_objects": ["chair"], "object_seen_at": {"chair": NOW - 9 * 3600}}
    inputs = mood.MoodInputs(objects=("chair", "jazz"),
                             charge=lambda c: taste.resolve_state(state, c), floors=floors)
    mood.object_appraisal(ms, inputs, NOW, vb=0.0, ab=0.0)
    assert ms["object_seen_at"].get("jazz") == NOW
    # and its own last reaction holds the next (the bound)
    ms["last_objects"] = ["chair"]
    mood.object_appraisal(ms, inputs, NOW + 600, vb=0.0, ab=0.0)
    assert ms["object_seen_at"]["jazz"] == NOW


def test_pull_readers_and_felt_readers_read_the_one_keyspace():
    state = _depth_state(NOW)
    things = dict(taste.reader_rows(state, "things"))
    assert taste.CONCEPT_PREFIX + "the owl" in things     # a concept row is a thing now
    assert all(not r.get(taste.JOINED) for r in things.values())
    assert taste.pull(things["coffee"], NOW) > 0.0
    assert taste.pull(things["coffee"], NOW + 400 * DAY) < taste.felt(things["coffee"],
                                                                      NOW + 400 * DAY)


def test_has_stood_is_what_was_kept():
    state = _depth_state(NOW)
    by_label = {r["label"]: r for _k, r in taste.reader_rows(state, "all")}
    kinds = taste.concept_candidates(state, k=12)
    assert kinds and all(taste.stood(by_label[k]) for k in kinds)
    assert "coffee" in kinds                     # six spaced returns: kept
    assert not taste.stood(by_label["tea"])      # one occasion keeps nothing


def test_the_nightly_retires_by_row_a_taste_gone_to_nothing_and_deletes_nothing():
    state = _depth_state(NOW)
    n = len(state["targets"])
    at = NOW + 400 * DAY
    taste.nightly_depth(state, now=at)
    taste.nightly_depth(state, now=at + 61 * DAY)
    assert len(state["targets"]) == n
    faded = [k for k, r in state["targets"].items()
             if taste.retired(r) and r[taste.RETIRED].get(taste.FADED)]
    assert faded and all("coffee" not in k for k in faded)


def test_the_console_shows_the_parts_and_declares_the_settings():
    from brain.console import knobs

    state = _depth_state(NOW)
    view = taste.depth_view(state["targets"]["coffee"], NOW)
    assert {"sign", "L", "K", "R", "F", "occasions", "said_as", "joined_into"} <= set(view)
    assert view["occasion_count"] == 6
    for spec in taste_depth.SETTINGS:
        assert spec.name in knobs.CATALOGUE_BY_NAME
        assert spec.name in knobs.READ_BY_THE_MIND
