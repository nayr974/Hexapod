"""Deliver: the proposer turn, the spool, the pick, and the delivery turn.

`mind-inner-voice.md` section 5. Two runs through the one `RunEngine`:

* the **proposal** run, trigger `iv_proposal`, priority 40, on the proposer's
  own session `reachy-iv`. It "never contends with the live `reachy` voice
  slot" (5.2) -- its 40 orders it only against other `reachy-iv` traffic, which
  is why a voice turn can never preempt an in-flight proposal (D4);
* the **delivery** run, trigger `iv_proposal_deliver`, priority 15, on the
  voice session `reachy`. It is BUSY-dropped if anything is active and
  preempted by any higher trigger, and the proposal survives that because
  consumption happens only on a committed terminal (5.2, `ivp:466-468`).

**Both are plain `Turn`s. Three things the proposer needs that a voice turn
does not, and where each comes from:**

1. *its own history, persisted and reseeded so thoughts chain* (D3a). Free:
   `ContextAssembler` keys the history region by `session_id`, and
   `RunEngine._persist_assistant_turn` writes the proposer's **full** text --
   reasoning, self-effects and the PROPOSE line -- on every terminal including
   `SILENT`. So `reachy-iv`'s region replays the proposer's own thinking and
   nothing of the voice session's.
2. *the engine-injected grammar frame* (D3b). The shared system prompt carries
   `AGENTS.md`'s reply grammar (prose spoken as written, a bare
   `STAY_SILENT` declines), and the proposer needs the opposite one; RRRobot
   injected the frame in the engine because its per-turn `directive` field
   was dropped for wakes. Here `Turn.system_context` is a live per-turn
   channel that the assembler renders into the system message as a
   delimited final section after the aligned prefix (contract 3.1, task 10
   Part A.1), so the frame rides it and the engine needs no hook.
3. *the grounding block* (D3c). Same channel, ahead of the frame.

**The one engine hook this needed** was the read-only tool surface (D3d):
`Turn.read_only` and one line in `_tool_specs` made the proposer's turn carry
only the tools flagged `read_only` -- "No process, no prover": the registry
flag IS the mechanism, and the startup `tools/list` assertion is dropped with
the subprocess.

**TASK 177 MOVED THAT HOOK AND THIS PARAGRAPH SAID OTHERWISE UNTIL IT DID**
(Ryan's decision 70, "Show the full list"). `_tool_specs` renders the whole
registry on every turn, because the offer sits at the head of the chat
template and a shorter head is a different prefix family -- the bid carried
none of his resident prefix and waited 5.8 s against his 0.8 s (results 172).
The guarantee is unchanged and now lives at `ToolRegistry.execute`, which
refuses a tool whose own `read_only` is false when `ToolContext.read_only`
says the turn is the robot's own. The registry flag is still the mechanism;
it is read at execution instead of at rendering.

**The spool is three `state` rows**, not three files. `ivp:339-348` gives each
row one slot -- "the freshest proposal of a row owns its one slot" -- and a
keyed upsert is that rule exactly, with no unlink-the-others pass to get wrong.
Every constant of `ivp:41-53` is carried verbatim.

**What is NOT built here, and why.** 5.2's ride-the-user's-turn path
(`engine.py:1104-1115`: on any voice turn with a spool present the block is
appended after the user's text) would need a second hook inside the voice
session's own message assembly plus a reconciliation lane for terminals this
module did not await. The idle push (5.5) is the other delivery path and is
built; it is also the one that puts a delivery run in flight for Part D's
preempt arm. Recorded as a difference.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from mind.common import as_float, as_int, heard_mark, iso, read_state, truncate, write_state

#: TASK 310: **ONE TOKENISER IN THE TREE, AND IT MOVED TO `mind/`.** `STOP` and
#: `tokens` were defined here (`ivp:235`) for the spool's anti-double-action
#: dedup; results 309 option 1 needs exactly the same signal at the ARM, which
#: is `mind/loom.py`, and `mind/` cannot import `brain/`. So the pair moved to
#: `mind/cooling.py` and is imported back here. Re-exported below for every
#: reader that already spells `deliver.tokens`.
from mind.cooling import STOP, tokens

from mind import own_word

from ..turn.states import IV_PROPOSAL_DELIVER_TRIGGER, IV_PROPOSAL_TRIGGER, SOCIAL_SOURCE

log = logging.getLogger("brain.mind_loop.deliver")

WRITER = "brain.mind_loop"

# ---------------------------------------------------------- rows and shapes

#: `ivp:41-49`, verbatim; seconds here, milliseconds there.
ROWS: dict[str, dict[str, float | None]] = {
    "moment": {"ttl_s": 45.0, "retag_ttl_s": None, "dedup_lookback_s": None},
    "reflective": {"ttl_s": 1800.0, "retag_ttl_s": 600.0, "dedup_lookback_s": 120.0},
    "ritual": {"ttl_s": 900.0, "retag_ttl_s": None, "dedup_lookback_s": 0.0},
}
ROW_OF = {
    "comment": "moment",
    "play": "moment",
    "do": "moment",
    "share-thought": "reflective",
    "ask": "reflective",
    "ritual-beat": "ritual",
}
STAMPS = frozenset(ROW_OF)
#: `ivp:50`: "rarest/most-earned first".
ROW_PRIORITY = ("ritual", "reflective", "moment")
#: `ivp:51`: a reflective proposal survives this many SILENT declines.
#: BRIEF 486: KEPT (class c). It counts the robot's own decisions (a deliver
#: turn that chose silence), not a gate's refusal, and each re-spool is
#: another deliver turn on the ENGINE for a proposal it already declined; the
#: proposal's TTL is its other bound.
RESPOOL_MAX_DECLINES = 2

#: `IV:2364-2382`, the act-shapes hint map (2026-07-02).
SHAPE_HINTS = {
    "curiosity": "ask",
    "intention": "ask",
    "play": "play",
    "reflective": "share-thought",
    "ritual": "ritual-beat",
}
DEFAULT_SHAPE = "comment"

#: `ivp:192-208`: the `iv_act_shapes` knob's code default is False, and off
#: "every proposal is `comment` on the moment row". The extraction's port note
#: is "re-derive: decide on, and remove the knob"; this decides ON -- the knob
#: is gone and the five shapes are the behaviour, because the alternative is
#: shipping a table of constants nothing reads.
SHAPES_ON = True

STATE_PREFIX = "mind.proposal."
#: `IV:90`: the end-to-end budget of a woken turn.
WAKE_TIMEOUT_S = 180.0
DELIVER_TIMEOUT_S = 120.0
TERMINAL_POLL_S = 0.2

#: TASK 137 E2: the social source and the marker that stands for its directive.
#: `SOCIAL_SOURCE` is imported from `turn.states` rather than spelled again, since
#: this module may import from `turn` (the reverse would be the cycle).
SOCIAL_GROUNDING_MARKER = "(chose to say something unprompted)"

#: TASK 163. **WHO EACH ROBOT-WRITTEN ROW IS, AND WHAT THE INNER VOICE IS SHOWN
#: IN PLACE OF ITS TEXT.** `None` keeps the row's own words and changes only the
#: attribution.
#:
#: This module imports `turn.states` already (no cycle this way), so the KEYS
#: are asserted equal to `ROBOT_TURN_SOURCES.values()` by `test_turn_source.py`
#: rather than duplicated by hand -- and a fifth source added there reds here
#: instead of falling through to "Ryan", which is what the three unnamed paths
#: did until now.
#:
#: THE PHRASES ARE NOT INTERCHANGEABLE and that is the whole reason this is a
#: table: "spoke first, unprompted" is true of a remark and FALSE of a presence
#: wake, so folding the four into the social marker would have put a precise
#: lie in front of the inner voice instead of a vague one. `presence` keeps
#: `wake.text` ("Ryan just arrived") because it is a short description of what
#: the robot noticed and the inner voice can use it; the other two carry our own
#: directive text and are replaced.
ROBOT_GROUNDING: dict[str, tuple[str, str | None]] = {
    SOCIAL_SOURCE: ("you (spoke first, unprompted)", SOCIAL_GROUNDING_MARKER),
    "presence": ("you (started a turn on noticing someone)", None),
    "iv_proposal": ("you (noticed something and formed an impulse)",
                    "(formed an impulse from what you noticed)"),
    "iv_proposal_deliver": ("you (voiced an impulse that was waiting)",
                            "(an impulse was waiting and you took it)"),
    #: BRIEF 429: the inner life's pass. Its rows live on `reachy-iv`, so the
    #: grounding block (the person's session) rarely meets one; the key is here
    #: so no robot source falls through to "Ryan".
    "inner_life": ("you (thought to yourself)", "(a thought to yourself)"),
    #: BRIEF 535: a timer he set, going off.
    "timer": ("you (a timer he set went off)", "(a timer he set went off)"),
}

PROPOSER_SESSION = "reachy-iv"
#: TASK 163: TAKEN FROM `turn.states`, not spelled here, for `SOCIAL_SOURCE`'s
#: reason -- `turn/engine.py` reads both to label the user row and cannot import
#: this module. The local names are kept so every call site here is unchanged.
PROPOSER_TRIGGER = IV_PROPOSAL_TRIGGER
DELIVER_TRIGGER = IV_PROPOSAL_DELIVER_TRIGGER
#: `IV:1372-1384`, verbatim.
DELIVER_TEXT = "(an impulse is waiting — voice it, act on it, or let it pass)"

#: `ivp:38`: ten minutes of foreground actions seed the grounding block.
GROUNDING_WINDOW_S = 600.0
GROUNDING_TURNS = 12
GROUNDING_CHARS = 200
GROUNDING_CALLS = 10

TERMINALS = ("FINAL", "SILENT", "ABORTED", "ERROR")
#: `ivp:482-503`: only a *committed* terminal consumes. An abort or a preempt
#: "re-offers it next turn" (spec s7).
COMMITTED = ("FINAL", "SILENT")

# ----------------------------------------------------------------- the texts
# `ivp:108-122` and `engine.py:196-201`, carried verbatim. The rules' Prompts
# table wants these in `prompts/`; task 14 Part C's ownership of that directory
# is `appraiser*.md`, so they stay where RRRobot keeps them -- in the module
# that injects them -- and the move is recorded as a difference.

IV_PROPOSER_FRAME = (
    'You are your quieter, READ-ONLY inner voice — forming a thought to hand to your '
    'foreground self, NOT acting in the room. You cannot speak, play music, or touch the '
    'home; you can only read, look, and remember. Ground the thought first if it helps '
    '(memory_search / look). Then emit any of:\n• self-effects on your OWN state, one per '
    "line — `GOAL <id> done` (a goal you've genuinely completed), `NOTE <a moment worth "
    'keeping>`, `REFLECT <a private reflection>`, `REMEMBER <a fact to keep>`.\n• at most '
    'ONE line `PROPOSE: <what your foreground self might say or do>` — a reasoned intent '
    'in your own words; your foreground self holds the live conversation and will voice '
    'it, act on it, or let it pass.\nYou may tag what KIND of expression it is: '
    '`PROPOSE[comment]:` a remark on this moment · `PROPOSE[play]:` a playful bit · '
    '`PROPOSE[share-thought]:` a reflection about earlier, worth waiting for a lull · '
    '`PROPOSE[ask]:` a question you genuinely want answered. Untagged is fine (the kind is '
    "inferred); use a tag when you know what this thought IS.\nIf there's nothing worth "
    'surfacing, just do the silent self-maintenance (or nothing) and omit PROPOSE. Never '
    "write SAY: or STAY_SILENT — those are your foreground self's; you PROPOSE, you don't "
    'speak. Keep PROPOSE to one clear intent.'
)

WAKE_TOOL_DIRECTIVE = (
    '(A quiet moment to think — no one is waiting, so take the time to USE YOUR TOOLS '
    'before you decide or speak. If this touches anything you might already know — a '
    'person, an object, a past moment — SEARCH YOUR MEMORY first (memory_search) instead '
    "of guessing or assuming you remember; if it's about what you're seeing, look. Ground "
    'the thought in what you actually find, and never say you recalled, asked, or did '
    'something unless you just did it with a tool this turn.)'
)

IV_PROPOSAL_DIRECTIVE = (
    '(↑ A thought your quieter inner voice formed and chose to hand you. It ALREADY '
    "weighed whether this is worth surfacing — so don't re-decide that from a blank slate. "
    '**Default: act on it.** Voice it now in your own words (the line above is a draft — '
    'reword it freely to fit the moment) and/or use your tools. `STAY_SILENT` is only '
    'for when it genuinely no longer fits THIS moment — you already handled it, it went '
    "stale, or someone's mid-sentence. Reply with just the words to speak (and/or a tool "
    "call); don't write a reasoning monologue about whether to.)"
)

#: `ivp:79-81`: play "adds one line licensing the bit".
PLAY_TAIL = (
    " If it's a playful read, lean into the bit — a little theatre lands better than a "
    'report.)'
)

#: `ivp:66-99`, verbatim: the per-shape delivery directives.
DIRECTIVES = {
    "comment": IV_PROPOSAL_DIRECTIVE,
    "do": IV_PROPOSAL_DIRECTIVE,
    "play": IV_PROPOSAL_DIRECTIVE[:-1] + PLAY_TAIL,
    "share-thought": (
        '(↑ A reflection your quieter inner voice has been carrying — it is ALLOWED to be '
        "about earlier, not this exact moment. Offer it naturally, the way you'd voice a "
        'thought that\'s been sitting with you ("I keep thinking about…" / "earlier, '
        'when…"). Don\'t force it onto what\'s happening right now. `STAY_SILENT` '
        'only if it genuinely no longer fits — it may be re-offered at a better moment. '
        'Reply with just the words to speak.)'
    ),
    "ask": (
        '(↑ A question your quieter inner voice genuinely wants answered. Ask it directly '
        "and plainly — you're curious, not performing curiosity. It's allowed to be about "
        "earlier or about his plans. `STAY_SILENT` only if it truly doesn't fit; it "
        'may be re-offered. Reply with just the words to speak.)'
    ),
    "ritual-beat": (
        '(↑ This is your established beat with him — a rhythm you two actually have. '
        '**Default strongly to voicing it**, in your own words, warm and brief. Decline '
        "with `STAY_SILENT` ONLY if: he's mid-conversation with someone else, he's on "
        "a call, he's not actually present — or you already marked this beat with them "
        'today. Reply with just the words to speak.)'
    ),
}

#: `ivp:386-410`, verbatim.
RENDER_HEADER = "## An impulse surfaced (yours — decide whether it still fits)"
GROUNDING_HEADER = (
    "## Out front just now (your foreground self handled this — don't re-do or re-say it):"
)

#: `IV:2322-2359`: the observation the proposer is woken with. Only the two
#: that have a producer in this slice are here; the bind, directed, opportunity
#: and intention variants need perception (6.3) and task 15's faculties.
OBSERVATION_GENERIC = "[inner-voice] Something stirred worth your attention ({drive}): {impulse}."
OBSERVATION_GROUNDING = ' Grounded context — last heard — {speaker}: "{text}".'
OBSERVATION_CURIOSITY = (
    "[inner-voice] A question you've been chewing on is pulling at you (curiosity): \"{question}\"."
)

# ------------------------------------------------------------------ parsing

#: `ivp:55-64`, verbatim, including the permissive tag group. "A strict tag
#: charset here would silently drop the whole proposal on `PROPOSE[Share
#: Thought]:` — the house's thrice-repeated silent-parser-drop failure."
#: The grammar's kinds, as DATA, so a second faculty can take a wider set
#: without a second parser. `parse_output` takes the regex, and both are built
#: from these tuples -- a one-way rule built as data rather than a branch, the
#: `ADDRESSED_SUPPRESSING` shape (CLAUDE.md, 2026-10-13).
SELF_EFFECT_KINDS = ("GOAL", "NOTE", "REFLECT", "REMEMBER")

#: TASK 181, Ryan's decision 71. The inner life's four additions: a feeling, a
#: question it wants answered, an idea for later, and a curiosity it has
#: resolved. They are NOT in the proposer's set above, because the proposer's
#: grammar is the old robot's and is quoted verbatim in `IV_PROPOSER_FRAME`;
#: widening it there would change a prompt nothing is testing today.
#:
#: BRIEF 380 adds `REACT <what you would say to him about it>`: the one line a
#: SCENE pass may write when what he just did is worth a word, applied as ONE
#: agenda item of origin `reaction` (`inner_life.apply_effects`). Its shape is
#: free text, like NOTE; outside a scene pass it is dropped by name.
#:
#: BRIEF 686 (2) adds `SELF <one sentence about what it is like> | <rows>`:
#: something the robot has noticed about itself, offered to its self-ledger
#: (`mind.selfhood.offer`), never written to the soul by the pass.
INNER_LIFE_KINDS = (*SELF_EFFECT_KINDS, "FEEL", "WONDER", "IDEA", "RESOLVE", "DETAIL",
                    "REACT", "SELF")


def effect_re(kinds: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(rf"^({'|'.join(kinds)})\b[ \t]*(.*)$")


SELF_EFFECT_RE = effect_re(SELF_EFFECT_KINDS)
INNER_LIFE_RE = effect_re(INNER_LIFE_KINDS)
PROPOSE_RE = re.compile(r"(?im)^[ \t]*PROPOSE[ \t]*(?:\[(?P<tag>[^\]\n]{0,32})\])?[ \t]*:[ \t]*")
PROPOSE_LIKE_RE = re.compile(r"(?im)^[ \t]*PROPOSE\b")
SENTINELS = ("STAY_SILENT", "HEARTBEAT_OK")

#: `ivp:124-133`, verbatim.
FAMILY_CUES = {
    "music": {
        "music", "song", "songs", "track", "tracks", "play", "playing", "playlist",
        "album", "roon", "tune", "vinyl", "record", "records", "listen", "listening",
        "volume", "skip",
    },
    "home_assistant": {
        "light", "lights", "lamp", "lamps", "brightness", "dim", "thermostat",
        "temperature", "scene", "switch", "plug", "blinds", "heat",
    },
}
def _decline(text: str) -> bool:
    """`ivp:135-137`: the sentinels, punctuation-stripped, underscores kept."""
    stripped = re.sub(r"[`*\"'.()\[\]\s]", "", text or "").upper()
    return stripped in {s.upper() for s in SENTINELS} or not stripped


#: BRIEF 957: the kinds whose line ends with what it rests on
#: (`own_word.split_tag`), its tag carried on the effect as `rests`.
RESTS_KINDS = frozenset({"NOTE", "REFLECT", "REMEMBER", "WONDER", "SELF"})


def parse_self_effect(kind: str, rest: str) -> dict[str, Any] | None:
    """One line's effect; BRIEF 957: a `RESTS_KINDS` line's closing tag is
    taken off before its shape is read and kept as `rests` (absent when the
    line carried none: `inner_life.apply_effects` refuses it)."""
    tag = None
    if kind in RESTS_KINDS:
        rest, tag = own_word.split_tag(rest)
    out = _parse_shape(kind, rest)
    if out is not None and tag is not None:
        out["rests"] = tag
    return out


def _parse_shape(kind: str, rest: str) -> dict[str, Any] | None:
    """`ivp:178-188`: `GOAL <id> done` only; everything else is text.

    **TASK 181 ADDS FOUR KINDS AND EACH ONE HAS A SHAPE TO GET WRONG**, so each
    is parsed here and a malformed line is `None` -- which the caller logs and
    COUNTS as dropped, rather than applying half of it. What is checked here is
    the SHAPE; the VOCABULARIES (mood's tags, the agenda's moments) are checked
    where they live, in `inner_life.apply_effects`, because a parser that
    carried a copy of another module's enum is two spellings of one list.
    """
    if not rest:
        return None
    if kind == "GOAL":
        parts = rest.split()
        if len(parts) < 2 or parts[1].lower() != "done":
            return None
        return {"kind": "GOAL", "id": parts[0], "op": "done"}
    if kind == "FEEL":
        #: `FEEL <tag> <intensity>`: an emotion tag and a number in [0, 1].
        parts = rest.split()
        if len(parts) < 2:
            return None
        try:
            intensity = float(parts[1])
        except ValueError:
            return None
        if not 0.0 <= intensity <= 1.0:
            return None
        return {"kind": "FEEL", "tag": parts[0].lower(), "intensity": intensity,
                "text": " ".join(parts[2:])[:200]}
    if kind == "IDEA":
        #: `IDEA <subject>` or `IDEA <subject> | <best moment>`. **THE SUBJECT
        #: IS REQUIRED AND THE MOMENT IS NOT** (task 189 step 1).
        #:
        #: Until 189 the pipe was required too, on the reasoning written here
        #: at the time: "an idea with no moment is an agenda item that can be
        #: raised at any time, which is the one thing section 3.5 says a
        #: faculty may not decide for itself." That reading was wrong about
        #: WHO decides. `MOMENT_ANY` is the agenda's own default
        #: (`agenda.py:166`), so an idea with no moment is routed by the
        #: AGENDA, not by the faculty -- the faculty is declining to express a
        #: preference, which is the opposite of deciding for itself.
        #:
        #: The cost of the old reading was measured: 186's first live hour
        #: wrote three IDEAs and refused all three for a moment outside the
        #: set, with the closed set already in the frame. A line this shape
        #: refuses is the only output of the faculty that reaches the person.
        #:
        #: An EMPTY moment after the pipe (`IDEA tap |`) is the same case as no
        #: pipe at all and takes the same route, because to a reader of the
        #: row they are one thing: the model did not name a moment.
        subject, _sep, moment = rest.partition("|")
        if not subject.strip():
            return None
        #: BRIEF 369: `text` IS THE WHOLE LINE, because the live IDEAs put
        #: their content after the pipe ("IDEA music | Atlas Sound's
        #: Octoberland ...") and the moment field keeps 40 lowercased
        #: characters of it. The topic join reads the line, not the slot.
        return {"kind": "IDEA", "subject": subject.strip()[:200],
                "best_moment": moment.strip().lower()[:40],
                "text": " | ".join(p.strip() for p in (subject, moment) if p.strip())[:500]}
    if kind == "RESOLVE":
        #: `RESOLVE <curiosity id> | <source>`. **REFUSED WITHOUT A SOURCE**
        #: (brief 181 step 3): a resolution with no citation is the model
        #: marking its own homework, and the whole point of giving it
        #: `web_search` is that an answer can carry where it came from.
        key, sep, source = rest.partition("|")
        #: BRIEF 879 (b): an optional third field, the statement quoting his
        #: words that answer it and how; a turn-sourced RESOLVE needs it
        #: (`inner_life._resolve_curiosity`).
        source, _sep, statement = source.partition("|")
        if not sep or not key.strip() or not source.strip():
            return None
        out = {"kind": "RESOLVE", "key": key.strip()[:200], "source": source.strip()[:500]}
        if statement.strip():
            out["statement"] = statement.strip()[:240]
        return out
    if kind == "DETAIL":
        #: `DETAIL <curiosity id> | <text> | <source>`. **TASK 258.** It ADDS
        #: to an open curiosity instead of closing it, which is the shape
        #: RESOLVE could not express: the 4.2 audit row measured `RESOLVE` 0
        #: of 74 passes, and a faculty whose only grammar for a curiosity is
        #: "it is answered" writes nothing on every pass that learned
        #: something short of an answer.
        #:
        #: **REFUSED WITHOUT A SOURCE, by RESOLVE's rule and for its reason**
        #: (brief 181 step 3): an unsourced detail is the model marking its
        #: own homework, and it is worse here than on RESOLVE because a
        #: detail is KEPT and read back to the next pass, so an invented one
        #: becomes a premise rather than a closed question.
        #:
        #: THREE FIELDS AND THE TEXT IS THE MIDDLE ONE, so a text containing
        #: a pipe does not steal the source: `partition` from the left for the
        #: key, then `rpartition` from the RIGHT for the source, which leaves
        #: every remaining pipe inside the text where it was written.
        key, sep, rest_after = rest.partition("|")
        if not sep or not key.strip():
            return None
        text, sep2, source = rest_after.rpartition("|")
        if not sep2 or not text.strip() or not source.strip():
            return None
        return {"kind": "DETAIL", "key": key.strip()[:200],
                "text": text.strip()[:1000], "source": source.strip()[:500]}
    if kind == "SELF":
        #: BRIEF 686 (2): `SELF <sentence>` or `SELF <sentence> | <rows>`. The
        #: rows are after the LAST bar (`turn 12, tool 4, ledger 88`); with no
        #: bar the noticing rests on nothing yet, which is allowed: it is kept
        #: at no strength and stands only once lived rows come in.
        sentence, sep, refs = rest.rpartition("|")
        if not sep:
            sentence, refs = rest, ""
        if not sentence.strip():
            return None
        return {"kind": "SELF", "text": sentence.strip()[:300], "refs": refs.strip()[:300]}
    if kind == "WONDER":
        #: BRIEF 697c (2): `WONDER <question> | <line to him, or NONE>`. The
        #: line is after the LAST bar; with no bar there is no line, and the
        #: wonder stays a thought (`inner_life.apply_effects`).
        question, sep, line = rest.rpartition("|")
        if not sep:
            return {"kind": kind, "text": rest[:1000], "to_him": ""}
        if not question.strip():
            return None
        return {"kind": kind, "text": question.strip()[:1000], "to_him": line.strip()[:300]}
    return {"kind": kind, "text": rest[:1000]}


#: **BRIEF 330, decision 128: the pass's own closing line.** `THOUGHT <one
#: plain sentence>` is NOT an effect kind and must not be one: an effect is
#: applied to the world (a mood episode, an agenda item, a curiosity), and this
#: changes nothing -- it is a gist of the pass, for the next prompt to carry
#: once. Putting it in `INNER_LIFE_KINDS` would route it through
#: `parse_self_effect`, `apply_effects` and the `effects` counts, where every
#: reader of those counts would then see a "kind" that applies nothing.
#:
#: It is read with its own matcher for the same reason `PROPOSE_RE` has one,
#: and it is PERMISSIVE after the keyword (`\b` then anything) so a line the
#: model wrote with a colon or in bold still lands -- the house's thrice-paid
#: silent-parser-drop failure.
THOUGHT_RE = re.compile(r"^THOUGHT\b[ \t]*:?[ \t]*(.*)$")

#: The bound the FRAME states, so the two cannot disagree: `frame()`
#: interpolates this number and the parser clips to it. A longer line is
#: clipped rather than dropped -- the thought is a gist and a clipped gist is
#: still the robot's own words, where a dropped one is silence the row cannot
#: explain.
THOUGHT_MAX_CHARS = 160


def parse_thought(full: str) -> str:
    """The pass's closing THOUGHT line, or `""` when it wrote none.

    **THE LAST ONE WINS**, `parse_output`'s own rule for `PROPOSE`: a model
    that restates its thought has settled on the restatement, and keeping the
    first draft would put a line it moved on from into the next prompt.

    `""` for every absence, and the absences are DIFFERENT INPUTS with one
    answer: no THOUGHT line at all, and a THOUGHT line with no words after the
    keyword. Neither is a thought, so neither is written -- and because nothing
    is written, `state.mind.inner_life` carries no `last_thought` key in either
    case, which is what the prompt side tells apart from a thought that is
    merely stale (a key with an `at` older than the last reply).

    **NOTHING IS SYNTHESISED.** The effects of the pass are right there and a
    summary of them would read to the model as the robot's own voice while
    being this module's prose.
    """
    found = ""
    for line in (full or "").strip().splitlines():
        match = THOUGHT_RE.match(line.strip())
        if match:
            #: Wrapping quotes and emphasis stripped, nothing else: the line
            #: reaches a prompt as a sentence in the robot's voice, and
            #: `**"like this"**` is the model's formatting rather than its
            #: words.
            text = match.group(1).strip().strip("*").strip().strip('"').strip()
            if text:
                found = text
    #: BRIEF 957: the line's closing `[rests: ...]` tag is its field, not its
    #: words: the words are clipped, the tag kept whole for `kept_gist`.
    words, tag = own_word.split_tag(found)
    words = words.strip().strip("*").strip().strip('"').strip()[:THOUGHT_MAX_CHARS]
    if tag is None or not words:
        return words
    return f"{words} [rests: {tag['on']} {tag['ref']}]".replace(" ]", "]")


#: **BRIEF 697 A (5): a reading pass's short name for what it found.**
#: `FOUND <at most ten words>`, asked by a goal's step
#: (`mind.goals.FOUND_ASK`). Like THOUGHT it is not an effect kind (it
#: applies nothing), and it is read with its own permissive matcher; the
#: LAST one wins. Validated where it is kept (`mind.goals.finding_name`).
FOUND_RE = re.compile(r"^FOUND\b[ \t]*:?[ \t]*(.*)$")


def parse_found_name(full: str) -> str:
    """The pass's last FOUND line's words, or "" when it wrote none."""
    found = ""
    for line in (full or "").strip().splitlines():
        match = FOUND_RE.match(line.strip())
        if match:
            text = match.group(1).strip().strip("*").strip().strip('"').strip()
            if text:
                found = text
    return found


def malformed_effects(full: str, *, effect_re: re.Pattern[str] | None = None) -> int:
    """How many lines NAMED an effect kind and did not parse. TASK 186.

    A malformed line never reaches the applier: `parse_output` logs it and
    drops it, so `effects` and the applier's `dropped` count both miss it and
    the pass's row cannot say whether the model tried. "No IDEA was written"
    and "an IDEA line arrived mis-shaped" are different findings about the
    model and the row could not tell them apart.

    It CALLS the same two functions rather than restating their rules, so
    this cannot drift into a second parser.
    """
    matcher = effect_re if effect_re is not None else SELF_EFFECT_RE
    bad = 0
    for line in (full or "").strip().splitlines():
        match = matcher.match(line.strip())
        if match and parse_self_effect(match.group(1), match.group(2).strip()) is None:
            bad += 1
    return bad


def parse_output(
    full: str, *, effect_re: re.Pattern[str] | None = None
) -> tuple[str, list[dict[str, Any]], str, str]:
    """`ivp:141-177`, verbatim: `(reasoning, self_effects, proposal, tag)`.

    The self-effects are lifted from the WHOLE output first (m6: "a
    GOAL/NOTE/REFLECT/REMEMBER line emitted AFTER the proposal is still
    honored"), the LAST `PROPOSE` marker wins, residual PROPOSE-like lines are
    stripped from the payload, and a PROPOSE-shaped line with no marker match
    logs the anti-silent-drop tripwire.
    """
    effects: list[dict[str, Any]] = []
    kept: list[str] = []
    matcher = effect_re if effect_re is not None else SELF_EFFECT_RE
    for line in (full or "").strip().splitlines():
        match = matcher.match(line.strip())
        if match:
            effect = parse_self_effect(match.group(1), match.group(2).strip())
            if effect is not None:
                effects.append(effect)
            else:
                log.info("iv self-effect dropped (malformed): %s", line.strip()[:120])
            continue
        kept.append(line)
    rest = "\n".join(kept).strip()
    proposal, tag = "", ""
    markers = list(PROPOSE_RE.finditer(rest))
    if markers:
        last = markers[-1]
        raw = rest[last.end():].strip()
        tag = (last.group("tag") or "").strip().lower()
        rest = rest[: last.start()].strip()
        raw = "\n".join(
            line for line in raw.splitlines() if not PROPOSE_LIKE_RE.match(line)
        ).strip()
        if raw and not _decline(raw):
            proposal = raw
    elif PROPOSE_LIKE_RE.search(rest):
        log.warning(
            "PROPOSE-like line did not parse (no marker match) — output head: %r", rest[:160]
        )
    return rest, effects, proposal, tag


def resolve_shape(tag: str, hint: str, *, is_ritual: bool) -> tuple[str, bool]:
    """`ivp:211-233`: the legality matrix. A rejected retag is forced back to
    the hint and spooled anyway -- never dropped."""
    if not SHAPES_ON:
        return DEFAULT_SHAPE, False
    if is_ritual:
        if tag and tag != "ritual-beat":
            log.info("iv retag rejected (ritual is locked): tag %r ignored", tag)
        return "ritual-beat", False
    hint = hint if hint in STAMPS and hint != "ritual-beat" else DEFAULT_SHAPE
    if not tag or tag == hint:
        return hint, False
    if tag not in STAMPS:
        log.info("iv retag ignored (unknown tag %r) — hint %r kept", tag, hint)
        return hint, False
    if tag in ("ritual-beat", "do"):
        log.info("iv retag rejected (%r is hint-only) — hint %r kept", tag, hint)
        return hint, False
    retagged = ROW_OF[hint] == "moment" and ROW_OF[tag] == "reflective"
    return tag, retagged


def referent(observation: str, proposal: str) -> dict[str, Any]:
    """`ivp:237-244`: the tokens and the family tags, "the load-bearing dedup
    signal for the music/HA case"."""
    words = tokens(observation) | tokens(proposal)
    families = sorted(fam for fam, cues in FAMILY_CUES.items() if words & cues)
    return {"tokens": sorted(words)[:30], "families": families}


def action_families(name: str, args: str) -> set[str]:
    """`ivp:246-255`, retargeted at this registry's family names.

    RRRobot matched on shell fragments (`ha.sh`, `music-scrobble`) because its
    actions were subprocesses. Here a tool call carries its family on the
    registry, so the tool's own name is matched instead, and the `home_assistant`
    family still implies `music` for the same recorded reason ("ha.sh drives
    Music Assistant AND HA").
    """
    lowered = f"{name or ''} {args or ''}".lower()
    families: set[str] = set()
    if "home_assistant" in lowered or "home-assistant" in lowered:
        families |= {"music", "home_assistant"}
    if "roon" in lowered or "music" in lowered:
        families |= {"music"}
    return families


def is_superseded(record: dict[str, Any], recent_calls: list[dict[str, Any]]) -> bool:
    """`ivp:258-273`: the universal anti-double-action pre-filter."""
    ref = record.get("referent") or {}
    families = set(ref.get("families") or [])
    ptokens = set(ref.get("tokens") or [])
    for call in recent_calls or []:
        if families & action_families(str(call.get("name") or ""), str(call.get("args") or "")):
            return True
        if len(ptokens & tokens(str(call.get("args") or ""))) >= 2:
            return True
    return False


# ------------------------------------------------------------- the spool


def row_key(row: str) -> str:
    return f"{STATE_PREFIX}{row}"


def expired(record: dict[str, Any], now: float) -> bool:
    return now >= as_float(record.get("expires_at"), 0.0)


def spool(
    store: Any,
    *,
    now: float,
    shape: str,
    proposal_text: str,
    observation: str,
    run_id: str | None,
    retagged: bool = False,
) -> dict[str, Any]:
    """One slot per row (`ivp:339-348`): a keyed upsert IS "the freshest
    proposal of a row owns its one slot"."""
    row = ROW_OF.get(shape, "moment")
    ttl = float(ROWS[row]["ttl_s"] or 0.0)
    retag_ttl = ROWS[row].get("retag_ttl_s")
    if retagged and retag_ttl:
        # `ivp:353`: "a moment→reflective retag prices at 600 s".
        ttl = float(retag_ttl)
    record = {
        "id": f"p{int(now * 1000):x}",
        "row": row,
        "shape": shape,
        "retagged": bool(retagged),
        "proposal_text": truncate(proposal_text, 2000),
        "observation": truncate(observation, 1000),
        "referent": referent(observation, proposal_text),
        "run_id": run_id,
        "ts": now,
        "at": iso(now),
        "expires_at": now + ttl,
        "declines": 0,
    }
    write_state(store, row_key(row), record, writer=WRITER)
    return record


def read_spool(store: Any, now: float) -> dict[str, dict[str, Any]]:
    """Every unexpired row. An expired row is cleared as it is read."""
    out: dict[str, dict[str, Any]] = {}
    for row in ROWS:
        record = read_state(store, row_key(row))
        if not record or not record.get("proposal_text"):
            continue
        if expired(record, now):
            clear(store, row)
            continue
        out[row] = record
    return out


def clear(store: Any, row: str) -> None:
    write_state(store, row_key(row), {}, writer=WRITER)


def recent_tool_calls(store: Any, session_id: str, since: float, limit: int = 40) -> list[dict]:
    """`ivp:442-451`: the last forty shared-world calls inside the lookback."""
    try:
        rows = store.query("tool_calls", order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        from mind.common import epoch

        ts = epoch(row.get("ts"))
        if ts is not None and ts < since:
            continue
        args = row.get("arguments")
        out.append({"name": row.get("name"), "args": args if isinstance(args, str) else str(args)})
    return out


def pick(
    store: Any,
    now: float,
    *,
    session_id: str = "reachy",
    reflective_open: bool = True,
) -> dict[str, Any] | None:
    """`ivp:453-479`: TTL, dedup, then the gate-aware pick, ritual first.

    "A blocked reflection stays pending and does not block a moment."
    """
    spooled = read_spool(store, now)
    for row in ROW_PRIORITY:
        record = spooled.get(row)
        if record is None:
            continue
        lookback = ROWS[row]["dedup_lookback_s"]
        if lookback != 0.0:
            since = now - float(lookback) if lookback else as_float(record.get("ts"), now)
            if is_superseded(record, recent_tool_calls(store, session_id, since)):
                log.info("proposal %s superseded by a foreground action", record.get("id"))
                clear(store, row)
                continue
        if row == "reflective" and not reflective_open:
            continue  # stays pending -- waits for its opening
        shape = str(record.get("shape") or DEFAULT_SHAPE)
        block = RENDER_HEADER + "\n" + str(record.get("proposal_text") or "")
        observation = str(record.get("observation") or "").strip()
        if observation:
            block += f"\n(it came from: {observation})"
        return {
            "block": block,
            "directive": DIRECTIVES.get(shape, IV_PROPOSAL_DIRECTIVE),
            "id": record.get("id"),
            "row": row,
            "shape": shape,
            "run": record.get("run_id"),
        }
    return None


def respool_or_consume(store: Any, row: str, *, spoke: bool) -> str:
    """`ivp:482-503`: FINAL always consumes; a SILENT reflective re-spools once.

    Returns what happened, for the ledger row and the tests.
    """
    if spoke or row != "reflective":
        clear(store, row)
        return "consumed"
    record = read_state(store, row_key(row))
    if not record:
        return "gone"
    declines = as_int(record.get("declines")) + 1
    if declines >= RESPOOL_MAX_DECLINES:
        clear(store, row)
        return "declined-out"
    record["declines"] = declines
    # The original `expires_at` is kept: the TTL still bounds it.
    write_state(store, row_key(row), record, writer=WRITER)
    return f"respooled({declines})"


# --------------------------------------------------------- the two runs


def attribute_turn(row: Mapping[str, Any], text: str) -> tuple[str, str]:
    """Who said this row, and the text to show for it. ONE OWNER, TWO READERS.

    **`who` WAS HARDCODED "Ryan" FOR EVERY `role='user'` ROW**, and the
    proactive submitter writes one of those for the robot's own impulse -- so
    without this the inner voice is shown the robot's own directive as
    something Ryan said, and reasons about his evening from a sentence he never
    spoke (task 137 E2). Task 163 widened it from one robot path to all FOUR;
    the other three had been reaching the `else` and reading as Ryan.

    Extracted by task 214 because the ended-trigger pass needs the same
    attribution with stamps and a different bound. A second copy of this
    mapping is the two-spellings fault on the one piece of logic in this file
    whose failure mode is putting words in his mouth -- and it has already been
    got wrong twice, which is why it is a function and not a convention.
    """
    role = row.get("role")
    robot = ROBOT_GROUNDING.get(str(row.get("source") or "")) if role == "user" else None
    if robot is not None:
        who, marker = robot
        return who, (marker if marker is not None else text)
    #: BRIEF 957: ITS OWN REPLY IS SOMETHING IT SAID (`own_word.SAID_WHO`),
    #: never shown as what happened; each block that shows one says so once
    #: (`own_word.SAID_NOTE`).
    return ("Ryan" if role == "user" else own_word.SAID_WHO), text


def is_his_turn(row: Mapping[str, Any]) -> bool:
    """Is this `turns` row a turn OF HIS -- a person, on a channel we know?

    **NOT `attribute_turn`'s "Ryan", and the difference is the point** (task
    220). That function answers "whose words are these, for a model reading
    them", and its `else` branch labels every `role='user'` row we do not
    recognise as his, deliberately: the 442 historical internal rows and a
    person on an unrecognised channel both render under his name and 163 did
    not relabel them. This answers a narrower question -- may this row begin
    or end a conversation, and may it make a reflection worth taking -- and
    there NULL is not his, because NULL is also the inner life's own wake
    turn, which armed the faculty three times on the evening of 2026-10-17.

    `row_keys.HIS_TURN_SOURCES` is the one owner of the pair; this adds no
    second spelling, only the predicate.
    """
    from ..row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS

    return (row.get("role") == TURN_ROLE_HIS
            and str(row.get("source") or "") in HIS_TURN_SOURCES)


def grounding_block(store: Any, now: float, session_id: str = "reachy") -> str:
    """`ivp:513-538`: what the actuator just said, and the actions it took."""
    lines: list[str] = []
    try:
        rows = store.query(
            "turns", where={"session_id": session_id}, order="id desc", limit=GROUNDING_TURNS
        )
    except Exception:  # noqa: BLE001
        rows = []
    for row in reversed(rows):
        text = str(row.get("text") or "").strip().replace("\n", " ")
        role = row.get("role")
        if role not in ("user", "assistant") or not text:
            continue
        #: TASK 137 E2. **`who` WAS HARDCODED "Ryan" FOR EVERY `role='user'` ROW**,
        #: and the proactive submitter writes one of those for the robot's own
        #: impulse -- so without this the inner voice would be shown the robot's own
        #: directive as something Ryan had said, and would reason about his evening
        #: from a sentence he never spoke. The second of the two render sites, and
        #: the one with no test of its own before this task.
        who, text = attribute_turn(row, text)
        lines.append(f"- {who}: {text[:GROUNDING_CHARS]}")
    for call in recent_tool_calls(store, session_id, now - GROUNDING_WINDOW_S, GROUNDING_CALLS):
        name, args = str(call.get("name") or ""), str(call.get("args") or "")[:80]
        if action_families(name, args):
            lines.append(f"- you DID: {name} {args}".rstrip())
    if not lines:
        return ""
    shown = lines[-(GROUNDING_TURNS + 6):]
    return "\n".join([GROUNDING_HEADER, *_said_note(shown), *shown])


def _said_note(lines: list[str]) -> list[str]:
    """BRIEF 957: `own_word.SAID_NOTE` once, when a line of its own is shown."""
    return [own_word.SAID_NOTE] if any(f"{own_word.SAID_WHO}:" in ln for ln in lines) else []


# ------------------------------------- task 214: the conversation, for a pass

#: THE SPAN'S OWN SHAPE, because `scene.conversation` HAS NO SPAN.
#:
#: Brief 214 step 2 asks for the exchange "bounded by the scene's own
#: conversation span (its start and `ended` stamps from `scene.conversation`)".
#: Measured in the tree: `scene.conversation_block` returns exactly seven keys
#: and `rows.SCENE_CONVERSATION_KEYS` declares the same set -- `state`,
#: `ended`, `runs_in_flight`, `speaking`, `onset_busy`,
#: `since_last_turn_end_s`, `muted`. **`ended` is a BOOLEAN and there is no
#: start field at all**, and the scene is a state row rewritten every tick, so
#: no history of a conversation's beginning exists anywhere.
#:
#: So the span is derived from the TURNS, which is still a span and not the
#: fixed count the brief rules out: walk back from the newest turn while the
#: gap to the previous one stays under `CONVERSATION_GAP_S`, and stop at the
#: first larger gap. A three-turn exchange renders three lines; a long one
#: renders up to the ceiling. The bound is the conversation's own shape.
#:
#: 300 s, and the number is argued rather than picked: `conversation_ended`
#: treats the conversation as over once `since_last_turn_end_s` passes its own
#: threshold, so a gap larger than that is by the scene's own definition a
#: different conversation. Erring LONG would pull in an earlier exchange and
#: show the model a conversation he did not just have, which is the failure
#: this task exists to stop, in the other direction.
CONVERSATION_GAP_S = 300.0

#: `GROUNDING_TURNS` AS A CEILING, which is the role brief 214 allows it ("the
#: old shape and a ceiling at most"). It bounds the block's tokens; the SPAN
#: bounds its meaning. Both, because a two-hour conversation inside one gap is
#: a real shape and the pass's prompt is not the place to discover it.
CONVERSATION_HEAD = "## The conversation that just ended"


def conversation_lines(
    store: Any, *, now: float, tz: Any, anchor: float | None = None,
    session_id: str = "reachy",
    gap_s: float = CONVERSATION_GAP_S, ceiling: int = GROUNDING_TURNS,
    turn_ids: bool = False, heard: bool = False,
) -> list[tuple[str, str, str]]:
    """`(stamp, who, text)` for the turns of the exchange that just ended.

    BRIEF 440: `turn_ids` prefixes each of HIS turns (`is_his_turn`) with
    `[turn <id>]`, so a RESOLVE can cite the turn he answered in. Off by
    default, and every caller that does not ask keeps its lines byte for byte.

    Newest-first out of the store, walked back by GAP, returned oldest-first so
    the block reads in the order it was said. Attribution is
    `attribute_turn`'s, never respelled here.

    `tz` is a **tzinfo**, never a zone name (task 110 B.5), and the stamp goes
    through task 211's one renderer so a recalled line and the `## Now` line
    beside it cannot disagree about the time of day -- which is the half of
    Ryan's report this block would otherwise reproduce.

    **`anchor` BOUNDS THE SPAN AT ITS NEWEST END**, and without it this
    function would hand the pass whatever the last conversation was, however
    old: the walk below finds a span's START and nothing in it asks whether
    that span is the one the scene says just ended. The anchor is the
    caller's instant for the ending (`conversation_block` passes the scene's
    derived `ended_at`), and a newest turn more than `gap_s` before it means
    this is a DIFFERENT conversation -- so nothing renders, which is the
    honest answer and not an empty one. It defaults to `now` only because a
    caller with no scene has nothing better; `now` is the WEAKER bound,
    because a pass that fires late would then lose the exchange it is about,
    which is the whole defect of task 214.
    """
    from ..context.stamps import render_stamp

    span = conversation_rows(store, now=now, anchor=anchor, session_id=session_id,
                             gap_s=gap_s, ceiling=ceiling)
    out: list[tuple[str, str, str]] = []
    for at, row in span:
        text = str(row.get("text") or "").strip().replace("\n", " ")
        if row.get("role") not in ("user", "assistant") or not text:
            continue
        who, text = attribute_turn(row, text)
        text = text[:GROUNDING_CHARS]
        #: BRIEF 697 B (6): HIS SPOKEN WORDS CARRY THE MACHINE-HEARD MARK
        #: where a minting faculty is shown them (`heard`, the inner life's
        #: ended pass), before his words; off by default, so every other
        #: caller is byte for byte.
        mark = heard_mark(row.get("source")) if heard and is_his_turn(row) else ""
        if mark:
            text = f"{mark} {text}"
        if turn_ids and is_his_turn(row):
            text = f"[turn {row.get('id')}] {text}"
        out.append((render_stamp(at, tz), who, text))
    out.reverse()
    return out


def conversation_rows(
    store: Any, *, now: float, anchor: float | None = None,
    session_id: str = "reachy",
    gap_s: float = CONVERSATION_GAP_S, ceiling: int = GROUNDING_TURNS,
) -> list[tuple[float, Mapping[str, Any]]]:
    """`(epoch, row)` for the turns of the exchange that just ended, NEWEST FIRST.

    **THE SPAN WALK, EXTRACTED BY TASK 220** so a second reader can ask a
    question about the same rows without a second walk. `conversation_lines`
    renders them; `InnerLife._his_turn_in_the_conversation` asks whether any of
    them is his, which is the brake gx10-1's reading asked for after a pass was
    handed a two-turn "conversation" that was the robot talking to itself.
    Extracted rather than re-derived: two walks over one span is the
    two-spellings fault on the bound this whole task is about.

    THE ROLE AND TEXT FILTERS STAY IN THE RENDERER, deliberately. The gap is
    measured between CONSECUTIVE rows of any shape, so a row this block does
    not render still bounds the span -- which is the behaviour before the
    extraction and is what makes the span the conversation's and not the
    renderable lines'.
    """
    try:
        rows = store.query("turns", where={"session_id": session_id},
                           order="id desc", limit=max(1, int(ceiling)))
    except Exception:  # noqa: BLE001 - a missing block never costs the pass
        log.warning("deliver: the conversation could not be read", exc_info=True)
        return []

    out: list[tuple[float, Mapping[str, Any]]] = []
    previous: float | None = None
    at_anchor = float(now if anchor is None else anchor)
    for row in rows:
        at = _turn_epoch(row)
        if at is None:
            continue
        if previous is None and (at_anchor - at) > float(gap_s):
            #: THE NEWEST TURN IS NOT THIS CONVERSATION'S. Returning the
            #: previous exchange here would show the model a conversation it
            #: did not just have, which is this task's own failure in the
            #: other direction.
            return []
        #: THE GAP IS MEASURED BETWEEN CONSECUTIVE TURNS, not from `now`.
        #: From `now` it would be a window, and a window is a count wearing a
        #: clock: a pass that fires late would lose the start of the very
        #: conversation it is about.
        if previous is not None and (previous - at) > float(gap_s):
            break
        previous = at
        out.append((at, row))
    return out


def _turn_epoch(row: Mapping[str, Any]) -> float | None:
    """A turn row's instant as an epoch, from the store's ISO `ts`."""
    import datetime as _dt

    raw = str(row.get("ts") or "").strip()
    if not raw:
        return None
    try:
        at = _dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=_dt.UTC)
    return at.timestamp()


def conversation_block(store: Any, *, now: float, tz: Any,
                       ended_at: float | None = None,
                       session_id: str = "reachy", turn_ids: bool = False,
                       heard: bool = False) -> str:
    """The exchange that just ended, for the ended-trigger pass. `""` if none.

    The head says WHEN it ended, computed once from `ended_at` and `now`, so
    the model is not left to work it out from stamps -- which is precisely what
    it did wrong (Ryan, 2026-10-17 01:27Z: "again convinced that there was no
    conversation"). `ended_at` is the caller's, derived from the scene row,
    because this function has no scene and a second reader of that row would
    be the two-spellings fault.
    """
    lines = conversation_lines(store, now=now, tz=tz, anchor=ended_at,
                               session_id=session_id, turn_ids=turn_ids, heard=heard)
    if not lines:
        return ""
    head = CONVERSATION_HEAD
    if ended_at is not None:
        minutes = max(0, int((float(now) - float(ended_at)) // 60))
        head = f"{head} ({'just now' if minutes < 1 else f'ended {minutes} min ago'})"
    rows = [f"- {stamp} {who}: {text}" for stamp, who, text in lines]
    return "\n".join([head, *_said_note(rows), *rows])


def observation_for(
    drive: str, impulse: str, *, heard: dict[str, Any] | None = None,
    curiosity: dict[str, Any] | None = None
) -> tuple[str, str]:
    """`IV:2322-2359`: the wake text, and the shape hint the carrier earns."""
    if curiosity and curiosity.get("question"):
        return (
            OBSERVATION_CURIOSITY.format(question=truncate(curiosity["question"], 120)),
            SHAPE_HINTS["curiosity"],
        )
    text = OBSERVATION_GENERIC.format(drive=drive, impulse=impulse)
    if heard and heard.get("text"):
        # `IV:2263-2270`: the tail is skipped inside a live conversation, which
        # is the caller's judgement; it passes `heard=None` then.
        text += OBSERVATION_GROUNDING.format(
            speaker=heard.get("speaker") or "someone", text=truncate(heard.get("text"), 90)
        )
    return text, SHAPE_HINTS.get(drive, DEFAULT_SHAPE)


@dataclass
class RunOutcome:
    """One awaited run: its terminal, its text, and how long it took."""

    run_id: str | None
    state: str
    text: str = ""
    admission: str = ""
    ms: int = 0
    #: BRIEF 654 (1): the terminal `runs` row's `completion_tokens`, so the
    #: pass can tell an output its token bound ended (`cut_line`). None when
    #: the row carried none.
    completion_tokens: int | None = None
    #: BRIEF 657 (3): the terminal row's `error`, which names a private pass
    #: that reached its token bound (`engine.TOKEN_BOUND_*`); "" for none.
    reason: str = ""


#: BRIEF 654 (1): A CUT-OFF THOUGHT IS NOT A QUESTION. Inner-life pass
#: r574dbf1f152d (gx10-1, 2026-11-20T01:20:53Z) ended at its 512-token bound
#: inside `WONDER Whether the recall tool's`, and that half line was minted as
#: a curiosity, researched, put on the agenda and raised to him six days
#: later. HOW A CUT IS KNOWN: the engine sends no finish reason on the run
#: (its delta types carry none, `RunEngine._paced`'s own rule), so the cut is
#: the finish reason seen from the token count -- the run's terminal
#: `completion_tokens` at or over the engine's `max_tokens` is a stop on the
#: bound, and the line the output ENDED INSIDE is its last non-blank line,
#: the one that was never closed by a newline the model chose to write.
#: That line mints nothing, whatever its kind.
CUT_DROP = "cut_line"


def was_cut(completion_tokens: Any, bound: Any) -> bool:
    """Did the output stop on its token bound? Pure."""
    try:
        made, cap = int(completion_tokens), int(bound)
    except (TypeError, ValueError):
        return False
    return cap > 0 and made >= cap


def cut_line(text: str) -> str:
    """The line an output ended inside: its last non-blank line. Pure."""
    lines = [ln for ln in str(text or "").rstrip().split("\n") if ln.strip()]
    return lines[-1].strip() if lines else ""


def without_cut_line(text: str) -> str:
    """The output with the line it ended inside taken off. Pure."""
    body = str(text or "").rstrip()
    head, _sep, _last = body.rpartition("\n")
    return head


async def await_terminal(
    store: Any, run_id: str, *, timeout_s: float, poll_s: float = TERMINAL_POLL_S
) -> RunOutcome:
    """Poll the `runs` rows for this run's terminal, then read what it said.

    The engine's own terminal is a frame on the session's clients, and this
    module is not a client of `reachy-iv`; the `runs` table is the durable
    record of the same event (contract, the `runs` row) and polling it needs no
    engine hook.

    BRIEF 490 (1): both reads go through `asyncio.to_thread`. The poll runs
    every `poll_s` for up to the whole wake or delivery timeout, beside the
    turn it is waiting on, so a read held by the store's lock held the loop.
    """
    started = time.monotonic()
    deadline = started + timeout_s
    state = "PENDING"
    made: int | None = None
    reason = ""
    while time.monotonic() < deadline:
        try:
            rows = await asyncio.to_thread(
                store.query, "runs", where={"run_id": run_id}, order="id desc", limit=1)
        except Exception:  # noqa: BLE001
            rows = []
        if rows:
            state = str(rows[0].get("state") or "PENDING")
            if state in TERMINALS:
                got = rows[0].get("completion_tokens")
                made = int(got) if isinstance(got, int) and not isinstance(got, bool) else None
                reason = str(rows[0].get("error") or "")
                break
        await asyncio.sleep(poll_s)
    text = ""
    try:
        said = await asyncio.to_thread(
            store.query,
            "turns", where={"run_id": run_id, "role": "assistant"}, order="id desc", limit=1
        )
        text = str((said[0] if said else {}).get("text") or "")
    except Exception:  # noqa: BLE001
        text = ""
    return RunOutcome(
        run_id=run_id, state=state, text=text, ms=int((time.monotonic() - started) * 1000),
        completion_tokens=made, reason=reason,
    )


def proposer_turn(
    store: Any,
    *,
    now: float,
    observation: str,
    session_id: str = PROPOSER_SESSION,
    grounding_session: str = "reachy",
) -> Any:
    """The `iv_proposal` turn: the frame and the grounding block on
    `system_context`, the observation as the text (5.3's message layout)."""
    from ..gateway import INNER_LIFE_WIRE_PRIORITY
    from ..turn.turns import Turn

    parts = [p for p in (grounding_block(store, now, grounding_session),
                         IV_PROPOSER_FRAME, WAKE_TOOL_DIRECTIVE) if p]
    # `read_only=True` is the one engine hook this part needed (module
    # docstring): the proposer's turn carries only the registry's read-only
    # tools -- camera look, web search, web fetch on this box.
    return Turn(
        text=observation,
        session_id=session_id,
        trigger=PROPOSER_TRIGGER,
        via=None,
        system_context="\n\n".join(parts),
        read_only=True,
        # TASK 44. The WIRE priority, not the admission one: this turn is
        # submitted at admission 40 (`loop.py:551`, higher-is-first, never
        # sent anywhere), and rode the engine's default of 0 to vLLM -- which
        # serves lower-first, so the robot's daydream competed with Ryan's
        # own voice on equal footing. 1 is the ambient lane `warm`,
        # `history_summary`, the appraiser and the `mind.*` faculties already
        # use. It is named HERE and not on the engine because the engine is
        # shared: its default is what Ryan's turn rides.
        # BRIEF 665: one lane further back, behind the warm of his prefix.
        wire_priority=INNER_LIFE_WIRE_PRIORITY,
    )


def deliver_turn(picked: dict[str, Any], *, session_id: str = "reachy") -> Any:
    """The `iv_proposal_deliver` turn: the render block and its shape directive."""
    from ..turn.turns import Turn

    return Turn(
        text=DELIVER_TEXT,
        session_id=session_id,
        trigger=DELIVER_TRIGGER,
        via=None,
        system_context=f"{picked['block']}\n\n{picked['directive']}",
        #: BRIEF 398: the marker and the shape directive are instructions; the
        #: block is the impulse, which is the thing TO say, and is not one.
        directives=(DELIVER_TEXT, str(picked.get("directive") or "")),
        # Task 20 Part B.5: `pick` carries the proposer's run id as `run`, and
        # this is the one place it is known at the moment the delivering turn is
        # built. Without it the writeback drain can never say "this turn spoke
        # that proposal" and every realization sits pending to its give-up.
        source_proposal_run=picked.get("run"),
    )


__all__ = [
    "COMMITTED",
    "DELIVER_TEXT",
    "DELIVER_TRIGGER",
    "DELIVER_TIMEOUT_S",
    "DIRECTIVES",
    "IV_PROPOSER_FRAME",
    "PROPOSER_SESSION",
    "PROPOSER_TRIGGER",
    "RESPOOL_MAX_DECLINES",
    "ROWS",
    "ROW_OF",
    "ROW_PRIORITY",
    "SHAPE_HINTS",
    "WAKE_TIMEOUT_S",
    "WAKE_TOOL_DIRECTIVE",
    "RunOutcome",
    "await_terminal",
    "clear",
    "deliver_turn",
    "expired",
    "grounding_block",
    "is_superseded",
    "observation_for",
    "parse_output",
    "parse_self_effect",
    "pick",
    "proposer_turn",
    "read_spool",
    "referent",
    "resolve_shape",
    #: TASK 310: re-exported, not re-defined. `STOP` and `tokens` moved to
    #: `mind/cooling.py` so the arm's dedup (which is `mind/`) and the spool's
    #: (which is here) share one signal; every existing reader spells
    #: `deliver.STOP` / `deliver.tokens` and still gets them.
    "STOP",
    "respool_or_consume",
    "row_key",
    "spool",
    "tokens",
]
