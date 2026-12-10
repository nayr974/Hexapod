"""Projects, landing P1: a goal of kind `project` with a staged plan and a work.

BRIEF 911 (decision 385; amended by decision 386), design
`docs/research/projects-design-2026-12-09.md` sections 2, 3 and 9. His words:
"Self-fulfillment. Creative pieces, learning, researching something it's
personally interested in"; "Projects should be accomplishments that have taken
time and effort"; and (386) "there should be a increasing friction the more
projects it has so effectively it only ever carries 1-5".

(a) THE PLAN. A goal of kind `project` that grew from the robot's OWN grounds
(origin `self`, or a citation that is not one of his turns: a project about his
errands is not self-started) is STARTED by one Tier A JSON call (`prepare_plan`
/ `apply_plan`) that writes 3 to 7 ordered stages, each `{what, done_when}`.
A stage that needs hands is refused as a step is (482, `goals.needs_hands`);
a plan left with fewer than three real stages is not a project and the goal
stays an ordinary goal (`PLAN_TRIED_FIELD` says why; it is not asked again).
STARTING TAKES MORE WANT THE MORE PROJECTS ARE HELD (386, `start_check`): a
weight on the start pressure, never a refusal by count.

(b) THE WORK lives on the subject's PAGE as its own field (`page["work"]`, the
shape of `page["position"]`, 762) with its own ledger event (`page.work`):
each step writes ONE entry (the stage, what was added, its sources); a
revision supersedes the stage's last entry (`superseded_by`), nothing is
deleted. The card, the digest and the vectors never read it.

(c) THE STEP (`prepare_step` / `apply_step`, or the reading pass for a stage
that looks something up) works the CURRENT stage; then ONE judgement
(`prepare_judge` / `apply_judge`) against that stage's `done_when` on what the
work for it now holds: `done` ticks it, `not yet` leaves it, `replan` keeps
the old plan whole in `PLAN_LOG_FIELD` and the next step rewrites the stages
still to do (`prepare_plan` with the reason), the done ones kept ahead.
Progress is the count of stages done (`progress`), never a number the model
sets.

(d) MOMENTUM (BRIEF 913, P2): each step leaves its verdict on the goal
(`goals.MOMENTUM_FIELD`): MOVED when the judgement found the work it wrote
moved the stage (`moved`) or ticked it (`done`); DRY when it wrote nothing,
a reading went looking and found nothing (which also rests it by 621's
`FRUITLESS_AT_FIELD`), or it was judged no further on (`not yet` without
`moved`, or `replan`). `goals.drive` prices it; the weights sit there. A step a
voice turn cancelled, or a judgement that never answered, leaves it as it was.

(e) FINISHING (BRIEF 914, P3; decisions 143, 144, 385). A project is done
only when every stage is done AND its page's work holds the finished piece: a
final section (a live `page.work` entry) written by a step of the LAST stage
(`close_refusal`, `final_piece`), checked here on the work, never on a note.
The judgement that ticks the last stage closes it (`_judged`); a `done` the
model claims on a staged project is refused with one row
(`goals.apply_update`, `goals.project.close_refused`). Finishing raises 370's
satisfaction (`mood.satisfy`) sized by the effort the work took (`effort`:
stages worked, steps that moved it, days it spanned; one weight,
`EFFORT_HALF`), writes the piece to `mind.made` once, and leaves ONE finding
on the goal that is the telling: kept until told, its want weighted by that
feeling while it stands (`goals.finding_want`), its note the offer and its
substance the piece itself, told once (`goals.told`).

(f) HE HANDS IT ONE (BRIEF 915, P4; decision 385: "he may still hand it
one"). `hand`, called by the reply tool `start_project` on his own voice or
web turn, mints a goal of kind `project`, origin `ryan`, citing his turn and
carrying `goals.HANDED_FIELD`; makes or finds its subject's page; and queues
the plan call (`goals.plan_owed_him`: the step want of his answer, and
`route` answers `PLAN_NAME`). `own_grown` does not apply to it, and his word
outweighs 386's friction on starting (`start_check` answers go whatever the
number held); planned, it is held like any other and counts toward the
friction. One `goals.project.handed` row. Its plan, once written, is ONE
finding on the goal (`goals.PLANNED_FINDING_FIELD`): its stages, told once.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import goals, interests, pages
from .common import StoreLike, append_ledger, epoch, iso, row_writer, truncate

log = logging.getLogger("mind.projects")

WRITER = "mind.projects"
KIND = "project"

#: The goal's fields.
STAGES_FIELD = "stages"
#: Every plan a replan replaced, whole, with its reason: `[{at, why, stages}]`.
#: Not capped: no stage is silently dropped (brief (c)).
PLAN_LOG_FIELD = "plan_log"
#: A start that wrote no plan: `{at, why}`. The goal stays an ordinary goal.
PLAN_TRIED_FIELD = "plan_tried"
#: A replan the judgement asked for, waiting on the next step: `{at, why, stage}`.
REPLAN_FIELD = "replan"
#: The last start the friction held: `{at, held, want, bar}`, so the row is
#: written once per number held, not at every mull.
START_HELD_FIELD = "start_held"
#: The page's field and its ledger event (`pages.EV_WORK`).
WORK_FIELD = "work"
EV_WORK = pages.EV_WORK

#: A stage's states.
OPEN = "open"
DONE = "done"

#: The judgement's three answers.
J_DONE = "done"
J_NOT_YET = "not yet"
J_REPLAN = "replan"
VERDICTS: tuple[str, ...] = (J_DONE, J_NOT_YET, J_REPLAN)

#: The ledger rows (source `goals.LEDGER_SOURCE`).
EVENT_PLANNED = "goals.project.planned"
EVENT_PLAN_REFUSED = "goals.project.plan_refused"
EVENT_START_HELD = "goals.project.start_held"
EVENT_JUDGED = "goals.project.judged"
#: BRIEF 914: the close, naming the piece; a close refused on the work.
EVENT_DONE = "goals.project.done"
EVENT_CLOSE_REFUSED = "goals.project.close_refused"
#: BRIEF 914: the close on the goal: `{page, n, at, chars, effort}`.
FINISHED_FIELD = "finished"
#: BRIEF 914: how many judged steps moved its work (`moved_by`), all told.
MOVED_STEPS_FIELD = "moved_steps"

#: The three passes, each under its own name in the reflective harness.
PLAN_NAME = "project_plan"
STEP_NAME = "project_step"
JUDGE_NAME = "project_judge"

#: Brief (a): "3 to 7 ordered stages". The only bound on a plan's shape.
PLAN_MIN = 3
PLAN_MAX = 7
STAGE_CHARS = 200
#: A `done_when` is a checkable SENTENCE: at least this many words.
DONE_WHEN_WORDS = 3
REASON_CHARS = 300
WORK_CHARS = 1500
SOURCES_MAX = 6
SOURCE_CHARS = 200
#: How many of the stage's live entries the step and the judge are shown.
WORK_SHOWN = 4

#: **THE PLAN CALL'S TOKEN CAP, SIZED FROM ITS OUTPUT (907/909's lesson).** The
#: largest legal plan is 7 stages, each a `what` and a `done_when` of up to
#: `STAGE_CHARS` (200) characters: about 50 tokens each, plus ~15 of JSON keys
#: and quoting, so ~115 a stage and ~805 for seven; the `thought` adds ~60.
#: ~865 at the very most, and 1400 leaves ~60% headroom so a full plan is
#: never cut at `finish_reason: "length"` (a cut reply is `BadJson`, an
#: UNREACHABLE attempt: no plan written, the start asked again).
PLAN_MAX_TOKENS = 1400
#: Tier A decodes ~23 tok/s (design 3): 1400 tokens is ~61 s; 90 s is the
#: budget around the whole pass.
PLAN_TIMEOUT_S = 90.0
#: The step's added text is at most `WORK_CHARS` (~375 tokens) with its
#: thought and sources; the judgement is a word and a reason.
STEP_MAX_TOKENS = 900
JUDGE_MAX_TOKENS = 300
STEP_TIMEOUT_S = goals.STEP_TIMEOUT_S
PLAN_TIER = "a"
STEP_TIER = "b"
PRIORITY = goals.STEP_PRIORITY

# ---------------------------------------------------------- 386: the friction

#: **DECISION 386: STARTING A PROJECT TAKES MORE WANT THE MORE ARE HELD.** A
#: start's want is the held-want weight every mull term carries
#: (`brain.mind_loop.inner_life.VALUE_PER_HELD`, 12.0), and it GROWS while the
#: project waits to start: `START_WANT x (1 + days waited)` -- pressure, the
#: house shape, not a timer. The bar it must clear is the mull's own bar
#: (`START_BAR`, 11.0: one held want on an idle robot clears it) times
#: `friction(n)` for n projects already ACTIVE:
#:
#:     friction(n) = 1 + (n / 2) ** 3
#:     n:        0     1      2     3      4     5      6
#:     friction: 1.00  1.125  2.00  4.375  9.00  16.63  28.00
#:     bar:      11.0  12.4   22.0  48.1   99.0  182.9  308.0
#:     waits:    0 d   0.03 d 0.8 d 3.0 d  7.3 d 14.2 d 24.7 d
#:
#: Easy at none (and one), real at two or three, very hard by five: a sixth
#: waits past the 14-day pause of an untouched goal. A paused, done or
#: abandoned project is not held, so finishing one lowers the bar at once.
#: NO COUNT REFUSES BY ITSELF: any n is cleared by a want high enough.
START_WANT = 12.0
START_BAR = 11.0
FRICTION_HALF = 2.0
FRICTION_POWER = 3.0


def friction(held: int) -> float:
    """386's weight on the start bar for `held` active projects. Pure."""
    return 1.0 + (max(0, int(held)) / FRICTION_HALF) ** FRICTION_POWER


