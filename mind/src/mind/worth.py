"""BRIEF 711: is it worth asking him -- a curiosity's kind, shelf life and worth.

Ryan, 2026-11-30: "The robot sometimes decides very mundane things are
interesting ... Could there be a judgement system as to if something is
actually worth pursuing as a curiosity?" THE PRINCIPLE (decision 256 stands):
this decides what is worth ASKING HIM, never what the robot may wonder. Every
wonder is still minted and kept; nothing here deletes, vetoes or caps.

PART 1 (`docs/results/711-worth-asking.md`, 41 unprompted questions over 14
days, scored blind) found that the four-question rubric's total did not
separate his responses (Spearman 0.20, n 41). What did carry signal, and so
what is built (planning's ruling of 2026-11-30):

* KIND, a field on the curiosity, by part 1's rule written first (`kind_of`):
  a passing moment, a thing, a person, a plan or event, his work or pastime,
  its own state. Passing moments were answered 6 of 13, the rest 21 of 28.
* SHELF LIFE: a passing moment is discounted (`PASSING_DISCOUNT`, part 1's
  6/13 over 21/28) and fades with a half-life of `PASSING_HALF_LIFE_S` (12 h,
  WEAK evidence: n 1 to 5 a cell), and is let go at `PASSING_LET_GO_S` (a
  day): not due, still a row, still a thought. Every other kind keeps the
  cooling it has today (factor 1.0).
* JOINS: the one Tier B question ("does it join something it already
  holds"), asked once when a curiosity first stands on the agenda (`brain/
  mind_loop/ask_worth.py`), scales the value within `JOINS_RANGE`; never a
  veto (the floor is above zero).
* STANDING: his responses move the kind's standing worth by the welcome
  arithmetic (`receptivity`: a Beta(4, 4) prior, an answer a win, a brush-off
  a loss, silence neutral and changing nothing), as `0.5 + mean`.
* THE MISPERCEPTION CHECK (`eyes_only`): a question resting on something only
  its eyes reported, unconfirmed, is worded as a check of what it saw
  (`check_words`); one 668 grounds on a thing of the room waits for 668's
  look as before.

NO FOUR-QUESTION SCALE is built: part 1 did not support it.

COMPOSITION WITH 698b: this product multiplies the item's value at the
agenda's one crossing (`agenda.to_candidate`'s `worth_mult`, beside the
cooling and the motive gain); 698b's affect product then multiplies that same
value at the gate's price (`moment.Gate.price`). Both reach the one number the
gate bids on, in that order, and neither reads the other.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .common import append_ledger, as_float, cas_row, epoch, read_state

log = logging.getLogger(__name__)

WRITER = "mind.ask_worth"
#: The one state row: each kind's standing for him, and each record's joins.
STATE = "mind.ask_worth"
KINDS_KEY = "kinds"
JOINS_KEY = "joins"
LEDGER_SOURCE = "social"
EVENT_LEARNED = "ask_worth.learned"
EVENT_JOINED = "ask_worth.joined"

# ------------------------------------------------------------------ the kinds

PASSING = "a passing moment"
THING = "a thing"
PERSON = "a person"
EVENT = "a plan or event"
WORK = "his work or pastime"
OWN = "its own state"
KINDS: tuple[str, ...] = (OWN, PASSING, PERSON, EVENT, WORK, THING)
#: A lasting kind keeps today's cooling; only a passing moment fades.
LASTING: frozenset[str] = frozenset({THING, PERSON, EVENT, WORK, OWN})

#: Part 1's rule (`bench/711/kind_rule.py.txt`), verbatim in its keywords and
#: order. The first that fits wins.
_OWN = (r"(overheat|my head|my own|my memory|my notes|names you'?ve called me|calling me|"
        r"called me|narrat|talking at me|i'?m the only one|written down about|filed about|"
        r"\bam i\b|supposed to ask|before i confidently)")
_MOMENT = (r"(rubbing|you'?re holding|you'?ve been holding|holding that|turned toward|"
           r"turned his head|turning|glanc|stood up|stretch|quiet in there|red marks|"
           r"keep watching|keep trying to look|keep glancing|look(ing)? at|reaching|laugh|"
           r"sigh|come and go|rough one|(a|the|that|this) sound\b|footsteps|noise|"
           r"you'?re sitting|you sat|"
           r"slouch|lean(ing|ed) back|posture)")
_PERSON = (r"(allison|alec\b|alex\b|sarah|\bdad\b|\bmom\b|mother|father|partner|girlfriend|"
           r"friend|anyone else|who'?s\b|who is|whose|you two)")
_EVENT = (r"(tomorrow|tonight|weekend|trip|\bplan|appointment|o'?clock|wake|briefing|news|"
          r"launch|update land|workshop|finish the game|birthday|dinner|party|morning again)")
_WORK = (r"(work|sprint|meeting|project|code|coding|\bgta\b|game|spire|boss|magic|\bcard\b|"
         r"\bmtg\b|vinyl|record|music|listening|paint|puzzle|story|stories|book|reading|"
         r"controller|sing|song|guitar|draw|coastal animal|opinion)")
#: The record origins that ARE a passing moment (seen_activity's ledger).
MOMENT_ORIGINS: frozenset[str] = frozenset({"activity"})


def strip_tags(text: Any) -> str:
    t = re.sub(r"\[[A-Z]+:[^\]]*\]", " ", str(text or ""))
    t = re.sub(r"^\s*SAY:\s*", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def kind_of(text: Any, record_origin: str = "", agenda_origin: str = "") -> str:
    """Part 1's kind rule. PURE: fields first (a seen_activity record, a
    scene notice), then keywords on the words, in `KINDS`' order."""
    w = strip_tags(text).lower()
    if re.search(_OWN, w):
        return OWN
    if record_origin in MOMENT_ORIGINS or agenda_origin == "notice" or re.search(_MOMENT, w):
        return PASSING
    if re.search(_PERSON, w):
        return PERSON
    if re.search(_EVENT, w):
        return EVENT
    if re.search(_WORK, w):
        return WORK
    return THING


# -------------------------------------------------------------- the shelf life

#: Part 1: passing moments answered 6 of 13 against 21 of 28 for every other
#: kind; 0.46 / 0.75 = 0.615, rounded.
PASSING_DISCOUNT = 0.6
#: WEAK EVIDENCE (part 1: no decline inside two days, n 1 to 5 a cell, and 0
#: of 2 past two days; planning's ruling "let go at about a day").
PASSING_HALF_LIFE_S = 12 * 3600.0
PASSING_LET_GO_S = 24 * 3600.0
DUE_FADED = "faded: a passing moment past a day"

#: BRIEF 723: A MOMENT OF HIS BODY (`body_of`) HAS A SHELF IN MINUTES. From
#: his three complaints: the arm across his face, asked at once and still
#: "mundane" -- so fresh and alone it must NOT clear a remark (a curiosity's
#: 9.0 x 0.5 = 4.5 against rung 4's 5.0), and joined to something it holds
#: (joins 2, x1.2) it just does (5.4); the window glance a day later and the
#: standing-up four and a half hours later -- so it is gone long before
#: either. Halving every ten minutes, a joined one stops clearing a bare 5.0
#: at about a minute (with the mood's x1.19 at about four); let go at an hour.
BODY_DISCOUNT = 0.5
BODY_HALF_LIFE_S = 10 * 60.0
BODY_LET_GO_S = 3600.0
DUE_BODY_FADED = "faded: a moment of his body past an hour"


def shelf_factor(kind: str, age_s: float | None, body: bool = False) -> float:
    """A passing moment's value now: the discount times its half-life decay,
    0.0 once let go; a moment of his body by its own shelf (723); every
    lasting kind 1.0. PURE."""
    if kind != PASSING:
        return 1.0
    age = max(0.0, float(age_s or 0.0))
    discount, half_life, let_go = ((BODY_DISCOUNT, BODY_HALF_LIFE_S, BODY_LET_GO_S) if body
                                   else (PASSING_DISCOUNT, PASSING_HALF_LIFE_S,
                                         PASSING_LET_GO_S))
    if age >= let_go:
        return 0.0
    return discount * 0.5 ** (age / half_life)


def let_go_s(row: Mapping[str, Any]) -> float:
    """This row's let-go age: an hour for a moment of his body, else a day."""
    return BODY_LET_GO_S if row.get(BODY_FIELD) else PASSING_LET_GO_S


