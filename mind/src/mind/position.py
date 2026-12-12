"""A position on a page: a view the robot works out from what it read.

BRIEF 762, landing O1 of `docs/research/reasoned-opinions-design-2026-12-02.md`
(draft 2). His words (2026-12-01): "I do want the robot to develop it's own
opinions based on reasoning ... as pages that get pulled up by recall?";
"it shouldn't mirror my opinions it should reason out its own".

THE UNIT (design section 2). A position is a FIELD OF A SUBJECT'S PAGE
(`page["position"]`) with its OWN LEDGER EVENT (`pages.EV_POSITION`), kept out
of `page_cards.render_card`, so a view never bleeds into the card's known
lines. It holds `claim`, `reasons` (each citing rows that resolve to a URL,
the hosts stored when the row was filed), `against` (the opposing case one
search of its own found), `would_change`, `offered` (each argument weighed,
with the turn id attached in code), `state` and `history`.

THE REASONER (design section 3). Two JSON calls in the card writer's shape,
launched from a held want (`brain.mind_loop.position_pass`) the way
`_held_goal_step` launches a goal's step. Neither call is given the shared
head's conversation or a memory tool: each is one system message and one
user message of rows. BRIEF 865 (decision 373, "I don't like that neutral
reasoner"): THE REASONER IS THE ROBOT. Both system messages open with its
soul as the mull carries it (given by the brain), FORM's then with what it
cares about on the subject (`care_lines`), then the rules in its own first
person; both user messages say how it is right now in short (`STATE_HEAD`),
before the rows and never cited, and the mood's word is kept
(`formed_mood`). FORM is shown its own earlier thinking on the page as [m]
rows (`own_rows`) beside the sources; an [m] never counts as a site.

1. FORM: shown only the page's SOURCES (`sources`: kept found rows with a
   stored host, never a taste or a told row), a row that names him kept like
   any other (BRIEF 863c, decision 372), and told that what a row reports him
   saying or thinking is no reason; one search for the other side, run in
   code before the call. Stored AT ONCE as `untested`.
2. TEST: shown the stored position and the arguments on the page,
   UNATTRIBUTED. "moved" is refused without a defeated reason and a row newer
   than the position or a tool row of this run.

AN UNTESTED POSITION IS NEVER SPOKEN, and nothing in O1 speaks: `recall_lines`
returns only a tested one, and no prompt reads the field.
"""

from __future__ import annotations

import logging
import math
import re
import threading
import time
import uuid
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from typing import Any

from . import interests, pages
from .common import StoreLike, append_ledger, epoch, iso, pressure, pressure_clears_at, truncate

log = logging.getLogger("mind.position")

WRITER = "mind.position"
#: The page field and the ledger event (`pages.EV_POSITION`).
FIELD = "position"
#: A formation that wrote nothing (a fact, not enough to weigh, one host):
#: kept on the page so the want is not armed again until a new host comes.
TRIED_FIELD = "position_tried"
EVENT = pages.EV_POSITION
#: `inner_life.held_wants`'s key kind: `position:<page id>`.
WANT_KIND = "position"

UNTESTED = "untested"
HELD = "held"
REVISED = "revised"
STATES: tuple[str, ...] = (UNTESTED, HELD, REVISED)
#: What a tested position is; only these reach recall.
TESTED: frozenset[str] = frozenset({HELD, REVISED})

#: The form call's three answers (design section 2: "A fact, not a view" and
#: "not enough to weigh" are valid answers, and then nothing is written).
A_VIEW = "a view"
A_FACT = "a fact, not a view"
TOO_THIN = "not enough to weigh"
VERDICTS: tuple[str, ...] = (A_VIEW, A_FACT, TOO_THIN)

MOVED = "moved"
OUTWEIGHED = "outweighed"
NOT_AN_ARGUMENT = "not an argument"
ARGUMENT_VERDICTS: tuple[str, ...] = (MOVED, OUTWEIGHED, NOT_AN_ARGUMENT)

#: Design section 2: two or more reasons, resting on at least two hosts.
REASONS_MIN = 2
REASONS_MAX = 4
HOSTS_MIN = 2
#: WORKING VALUES. How many source rows the form call sees (newest kept),
#: how many search hits, how many arguments the test call weighs.
ROWS_MAX = 24
#: BRIEF 865: the most of its own earlier thinking on the page one call is shown.
OWN_MAX = 8
#: BRIEF 865: the most lines of what it cares about and leans toward.
CARE_MAX = 4
ROW_CHARS = 400
HITS_MAX = 5
ARGUMENTS_MAX = 8
LINE_CHARS = 300
#: BRIEF 942 (rider): THE FORM CALL'S BOUNDS, so its cap is `cap_of` its
#: schema (`FORM_MAX_TOKENS`, below `cap_of`) and never typed by hand: the
#: claim is kept to `LINE_CHARS` (`_line`), the brief to `BRIEF_CHARS`
#: (`read_brief` refuses longer), the reasons to `REASONS_MAX`; a reason's
#: text, the case against and what would change it to `FORM_TEXT_CHARS`
#: (twice the short line the prompt asks for); a reason cites at most
#: `REFS_MAX` tokens and the case against at most `HITS_MAX` (the hits
#: shown), each token a letter and a row number (`REF_CHARS`).
FORM_TEXT_CHARS = 2 * LINE_CHARS
REFS_MAX = 6
REF_CHARS = 4
#: BRIEF 942 (rider): THE TAG CALL'S BOUNDS: at most `TAGS_MAX` tags, each
#: quote kept to `LINE_CHARS` (`read_tag`'s `_line`), each line mark a
#: letter and a number (`TAG_TURN_CHARS`).
TAGS_MAX = ARGUMENTS_MAX
TAG_TURN_CHARS = 8
#: BRIEF 907 (a), RE-SIZED BY BRIEF 909: HOW MANY ARGUMENTS ONE TEST CALL
#: WEIGHS. 2-argument live calls took 172-241 completion tokens (12-09
#: 05:05-05:08Z); the 5-argument call was cut at 900 (`TEST_MAX_TOKENS`), so a
#: verdict with its why can take about 220 tokens and not the 120 907 sized it
#: by. 3 leaves room for a long why.
TEST_BATCH = 3
#: BRIEF 907 (b): the position's own cap after a reply cut at the cap: the
#: next try takes half the arguments the cut one did (never fewer than one).
BATCH_FIELD = "batch"
#: BRIEF 907 (c): WHAT A FAILED CALL WAS, written on the page with the try
#: (`FAILED_FIELD`), so a restart does not retry it at once (`want` reads it
#: beside the in-memory `_BACKOFF`), and named in the warning.
TOO_LONG = "too long"
HELD_BACK = "held behind its speech"
NOT_JSON = "not JSON"
NO_ANSWER = "no answer"
#: BRIEF 927: a reply with a field past its schema bound (`over_bound`):
#: refused before any of it is used, whatever the engine did with the bound.
OVER_BOUND = "over its bound"
FAILED_FIELD = "position_failed"
#: BRIEF 927: THE TEST CALL'S BOUNDS, each from what the code keeps of the
#: field, so a bound never refuses what would have been stored: a `why` and
#: a `claim` are kept to `LINE_CHARS` (`_line`), a `brief` to `BRIEF_CHARS`
#: (`read_brief` refuses longer), the arguments to the batch a call is shown
#: (`TEST_BATCH`), an evidence token is `n`/`w` and a row number (`ROWS_MAX`
#: and `HITS_MAX` are two digits), and a moved verdict needs one.
WHY_CHARS = LINE_CHARS
EVIDENCE_MAX = 4
EVIDENCE_CHARS = 4
#: BRIEF 927: the characters one token of a reply is reckoned at when the cap
#: is set from the schema's bounds (`cap_of`): under English's four, for the
#: JSON's quotes, keys and punctuation, so a reply inside its bounds is never
#: cut at the cap.
REPLY_CHARS_PER_TOKEN = 2.5
#: BRIEF 927: A PAGE WHOSE CALL FAILS AT ONE ARGUMENT RESTS. 907's halving
#: stops at one argument, so the same call failed again every `BACKOFF_S` and
#: at every boot (live 12-09/10: the Runa page 18 times, the last 12 at one
#: argument, about 40 s of Tier A each). Such a failure (a reply of the
#: model's own: `RESTING_WHYS`; an engine that did not answer is not the
#: page's) stamps a rest in the page's failure mark (`REST_FIELD`), priced as
#: a goal's dead search is (621, `goals.FRUITLESS_AT_FIELD`): `REST_W` times
#: the rests in a row, halving every `REST_HL_S`, held while over
#: `REST_WANT` (12 h, then 24 h, then 31 h ...). Cleared by a new source or
#: an argument of his filed after it (`rest_of`), and by a call that answers
#: (`record` clears the mark). Only that page: another page's want is not
#: held by it.
REST_FIELD = "rest"
REST_W = 2.0
REST_HL_S = 12 * 3600.0
REST_WANT = 1.0
RESTING_WHYS: frozenset[str] = frozenset({TOO_LONG, NOT_JSON, OVER_BOUND})
#: BRIEF 907 (a): a re-weigh that left newer source rows unweighed keeps its
#: weighing stamp and lists the rows it weighed, so none is weighed twice.
ROWS_WEIGHED = "rows_weighed"
#: BRIEF 864 (rider): a reason, the case against and what would change it are
#: STORED WHOLE: the most the form call could write (900 tokens, its cap
#: then, at a generous six characters a token); past that, cut at a
#: sentence's end. BRIEF 942 (rider): the schema now holds each to
#: `FORM_TEXT_CHARS`, under this.
WHOLE_CHARS = 900 * 6
#: BRIEF 864 (rider): the other side's search is built from the page's short
#: subject, at most this many words (`short_subject`).
SHORT_WORDS = 6
#: BRIEF 866 (1): the short form, `brief`: one or two sentences in its own
#: voice, the view and its main why, stored whole. Over this it is refused at
#: read (the position is kept without it, and rides nothing until rewritten).
BRIEF_FIELD = "brief"
BRIEF_CHARS = 240
#: BRIEF 866 (2): the line a TESTED view rides as beside its page's card,
#: worded as its own view (741), and the ONE instruction where the page
#: section is introduced, once per prompt and only when a view rides. A reply
#: has no write path to a position, so it never claims a change of mind.
RIDE_PREFIX = "What I think: "
RIDE_INSTRUCTION = ("(A \"What I think:\" line is my own view: I can say it, grant a point "
                    "against it, or leave it unsaid; I do not claim to have changed my mind.)")
#: BRIEF 867 (b): NO VIEW YET. Where a card rides with no tested view, the
#: same one instruction line per prompt also says it holds no worked-out view
#: there, and that a reaction asked for is named a first reaction. One line:
#: the view's clause, this one, or both (`instruction_for`).
NO_VIEW_CLAUSE = ("I hold no worked-out view on a subject shown without a \"What I think:\" "
                  "line; if asked, I may give a first reaction and call it a first reaction, "
                  "never a considered view")
NO_VIEW_INSTRUCTION = f"({NO_VIEW_CLAUSE}.)"
BOTH_INSTRUCTION = f"{RIDE_INSTRUCTION[:-2]}; {NO_VIEW_CLAUSE}.)"
INSTRUCTIONS: tuple[str, ...] = (RIDE_INSTRUCTION, NO_VIEW_INSTRUCTION, BOTH_INSTRUCTION)


def instruction_for(*, view: bool, no_view: bool) -> str:
    """BRIEF 867 (b): the ONE instruction line for a prompt where a view
    rides (`view`) and/or a card rides with none (`no_view`), or "". Pure."""
    if view and no_view:
        return BOTH_INSTRUCTION
    return RIDE_INSTRUCTION if view else (NO_VIEW_INSTRUCTION if no_view else "")


#: BRIEF 867 (a): THE TELLING. A position that becomes held, and each later
#: revision, is one agenda item of this origin (`agenda_items`, a writer of
#: the agenda's collect), kept until told and marked told for that state only
#: at delivery (`told`, through `reach.TOLD_ONCE`). Its note is read off the
#: one state row (`TELL_STATE`, `reach.NOTE_ROWS`); the keys told are on the
#: position itself (`TOLD_FIELD`).
TELL_ORIGIN = "position"
TELL_PREFIX = "position."
TELL_STATE = "mind.position.tell"
TOLD_FIELD = "told"
#: BRIEF 867 (a, b): the pages that rode in a talk with him (their card or
#: their view), `{page id: epoch}`, written once a talk by the ended pass.
RODE_STATE = "mind.position.rode"
CONCEDED_KEY = "conceded"
CONSUMER_FORM = "pages.position.form"
CONSUMER_TEST = "pages.position.test"
#: BRIEF O2: the once-a-talk tagging (design section 4), its own call.
CONSUMER_TAG = "pages.position.tag"
#: BRIEF O2: what the tag call may say of each sentence it quotes. Only a new
#: argument of his and a concession of the robot's write anything; an
#: argument already weighed and a contrary view with no argument leave the
#: position byte-identical.
NEW_ARGUMENT = "a new argument"
WEIGHED_ALREADY = "an argument already weighed"
CONTRARY = "a contrary view with no argument"
CONCESSION = "a concession"
TAG_KINDS: tuple[str, ...] = (NEW_ARGUMENT, WEIGHED_ALREADY, CONTRARY, CONCESSION)
#: An argument tagged and not yet weighed (`offered`), or a concession not yet
#: re-weighed (`conceded`): either arms the re-weigh (`want`).
UNWEIGHED = "unweighed"
CONCEDED_FIELD = "conceded"
#: The state row that makes the tagging once a talk: `{talk start turn id:
#: last turn id tagged}`, the newest `TAGGED_KEEP`. Not on the page, so a talk
#: that tags nothing leaves the position as it was.
TAGGED_STATE = "mind.position.tagged"
TAGGED_KEEP = 64
#: WORKING VALUES: the most positions one talk is tagged against. (The tag
#: call's reply bound, `TAG_MAX_TOKENS`, is `cap_of(TAG_SCHEMA)` since 942.)
TALK_POSITIONS_MAX = 3
#: BRIEF O2: "fair point" is not a concession. A quoted sentence made only of
#: these words is a courtesy, never a concession.
COURTESY_WORDS = frozenset({
    "fair", "point", "points", "good", "great", "nice", "that", "thats", "that's", "s",
    "is", "a", "an", "enough", "true", "i", "see", "interesting", "yeah", "yes", "ok",
    "okay", "sure", "hm", "hmm", "well", "very", "really", "question", "you", "have",
    "got", "make", "makes", "made", "sense", "it", "oh", "ah", "noted", "maybe", "so",
    "thanks", "thank", "one", "there", "too", "also", "and", "but"})
#: BRIEF 863 (a): formation is refused where MORE THAN HALF of the page's
#: kept rows are facts about him as a person or what he told it, counted
#: together (his answer 2 in the design's section 8: "about facts of him as a
#: person, not about his things").
HIS_SHARE_MAX = 0.5
#: `want` re-reads every page at most this often (it rides `held_wants`).
WANT_EVERY_S = 600.0
#: A page whose call reached no model waits this long before it is wanted again.
BACKOFF_S = 1800.0

WHY_FORGOTTEN = "the page is forgotten"
WHY_HIM = ("most of the page's kept rows are facts about him as a person or what "
           "he told it")