def start_bar(held: int) -> float:
    return START_BAR * friction(held)


def start_want(goal: Mapping[str, Any], now: float) -> float:
    """The want a waiting project's start carries now. Pure."""
    at = epoch(goal.get("created"))
    waited_d = 0.0 if at is None else max(0.0, (float(now) - at) / 86400.0)
    return START_WANT * (1.0 + waited_d)


def may_start(want: float, held: int) -> bool:
    return float(want) >= start_bar(held) and not math.isnan(float(want))


# ------------------------------------------------------------- what a goal is


def stages_of(goal: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    raw = (goal or {}).get(STAGES_FIELD)
    return [dict(s) for s in (raw or ()) if isinstance(s, Mapping)]


def is_project(goal: Mapping[str, Any] | None) -> bool:
    """A goal of kind `project` that carries a plan. Pure."""
    return (isinstance(goal, Mapping) and str(goal.get("kind") or "") == KIND
            and len(stages_of(goal)) >= PLAN_MIN)


def own_grown(goal: Mapping[str, Any]) -> bool:
    """Did it grow from the robot's own grounds (385's third answer)? Its own
    origin, or a citation that is not one of his turns. Pure."""
    if str(goal.get("origin") or "") == "self" or goals.is_enrichment(goal):
        return True
    if isinstance(goal.get(goals.PROMOTED_FIELD), Mapping):
        #: BRIEF 916 (c): taken up as its own project on an offer of its own
        #: grounds (`goals.offer_verdict` held it to this test first).
        return True
    kinds = {str(f.get("kind") or "") for f in (goal.get(goals.FROM_FIELD) or ())
             if isinstance(f, Mapping)}
    return bool(kinds - {goals.CITE_TURN, ""})


def handed(goal: Mapping[str, Any] | None) -> bool:
    """BRIEF 915: did he hand it this project (`goals.HANDED_FIELD`)? Pure."""
    return isinstance(goal, Mapping) and isinstance(goal.get(goals.HANDED_FIELD), Mapping)


def needs_plan(goal: Mapping[str, Any] | None) -> bool:
    """A project not yet started: kind `project`, active, its own (or one he
    handed it, 915), no plan and no start that wrote none. Pure."""
    return (isinstance(goal, Mapping) and str(goal.get("kind") or "") == KIND
            and str(goal.get("status") or goals.ACTIVE) == goals.ACTIVE
            and not stages_of(goal) and not goal.get(PLAN_TRIED_FIELD)
            and (own_grown(goal) or handed(goal)))


def needs_replan(goal: Mapping[str, Any] | None) -> bool:
    return is_project(goal) and isinstance((goal or {}).get(REPLAN_FIELD), Mapping)


def active_projects(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [g for g in (state.get("goals") or ())
            if is_project(g) and str(g.get("status") or goals.ACTIVE) == goals.ACTIVE]


def start_check(state: Mapping[str, Any], goal: Mapping[str, Any], now: float
                ) -> dict[str, Any]:
    """386: may this project start now? `{go, want, bar, friction, held}`. Pure."""
    held = len([g for g in active_projects(state) if g.get("id") != goal.get("id")])
    want = start_want(goal, now)
    #: BRIEF 915: HIS WORD OUTWEIGHS THE FRICTION: a project he handed it
    #: starts whatever the number held (and then counts toward it).
    return {"go": handed(goal) or may_start(want, held), "want": round(want, 3),
            "bar": round(start_bar(held), 3), "friction": round(friction(held), 3),
            "held": held, "handed": handed(goal)}


def current(goal: Mapping[str, Any] | None) -> tuple[int, dict[str, Any]] | None:
    """The first stage not done, with its index, or None. Pure."""
    for i, s in enumerate(stages_of(goal)):
        if str(s.get("state") or OPEN) != DONE:
            return i, s
    return None


def progress(goal: Mapping[str, Any] | None) -> int:
    """Brief (c): the count of stages done. Pure."""
    return sum(1 for s in stages_of(goal) if str(s.get("state") or OPEN) == DONE)


def _sync_progress(goal: dict[str, Any]) -> None:
    """The goal's `progress` and `next_step`, derived from the stages."""
    stages = stages_of(goal)
    if stages:
        goal["progress"] = round(progress(goal) / len(stages), 3)
    cur = current(goal)
    if cur is not None:
        goal["next_step"] = cur[1]["what"]


# -------------------------------------------------------------- (a) the plan


def stage_refusal(stage: object) -> str:
    """Why this stage is not a real one, or "". Pure."""
    if not isinstance(stage, Mapping):
        return "not a stage"
    what = " ".join(str(stage.get("what") or "").split())
    done_when = " ".join(str(stage.get("done_when") or "").split())
    if not what:
        return "no what"
    if len(done_when.split()) < DONE_WHEN_WORDS:
        return "no checkable done_when"
    if goals.needs_hands(what):
        return "needs hands"
    return ""


def plan_stages(raw: object) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The model's stages, each refused stage set apart with its reason:
    `(kept, refused)`. Pure."""
    kept: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    for s in (raw if isinstance(raw, list) else ()):
        why = stage_refusal(s)
        if why:
            refused.append({"stage": dict(s) if isinstance(s, Mapping) else str(s),
                            "why": why})
            continue
        kept.append({"what": truncate(" ".join(str(s["what"]).split()), STAGE_CHARS),
                     "done_when": truncate(" ".join(str(s["done_when"]).split()),
                                           STAGE_CHARS),
                     "state": OPEN})
    return kept, refused


PLAN_SYSTEM = (
    "You are starting a project of your OWN: real work over several sittings "
    "that ends in something you made or worked out and would be proud to share. "
    "It grows from what YOU are interested in, like and wonder about, shown "
    "first. Write its plan: 3 to 7 ordered stages. Each stage is "
    "{what, done_when}: `what` is one piece of the work you can do yourself ("
    + goals.OWN_CAN_DO + ", think it through, write a section); `done_when` is "
    "ONE checkable sentence saying what will exist when the stage is done "
    "(\"three sources compared on cost and noise\", \"the poem's two verses "
    "drafted\"). " + goals.CANNOT_DO[0].upper() + goals.CANNOT_DO[1:] + ": a stage "
    "that needs hands is refused. Never a stage of waiting or of asking Ryan. "
    "Fewer than three real stages is not a project. Return bare JSON."
)
PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["thought", "stages"],
    "properties": {
        "thought": {"type": "string"},
        "stages": {"type": "array", "maxItems": PLAN_MAX,
                   "items": {"type": "object", "additionalProperties": False,
                             "required": ["what", "done_when"],
                             "properties": {"what": {"type": "string"},
                                            "done_when": {"type": "string"}}}},
    },
}


@dataclass
class PlanPass:
    """The plan call's request, in the reflective harness's shape (Tier A)."""

    system: str
    user: str
    goal_id: str
    by: str = ""
    replan: bool = False
    kept: list[dict[str, Any]] = field(default_factory=list)
    schema: dict[str, Any] = field(default_factory=lambda: dict(PLAN_SCHEMA))
    max_tokens: int = PLAN_MAX_TOKENS
    timeout_s: float = PLAN_TIMEOUT_S
    tier: str = PLAN_TIER
    priority: int = PRIORITY


def work_page(store: StoreLike | None, goal: Mapping[str, Any]) -> dict[str, Any] | None:
    """The page of the project's subject (its `subject`, else its interest),
    whether or not its card is written; None when none answers or it is
    forgotten. Never raises."""
    if store is None:
        return None
    about = goals.goal_subject(goal) or " ".join(
        str(goal.get(goals.INTEREST_FIELD) or "").split())
    if not about:
        return None
    try:
        page = pages.lookup(store, about)
    except Exception:  # noqa: BLE001 - no page is no project
        log.warning("projects: the page could not be read", exc_info=True)
        return None
    if page is None or page.get("forgotten") or page.get("merged_into"):
        return None
    return page


def own_lines(store: StoreLike, page: Mapping[str, Any]) -> list[str]:
    """What it is interested in, likes and wonders about on the subject: its
    interest and tastes there (`position.care_lines`) and its open questions
    that carry the subject's words. Reads only; never raises."""
    from . import curiosity
    from . import position as _position

    out = list(_position.care_lines(store, page))
    try:
        words = curiosity.keywords(str(page.get("name") or page.get("id") or ""))
        for _key, row in curiosity.open_rows(store):
            q = " ".join(str(row.get("question") or "").split())
            if q and words and curiosity.containment(
                    words, curiosity.keywords(q)) >= 0.5:
                out.append(f"I wonder: {q}")
            if len(out) >= 8:
                break
    except Exception:  # noqa: BLE001 - no question read is no line
        log.warning("projects: the open questions could not be read", exc_info=True)
    return out


def _stage_lines(stages: Sequence[Mapping[str, Any]]) -> list[str]:
    return [f"{i + 1}. [{s.get('state') or OPEN}] {s.get('what')} "
            f"(done when: {s.get('done_when')})" for i, s in enumerate(stages)]


def prepare_plan(store: StoreLike, now: float, *, goal_id: str, by: str = ""
                 ) -> PlanPass | None:
    """The start's (or a replan's) plan call, or None when the goal is not
    one to plan."""
    del now
    goal = goals.find(goals.load(store), goal_id)
    if goal is None:
        return None
    replan = needs_replan(goal)
    if not replan and not needs_plan(goal):
        return None
    page = work_page(store, goal)
    if page is None and not replan:
        return PlanPass(system="", user="", goal_id=str(goal["id"]), by=by)
    from .becoming import persona_note

    lines: list[str] = []
    own = own_lines(store, page) if page is not None else []
    lines += ["What you are interested in, like and wonder about here:",
              *(own or ["(nothing written yet)"])]
    lines.append(f"The project: {goal.get('title')}")
    if goal.get("motivation"):
        lines.append(f"Why it drew you: {goal.get('motivation')}")
    if page is not None:
        from . import page_cards

        card = page_cards.render_card(page)
        if card:
            lines += ["What your page on it already holds:", *(f"  {c}" for c in card)]
    kept: list[dict[str, Any]] = []
    if replan:
        stages = stages_of(goal)
        kept = [s for s in stages if str(s.get("state") or OPEN) == DONE]
        why = (goal.get(REPLAN_FIELD) or {}).get("why")
        lines += ["Your plan so far:", *_stage_lines(stages),
                  f"You decided to replan it because: {why}",
                  f"The {len(kept)} done stage(s) are kept ahead of the new ones. "
                  "Write ONLY the stages still to do, so that the whole plan "
                  f"is {PLAN_MIN} to {PLAN_MAX} stages."]
    return PlanPass(system="\n".join([persona_note(), PLAN_SYSTEM]),
                    user="\n".join(lines), goal_id=str(goal["id"]), by=by,
                    replan=replan, kept=kept)


@row_writer
def _write_plan(store: StoreLike, goal_id: str, *, now: float,
                stages: list[dict[str, Any]] | None, why: str, replan: bool
                ) -> dict[str, Any] | None:
    """Put the plan on the goal (or, with none, the start's failure)."""
    state = goals.load(store)
    goal = goals.find(state, goal_id)
    if goal is None:
        return None
    if replan:
        if stages is not None:
            log_ = [dict(x) for x in (goal.get(PLAN_LOG_FIELD) or ()) if isinstance(x, Mapping)]
            log_.append({"at": iso(now), "why": str((goal.get(REPLAN_FIELD) or {}).get("why")
                                                     or ""),
                         STAGES_FIELD: stages_of(goal)})
            goal[PLAN_LOG_FIELD] = log_
            goal[STAGES_FIELD] = stages
        #: A replan that wrote no real plan keeps the plan it had; the ask is spent.
        goal[REPLAN_FIELD] = None
    elif stages is not None:
        goal[STAGES_FIELD] = stages
        goal[START_HELD_FIELD] = None
        goal["planned_at"] = iso(now)
        if handed(goal):
            _plan_telling(goal, stages, now=now)
    else:
        goal[PLAN_TRIED_FIELD] = {"at": iso(now), "why": why}
    _sync_progress(goal)
    _stamp_step(state, goal, now=now)
    goals.save(store, state, now=now)
    return dict(goal)


def _plan_telling(goal: dict[str, Any], stages: Sequence[Mapping[str, Any]], *,
                  now: float) -> None:
    """BRIEF 915: a handed project's plan is ONE finding on its goal, its
    stages in order, kept until told and told once by the findings' path.
    Mutates; the caller saves."""
    n = int(goal.get("findings_n") or 0) + 1
    goal["findings_n"] = n
    text = "; ".join(f"{i + 1}. {s.get('what')}" for i, s in enumerate(stages))
    goal[goals.FINDINGS_FIELD] = goals.kept_findings([
        *(goal.get(goals.FINDINGS_FIELD) or []),
        {"n": n, "at": iso(now), "text": text,
         goals.FINDING_NAME_FIELD: truncate(f"my plan for {goal.get('title')}", 120),
         goals.PLANNED_FINDING_FIELD: len(stages), goals.SOURCES_FIELD: [], "by": WRITER}])


def apply_plan(store: StoreLike, now: float, reply: Mapping[str, Any] | None,
               pass_: PlanPass) -> dict[str, Any]:
    """The plan's answer: 3 to 7 real stages make the goal a project (or
    rewrite a replanned one); fewer leave it an ordinary goal, the reason on
    the goal and on one `goals.project.plan_refused` row."""
    if not pass_.system:
        kept, refused, why = [], [], "no page for its subject"
    elif not isinstance(reply, Mapping):
        kept, refused, why = [], [], "no answer"
    else:
        kept, refused = plan_stages(reply.get("stages"))
        kept = [*pass_.kept, *kept]
        why = ("" if PLAN_MIN <= len(kept) <= PLAN_MAX else
               f"{len(kept)} real stage(s), not {PLAN_MIN} to {PLAN_MAX}")
    stages = kept if not why else None
    goal = _write_plan(store, pass_.goal_id, now=now, stages=stages, why=why,
                       replan=pass_.replan)
    row = {"at": round(float(now), 3), "ts": iso(now), "goal": pass_.goal_id,
           "by": pass_.by, "replan": pass_.replan, "refused_stages": refused}
    if stages is not None:
        goals._row(store, EVENT_PLANNED, {**row, STAGES_FIELD: stages})
        return {"advanced": True, "planned": True, "goal": pass_.goal_id,
                "stages": len(stages), "replan": pass_.replan}
    goals._row(store, EVENT_PLAN_REFUSED, {**row, "why": why})
    return {"advanced": False, "planned": False, "goal": pass_.goal_id,
            "refused": why, "replan": pass_.replan, "kept": goal is not None}


@row_writer
def note_start_held(store: StoreLike, goal_id: str, check: Mapping[str, Any], *,
                    now: float) -> bool:
    """386: the friction held this start. Stamped on the goal; True when the
    number held changed since the last stamp (the caller writes the row)."""
    state = goals.load(store)
    goal = goals.find(state, goal_id)
    if goal is None:
        return False
    was = goal.get(START_HELD_FIELD) if isinstance(goal.get(START_HELD_FIELD), Mapping) else {}
    if was and int(was.get("held", -1)) == int(check["held"]):
        return False
    goal[START_HELD_FIELD] = {"at": iso(now), "held": int(check["held"]),
                              "want": check["want"], "bar": check["bar"]}
    goals.save(store, state, now=now)
    return True


def route(store: StoreLike, goal_id: str, now: float) -> str:
    """Which pass a goal step on this goal is: `PLAN_NAME` (a start the
    friction lets through, or a replan), `STEP_NAME` (a project's stage), or
    "" (the ordinary goal step). A start the friction holds writes ONE
    `goals.project.start_held` row per number held, naming the friction and
    the number held, and is the ordinary step. Never raises."""
    try:
        state = goals.load(store)
        goal = goals.find(state, goal_id) if goal_id else None
        if goal is None:
            return ""
        if is_project(goal):
            if str(goal.get("status") or goals.ACTIVE) not in goals.OPEN_STATUSES:
                return ""
            return PLAN_NAME if needs_replan(goal) else (
                STEP_NAME if current(goal) is not None else "")
        if not needs_plan(goal) or work_page(store, goal) is None:
            #: A project's work lives on its subject's page: with no page
            #: answering, it is the ordinary goal (asked again next step).
            return ""
        check = start_check(state, goal, now)
        if check["go"]:
            return PLAN_NAME
        if note_start_held(store, str(goal["id"]), check, now=now):
            goals._row(store, EVENT_START_HELD, {
                "at": round(float(now), 3), "ts": iso(now), "goal": str(goal["id"]),
                "why": (f"friction {check['friction']:g} on {check['held']} project(s) "
                        f"held: want {check['want']:g} under bar {check['bar']:g}"),
                **{k: check[k] for k in ("held", "friction", "want", "bar")}})
        return ""
    except Exception:  # noqa: BLE001 - an unread route is the ordinary step
        log.warning("projects: the route could not be read", exc_info=True)
        return ""


# ----------------------------------------------------- (f) he hands it one

EVENT_HANDED = "goals.project.handed"
#: The by-line of the tool that hands it one (`brain.tools.memory`).
BY_TOOL = "start_project"
SUBJECT_CHARS = 120
WORDS_CHARS = 300
HANDED_TITLE = "a project on {subject}"
#: `hand`'s outcomes.
HAND_STARTED = "started"
HAND_JOINED = "joined"
HAND_REFUSED = "refused"


def _same_subject(goal: Mapping[str, Any], subject: str) -> bool:
    return interests.slug(goals.goal_subject(goal)) == interests.slug(subject)


@interests.one_writer
def _subject_entry(store: StoreLike, subject: str, *, ref: str, now: float,
                   standing: str = pages.TOLD) -> tuple[str, str]:
    """The interest entry the subject's page is, found or minted (heard from
    him: `pages.TOLD`): `(id, "")`, or `("", why)` when refused."""
    state = interests.load(store)
    entry = pages.resolve_entry(state, subject=subject)
    if entry is not None:
        return str(entry.get(interests.ID_FIELD) or ""), ""
    why = pages.mint_refusal(store, subject, kind=interests.KIND_SUBJECT,
                             standing=standing)
    made = None if why else pages.mint(store, state, subject, kind=interests.KIND_SUBJECT,
                                       ref=ref, now=now, standing=standing)
    if made is None:
        return "", why or "no page could be made for it"
    interests.save(store, state, now=now)
    return str(made.get(interests.ID_FIELD) or ""), ""


@interests.one_writer
def subject_page(store: StoreLike, subject: str, *, ref: str, now: float,
                 standing: str = pages.TOLD) -> tuple[dict[str, Any] | None, str]:
    """BRIEF 915: the subject's page, made or found: `(page, "")`, or
    `(None, why)`. BRIEF 551: it saves the interests row (`_subject_entry`)
    and the page row (`save_page`), so both are `interests.one_writer`s: a
    compare-and-set in a guarded run, re-run from its read when either row
    moved (the re-run finds what the first run made)."""
    found = pages.lookup(store, subject)
    if found is not None and not found.get("forgotten") and not found.get("merged_into"):
        return found, ""
    #: BRIEF 916: a project of its own mints its page as a subject it set out
    #: to find out about or make (`pages.FOUND`), never as his word.
    pid, why = _subject_entry(store, subject, ref=ref, now=now, standing=standing)
    if not pid:
        return None, why
    page = pages.lookup(store, subject)
    if page is None:
        pages.save_page(store, pages.empty_page(pid, name=subject), now=now)
        page = pages.lookup(store, subject)
    if page is None or page.get("forgotten") or page.get("merged_into"):
        return None, "its page could not be read"
    return page, ""


@row_writer
def _mint_handed(store: StoreLike, *, subject: str, his_words: str, turn: int | None,
                 said: str, run_id: str, now: float) -> tuple[str, dict[str, Any] | None]:
    """The goal he hands it, minted (or the open project on the same subject,
    marked his), on the goals row."""
    state = goals.load(store)
    mark = {"turn": turn, "his_words": his_words, "at": iso(now), "run_id": run_id}
    for goal in state.get("goals") or ():
        if (str(goal.get("kind") or "") == KIND and _same_subject(goal, subject)
                and str(goal.get("status") or goals.ACTIVE) in goals.OPEN_STATUSES):
            if not handed(goal):
                goal[goals.HANDED_FIELD] = mark
                goals.save(store, state, now=now)
            return HAND_JOINED, dict(goal)
    goal = goals.mint(state, title=HANDED_TITLE.format(subject=subject), now=now,
                      kind=KIND, origin="ryan",
                      motivation=f'he handed it to me: "{his_words}"')
    if goal is None:
        return HAND_REFUSED, None
    goal[goals.SUBJECT_FIELD] = subject
    if turn is not None:
        goal[goals.FROM_FIELD] = [{"kind": goals.CITE_TURN, "ref": turn,
                                   "text": truncate(said, WORDS_CHARS)}]
        goal[goals.CITES_FIELD] = [f"{goals.CITE_PREFIX[goals.CITE_TURN]}{turn}"]
    goal[goals.HANDED_FIELD] = mark
    goals.save(store, state, now=now)
    return HAND_STARTED, dict(goal)


def hand(store: StoreLike, *, subject: object, his_words: object, turn: int | None,
         said: object = "", run_id: str = "", now: float) -> dict[str, Any]:
    """BRIEF 915: he hands it `subject` as a project, on his turn `turn`
    (`his_words` already checked to be in it). Makes or finds the subject's
    page, mints the goal grounded in his turn, and queues its plan call; ONE
    `goals.project.handed` row. `{status, goal, page, title, held}` or
    `{status: refused, why}`."""
    about = truncate(" ".join(str(subject or "").split()), SUBJECT_CHARS)
    words = truncate(" ".join(str(his_words or "").split()), WORDS_CHARS)
    if not about:
        return {"status": HAND_REFUSED, "why": "no subject"}
    if goals.about_self({"title": about}):
        #: 6.1's refusal of a goal about its own workings applies at the start.
        return {"status": HAND_REFUSED, "why": "a project about your own workings"}
    ref = f"turn:{turn}" if turn is not None else "start_project"
    page, why = subject_page(store, about, ref=ref, now=now)
    if page is None:
        return {"status": HAND_REFUSED, "why": why}
    outcome, goal = _mint_handed(store, subject=about, his_words=words, turn=turn,
                                 said=str(said or ""), run_id=str(run_id or ""), now=now)
    if goal is None:
        return {"status": HAND_REFUSED, "why": "no goal could be minted"}
    held = len([g for g in active_projects(goals.load(store)) if g.get("id") != goal["id"]])
    row = {"at": round(float(now), 3), "ts": iso(now), "goal": str(goal["id"]),
           "status": outcome, "turn": turn, "his_words": words, "subject": about,
           "page": str(page.get("id") or ""), "held": held, "by": BY_TOOL,
           "run_id": str(run_id or "")}
    goals._row(store, EVENT_HANDED, row)
    return {"status": outcome, "goal": str(goal["id"]), "title": str(goal.get("title") or ""),
            "page": row["page"], "held": held,
            "planned": bool(stages_of(goal))}


# -------------------------------------------------------------- (b) the work


def work_of(page: Mapping[str, Any] | None, goal_id: str = "") -> list[dict[str, Any]]:
    """The page's work entries (one project's, given its id). Pure."""
    rows = [dict(w) for w in ((page or {}).get(WORK_FIELD) or ()) if isinstance(w, Mapping)]
    return [w for w in rows if not goal_id or w.get("goal") == goal_id]


def live_work(page: Mapping[str, Any] | None, goal_id: str, stage: int
              ) -> list[dict[str, Any]]:
    return [w for w in work_of(page, goal_id)
            if int(w.get("stage", -1)) == int(stage) and not w.get("superseded_by")]


@interests.one_writer
def write_work(store: StoreLike, pid: str, *, goal_id: str, stage: int, what: str,
               added: str, sources: Sequence[object] = (), revises: bool = False,
               now: float, by: str = "") -> dict[str, Any] | None:
    """ONE work entry on the page, then ONE `page.work` row. A revision marks
    the stage's last live entry `superseded_by`; nothing is deleted. The
    card, digest and vectors are not touched and the page is not made dirty.
    None when the page is gone, forgotten, or nothing was added."""
    text = truncate(" ".join(str(added or "").split()), WORK_CHARS)
    if not text:
        return None
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten"):
        return None
    work = work_of(page)
    n = 1 + max((int(w.get("n") or 0) for w in work), default=0)
    entry: dict[str, Any] = {
        "n": n, "goal": goal_id, "stage": int(stage), "what": truncate(what, STAGE_CHARS),
        "added": text,
        "sources": [truncate(str(s), SOURCE_CHARS) for s in sources if str(s).strip()
                    ][:SOURCES_MAX],
        "at": round(float(now), 3), "ts": iso(now), "by": by}
    if revises:
        prior = live_work(page, goal_id, stage)
        if prior:
            last = prior[-1]["n"]
            entry["supersedes"] = last
            for w in work:
                if w.get("n") == last:
                    w["superseded_by"] = n
    page[WORK_FIELD] = [*work, entry]
    if not pages.save_page(store, page, now=now):
        return None
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": EV_WORK, "page": pid, "goal": goal_id, "stage": int(stage), "n": n,
        "entry": entry, "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return entry


# -------------------------------------------------------------- (c) the step

STEP_SYSTEM = (
    "You are a small robot with a life of your own, working on a project of "
    "your own. Do ONE act on the CURRENT stage now, yourself, in thought or in "
    "writing; " + goals.CANNOT_DO + ". In `added` put the work itself, the "
    "actual words (notes, a list, a section, a draft), not a description of "
    "it. `sources`: the pages or rows it rests on, if any. `revises`: true "
    "when it replaces what you wrote for this stage before. Return bare JSON."
)
STEP_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["thought", "added", "sources", "revises"],
    "properties": {"thought": {"type": "string"}, "added": {"type": "string"},
                   "sources": {"type": "array", "items": {"type": "string"}},
                   "revises": {"type": "boolean"}},
}


@dataclass
class StepPass:
    """A project step's (or judgement's) request, in the harness's shape."""

    system: str
    user: str
    goal_id: str
    page: str
    stage: int
    what: str = ""
    by: str = ""
    work_n: int = 0
    schema: dict[str, Any] = field(default_factory=lambda: dict(STEP_SCHEMA))
    max_tokens: int = STEP_MAX_TOKENS
    timeout_s: float = STEP_TIMEOUT_S
    tier: str = STEP_TIER
    priority: int = PRIORITY


def _work_lines(entries: Sequence[Mapping[str, Any]]) -> list[str]:
    return [f"[work {w.get('n')}] {w.get('added')}"
            + (f" (sources: {', '.join(w.get('sources') or ())})" if w.get("sources") else "")
            for w in entries[-WORK_SHOWN:]]


def _step_target(store: StoreLike, goal_id: str
                 ) -> tuple[dict[str, Any], dict[str, Any], int, dict[str, Any]] | None:
    goal = goals.find(goals.load(store), goal_id)
    if goal is None or not is_project(goal) or needs_replan(goal) \
            or str(goal.get("status") or goals.ACTIVE) not in goals.OPEN_STATUSES:
        return None
    cur = current(goal)
    page = work_page(store, goal)
    if cur is None or page is None:
        return None
    return goal, page, cur[0], cur[1]


def prepare_step(store: StoreLike, now: float, *, goal_id: str, by: str = ""
                 ) -> StepPass | None:
    """The act on the current stage: the plan with its states, the stage and
    its `done_when`, the stage's work so far and the page's card."""
    del now
    got = _step_target(store, goal_id)
    if got is None:
        return None
    goal, page, k, stage = got
    from . import page_cards

    stages = stages_of(goal)
    lines = [f"Your project: {goal.get('title')}", "Its plan:", *_stage_lines(stages),
             f"Now: stage {k + 1} of {len(stages)}: {stage['what']}",
             f"It is done when: {stage['done_when']}"]
    mine = live_work(page, str(goal["id"]), k)
    lines += ["What you have written for this stage so far:",
              *(_work_lines(mine) or ["(nothing yet)"])]
    card = page_cards.render_card(page)
    if card:
        lines += ["What your page on it holds:", *(f"  {c}" for c in card)]
    return StepPass(system=STEP_SYSTEM, user="\n".join(lines), goal_id=str(goal["id"]),
                    page=str(page["id"]), stage=k, what=str(stage["what"]), by=by)


def _stamp_step(state: dict[str, Any], goal: dict[str, Any], *, now: float) -> None:
    """A project's act or plan is the goal's step for the step pressure
    (484/590): the same stamps a day step leaves, so the shared pressure
    paces projects as it paces every goal."""
    goal[goals.STEP_AT_FIELD] = iso(now)
    goal[goals.STEP_DAY_FIELD] = goals.reach_out.robot_day(now, goals.DEFAULT_TZ)
    state[goals.DAILY_COUNT] = int(state.get(goals.DAILY_COUNT) or 0) + 1


@row_writer
def _touch(store: StoreLike, goal_id: str, *, now: float, what: str = "") -> None:
    state = goals.load(store)
    goal = goals.find(state, goal_id)
    if goal is not None:
        goal["last_progressed"] = iso(now)
        _stamp_step(state, goal, now=now)
        if what:
            goal["log"] = [*(goal.get("log") or []), {
                "at": iso(now), "note": goals.STEPPED_PREFIX + truncate(what, goals.NOTE_CHARS)}
            ][-goals.LOG_KEEP:]
        goals.save(store, state, now=now)


def mood_yield_dry() -> str:
    from . import mood

    return mood.YIELD_DRY


def relieve(store: StoreLike, now: float, yielded: str, *,
            act: str = "project_step") -> dict[str, Any] | None:
    """BRIEF 919 (2): the project act eases the needs by its share for what
    it yielded (`mood.RELIEF_SHARES`); a step no longer sends growth to zero.
    After the act's own save. Never costs the act."""
    from . import mood

    try:
        return mood.relieve(store, now, act, yielded)
    except Exception:  # noqa: BLE001 - the easing never costs the step
        log.warning("projects: the needs were not eased", exc_info=True)
        return None


def apply_step(store: StoreLike, now: float, reply: Mapping[str, Any] | None,
               pass_: StepPass) -> dict[str, Any]:
    """The act's answer, written to the work. Nothing added is not a step,
    and (913) it is a dry one: the project's momentum is lowered."""
    if not isinstance(reply, Mapping):
        _dry(store, pass_.goal_id, now=now, why="no answer")
        return {"advanced": False, "refused": "no answer", "goal": pass_.goal_id}
    entry = write_work(store, pass_.page, goal_id=pass_.goal_id, stage=pass_.stage,
                       what=pass_.what, added=str(reply.get("added") or ""),
                       sources=list(reply.get("sources") or ()),
                       revises=bool(reply.get("revises")), now=now, by=pass_.by)
    if entry is None:
        _dry(store, pass_.goal_id, now=now, why="nothing added")
        return {"advanced": False, "refused": "nothing added", "goal": pass_.goal_id,
                "relieved": relieve(store, now, mood_yield_dry())}
    _touch(store, pass_.goal_id, now=now, what=f"stage {pass_.stage + 1}: {pass_.what}")
    return {"advanced": True, "goal": pass_.goal_id, "page": pass_.page,
            "stage": pass_.stage, "work_n": entry["n"],
            "relieved": relieve(store, now, "wrote")}


def reading(store: StoreLike, goal_id: str) -> dict[str, Any] | None:
    """The current stage, when it is one the robot carries out by looking it
    up (`goals.looks_up`): what the inner life's reading pass is handed."""
    got = _step_target(store, goal_id)
    if got is None or not goals.looks_up(got[3]["what"]):
        return None
    goal, page, k, stage = got
    return {"goal_id": str(goal["id"]), "page": str(page["id"]), "stage": k,
            "what": str(stage["what"]),
            "topic": f"{goal.get('title')} -- for this stage of your project: "
                     f"{stage['what']} (done when: {stage['done_when']})",
            "why": f"project {goal['id']}: stage {k + 1}, reading"}


def record_reading(store: StoreLike, read: Mapping[str, Any], got: Mapping[str, Any] | None,
                   *, now: float, by: str = "") -> dict[str, Any]:
    """What the reading pass found, as the stage's work entry with its sources."""
    found = goals.findings_of(got)
    if not found:
        if goals._searched(got if isinstance(got, Mapping) else {}):
            #: BRIEF 913: it went looking and found nothing: dry, and 621's
            #: dead-end rest. A pass that never ran (a reply took it, 216)
            #: leaves the momentum as it was; the step resumes.
            _dry(store, str(read["goal_id"]), now=now, why="nothing read", fruitless=True)
            return {"advanced": False, "refused": "nothing read", "goal": read["goal_id"],
                    "relieved": relieve(store, now, mood_yield_dry())}
        return {"advanced": False, "refused": "nothing read", "goal": read["goal_id"]}
    added = " ".join(f"{f['text']}" for f in found)
    sources = [s for f in found for s in (f.get(goals.SOURCES_FIELD) or [f["source"]])]
    entry = write_work(store, str(read["page"]), goal_id=str(read["goal_id"]),
                       stage=int(read["stage"]), what=str(read["what"]), added=added,
                       sources=sources, now=now, by=by)
    if entry is None:
        return {"advanced": False, "refused": "nothing added", "goal": read["goal_id"]}
    _touch(store, str(read["goal_id"]), now=now,
           what=f"stage {int(read['stage']) + 1}: {read['what']}")
    return {"advanced": True, "goal": read["goal_id"], "page": read["page"],
            "stage": int(read["stage"]), "work_n": entry["n"],
            "relieved": relieve(store, now, "kept")}


JUDGE_SYSTEM = (
    "You judge one stage of your own project against its own end. You are "
    "shown the stage, the sentence that says when it is done, and the work "
    "written for it, the newest marked. Answer `done` ONLY when that work "
    "meets the sentence as written; `not yet` when it does not meet it yet; "
    "`replan` when the stage turned out wrong or a new stage is needed. "
    "`moved`: true only when what the newest step wrote brought the stage "
    "closer to its end, false when it added nothing the stage needed. Say "
    "why in one sentence. Return bare JSON."
)
JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "moved", "why"],
    "properties": {"verdict": {"type": "string", "enum": list(VERDICTS)},
                   "moved": {"type": "boolean"},
                   "why": {"type": "string"}},
}