def half_life_s(row: Mapping[str, Any]) -> float:
    return BODY_HALF_LIFE_S if row.get(BODY_FIELD) else PASSING_HALF_LIFE_S


def fade_reason(row: Mapping[str, Any]) -> str:
    return DUE_BODY_FADED if row.get(BODY_FIELD) else DUE_FADED


#: A finding whose ground is the camera (or the scene line, the room model)
#: and no word of his.
_SEEN_SOURCE = r"(camera|scene event|room model|frame|\blook\b)"
_HIS_SOURCE = r"(\bturns? \d|recall|day notes|he said|you said|his words|\bpage\b|https?:)"


def finding_let_go(detail: Mapping[str, Any], *, now: float | None) -> bool:
    """BRIEF 723: A FINDING ABOUT HIS BODY THAT ONLY THE CAMERA SAW, past
    `BODY_LET_GO_S`, is not quoted in the raise's words (`topics.with_details`).
    It stays on the record, and stays a piece of work. PURE."""
    if now is None or not isinstance(detail, Mapping):
        return False
    at = as_float(detail.get("ts"))
    if not at or float(now) - at < BODY_LET_GO_S:
        return False
    source = str(detail.get("source") or "").lower()
    if not re.search(_SEEN_SOURCE, source) or re.search(_HIS_SOURCE, source):
        return False
    return about_body(detail.get("text"))


# ------------------------------------------- 723: a moment of his body

#: BRIEF 723. 720's caption test (`brain/context/sighting.py:body_moment`),
#: MIRRORED here word for word because `brain.context` never imports `mind`,
#: held equal by `tests/rules/test_723_a_moment_of_his_body_is_asked_about_in_
#: the_moment_or_not_at_all.py`.
#: His body, and what he wears on his face.
_BODY = """head face nose mouth lips lip chin cheek cheeks beard neck chest back shoulder
shoulders arm arms hand hands finger fingers thumb eye eyes ear ears hair forehead leg legs
knee knees foot feet body palm palms wrist wrists fist elbow elbows glasses teeth jaw
throat temple temples brow stomach belly lap shirt""".split()
#: Gestures, posture and small motions. Inflected forms are listed whole.
_MOTION = """move moves moving moved lower lowers lowering lowered raise raises raising
raised lift lifts lifting lifted touch touches touching touched scratch scratches scratching
scratched rub rubs rubbing rubbed wipe wipes wiping wiped turn turns turning turned look looks
looking looked glance glances glancing glanced lean leans leaning leaned sit sits sitting sat
seated stand stands standing stood stretch stretches stretching stretched yawn yawns yawning
yawned nod nods nodding nodded shake shakes shaking shook tilt tilts tilting tilted rest rests
resting rested put puts putting place places placing placed bring brings bringing brought
gesture gestures gesturing gestured pause pauses pausing paused stop stops stopping stopped
start starts starting started begin begins beginning reach reaches reaching reached cross
crosses crossing crossed clasp clasps clasping clasped fold folds folding folded adjust
adjusts adjusting adjusted hold holds holding held shift shifts shifting shifted smile smiles
smiling smiled laugh laughs laughing laughed sigh sighs sighing blink blinks blinking cough
coughs coughing sneeze sneezes point points pointing pointed wave waves waving waved clap
claps tap taps tapping tapped drum drums drumming cover covers covering covered push pushes
pushing pull pulls pulling swivel swivels swiveling rock rocks rocking bend bends bending
bent sway sways relax relaxes relaxing relaxed slump slumps slumping settle settles
settling continue continues continuing keep keeps keeping remain remains remaining get gets
getting go goes going come comes coming switch switches switching return returns returning
pick picks picking picked set sets setting take takes taking took lay lays laying grab grabs
grabbing grabbed use uses using used talk talks talking speak speaks speaking say says
saying gaze gazes gazing stare stares staring watch watches watching listen listens
listening think thinks thinking lie lies lying wear wears wearing wore chew chews chewing
swallow swallows swallowing sip sips
sipping drink drinks drinking drank eat eats eating ate bite bites biting scoop scoops
scooping scooped stir stirs stirring stirred type types typing typed click clicks clicking
scroll scrolls scrolling walk walks walking walked step steps stepping enter enters
entering leave leaves leaving""".split()
#: Eating at the desk: the meal's micro-acts are a passing moment too.
_MEAL = """spoon spoons fork forks chopsticks spoonful forkful mouthful bite bites food meal
cereal noodles soup bowl plate snack contents mug mugs cup cups glass can bottle chip
chips pretzel pretzels drink sip""".split()
#: The desk he sits at, and the tools always on it (the roster names them).
_DESK = """chair seat desk table mouse keyboard computer screen monitor""".split()
#: Function words, directions, people words and the like.
_FUNCTION = """a an the his her their its he she they him them someone person man woman
ryan me it for shirtless bearded to from with at in on up down away back forward forwards backward
backwards left right side sideways toward towards into onto out of off and or but while
after before again then slightly briefly quickly slowly gently around over across behind
near by under above below between both one two other another same frame view camera
room position direction still again further little bit few some several upward upwards
downward downwards front top bottom himself herself itself something thing is are was
being been begins once more now new widely wide open white black red blue green yellow grey gray
silver orange brown purple pink""".split()
_VOCAB = frozenset(_BODY + _MOTION + _MEAL + _DESK + _FUNCTION)


def words(text: Any) -> list[str]:
    """The caption's words, lower-cased, letters and apostrophes only."""
    return re.findall(r"[a-z']+", strip_tags(text).lower())


def body_moment(text: Any) -> bool:
    """720 (a), mirrored: every word is in the closed vocabulary above. PURE."""
    ws = [w.strip("'") for w in words(text)]
    ws = [w[:-2] if w.endswith("'s") else w for w in ws if w]
    return bool(ws) and all(w in _VOCAB for w in ws)


#: A SENTENCE (a question, a finding) is about his body when it names a
#: posture or gesture of 720's own motions, or a part of him: standing,
#: sitting, leaning, stretching, a hand to the face, a glance, a gesture.
_POSTURE: frozenset[str] = frozenset("""stand stands standing stood sit sits sitting sat
seated lean leans leaning leaned stretch stretches stretching stretched glance glances glancing
glanced turn turns turning turned gesture gestures gesturing gestured yawn yawns yawning yawned
rub rubs rubbing rubbed scratch scratches scratching scratched wipe wipes wiping wiped touch
touches touching touched nod nods nodding nodded tilt tilts tilting tilted reach reaches
reaching reached cross crosses crossing crossed slump slumps slumping""".split())
#: His parts, less the words a sentence uses for other things ("back",
#: "glasses", "shirt", "lap", "body", and the boom's "arm").
_PARTS: frozenset[str] = frozenset(_BODY) - {"back", "glasses", "shirt", "lap", "body",
                                             "arm", "arms"}


def about_body(text: Any) -> bool:
    """A caption about his body (720's rule), or a sentence naming his
    posture, a gesture or a part of him. PURE."""
    if body_moment(text):
        return True
    return bool(set(words(text)) & (_POSTURE | _PARTS))


def body_of(text: Any, record_origin: str = "", agenda_origin: str = "") -> bool:
    """BRIEF 723: a PASSING MOMENT ABOUT HIS BODY OR POSTURE: its words are
    about his body, and 711's kind is a passing moment or names nothing
    lasting (a thing) -- as 720 makes a body caption a passing moment
    (`kind_of_sighting`). A sound or a thing that happened in the room is
    not one; a person, a plan, his work or its own state never is. PURE."""
    return (kind_of(text, record_origin, agenda_origin) in (PASSING, THING)
            and about_body(text))


# ------------------------------------------------------------------ the joins

#: The one Tier B question's score, 0 to 2, as a factor; unscored is 1.0.
#: The floor is ABOVE ZERO: a low score is never a veto.
JOINS_RANGE: tuple[float, float] = (0.8, 1.2)


def joins_factor(score: Any) -> float:
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return 1.0
    s = max(0.0, min(2.0, float(score)))
    lo, hi = JOINS_RANGE
    return lo + (hi - lo) * s / 2.0


# ---------------------------------------------------------------- the standing

#: The welcome arithmetic's prior (`receptivity.PRIOR_ALPHA`/`PRIOR_BETA`).
#: Read from there, not restated.
def _prior() -> tuple[float, float]:
    from . import receptivity

    return receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA


