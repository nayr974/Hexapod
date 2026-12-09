"""BRIEF 914 (projects P3; personality.md 6.1; design
`docs/research/projects-design-2026-12-09.md` section 4 and section 9 row 4;
decisions 143, 144, 385): a project finishes on its work, is felt by the
effort it took, and is told once.

Before: a staged project closed only by the existing ladder -- a `done` the
model claimed with a note that named a file closed it whatever its stages
held -- and the judgement that ticked its last stage left it open, unfelt and
untold. Now the tick of the last stage closes it when its page's work holds a
final section from that stage (checked on the `page.work` entries); a model's
`done` on a staged project is refused; finishing raises 370's satisfaction
sized by the effort (`projects.effort`), and leaves one finding on the goal
that is the telling: its note the offer, its substance the piece itself.

Each test reads only names that exist on the 913 code (new events are
spelled as strings here), so on it each fails on its own assertion, not at
import. No engine is reached: the step's and the judgement's answers are
handed to `apply_judge` directly.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import own_line
from brain.store import Store
from mind.common import read_state, write_state

from mind import goals, mood, pages, projects, residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_911_projects_a_staged_plan_and_a_work import (
    FOUR,
    SUBJECT,
    _page,
    _project_goal,
)

T0 = 1_800_000_000.0
DAY_S = 86400.0
MOVED = {"verdict": "not yet", "moved": True, "why": "a part is written, more to come"}
TICKED = {"verdict": "done", "moved": True, "why": "the stage's end is met"}
FINAL = ("The finished page. Anemones close into jelly knots at low tide; limpets "
         "clamp down and seal; hermit crabs hide in deeper pools.")
ARTEFACT_NOTE = "Wrote the finished page to field-guide.md"


def _store(tmp_path: Any, name: str) -> Any:
    return Store.open(tmp_path / f"{name}.db")


def _seed_mood(store: Any, now: float) -> None:
    write_state(store, mood.STATE, mood.fresh_state(now, alone=False), writer="test.914")


def _rows(store: Any, event: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": goals.LEDGER_SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == event]


def _every(store: Any, ident: str) -> dict:
    state = goals.load(store)
    got = [g for g in [*state["goals"], *state["archived"]] if g.get("id") == ident]
    assert got, ident
    return got[-1]


def _step(store: Any, page: dict, gid: str, k: int, verdict: dict, now: float,
          text: str = "") -> dict:
    entry = projects.write_work(store, page["id"], goal_id=gid, stage=k, what=f"stage {k + 1}",
                                added=text or f"Notes for stage {k + 1}, more of them.",
                                now=now)
    assert entry is not None
    pass_ = projects.prepare_judge(store, now, goal_id=gid, work_n=entry["n"])
    assert pass_ is not None
    return projects.apply_judge(store, now, verdict, pass_)


def _work_through(store: Any, n_stages: int, moved_per_stage: int, *, days: float,
                  final: str = FINAL) -> tuple[dict, dict, float]:
    """A project of `n_stages`, created `days` before its finish, each stage
    moved `moved_per_stage` times before the step that ticks it; the last
    tick's entry is `final`. Returns (goal, page, the finish's instant)."""
    page = _page(store, SUBJECT, T0)
    stages = [{"what": f"Write part {i + 1} of the field guide",
               "done_when": f"part {i + 1} is written out"} for i in range(n_stages)]
    goal = _project_goal(store, SUBJECT, T0, stages=stages)
    t = T0 + days * DAY_S
    for k in range(n_stages):
        for _ in range(moved_per_stage):
            t += 60.0
            _step(store, page, goal["id"], k, MOVED, t)
        t += 60.0
        _step(store, page, goal["id"], k, TICKED, t,
              text=final if k == n_stages - 1 else "")
    return goal, page, t


def _close_by_model(store: Any, gid: str, now: float) -> dict:
    state = goals.load(store)
    goal = goals.find(state, gid)
    assert goal is not None
    out = goals.apply_update(state, goal, {"status": "done", "progress_note": ARTEFACT_NOTE},
                             now=now)
    goals.save(store, state, now=now)
    return out


def test_a_project_with_an_unfinished_stage_cannot_close(tmp_path):
    with _store(tmp_path, "unfinished") as store:
        page = _page(store, SUBJECT, T0)
        goal = _project_goal(store, SUBJECT, T0, stages=FOUR)
        _step(store, page, goal["id"], 0, TICKED, T0 + 60, text=FINAL)
        assert goals.names_artefact(ARTEFACT_NOTE)
        out = _close_by_model(store, goal["id"], T0 + 120)
        # RED on 913: the note names a file, so the ladder closed it.
        assert _every(store, goal["id"])["status"] == goals.ACTIVE, out
        assert "stage 2 of 4" in str(out.get("project_refused"))


def test_all_stages_done_with_no_final_section_cannot_close(tmp_path):
    with _store(tmp_path, "no-final") as store:
        page = _page(store, SUBJECT, T0)
        goal = _project_goal(store, SUBJECT, T0, stages=FOUR)
        for k in range(3):
            _step(store, page, goal["id"], k, TICKED, T0 + 60 * (k + 1))
        entry = projects.write_work(store, page["id"], goal_id=goal["id"], stage=3,
                                    what="stage 4", added=FINAL, now=T0 + 300)
        pass_ = projects.prepare_judge(store, T0 + 300, goal_id=goal["id"],
                                       work_n=entry["n"])
        # The final section is withdrawn before the judgement lands (a later
        # revision that left nothing live): the stage ticks on its judgement,
        # but the work no longer holds a final section.
        held = pages.load_page(store, page["id"])
        for w in held["work"]:
            if w["n"] == entry["n"]:
                w["superseded_by"] = entry["n"] + 1
        pages.save_page(store, held, now=T0 + 301)
        got = projects.apply_judge(store, T0 + 302, TICKED, pass_)
        assert got["judged"] is True
        assert projects.current(_every(store, goal["id"])) is None
        refused = _rows(store, "goals.project.close_refused")
        # RED on 913: the tick left it open, but said nothing of why.
        assert [r["goal"] for r in refused] == [goal["id"]], refused
        assert "final section" in refused[0]["why"]
        assert _every(store, goal["id"])["status"] == goals.ACTIVE
        assert _close_by_model(store, goal["id"], T0 + 400)["project_refused"]
        assert _every(store, goal["id"])["status"] == goals.ACTIVE
        assert not _rows(store, "goals.project.done")


def test_with_a_final_section_it_closes_and_a_done_row_names_the_piece(tmp_path):
    with _store(tmp_path, "closes") as store:
        _seed_mood(store, T0)
        goal, page, t = _work_through(store, 4, 0, days=1.0)
        done = _rows(store, "goals.project.done")
        # RED on 913: the last tick left the project open, with no row.
        assert len(done) == 1, done
        held = pages.load_page(store, page["id"])
        final = [w for w in projects.work_of(held, goal["id"]) if w["added"] == FINAL]
        assert done[0]["piece"]["work"] == final[-1]["n"]
        assert done[0]["status"] == goals.DONE and done[0]["page"] == page["id"]
        closed = _every(store, goal["id"])
        assert closed["status"] == goals.DONE
        assert goals.find(goals.load(store), goal["id"]) is None, "archived"
        view = projects.goal_view(closed)["project"]
        assert (view.get("finished") or {}).get("piece") == FINAL
        recall = getattr(projects, "recall_lines", lambda *_: [])
        assert any(FINAL in line for line in recall(store, held))


def test_a_longer_project_is_felt_more_than_a_short_one(tmp_path):
    felt = {}
    for name, (n, moved, days) in {"short": (3, 0, 0.1), "long": (7, 2, 9.0)}.items():
        with _store(tmp_path, name) as store:
            _seed_mood(store, T0)
            _goal, _page_row, t = _work_through(store, n, moved, days=days)
            held = (read_state(store, mood.STATE) or {}).get(mood.SATISFACTION_FIELD) or {}
            felt[name] = (mood.satisfaction_now(held, t) if held else 0.0,
                          ((read_state(store, mood.STATE) or {}).get("episodes") or {}))
    # RED on 913: neither close raised any satisfaction (0.0 and 0.0).
    assert felt["long"][0] > felt["short"][0] > 0.0, felt
    assert felt["long"][0] <= mood.SATISFACTION_AT
    # The mood's word is the affect's own (370's done emote), not a new one.
    assert set(felt["long"][1]) <= set(mood.EMOTION_TAGS)
    assert "excited" in felt["long"][1]


def test_the_telling_is_offered_once_and_his_yes_brings_the_text(tmp_path):
    with _store(tmp_path, "telling") as store:
        _seed_mood(store, T0)
        goal, _page_row, t = _work_through(store, 3, 1, days=1.0)
        items = [i for i in goals.untold_finding_items(store, now=t)
                 if goals.goal_of_key(i.store_key) == goal["id"]]
        # RED on 913: nothing offered the finished piece.
        assert len(items) == 1, items
        item = items[0]
        assert item.until_told, "kept until told"
        note = residents.note_for_key(store, item.store_key)
        assert "I finished" in note and "want to hear it" in note and FINAL not in note
        # Weighted by the feeling while it stands, not by a quota.
        later = goals.untold_finding_items(store, now=t + 8 * 3600.0)
        assert item.value > later[0].value
        substance = goals.finding_substance(store, item.store_key)
        assert substance["texts"] == [FINAL]
        carried = own_line.render({"said": note, "at": t, "finding": substance})
        assert FINAL in carried
        assert goals.told(store, item.store_key, now=t + 60, said=note) is not None
        assert goals.told(store, item.store_key, now=t + 120, said=note) is None
        assert not [i for i in goals.untold_finding_items(store, now=t + 180)
                    if goals.goal_of_key(i.store_key) == goal["id"]]


@pytest.mark.parametrize("kind,note,closes", [
    ("practice", "", True),
    ("project", ARTEFACT_NOTE, True),
    ("project", "Made real progress on it", False),
])
def test_an_ordinary_goals_close_is_unchanged(tmp_path, kind, note, closes):
    with _store(tmp_path, "ordinary") as store:
        state = goals.load(store)
        goal = goals.mint(state, title="Keep a list of shore birds", now=T0, kind=kind,
                          origin="self", motivation="I like them", next_step="Write one")
        out = goals.apply_update(state, goal, {"status": "done", "progress_note": note},
                                 now=T0 + 60)
        assert out["status"] == (goals.DONE if closes else goals.ACTIVE)
        assert out["artefact_refused"] is (not closes)
        assert "project_refused" not in out