def prepare_judge(store: StoreLike, now: float, *, goal_id: str, work_n: int,
                  by: str = "") -> StepPass | None:
    """The judgement on what the step wrote, or None when its entry is gone
    or the stage moved."""
    del now
    got = _step_target(store, goal_id)
    if got is None:
        return None
    goal, page, k, stage = got
    mine = live_work(page, str(goal["id"]), k)
    if not any(int(w.get("n") or 0) == int(work_n) for w in mine):
        return None
    lines = [f"The stage: {stage['what']}", f"It is done when: {stage['done_when']}",
             "The work written for it (the last line is what this step wrote):",
             *_work_lines([w for w in mine if int(w.get("n") or 0) != int(work_n)]
                          [-(WORK_SHOWN - 1):]),
             *_work_lines([w for w in mine if int(w.get("n") or 0) == int(work_n)])]
    return StepPass(system=JUDGE_SYSTEM, user="\n".join(lines), goal_id=str(goal["id"]),
                    page=str(page["id"]), stage=k, what=str(stage["what"]), by=by,
                    work_n=int(work_n), schema=dict(JUDGE_SCHEMA),
                    max_tokens=JUDGE_MAX_TOKENS)


def moved_by(verdict: str, moved: object) -> bool:
    """BRIEF 913: did the judged step move its work? `done` ticked the stage;
    `not yet` with `moved` true moved it; `not yet` without it, and `replan`,
    are no further on. Pure."""
    return verdict == J_DONE or (verdict == J_NOT_YET and moved is True)