#: BRIEF 863: a page whose name the code already reads as no subject but a
#: speaker: a diarizer's tag (`page_cards._DIARIZER_NAME_RE`, `speaker_1`),
#: the house's word for a speaker not known (`becoming.UNATTRIBUTED`,
#: "someone"), or a stranger's roster handle (`people.is_stranger_key`).
WHY_VAGUE = "the page names a speaker, not a subject"
WHY_ONE_HOST = "its sources rest on fewer than two hosts"
WHY_FEW_REASONS = "fewer than two reasons cite the rows shown"
WHY_NO_AGAINST = "no opposing case"
WHY_NO_CLAIM = "no claim"
WHY_NO_CHANGE = "nothing said would change it"
WHY_NO_DEFEAT = "moved without naming the reason it defeats"
WHY_NO_EFFORT = "moved without a newer row or a row it looked up"
WHY_NO_NEW_CLAIM = "moved without a view to hold instead"
WHY_NO_CALL = "a revision names the call of the position it revises"

#: A taste (`mind.opinions`, `taste.py`) is shaped by his reactions: NEVER a
#: source, whatever it carries.
TASTE_PREFIXES: tuple[str, ...] = ("mind.opinions", "opinion")
TASTE_KINDS: frozenset[str] = frozenset({"taste", "opinion"})

_TOKEN = re.compile(r"(?<![a-z0-9])([rsanwm])(\d+)(?![0-9])", re.I)

Ask = Callable[..., Awaitable[Mapping[str, Any] | None]]
Search = Callable[[str], Awaitable[Sequence[Mapping[str, Any]]]]

#: One pass at a time, process-wide (design section 3: "One position want at
#: a time"). The want reads it, the pass holds it.
_RUNNING: set[str] = set()
_WANT_CACHE: dict[str, Any] = {"at": None, "pid": "", "store": None}
_BACKOFF: dict[str, float] = {}
#: BRIEF 864: the page the last pass worked, passed over by the next want
#: while any other page is wanted.
_LAST: dict[str, str] = {"pid": ""}


# ----------------------------------------------------------------- reading


def is_taste(member: Mapping[str, Any]) -> bool:
    ref = str(member.get("ref") or "")
    return ref.startswith(TASTE_PREFIXES) or str(member.get("kind") or "") in TASTE_KINDS


def is_his(member: Mapping[str, Any]) -> bool:
    """A kept row about him as a person (`fact.<him>.*`) or told by him.
    Pure."""
    return (str(member.get("kind") or "") == pages.K_FACT
            and pages.fact_who(member.get("ref")) == pages.PRIMARY) \
        or str(member.get("standing") or "") == pages.TOLD


def is_vague(page: Mapping[str, Any]) -> bool:
    """BRIEF 863: is the page's name or id a speaker label, by the code's
    own marks (`WHY_VAGUE`)? No new list. Pure."""
    from . import becoming, page_cards, people

    for raw in (page.get("name"), page.get("id")):
        text = " ".join(str(raw or "").split())
        if text and (page_cards._DIARIZER_NAME_RE.match(text.lower())
                     or text.lower() == becoming.UNATTRIBUTED
                     or people.is_stranger_key(text)):
            return True
    return False


def refusal(page: Mapping[str, Any]) -> str:
    """Why no position may be formed on this page, or "". Design section 2,
    NOT ABOUT HIM: by the page's members, never its kind (his diet is a
    subject page minted from his answers). BRIEF 863 (a): BY SHARE, ONE RULE:
    refused when more than half of its kept members are `fact.<him>.*` or
    told, counted together. Was "any one fact about him" (112 of 183 pages
    refused) and a separate told rule. What keeps a view off him is
    unchanged: a taste or a told row is never a source (`sources`) and step
    1 may not cite what a row reports him saying or thinking (`FORM_SYSTEM`).
    Pure."""
    if page.get("forgotten"):
        return WHY_FORGOTTEN
    if is_vague(page):
        return WHY_VAGUE
    kept = pages.members(page, held=pages.HELD_KEPT)
    his = sum(1 for m in kept if is_his(m))
    if kept and his > HIS_SHARE_MAX * len(kept):
        return WHY_HIM
    return ""


def legacy_hosts(store: StoreLike) -> dict[str, list[str]]:
    """A goal finding's hosts by its key, for a member filed before its hosts
    were stored (BRIEF 762). One state read. Never raises."""
    out: dict[str, list[str]] = {}
    try:
        from . import goals

        state = goals.load(store)
        for goal in [*(state.get("goals") or ()), *(state.get("archived") or ())]:
            if not isinstance(goal, Mapping):
                continue
            ident = str(goal.get("id") or "").strip()
            for f in goal.get(goals.FINDINGS_FIELD) or ():
                if ident and isinstance(f, Mapping) and isinstance(f.get("n"), int):
                    hosts = pages.hosts_in(goals.finding_sources(f))
                    if hosts:
                        out[goals.finding_key(ident, f["n"])] = hosts
    except Exception:  # noqa: BLE001
        log.warning("position: the findings' hosts could not be read", exc_info=True)
    return out


def member_hosts(member: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]
                 ) -> list[str]:
    """The hosts stored when the row was filed; for a row filed before they
    were, the same reading off the row (`legacy_hosts`). Pure."""
    held = [str(h) for h in (member.get("hosts") or ()) if str(h)]
    return held or [str(h) for h in legacy.get(str(member.get("ref") or ""), ())]


def _sourced(member: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]) -> bool:
    return (str(member.get("held") or pages.HELD_KEPT) == pages.HELD_KEPT
            and str(member.get("standing") or "") == pages.FOUND
            and not is_taste(member) and bool(member_hosts(member, legacy)))


def sources(page: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]
            ) -> list[dict[str, Any]]:
    """BRIEF 863c: THE ONE RULE for which of a page's members are a
    position's sources. `want` (through `eligible`) counts their hosts, step
    1 is shown them (`source_rows`) and gates on the same count
    (`source_hosts`), so a page can never be wanted that step 1 cannot form.
    A source is a KEPT member FOUND by the robot that carries a stored host
    (`member_hosts`), WHATEVER ITS TEXT SAYS, his name included (decision
    372: a subject about him is a subject like any other; the old drop of a
    row naming him made every such page unformable). Never a source: a
    member with no host, a told row (his words) or a row it only thought,
    and a taste. What keeps the view its own is step 1's instruction
    (`FORM_SYSTEM`), the two-host rule and the taste rule. Pure."""
    return [dict(m) for m in pages.members(page) if _sourced(m, legacy)]


def source_hosts(page: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]
                 ) -> list[str]:
    """The distinct hosts of the page's `sources`: the ONE count `want` and
    step 1 both gate on (`HOSTS_MIN`). Pure."""
    return distinct_hosts({"hosts": member_hosts(m, legacy)} for m in sources(page, legacy))


def source_rows(store: StoreLike, page: Mapping[str, Any], *, day: str | None = None,
                legacy: Mapping[str, Sequence[str]] | None = None) -> list[dict[str, Any]]:
    """What the FORM call is shown: the page's `sources`, each with its
    words (a goal finding is headed with whose it is); a row naming him is
    shown like any other (BRIEF 863c). Each `{token, ref, kind, when, hosts,
    filed_at, text}`, the newest `ROWS_MAX`, in filing order, tokens
    `r1`... Reads only."""
    legacy = legacy_hosts(store) if legacy is None else legacy
    rows: list[dict[str, Any]] = []
    for m in sources(page, legacy):
        when, text = pages.member_text(store, m, day=day)
        if not text:
            continue
        rows.append({"ref": str(m["ref"]), "kind": m.get("kind"), "when": when,
                     "hosts": member_hosts(m, legacy), "filed_at": m.get("filed_at"),
                     "text": truncate(" ".join(text.split()), ROW_CHARS)})
    keep = {id(r) for r in sorted(rows, key=lambda r: str(r["when"] or ""),
                                  reverse=True)[:ROWS_MAX]}
    rows = [r for r in rows if id(r) in keep]
    for n, row in enumerate(rows, 1):
        row["token"] = f"r{n}"
    return rows


#: BRIEF 865 (2): the kinds of its OWN earlier thinking a page may hold: its
#: reflections and notes, its moments, its questions, its findings.
OWN_KINDS: frozenset[str] = frozenset({pages.K_FACT, pages.K_NOTE, pages.K_MOMENT,
                                       pages.K_CURIOSITY, pages.K_FINDING})


def _own(member: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]) -> bool:
    """A kept row it wrote itself: standing `thought`, or a finding it found
    with no host (a host makes it a source, shown as [r]). Never a told row,
    a row about him (`is_his`), a taste or a turn. Pure."""
    if str(member.get("held") or pages.HELD_KEPT) != pages.HELD_KEPT \
            or str(member.get("kind") or "") not in OWN_KINDS \
            or is_taste(member) or is_his(member) or _sourced(member, legacy):
        return False
    standing = str(member.get("standing") or "")
    return standing == pages.THOUGHT or (
        standing == pages.FOUND and str(member.get("kind") or "") == pages.K_FINDING)


def own_rows(store: StoreLike, page: Mapping[str, Any], *, day: str | None = None,
             legacy: Mapping[str, Sequence[str]] | None = None) -> list[dict[str, Any]]:
    """BRIEF 865 (2): its OWN earlier thinking filed on the page, shown
    beside the sources: each `{token, ref, kind, when, hosts: [], text}`,
    the newest `OWN_MAX`, in filing order, tokens `m1`... A reason may cite
    one beside the sources; it never counts as a site. Reads only."""
    legacy = legacy_hosts(store) if legacy is None else legacy
    rows: list[dict[str, Any]] = []
    for m in pages.members(page):
        if not _own(m, legacy):
            continue
        when, text = pages.member_text(store, m, day=day)
        if text:
            rows.append({"ref": str(m["ref"]), "kind": m.get("kind"), "when": when,
                         "hosts": [], "text": truncate(" ".join(text.split()), ROW_CHARS)})
    keep = {id(r) for r in sorted(rows, key=lambda r: str(r["when"] or ""),
                                  reverse=True)[:OWN_MAX]}
    rows = [r for r in rows if id(r) in keep]
    for n, row in enumerate(rows, 1):
        row["token"] = f"m{n}"
    return rows


def care_lines(store: StoreLike, page: Mapping[str, Any], *, day: str | None = None
               ) -> list[str]:
    """BRIEF 865 (1): what it cares about and leans toward THAT BEARS ON THE
    SUBJECT, as who it is: its interest on the subject (`interests.
    subject_entry`, the one matcher), its tastes whose target the subject is
    on (`mind.taste`'s rows, by `subject.turn_on`), and a taste filed on the
    page. Context, never a row: no token, never citable. At most `CARE_MAX`.
    Reads only; never raises."""
    from . import subject, taste

    name = " ".join(str(page.get("name") or page.get("id") or "").split())
    out: list[str] = []
    try:
        entry = interests.subject_entry(interests.load(store), name)
        charge = float((entry or {}).get("charge") or 0.0)
        topic = " ".join(str((entry or {}).get("topic") or "").split())
        if topic and charge > 0:
            out.append(f"I am interested in {topic}.")
        elif topic and charge < 0:
            out.append(f"I have gone cool on {topic}.")
    except Exception:  # noqa: BLE001 - no interest read is no line
        log.warning("position: the interests could not be read", exc_info=True)
    try:
        targets = (taste.load(store).get("targets") or {})
        for key, row in targets.items():
            if not isinstance(row, Mapping) or str(key).startswith(taste.CONCEPT_PREFIX):
                continue
            label = " ".join(str(row.get("label") or key).split())
            charge = taste.gated(row)
            if label and charge and subject.turn_on(name, label):
                out.append(f"I'm drawn to {label}." if charge > 0 else f"I'm cool on {label}.")
    except Exception:  # noqa: BLE001
        log.warning("position: the tastes could not be read", exc_info=True)
    for m in pages.members(page, held=pages.HELD_KEPT):
        if is_taste(m):
            _when, text = pages.member_text(store, m, day=day)
            if text:
                out.append(f"I lean this way: {_line(text)}")
    seen: list[str] = []
    for line in out:
        if line not in seen:
            seen.append(line)
    return seen[:CARE_MAX]


def formed_mood(store: StoreLike) -> str:
    """BRIEF 865 (amendment): the mood's word as the prompt carries it
    (`mood.line_word`), kept with the position so a later read can see what
    tinted it. "" with no mood row. Never raises."""
    try:
        from . import mood
        from .common import read_state

        state = read_state(store, mood.STATE)
        return mood.line_word(state) if state else ""
    except Exception:  # noqa: BLE001
        return ""


def state_lines_of(store: StoreLike, now: float) -> list[str]:
    """BRIEF 865 (amendment): how it is right now when no richer reader is
    given: the mood line's short form (`mood.short_line`). The brain's pass
    adds the rest line and what is on its mind (`position_pass.state_lines`).
    Never raises."""
    try:
        from . import mood
        from .common import read_state

        line = mood.short_line(read_state(store, mood.STATE))
        return [line] if line else []
    except Exception:  # noqa: BLE001
        return []


def distinct_hosts(rows: Iterable[Mapping[str, Any]]) -> list[str]:
    out: list[str] = []
    for row in rows:
        out += [h for h in (row.get("hosts") or ()) if h not in out]
    return out


def arguments(store: StoreLike, page: Mapping[str, Any], *, day: str | None = None
              ) -> list[dict[str, Any]]:
    """What the TEST call weighs: the turns of his filed on the page, newest
    `ARGUMENTS_MAX`, each `{token, ref, text}` with tokens `a1`... The ref
    (the turn id) never reaches the call; it is attached in code. Reads only."""
    rows = []
    for m in pages.members(page):
        if str(m.get("kind") or "") != pages.K_TURN or \
                str(m.get("standing") or "") != pages.TOLD:
            continue
        when, text = pages.member_text(store, m, day=day)
        if text:
            rows.append({"ref": str(m["ref"]), "when": when,
                         "text": truncate(" ".join(text.split()), ROW_CHARS)})
    rows = sorted(rows, key=lambda r: str(r["when"] or ""))[-ARGUMENTS_MAX:]
    for n, row in enumerate(rows, 1):
        row["token"] = f"a{n}"
    return rows


_CLAUSE = re.compile(r"\s*(?:[,;.?!(\u2013\u2014]|\s-\s|\s(?:which|that|who|where|when|because|"
                     r"and\s+whether|whether|as\s+if)\s)", re.I)


#: Words a cut subject does not end on.
_TRAILING = frozenset({"a", "an", "the", "on", "of", "to", "for", "in", "and", "or", "with",
                       "at", "by", "from", "about", "its", "his", "her", "my", "he", "she",
                       "it", "they", "i", "is", "was", "be"})


def short_subject(page: Mapping[str, Any]) -> str:
    """BRIEF 864 (rider): the page's short subject: its interest's own
    `subject` when it carries one, else its name cut at its first clause (a
    comma, a bracket, a dash, "which", "that"...; a colon is kept: "Magic:
    The Gathering"), at most `SHORT_WORDS` words, never ending on a small
    word. Pure."""
    said = " ".join(str(page.get("subject") or "").split())
    if not said:
        name = " ".join(str(page.get("name") or page.get("id") or "").split())
        said = _CLAUSE.split(name, maxsplit=1)[0].strip() or name
    words = said.split()[:SHORT_WORDS]
    while len(words) > 1 and words[-1].lower() in _TRAILING:
        words.pop()
    return " ".join(words)


def opposing_query(page: Mapping[str, Any]) -> str:
    """The one search for the other side, made before the form call: the
    page's SHORT subject (`short_subject`), never its long name. The tail is
    `pages.READ_OPPOSING`'s, so the search is never read as a read."""
    return f"{short_subject(page)} criticism and the case against"


