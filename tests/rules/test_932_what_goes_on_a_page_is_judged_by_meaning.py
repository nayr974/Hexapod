"""BRIEF 932: what goes on a page is judged by meaning.

`docs/architecture/personality.md` 7.2 (topic pages); decision 330 (where two
things sit never makes them one thing). Route 3 (his turns, marked moments,
the day's episode, facts in force), a theme's evidence turn and the card
writer's re-file target no longer file by a shared word: the brain's leg
(`page_reads.file_matched_rows`) judges each row by 863b2's mechanism, the
candidates the nearest pages by embedding plus the pages its words nominate,
a turn shown with its neighbours, ONE Tier B call naming none or several
pages, the code holding the answer to the candidates. It files as a
CANDIDATE and never mints.

The embedder and the model are stubs on the brain gateway's own surface
(`embed`, `complete_json`); the stub "model" reads the call's own messages.
Every stamp is the store's own (`H.wall`); the night's day is derived from it.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from brain.context import page_reads
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import goals, interests, page_cards, pages
from mind import position as P
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]
AXES = ("work", "job", "robot", "espresso", "cycl", "guitar", "garden", "chess", "kettle")


def _vec(text: str) -> list[float]:
    low = text.lower()
    out = [1.0 if a in low else 0.0 for a in AXES]
    return out + [0.0] * (383 - len(out)) + [0.0 if any(out) else 1.0]


class Gateway:
    ambient_hold = None

    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.requests: list[Any] = []

    async def embed(self, texts, **_kw):
        return [_vec(t) for t in texts]

    async def complete_json(self, request):
        self.requests.append(request)
        return self.answer(request)


def _user(request) -> str:
    return str(request.messages[-1]["content"])


def _row(request) -> str:
    found = re.search(r"^ROW \([^)]*\): (.*)$", _user(request), re.M)
    return found.group(1) if found else ""


def _shown(request) -> list[str]:
    return list(request.schema["properties"]["pages"]["items"]["properties"]["page"]["enum"])


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-932.db") as handle:
        yield handle


def _page(store, name: str) -> dict:
    at = H.wall(store)
    state = interests.load(store)
    interests.touch(state, name, source=interests.SOURCE_THEME, ref=f"seed:{name}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), name)
    assert entry is not None, name
    page = pages.empty_page(entry[interests.ID_FIELD], name=name)
    page["summary"] = f"What I know about {name}."
    pages.save_page(store, page, now=at)
    return page


def _robot_line(store, text: str) -> int:
    return int(store.append("turns", {"session_id": H.SESSION, "role": "assistant",
                                      "source": "voice", "text": text}, writer=H.WRITER))


def _both_legs(store, gw: Gateway) -> dict:
    at = H.wall(store)
    H.run_pages(store, at, by_meaning=False)
    return asyncio.run(page_reads.file_reads(store, gw, target_date=H.day_of(at),
                                             now=H.night_now(at), tz=DEFAULT_TZ))


def _where(store, ref: str) -> list[str]:
    return sorted(str(p["id"]) for p in pages.all_pages(store)
                  if pages.member(p, ref) is not None)


def _matched_calls(gw: Gateway) -> list[Any]:
    return [r for r in gw.requests if r.tags.get("consumer") == page_reads.MATCH_CONSUMER]


def _judged(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": pages.LEDGER_SOURCE,
                                                           "event": "page.match_judged"})]


# ------------------------------------------------------------ the five rows


def test_going_to_work_is_not_on_the_work_page_and_his_job_is(store) -> None:
    work = _page(store, "Work")
    vague = H.his_turn(store, "This is going to work.")
    job = H.his_turn(store, "My job at the plant moved me to night shifts.")

    def model(req):
        if "plant" in _row(req):
            return {"pages": [{"page": work["id"], "words": "my job at the plant"}]}
        return {"pages": []}

    gw = Gateway(model)
    _both_legs(store, gw)
    assert _where(store, f"t{vague}") == []
    assert _where(store, f"t{job}") == [work["id"]]
    m = pages.member(pages.load_page(store, work["id"]), f"t{job}")
    assert m["held"] == pages.HELD_CANDIDATE and m["via"] == pages.VIA_MATCHED
    assert m["words"] == ["my", "job", "at", "the", "plant"]
    #: The word's page was a candidate (nominated) and the call said none.
    asked = next(r for r in _matched_calls(gw) if "going to work" in _row(r))
    assert work["id"] in _shown(asked)
    #: Structured: presence 0, and the reply's bound is the cap (927).
    assert not asked.presence_penalty
    assert asked.max_tokens == P.cap_of(asked.schema)


def test_uh_robot_files_nowhere(store) -> None:
    robot = _page(store, "Robot")
    ref = f"t{H.his_turn(store, 'Uh robot.')}"
    _both_legs(store, Gateway(lambda req: {"pages": []}))
    assert _where(store, ref) == []
    judged = [j for j in _judged(store) if j["ref"] == ref]
    assert judged and judged[-1]["pages"] == [] and robot["id"] in judged[-1]["candidates"]


def test_a_short_answer_is_filed_by_what_it_answers(store) -> None:
    espresso = _page(store, "Espresso machines")
    _page(store, "Chess openings")
    _robot_line(store, "Did the new espresso machine arrive?")
    ref = f"t{H.his_turn(store, 'Yes, this morning.')}"

    def model(req):
        said = _user(req)
        if "this morning" in _row(req) and "espresso machine arrive" in said:
            return {"pages": [{"page": espresso["id"], "words": "the new espresso machine"}]}
        return {"pages": []}

    gw = Gateway(model)
    _both_legs(store, gw)
    assert _where(store, ref) == [espresso["id"]]
    #: The robot's line was shown as what the row answers, and never filed.
    asked = next(r for r in _matched_calls(gw) if "this morning" in _row(r))
    assert "BEFORE (the robot, which the row answers): Did the new espresso" in _user(asked)


def test_a_row_about_two_subjects_is_filed_on_both(store) -> None:
    bike = _page(store, "Cycling")
    guitar = _page(store, "Guitars")
    ref = f"t{H.his_turn(store, 'I rode over to my lesson and then played the Strat for an hour.')}"

    def model(req):
        if "Strat" in _row(req):
            return {"pages": [{"page": bike["id"], "words": "I rode over"},
                              {"page": guitar["id"], "words": "played the Strat"}]}
        return {"pages": []}

    _both_legs(store, Gateway(model))
    assert _where(store, ref) == sorted([bike["id"], guitar["id"]])


def test_an_answer_naming_a_page_outside_the_candidates_is_refused(store) -> None:
    work = _page(store, "Work")
    others = [_page(store, n) for n in ("Garden soil", "Chess openings", "Kettles", "Antennas")]
    ref = f"t{H.his_turn(store, 'The work bench is finally clear.')}"
    outside: list[str] = []

    def model(req):
        shown = _shown(req)
        out = [p["id"] for p in others if p["id"] not in shown]
        outside.extend(out)
        return {"pages": [{"page": pid, "words": "bench"} for pid in out[:1]]}

    _both_legs(store, Gateway(model))
    assert _where(store, ref) == []
    assert outside, "the stub found no page outside the candidates"
    assert pages.match_verdict({"pages": [{"page": outside[0], "words": "x"}]},
                               [{"id": work["id"]}]) == []


# ------------------------------------------ the members held now (the dry run)


def _tool() -> Any:
    path = ROOT / "tools" / "catch_up_932_one_word_members.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("catch_up_932_one_word_members", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _one_word_member(store, page: dict, text: str) -> str:
    at = H.wall(store)
    ref = f"t{H.his_turn(store, text)}"
    live = pages.load_page(store, page["id"])
    assert pages.file(store, live, ref, kind=pages.K_TURN, via=pages.VIA_MATCHED,
                      standing=pages.TOLD, now=at, words=["work"])
    #: As the card writer's keep check would have it: kept.
    live["members"] = [dict(m, held=pages.HELD_KEPT) if m["ref"] == ref else m
                       for m in pages.members(live)]
    pages.save_page(store, live, now=at)
    return ref


def _readers(store, pid: str) -> dict[str, Any]:
    page = pages.load_page(store, pid)
    day = H.day_of(H.wall(store)).isoformat()
    return {"card": {r["ref"] for r in page_cards.rows_shown(store, page, day=day)},
            "arguments": {r["ref"] for r in P.arguments(store, page, day=day)},
            "own": {r["ref"] for r in P.own_rows(store, page, day=day)},
            "his_share": sum(1 for m in pages.members(page, held=pages.HELD_KEPT)
                             if P.is_his(m)),
            "tally_his": goals.page_tally(page)["his"]}


def test_a_member_the_dry_run_drops_is_read_by_none_of_the_readers(store) -> None:
    work = _page(store, "Work")
    ref = _one_word_member(store, work, "This is going to work.")
    before = _readers(store, work["id"])
    assert ref in before["card"] and before["tally_his"] == 1
    tool = _tool()
    if tool is not None:
        got = asyncio.run(tool.judge(store, Gateway(lambda req: {"pages": []}),
                                     tool.one_word_members(store)))
        assert [r["verdict"] for r in got["rows"]] == ["nowhere"]
        done = tool.apply_drops(store, tool.drops(got), now=H.wall(store))
        assert done["on_no_page"] == [ref]
    after = _readers(store, work["id"])
    assert ref not in after["card"] and ref not in after["arguments"]
    assert ref not in after["own"]
    assert after["his_share"] == 0 and after["tally_his"] == 0
    #: Nothing deleted: the turn is in the store, one `page.unfiled` row says why.
    assert store.query("turns", where={"id": int(ref[1:])})
    assert any(r.get("ref") == ref for r in H.events(store, pages.EV_UNFILED))


def test_the_bar_replay_prints_one_line_per_n_and_never_reads_the_marks(store, tmp_path,
                                                                         capsys) -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import replay_932_bar as R
    finally:
        sys.path.remove(str(ROOT / "tools"))
    work = _page(store, "Work")
    a = _one_word_member(store, work, "My job moved me to nights.")
    b = _one_word_member(store, work, "This is going to work.")
    marked = tmp_path / "marked.jsonl"
    marked.write_text("\n".join(json.dumps(x) for x in [
        {"n": 1, "page": work["id"], "ref": a, "kind": "turn", "via": "matched",
         "member_text": "My job moved me to nights.", "context": "", "mark": "SECRET-M",
         "reason": "SECRET-R"},
        {"n": 2, "page": work["id"], "ref": b, "kind": "turn", "via": "matched",
         "member_text": "This is going to work.", "context": ["it is late"],
         "mark": "SECRET-M", "reason": "SECRET-R"}]))
    todo = R.lines(marked.read_text().splitlines())
    assert all("mark" not in x and "reason" not in x for x in todo)
    gw = Gateway(lambda req: {"pages": [{"page": work["id"], "words": "my job"}]}
                 if "job" in _row(req) else {"pages": []})
    t0 = time.monotonic()
    rows, got = asyncio.run(R.replay(store, gw, todo))
    per_call = (time.monotonic() - t0) * 1000.0 / max(1, got["calls"])
    assert rows == [{"n": 1, "kept": True, "pages_answered": [work["id"]]},
                    {"n": 2, "kept": False, "pages_answered": []}]
    assert not any("SECRET" in json.dumps(r.messages) for r in gw.requests)
    print(f"932 route, stub engine: {got['calls']} calls, {per_call:.1f} ms per call")