def _mark(goal: dict[str, Any], *, moved: bool, why: str, now: float) -> None:
    """BRIEF 913: the step's verdict on the goal, replacing the last one (no
    count of steps in a row). Mutates `goal`; the caller saves."""
    goal[goals.MOMENTUM_FIELD] = {"moved": bool(moved), "why": truncate(why, REASON_CHARS),
                                  "at": iso(now)}
    if moved:
        goal.pop(goals.FRUITLESS_AT_FIELD, None)
        #: BRIEF 914: the effort's count of steps that moved it.
        goal[MOVED_STEPS_FIELD] = int(goal.get(MOVED_STEPS_FIELD) or 0) + 1


@row_writer
def _dry(store: StoreLike, goal_id: str, *, now: float, why: str,
         fruitless: bool = False) -> None:
    """BRIEF 913: a step that wrote or found nothing lowers the project's
    momentum; one that went looking and found nothing rests it too (621)."""
    state = goals.load(store)
    goal = goals.find(state, goal_id)
    if goal is None or not is_project(goal):
        return
    _mark(goal, moved=False, why=why, now=now)
    if fruitless:
        goal[goals.FRUITLESS_AT_FIELD] = iso(now)
    goals.save(store, state, now=now)


@row_writer
def _judged(store: StoreLike, pass_: StepPass, verdict: str, why: str, *,
            now: float, moved: bool = False) -> dict[str, Any] | None:
    state = goals.load(store)
    goal = goals.find(state, pass_.goal_id)
    cur = current(goal)
    if goal is None or cur is None or cur[0] != pass_.stage:
        return None
    #: BRIEF 913: the step's momentum, from this judgement.
    _mark(goal, moved=moved, why=f"{verdict}: {why}", now=now)
    if verdict == J_DONE:
        stages = stages_of(goal)
        stages[pass_.stage].update(state=DONE, done_at=iso(now), done_by=pass_.work_n)
        goal[STAGES_FIELD] = stages
    elif verdict == J_REPLAN:
        goal[REPLAN_FIELD] = {"at": iso(now), "why": why, "stage": pass_.stage}
    _sync_progress(goal)
    closed = None
    if verdict == J_DONE and current(goal) is None:
        #: BRIEF 914 (a): the last stage ticked; it closes only on the work.
        #: BRIEF 919 (3): a piece made while connection is high carries the
        #: weight on its telling (`goals.lonely_mark`).
        closed = _close(state, goal, work_page(store, goal), now=now,
                        lonely=goals.lonely_mark(store))
    goals.save(store, state, now=now)
    return {**goal, "_closed": closed}