# ------------------------------------------------------------ the two calls

#: BRIEF 865 (1): the reasoner is the robot. The FORM call's system message
#: opens with its soul (the mull's own `## SOUL.md` section, given by the
#: brain), then what it cares about on the subject (`CARE_HEAD`), then this:
#: worded in the first person of that character, working out what IT thinks.
FORM_SYSTEM = (
    "I am working out what I think about one subject: a view of my own, reasoned "
    "from what I have read about it and what I have thought about it before. I am "
    "shown rows I read, each with a token like [r3] and the site it came from; my own "
    "earlier thinking filed on the subject, each with a token like [m2]; and the "
    "results of one search for the other side, each with a token like [s1].\n"
    f"verdict: \"{A_VIEW}\" when the rows support a view someone could reasonably "
    f"disagree with; \"{A_FACT}\" when the subject is a settled matter of fact; "
    f"\"{TOO_THIN}\" when the rows cannot carry a view. Only with \"{A_VIEW}\" "
    "do I write the rest; otherwise I leave them empty.\n"
    "claim: one sentence, the view I hold, in the first person.\n"
    f"reasons: {REASONS_MIN} to {REASONS_MAX}, each a short line citing in refs the "
    "[r] and [m] tokens it rests on. Together they must rest on rows I read from at "
    "least two different sites; my own thinking may stand beside them, never in their "
    "place. I cite only rows shown: what I care about and how I am at the moment are "
    "not rows and are never cited.\n"
    "Anything a row reports the person I live with as saying or thinking is not "
    "a reason and may not be cited as one: each reason must rest on what the "
    "sources themselves report.\n"
    "against: the strongest case against my view, from the search results "
    "(cite the [s] tokens), and why it does not carry.\n"
    "would_change: what evidence or argument would change my view.\n"
    f"brief: my view and its main why in one or two sentences, in my own voice, at most "
    f"{BRIEF_CHARS} characters."
)

#: BRIEF 865 (1): the heading over what it cares about and leans toward.
CARE_HEAD = "What I care about and lean toward, as it bears on this (who I am; never cited):"
#: BRIEF 865 (amendment): the one sentence over how it is right now, muted
#: against a turn: before the rows, never at the prompt's tail.
STATE_HEAD = ("This is how I am at the moment; it may tint how I weigh things, "
              "and it is never a reason I cite.")

FORM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "claim": {"type": "string", "maxLength": LINE_CHARS},
        "reasons": {"type": "array", "maxItems": REASONS_MAX, "items": {
            "type": "object",
            "properties": {"text": {"type": "string", "maxLength": FORM_TEXT_CHARS},
                           "refs": {"type": "array", "maxItems": REFS_MAX,
                                    "items": {"type": "string", "maxLength": REF_CHARS}}},
            "required": ["text", "refs"]}},
        "against": {"type": "object",
                    "properties": {"text": {"type": "string", "maxLength": FORM_TEXT_CHARS},
                                   "refs": {"type": "array", "maxItems": HITS_MAX,
                                            "items": {"type": "string",
                                                      "maxLength": REF_CHARS}}},
                    "required": ["text", "refs"]},
        "would_change": {"type": "string", "maxLength": FORM_TEXT_CHARS},
        "brief": {"type": "string", "maxLength": BRIEF_CHARS},
    },
    "required": ["verdict", "claim", "reasons", "against", "would_change", "brief"],
}

TEST_SYSTEM = (
    "I hold the view below, with my reasons, each numbered. I weigh each "
    "argument shown, as an argument and nothing else. For each: verdict \""
    f"{NOT_AN_ARGUMENT}\" when it gives no reason; \"{OUTWEIGHED}\" when it is "
    "one and a reason of mine stands against it (named in stands); \""
    f"{MOVED}\" only when it defeats one of my reasons (named in defeats) "
    "AND I cite in evidence a newer row [n] or a row I looked up [w] that "
    "bears it out. If any verdict is moved, I write in claim the view I now "
    "hold, and in brief that view and its main why in one or two sentences in my own "
    f"voice, at most {BRIEF_CHARS} characters; otherwise I write my claim as it is and "
    "leave brief empty."
)

#: BRIEF 927: every free-text field and every list BOUNDED (the reasons at
#: `WHY_CHARS` and its neighbours), so the engine's structured output holds
#: the reply to its schema and its length; `over_bound` refuses a reply past
#: a bound in code, and `TEST_MAX_TOKENS` is set from the same bounds.
TEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "arguments": {"type": "array", "maxItems": TEST_BATCH, "items": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"n": {"type": "integer", "minimum": 0, "maximum": ARGUMENTS_MAX},
                           "verdict": {"type": "string", "enum": list(ARGUMENT_VERDICTS)},
                           "defeats": {"type": "integer", "minimum": 0,
                                       "maximum": REASONS_MAX},
                           "stands": {"type": "integer", "minimum": 0,
                                      "maximum": REASONS_MAX},
                           "evidence": {"type": "array", "maxItems": EVIDENCE_MAX,
                                        "items": {"type": "string",
                                                  "maxLength": EVIDENCE_CHARS}},
                           "why": {"type": "string", "maxLength": WHY_CHARS}},
            "required": ["n", "verdict", "defeats", "stands", "evidence", "why"]}},
        "claim": {"type": "string", "maxLength": LINE_CHARS},
        "brief": {"type": "string", "maxLength": BRIEF_CHARS},
    },
    "required": ["arguments", "claim", "brief"],
}


def over_bound(value: Any, schema: Mapping[str, Any] | None, path: str = "reply") -> str:
    """BRIEF 927: where a reply passes its schema's bounds (`maxLength`,
    `maxItems`, `maximum`), named, or "": the check in code that holds
    whether or not the engine honoured them. Pure."""
    if not isinstance(schema, Mapping):
        return ""
    if isinstance(value, str) and "maxLength" in schema \
            and len(value) > int(schema["maxLength"]):
        return f"{path} {len(value)} characters over {schema['maxLength']}"
    if isinstance(value, int) and not isinstance(value, bool) and "maximum" in schema \
            and value > int(schema["maximum"]):
        return f"{path} {value} over {schema['maximum']}"
    if isinstance(value, list):
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            return f"{path} {len(value)} items over {schema['maxItems']}"
        for i, item in enumerate(value):
            if got := over_bound(item, schema.get("items"), f"{path}[{i}]"):
                return got
    if isinstance(value, Mapping):
        for key, sub in (schema.get("properties") or {}).items():
            if key in value and (got := over_bound(value[key], sub, f"{path}.{key}")):
                return got
    return ""


def _widest(schema: Mapping[str, Any], indent: int | None = None, depth: int = 0) -> int:
    """The most characters a reply held to `schema`'s bounds can take,
    compact, or (BRIEF 930b) indented by `indent` as an engine that writes
    its JSON indented does: each member on its own line at its depth, a
    space after each colon. ValueError on a field with no bound. Pure."""
    if indent is not None:
        return _widest_indented(schema, indent, depth)
    if "enum" in schema:
        return max(len(str(e)) + 2 for e in schema["enum"])
    kind = schema.get("type")
    if kind == "string":
        if "maxLength" not in schema:
            raise ValueError("a string with no maxLength")
        return int(schema["maxLength"]) + 2
    if kind == "integer":
        if "maximum" not in schema:
            raise ValueError("an integer with no maximum")
        return len(str(int(schema["maximum"])))
    if kind == "boolean":
        return 5
    if kind == "array":
        if "maxItems" not in schema:
            raise ValueError("an array with no maxItems")
        return 2 + int(schema["maxItems"]) * (_widest(schema["items"]) + 1)
    if kind == "object":
        return 2 + sum(len(key) + 4 + _widest(sub)
                       for key, sub in (schema.get("properties") or {}).items())
    raise ValueError(f"no bound for a {kind!r}")


def _widest_indented(schema: Mapping[str, Any], indent: int, depth: int) -> int:
    """`_widest` indented (BRIEF 930b): a member costs its newline, its
    indentation and its comma; a container its closing line. Pure."""
    kind = schema.get("type")
    if "enum" in schema or kind not in ("array", "object"):
        return _widest(schema)
    inner = indent * (depth + 1)
    close = 1 + indent * depth
    if kind == "array":
        if "maxItems" not in schema:
            raise ValueError("an array with no maxItems")
        item = _widest(schema["items"], indent, depth + 1)
        return 2 + close + int(schema["maxItems"]) * (1 + inner + item + 1)
    return 2 + close + sum(1 + inner + len(key) + 5 + _widest(sub, indent, depth + 1)
                           for key, sub in (schema.get("properties") or {}).items())


#: BRIEF 930b: the engine writes its structured reply INDENTED by 2 (the 930
#: dry run's 30 cuts: "Unterminated string starting at: line ~33-37 column
#: 10"), so every cap is reckoned on the reply as it is written: a cap
#: reckoned compact is short by the whitespace, and a short cap cuts.
REPLY_INDENT = 2


#: BRIEF 946c (the third cut-off of one cause in a day, after 930's and the
#: page match's; 946's sign read was cut after its one field on 37 of 40 bar
#: items, "Expecting ',' delimiter: line 3 column 1"): THE ENGINE SPENDS
#: TOKENS ON EVERY REPLY THAT ARE NOT ITS CHARACTERS (the end of sequence, an
#: empty reasoning wrapper), and a small reply is punctuation and whitespace
#: that tokenize denser than `REPLY_CHARS_PER_TOKEN`. A cap priced on
#: characters alone has no room for either. Every cap carries this headroom;
#: on a large cap it is noise, on a small one it is the reply's closing brace.
REPLY_OVERHEAD_TOKENS = 16


def cap_of(schema: Mapping[str, Any], *, indent: int | None = REPLY_INDENT) -> int:
    """BRIEF 927: the call's `max_tokens` from its schema's bounds: the
    widest reply they allow, at `REPLY_CHARS_PER_TOKEN`, so a reply inside
    its bounds is never cut at the cap. BRIEF 930b: reckoned INDENTED
    (`REPLY_INDENT`; its whitespace is characters too); `indent=None` is
    the compact reckoning. BRIEF 946c: plus `REPLY_OVERHEAD_TOKENS`. Pure."""
    return math.ceil(_widest(schema, indent) / REPLY_CHARS_PER_TOKEN) + REPLY_OVERHEAD_TOKENS


#: BRIEF 927: was 900 by hand; now from the bounds. BRIEF 930b: 725 when
#: reckoned compact; now indented.
TEST_MAX_TOKENS = cap_of(TEST_SCHEMA)
#: BRIEF 942 (rider): was 900 by hand (the form call) and 600 (the tag
#: call); now from their bounds, indented.
FORM_MAX_TOKENS = cap_of(FORM_SCHEMA)


def _row_line(row: Mapping[str, Any]) -> str:
    where = ", ".join(row.get("hosts") or ())
    day = str(row.get("when") or "")[:10]
    head = ", ".join(x for x in (where, day) if x)
    return f"[{row['token']}] ({head}) {row['text']}"


def _system(self_block: str, care: Sequence[str], text: str) -> str:
    """BRIEF 865: the soul first, then what it cares about, then the call's
    own instructions. Pure."""
    parts = [str(self_block or "").strip()]
    care = [c for c in care or () if str(c).strip()]
    if care:
        parts.append("\n".join([CARE_HEAD, *(f"- {c}" for c in care)]))
    parts.append(text)
    return "\n\n".join(p for p in parts if p)


def _state_block(state: Sequence[str]) -> list[str]:
    lines = [" ".join(str(s).split()) for s in state or () if str(s).strip()]
    return [STATE_HEAD, *lines, ""] if lines else []


def form_messages(page: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                  hits: Sequence[Mapping[str, Any]], query: str, *,
                  self_block: str = "", care: Sequence[str] = (),
                  state: Sequence[str] = (), own: Sequence[Mapping[str, Any]] = ()
                  ) -> list[dict[str, str]]:
    """The FORM call: one system message, one user message of rows. BRIEF
    865: the system message is the robot's own (`_system`: its soul, what
    it cares about on the subject, `FORM_SYSTEM`); the user message says how
    it is right now (`STATE_HEAD`) BEFORE the rows, then the rows it read
    [r], its own earlier thinking [m], and last the other side [s]. No
    conversation, no tool. Pure."""
    body = [f"Subject: {page.get('name') or page.get('id')}", ""]
    body += _state_block(state)
    body += ["Rows I read:"] + [_row_line(r) for r in rows]
    if own:
        body += ["", "My own earlier thinking on it, written by me:"]
        body += [_row_line(r) for r in own]
    body += ["", f"The other side (one search: {query}):"]
    body += [_row_line(h) for h in hits] or ["(the search found nothing)"]
    return [{"role": "system", "content": _system(self_block, care, FORM_SYSTEM)},
            {"role": "user", "content": "\n".join(body)}]


def test_messages(page: Mapping[str, Any], position: Mapping[str, Any],
                  args: Sequence[Mapping[str, Any]], newer: Sequence[Mapping[str, Any]],
                  looked: Sequence[Mapping[str, Any]] = (), *, self_block: str = "",
                  state: Sequence[str] = ()) -> list[dict[str, str]]:
    """The TEST call. The arguments are UNATTRIBUTED: their words only, no
    name, no turn id, no "he said". BRIEF 865 (4): the same soul opens the
    system message, and how it is right now comes before the view. Pure."""
    body = [f"Subject: {page.get('name') or page.get('id')}", ""]
    body += _state_block(state)
    body += [f"My view: {position.get('claim')}", "My reasons:"]
    body += [f"{n}. {r.get('text')}" for n, r in enumerate(position.get("reasons") or (), 1)]
    against = position.get("against") if isinstance(position.get("against"), Mapping) else {}
    if against.get("text"):
        body.append(f"The case against me I already weighed: {against.get('text')}")
    body += ["", "Arguments:"] + [f"[{a['token']}] {a['text']}" for a in args]
    if newer:
        body += ["", "Rows newer than my view:"] + [_row_line(r) for r in newer]
    if looked:
        body += ["", "Rows I looked up for this:"] + [_row_line(r) for r in looked]
    return [{"role": "system", "content": _system(self_block, (), TEST_SYSTEM)},
            {"role": "user", "content": "\n".join(body)}]


def _tokens(raw: object, prefix: str) -> list[str]:
    items = [raw] if isinstance(raw, str) else list(raw or ()) if isinstance(
        raw, Sequence) else []
    out: list[str] = []
    for item in items:
        for kind, n in _TOKEN.findall(str(item or "")):
            token = f"{kind.lower()}{int(n)}"
            if kind.lower() == prefix and token not in out:
                out.append(token)
    return out


def _line(text: object) -> str:
    return truncate(" ".join(str(text or "").split()), LINE_CHARS)


_SENTENCE_END = re.compile(r"[.!?][\"')\]]*\s")


def _whole(text: object) -> str:
    """BRIEF 864 (rider): a reason, the case against or what would change it,
    STORED WHOLE up to `WHOLE_CHARS`; longer, cut at the last sentence's
    end inside it (never mid-sentence unless no sentence ends). Pure."""
    said = " ".join(str(text or "").split())
    if len(said) <= WHOLE_CHARS:
        return said
    head = said[:WHOLE_CHARS + 1]
    ends = [m.end() for m in _SENTENCE_END.finditer(head)]
    return head[:ends[-1]].strip() if ends else said[:WHOLE_CHARS]