def standing(state: Mapping[str, Any] | None, kind: str) -> dict[str, Any]:
    """This kind's standing for him: the posterior mean on the welcome prior
    (no person threshold: a kind's evidence is his alone), its counts, and
    the factor `0.5 + mean` (1.0 on the prior, within (0.5, 1.5)). PURE."""
    a0, b0 = _prior()
    cell = ((state or {}).get(KINDS_KEY) or {}).get(kind) or {}
    wins, losses = as_float(cell.get("wins")), as_float(cell.get("losses"))
    mean = (a0 + wins) / (a0 + b0 + wins + losses)
    return {"kind": kind, "wins": round(wins, 4), "losses": round(losses, 4),
            "rows": int(as_float(cell.get("rows"))), "mean": round(mean, 4),
            "factor": round(0.5 + mean, 4)}


def verdict_of(settled: Mapping[str, Any]) -> str:
    """A settled raise as the welcome arithmetic's verdict: an answer is
    positive, a brush-off (654's `declined`) negative, silence neutral.

    BRIEF 716 (b): his challenge of the line ("When did you ask that?",
    "nothing in the log", "you already said that") is a brush-off by the one
    rule (`cooling.reading`, which sets `declined`), never a win; a
    confession he heard (`told`) is neither: he was told, not asked."""
    from . import cooling, receptivity

    if settled.get("declined"):
        return receptivity.NEGATIVE
    if settled.get("told"):
        return receptivity.NEUTRAL
    if settled.get("event") == cooling.EVENT_ANSWERED:
        return receptivity.POSITIVE
    return receptivity.NEUTRAL


def record_key_of(settled: Mapping[str, Any]) -> str:
    asked = settled.get("asked")
    key = str((asked or {}).get("curiosity") or "") if isinstance(asked, Mapping) else ""
    if not key:
        family = str(settled.get("family") or "")
        key = family if family.startswith("curiosity.") else ""
    return key