def apply_judge(store: StoreLike, now: float, reply: Mapping[str, Any] | None,
                pass_: StepPass) -> dict[str, Any]:
    """`done` ticks the stage, `replan` asks the next step for a new plan
    (the old kept), `not yet` leaves it; one `goals.project.judged` row.
    BRIEF 913: and the project's momentum (`moved_by`)."""
    verdict = str((reply or {}).get("verdict") or "") if isinstance(reply, Mapping) else ""
    if verdict not in VERDICTS:
        return {"judged": False, "refused": "no verdict", "goal": pass_.goal_id}
    why = truncate(" ".join(str(reply.get("why") or "").split()), REASON_CHARS)  # type: ignore[union-attr]
    if verdict == J_REPLAN and not why:
        verdict = J_NOT_YET
    moved = moved_by(verdict, reply.get("moved"))  # type: ignore[union-attr]
    goal = _judged(store, pass_, verdict, why, now=now, moved=moved)
    if goal is None:
        return {"judged": False, "refused": "the stage moved", "goal": pass_.goal_id}
    closed = goal.pop("_closed", None)
    goals._row(store, EVENT_JUDGED, {
        "at": round(float(now), 3), "ts": iso(now), "goal": pass_.goal_id,
        "stage": pass_.stage, "work": pass_.work_n, "verdict": verdict, "why": why,
        "moved": moved, "done": progress(goal), "of": len(stages_of(goal))})
    out = {"judged": True, "verdict": verdict, "moved": moved, "goal": pass_.goal_id,
           "stage": pass_.stage, "done": progress(goal)}
    if isinstance(closed, Mapping) and closed.get("refused"):
        refuse_close(store, pass_.goal_id, str(closed["refused"]), now=now, by="judge")
        out["close_refused"] = closed["refused"]
    elif isinstance(closed, Mapping):
        out["finished"] = _finish(store, goal, closed, now=now)
    #: BRIEF 919 (2): a finished stage eases the needs most of a step, the
    #: finished project most of all -- the one share, never both at once.
    if isinstance(out.get("finished"), Mapping):
        out["relieved"] = relieve(store, now, "done", act="project")
    elif verdict == J_DONE:
        out["relieved"] = relieve(store, now, "done", act="project_stage")
    return out