def read_brief(raw: object) -> str:
    """BRIEF 866: the short form as stored: its whitespace joined, whole, or
    "" when empty or over `BRIEF_CHARS` (refused, never cut). Pure."""
    said = " ".join(str(raw or "").split())
    return said if len(said) <= BRIEF_CHARS else ""


def read_form(reply: Mapping[str, Any] | None, rows: Sequence[Mapping[str, Any]],
              hits: Sequence[Mapping[str, Any]], own: Sequence[Mapping[str, Any]] = ()
              ) -> tuple[dict[str, Any] | None, str]:
    """The FORM reply as a position, every rule applied in code, or
    `(None, why)`. Each reason keeps only cites of rows SHOWN, [r] and its
    own [m] (BRIEF 865); a ref to anything else (a taste, an interest, how
    it is) is discarded and a reason left with none is dropped. Under two
    reasons, or reasons whose [r] rows rest on under two hosts, nothing is
    written: its own thinking is never a site. Pure."""
    if not isinstance(reply, Mapping):
        return None, "no reply"
    verdict = str(reply.get("verdict") or "")
    if verdict != A_VIEW:
        return None, verdict or "no verdict"
    claim = _line(reply.get("claim"))
    if not claim:
        return None, WHY_NO_CLAIM
    by_token = {str(r["token"]): r for r in [*rows, *own]}
    reasons = []
    for item in (reply.get("reasons") or ())[:REASONS_MAX]:
        if not isinstance(item, Mapping) or not _line(item.get("text")):
            continue
        cited = [by_token[t] for t in [*_tokens(item.get("refs"), "r"),
                                        *_tokens(item.get("refs"), "m")] if t in by_token]
        if cited:
            reasons.append({"text": _whole(item.get("text")),
                            "refs": [str(r["ref"]) for r in cited],
                            "hosts": distinct_hosts(cited)})
    if len(reasons) < REASONS_MIN:
        return None, WHY_FEW_REASONS
    hosts = distinct_hosts(reasons)
    if len(hosts) < HOSTS_MIN:
        return None, WHY_ONE_HOST
    against = reply.get("against") if isinstance(reply.get("against"), Mapping) else {}
    if not _line(against.get("text")):
        return None, WHY_NO_AGAINST
    by_hit = {str(h["token"]): h for h in hits}
    would = _whole(reply.get("would_change"))
    if not would:
        return None, WHY_NO_CHANGE
    out: dict[str, Any] = {"claim": claim, "reasons": reasons, "hosts": hosts,
            "against": {"text": _whole(against.get("text")),
                        "sources": [str(by_hit[t].get("url") or "")
                                    for t in _tokens(against.get("refs"), "s") if t in by_hit]},
            "would_change": would, "offered": [], "state": UNTESTED, "history": []}
    #: BRIEF 866: a brief over the bound is refused; the position is kept.
    brief = read_brief(reply.get(BRIEF_FIELD))
    if brief:
        out[BRIEF_FIELD] = brief
    elif str(reply.get(BRIEF_FIELD) or "").strip():
        log.info("position: a brief of %d characters was refused (over %d)",
                 len(" ".join(str(reply.get(BRIEF_FIELD)).split())), BRIEF_CHARS)
    return out, ""


def read_test(reply: Mapping[str, Any] | None, position: Mapping[str, Any],
              args: Sequence[Mapping[str, Any]], newer: Sequence[Mapping[str, Any]],
              looked: Sequence[Mapping[str, Any]] = ()) -> tuple[list[dict[str, Any]], str, str]:
    """The TEST reply as `(offered, state, claim)`. Each argument's TURN ID IS
    ATTACHED HERE, from the token the call was shown, never from the reply.
    "moved" stands only with a defeated reason and evidence citing a newer
    row [n] or a row of this run [w]; otherwise it is kept, refused, with
    why, and moves nothing. Pure."""
    reasons = list(position.get("reasons") or ())
    claim = str(position.get("claim") or "")
    if not isinstance(reply, Mapping):
        return [], HELD, claim
    by_n = {int(a["token"][1:]): a for a in args}
    shown_n = {f"n{i}" for i in range(1, len(newer) + 1)}
    shown_w = {f"w{i}" for i in range(1, len(looked) + 1)}
    offered: list[dict[str, Any]] = []
    seen: set[str] = set()
    moved_by: list[str] = []
    for item in reply.get("arguments") or ():
        if not isinstance(item, Mapping):
            continue
        try:
            arg = by_n.get(int(item.get("n") or 0))
        except (TypeError, ValueError):
            arg = None
        verdict = str(item.get("verdict") or "")
        if arg is None or arg["ref"] in seen or verdict not in ARGUMENT_VERDICTS:
            continue
        seen.add(arg["ref"])
        got: dict[str, Any] = {"turn": arg["ref"], "verdict": verdict,
                               "why": _line(item.get("why"))}
        if verdict == OUTWEIGHED and 1 <= int(item.get("stands") or 0) <= len(reasons):
            got["stands"] = int(item["stands"])
        if verdict == MOVED:
            defeats = int(item.get("defeats") or 0)
            evidence = [t for t in [*_tokens(item.get("evidence"), "n"),
                                    *_tokens(item.get("evidence"), "w")]
                        if t in shown_n or t in shown_w]
            if not 1 <= defeats <= len(reasons):
                got["refused"] = WHY_NO_DEFEAT
            elif not evidence:
                got["refused"] = WHY_NO_EFFORT
            else:
                got["defeats"], got["evidence"] = defeats, evidence
                moved_by.append(str(reasons[defeats - 1].get("text") or ""))
        offered.append(got)
    new_claim = _line(reply.get("claim"))
    if moved_by and new_claim and new_claim != claim:
        return offered, REVISED, new_claim
    if moved_by:
        for got in offered:
            if got.get("defeats"):
                got["refused"] = WHY_NO_NEW_CLAIM
                got.pop("defeats", None)
                got.pop("evidence", None)
    return offered, HELD, claim


# ---------------------------------------------------------------- storing


#: BRIEF 876: who is told that a page's riding view changed (the brain's
#: `page_reads.owe_reseal`: the off-turn re-seal that refreshes the
#: assembler's `pages_on_turn`, as a card written by day owes it), or None.
_ON_VIEW: Callable[[str], Any] | None = None


def on_view_changed(hook: Callable[[str], Any] | None) -> None:
    """BRIEF 876: install (or, with None, clear) the hook a position write
    calls with the page id when the page's riding view changed."""
    global _ON_VIEW
    _ON_VIEW = hook


def _riding(held: object) -> str:
    """The brief a position rides with, or "" (`ride_line`'s test, pure)."""
    if not isinstance(held, Mapping) or held.get("state") not in TESTED:
        return ""
    return read_brief(held.get(BRIEF_FIELD)) or ""


def _view_moved(pid: str, before: object, after: object) -> None:
    """BRIEF 876: a written position whose riding view changed owes the
    re-seal; one that left it as it was owes nothing. Never raises."""
    hook = _ON_VIEW
    if hook is None or _riding(before) == _riding(after):
        return
    try:
        hook(str(pid))
    except Exception:  # noqa: BLE001 - the position stands
        log.warning("position: the view hook failed", exc_info=True)


@interests.one_writer
def record(store: StoreLike, pid: str, *, now: float, what: str,
           position: Mapping[str, Any] | None = None, tried: Mapping[str, Any] | None = None,
           expect_call: str = "") -> bool:
    """Put the position (or a formation that wrote nothing) on the page AS
    IT IS NOW, then ONE `page.position` row. The page is not made dirty: a
    position pass's own write arms nothing (no card is due for it)."""
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten"):
        return False
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    if expect_call and (held is None or str(held.get("call") or "") != expect_call):
        log.info("position: page %s's position changed under the test; not written", pid)
        return False
    if position is not None:
        page[FIELD] = dict(position)
    if tried is not None:
        page[TRIED_FIELD] = dict(tried)
    if isinstance(page.get(FAILED_FIELD), Mapping):
        #: BRIEF 907 (c): a call that answered ends the run of failures (None,
        #: so a merge cannot bring it back).
        page[FAILED_FIELD] = None
    if not pages.save_page(store, page, now=now):
        return False
    _view_moved(pid, held, page.get(FIELD))
    row: dict[str, Any] = {"event": EVENT, "page": pid, "what": what,
                           "at": round(float(now), 3), "ts": iso(now)}
    if position is not None:
        row.update(state=position.get("state"), call=position.get("call"),
                   position=dict(position))
    if tried is not None:
        row["tried"] = dict(tried)
    append_ledger(store, pages.LEDGER_SOURCE, row, writer=WRITER)
    return True


@interests.one_writer
def rearm(store: StoreLike, pid: str, *, now: float, why: str, by: str) -> bool:
    """BRIEF 863c: a formation that wrote nothing, re-armed: the page's
    `TRIED_FIELD` cleared (set to None, so a merge cannot bring it back) and
    ONE `page.position` row, `what: "rearmed"`, saying why and holding the
    mark it cleared. Nothing deleted. False when the page is gone, forgotten
    or holds no mark."""
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten"):
        return False
    tried = page.get(TRIED_FIELD)
    if not isinstance(tried, Mapping):
        return False
    page[TRIED_FIELD] = None
    if not pages.save_page(store, page, now=now):
        return False
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": EVENT, "page": pid, "what": "rearmed", "why": why, "by": by,
        "cleared": dict(tried), "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return True



#: BRIEF 866 (1): the catch-up's call for a position held before the FORM
#: wrote a brief: its soul, no state lines, its stored view, one field back.
BRIEF_SYSTEM = (
    "I hold the view below, worked out earlier from what I read, with my reasons, "
    "the case against it I weighed and what would change my mind. I write it short "
    "now, for myself to have at hand when the subject comes up.\n"
    "brief: my view and its main why in one or two sentences, in my own voice, at "
    f"most {BRIEF_CHARS} characters. The view stays the one I hold; I add nothing new."
)

BRIEF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"brief": {"type": "string"}},
    "required": ["brief"],
}


def brief_messages(page: Mapping[str, Any], position: Mapping[str, Any], *,
                   self_block: str = "") -> list[dict[str, str]]:
    """BRIEF 866: the catch-up's ONE call on a held position: the soul and
    `BRIEF_SYSTEM`, then the subject and the view as stored. No state line,
    no conversation, no tool. Pure."""
    body = [f"Subject: {page.get('name') or page.get('id')}", "",
            f"My view: {position.get('claim')}", "My reasons:"]
    body += [f"{n}. {r.get('text')}" for n, r in enumerate(position.get("reasons") or (), 1)
             if isinstance(r, Mapping)]
    against = position.get("against") if isinstance(position.get("against"), Mapping) else {}
    if against.get("text"):
        body.append(f"The case against it I weighed: {against.get('text')}")
    if position.get("would_change"):
        body.append(f"What would change my mind: {position.get('would_change')}")
    return [{"role": "system", "content": _system(self_block, (), BRIEF_SYSTEM)},
            {"role": "user", "content": "\n".join(body)}]


@interests.one_writer
def write_brief(store: StoreLike, pid: str, brief: str, *, now: float, by: str,
                expect_call: str) -> bool:
    """BRIEF 866 (1), the catch-up: `brief` written on the page's position
    and NOTHING ELSE, then ONE `page.position` row (`what: "brief"`). False
    when the page is gone or forgotten, holds no position, its position is
    not the one drafted on (`expect_call`), or the brief is refused."""
    said = read_brief(brief)
    page = pages.load_page(store, pid)
    if not said or page is None or page.get("forgotten"):
        return False
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    if held is None or str(held.get("call") or "") != str(expect_call or ""):
        return False
    page[FIELD] = {**dict(held), BRIEF_FIELD: said}
    if not pages.save_page(store, page, now=now):
        return False
    _view_moved(pid, held, page[FIELD])
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": EVENT, "page": pid, "what": "brief", "brief": said, "by": by,
        "call": held.get("call"), "state": held.get("state"),
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return True


# ---------------------------------------------------------------- the want


def running() -> bool:
    return bool(_RUNNING)


def eligible(page: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]) -> list[str]:
    """The hosts a page with no position would be wanted on, or [] when it
    is not (merged, forgotten, holding a position, refused, a formation that
    wrote nothing and no host it has not seen, or under `HOSTS_MIN` hosts).
    `want`'s own rule for a new formation, read by the catch-up's census
    (BRIEF 863). Pure."""
    if page.get("merged_into") or page.get("forgotten") or isinstance(
            page.get(FIELD), Mapping) or refusal(page):
        return []
    hosts = source_hosts(page, legacy)
    tried = page.get(TRIED_FIELD) if isinstance(page.get(TRIED_FIELD), Mapping) else None
    if tried is not None and set(hosts) <= tried_hosts(page, tried, legacy):
        return []
    return hosts if len(hosts) >= HOSTS_MIN else []


def tried_hosts(page: Mapping[str, Any], tried: Mapping[str, Any],
                legacy: Mapping[str, Sequence[str]]) -> set[str]:
    """BRIEF 865 (12-07 live finding: 293 re-armed rows in ten minutes): the
    source hosts a formation that wrote nothing had AT THE TRY, for ANY why.
    The mark's own `hosts`, and the hosts of the page's `sources` filed at
    or before the mark's `ts` (a row with no filing stamp counts as filed
    before), so a mark written with fewer hosts than the page had (hosts
    [] by a pre-863c step 1) still holds: only a host filed after the try
    re-arms the page. Pure."""
    from .common import epoch

    seen = {str(h) for h in (tried.get("hosts") or ()) if str(h)}
    at = epoch(tried.get("ts"))
    if at is None:
        return seen
    for m in sources(page, legacy):
        filed = epoch(m.get("filed_at"))
        if filed is None or filed <= at:
            seen.update(member_hosts(m, legacy))
    return seen


def new_hosts(page: Mapping[str, Any], position: Mapping[str, Any] | None,
              legacy: Mapping[str, Sequence[str]]) -> list[str]:
    """BRIEF 867 (d): A NEW HOST. The hosts of the page's sources filed after
    the position was last weighed that are not among those it was formed or
    last weighed on: its `seen_hosts` (the sources AND the pass's own search
    hits, written by every form and re-weigh, so a pass's own rows arm
    nothing) and every host filed at or before that weighing. [] for an
    untested position. Pure."""
    from .common import epoch

    if not isinstance(position, Mapping) or position.get("state") not in TESTED:
        return []
    since = _weighed_at(position)
    seen = {str(h) for h in (position.get("seen_hosts") or ()) if str(h)}
    later: list[str] = []
    for m in sources(page, legacy):
        filed = epoch(m.get("filed_at"))
        hosts = member_hosts(m, legacy)
        if filed is None or filed <= since:
            seen.update(hosts)
        else:
            later += hosts
    return sorted({h for h in later if h not in seen})


