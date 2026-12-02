"""BRIEF 720: a passing gesture is not a thing to remark on.

Ryan, 2026-12-01 01:58Z: the robot greeted him with "Back from eating and
brushing your teeth, I see." Results 720 part 1: nothing was invented. The
reply was SHOWN it: a Just-noticed line twenty minutes old ("he stops eating
and looks up from the bowl") and five faint, unconfirmed Happening lines, one
of them a cup misread as a toothbrush (sev 8022048, scored the highest novelty
of the five for being new). This module decides which of the camera's lines
ride a reply or greeting, and how they are worded. PURE: no store, no clock.

THREE RULES, each a function here and each read by `blocks.render_room` and
`blocks.pick_noticed`:

* (a) THE KIND. 711's kind rule (`mind/src/mind/worth.py:kind_of`), MIRRORED
  here because `brain.context` never imports `mind`, held equal by
  `tests/rules/test_720_a_passing_gesture_is_not_a_thing_to_remark_on.py`.
  711 wrote it for questions; a scene caption ("wipes mouth with arm") has
  none of its words, so 720 adds the caption's own test, `body_moment`: a
  caption is a passing moment about his body or posture when every word in it
  is a body part, a gesture or posture verb, eating at the desk, the desk's own
  furniture and tools, or a function word -- it names no other thing. A
  passing moment does not ride; it stays in the ledger, the subconscious and
  the inner life. Every lasting kind rides as before.
* (b) A SCENE EVENT RIDES ONLY WHEN THE DETECTOR STOOD BEHIND IT: emitted,
  and either CONFIRMED (persistence) or scored above the describe model's own
  median (`SIGHT_VL_BAR`, its importance score `vl_score`). Never by salience:
  salience is a quarter novelty, and the misread toothbrush was promoted by
  exactly that. Riding lines are ranked by `vl_score`, then recency.
* (c) HIS CORRECTION CLOSES A SIGHTING: `corrected(his words, the robot's
  previous line)` -- he denies or questions a sighting the robot just stated
  -- and `closing_stems` is what is closed: the content words of the robot's
  line, so the event it cited and its neighbours in meaning ("brushing" closes
  "moves toothbrush away from mouth") are dropped from the next frame.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

# --------------------------------------------- 711's kind rule, mirrored

#: The kinds, spelled as `mind.worth` spells them (held equal by test).
PASSING = "a passing moment"
THING = "a thing"
PERSON = "a person"
EVENT = "a plan or event"
WORK = "his work or pastime"
OWN = "its own state"

#: `mind.worth`'s five patterns, VERBATIM (held equal by test).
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


def strip_tags(text: Any) -> str:
    """`mind.worth.strip_tags`, mirrored."""
    t = re.sub(r"\[[A-Z]+:[^\]]*\]", " ", str(text or ""))
    t = re.sub(r"^\s*SAY:\s*", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def kind_of(text: Any) -> str:
    """`mind.worth.kind_of` on words alone (no record fields), mirrored."""
    w = strip_tags(text).lower()
    if re.search(_OWN, w):
        return OWN
    if re.search(_MOMENT, w):
        return PASSING
    if re.search(_PERSON, w):
        return PERSON
    if re.search(_EVENT, w):
        return EVENT
    if re.search(_WORK, w):
        return WORK
    return THING


# ------------------------------------------- 720: a caption about his body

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
    """720 (a): a caption about his body or posture and nothing else: every
    word is in the closed vocabulary above. A caption naming any other thing
    ("takes off headphones", "opens the yellow bag of chips", "moves
    toothbrush away from mouth") is not one. PURE."""
    ws = [w.strip("'") for w in words(text)]
    ws = [w[:-2] if w.endswith("'s") else w for w in ws if w]
    return bool(ws) and all(w in _VOCAB for w in ws)


def kind_of_sighting(text: Any) -> str:
    """A camera line's kind: a passing moment when it is one about his body
    or posture (`body_moment`), else 711's kind of its words. PURE."""
    return PASSING if body_moment(text) else kind_of(text)


def passing(text: Any) -> bool:
    return kind_of_sighting(text) == PASSING


# ----------------------------------------- (b) the detector stood behind it

#: The describe model's own importance score at or above which an unconfirmed
#: event rides. FROM THE ROWS (`bench/720/sev3d.json`, emitted `sev_event`
#: rows 2026-11-28T02:31Z to 12-01T02:07Z, 1,622): the score takes eight
#: values, and 0.5 is the model's median and its default -- 932 of the 1,622,
#: every hand to the mouse and spoon to the mouth, and the misread toothbrush.
#: At 0.6 or above (or confirmed) 467 stand; after (a)'s kind cut 130 ride and
#: 1,492 are withheld (1,155 faint and unconfirmed, 337 passing moments). The
#: 0.6 band is where a thing changes hands (headphones off, the controller
#: picked up, the thermos poured), which is what a lasting sighting is.
SIGHT_VL_BAR = 0.6


def stood_behind(payload: Mapping[str, Any]) -> bool:
    """720 (b): an emitted event the detector confirmed, or scored at
    `SIGHT_VL_BAR` or above. Salience and novelty are never read. PURE."""
    if not isinstance(payload, Mapping) or payload.get("emitted") is not True:
        return False
    if payload.get("confirmed") is True:
        return True
    vl = payload.get("vl_score")
    return isinstance(vl, (int, float)) and not isinstance(vl, bool) and vl >= SIGHT_VL_BAR


def rank(payload: Mapping[str, Any]) -> tuple[float, float]:
    """A riding line's order: the model's own score, never novelty."""
    vl = payload.get("vl_score")
    vl = float(vl) if isinstance(vl, (int, float)) and not isinstance(vl, bool) else 0.0
    return (vl, 1.0 if payload.get("confirmed") is True else 0.0)


# ------------------------------------------------- (b) worded as seen

#: The camera's caution, in the words 703 gave the Just-noticed line, now on
#: every camera line that rides a reply.
#: BRIEF 741 (2): "it looked like", the seen standing's words.
SIGHT_HEADER = ("Seen by the camera (its own account, it looked like this, which can be"
                " wrong: if you bring one up, say it as what it looked like, never as fact,"
                " and never as what he is doing it for):")
SEEN_PREFIX = "- seen "


# ------------------------------------------ (c) his correction of a sighting

#: His words that deny or question a sighting the robot just stated.
CORRECTION_RE = re.compile(
    r"\bwhy\s+(?:do|would|did)\s+you\s+(?:think|say|assume|figure)\b"
    r"|\bwhat\s+makes\s+you\s+think\b"
    r"|\bI\s+(?:don'?t|do\s+not|didn'?t|did\s+not|wasn'?t|was\s+not|am\s+not|'?m\s+not"
    r"|haven'?t|have\s+not|never)\b"
    r"|\bI'm\s+not\b"
    r"|^\s*no\b"
    r"|\bthat'?s\s+not\b|\bthat\s+is\s+not\b|\bnot\s+what\s+I\b"
    r"|\byou'?re\s+wrong\b|\bwrong\b|\bbad\s+read\b|\bmisread\b",
    re.I)

#: Words of the robot's line that are not about a sighting.
_STOP = frozenset("""that this with what were your you you're have from just they them then
there their about been back into like it's i'm i've see saw seen look looks looked looking
noticed notice think thought figured guess maybe seems seemed something anything nothing
wrong right fair enough read while when where which would could should still again here
going doing being minute ago earlier before after since thing things some more much very
really well okay yeah hey what's""".split())


def _stem(w: str) -> str:
    for suffix in ("ing", "es", "ed", "s"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:
            return w[: -len(suffix)]
    return w


def stems(text: Any) -> frozenset[str]:
    """The content stems of a line (four letters or more, not a stop word)."""
    return frozenset(_stem(w) for w in words(text)
                     if len(w) >= 4 and w not in _STOP and w not in _FUNCTION)


def overlaps(text: Any, closed: Iterable[str]) -> bool:
    """Does `text` share a content stem with `closed` -- one inside the other,
    so "brush" meets "toothbrush"? PURE."""
    mine = stems(text)
    for c in closed:
        for s in mine:
            if c in s or s in c:
                return True
    return False


def corrected(his: Any, previous: Any, shown: Iterable[str] = ()) -> bool:
    """720 (c): does his turn deny or question a sighting the robot's previous
    line stated? His words match `CORRECTION_RE`, and the previous line shares
    a content stem with a camera line it was shown (`shown`), or -- when the
    shown lines are not known -- with his own words. PURE."""
    his_s, prev_s = strip_tags(his), strip_tags(previous)
    if not his_s or not prev_s or not CORRECTION_RE.search(his_s):
        return False
    shown = [s for s in shown if s]
    if shown:
        return any(overlaps(s, stems(prev_s)) for s in shown)
    return bool(stems(his_s) & stems(prev_s)) or overlaps(his_s, stems(prev_s))


def closing_stems(previous: Any, shown: Iterable[str] = (), *, his: Any = "") -> frozenset[str]:
    """What his correction closes: the content stems of the robot's previous
    line that it shares with the camera lines it was shown, and those it
    shares with his correcting words ("brushing my teeth" closes "brush" and
    "teeth"); all its content stems when neither is known. PURE."""
    prev = stems(previous)
    shown = [s for s in shown if s]
    against = [t for s in shown for t in stems(s)] + list(stems(his))
    if not against:
        return prev
    return frozenset(p for p in prev if any(p in t or t in p for t in against))