# ------------------------------------------------------ (e) finishing (914)

#: **BRIEF 914 (b): THE ONE EFFORT WEIGHT.** Effort is counted in units of
#: work: each stage worked, each step judged to have moved it, each day the
#: project spanned. The satisfaction (and the episode beside it) is 370's,
#: raised to `1 - (1 - EFFORT_FLOOR) * 0.5 ** (units / EFFORT_HALF)`: the
#: smallest project the plan allows (three stages, each moved once, inside a
#: day: six units) is felt at three quarters of 370's full satisfaction, and
#: every further EFFORT_HALF units halves what is left below 1.0, so a long
#: project is felt more, and fades later by the affect's own decay, than a
#: short one. REASON: decision 385, "accomplishments that have taken time and
#: effort"; the ceiling is 370's own (`mood.SATISFACTION_AT`), so a project
#: is never felt more than anything can be.
EFFORT_HALF = 6.0
EFFORT_FLOOR = 0.5
#: The mood's word: the affect's own tag (370's `goals.DONE_EMOTE`), its
#: nuance the pride.
FINISHED_TAG = goals.DONE_EMOTE[0]


def final_piece(goal: Mapping[str, Any] | None, page: Mapping[str, Any] | None
                ) -> dict[str, Any] | None:
    """BRIEF 914 (a): the finished piece, the newest LIVE work entry a step of
    the LAST stage wrote, with words in it; None when there is none. Pure."""
    stages = stages_of(goal)
    if not stages or not isinstance(goal, Mapping):
        return None
    last = [w for w in live_work(page, str(goal.get("id") or ""), len(stages) - 1)
            if " ".join(str(w.get("added") or "").split())]
    return last[-1] if last else None