def want(store: StoreLike, now: float, *, fresh: bool = False) -> str:
    """The ONE page a position want is held for, or "". An untested position
    (its test was cancelled or reached no model) goes first; then a page with
    no position, not refused, whose sourced rows rest on two hosts or more,
    the most hosts first. BRIEF 867: a held position with a new host
    (`new_hosts`) is re-weighed as one with an unweighed argument is; and
    among new formations a page that rode in a talk with him (`RODE_STATE`)
    goes before one that did not. A page whose formation wrote nothing is wanted again
    only when a host it has not seen arrives, so a pass's own write arms
    nothing. While a pass runs, nothing is wanted. Re-read at most every
    `WANT_EVERY_S`. Never raises."""
    if _RUNNING:
        return ""
    at = _WANT_CACHE.get("at")
    if not fresh and isinstance(at, float) and now - at < WANT_EVERY_S \
            and _WANT_CACHE.get("store") == id(store):
        pid = str(_WANT_CACHE.get("pid") or "")
        return "" if pid and now - _BACKOFF.get(pid, -BACKOFF_S) < BACKOFF_S else pid
    best: tuple[int, int, int, str] | None = None
    last: tuple[int, int, int, str] | None = None
    try:
        legacy = legacy_hosts(store)
        rode = read_rode(store)
        for page in pages.all_pages(store):
            pid = str(page.get("id") or "")
            if not pid or page.get("merged_into") or page.get("forgotten"):
                continue
            if now - _BACKOFF.get(pid, -BACKOFF_S) < BACKOFF_S:
                continue
            #: BRIEF 907 (c): a failure written on the page holds across a
            #: restart, by the same `BACKOFF_S`.
            failed = failed_at(page)
            if failed is not None and 0.0 <= now - failed < BACKOFF_S:
                continue
            #: BRIEF 927: a page whose call failed at one argument rests
            #: until its rest eases or something new comes; only this page.
            if rest_of(page, now, legacy) is not None:
                continue
            held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
            rank = None
            if held is not None:
                if held.get("state") == UNTESTED:
                    rank = (0, 0, 0, pid)
                elif unweighed(held):
                    #: BRIEF O2: a new argument of his (or a concession of
                    #: its own) tagged after a talk arms the re-weigh, as
                    #: the same one position want.
                    rank = (0, 1, 0, pid)
                elif new_hosts(page, held, legacy):
                    #: BRIEF 867 (d): a source from a host it has not weighed.
                    rank = (0, 2, 0, pid)
            elif hosts := eligible(page, legacy):
                #: BRIEF 867 (b): forming follows what he talks about.
                rank = (1, 0 if pid in rode else 1, -len(hosts), pid)
            if rank is None:
                continue
            if pid == _LAST["pid"]:
                last = rank
            else:
                best = rank if best is None or rank < best else best
    except Exception:  # noqa: BLE001 - an unreadable store wants nothing
        log.warning("position: the pages could not be read for the want", exc_info=True)
        return ""
    best = best if best is not None else last
    pid = best[3] if best is not None else ""
    _WANT_CACHE.update(at=float(now), pid=pid, store=id(store))
    return pid


def forget_want() -> None:
    """The cached want is dropped (a pass ran, or a test's seam)."""
    _WANT_CACHE.update(at=None, pid="", store=None)


#: The one refresh of the want in flight, on a worker thread (`want_cached`).
_REFRESH: dict[str, threading.Thread | None] = {"thread": None}


def want_cached(store: StoreLike, now: float) -> str:
    """BRIEF 762: THE WANT AS THE SOCIAL MOMENT'S TICK MAY READ IT: ON THE
    LOOP, SO IT READS NOTHING. `want` reads every page row, and
    `inner_life.held_wants` is called inside the tick's read-ahead
    (`moment._mull_candidates`), where a read nobody took ahead is a read on
    the loop. So the tick gets the last answer for this store, and a stale
    one starts ONE refresh on a worker thread (`want(fresh=True)`); the
    first tick after boot holds no position want until it lands. Never
    raises."""
    if _RUNNING:
        return ""
    at = _WANT_CACHE.get("at")
    mine = _WANT_CACHE.get("store") == id(store)
    if not mine or not isinstance(at, float) or now - at >= WANT_EVERY_S:
        running_ = _REFRESH.get("thread")
        if running_ is None or not running_.is_alive():
            thread = threading.Thread(target=_refresh, args=(store, float(now)),
                                      name="position-want", daemon=True)
            _REFRESH["thread"] = thread
            thread.start()
        if not mine:
            return ""
    pid = str(_WANT_CACHE.get("pid") or "")
    return "" if pid and now - _BACKOFF.get(pid, -BACKOFF_S) < BACKOFF_S else pid


def _refresh(store: StoreLike, now: float) -> None:
    try:
        want(store, now, fresh=True)
    except Exception:  # noqa: BLE001 - `want` never raises; a closed store here
        log.warning("position: the want's refresh failed", exc_info=True)


def wait_refresh(timeout: float = 10.0) -> None:
    """The refresh in flight, finished (a test's seam)."""
    thread = _REFRESH.get("thread")
    if thread is not None:
        thread.join(timeout)


# ---------------------------------------------------------------- the pass


def failure_of(exc: BaseException) -> str:
    """BRIEF 907 (c): what a failed call was, from the gateway's own error
    (read by its class names and `finish_reason`, the mind importing no brain
    module): `TOO_LONG` for a reply cut at its cap (`BadJson` with
    `finish_reason` "length"), `HELD_BACK` for a call held while the robot
    speaks (`AmbientHeld`, nothing sent), `NOT_JSON` for any other `BadJson`,
    else `NO_ANSWER`. Pure."""
    names = {c.__name__ for c in type(exc).__mro__}
    if "AmbientHeld" in names:
        return HELD_BACK
    if str(getattr(exc, "finish_reason", "") or "") == "length":
        return TOO_LONG
    return NOT_JSON if "BadJson" in names else NO_ANSWER


async def _asked(ask: Ask, messages: list[dict[str, str]], schema: Mapping[str, Any], *,
                 name: str, consumer: str, max_tokens: int, args: int = 0
                 ) -> tuple[Mapping[str, Any] | None, str]:
    """One call: `(reply, "")`, or `(None, why)` with what it was
    (`failure_of`). BRIEF 907 (c): the cause is returned and the line names
    it; a call held behind its speech is no failure and says so at INFO."""
    try:
        got = await ask(messages, schema, schema_name=name, consumer=consumer,
                        max_tokens=max_tokens)
    except Exception as exc:  # noqa: BLE001 - the cause is returned; a cancel propagates
        why = failure_of(exc)
        if why == HELD_BACK:
            log.info("position: the %s call was %s; not sent", consumer, why)
        else:
            log.warning("position: the %s call failed: %s (%d argument(s), %s: %s)",
                        consumer, why, args, type(exc).__name__, exc)
        return None, why
    if not isinstance(got, Mapping):
        log.warning("position: the %s call failed: %s (a reply of %s)", consumer, NOT_JSON,
                    type(got).__name__)
        return None, NOT_JSON
    #: BRIEF 927: a field past its bound is refused here, before any of the
    #: reply is read, whether or not the engine honoured the bound.
    if over := over_bound(got, schema):
        log.warning("position: the %s call failed: %s (%d argument(s), %s)", consumer,
                    OVER_BOUND, args, over)
        return None, OVER_BOUND
    return got, ""


def _batch(position: Mapping[str, Any] | None) -> int:
    """BRIEF 907 (a, b): the most arguments one test call on this position
    takes: `TEST_BATCH`, or less after a reply cut at the cap. Pure."""
    cap = (position or {}).get(BATCH_FIELD) if isinstance(position, Mapping) else None
    try:
        return max(1, min(TEST_BATCH, int(cap))) if cap is not None else TEST_BATCH
    except (TypeError, ValueError):
        return TEST_BATCH


def failed_at(page: Mapping[str, Any]) -> float | None:
    """BRIEF 907 (c): when the page's last call failed, from its row, or
    None. Pure."""
    mark = page.get(FAILED_FIELD)
    if not isinstance(mark, Mapping):
        return None
    try:
        return float(mark.get("at"))
    except (TypeError, ValueError):
        return None


def _open_refs(position: Mapping[str, Any] | None) -> list[str]:
    """BRIEF 927: the arguments of his (and its own concessions) not yet
    weighed on a position, by turn. Pure."""
    if not isinstance(position, Mapping):
        return []
    return sorted({str(g.get("turn") or "")
                   for g in [*(position.get("offered") or ()),
                             *(position.get(CONCEDED_FIELD) or ())]
                   if isinstance(g, Mapping) and g.get("verdict") == UNWEIGHED})


def _rest_mark(page: Mapping[str, Any]) -> Mapping[str, Any] | None:
    mark = page.get(FAILED_FIELD)
    rest = mark.get(REST_FIELD) if isinstance(mark, Mapping) else None
    return rest if isinstance(rest, Mapping) else None


def rest_of(page: Mapping[str, Any], now: float,
            legacy: Mapping[str, Sequence[str]] | None = None) -> float | None:
    """BRIEF 927: the pressure a failure at one argument left on the page's
    next call (`REST_FIELD`), or None when it is clear: eased to `REST_WANT`,
    or a source or a turn of his filed on the page after it, or an argument
    of his tagged that it did not hold open then. Pure."""
    rest = _rest_mark(page)
    if rest is None:
        return None
    try:
        at, n = float(rest.get("at")), max(1, int(rest.get("n") or 1))
    except (TypeError, ValueError):
        return None
    held = pressure(at, now=now, weight=REST_W * n, half_life=REST_HL_S)
    if held <= REST_WANT:
        return None
    legacy = legacy or {}
    for m in pages.members(page):
        stamp = epoch(m.get("filed_at"))
        if stamp is None or stamp <= at:
            continue
        if _sourced(m, legacy) or (str(m.get("kind") or "") == pages.K_TURN
                                   and str(m.get("standing") or "") == pages.TOLD):
            return None
    held_pos = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    if set(_open_refs(held_pos)) - {str(r) for r in rest.get("open") or ()}:
        return None
    return held


def rest_until(page: Mapping[str, Any]) -> float | None:
    """BRIEF 927: when the page's rest eases on its own, or None. Pure."""
    rest = _rest_mark(page)
    try:
        at, n = float((rest or {}).get("at")), max(1, int((rest or {}).get("n") or 1))
    except (TypeError, ValueError):
        return None
    return pressure_clears_at(at, weight=REST_W * n, half_life=REST_HL_S, want=REST_WANT)


