"""BRIEF 613: a number a prompt states is the number the engine keeps.

610 found the research frame promising 10 tool calls where the engine's loop
stopped at 8 (fixed in 611), and 611 found the voice-adjacent frame stating 4
calls that nothing enforces. A model told a budget that is not the real one
stops short of what it has or plans past what it will get. 613 swept the
prompt sources once: every figure a frame, system text, tool description or
persona file states about what the model may do (tool calls, words, lines,
characters, items, minutes) is either READ from the constant the code really
applies, or, where nothing applies it, reworded as advice with no number.

Two checks, and between them an edit to either side goes red:

* THE REGISTRY (`FIGURES`): each stated figure, the source that states it, a
  pattern that pulls the figure out, and the constant the code applies to the
  model's output or actions (the clip, the refusal, the loop bound). The test
  takes the figure from the prompt and asserts it equals that constant, so
  moving the constant without the prompt, or writing a different number into
  the prompt, fails.

* THE SCAN (`test_no_prompt_states_an_unregistered_limit`): every string a
  prompt module holds (docstrings and log calls aside) and every persona file
  sent to a model is searched for a BOUND-PHRASED figure ("at most N",
  "under N", "up to N", "N to M words", "at least N", "once per", "between N
  and M"). Each one must be a registered figure or an `ALLOWED` phrase with
  its reason. A literal written back into a frame is unregistered and red.
  A count given as the shape of the answer ("one line", "a sentence or two",
  "exactly one word") is not bound-phrased and is not a limit; a value range
  of a field (a probability, a salience) is out of the sweep unless the scan
  meets it, and then it is registered. The scan's reach is the prompt modules
  in `SCAN_DIRS` and the files in `PROMPT_FILES`; a prompt written elsewhere
  is outside it, which is the one hole this test does not close.

Each test here was seen RED on the pre-613 tree (origin/main 2bd77f8c).
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
import os
import pathlib
import re
from collections.abc import Callable

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]

#: The prompt modules: everything under these is searched.
SCAN_DIRS = ("brain/src/brain/mind_loop", "brain/src/brain/social", "brain/src/brain/tools",
             "brain/src/brain/turn", "brain/src/brain/context", "brain/src/brain/integrations",
             "brain/src/brain/decision", "mind/src/mind",
             #: BRIEF 617: perception's prompt sources (`gist.GIST_SYSTEM`,
             #: `sev.PROMPT`), and the rest of the package with them, so a
             #: prompt written in a new perception module is inside the scan.
             "perception/src/perception")
#: The persona and system files a model is sent (`bootstrap.ORDER`, the
#: subconscious's and the appraiser's), minus the subconscious's builder note,
#: which its loader strips before sending.
PROMPT_FILES = ("prompts/SOUL.md", "prompts/IDENTITY.md", "prompts/USER.md",
                "prompts/AGENTS.md", "prompts/TOOLS.md", "prompts/subconscious.md",
                "prompts/appraiser.md")

_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
          "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()
_NUM = r"(?:\d+(?:\.\d+)?|\{[^{}!]+\}|" + "|".join(_WORDS) + r")"
_UNIT = (r"(?:tool calls?|calls?|turns?|words?|lines?|sentences?|seconds?|s\b|items?|tokens?|"
         r"characters?|chars|searches|minutes?|hours?|steps?|stories|ideas?|goals?|terms?|"
         r"questions?|paragraphs?|lookups?|looks?|reads?|fetch(?:es)?|times?|clauses?|"
         r"phrases?|names?|entries|rows?|things|beats?|ids?|plans?|percent)")
_BOUND = (r"(?:(?:at most|no more than|up to|under|fewer than|at least|more than|maximum of)"
          r"\s+|<=\s*)")
LIMIT = re.compile("|".join([
    _BOUND + _NUM + r"(?:\s+[\w-]+){0,2}?\s+" + _UNIT + r"\b",
    _BOUND + _NUM + r"(?=\s*[,.;:)])",
    _BOUND + r"(?:once|twice)\b",
    r"\bonce (?:per|a) \w+",
    r"\b" + _NUM + r"\s+" + _UNIT + r"\s+(?:at most|or fewer|or less)\b",
    r"\b" + _NUM + r"\s*(?:-|to)\s*" + _NUM + r"\s+(?:short\s+|plain\s+)?" + _UNIT + r"\b",
    r"\b" + _NUM + r"\s+or more\s+" + _UNIT + r"\b",
    r"\bbetween\s+" + _NUM + r"\s+and\s+" + _NUM,
]), re.I)

_LOGS = {"debug", "info", "warning", "error", "exception", "critical", "log", "warn"}


def _strings(path: pathlib.Path) -> list[tuple[int, str]]:
    """Every string literal in a module as the model would get it, an
    f-string's interpolations kept as `{expr}`: docstrings and the arguments of
    log calls left out, because neither is sent to a model."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list):
            for st in body:
                if isinstance(st, ast.Expr) and isinstance(st.value, (ast.Constant, ast.JoinedStr)):
                    skip.add(id(st.value))
        if isinstance(node, ast.Call) and getattr(node.func, "attr", None) in _LOGS:
            skip.update(id(a) for a in ast.walk(node))
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.JoinedStr):
            skip.update(id(v) for v in node.values)
            out.append((node.lineno, "".join(
                v.value if isinstance(v, ast.Constant) else "{" + ast.unparse(v.value)
                + ("" if v.conversion == -1 else "!" + chr(v.conversion)) + "}"
                for v in node.values)))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append((node.lineno, node.value))
    return out