def close_refusal(goal: Mapping[str, Any] | None, page: Mapping[str, Any] | None) -> str:
    """BRIEF 914 (a): why this project may not close, or "" when it may: every
    stage done AND the final piece on its page's work. Never a note. Pure."""
    if not is_project(goal):
        return "not a project with a plan"
    cur = current(goal)
    if cur is not None:
        return f"stage {cur[0] + 1} of {len(stages_of(goal))} is not done"
    if page is None:
        return "its page is gone"
    if final_piece(goal, page) is None:
        return "its page's work holds no final section from the last stage"
    return ""


def effort(goal: Mapping[str, Any], now: float) -> dict[str, Any]:
    """BRIEF 914 (b): the effort the work took and its weight. Pure."""
    n_stages = len(stages_of(goal))
    moved = int(goal.get(MOVED_STEPS_FIELD) or 0)
    began = epoch(goal.get("created"))
    days = 0.0 if began is None else max(0.0, (float(now) - began) / 86400.0)
    units = n_stages + moved + days
    weight = 1.0 - (1.0 - EFFORT_FLOOR) * 0.5 ** (units / EFFORT_HALF)
    return {"stages": n_stages, "moved": moved, "days": round(days, 2),
            "units": round(units, 2), "weight": round(weight, 4)}