@interests.one_writer
def note_failed(store: StoreLike, pid: str, *, now: float, why: str, step: str,
                args: int = 0, expect_call: str = "") -> bool:
    """BRIEF 907 (c): a failed call written ON THE PAGE with the try
    (`FAILED_FIELD`: why, step, try, the arguments it carried) and ONE
    `page.position` row (`what: "failed"`), so a restart does not retry it at
    once. A reply cut at its cap (`TOO_LONG`) also halves the position's own
    batch (`BATCH_FIELD`), so the next try takes fewer arguments and is
    never the same call. A call held behind its speech is not written."""
    if why == HELD_BACK:
        return False
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten"):
        return False
    before = page.get(FAILED_FIELD) if isinstance(page.get(FAILED_FIELD), Mapping) else {}
    tries = int(before.get("try") or 0) + 1
    mark: dict[str, Any] = {"why": why, "step": step, "try": tries, "args": int(args),
                            "at": round(float(now), 3), "ts": iso(now)}
    page[FAILED_FIELD] = mark
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    prior = before.get(REST_FIELD) if isinstance(before.get(REST_FIELD), Mapping) else None
    if why in RESTING_WHYS and int(args) == 1:
        #: BRIEF 927: no smaller call is left: the page rests, one more
        #: rest in a row weighing more, the arguments open now named so
        #: only a new one clears it.
        mark[REST_FIELD] = {"n": int((prior or {}).get("n") or 0) + 1,
                            "at": round(float(now), 3), "open": _open_refs(held)}
    elif prior is not None:
        mark[REST_FIELD] = dict(prior)
    if why == TOO_LONG and args and held is not None and (
            not expect_call or str(held.get("call") or "") == expect_call):
        page[FIELD] = {**dict(held), BATCH_FIELD: max(1, int(args) // 2)}
        mark["next_batch"] = page[FIELD][BATCH_FIELD]
    if not pages.save_page(store, page, now=now):
        return False
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": EVENT, "page": pid, "what": "failed", **mark}, writer=WRITER)
    return True


def _failed(store: StoreLike, pid: str, at: float, why: str, step: str, args: int = 0,
            call: str = "") -> dict[str, Any]:
    """The outcome of a call that failed: written (`note_failed`) and backed
    off in memory unless it was held behind its speech (BRIEF 907 (c))."""
    if why != HELD_BACK:
        _BACKOFF[pid] = at
        try:
            note_failed(store, pid, now=at, why=why, step=step, args=args, expect_call=call)
        except Exception:  # noqa: BLE001 - the in-memory backoff still holds
            log.warning("position: the failure on %s could not be written", pid,
                        exc_info=True)
    return {"outcome": "unreachable", "page": pid, "step": step, "why": why}


async def _search(search: Search | None, query: str) -> list[dict[str, Any]]:
    if search is None:
        return []
    try:
        hits = await search(query)
    except Exception:  # noqa: BLE001 - the form call is told the search found nothing
        log.warning("position: the search for the other side failed", exc_info=True)
        return []
    out = []
    for hit in list(hits or ())[:HITS_MAX]:
        url = str(hit.get("url") or hit.get("href") or "")
        text = _line(hit.get("text") or hit.get("body") or hit.get("title"))
        if text:
            out.append({"url": url, "hosts": pages.hosts_in(url), "text": text, "when": ""})
    for n, hit in enumerate(out, 1):
        hit["token"] = f"s{n}"
    return out


#: BRIEF 865: `() -> str`, the soul's section as the mull carries it.
SelfBlock = Callable[[], str]
#: BRIEF 865 (amendment): `(store, now) -> lines`, how it is right now.
StateLines = Callable[[StoreLike, float], Sequence[str]]


def _soul(self_block: SelfBlock | None) -> str:
    if self_block is None:
        return ""
    try:
        return str(self_block() or "")
    except Exception:  # noqa: BLE001 - no soul read is the call without one
        log.warning("position: the Self block could not be read", exc_info=True)
        return ""


def _state_now(state_lines: StateLines | None, store: StoreLike, at: float) -> list[str]:
    try:
        return [str(x) for x in (state_lines or state_lines_of)(store, at) if str(x).strip()]
    except Exception:  # noqa: BLE001 - how it is, unread, is no line
        log.warning("position: how it is now could not be read", exc_info=True)
        return []


async def run(store: StoreLike, pid: str, *, ask: Ask, search: Search | None,
              now: float | None = None, day: str | None = None,
              clock: Callable[[], float] = time.time,
              self_block: SelfBlock | None = None,
              state_lines: StateLines | None = None) -> dict[str, Any]:
    """One position pass on page `pid`: FORM (stored at once, `untested`),
    then TEST. A cancel during the test leaves the position untested; one
    that reached no model is wanted again after `BACKOFF_S`. Returns what
    happened. The store's reads and writes go to a worker thread."""
    import asyncio

    if _RUNNING:
        return {"outcome": "busy", "page": pid}
    _RUNNING.add(pid)
    _LAST["pid"] = pid
    forget_want()
    try:
        at = clock() if now is None else float(now)
        page = await asyncio.to_thread(pages.load_page, store, pid)
        if page is None:
            return {"outcome": "none", "page": pid, "why": "no page"}
        held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
        why = refusal(page)
        if why:
            return {"outcome": "refused", "page": pid, "why": why}
        soul = _soul(self_block)
        state = await asyncio.to_thread(_state_now, state_lines, store, at)
        legacy = await asyncio.to_thread(legacy_hosts, store)
        if held is not None and held.get("state") in TESTED and (
                unweighed(held) or new_hosts(page, held, legacy)):
            #: BRIEF O2: step 2 as a revision, citing the position's call.
            #: BRIEF 867 (d): and on a source from a host it has not weighed.
            return await _revise(store, page, held, call=str(held.get("call") or ""),
                                 ask=ask, search=search, at=at, day=day, clock=clock,
                                 soul=soul, state=state)
        if held is None or held.get("state") != UNTESTED:
            formed = await _form(store, page, ask=ask, search=search, at=at, day=day,
                                 soul=soul, state=state)
            if formed.get("outcome") != "formed":
                return formed
            held = formed["position"]
        return await _test(store, page, held, ask=ask, at=at, day=day, clock=clock,
                           soul=soul, state=state)
    finally:
        _RUNNING.discard(pid)


async def _form(store: StoreLike, page: Mapping[str, Any], *, ask: Ask,
                search: Search | None, at: float, day: str | None, soul: str = "",
                state: Sequence[str] = ()) -> dict[str, Any]:
    import asyncio

    pid = str(page["id"])
    legacy = await asyncio.to_thread(legacy_hosts, store)
    rows = await asyncio.to_thread(source_rows, store, page, day=day, legacy=legacy)
    #: BRIEF 863c: the SAME count `want` armed on (`source_hosts`).
    hosts = source_hosts(page, legacy)
    if len(hosts) < HOSTS_MIN:
        await asyncio.to_thread(record, store, pid, now=at, what="none",
                                tried={"why": WHY_ONE_HOST, "hosts": hosts, "ts": iso(at)})
        return {"outcome": "none", "page": pid, "why": WHY_ONE_HOST}
    query = opposing_query(page)
    hits = await _search(search, query)
    own = await asyncio.to_thread(own_rows, store, page, day=day, legacy=legacy)
    care = await asyncio.to_thread(care_lines, store, page, day=day)
    mood_word = await asyncio.to_thread(formed_mood, store)
    reply, failure = await _asked(ask, form_messages(page, rows, hits, query, self_block=soul,
                                                     care=care, state=state, own=own),
                                  FORM_SCHEMA, name="position_form", consumer=CONSUMER_FORM,
                                  max_tokens=FORM_MAX_TOKENS)
    if reply is None:
        return await asyncio.to_thread(_failed, store, pid, at, failure, "form")
    position, why = read_form(reply, rows, hits, own)
    if position is None:
        await asyncio.to_thread(record, store, pid, now=at, what="none",
                                tried={"why": why, "hosts": hosts, "ts": iso(at)})
        return {"outcome": "none", "page": pid, "why": why}
    position.update(call=f"pos-{uuid.uuid4().hex[:12]}", formed_at=iso(at), at=round(at, 3),
                    query=query, formed_mood=mood_word,
                    #: BRIEF 867 (d): its own search's hosts are seen too, so
                    #: the night filing them back arms nothing.
                    seen_hosts=sorted({*hosts, *(h for x in hits for h in x.get("hosts") or ())}))
    #: Stored AT ONCE: an aborted test applies nothing, and the claim it
    #: formed without him is kept to measure what his arguments changed.
    if not await asyncio.to_thread(record, store, pid, now=at, what="formed",
                                   position=position):
        return {"outcome": "none", "page": pid, "why": "the page could not be written"}
    return {"outcome": "formed", "page": pid, "position": position}


async def _test(store: StoreLike, page: Mapping[str, Any], position: Mapping[str, Any], *,
                ask: Ask, at: float, day: str | None,
                clock: Callable[[], float], soul: str = "",
                state: Sequence[str] = ()) -> dict[str, Any]:
    import asyncio

    pid = str(page["id"])
    args = await asyncio.to_thread(arguments, store, page, day=day)
    formed = float(position.get("at") or 0.0)
    rows = await asyncio.to_thread(source_rows, store, page, day=day)
    newer = [dict(r) for r in rows if _filed_after(r.get("filed_at"), formed)]
    for n, row in enumerate(newer, 1):
        row["token"] = f"n{n}"
    out = dict(position)
    reply: Mapping[str, Any] | None = None
    #: BRIEF 907 (a): the first few that fit; the rest are kept on the
    #: position as not yet weighed, so the re-weigh takes them next.
    args, left = args[:_batch(position)], args[_batch(position):]
    if args:
        reply, failure = await _asked(ask, test_messages(page, position, args, newer,
                                                         self_block=soul, state=state),
                                      TEST_SCHEMA, name="position_test",
                                      consumer=CONSUMER_TEST, max_tokens=TEST_MAX_TOKENS,
                                      args=len(args))
        if reply is None:
            got = await asyncio.to_thread(_failed, store, pid, at, failure, "test", len(args),
                                          str(position.get("call") or ""))
            return {**got, "outcome": "untested", "position": position}
        offered, state, claim = read_test(reply, position, args, newer)
        offered += [{"turn": a["ref"], "verdict": UNWEIGHED, "quote": a["text"]} for a in left]
    else:
        #: Nothing of his on the page to weigh: held as formed, no call.
        offered, state, claim = [], HELD, str(position.get("claim") or "")
    when = clock()
    if state == REVISED:
        out["history"] = [*(position.get("history") or ()), {
            "claim": position.get("claim"), "call": position.get("call"), "ts": iso(when),
            "why": [g.get("why") for g in offered if g.get("defeats")]}]
        out["claim"] = claim
        #: BRIEF 866: the same call rewrites the short form; none, or one
        #: over the bound, and the old one goes (it was the old view's).
        brief = read_brief(reply.get(BRIEF_FIELD)) if isinstance(reply, Mapping) else ""
        if brief:
            out[BRIEF_FIELD] = brief
        else:
            out.pop(BRIEF_FIELD, None)
    out.update(offered=[*(position.get("offered") or ()), *offered], state=state,
               tested_at=iso(when))
    if not await asyncio.to_thread(record, store, pid, now=when, what="tested", position=out,
                                   expect_call=str(position.get("call") or "")):
        return {"outcome": "untested", "page": pid, "position": position}
    return {"outcome": state, "page": pid, "position": out, "call": out.get("call")}


def _filed_after(filed: object, formed: float) -> bool:
    from .common import epoch

    stamp = epoch(filed)
    return stamp is not None and stamp > formed


# ------------------------------------------------------------ O2: revision


def unweighed(position: Mapping[str, Any] | None) -> bool:
    """BRIEF O2: does a position hold an argument of his tagged and not yet
    weighed, or a concession of its own not yet re-weighed? Pure."""
    if not isinstance(position, Mapping):
        return False
    return any(isinstance(g, Mapping) and g.get("verdict") == UNWEIGHED
               for g in [*(position.get("offered") or ()),
                         *(position.get(CONCEDED_FIELD) or ())])


def _weighed_at(position: Mapping[str, Any]) -> float:
    from .common import epoch

    stamps = [float(position.get("at") or 0.0), epoch(position.get("tested_at")) or 0.0]
    return max(stamps)


async def revise(store: StoreLike, pid: str, *, call: str | None, ask: Ask,
                 search: Search | None, now: float | None = None, day: str | None = None,
                 clock: Callable[[], float] = time.time, self_block: SelfBlock | None = None,
                 state_lines: StateLines | None = None) -> dict[str, Any]:
    """BRIEF O2: STEP 2 AS A REVISION of the position whose call is `call`.
    Without a call id it RAISES (`ValueError`): a revision always names what
    it revises, and nothing else has a write path to a position (a reply has
    none). Weighs the arguments tagged `UNWEIGHED`; "moved" stands only with
    a defeated reason and a row newer than the last weighing [n] or a row of
    THIS run's one search [w] (`read_test`). Written only while the page
    still holds that call (`record(expect_call=)`)."""
    import asyncio

    if not str(call or "").strip():
        raise ValueError(WHY_NO_CALL)
    if _RUNNING:
        return {"outcome": "busy", "page": pid}
    _RUNNING.add(pid)
    _LAST["pid"] = pid
    forget_want()
    try:
        at = clock() if now is None else float(now)
        page = await asyncio.to_thread(pages.load_page, store, pid)
        held = (page or {}).get(FIELD) if isinstance(page, Mapping) else None
        if page is None or not isinstance(held, Mapping):
            return {"outcome": "none", "page": pid, "why": "no position"}
        soul = _soul(self_block)
        state = await asyncio.to_thread(_state_now, state_lines, store, at)
        return await _revise(store, page, held, call=str(call), ask=ask, search=search,
                             at=at, day=day, clock=clock, soul=soul, state=state)
    finally:
        _RUNNING.discard(pid)


async def _revise(store: StoreLike, page: Mapping[str, Any], position: Mapping[str, Any], *,
                  call: str, ask: Ask, search: Search | None, at: float, day: str | None,
                  clock: Callable[[], float], soul: str = "",
                  state: Sequence[str] = ()) -> dict[str, Any]:
    import asyncio

    if not str(call or "").strip():
        raise ValueError(WHY_NO_CALL)
    pid = str(page["id"])
    if str(position.get("call") or "") != call:
        return {"outcome": "none", "page": pid, "why": "the position's call changed"}
    open_ = [g for g in (position.get("offered") or ())
             if isinstance(g, Mapping) and g.get("verdict") == UNWEIGHED]
    #: BRIEF 867 (c): a point it granted aloud is weighed as an argument
    #: (its own sentence), so the outcome it may tell is reasoned.
    granted = [g for g in (position.get(CONCEDED_FIELD) or ())
               if isinstance(g, Mapping) and g.get("verdict") == UNWEIGHED]
    pending = [(str(g.get("turn") or ""), str(g.get("quote") or "")) for g in open_]
    pending += [(f"{CONCEDED_KEY}:{g.get('turn')}", f"A point I granted: {g.get('quote')}")
                for g in granted]
    rows = await asyncio.to_thread(source_rows, store, page, day=day)
    since = _weighed_at(position)
    newer = [dict(r) for r in rows if _filed_after(r.get("filed_at"), since)]
    for n, row in enumerate(newer, 1):
        row["token"] = f"n{n}"
    #: BRIEF 867 (d): a newer source from a host it has not weighed is
    #: weighed as an argument (its row's words).
    legacy = await asyncio.to_thread(legacy_hosts, store)
    fresh_hosts = set(new_hosts(page, position, legacy))
    #: BRIEF 907 (a): a row an earlier batch of this re-weigh weighed is not
    #: weighed again.
    done_rows = {str(x) for x in position.get(ROWS_WEIGHED) or ()}
    pending += [(f"row:{r.get('ref')}", str(r.get("text") or "")) for r in newer
                if fresh_hosts & set(r.get("hosts") or ())
                and f"row:{r.get('ref')}" not in done_rows]
    #: BRIEF 907 (a): THE FIRST FEW THAT FIT (`_batch`); the rest stay
    #: unweighed and keep the want armed, taken by the next call.
    size = _batch(position)
    args = [{"token": f"a{n}", "ref": ref,
             "text": truncate(" ".join(text.split()), ROW_CHARS)}
            for n, (ref, text) in enumerate(pending[:size], 1)]
    batch_refs = {a["ref"] for a in args}
    rows_left = [ref for ref, _text in pending[size:] if ref.startswith("row:")]
    looked: list[dict[str, Any]] = []
    if args:
        #: The one search of this run: the subject and his first argument,
        #: so a fact it can check is looked at before the verdict.
        looked = await _search(search, truncate(
            f"{short_subject(page)} {args[0]['text']}", LINE_CHARS))
        for n, row in enumerate(looked, 1):
            row["token"] = f"w{n}"
    reply: Mapping[str, Any] | None = None
    if args:
        reply, failure = await _asked(ask, test_messages(page, position, args, newer, looked,
                                                         self_block=soul, state=state),
                                      TEST_SCHEMA, name="position_test",
                                      consumer=CONSUMER_TEST, max_tokens=TEST_MAX_TOKENS,
                                      args=len(args))
        if reply is None:
            return await asyncio.to_thread(_failed, store, pid, at, failure, "revise",
                                           len(args), call)
        offered, verdict, claim = read_test(reply, position, args, newer, looked)
    else:
        offered, verdict, claim = [], HELD, str(position.get("claim") or "")
    when = clock()
    weighed = {g["turn"]: g for g in offered}
    out = dict(position)
    out["offered"] = [
        ({**{k: v for k, v in g.items() if k in ("turn", "quote", "talk")},
          **weighed[str(g.get("turn") or "")], "by": call}
         if isinstance(g, Mapping) and g.get("verdict") == UNWEIGHED
         and str(g.get("turn") or "") in weighed else dict(g))
        for g in (position.get("offered") or ())]
    if not args or reply is not None:
        #: A concession is re-weighed by this pass whatever it found.
        #: BRIEF 867 (c): with the outcome and its why, for the telling.
        out[CONCEDED_FIELD] = [
            {**dict(g), "verdict": "weighed", "by": call,
             "outcome": REVISED if verdict == REVISED else HELD,
             "why": str(weighed.get(f"{CONCEDED_KEY}:{g.get('turn')}", {}).get("why") or "")}
            #: BRIEF 907 (a): only a concession this call was shown.
            if isinstance(g, Mapping) and g.get("verdict") == UNWEIGHED
            and (not args or f"{CONCEDED_KEY}:{g.get('turn')}" in batch_refs) else dict(g)
            for g in (position.get(CONCEDED_FIELD) or ())]
    if rows_left:
        #: BRIEF 907 (a): newer rows are still to be weighed: the weighing
        #: stamp and the hosts seen stay as they were (so the rows left keep
        #: the want armed), and the rows this call weighed are listed.
        out[ROWS_WEIGHED] = sorted(done_rows | {r for r in batch_refs if r.startswith("row:")})
    else:
        #: BRIEF 867 (d): the hosts it has now weighed on: every source's and
        #: this run's own search's, so neither arms the next re-weigh.
        out["seen_hosts"] = sorted({*(str(h) for h in position.get("seen_hosts") or ()),
                                    *source_hosts(page, legacy),
                                    *(h for x in looked for h in x.get("hosts") or ())})
        out.pop(ROWS_WEIGHED, None)
    if args and not weighed:
        #: The call answered and weighed none of them: kept as weighed with
        #: no verdict, so the want is spent and not re-armed by the same words.
        #: BRIEF 907 (a): only those this call was shown.
        out["offered"] = [{**dict(g), "verdict": NOT_AN_ARGUMENT, "why": "", "by": call}
                          if isinstance(g, Mapping) and g.get("verdict") == UNWEIGHED
                          and str(g.get("turn") or "") in batch_refs
                          else dict(g) for g in out["offered"]]
    if verdict == REVISED:
        new_call = f"pos-{uuid.uuid4().hex[:12]}"
        out["history"] = [*(position.get("history") or ()), {
            "claim": position.get("claim"), "call": call, "by": new_call, "ts": iso(when),
            "why": [g.get("why") for g in offered if g.get("defeats")]}]
        out.update(claim=claim, call=new_call, state=REVISED)
        brief = read_brief(reply.get(BRIEF_FIELD)) if isinstance(reply, Mapping) else ""
        if brief:
            out[BRIEF_FIELD] = brief
        else:
            out.pop(BRIEF_FIELD, None)
    if not rows_left or not position.get("tested_at"):
        out["tested_at"] = iso(when)
    if not await asyncio.to_thread(record, store, pid, now=when,
                                   what="revised" if verdict == REVISED else "reweighed",
                                   position=out, expect_call=call):
        return {"outcome": "none", "page": pid, "why": "the position changed under it"}
    return {"outcome": REVISED if verdict == REVISED else str(out.get("state") or HELD),
            "page": pid, "position": out, "call": out.get("call"), "revises": call}


# ------------------------------------------------------- O2: once a talk


TAG_SYSTEM = (
    "I read a talk I just had, against a view I hold on its subject. His lines "
    "are marked [h], mine [r]. For each sentence that bears on my view I quote it "
    "exactly, give the mark of the line it is in, and say what it is: \""
    f"{NEW_ARGUMENT}\" when he gives a reason against my view I have not weighed "
    f"yet; \"{WEIGHED_ALREADY}\" when it is one I have weighed (listed below); \""
    f"{CONTRARY}\" when he only says he sees it otherwise, with no reason; \""
    f"{CONCESSION}\" only when I myself granted that a reason of mine fails, in my "
    "own sentence. A courtesy (\"fair point\", \"good question\") is not a "
    "concession. A sentence on another subject is left out. In stated I say "
    "whether I told him my view itself in a line of mine [r]."
)

TAG_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "tags": {"type": "array", "maxItems": TAGS_MAX, "items": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": list(TAG_KINDS)},
                           "turn": {"type": "string", "maxLength": TAG_TURN_CHARS},
                           "quote": {"type": "string", "maxLength": LINE_CHARS}},
            "required": ["kind", "turn", "quote"]}},
        #: BRIEF 867 (c): whether its view was stated aloud in the talk.
        "stated": {"type": "boolean"},
    },
    "required": ["tags", "stated"],
}
#: BRIEF 942 (rider): was 600 by hand; now from `TAG_SCHEMA`'s bounds.
TAG_MAX_TOKENS = cap_of(TAG_SCHEMA)