def _file_text(rel: str) -> str:
    text = (REPO / rel).read_text(encoding="utf-8")
    return re.sub(r"\A\s*<!--.*?-->\s*", "", text, flags=re.S)


def _texts(rel: str) -> list[str]:
    """What a source says to a model: a module's strings, or a prompt file."""
    if rel.endswith(".py"):
        return [s for _ln, s in _strings(REPO / rel)]
    return [_file_text(rel)]


def _module(rel: str):
    parts = pathlib.PurePosixPath(rel).with_suffix("").parts
    return importlib.import_module(".".join(parts[parts.index("src") + 1:]))


def _number(value) -> float:
    """A stated figure as a number: digits, or the word the prompt spells."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    word = str(value).strip().lower()
    return float(_WORDS.index(word)) if word in _WORDS else float(word)


@dataclasses.dataclass(frozen=True)
class Figure:
    """One stated figure. `pattern` finds it in `source` with a group `n` (a
    literal) or `expr` (an f-string interpolation, evaluated in the source
    module's namespace with `env`); `applied` is the constant the code keeps;
    `where` says where it is kept. `render`, when given, is the text the model
    is sent and `pattern` is matched there; `covers` is then the source
    spelling the scan accepts."""

    name: str
    source: str
    pattern: str
    applied: Callable[[], float]
    where: str
    render: Callable[[], str] | None = None
    covers: str | None = None
    env: Callable[[], dict] | None = None


def _m(name: str):
    return importlib.import_module(name)


FIGURES: tuple[Figure, ...] = (
    #: BRIEF 730 (3): the night's follow-ups, at most so many.
    Figure("the night's follow-ups", "mind/src/mind/followups.py",
           r"At most \{(?P<expr>[^}]+)\}, the one that matters most first",
           lambda: _m("mind.followups").ITEMS_MAX,
           "followups.accept keeps the first ITEMS_MAX the call returns"),
    #: BRIEF 952 (a): a digest item's cites, at most so many.
    Figure("a digest item's cites", "mind/src/mind/cited.py",
           r"at most \{(?P<expr>[^}]+)\}\. An item",
           lambda: _m("mind.cited").CITES_MAX,
           "cited.DIGEST_SCHEMA bounds cites at CITES_MAX (maxItems)"),
    #: BRIEF 866 (1): a held view's short form, at most so many characters.
    Figure("a view's brief", "mind/src/mind/position.py",
           r"at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.position").BRIEF_CHARS,
           "position.read_form refuses a brief over BRIEF_CHARS (never cut)"),
    #: BRIEF 702b (2): the Tier A look's list of names a detector can be given.
    Figure("the look's object names", "brain/src/brain/mind_loop/look.py",
           r"at most \{(?P<expr>[^}]+)\} things in view",
           lambda: _m("perception.vocabulary").MAX_LOOK_OBJECTS,
           "look.split_objects clips to MAX_LOOK_OBJECTS; perception's "
           "vocabulary.TierBook.propose clips the row again at its own"),
    # ---- tool calls -----------------------------------------------------
    Figure("the research frame's tool calls", "brain/src/brain/mind_loop/inner_life.py",
           r"At most (?P<n>\d+) tool calls",
           lambda: _m("brain.turn.engine").MAX_PASS_TOOL_ITERATIONS,
           "RunEngine._tool_loop stops a pass at max_pass_tool_iterations (BRIEF 621)",
           render=lambda: _m("brain.mind_loop.inner_life").frame(
               _m("brain.mind_loop.inner_life").MAX_TOOL_CALLS_RESEARCH, research=True),
           covers=r"At most \{max_tool_calls\} tool calls"),
    # ---- the inner life's own lines ------------------------------------
    Figure("the thought line's characters", "brain/src/brain/mind_loop/inner_life.py",
           r"under \{(?P<expr>[^}]+)\} characters",
           lambda: _m("brain.mind_loop.deliver").THOUGHT_MAX_CHARS,
           "deliver.thought_line clips to THOUGHT_MAX_CHARS"),
    #: BRIEF 697c (2): a WONDER's line to him, 697 B's word limit.
    Figure("a wonder's line to him, words", "brain/src/brain/mind_loop/inner_life.py",
           r"at most \{(?P<expr>[^}]+)\} words, about him",
           lambda: _m("mind.residents").TO_HIM_WORDS,
           "inner_life.apply_effects: residents.to_him_line refuses over TO_HIM_WORDS"),
    Figure("a reaction's wait, minutes", "brain/src/brain/mind_loop/inner_life.py",
           r"It waits about \{(?P<expr>[^}]+)\} minutes",
           lambda: _m("mind.agenda").REACTION_SHELF_S / 60.0,
           "say.reaction_item: shelf_life_s and must_by from agenda.REACTION_SHELF_S"),
    # ---- the page cards -------------------------------------------------
    *(Figure(f"page card {label}", "mind/src/mind/page_cards.py",
             rx, (lambda c=const: getattr(_m("mind.page_cards"), c)), where)
      for label, rx, const, where in (
          ("known lines", r"known: at most \{(?P<expr>[^}]+)\} short lines", "KNOWN_MAX",
           "page_cards._read keeps known lines while fewer than KNOWN_MAX"),
          #: BRIEF 697 A (3): each gap is now asked as one question to him.
          ("missing lines", r"missing: at most \{(?P<expr>[^}]+)\} things not known yet",
           "MISSING_MAX",
           "page_cards._read clips missing to MISSING_MAX"),
          ("not_about rulings", r"not_about: [^{]*at most \{(?P<expr>[^}]+)\}", "NOT_ABOUT_MAX",
           "page_cards: the first NOT_ABOUT_MAX rulings are read"),
          ("gist words", r"gist: one line of at most \{(?P<expr>[^}]+)\} words", "GIST_WORDS",
           "page_cards.kept_whole(gist, words=GIST_GUARD): the asked size, kept "
           "whole to twice it (972)"),
          ("summary words", r"summary: at most \{(?P<expr>[^}]+)\} words", "SUMMARY_WORDS",
           "page_cards.kept_whole(summary, words=SUMMARY_GUARD): the asked size, "
           "kept whole to twice it (972)"),
          ("digest lines", r"into at most \{(?P<expr>[^}]+)\} short lines", "DIGEST_LINES_MAX",
           "page_cards: digest lines kept while fewer than DIGEST_LINES_MAX"))),
    #: BRIEF 974: the day's digest sizes, as asked; kept whole to twice each.
    *(Figure(f"digest {const}", "mind/src/mind/cited.py",
             rf"up to \{{(?P<expr>{const})\}}", (lambda c=const: getattr(_m("mind.cited"), c)),
             f"cited.check keeps a text whole to guard_of({const}), 2x the asked size (974)")
      for const in ("SUMMARY_CHARS", "TEXTURE_CHARS", "CLAIM_CHARS", "SUBJECT_CHARS",
                    "OVERHEARD_CHARS", "NAME_CHARS")),
    # ---- the nightly ---------------------------------------------------
    Figure("episodic lately words", "mind/src/mind/episodic.py",
           r"lately in at most \{(?P<expr>[^}]+)\} words",
           lambda: _m("mind.episodic").LATELY_LINE_WORDS,
           "episodic: lately_line split()[:LATELY_LINE_WORDS]"),
    Figure("episodic merges a run", "mind/src/mind/episodic.py",
           r"at most \{(?P<expr>[^}]+)\}, keeping",
           lambda: _m("mind.episodic").MERGE_MAX_PER_RUN,
           "episodic: merges[:MERGE_MAX_PER_RUN]"),
    Figure("a person's summary characters", "mind/src/mind/people.py",
           r"summary of at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.people").SUMMARY_CHARS,
           "people.apply_curation: truncate(summary, SUMMARY_CHARS)"),
    Figure("the day offset's why, characters", "mind/src/mind/becoming.py",
           r"why in at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.mood").WHY_CHARS,
           "mood: day_offset_why = truncate(why, WHY_CHARS)"),
    Figure("a weekly nudge's characters", "mind/src/mind/reflect.py",
           r"nudge` is at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.reflect").NUDGE_CHARS,
           "reflect: nudge = truncate(nudge, NUDGE_CHARS)"),
    Figure("a closing note's characters", "mind/src/mind/eras.py",
           r"closing_note` is at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.eras").CLOSING_NOTE_CHARS,
           "eras: closing_note = truncate(closing_note, CLOSING_NOTE_CHARS)"),
    Figure("a minted intention's action characters", "mind/src/mind/intentions.py",
           r"action of at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.intentions").MINT_ACTION_CHARS,
           "intentions.accept_mint: truncate(action, MINT_ACTION_CHARS)"),
    Figure("new goals a night", "mind/src/mind/goals.py",
           r"`new`: at most \{(?P<expr>[^}]+)\}",
           lambda: _m("mind.goals").new_max({}),
           "goals: allowed = new_max(sources) caps the new goals read",
           env=lambda: {"sources": {}}),
    #: BRIEF 697 A (5): a finding's short name, from its reading pass.
    Figure("a finding's name, words", "mind/src/mind/goals.py",
           r"FOUND <at most \{(?P<expr>[^}]+)\} words",
           lambda: _m("mind.goals").FINDING_NAME_WORDS,
           "goals.finding_name: a name past FINDING_NAME_WORDS words is refused"),
    Figure("goals about itself", "mind/src/mind/goals.py",
           r"At most \{(?P<expr>[^}]+)\} active goal",
           lambda: _m("mind.goals").META_CAP,
           "goals: a self goal past META_CAP replaces or is refused"),
    Figure("a goal's plan, fewest steps", "mind/src/mind/relief.py",
           r"plan of \{(?P<expr>[^}]+)\} to \{[^}]+\} short steps",
           lambda: _m("mind.relief").PLAN_MIN, "relief.plan_ok: PLAN_MIN <= len(plan)"),
    Figure("a goal's plan, most steps", "mind/src/mind/relief.py",
           r"plan of \{[^}]+\} to \{(?P<expr>[^}]+)\} short steps",
           lambda: _m("mind.relief").PLAN_MAX, "relief.plan_ok: len(plan) <= PLAN_MAX"),
    Figure("a research plan's reading steps", "mind/src/mind/relief.py",
           r"has at least \{(?P<expr>[^}]+)\} such step",
           lambda: _m("mind.relief").RESEARCH_READS_MIN,
           "relief: a research plan under RESEARCH_READS_MIN reads is refused"),
    Figure("a deliberation's shelf, fewest hours", "mind/src/mind/say.py",
           r"between \{(?P<expr>[^}]+)\} and \{[^}]+\}",
           lambda: _m("mind.say").SHELF_MIN_H, "say: shelf_s clamped to SHELF_MIN_H"),
    Figure("a deliberation's shelf, most hours", "mind/src/mind/say.py",
           r"between \{[^}]+\} and \{(?P<expr>[^}]+)\}",
           lambda: _m("mind.say").SHELF_MAX_H, "say: shelf_s clamped to SHELF_MAX_H"),
    #: 739: predict's three prompt figures went with its prompt (retired).
    Figure("a curiosity's adjustment", "mind/src/mind/curiosity.py",
           r"between \{-?(?P<expr>[^}]+)\} and \{[^}]+\}",
           lambda: _m("mind.curiosity").ADJUST_CLAMP, "curiosity: clamp to ADJUST_CLAMP"),
    Figure("a goal's delta", "mind/src/mind/goals.py",
           r"between \{-?(?P<expr>[^}]+)\} and \{[^}]+\}",
           lambda: _m("mind.goals").DELTA_CLAMP, "goals: clamp to DELTA_CLAMP"),
    # ---- the resident and reflective faculties -------------------------
    Figure("an intent's characters (schema)", "brain/src/brain/mind_loop/residents.py",
           r"would DO, in at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.route").INTENT_TEXT_CHARS,
           "residents: truncate(intent, route.INTENT_TEXT_CHARS)"),
    Figure("an intent's characters (system)", "brain/src/brain/mind_loop/residents.py",
           r"action in at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.route").INTENT_TEXT_CHARS,
           "residents: truncate(intent, route.INTENT_TEXT_CHARS)"),
    Figure("an intent's fulfilling things", "brain/src/brain/mind_loop/residents.py",
           r"up to \{(?P<expr>[^}]+)\} concrete things",
           lambda: _m("brain.mind_loop.residents").FULFILLING_MAX,
           "residents: fulfilling[:FULFILLING_MAX] and the schema's maxItems"),
    Figure("a concern's characters", "mind/src/mind/preoccupation.py",
           r"a sentence of at most \{(?P<expr>[^}]+)\} characters",
           lambda: _m("mind.preoccupation").CONCERN_CHARS,
           "preoccupation: truncate(concern, CONCERN_CHARS)"),
    Figure("a concern's beats", "mind/src/mind/preoccupation.py",
           r"when \{(?P<expr>[^}]+)\} or more beats",
           lambda: _m("mind.preoccupation").MIN_BEATS,
           "preoccupation: fewer than MIN_BEATS distinct cited beats is refused"),
    Figure("a concern's cited ids", "mind/src/mind/preoccupation.py",
           r"Cite at least \{(?P<expr>[^}]+)\} ids",
           lambda: _m("mind.preoccupation").MIN_BEATS,
           "preoccupation: fewer than MIN_BEATS distinct cited beats is refused"),
    Figure("a concern's watch terms", "mind/src/mind/preoccupation.py",
           r"up to \{(?P<expr>[^}]+)\} watch terms",
           lambda: _m("mind.preoccupation").WATCH_TERMS_MAX,
           "preoccupation: watch_terms[:WATCH_TERMS_MAX]"),
    Figure("a realization's watch terms", "mind/src/mind/loom.py",
           r"up to \{(?P<expr>[^}]+)\} watch terms",
           lambda: _m("mind.loom").WATCH_TERMS_MAX,
           "loom (and reverie, which loom parses): watch_terms[:WATCH_TERMS_MAX]"),
    #: BRIEF 697 B: the line to him that loom, reverie and preoccupation are
    #: asked for beside the thought (the subconscious's own fourteen).
    Figure("a line to him's words", "mind/src/mind/residents.py",
           r"at most \{(?P<expr>[^}]+)\} words",
           lambda: _m("mind.residents").TO_HIM_WORDS,
           "residents.to_him_line: over TO_HIM_WORDS words is refused"),
    Figure("a drifting thought's watch terms", "mind/src/mind/reverie.py",
           r"up to \{(?P<expr>[^}]+)\} watch terms",
           lambda: _m("mind.loom").WATCH_TERMS_MAX,
           "loom.apply parses reverie too: watch_terms[:WATCH_TERMS_MAX]"),
    # ---- tool descriptions and tool results ----------------------------
    Figure("the room model's freshness (camera)", "brain/src/brain/tools/camera.py",
           r"freshness window is \{(?P<expr>[^}]+)\} seconds",
           lambda: _m("brain.room_sight").ROOM_FRESH_S,
           "the room block is withheld past room_sight.ROOM_FRESH_S"),
    Figure("a greetable name's words (description)", "brain/src/brain/tools/enrolment.py",
           r"One to \{(?P<expr>[^}]+)\} words",
           lambda: _name_words(), "enrolment.NAME_RE refuses a name past NAME_WORDS_MAX words"),
    Figure("a greetable name's words (refusal)", "brain/src/brain/tools/enrolment.py",
           r"at most \{(?P<expr>[^}]+)\} words, each",
           lambda: _name_words(), "enrolment.NAME_RE refuses a name past NAME_WORDS_MAX words"),
    Figure("recall's own-days lines", "brain/src/brain/tools/memory.py",
           r"keeping at least \{(?P<expr>[^}]+)\} lines",
           lambda: _m("brain.tools.memory").STORY_RESERVE_LINES,
           "memory: keep = RECALL_MAX_LINES - min(STORY_RESERVE_LINES, len(days))"),
    Figure("a timer's longest", "mind/src/mind/intentions.py",
           r"at most \{(?P<expr>[^}]+)\} \(a week\)",
           lambda: _m("mind.intentions").TIMER_MAX_MIN,
           "intentions: in_minutes over TIMER_MAX_MIN is refused"),
    # ---- the history fold (615) ----------------------------------------
    *(Figure(f"the fold's recap lines ({label})", "brain/src/brain/context/history.py",
             r"[Aa]t most (?P<n>\d+) short lines",
             lambda: _m("brain.context.history").SUMMARY_LINES,
             "app: summary_body(lines=SUMMARY_LINES) keeps the reply's first lines",
             render=(lambda p=prior: _m("brain.context.history").summary_messages(
                 "reachy: hello", prior=p)[-1]["content"]),
             covers=r"[Aa]t most \{sentences\} short lines")
      for label, prior in (("turns alone", ""), ("extending the note", "I noted one thing."))),
    Figure("the fold's note so far, lines", "brain/src/brain/context/history.py",
           r"keep the note so far to at most (?P<n>\d+) lines",
           lambda: _m("brain.context.history").SUMMARY_PRIOR_LINES,
           "summary_messages shows the prior note cut to its last SUMMARY_PRIOR_LINES",
           render=lambda: _m("brain.context.history").summary_messages(
               "reachy: hello", prior="I noted one thing.\nI noted another.")[-1]["content"],
           covers=r"to at most \{kept\} lines"),
    # ---- the persona files and the subconscious ------------------------
    Figure("the room model's freshness (TOOLS.md)", "prompts/TOOLS.md",
           r"freshness window is (?P<n>\d+) s\)",
           lambda: _m("brain.room_sight").ROOM_FRESH_S,
           "the room block is withheld past room_sight.ROOM_FRESH_S"),
    Figure("the appraiser's impulse characters", "prompts/appraiser.md",
           r"<gut thought, <=(?P<n>\d+) characters>",
           lambda: _m("brain.mind_loop.appraise").IMPULSE_CHARS,
           "appraise: truncate(impulse, IMPULSE_CHARS)"),
    Figure("the appraiser's impulse rule", "prompts/appraiser.md",
           r"IMPULSE RULE \(<=(?P<n>\d+) characters",
           lambda: _m("brain.mind_loop.appraise").IMPULSE_CHARS,
           "appraise: truncate(impulse, IMPULSE_CHARS)"),
    Figure("the appraiser's felt gist characters", "prompts/appraiser.md",
           r"<the kind of moment, <=(?P<n>\d+) characters>",
           lambda: _m("brain.mind_loop.appraise").GIST_CHARS,
           "appraise: truncate(gist, GIST_CHARS)"),
    Figure("a subconscious thought's words", "prompts/subconscious.md",
           r"at most (?P<n>\d+) words, naming",
           lambda: _m("brain.mind_loop.subconscious").THOUGHT_WORDS,
           "subconscious: words[:THOUGHT_WORDS]"),
    #: BRIEF 956: the cites a thought may carry, each list.
    Figure("a subconscious thought's cites", "prompts/subconscious.md",
           r"At most (?P<n>\d+) cites in each list",
           lambda: _m("brain.mind_loop.subconscious").CITES_MAX,
           "subconscious: read_cites heard[:CITES_MAX], seen[:CITES_MAX]"),
)


def _name_words() -> int:
    """How many words `NAME_RE` really takes: the longest it accepts."""
    rx = _m("brain.tools.enrolment").NAME_RE
    n = 0
    while rx.fullmatch(" ".join(["Ann"] * (n + 1))) and n < 50:
        n += 1
    return n


#: Bound-phrased figures that are not a limit nothing keeps, each with why.
ALLOWED: tuple[tuple[str, str, str], ...] = (
    ("brain/src/brain/mind_loop/deliver.py", r"at most ONE line `PROPOSE",
     "the parser keeps one PROPOSE line, the last (`deliver.parse_output`)"),
    ("mind/src/mind/briefing.py", r"fewer than \{STORIES_MIN\} stories is right",
     "a permission under Ryan's guide figure (decision 91), not a limit"),
    ("mind/src/mind/episodic.py", r"same story under two names", "not a bound"),
    ("prompts/AGENTS.md", r"under one name", "not a bound"),
    ("mind/src/mind/preoccupation.py", r"^fewer than (two|three) beats",
     "a row's reason, never sent to a model"),
    ("mind/src/mind/relief.py", r"reads at least once before it concludes",
     "a row's refusal reason, never sent to a model"),
    ("brain/src/brain/turn/fixups.py", r"1 to \{CONSOLE_SIDE_MAX\} characters",
     "the console API's refusal, never sent to a model"),
    #: BRIEF 641 (3): the `on_my_mind` tool's refusal, interpolated from the
    #: bound its executor and its schema's `maxLength` read.
    ("brain/src/brain/tools/memory.py", r"1 to \{MIND_TOPIC_CHARS\} characters",
     "interpolated from the bound the executor refuses past (`MIND_TOPIC_CHARS`)"),
    ("brain/src/brain/integrations/roon.py", r"0 to \{volume_cap\} percent",
     "interpolated from the cap the executor refuses past (`volume_cap`)"),
    #: BRIEF 929: the robot's own ceiling, interpolated from the constant
    #: `roon_volume` refuses its own calls past.
    ("brain/src/brain/integrations/roon.py", r"at most \{OWN_VOLUME_CAP\}",
     "interpolated from the ceiling the executor refuses past (`OWN_VOLUME_CAP`)"),
    #: BRIEF 617: perception's package is scanned whole; these strings are
    #: never sent to a model.
    ("perception/src/perception/objects.py", r"size ratio <= \{OBJECT_MATCH_SIZE_RATIO\}",
     "the association rule in a `describe()` dict, never sent to a model"),
    ("perception/src/perception/persistence.py", r"solo <= 1",
     "a comment-like `why` in a `describe()` dict, never sent to a model"),
    ("perception/src/perception/replay.py", r"(?:under|at least) \{ANON_WAKE_DWELL_S\} s",
     "a replay check's verdict text, never sent to a model"),
    ("perception/src/perception/sev.py", r"<=0\.2 = idle fidgeting",
     "a band of the SIGNIFICANCE score the model gives (a field's value range), "
     "not a limit on what it does"),
)


def _value(fig: Figure, match: re.Match) -> float:
    if "expr" in match.groupdict() and match.group("expr") is not None:
        ns = dict(vars(_module(fig.source)))
        ns.update(fig.env() if fig.env else {})
        return _number(eval(match.group("expr"), ns))  # noqa: S307 - our own source
    return _number(match.group("n"))


@pytest.mark.parametrize("fig", FIGURES, ids=[f.name for f in FIGURES])
def test_each_stated_figure_is_the_constant_the_code_keeps(fig):
    texts = [fig.render()] if fig.render else _texts(fig.source)
    found = [m for t in texts for m in re.finditer(fig.pattern, t)]
    assert found, f"{fig.name}: {fig.source} no longer states it as {fig.pattern!r}"
    applied = float(fig.applied())
    for m in found:
        stated = _value(fig, m)
        assert stated == applied, (
            f"{fig.name}: {fig.source} tells the model {m.group(0)!r} ({stated:g}) "
            f"but the code keeps {applied:g} ({fig.where})")


def _hits() -> list[tuple[str, str, str]]:
    out = []
    for d in SCAN_DIRS:
        for path in sorted((REPO / d).rglob("*.py")):
            rel = path.relative_to(REPO).as_posix()
            out.extend((rel, s, m.group(0)) for _ln, s in _strings(path)
                       for m in LIMIT.finditer(s))
    for rel in PROMPT_FILES:
        text = _file_text(rel)
        out.extend((rel, text, m.group(0)) for m in LIMIT.finditer(text))
    return out


def _covered(rel: str, text: str, hit: str) -> bool:
    at = text.find(hit)
    span = range(at, at + len(hit))
    pats = [f.covers or f.pattern for f in FIGURES if f.source == rel]
    pats += [rx for src, rx, _why in ALLOWED if src == rel]
    for rx in pats:
        for m in re.finditer(rx, text, flags=re.M):
            if m.start() < span.stop and span.start < m.end():
                return True
    return False


def test_no_prompt_states_an_unregistered_limit():
    loose = sorted({f"{rel}: {hit!r}" for rel, text, hit in _hits()
                    if not _covered(rel, text, hit)})
    assert not loose, ("a prompt states a limit that is neither read from the constant "
                       "the code keeps (FIGURES) nor allowed with a reason (ALLOWED):\n"
                       + "\n".join(loose))


def test_the_voice_frame_states_no_budget_nothing_keeps():
    """611's finding: the voice-adjacent frame said "At most 4 tool calls" and
    nothing keeps four (the engine stops at its own `max_tool_iterations`).
    The figure is advice, so it says so with no number; no limit is added."""
    from brain.mind_loop import inner_life

    calls = re.compile(r"\b(?:\d+|" + "|".join(_WORDS) + r")\s+(?:tool calls?|lookups?)", re.I)
    for text in (inner_life.FRAME, inner_life.frame(inner_life.MAX_TOOL_CALLS)):
        assert not calls.search(text), calls.search(text).group(0)
    research = inner_life.frame(inner_life.MAX_TOOL_CALLS_RESEARCH, research=True)
    assert calls.search(research), "the research frame still states the engine's bound"
    assert inner_life.MAX_TOOL_CALLS == 4, "no limit is changed by 613"


def test_the_intent_schema_bounds_the_things_the_prompt_bounds():
    from brain.mind_loop import residents

    items = residents.INTENT_SCHEMA["properties"]["fulfilling"]["maxItems"]
    assert items == residents.FULFILLING_MAX


def test_the_figures_read_from_constants_left_the_sealed_head_alone():
    """Reading a TRUE figure from its constant changes no byte of what the
    model is sent: the words the prompt used are spelled back."""
    from brain.tools import camera, enrolment, memory

    assert "(the freshness window is 360 seconds)" in camera.description_for(None)
    assert (enrolment.PARAMETERS["properties"]["name"]["description"]
            == "The name they gave, as they gave it. One to three words.")
    with pytest.raises(enrolment.SchemaError, match="at most three words, each"):
        enrolment._name({"name": "Ann Bea Cat Dee"})
    assert "keeping at least three lines" in memory.SCOPE_LINE
    #: 739: predict's prompt is gone with the faculty.


def test_the_walk_covers_the_history_fold():
    """BRIEF 615: the fold's figures were the last ones 613 left out (ALLOWED
    as BLOCKED). The walk now reads them: a registered figure for the note so
    far, the scan meeting history.py's bound-phrased figures, and no allowance
    left standing for that module."""
    rel = "brain/src/brain/context/history.py"
    assert [f for f in FIGURES if f.source == rel], "no figure of the fold is registered"
    assert not [a for a in ALLOWED if a[0] == rel], "history.py still has an allowance"
    hits = [hit for src, _text, hit in _hits() if src == rel]
    assert hits, "the scan never met the fold's figures"


# ---- BRIEF 617: a stated figure follows the setting that is live ----------
#
# A figure above is read from the constant, but where an environment variable
# overrides that constant the frame was built from the default while the
# engine ran on the override. Each such figure is now read from ONE accessor
# the engine side and the frame side both call; `OVERRIDES` sets each variable
# in turn and asserts the frame states what the engine runs on.


def _pass_frame(tmp_path, *, env: dict | None = None, engine=None) -> str:
    """The research pass's frame as `InnerLife._frame_for` builds it, from a
    `MindConfig` read off the environment the way the brain reads it."""
    from brain.mind_loop import inner_life as il
    from brain.mind_loop.loop import MindConfig, MindLoop
    from brain.store import Store

    cfg = MindConfig.from_env(dict(os.environ) if env is None else env)
    with Store.open(tmp_path / "frame-617.db") as store:
        loop = MindLoop(store=store, gateway=None, engine=engine, config=cfg,
                        clock=lambda: 1_788_000_000.0)
        return il.InnerLife(loop)._frame_for(il.quiet_trigger(0.5), research=True)


def _engine_bound() -> int:
    """What the brain builds `RunEngine` with: `Config.tool_max_iterations`
    (`app.Brain` passes it as `max_tool_iterations`)."""
    from brain.app import Config

    return Config.from_env(dict(os.environ)).tool_max_iterations


def _pass_bound() -> int:
    """BRIEF 621: what a pass's run stops at, on the engine the brain builds
    (`RunEngine.iteration_bound` for a turn with `pass_kind`)."""
    from types import SimpleNamespace

    from brain.turn import ManualClock, RunEngine, Turn

    engine = RunEngine(store=None, gateway=None, broadcast=lambda s, f: None,
                       clock=ManualClock(1.0), max_tool_iterations=_engine_bound())
    return engine.iteration_bound(SimpleNamespace(turn=Turn(text="x", pass_kind="quiet")))


def _calls(text: str) -> int:
    found = re.findall(r"At most (\d+) tool calls", text)
    assert len(found) == 1, found
    return int(found[0])


@dataclasses.dataclass(frozen=True)
class Override:
    """One environment override of a stated figure: set `env` to `value`,
    then what the model is told (`stated`) must equal what the code runs on
    (`applied`), and both must be the override where the override is live."""

    name: str
    env: str
    value: str
    stated: Callable[[pathlib.Path], float]
    applied: Callable[[], float]
    follows: bool = True


def _volume_stated(_tmp) -> float:
    rx = r"Set a zone's volume, 0 to (\d+) percent\."
    tool = _roon_volume()
    return float(re.fullmatch(rx, tool.description).group(1))


def _roon_volume():

    from brain.integrations import roon
    from brain.integrations.base import IntegrationStatus
    from brain.integrations.secrets import IntegrationEnv

    cap = roon._volume_cap(IntegrationEnv(dict(os.environ)))
    return {t.name: t for t in roon.build_transport(
        IntegrationStatus(name="roon"), "h:9330", None, volume_cap=cap)}["roon_volume"]


def _volume_applied() -> float:
    """The executor's refusal, driven: the highest percent it does not refuse
    as over the cap."""
    import asyncio

    from brain.integrations import roon

    tool = _roon_volume()
    for percent in range(100, -1, -1):
        got = asyncio.run(tool.executor({"zone": "Office", "percent": percent}, None))
        if not (isinstance(got, dict) and got.get("reason") == roon.REASON_OVER_CAP):
            return float(percent)
    raise AssertionError("every percent refused")


OVERRIDES: tuple[Override, ...] = (
    #: BRIEF 621: the variable moves the VOICE bound; a pass keeps its own
    #: constant, so with it set the frame still states what the pass runs on.
    Override("the research frame's tool calls", "BRAIN_TOOL_MAX_ITERATIONS", "5",
             lambda tmp: _calls(_pass_frame(tmp)), _pass_bound, follows=False),
    #: The research knob sets no figure the engine keeps (nothing stops a
    #: run at it), so with it set the frame still states the engine's bound.
    Override("the research knob", "BRAIN_MIND_INNER_LIFE_RESEARCH_CALLS", "13",
             lambda tmp: _calls(_pass_frame(tmp)), _pass_bound, follows=False),
    Override("roon_volume's ceiling", "ROON_VOLUME_CAP", "35",
             _volume_stated, _volume_applied),
)


@pytest.mark.parametrize("ov", OVERRIDES, ids=[o.name for o in OVERRIDES])
def test_with_an_override_set_the_frame_states_what_the_engine_runs_on(ov, monkeypatch,
                                                                         tmp_path):
    monkeypatch.delenv(ov.env, raising=False)
    default = float(ov.applied())
    assert float(ov.stated(tmp_path)) == default, f"{ov.name}: unset, the frame is off"
    monkeypatch.setenv(ov.env, ov.value)
    applied, stated = float(ov.applied()), float(ov.stated(tmp_path))
    assert stated == applied, (
        f"{ov.name}: with {ov.env}={ov.value} the model is told {stated:g} "
        f"and the code runs on {applied:g}")
    assert applied == (float(ov.value) if ov.follows else default), (
        f"{ov.name}: {ov.env}={ov.value} did not reach the code as expected")


def test_the_research_frame_states_the_live_engines_bound(tmp_path):
    """The console's `turn.tool_max_iterations` writes the running engine's
    attribute; the frame is read from that same attribute, so it follows."""

    class Engine:
        #: BRIEF 621: a pass's own bound on the running engine.
        max_pass_tool_iterations = 3

    assert _calls(_pass_frame(tmp_path, env={}, engine=Engine())) == 3


def test_tools_md_states_no_volume_ceiling():
    """TOOLS.md is a fixed file in the sealed head and cannot follow
    `ROON_VOLUME_CAP`, so it names no ceiling; the tool's own description is
    built from the resolved cap and states it."""
    text = _file_text("prompts/TOOLS.md")
    line = re.search(r"Volume is `roon_volume`[^.]*", text).group(0)
    assert not re.search(r"\bto\s+\d+", line), line


def test_the_walk_covers_perceptions_prompts():
    """BRIEF 617: the scan reaches perception's prompt sources, meets their
    bound-phrased figures, and every one is registered or allowed (the scan
    test above). The gist states no word count nothing keeps."""
    from perception import gist, sev

    assert any(d.startswith("perception/") for d in SCAN_DIRS)
    met = {src for src, _text, _hit in _hits()}
    assert "perception/src/perception/sev.py" in met, "the scan never met sev's prompt"
    for text in (gist.GIST_SYSTEM, sev.PROMPT):
        bound = LIMIT.search(text)
        assert bound is None or _covered(
            "perception/src/perception/" + ("gist.py" if text is gist.GIST_SYSTEM
                                            else "sev.py"), text, bound.group(0)), bound
    words = re.compile(r"\b(?:\d+|" + "|".join(_WORDS) + r")\s+words?\b", re.I)
    assert not words.search(gist.GIST_SYSTEM), words.search(gist.GIST_SYSTEM).group(0)
    assert not words.search(sev.PROMPT), words.search(sev.PROMPT).group(0)