def _close(state: dict[str, Any], goal: dict[str, Any], page: Mapping[str, Any] | None,
           *, now: float, lonely: Mapping[str, float] | None = None) -> dict[str, Any]:
    """BRIEF 914 (a), on the row in hand: the close when the work holds the
    piece (status `done`, `FINISHED_FIELD`, the telling's finding, archived),
    else `{refused}`. Mutates; the caller saves. Writes nothing else."""
    why = close_refusal(goal, page)
    if why:
        return {"refused": why}
    piece = final_piece(goal, page) or {}
    felt = effort(goal, now)
    pid = str((page or {}).get("id") or "")
    goal["status"] = goals.DONE
    goal["progress"] = 1.0
    goal["completed_ts"] = round(float(now), 3)
    goal["progress_note"] = truncate(
        f"finished: section {piece.get('n')} of the work on page {pid}", goals.NOTE_CHARS)
    goal[FINISHED_FIELD] = {"page": pid, "n": piece.get("n"), "at": iso(now),
                            "chars": len(str(piece.get("added") or "")), "effort": felt}
    #: (c) THE TELLING: one finding, the piece itself, kept until told.
    n = int(goal.get("findings_n") or 0) + 1
    goal["findings_n"] = n
    goal[goals.FINDINGS_FIELD] = goals.kept_findings([
        *(goal.get(goals.FINDINGS_FIELD) or []),
        {"n": n, "at": iso(now), "text": str(piece.get("added") or ""),
         goals.FINDING_NAME_FIELD: truncate(f"I finished {goal.get('title')}", 120),
         goals.FINISHED_FINDING_FIELD: {"page": pid, "work": piece.get("n")},
         goals.FELT_FIELD: {"intensity": felt["weight"], "at": round(float(now), 3),
                            "source": "goals"},
         goals.SOURCES_FIELD: [], "by": WRITER, **(lonely or {})}])
    goals.archive_closed(state, now=now)
    return {"page": pid, "work": piece.get("n"), "finding": n, "effort": felt,
            "text": str(piece.get("added") or "")}


def refuse_close(store: StoreLike, goal_id: str, why: str, *, now: float,
                 by: str = "") -> None:
    """BRIEF 914 (a): ONE `goals.project.close_refused` row. Never raises."""
    goals._row(store, EVENT_CLOSE_REFUSED, {
        "at": round(float(now), 3), "ts": iso(now), "goal": str(goal_id),
        "why": truncate(why, REASON_CHARS), "by": str(by or "")})


def _finish(store: StoreLike, goal: Mapping[str, Any], closed: Mapping[str, Any], *,
            now: float) -> dict[str, Any]:
    """BRIEF 914 (b), after the save: the piece to `mind.made` once, 370's
    satisfaction sized by the effort, and ONE `goals.project.done` row naming
    the piece. Neither the feeling nor the made row can cost the close."""
    from . import mood

    title = str(goal.get("title") or "")
    text = str(closed.get("text") or "")
    felt = dict(closed.get("effort") or {})
    made_ref = None
    try:
        made_ref = append_ledger(store, goals.MADE_SOURCE, {
            "event": goals.MADE_EVENT, "at": round(float(now), 3), "text": text,
            "topic": title, "why": str(goal.get("motivation") or ""),
            "goal_id": str(goal.get("id") or ""), "choice": KIND,
            "page": closed.get("page"), "work": closed.get("work"),
            "steps": felt.get("moved")}, writer=WRITER)
    except Exception:  # noqa: BLE001 - the close stands without the made row
        log.warning("projects: the made row was not written", exc_info=True)
    satisfied = False
    weight = float(felt.get("weight") or EFFORT_FLOOR)
    try:
        satisfied = mood.satisfy(
            store, now, what=title, goal_id=str(goal.get("id") or ""), text=text,
            made_ref=made_ref, tag=FINISHED_TAG, intensity=weight, to=weight,
            nuance=f"proud to have finished {title}", effort=felt)
    except Exception:  # noqa: BLE001 - the feeling never costs the piece
        log.warning("projects: the satisfaction was not raised", exc_info=True)
    row = {"at": round(float(now), 3), "ts": iso(now), "goal": str(goal.get("id") or ""),
           "status": goals.DONE, "page": closed.get("page"),
           "piece": {"work": closed.get("work"), "chars": len(text),
                     "opens": truncate(" ".join(text.split()), 120)},
           "effort": felt, "made": made_ref, "satisfied": satisfied,
           "telling": goals.finding_key(str(goal.get("id") or ""),
                                        int(closed.get("finding") or 0))}
    goals._row(store, EVENT_DONE, row)
    return row


def recall_lines(store: StoreLike, page: Mapping[str, Any] | None) -> list[str]:
    """BRIEF 914 (d): `recall_memory(about=)`'s project lines for this page:
    each project worked here, its plan with each stage's state, and for a
    finished one the finished piece whole. Never raises."""
    if not isinstance(page, Mapping):
        return []
    ids = {str(w.get("goal") or "") for w in work_of(page)}
    if not ids:
        return []
    try:
        state = goals.load(store)
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for goal in [*(state.get("goals") or ()), *(state.get("archived") or ())]:
        if not isinstance(goal, Mapping) or str(goal.get("id") or "") not in ids \
                or not stages_of(goal):
            continue
        done = str(goal.get("status") or "") == goals.DONE
        plan = "; ".join(f"{i + 1}. {s.get('what')} [{s.get('state') or OPEN}]"
                         for i, s in enumerate(stages_of(goal)))
        where = ("finished" if done
                 else f"{progress(goal)} of {len(stages_of(goal))} stages done")
        out.append(f"My project {goal.get('title')} ({where}): the plan: {plan}")
        piece = final_piece(goal, page) if done else None
        if piece is not None:
            out.append(f"What I finished, exactly as I wrote it: {piece.get('added')}")
    return out


# ------------------------------------------------------------- (d) the views


def goal_view(goal: Mapping[str, Any], *, now: float | None = None) -> dict[str, Any]:
    """The goals view's project fields: the stages with their state, which is
    current, the count done and the page it links. Empty for any other goal."""
    del now
    if not is_project(goal) and not goal.get(PLAN_TRIED_FIELD):
        return {}
    cur = current(goal)
    return {"project": {
        "stages": [{"what": s.get("what"), "done_when": s.get("done_when"),
                    "state": "current" if cur is not None and i == cur[0]
                    else s.get("state") or OPEN}
                   for i, s in enumerate(stages_of(goal))],
        "done": progress(goal), "of": len(stages_of(goal)),
        "page": goals.goal_subject(goal) or str(goal.get(goals.INTEREST_FIELD) or ""),
        "replans": len(goal.get(PLAN_LOG_FIELD) or ()),
        "replan": goal.get(REPLAN_FIELD),
        "plan_tried": goal.get(PLAN_TRIED_FIELD),
        #: BRIEF 913: the last step's verdict on its momentum.
        "momentum": goal.get(goals.MOMENTUM_FIELD),
        #: BRIEF 914 (d): done, with its piece (the telling's finding).
        "finished": _finished_view(goal)}}


def _finished_view(goal: Mapping[str, Any]) -> dict[str, Any] | None:
    held = goal.get(FINISHED_FIELD)
    if not isinstance(held, Mapping):
        return None
    told = next((f for f in (goal.get(goals.FINDINGS_FIELD) or ())
                 if isinstance(f, Mapping) and f.get(goals.FINISHED_FINDING_FIELD)), {})
    return {**held, "piece": told.get("text") or "", "told": bool(told.get(goals.TOLD_FIELD))}


def work_view(page: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """The page view's work, oldest first. Pure."""
    return work_of(page)


__all__ = [
    "BY_TOOL", "EFFORT_HALF", "EVENT_CLOSE_REFUSED", "EVENT_DONE", "EVENT_HANDED", "EV_WORK",
    "FINISHED_FIELD", "HAND_JOINED", "HAND_REFUSED", "HAND_STARTED", "JUDGE_NAME", "KIND",
    "PLAN_MAX", "PLAN_MAX_TOKENS", "PLAN_MIN", "PLAN_NAME", "STEP_NAME", "active_projects",
    "apply_judge", "apply_plan", "apply_step", "close_refusal", "current", "effort", "final_piece",
    "friction", "goal_view", "hand", "handed", "is_project", "may_start", "moved_by", "needs_plan",
    "needs_replan", "prepare_judge", "prepare_plan", "prepare_step", "progress", "reading",
    "recall_lines", "record_reading", "refuse_close", "route", "start_bar", "start_check",
    "start_want", "subject_page", "work_of", "work_page", "work_view", "write_work",
]