def read_stated(reply: Mapping[str, Any] | None) -> bool:
    """BRIEF 867 (c): the tag reply's `stated`, True only for a JSON true. Pure."""
    return isinstance(reply, Mapping) and reply.get("stated") is True


def _norm_words(text: object) -> list[str]:
    return re.findall(r"[a-z0-9']+", str(text or "").lower().replace("’", "'"))


def _quoted_in(quote: str, text: str) -> bool:
    words, said = _norm_words(quote), _norm_words(text)
    if not words:
        return False
    n = len(words)
    return any(said[i:i + n] == words for i in range(len(said) - n + 1))


def is_courtesy(quote: object) -> bool:
    """BRIEF O2: "fair point" is not a concession: a sentence made only of
    courtesy words grants nothing. Pure."""
    words = _norm_words(quote)
    return not words or all(w in COURTESY_WORDS for w in words)


def stretches(talk: Sequence[Mapping[str, Any]], held: Sequence[Mapping[str, Any]]
              ) -> dict[str, list[dict[str, Any]]]:
    """BRIEF O2: each page's stretch of a talk: a turn of his ON a page (the
    one matcher, `subject.turn_on`, against the page's name; the most words,
    the lower id on a tie) opens that page's stretch, and every line after it
    belongs there until a turn of his on another page. Lines before any are on
    none. So with two positions in one talk each is shown, and tagged on, only
    its own stretch. `talk` is `{id, his, text}` oldest first. Pure."""
    from . import subject

    out: dict[str, list[dict[str, Any]]] = {}
    on = ""
    for line in talk:
        if line.get("his"):
            best: tuple[int, str] | None = None
            for page in held:
                found = subject.turn_on(str(line.get("text") or ""),
                                        str(page.get("name") or page.get("id")))
                if found:
                    key = (-len(found.words), str(page["id"]))
                    best = key if best is None or key < best else best
            on = best[1] if best is not None else on
        if on:
            out.setdefault(on, []).append(dict(line))
    return out