def learn(store: Any, settled: Sequence[Mapping[str, Any]], *, now: float) -> int:
    """HIS RESPONSES MOVE THE KIND'S STANDING. Each settled raise that stood
    on a curiosity with a kind: its verdict into that kind's counts
    (`receptivity.update`; neutral changes nothing), one ledger row each.
    Returns how many moved. Never raises."""
    from . import receptivity

    moved: list[tuple[str, str]] = []
    for check in settled:
        try:
            key = record_key_of(check)
            if not key:
                continue
            record = _record(store, key)
            if record is None:
                continue
            kind = str(record.get(KIND_FIELD) or "")
            if kind not in KINDS:
                #: not stamped yet (the collect stamps it after this): the rule
                kind = kind_of(record.get("question"), str(record.get("origin") or ""))
            verdict = verdict_of(check)
            #: BRIEF 726 ruling (1): his reply denied the question's premise:
            #: closed, and a brush-off for the kind, never a win.
            if record.get(DENIED_FIELD):
                verdict = receptivity.NEGATIVE
            if verdict == receptivity.NEUTRAL:
                continue
            moved.append((kind, verdict))
        except Exception:  # noqa: BLE001 - one reading never costs the collect
            log.warning("ask worth: a settled raise was not read", exc_info=True)
    if not moved:
        return 0

    def change(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        kinds = {k: dict(v) for k, v in (out.get(KINDS_KEY) or {}).items()}
        for kind, verdict in moved:
            kinds[kind] = receptivity.update(dict(kinds.get(kind) or {}), verdict=verdict)
        out[KINDS_KEY] = kinds
        return out

    row = cas_row(store, STATE, change, writer=WRITER)
    for kind, verdict in moved:
        got = standing(row, kind)
        try:
            append_ledger(store, LEDGER_SOURCE, {
                "event": EVENT_LEARNED, "kind": kind, "verdict": verdict,
                "mean": got["mean"], "factor": got["factor"], "at": round(float(now), 3)},
                writer=WRITER)
        except Exception:  # noqa: BLE001
            log.warning("ask worth: the learned row was not written", exc_info=True)
    return len(moved)


#: BRIEF 738 (4): what a line's own denial says its kind's standing came from.
BY_OWN_LINE = "own_line"


def learn_denied_line(store: Any, kind: str, *, now: float, turn: int | None = None) -> bool:
    """BRIEF 738 (4): HIS DENIAL OF A LINE THE ROBOT SPOKE UNPROMPTED COUNTS
    AGAINST THE LINE'S KIND, as a brush-off does (`receptivity.NEGATIVE`).
    Called by `brain.social.own_line` for a line no curiosity names: a
    curiosity's raise is counted by its own reply check (`learn`, 654's
    `declined` and 726's denial), and counting it twice would double the
    loss. One `ask_worth.learned` row. Never raises."""
    from . import receptivity

    if kind not in KINDS:
        return False

    def change(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        kinds = {k: dict(v) for k, v in (out.get(KINDS_KEY) or {}).items()}
        kinds[kind] = receptivity.update(dict(kinds.get(kind) or {}),
                                         verdict=receptivity.NEGATIVE)
        out[KINDS_KEY] = kinds
        return out

    try:
        row = cas_row(store, STATE, change, writer=WRITER)
        got = standing(row, kind)
        append_ledger(store, LEDGER_SOURCE, {
            "event": EVENT_LEARNED, "kind": kind, "verdict": receptivity.NEGATIVE,
            "mean": got["mean"], "factor": got["factor"], "by": BY_OWN_LINE, "turn": turn,
            "at": round(float(now), 3)}, writer=WRITER)
        return True
    except Exception:  # noqa: BLE001 - a reading never costs the turn
        log.warning("ask worth: a denied line was not counted", exc_info=True)
        return False


# --------------------------------------------------------- the misperception

#: Words that say the question rests on what the camera showed.
_SEEN = (r"(on (your|the) desk|in (view|frame)|out of frame|camera|holding|glanc|watching|"
         r"keep (seeing|looking)|looked like|i saw|i've seen|i see|seen\b|turned (his|your) head|"
         r"toward the window|\b(red|green|blue|black|silver|white|yellow|orange|purple)\b|"
         r"over there|on (your|his) (left|right)|on the shelf|come and go|in the room)")
#: Words that say his own words are its ground.
_HIS = (r"(he said|he mentioned|you said|you mentioned|you asked|he asked|he told|you told|"
        r"his words|he called|you called|he named|you named|he read|you read)")
#: Record origins whose ground is never the camera alone.
NOT_SEEN_ORIGINS: frozenset[str] = frozenset({"page", "people"})


def eyes_only(record: Mapping[str, Any] | None, text: str = "") -> bool:
    """Does this question rest only on what its eyes reported, unconfirmed?
    A seen_activity or detector record, or words of seeing with no word of
    his; never one he answered, one citing his turn, or a page's. PURE."""
    rec = record if isinstance(record, Mapping) else {}
    if rec.get("resolved_source") or rec.get("answer"):
        return False
    if str(rec.get("origin") or "") in NOT_SEEN_ORIGINS:
        return False
    cites = rec.get("cites")
    if isinstance(cites, list) and any(isinstance(c, Mapping) and c.get("table") == "turns"
                                       for c in cites):
        return False
    words = strip_tags(text or rec.get("question") or "").lower()
    if re.search(_HIS, words):
        return False
    if str(rec.get("origin") or "") in MOMENT_ORIGINS or rec.get("kind") == "view.object":
        return True
    return bool(re.search(_SEEN, words))


def check_words(note: str) -> str:
    """The raise's words for an eyes-only question: a check of what it saw,
    its own reading and never a fact about his room."""
    #: BRIEF 728: in the first person, as the frame that quotes it.
    return ("This rests only on what my camera seemed to show, and nothing has "
            "confirmed it. I ask it as a check of what I saw: I say plainly what I "
            "think I saw, as my own reading, and ask him whether that is right; "
            f"never as a fact about his room. What I wondered: {note}")


# ------------------------------------------ 726: the camera alone, two doors

#: BRIEF 726. Ryan, 2026-12-01: "The object questions are still very mundane:
#: 'Where does the white phone go when you carry it out of my sight?' and
#: 'You've been typing and reaching for the mouse in bursts ...'". The trace:
#: both rows rested on the camera alone, were kinded "a thing" (no shelf),
#: and were "joined" by the Tier B judgement to a goal and a topic that had
#: nothing to do with them. A ROW RESTING ON THE CAMERA ALONE reaches speech
#: by two doors and no other: it JOINS a held line that is not itself the
#: camera's and shares a subject word with it, or it is UNUSUAL against what
#: is usual here (a weight from the thing's own history). Shut out, it is no
#: candidate at the gate's one crossing; it stays a row, a thought, a topic's
#: work: nothing is deleted.

#: BRIEF 726b: CAMERA-ONLY IS READ FROM THE ITEM'S GROUNDS, FOR EVERY ORIGIN.
#: 728's bench: 9 of 30 items rested on the camera alone and 726 refused one,
#: because 726 read only curiosity records (a notice, a reaction, a connect
#: carry none), and read a record by its words (a regex of his activity and
#: `about_body`), which misfired both ways. Now the reading is the item's
#: GROUNDS, `mind.telling`'s (the same the frame words): an item is camera-only
#: when it carries at least one ground and EVERY one has the camera's standing
#: (`telling.SEEN`: a scene event, a notice, a look's account, a camera's
#: source). His words (`told`), a finding with a source (`found`) and any
#: thought (a detail on his turns, a recall, a reflection) are not the
#: camera's. An item with no ground at all is not camera-only (nothing says
#: the camera is all it has). Where `telling` words no ground of a record's
#: own making, the record's provenance stands in (`_made_grounds`): a glance at
#: a label new to the room and a seen activity's mint are the camera's; a
#: page's question is its armed line's (by the line's refs). The word tests
#: stay only where 720 and 723 use them (a moment of his body's shelf, what a
#: raise quotes and is shown); they decide nothing here.

#: A page line's ref that is a scene event (SEV), not his words.
_SEV_REF = re.compile(r"^(sev[_:]|ledger:|scene)", re.I)
#: A page line's ref that is a turn of his (`t<id>`, `turn:<id>`).
_TURN_REF = re.compile(r"^(?:t|turn:)(\d+)$")
ACTIVITY_PAGE = "activity-"
PAGE_ORIGIN = "page"
KIND_VIEW_OBJECT = "view.object"
VIEW_OBJECT_PREFIX = "curiosity.view.object."
#: The JOINS door: the Tier B score at least this, AND a named held line
#: sharing a subject word (`joins_held`). The score alone opens nothing.
JOINS_DOOR_SCORE = 1
DOOR_JOINS = "joins"
DOOR_UNUSUAL = "unusual"
#: BRIEF 726b: the joins key of a camera-only item with no curiosity record of
#: its own (a notice, a reaction, a connect): its own agenda id, so its one
#: Tier B question is asked of ITS words, never of a family record's.
ITEM_JOINS_PREFIX = "agenda:"
#: BRIEF 726b: the bound rows that are unusual in full: a person arriving
#: (perception's own arrival rows) and a thing new to the room (a glance at a
#: label new to the room, the memory's `view.object` curiosity).
ARRIVAL_EVENTS: frozenset[str] = frozenset({"person.enter", "person.reappear"})


def subject_words(text: Any) -> set[str]:
    """The words that name what a line is about: content words, less 720's
    body, motion, meal, desk and function vocabulary and a question's frame.
    PURE."""
    from . import topics

    return {w for w in topics.words(strip_tags(text).lower())
            if w not in _VOCAB and w not in _NOT_SUBJECT}


#: Words that name no subject: the camera's own verbs and frame, and the
#: frame of a question.
_NOT_SUBJECT = frozenset("""carry carries carrying carried frame sight view burst bursts
minute minutes time times each inside given quick question about where what when goes
went whether thing things something kind sort while""".split())


def joins_held(question: Any, line: Any) -> set[str]:
    """The subject words a question shares with a held line. PURE."""
    return subject_words(question) & subject_words(line)


#: BRIEF 740 (4): a reaction that FOLLOWS a person's arrival (design 3.5's
#: consequential class): a `person.enter` or `person.reappear` row this long
#: before the reaction is judged. The reaction's own shelf.
FOLLOWS_ARRIVAL_S = 120.0
ARRIVAL_SOURCE = "perception"


def followed_arrival(store: Any, at: float, *, within_s: float = FOLLOWS_ARRIVAL_S) -> bool:
    """BRIEF 740 (4): did a person arrive (`ARRIVAL_EVENTS`, the perception
    ledger) within `within_s` before `at`? One bounded read by time. Never
    raises (a failed read is no arrival)."""
    from .common import iso

    lo, hi = iso(float(at) - float(within_s)), iso(float(at))
    try:
        rows = store.read_sql(
            "SELECT id FROM ledger WHERE source = ? AND ts >= ? AND ts <= ? AND "
            "json_extract(json, '$.event') IN (?, ?) ORDER BY id DESC LIMIT 1",
            (ARRIVAL_SOURCE, lo, hi, *sorted(ARRIVAL_EVENTS)))
    except Exception:  # noqa: BLE001 - a read that fails is no arrival
        log.warning("ask worth: the arrivals could not be read", exc_info=True)
        return False
    return bool(list(rows or ()))


def camera_grounds(grounds: Sequence[Any]) -> bool:
    """BRIEF 726b: at least one ground, and every one the camera's standing.
    PURE. (726c reads camera-only with `camera_alone`, which lets a ground
    that does not bear on the item's point stand aside.)"""
    from . import telling

    return bool(grounds) and all(getattr(g, "standing", "") == telling.SEEN for g in grounds)


#: BRIEF 726c: a thought's source that says it rests on his words (726's
#: `_HIS_PIECE`): his turns by id, a recall, his day notes, a fact of his.
_HIS_PIECE = re.compile(r"(\bturns? \d|his turns?|recall|day notes|he said|you said|"
                        r"his words|\bfact\b|\btold\b)", re.I)
#: His turns a thought's source names (`turn 41984`, `turns 41980-41984`).
_TURN_IDS = re.compile(r"\bturns?\s+(\d+)(?:\s*[-\u2013]\s*(\d+))?", re.I)
#: How many of his turns a range in a source is read for (726's).
TURNS_READ = 12
#: A page line's ref that is a fact of his (`fact.<who>.<...>`).
_FACT_REF = re.compile(r"^fact[.:]", re.I)


def bears_on(point: Any, text: Any) -> bool:
    """BRIEF 726c: DOES A GROUND BEAR ON THE ITEM'S OWN POINT: does its text
    share a subject word (`subject_words`, the JOINS door's measure) with
    it? PURE."""
    return bool(subject_words(point) & subject_words(text))


def _rested_on(store: Any, g: Any) -> list[str] | None:
    """BRIEF 726c: the words of his, or of a sourced finding, a THOUGHT rests
    on, as text: the turns its source names; a curiosity row a page line
    cites, by that row's own told and found grounds. `None` when it rests on
    words of his that cannot be read (726: then taken as bearing). `[]` when
    it rests on nothing told or found (a reflection, its own reasoning)."""
    from . import telling

    source, ref = str(getattr(g, "source", "") or ""), str(getattr(g, "ref", "") or "")
    if ref.startswith("curiosity."):
        row = _record(store, ref) or {}
        return [str(x.text or "") for x in telling.record_grounds(store, row)
                if x.standing in (telling.TOLD, telling.FOUND)]
    if _FACT_REF.search(ref):
        return None
    if not _HIS_PIECE.search(source):
        return []
    ids: list[int] = []
    for m in _TURN_IDS.finditer(source):
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) else lo
        ids.extend(range(lo, min(hi, lo + TURNS_READ - 1) + 1))
    texts = [t.text for t in (telling.his_turn(store, i) for i in ids[:TURNS_READ]) if t]
    return texts or None


#: BRIEF 741b, planning's ruling (b): how many content words a tell must
#: share with what it read for the reading to clear the camera.
FOUND_TELL_WORDS = 2


def _found_words(store: Any, g: Any) -> set[str]:
    """BRIEF 741b: a found ground's words: the logged result of the web call
    it is (`tool_calls:<id>`), else its own text."""
    from . import telling

    ref = str(getattr(g, "ref", "") or "")
    text = str(getattr(g, "text", "") or "")
    if ref.startswith("tool_calls:") and ref[11:].isdigit():
        try:
            rows = store.query("tool_calls", where={"id": int(ref[11:])}, limit=1)
            result = (rows[0] if rows else {}).get("result")
            if isinstance(result, Mapping):
                text = " ".join(str(result.get(f) or "") for f in ("title", "text")) or text
        except Exception:  # noqa: BLE001 - its own text stands
            log.warning("ask worth: the logged read was not read", exc_info=True)
    return telling._content(text)


def found_clears(store: Any, g: Any, point: Any, form: str,
                 seen_words: set[str]) -> bool:
    """BRIEF 741b, PLANNING'S RULING: DOES WHAT IT READ CLEAR THE CAMERA? By
    the item's form. (a) An `ask` about him: never; what its own search read
    (boom-arm noise) says nothing of what he was doing. (b) A `tell`: only
    when its note states the finding: `FOUND_TELL_WORDS` content words or
    more shared with the read's logged title or text, one not in the seen
    rows. Any other form keeps 726c's `bears_on`."""
    from . import telling

    if form == telling.ASK:
        return False
    if form == telling.TELL:
        shared = telling._content(point) & _found_words(store, g)
        return len(shared) >= FOUND_TELL_WORDS and bool(shared - seen_words)
    text = str(getattr(g, "text", "") or "").strip()
    return not text or bears_on(point, text)


def clears_camera(store: Any, g: Any, point: Any) -> bool:
    """BRIEF 726c: DOES THIS GROUND CLEAR CAMERA-ONLY for an item whose own
    point is `point`? The camera's never does. His words (`told`) and a
    sourced finding (`found`) do only when they bear on the point
    (`bears_on`; with no words to read, they are taken as bearing). A
    thought does only when it itself rests on words of his or a finding that
    bear on the point (`_rested_on`); one resting on nothing told or found
    does not."""
    from . import telling

    standing = str(getattr(g, "standing", "") or "")
    if standing == telling.SEEN:
        return False
    #: 766 (9): room speech is not his telling. An overheard ground beside
    #: the camera's leaves the item camera and overheard, never cleared (758
    #: asks an overheard-only item as overheard).
    if standing in (telling.OVERHEARD, telling.HEARD):
        return False
    if standing == telling.THOUGHT:
        rested = _rested_on(store, g)
        if rested is None:
            return True
        return any(bears_on(point, t) for t in rested)
    text = str(getattr(g, "text", "") or "").strip()
    return not text or bears_on(point, text)


def camera_alone(store: Any, grounds: Sequence[Any], point: Any, form: str = "") -> bool:
    """BRIEF 726c: CAMERA-ONLY BY THE GROUNDS THAT BEAR ON THE POINT: at least
    one ground of the camera's standing, and none that clears it
    (`clears_camera`). A told line attached to a camera question about
    something else leaves it camera-only. BRIEF 741b: a found ground clears
    it by the item's `form` (`found_clears`)."""
    from . import telling

    seen = [g for g in grounds if getattr(g, "standing", "") == telling.SEEN]
    if not seen:
        return False
    seen_words: set[str] = set()
    for g in seen:
        seen_words |= telling._content(getattr(g, "text", ""))
    for g in grounds:
        if getattr(g, "standing", "") == telling.FOUND and form:
            if found_clears(store, g, point, form, seen_words):
                return False
        elif clears_camera(store, g, point):
            return False
    return True


def record_form(record: Mapping[str, Any]) -> str:
    """BRIEF 741b: a curiosity record's form as `telling.form_of` gives its
    item's: a topic row is asked when it is a question with no sourced
    detail and told otherwise; any other row is asked when it is a question
    and told otherwise. PURE but for the clock `sourced_details` reads."""
    from . import telling

    question = telling._is_question(record)
    if record.get("topic"):
        return telling.ASK if question and not telling.sourced_details(record) \
            else telling.TELL
    return telling.ASK if question else telling.TELL


def own_key(row: Mapping[str, Any]) -> str:
    """The curiosity record the item IS (its `store_key`), or "". A family is
    not the item: a connect filed under a curiosity rests on its own event."""
    key = str(row.get("store_key") or "")
    return key if key.startswith("curiosity.") else ""


def joins_key(row: Mapping[str, Any]) -> str:
    """BRIEF 726b: where a camera-only item's one Tier B answer is kept: its
    own record's key, else its own agenda id (`ITEM_JOINS_PREFIX`)."""
    return own_key(row) or f"{ITEM_JOINS_PREFIX}{row.get('id') or ''}"


def decision_of(row: Mapping[str, Any]) -> dict[str, Any]:
    """The refs an agenda row carries, as the act's decision carries them to
    `telling.grounds` (`agenda.to_candidate`'s meta). PURE."""
    return {"origin": str(row.get("origin") or ""),
            "store_key": str(row.get("store_key") or ""),
            "candidate_why": str(row.get("why") or row.get("origin") or ""),
            "event_id": str(row.get("event_id") or ""),
            "event_text": str(row.get("event_text") or "")}


def _page_line_grounds(store: Any, record: Mapping[str, Any], key: str) -> list[Any]:
    """A page's question rests on the gap line it armed: each ref of the line
    by its standing (a scene event's is seen, a turn of his told, anything
    else -- a curiosity, a fact, a row of its own -- a thought); a line with
    no refs is the page's: the camera's on a page a seen activity made, a
    thought on any other."""
    from . import pages, telling

    pid = str(record.get("about") or "")
    if not pid:
        return []
    page = read_state(store, pages.page_key(pid)) or {}
    line = ""
    for ask in dict(page.get("asks") or {}).values():
        if isinstance(ask, Mapping) and str(ask.get("key") or "") == key:
            line = str(ask.get("line") or "")
            break
    if not line:
        return []
    refs: list[str] = []
    for item in page.get("unsure") or ():
        if isinstance(item, Mapping) and str(item.get("text") or "") == line:
            refs = [str(r) for r in (item.get("refs") or ())]
    if not refs:
        seen = str(page.get("name") or pid).startswith(ACTIVITY_PAGE)
        return [telling.Ground(standing=telling.SEEN if seen else telling.THOUGHT, text=line)]
    out = []
    for ref in refs:
        if _SEV_REF.search(ref):
            out.append(telling.Ground(standing=telling.SEEN, text=line, ref=ref))
        elif _TURN_REF.match(ref):
            #: BRIEF 726c: his turn's own words, so 726c reads whether they
            #: bear on the question; an unread turn keeps the line's words.
            turn = telling.his_turn(store, _TURN_REF.match(ref).group(1))
            out.append(turn or telling.Ground(standing=telling.TOLD, text=line, ref=ref))
        else:
            out.append(telling.Ground(standing=telling.THOUGHT, text=line, ref=ref))
    return out


def _made_grounds(store: Any, record: Mapping[str, Any], key: str) -> list[Any]:
    """The grounds of a record's own making that `telling` does not word: a
    glance at a label new to the room and a seen activity's mint are the
    camera's sighting; a page's question is its armed line's."""
    from . import telling

    origin = str(record.get("origin") or "")
    if record.get("kind") == KIND_VIEW_OBJECT or key.startswith(VIEW_OBJECT_PREFIX) \
            or origin in MOMENT_ORIGINS:
        return [telling.Ground(standing=telling.SEEN, text=strip_tags(record.get("question")))]
    if origin == PAGE_ORIGIN:
        return _page_line_grounds(store, record, key)
    return []


def camera_only(store: Any, record: Mapping[str, Any] | None, key: str = "") -> bool:
    """BRIEF 726b: DOES THIS CURIOSITY RECORD REST ON THE CAMERA ALONE, by
    its grounds (`telling`'s, and its own making's, `_made_grounds`)? BRIEF
    726c: a ground of his or a finding counts only when it bears on the
    record's own question (`camera_alone`). Never raises (an unreadable
    ground is not the camera's)."""
    from . import telling

    rec = record if isinstance(record, Mapping) else {}
    if not rec:
        return False
    try:
        found = telling.record_grounds(store, rec) + _made_grounds(store, rec, key)
        return camera_alone(store, found, strip_tags(rec.get("question")),
                            record_form(rec))
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the grounds of %s were not read", key, exc_info=True)
        return False


def own_line_seen(store: Any, record: Mapping[str, Any] | None) -> bool:
    """BRIEF 741b (3): IS THIS ROW THE ROBOT'S OWN LINE ABOUT WHAT THE CAMERA
    SAW? Read off the grounds its line was minted on alone (its `cites`, a
    close look's `seen_line`, its own making's, `_made_grounds`), never its
    later work: at least one is the camera's and none is his, room speech or
    a finding. 726's JOINS door takes only a held line that is not the
    camera's, and such a line is the camera's whatever it later worked out
    ("You grabbed the boom again ..." was an IDEA a scene pass minted on SEV
    7967167, "grabs the microphone arm"). Never raises."""
    from . import telling

    rec = record if isinstance(record, Mapping) else {}
    if not rec:
        return False
    try:
        minted = {k: rec.get(k) for k in ("question", "origin", "kind", "cites", "seen_line",
                                          "about")}
        minted["origin"] = ""  # no fallback reflection: its line, not its work
        found = [g for g in telling.record_grounds(store, minted)
                 if g.standing != telling.THOUGHT]
        found += _made_grounds(store, rec, "")
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the minted grounds were not read", exc_info=True)
        return False
    standings = {getattr(g, "standing", "") for g in found}
    return telling.SEEN in standings and not standings & {
        telling.TOLD, telling.OVERHEARD, telling.FOUND}


def point_of(store: Any, row: Mapping[str, Any]) -> str:
    """BRIEF 726c: an item's own point, in words, for an item with no record
    of its own: a goal's finding is the goal's title and what it found; any
    other (a notice, a reaction, a connect) its own words, as the JOINS door
    asks them (`unjoined`). Never raises."""
    key = str(row.get("store_key") or "")
    from . import goals

    if key.startswith(goals.FINDING_KEY_PREFIX):
        try:
            found = goals.finding_substance(store, key) or {}
        except Exception:  # noqa: BLE001
            found = {}
        texts = list(found.get("texts") or ())
        words = " ".join(x for x in (str(found.get("title") or ""), *texts[:1]) if x)
        if words:
            return words
    return strip_tags(row.get("event_text") or row.get("subject"))


def camera_of(store: Any, row: Mapping[str, Any]) -> bool:
    """BRIEF 726b: DOES THIS AGENDA ITEM REST ON THE CAMERA ALONE, for every
    origin: an item that is a curiosity record by that record
    (`camera_only`); any other (a notice, a reaction, a connect, a goal's
    finding, the night's note) by `telling.all_grounds` of the refs it
    carries. Never raises."""
    from . import telling

    own = own_key(row)
    try:
        if own:
            record = _record(store, own)
            return camera_only(store, record, own) if record else False
        decision = decision_of(row)
        return camera_alone(store, telling.all_grounds(store, decision),
                            point_of(store, row), telling.form_of(store, decision))
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the grounds of %s were not read", row.get("id"), exc_info=True)
        return False


def unusual_of(store: Any, record: Mapping[str, Any] | None, key: str = "") -> float:
    """BRIEF 726 (a) UNUSUAL, a weight in [0, 1] from the thing's own history:
    a glance at a label new to the room (444/448's rule) is 1.0; a seen
    activity is one over its sightings in the what-is-usual ledger
    (`seen_activity.known`: first seen, 1.0; seen every day, near nothing);
    anything else the camera saw is what is usual here, 0.0 (381's rule:
    unknown is never novel). Never raises."""
    rec = record if isinstance(record, Mapping) else {}
    if rec.get("kind") == KIND_VIEW_OBJECT or key.startswith(VIEW_OBJECT_PREFIX):
        return 1.0
    about = str(rec.get("about") or "")
    if str(rec.get("origin") or "") in MOMENT_ORIGINS and about.startswith(ACTIVITY_PAGE):
        from . import seen_activity

        try:
            known = seen_activity.known(read_state(store, seen_activity.LEDGER_STATE) or {},
                                        read_state(store, seen_activity.DAY_STATE) or {})
        except Exception:  # noqa: BLE001
            log.warning("ask worth: the seen-activity ledger was not read", exc_info=True)
            return 0.0
        phrase = about[len(ACTIVITY_PAGE):].replace("-", " ").strip()
        count = int(as_float((known.get(phrase) or {}).get("count")))
        return round(1.0 / max(1, count), 4)
    return 0.0


def unusual_bound(store: Any, row: Mapping[str, Any]) -> float:
    """BRIEF 726b: UNUSUAL for an item bound to a row (a notice, a reaction, a
    connect's event), from the thing's own measure: a reaction above the
    detector's strong band on novelty and salience (382's `strong`), a notice
    whose novelty is full (592: nothing it has seen or said is nearer than two
    unrelated scenes; its want is novelty x the origin's top), a person
    arriving (`ARRIVAL_EVENTS`) and a thing new to the room (a `view.object`
    glance) are 1.0; any other scene event is what is usual here, 0.0 (381's
    rule). Never raises."""
    from . import agenda

    if str(row.get("immediate") or "") == agenda.IMMEDIATE_STRONG:
        return 1.0
    top = agenda.VALUE_BY_ORIGIN.get("notice", 0.0)
    if str(row.get("origin") or "") == "notice" and top and as_float(row.get("value")) >= top:
        return 1.0
    ident = str(row.get("event_id") or "").strip()
    if not ident.isdigit():
        return 0.0
    try:
        rows = store.query("ledger", where={"id": int(ident)}, limit=1) or ()
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the bound row %s was not read", ident, exc_info=True)
        return 0.0
    row = rows[0] if rows else None
    body = row.get("json") if isinstance(row, Mapping) else None
    if not isinstance(body, Mapping):
        return 0.0
    source, event = str(row.get("source") or ""), str(body.get("event") or "")
    if source == "perception" and event in ARRIVAL_EVENTS:
        return 1.0
    if source == "memory" and event == "note_curiosity" and body.get("kind") == KIND_VIEW_OBJECT:
        return 1.0
    return 0.0


def _stamp_camera(store: Any, row: dict[str, Any]) -> None:
    """BRIEF 726b: the item's camera reading by its grounds, and, when it is
    the camera's, how unusual the thing is: its own record's history, else
    the row it is bound to."""
    camera = camera_of(store, row)
    row[CAMERA_FIELD] = camera
    row[CAMERA_BY_FIELD] = CAMERA_BY_GROUNDS
    unusual = None
    if camera:
        own = own_key(row)
        unusual = (unusual_of(store, _record(store, own), own) if own
                   else unusual_bound(store, row))
        #: 726 (2): no origin exempts it from 711's check of what it saw.
        row[EYES_FIELD] = True
    row[UNUSUAL_FIELD] = unusual


def restamp_camera(store: Any, state: dict[str, Any]) -> int:
    """BRIEF 726b: an item read camera-only at its first touch is read again at
    the collect (the ten-minute job, never the tick): a ground of his or a
    sourced finding added since makes it not the camera's. Returns how many
    rows changed."""
    rows = [dict(r) for r in (state.get("items") or ()) if isinstance(r, Mapping)]
    changed = 0
    for row in rows:
        if row.get(CAMERA_FIELD) is not True:
            continue
        if not camera_of(store, row):
            row[CAMERA_FIELD] = False
            row[UNUSUAL_FIELD] = None
            key = sighting_key(row)
            row[EYES_FIELD] = eyes_only(_record(store, key)) if key else False
            changed += 1
    if changed:
        state["items"] = rows
    return changed


def sighting_key(row: Mapping[str, Any]) -> str:
    from . import sighting

    return sighting.source_key(row)


def door_of(row: Mapping[str, Any], joined: Mapping[str, Any] | None) -> tuple[str, float]:
    """BRIEF 726: a camera-only row's door and its weight: `("joins", 1.0)`
    when the Tier B answer named a held line sharing a subject word,
    `("unusual", w)` for an unusual thing's weight, else `("", 0.0)`: no
    candidate. PURE."""
    j = joined if isinstance(joined, Mapping) else {}
    #: BRIEF 726b: a reaction 382 made immediate because its event matched a
    #: turn of his by the bind's own score joins what he said.
    from . import agenda

    if str(row.get("immediate") or "") == agenda.IMMEDIATE_CONVERSATION:
        return DOOR_JOINS, 1.0
    score = j.get("score")
    if (isinstance(score, (int, float)) and not isinstance(score, bool)
            and score >= JOINS_DOOR_SCORE and j.get("shares")):
        return DOOR_JOINS, 1.0
    unusual = as_float(row.get(UNUSUAL_FIELD))
    if unusual > 0.0:
        return DOOR_UNUSUAL, unusual
    return "", 0.0


def note_denied(store: Any, key: str, *, turn_id: int, now: float) -> bool:
    """BRIEF 726 ruling (1): his reply denied the question's premise. Kept on
    the row: the kind's standing reads it as a brush-off (`learn`)."""
    entry = {"turn": int(turn_id), "at": round(float(now), 3)}

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if row is None else {**row, DENIED_FIELD: entry}

    try:
        return cas_row(store, key, change, writer=WRITER) is not None
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the denial on %s was not kept", key, exc_info=True)
        return False


# ---------------------------------------------------------------- the record

KIND_FIELD = "ask_kind"
MOMENT_FIELD = "ask_moment_ts"
EYES_FIELD = "ask_eyes_only"
#: BRIEF 723: a passing moment about his body (`body_of`), on the item row.
BODY_FIELD = "ask_body"
JOINS_FIELD = "ask_joins"
#: BRIEF 726: the row rests on the camera alone (`camera_only`), and how
#: unusual the thing it saw is (`unusual_of`), both stamped at first touch.
CAMERA_FIELD = "ask_camera"
UNUSUAL_FIELD = "ask_unusual"
#: BRIEF 726b: how the camera reading was made: `CAMERA_BY_GROUNDS` (the
#: item's grounds). A row read before 726b (by its words) is read again once.
CAMERA_BY_FIELD = "ask_camera_by"
CAMERA_BY_GROUNDS = "grounds"
#: BRIEF 726: his reply denied the question's premise (`note_denied`).
DENIED_FIELD = "ask_premise_denied"
#: BRIEF 740 (3): the best standing among the record's grounds (`told`,
#: `found`, `thought`, `seen`, or "" with none), stamped at first touch; a
#: cold ask's `consequence` reads it (`agenda.consequence`).
GROUND_FIELD = "ask_ground"
#: The best first: his told line, then a source, a thought, the camera.
GROUND_ORDER: tuple[str, ...] = ("told", "found", "thought", "seen")
#: BRIEF 758: the ground of a question on overheard speech alone.
HEARD_GROUND = "heard"
#: BRIEF 740 (3): the kinds that are his person, plan or project (a cold ask
#: about one weighs as a told line does).
HIS_KINDS: frozenset[str] = frozenset({PERSON, EVENT, WORK})
#: What `agenda.add`'s upsert carries over from the row it replaces.
ITEM_FIELDS = (KIND_FIELD, MOMENT_FIELD, EYES_FIELD, BODY_FIELD, CAMERA_FIELD, UNUSUAL_FIELD,
               CAMERA_BY_FIELD, GROUND_FIELD)


def ground_of(store: Any, record: Mapping[str, Any] | None, key: str = "") -> str:
    """BRIEF 740 (3): the best standing among a curiosity record's grounds
    (`telling.record_grounds` and its own making's, `_made_grounds`), by
    `GROUND_ORDER`; "" with none. A turn of his heard in the room counts as
    `thought`, a fact it keeps as `found`. Never raises."""
    from . import telling

    rec = record if isinstance(record, Mapping) else {}
    if not rec:
        return ""
    try:
        found = telling.record_grounds(store, rec) + _made_grounds(store, rec, key)
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the grounds of %s were not read", key, exc_info=True)
        return ""
    #: BRIEF 758: overheard speech alone (with at most its own thought) is
    #: `heard`, which a cold ask prices as a thought whatever its kind.
    standings = {g.standing for g in found}
    if standings & {telling.OVERHEARD, telling.HEARD} and standings <= {
            telling.OVERHEARD, telling.HEARD, telling.THOUGHT}:
        return HEARD_GROUND
    alias = {telling.KEPT: "found", telling.OVERHEARD: "thought", telling.HEARD: "thought",
             telling.SAID: "thought"}
    have = {alias.get(g.standing, g.standing) for g in found}
    return next((s for s in GROUND_ORDER if s in have), "")


def _record(store: Any, key: str) -> dict[str, Any] | None:
    from . import sighting

    return sighting._record(store, key)


def moment_of(record: Mapping[str, Any] | None) -> float | None:
    rec = record if isinstance(record, Mapping) else {}
    return epoch(rec.get("first_seen") or rec.get("created_at"))


def stamp(store: Any, state: dict[str, Any]) -> int:
    """FIRST TOUCH (`agenda.load`, beside 668's ground): every item row not
    stamped yet gets its record's kind, moment and eyes-only reading. READS
    the record and never writes it: `load` runs inside the moment's tick,
    whose read-ahead a record write would spoil (557c); the record gets its
    kind at the collect (`stamp_records`). An item with no curiosity record is
    stamped `""` and is never read for it again. Returns how many it stamped."""
    from . import sighting

    rows = [dict(r) for r in (state.get("items") or ()) if isinstance(r, Mapping)]
    stamped = 0
    for row in rows:
        if KIND_FIELD in row:
            #: BRIEF 726b: an item stamped before 726b (or before 726) is read
            #: for the camera by its grounds once.
            if row.get(CAMERA_BY_FIELD) != CAMERA_BY_GROUNDS:
                _stamp_camera(store, row)
                stamped += 1
            #: BRIEF 723: a passing moment or a thing stamped before 723 is
            #: read for its body once.
            #: BRIEF 740 (3): a row stamped before 740 is read for its ground
            #: once.
            if GROUND_FIELD not in row:
                key = sighting.source_key(row)
                row[GROUND_FIELD] = ground_of(store, _record(store, key) if key else None, key)
                stamped += 1
            if row.get(KIND_FIELD) in (PASSING, THING) and BODY_FIELD not in row:
                key = sighting.source_key(row)
                record = (_record(store, key) if key else None) or {}
                body = body_of(record.get("question") or row.get("subject"),
                               str(record.get("origin") or ""), str(row.get("origin") or ""))
                row[BODY_FIELD] = body
                if body:
                    row[KIND_FIELD] = PASSING
                    row[MOMENT_FIELD] = (row.get(MOMENT_FIELD) or moment_of(record)
                                         or as_float(row.get("created_ts")) or None)
                stamped += 1
            continue
        key = sighting.source_key(row)
        record = _record(store, key) if key else None
        if record is None:
            row[KIND_FIELD] = ""
            row[GROUND_FIELD] = ""
            #: BRIEF 726b: an item with no curiosity record (a notice, a
            #: reaction, a connect, a goal's finding) is read by its grounds.
            _stamp_camera(store, row)
            stamped += 1
            continue
        kind = str(record.get(KIND_FIELD) or "")
        words_, origins = (record.get("question") or row.get("subject"),
                           (str(record.get("origin") or ""), str(row.get("origin") or "")))
        if kind not in KINDS:
            kind = kind_of(words_, *origins)
        #: BRIEF 723: a moment of his body is a passing moment (720's rule).
        body = kind in (PASSING, THING) and body_of(words_, *origins)
        row[KIND_FIELD] = PASSING if body else kind
        row[BODY_FIELD] = body
        row[MOMENT_FIELD] = moment_of(record) or as_float(row.get("created_ts")) or None
        row[EYES_FIELD] = eyes_only(record)
        #: BRIEF 740 (3): its best ground, for a cold ask's consequence.
        row[GROUND_FIELD] = ground_of(store, record, key)
        #: BRIEF 726: does it rest on the camera alone (726b: by its
        #: grounds), and how unusual is it.
        _stamp_camera(store, row)
        stamped += 1
    if stamped:
        state["items"] = rows
    return stamped


def stamp_records(store: Any, state: Mapping[str, Any]) -> int:
    """A CURIOSITY CARRIES ITS KIND: each record an item stands on gets the
    item's kind, once (`agenda.collect`, the ten-minute job, never the tick).
    Returns how many records it wrote. Never raises."""
    from . import sighting

    wrote = 0
    for row in state.get("items") or ():
        if not isinstance(row, Mapping):
            continue
        kind = str(row.get(KIND_FIELD) or "")
        key = sighting.source_key(row)
        if kind in KINDS and key:
            wrote += _stamp_record(store, key, kind)
    return wrote


def _stamp_record(store: Any, key: str, kind: str) -> int:
    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or row.get(KIND_FIELD) in KINDS:
            return None
        return {**row, KIND_FIELD: kind}

    try:
        return int(cas_row(store, key, change, writer=WRITER) is not None)
    except Exception:  # noqa: BLE001 - a kind unstamped is stamped at the next collect
        log.warning("ask worth: the kind of %s was not stamped", key, exc_info=True)
        return 0


def faded(row: Mapping[str, Any], *, now: float) -> bool:
    """A passing moment past `PASSING_LET_GO_S`, or a moment of his body past
    `BODY_LET_GO_S` (723): not due. PURE."""
    if str(row.get(KIND_FIELD) or "") != PASSING:
        return False
    at = as_float(row.get(MOMENT_FIELD))
    return bool(at) and float(now) - at >= let_go_s(row)


def factor(row: Mapping[str, Any], state: Mapping[str, Any] | None, *,
           now: float) -> dict[str, Any] | None:
    """The worth of this agenda row now: `{kind, age_s, shelf, joins, joins_why,
    standing, product}`, or None for an item with no kind (no curiosity
    record: nothing scales it) unless it rests on the camera alone (726b: then
    its doors, `kind` ""). PURE over the row and the state row."""
    from . import sighting

    kind = str(row.get(KIND_FIELD) or "")
    #: BRIEF 726: A ROW ON THE CAMERA ALONE passes one of two doors or is no
    #: candidate (`agenda.to_candidate` reads `camera` and `door`). 726b: its
    #: one Tier B answer is its own (`joins_key`), never a family record's.
    camera = bool(row.get(CAMERA_FIELD))
    joined = ((state or {}).get(JOINS_KEY) or {}).get(
        joins_key(row) if camera else sighting.source_key(row)) or {}
    score = joined.get("score") if isinstance(joined, Mapping) else None
    if kind not in KINDS:
        if not camera:
            return None
        #: BRIEF 726b: an item with no curiosity record that rests on the
        #: camera alone (a notice, a reaction, a connect): the doors only.
        door, weight = door_of(row, joined)
        return {"kind": "", "body": False, "age_s": None, "shelf": 1.0, "joins": 1.0,
                "joins_score": score, "joins_why": joined.get("why") if joined else None,
                "standing": 1.0, "standing_mean": None,
                "eyes_only": bool(row.get(EYES_FIELD)),
                "camera": True, "door": door, "door_weight": round(weight, 4),
                "product": round(weight, 6)}
    at = as_float(row.get(MOMENT_FIELD))
    age = max(0.0, float(now) - at) if at else None
    body = bool(row.get(BODY_FIELD))
    shelf = shelf_factor(kind, age, body=body)
    joins = joins_factor(score)
    stand = standing(state, kind)
    door, weight = door_of(row, joined) if camera else (None, 1.0)
    return {"kind": kind, "body": body, "age_s": None if age is None else round(age, 1),
            "shelf": round(shelf, 4), "joins": round(joins, 4),
            "joins_score": score, "joins_why": joined.get("why") if joined else None,
            "standing": stand["factor"], "standing_mean": stand["mean"],
            "eyes_only": bool(row.get(EYES_FIELD)),
            "camera": camera, "door": door, "door_weight": round(weight, 4),
            "product": round(shelf * joins * stand["factor"] * weight, 6)}


def shut(worth_of: Mapping[str, Any] | None) -> bool:
    """BRIEF 726: a camera-only row that passed neither door. PURE."""
    return bool(worth_of) and bool(worth_of.get("camera")) and not worth_of.get("door")


def read(store: Any) -> dict[str, Any]:
    """The state row, or {}. Never raises."""
    try:
        return dict(read_state(store, STATE) or {})
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the state row could not be read", exc_info=True)
        return {}


def note_joins(store: Any, key: str, score: int, why: str, *, now: float,
               held: str = "", question: str = "") -> bool:
    """The one Tier B question's answer, kept on the curiosity's own row and
    in the state row the gate reads once a tick. BRIEF 726: with the held
    line it named (`held`, never a camera-only one: `ask_worth.held` leaves
    them out) and the subject words it shares with the question (`shares`):
    the JOINS door of a camera-only row."""
    entry: dict[str, Any] = {"score": int(score), "why": str(why or "")[:240],
                             "at": round(float(now), 3), "held": str(held or "")[:240],
                             "shares": sorted(joins_held(question, held)) if held else []}

    def on_record(row: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if row is None else {**row, JOINS_FIELD: entry}

    def on_state(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        out[JOINS_KEY] = {**dict(out.get(JOINS_KEY) or {}), key: entry}
        return out

    cas_row(store, key, on_record, writer=WRITER)
    ok = cas_row(store, STATE, on_state, writer=WRITER) is not None
    try:
        append_ledger(store, LEDGER_SOURCE, {"event": EVENT_JOINED, "score": int(score),
                                             "at": round(float(now), 3)}, writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the joined row was not written", exc_info=True)
    return ok


def unjoined(store: Any, state: Mapping[str, Any] | None = None) -> list[tuple[str, str]]:
    """`(record key, question)` for each curiosity standing on the agenda (a
    kind stamped, not a raw item) whose joins is not yet asked: the moment it
    FIRST becomes a candidate to raise, never when minted. BRIEF 726b: and
    `(joins_key, its words)` for each item on the camera alone with no record
    of its own."""
    from . import agenda, sighting

    joins_of = dict((state if state is not None else read(store)).get(JOINS_KEY) or {})
    done = set(joins_of.keys())
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for row in agenda.load(store).get("items") or ():
        if not isinstance(row, Mapping) or agenda.is_raw(row):
            continue
        #: BRIEF 726b: an item on the camera alone with no record of its own
        #: (a notice, a reaction, a connect) is asked of its own words, under
        #: its own key, so its JOINS door can open.
        if row.get(CAMERA_FIELD) and not own_key(row):
            key = joins_key(row)
            question = strip_tags(row.get("event_text") or row.get("subject"))
            if not question or key in seen or "held" in (joins_of.get(key) or {}):
                continue
            seen.add(key)
            out.append((key, question))
            continue
        if str(row.get(KIND_FIELD) or "") not in KINDS:
            continue
        key = sighting.source_key(row)
        #: BRIEF 726: a camera-only row judged before 726 named no held line:
        #: asked again, once, so its JOINS door can open.
        stale = bool(row.get(CAMERA_FIELD)) and "held" not in (joins_of.get(key) or {})
        if not key or (key in done and not stale) or key in seen:
            continue
        record = _record(store, key)
        if record is None:
            continue
        seen.add(key)
        out.append((key, strip_tags(record.get("question") or row.get("subject"))))
    return out


__all__ = [
    "FOLLOWS_ARRIVAL_S", "followed_arrival",
    "GROUND_FIELD", "GROUND_ORDER", "HIS_KINDS", "ground_of",
    "CAMERA_FIELD", "DENIED_FIELD", "DOOR_JOINS", "DOOR_UNUSUAL", "UNUSUAL_FIELD",
    "camera_only", "door_of", "joins_held", "learn_denied_line", "note_denied", "shut",
    "subject_words",
    "unusual_of",
    "ARRIVAL_EVENTS", "CAMERA_BY_FIELD", "CAMERA_BY_GROUNDS", "ITEM_JOINS_PREFIX",
    "camera_grounds", "camera_of", "decision_of", "joins_key", "own_key", "own_line_seen",
    "restamp_camera",
    "unusual_bound",
    "TURNS_READ", "bears_on", "camera_alone", "clears_camera", "point_of",
    "BODY_DISCOUNT", "BODY_FIELD", "BODY_HALF_LIFE_S", "BODY_LET_GO_S", "DUE_BODY_FADED",
    "about_body", "body_moment", "body_of", "fade_reason", "finding_let_go", "half_life_s",
    "let_go_s", "words",
    "DUE_FADED", "EVENT", "EVENT_JOINED", "EVENT_LEARNED", "EYES_FIELD", "ITEM_FIELDS",
    "JOINS_FIELD", "JOINS_KEY", "JOINS_RANGE", "KINDS", "KINDS_KEY", "KIND_FIELD",
    "LASTING", "MOMENT_FIELD", "OWN", "PASSING", "PASSING_DISCOUNT", "PASSING_HALF_LIFE_S",
    "PASSING_LET_GO_S", "PERSON", "STATE", "THING", "WORK", "check_words", "eyes_only",
    "factor", "faded", "joins_factor", "kind_of", "learn", "moment_of", "note_joins", "read",
    "shelf_factor", "stamp", "stamp_records", "standing", "strip_tags", "unjoined", "verdict_of",
]