def _tokened(stretch: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    out, h, r = [], 0, 0
    for line in stretch:
        if line.get("his"):
            h += 1
            out.append({**dict(line), "token": f"h{h}"})
        else:
            r += 1
            out.append({**dict(line), "token": f"r{r}"})
    return out


def tag_messages(page: Mapping[str, Any], position: Mapping[str, Any],
                 stretch: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """The tag call: the claim, the reasons and what was already offered,
    then the page's stretch of the talk, his lines [h] and its own [r]. No
    turn id, no name. Pure."""
    body = [f"Subject: {page.get('name') or page.get('id')}", "",
            f"My view: {position.get('claim')}", "My reasons:"]
    body += [f"{n}. {r.get('text')}" for n, r in enumerate(position.get("reasons") or (), 1)
             if isinstance(r, Mapping)]
    weighed = [g for g in (position.get("offered") or ())
               if isinstance(g, Mapping) and (g.get("quote") or g.get("why"))]
    if weighed:
        body += ["", "Arguments already offered:"]
        body += [f"- {g.get('quote') or g.get('why')}" for g in weighed]
    body += ["", "The talk:"]
    body += [f"[{x['token']}] {' '.join(str(x.get('text') or '').split())}"
             for x in _tokened(stretch)]
    return [{"role": "system", "content": TAG_SYSTEM},
            {"role": "user", "content": "\n".join(body)}]


def read_tag(reply: Mapping[str, Any] | None, stretch: Sequence[Mapping[str, Any]]
             ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The tag reply as `(new arguments, concessions)`, each `{turn, quote}`
    with the TURN ID ATTACHED HERE from the mark the call was shown. A quote
    stands only when it is in that line's words: a new argument in a line of
    his, a concession in a line of its own that is not a courtesy. Every
    other tag writes nothing. Pure."""
    if not isinstance(reply, Mapping):
        return [], []
    by_token = {x["token"]: x for x in _tokened(stretch)}
    new: list[dict[str, Any]] = []
    conceded: list[dict[str, Any]] = []
    for item in reply.get("tags") or ():
        if not isinstance(item, Mapping):
            continue
        kind = str(item.get("kind") or "")
        line = by_token.get(str(item.get("turn") or "").strip().strip("[]").lower())
        quote = _line(item.get("quote"))
        if line is None or not quote or not _quoted_in(quote, str(line.get("text") or "")):
            continue
        got = {"turn": f"t{line['id']}", "quote": quote}
        if kind == NEW_ARGUMENT and line.get("his"):
            if all(g["turn"] != got["turn"] or g["quote"] != quote for g in new):
                new.append(got)
        elif kind == CONCESSION and not line.get("his") and not is_courtesy(quote):
            if all(g["turn"] != got["turn"] for g in conceded):
                conceded.append(got)
    return new, conceded


@interests.one_writer
def note_tagged(store: StoreLike, pid: str, *, now: float, talk: str, call: str,
                new: Sequence[Mapping[str, Any]], conceded: Sequence[Mapping[str, Any]],
                stated: bool = False, rode: bool = False) -> bool:
    """BRIEF O2: a talk's new arguments recorded in `offered` as UNWEIGHED and
    its concessions in `conceded`, then ONE `page.position` row (`what:
    "tagged"`). Nothing to record writes nothing: the row stays
    byte-identical. False when the page's position is not the one tagged."""
    if not new and not conceded:
        return False
    page = pages.load_page(store, pid)
    held = (page or {}).get(FIELD) if isinstance(page, Mapping) else None
    if page is None or page.get("forgotten") or not isinstance(held, Mapping) \
            or str(held.get("call") or "") != call:
        return False
    had = {(str(g.get("turn")), str(g.get("quote") or ""))
           for g in (held.get("offered") or ()) if isinstance(g, Mapping)}
    added = [{"turn": g["turn"], "verdict": UNWEIGHED, "quote": g["quote"], "talk": talk}
             for g in new if (g["turn"], g["quote"]) not in had]
    granted = {str(g.get("turn")) for g in (held.get(CONCEDED_FIELD) or ())
               if isinstance(g, Mapping)}
    #: BRIEF 867 (c): whether its view was stated aloud in that talk, and
    #: whether it rode into a reply of the talk (`views_rode`): the re-weigh's
    #: outcome is told only on either.
    owned = [{"turn": g["turn"], "quote": g["quote"], "talk": talk, "verdict": UNWEIGHED,
              "stated": bool(stated), "rode": bool(rode)}
             for g in conceded if g["turn"] not in granted]
    if not added and not owned:
        return False
    out = dict(held)
    if added:
        out["offered"] = [*(held.get("offered") or ()), *added]
    if owned:
        out[CONCEDED_FIELD] = [*(held.get(CONCEDED_FIELD) or ()), *owned]
    page[FIELD] = out
    if not pages.save_page(store, page, now=now):
        return False
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": EVENT, "page": pid, "what": "tagged", "talk": talk, "call": call,
        "offered": added, CONCEDED_FIELD: owned, "state": held.get("state"),
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return True


def _tagged_upto(store: StoreLike, talk: str) -> int:
    from .common import read_state

    held = read_state(store, TAGGED_STATE)
    try:
        return int((held or {}).get(talk) or 0)
    except (TypeError, ValueError):
        return 0


def _note_upto(store: StoreLike, talk: str, last: int) -> None:
    from .common import read_state, write_state

    held = dict(read_state(store, TAGGED_STATE) or {})
    held[talk] = int(last)
    keep = sorted(held.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0)
    write_state(store, TAGGED_STATE, dict(keep[-TAGGED_KEEP:]), writer=WRITER)


def talk_positions(store: StoreLike) -> list[dict[str, Any]]:
    """The pages a talk can be tagged against: live, holding a TESTED
    position. Reads only."""
    out = []
    for page in pages.all_pages(store):
        held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
        if page.get("merged_into") or page.get("forgotten") or held is None \
                or held.get("state") not in TESTED or not held.get("call"):
            continue
        out.append(page)
    return out


def read_rode(store: StoreLike) -> dict[str, float]:
    """BRIEF 867: `{page id: epoch}` of the pages that rode in a talk with
    him (`RODE_STATE`). Never raises."""
    from .common import read_state

    try:
        row = read_state(store, RODE_STATE)
    except Exception:  # noqa: BLE001 - unread is none
        log.warning("position: the rode row could not be read", exc_info=True)
        return {}
    out: dict[str, float] = {}
    for pid, at in (row or {}).items() if isinstance(row, Mapping) else ():
        try:
            out[str(pid)] = float(at)
        except (TypeError, ValueError):
            continue
    return out


def note_rode(store: StoreLike, pids: Iterable[str], *, now: float) -> bool:
    """BRIEF 867: the pages that rode in the talk that just ended, stamped
    `now` (one row, a page id to its newest talk). Nothing rode writes
    nothing."""
    from .common import write_state

    got = [str(p) for p in pids if str(p)]
    if not got:
        return False
    held = read_rode(store)
    for pid in got:
        held[pid] = max(float(now), held.get(pid, 0.0))
    write_state(store, RODE_STATE, {k: round(v, 3) for k, v in held.items()}, writer=WRITER)
    forget_want()
    return True


async def tag_talk(store: StoreLike, talk: Sequence[Mapping[str, Any]], *, ask: Ask,
                   now: float, rode: Mapping[str, bool] | None = None) -> dict[str, Any]:
    """BRIEF O2: THE TAGGING, ONCE A TALK, in the pass after it ends. `talk`
    is the ended conversation's lines `{id, his, text}` oldest first, bounded
    by the caller (`deliver.conversation_rows`, the scene's end). Its key is
    its first turn's id; a talk already tagged up to its last line makes no
    call. Each TESTED position the talk touches (`stretches`) gets ONE tag
    call over its own stretch; a new argument of his is recorded against it
    and arms the re-weigh (`want`); a contrary view with no argument, an
    argument already weighed and a courtesy write nothing. Never raises but
    a cancel. BRIEF 867: `rode` is `{page id: its view rode}` for every page
    whose card or view rode into a reply of this talk (the brain reads it
    off the talk's `late_context` rows); it is stamped first (`note_rode`),
    and a concession carries whether its view rode or was stated."""
    import asyncio

    rode = dict(rode or {})
    if rode:
        try:
            await asyncio.to_thread(note_rode, store, list(rode), now=now)
        except Exception:  # noqa: BLE001 - an unstamped ride never costs the tagging
            log.warning("position: the talk's rides could not be stamped", exc_info=True)
    lines = [dict(x) for x in talk if str(x.get("text") or "").strip()]
    if not lines or not any(x.get("his") for x in lines):
        return {"outcome": "none", "why": "no turn of his"}
    key = str(lines[0]["id"])
    last = max(int(x["id"]) for x in lines)
    try:
        upto = await asyncio.to_thread(_tagged_upto, store, key)
        if upto >= last:
            return {"outcome": "tagged before", "talk": key}
        held_pages = await asyncio.to_thread(talk_positions, store)
        parts = stretches(lines, held_pages)
        #: Only a stretch with a line of his past what was tagged is read.
        parts = {pid: s for pid, s in parts.items()
                 if any(x.get("his") and int(x["id"]) > upto for x in s)}
        by_id = {str(p["id"]): p for p in held_pages}
        done: dict[str, dict[str, int]] = {}
        for pid in sorted(parts, key=lambda p: min(int(x["id"]) for x in parts[p]))[
                :TALK_POSITIONS_MAX]:
            page = by_id[pid]
            position = page[FIELD]
            reply, _failure = await _asked(ask, tag_messages(page, position, parts[pid]),
                                           TAG_SCHEMA, name="position_tag",
                                           consumer=CONSUMER_TAG, max_tokens=TAG_MAX_TOKENS)
            if reply is None:
                #: No answer: the talk is not marked, so the next ended pass
                #: on it may tag it.
                return {"outcome": "unreachable", "talk": key, "pages": done}
            new, conceded = read_tag(reply, parts[pid])
            new = [g for g in new if int(g["turn"][1:]) > upto]
            await asyncio.to_thread(note_tagged, store, pid, now=now, talk=key,
                                    call=str(position.get("call") or ""), new=new,
                                    conceded=conceded, stated=read_stated(reply),
                                    rode=bool(rode.get(pid)))
            done[pid] = {"new": len(new), "conceded": len(conceded)}
        await asyncio.to_thread(_note_upto, store, key, last)
        if any(v["new"] or v["conceded"] for v in done.values()):
            forget_want()
        return {"outcome": "tagged", "talk": key, "pages": done}
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001 - a missed tagging is a talk untagged
        log.warning("position: the talk %s could not be tagged", key, exc_info=True)
        return {"outcome": "failed", "talk": key}


# ------------------------------------------------- 867: the telling


def _strongest(position: Mapping[str, Any]) -> str:
    """Its strongest reason: the first the form call wrote. Pure."""
    for r in position.get("reasons") or ():
        if isinstance(r, Mapping) and str(r.get("text") or "").strip():
            return " ".join(str(r["text"]).split())
    return ""


def _view_words(position: Mapping[str, Any]) -> str:
    return read_brief(position.get(BRIEF_FIELD)) or _line(position.get("claim"))


def telling_of(page: Mapping[str, Any]) -> dict[str, Any] | None:
    """BRIEF 867 (a, c): what a page's position has to tell him, once per
    state, or None. Never for an untested position. A concession re-weighed
    is told (its outcome, quoting the point granted) only when its view was
    stated aloud in that talk or rode in it; otherwise a held position or a
    revision whose state is not yet told is told: held, in the first person
    from its brief and strongest reason; a revision, what changed and why.
    `keys` are what the delivery marks told. Pure."""
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    if held is None or held.get("state") not in TESTED or not held.get("call"):
        return None
    name = str(page.get("name") or page.get("id"))
    told = {str(k) for k in (held.get(TOLD_FIELD) or ())}
    state_key = f"{held.get('call')}:{held.get('state')}"
    view, reason = _view_words(held), _strongest(held)
    history = [h for h in (held.get("history") or ()) if isinstance(h, Mapping)]
    for g in reversed(list(held.get(CONCEDED_FIELD) or ())):
        key = f"{CONCEDED_KEY}:{g.get('turn')}" if isinstance(g, Mapping) else ""
        if not key or key in told or g.get("verdict") != "weighed" \
                or not (g.get("stated") or g.get("rode")):
            continue
        quote = _line(g.get("quote"))
        if g.get("outcome") == REVISED and str(g.get("by") or "") != str(held.get("call")):
            note = (f"In a talk about {name} I granted him a point (\"{quote}\"). Having "
                    f"gone through it, I do think so now: {view}")
            return {"page": str(page["id"]), "keys": [key, state_key], "kind": "conceded",
                    "note": truncate(note, LINE_CHARS * 2), "reason": reason}
        note = (f"In a talk about {name} I granted him a point (\"{quote}\"). Having gone "
                f"through it, I spoke too soon: {reason or view} still stands.")
        return {"page": str(page["id"]), "keys": [key], "kind": "conceded",
                "note": truncate(note, LINE_CHARS * 2), "reason": reason}
    if state_key in told or not view:
        return None
    if held.get("state") == REVISED and history:
        last = history[-1]
        why = "; ".join(_line(w) for w in (last.get("why") or ()) if _line(w))
        note = (f"I've changed my mind about {name}. I used to think: "
                f"{_line(last.get('claim'))} Now I think: {view}"
                + (f" What changed it: {why}" if why else ""))
        kind = REVISED
    else:
        note = (f"I've come to a view on {name}, worked out from what I read: {view}"
                + (f" My strongest reason: {reason}" if reason else ""))
        kind = HELD
    return {"page": str(page["id"]), "keys": [state_key], "kind": kind,
            "note": truncate(note, LINE_CHARS * 2), "reason": reason}


def _tell_load(store: StoreLike) -> dict[str, Any]:
    from .common import read_state

    row = read_state(store, TELL_STATE)
    entries = row.get("entries") if isinstance(row, Mapping) else None
    folded = row.get(FOLDED_MEMBER) if isinstance(row, Mapping) else None
    return {"entries": dict(entries) if isinstance(entries, Mapping) else {},
            FOLDED_MEMBER: dict(folded) if isinstance(folded, Mapping) else {}}


#: BRIEF 967 (b): `{folded page id: keeper page id}` on `TELL_STATE`, for every
#: page merged into another that holds a position: an item keyed by the
#: folded page (`position.gta6` after gta6 -> gta-vi) resolves, is told and is
#: grounded through its keeper, off the one row the note is held on
#: (`reach.NOTE_ROWS`), so the act reads no page.
FOLDED_MEMBER = "folded"


def keeper_of(state: Mapping[str, Any], pid: str) -> str:
    """BRIEF 967 (b): the page a telling of `pid` is read from: `pid` itself,
    or the keeper it was folded into (`FOLDED_MEMBER`). Pure."""
    folded = state.get(FOLDED_MEMBER) if isinstance(state.get(FOLDED_MEMBER), Mapping) else {}
    return str(folded.get(pid) or pid)


def _folded(all_pages: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """`{folded page id: keeper}` for every merged page that holds a position,
    each `merged_into` followed to its end. Pure."""
    by_id = {str(p.get("id") or ""): p for p in all_pages}
    out: dict[str, str] = {}
    for pid, page in by_id.items():
        if not page.get("merged_into") or not isinstance(page.get(FIELD), Mapping):
            continue
        seen, at = {pid}, str(page.get("merged_into"))
        while at in by_id and by_id[at].get("merged_into") and at not in seen:
            seen.add(at)
            at = str(by_id[at].get("merged_into"))
        if at and at != pid:
            out[pid] = at
    return out


def harvest(store: StoreLike, *, now: float) -> dict[str, Any]:
    """BRIEF 867 (a): every live page's telling (`telling_of`) as an entry of
    `TELL_STATE`, `{page id: entry}`, kept with its first stamp while its
    keys stand; a page with nothing to tell has no entry. Written only on a
    change. BRIEF 967 (b): and the folded pages' keepers (`FOLDED_MEMBER`)."""
    from .common import write_state

    state = _tell_load(store)
    was = state["entries"]
    out: dict[str, Any] = {}
    every = pages.all_pages(store)
    folded = _folded(every)
    for page in every:
        if page.get("merged_into") or page.get("forgotten"):
            continue
        got = telling_of(page)
        if got is None:
            continue
        pid = got["page"]
        old = was.get(pid) if isinstance(was.get(pid), Mapping) else {}
        got["name"] = str(page.get("name") or pid)
        got["at"] = float(old.get("at") or now) if old.get("keys") == got["keys"] \
            else round(float(now), 3)
        out[pid] = got
    if out != was or folded != state[FOLDED_MEMBER]:
        write_state(store, TELL_STATE, {"entries": out, FOLDED_MEMBER: folded}, writer=WRITER)
    return {"entries": out, FOLDED_MEMBER: folded}


#: BRIEF 923 (d): a telling's fade: it halves every two days from when the
#: view was formed or last changed, with no floor, so a view two weeks old
#: is worth 2^-7 of a new one and the old ones do not crowd in.
VIEW_HL_S = 2 * 86400.0


def tell_value(ctx: Any, *, name: str, note: str, age_s: float
               ) -> tuple[float, dict[str, float]]:
    """BRIEF 923 (d): THE TELLING'S PRICE, at the default BASE (the candidate
    rescales it by `price.base.position`). A view it worked out is a finding
    grown from its own interest: its interest term is 1 (design 3.4's
    `interest(1.0)`), and it fades with the view's age (`VIEW_HL_S`), times
    `new` (what he already heard) and `link` (his last turns on it). Pure."""
    from . import agenda, reach

    terms = {"base": agenda.VALUE_BY_ORIGIN[TELL_ORIGIN],
             "interest": reach.interest(1.0),
             "fade": 0.5 ** (max(0.0, float(age_s)) / VIEW_HL_S),
             "new": reach.new_of(ctx, note),
             "grounded": reach.GROUNDED["found"],
             "link": reach.link_of(ctx, name)}
    value = 1.0
    for t in terms.values():
        value *= t
    return round(value, 4), {k: round(t, 4) for k, t in terms.items()}


def agenda_items(store: StoreLike, *, now: float, tz: str = "") -> list[Any]:
    """BRIEF 867 (a): THE AGENDA WRITER. One item per untold telling, origin
    `TELL_ORIGIN`, kept until told, with no quota. BRIEF 923 (d): priced as
    something it wants to share (`tell_value`), fading with the view's age;
    before, its `x` was his mentions or a recent ride and it ran at 1.26 to
    7.39 against floors of 6 to 11, so no view was ever offered."""
    from . import agenda, reach

    del tz
    entries = harvest(store, now=now)["entries"]
    if not entries:
        return []
    ctx = reach.context(store, now=now)
    out = []
    for pid, e in sorted(entries.items()):
        name = str(e.get("name") or pid)
        v, terms = tell_value(ctx, name=name, note=str(e.get("note") or ""),
                              age_s=now - float(e.get("at") or now))
        key = f"{TELL_PREFIX}{pid}"
        out.append(agenda.Item(
            subject=f"{pid} view", origin=TELL_ORIGIN, best_moment=agenda.MOMENT_ANY,
            value_asked=max(v, 0.01),
            why=truncate(f"a view of its own to tell ({e.get('kind')}); "
                         f"{reach.terms_words(terms)}", 240),
            store_key=key, until_told=key))
    return out


def note(store: StoreLike, key: str) -> str:
    """The telling's words (`residents.note_for_key`), off `TELL_STATE`."""
    entry = tell_entry(store, key)
    return str(entry.get("note") or "") if isinstance(entry, Mapping) else ""


def tell_entry(store: StoreLike, key: str) -> Mapping[str, Any] | None:
    """BRIEF 967 (b): the `TELL_STATE` entry a `position.<page>` key reads, the
    page followed to its keeper when it was folded (`keeper_of`); None for a
    miss. One row read."""
    if not str(key or "").startswith(TELL_PREFIX):
        return None
    state = _tell_load(store)
    entry = state["entries"].get(keeper_of(state, str(key).removeprefix(TELL_PREFIX)))
    return entry if isinstance(entry, Mapping) else None


def grounds(store: StoreLike, key: str) -> list[Any]:
    """Its grounds (`telling.grounds`): its own reasoning, worded as its."""
    from .telling import THOUGHT, Ground

    entry = tell_entry(store, key)
    if not isinstance(entry, Mapping):
        return []
    pid = str(entry.get("page") or str(key).removeprefix(TELL_PREFIX))
    out = [Ground(standing=THOUGHT, text=str(entry.get("note") or ""), at=entry.get("at"),
                  ref=f"{TELL_PREFIX}{pid}")]
    if entry.get("reason"):
        out.append(Ground(standing=THOUGHT, text=str(entry["reason"]), at=entry.get("at")))
    return out


@interests.one_writer
def mark_told(store: StoreLike, pid: str, keys: Sequence[str], *, now: float) -> bool:
    """BRIEF 867 (a): the keys of a delivered telling on the page's position
    (`TOLD_FIELD`), then ONE `page.position` row (`what: "told"`). The page
    is not made dirty."""
    page = pages.load_page(store, pid)
    held = (page or {}).get(FIELD) if isinstance(page, Mapping) else None
    if page is None or not isinstance(held, Mapping):
        return False
    had = [str(k) for k in (held.get(TOLD_FIELD) or ())]
    add = [str(k) for k in keys if str(k) not in had]
    if not add:
        return False
    page[FIELD] = {**dict(held), TOLD_FIELD: [*had, *add]}
    if not pages.save_page(store, page, now=now):
        return False
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": EVENT, "page": pid, "what": "told", "keys": add, "call": held.get("call"),
        "state": held.get("state"), "at": round(float(now), 3), "ts": iso(now)},
        writer=WRITER)
    return True


def told(store: StoreLike, key: str, *, now: float) -> bool:
    """BRIEF 867 (a): THE DELIVERY. Called at the act only when the line was
    spoken (`brain.social.perform`, `reach.told`): the telling's keys are
    marked told on the position, so that state is never offered again. A
    telling queued and not delivered is never here."""
    from .common import write_state

    if not str(key or "").startswith(TELL_PREFIX):
        return False
    state = _tell_load(store)
    #: BRIEF 967 (b): a folded page's telling is its keeper's, marked there.
    pid = keeper_of(state, str(key).removeprefix(TELL_PREFIX))
    entry = state["entries"].get(pid)
    if not isinstance(entry, Mapping):
        return False
    hit = mark_told(store, pid, list(entry.get("keys") or ()), now=now)
    state["entries"].pop(pid, None)
    write_state(store, TELL_STATE, state, writer=WRITER)
    return hit


# ------------------------------------------------------------- reading out


def recall_lines(page: Mapping[str, Any]) -> list[str]:
    """`recall_memory(about=)`'s position, APART FROM THE CARD, worded as its
    own view (741). An untested position returns nothing: it is never
    spoken. Pure."""
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    if held is None or held.get("state") not in TESTED or not held.get("claim"):
        return []
    lines = [f"My own view, worked out from what I read: {held.get('claim')}"]
    lines += [f"Because: {r.get('text')}" for r in (held.get("reasons") or ())
              if isinstance(r, Mapping)]
    against = held.get("against") if isinstance(held.get("against"), Mapping) else {}
    if against.get("text"):
        lines.append(f"The case against it I weighed: {against.get('text')}")
    if held.get("would_change"):
        lines.append(f"What would change my mind: {held.get('would_change')}")
    return lines


class ViewLine(str):
    """BRIEF 877: a riding view line that carries its page's id, `page`, set
    where it is rendered (`ride_line`), so a prompt's riding views are named
    by page id and never matched back from their words. It is the line in
    every other way."""

    page: str = ""

    def __new__(cls, line: str, page: str = "") -> ViewLine:
        out = super().__new__(cls, line)
        out.page = str(page or "")
        return out

    def __reduce__(self) -> tuple[Any, ...]:
        return (ViewLine, (str(self), self.page))


def ride_line(page: Mapping[str, Any] | None) -> str:
    """BRIEF 866 (2): the line a page's view rides as beside its card, "What
    I think: <brief>", or "" when the page holds no TESTED position, or its
    brief is missing or over the bound. An untested position rides nowhere.
    BRIEF 877: the line is a `ViewLine` naming its page by id. Pure."""
    held = (page or {}).get(FIELD) if isinstance(page, Mapping) else None
    if not isinstance(held, Mapping) or held.get("state") not in TESTED:
        return ""
    brief = read_brief(held.get(BRIEF_FIELD))
    if not brief:
        return ""
    return ViewLine(f"{RIDE_PREFIX}{brief}", str((page or {}).get("id") or ""))


def view(page: Mapping[str, Any], lines: Mapping[str, str] | None = None) -> dict[str, Any]:
    """The console's page view of the position: the field as stored, each
    reason with its rows' own lines, and the last formation that wrote
    nothing. Pure."""
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    lines = lines or {}
    out: dict[str, Any] = {"position": None, "tried": page.get(TRIED_FIELD)}
    if held is not None:
        out["position"] = {**dict(held), "reasons": [
            {**dict(r), "rows": [{"ref": ref, "line": lines.get(ref, "")}
                                 for ref in (r.get("refs") or ())]}
            for r in (held.get("reasons") or ()) if isinstance(r, Mapping)]}
    return out


__all__ = [
    "A_FACT", "A_VIEW", "BRIEF_CHARS", "BRIEF_FIELD", "RIDE_INSTRUCTION", "RIDE_PREFIX",
    "BRIEF_SCHEMA", "BRIEF_SYSTEM", "brief_messages", "on_view_changed", "read_brief",
    "ride_line",
    "write_brief", "CONSUMER_FORM", "CONSUMER_TEST", "EVENT", "FIELD", "FORM_SCHEMA",
    "FORM_SYSTEM", "HELD", "HOSTS_MIN", "MOVED", "NOT_AN_ARGUMENT", "OUTWEIGHED", "REVISED",
    "TESTED", "TEST_SCHEMA", "TEST_SYSTEM", "TOO_THIN", "TRIED_FIELD", "UNTESTED",
    "WANT_KIND", "arguments", "distinct_hosts", "eligible", "forget_want", "form_messages",
    "is_his", "is_taste", "is_vague", "legacy_hosts", "opposing_query", "read_form",
    "read_test", "rearm", "recall_lines", "record", "refusal", "run", "running",
    "source_hosts", "source_rows", "sources", "test_messages", "tried_hosts", "view",
    "wait_refresh", "care_lines", "formed_mood", "own_rows", "state_lines_of",
    "want", "want_cached", "CONCEDED_FIELD", "CONCESSION", "CONSUMER_TAG", "CONTRARY",
    "NEW_ARGUMENT", "TAG_KINDS", "TAG_SCHEMA", "TAG_SYSTEM", "UNWEIGHED", "WEIGHED_ALREADY",
    "is_courtesy", "note_tagged", "read_tag", "revise", "stretches", "tag_messages",
    "tag_talk", "talk_positions", "unweighed", "ViewLine",
    "BOTH_INSTRUCTION", "INSTRUCTIONS", "NO_VIEW_INSTRUCTION", "RODE_STATE", "TELL_ORIGIN",
    "TELL_PREFIX", "TELL_STATE", "TOLD_FIELD", "agenda_items", "grounds", "harvest",
    "instruction_for", "mark_told", "new_hosts", "note", "note_rode", "read_rode",
    "read_stated", "telling_of", "told",
]
