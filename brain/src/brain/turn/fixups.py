"""The STT name fixup: the mishearing is rewritten before anyone reads it.

Task 45, 2026-09-18. `docs/results/45-name-fixups.md` is the measurement this
exists for, and it is one number: in **3,324 real user turns over eleven days
the string "Reachy" appears ZERO times**, while "Richie" appears 44 times,
"Reggie" 8 and "Ricci" 7. The robot's own name has never once reached the
model. Worse, it is not a silent failure -- **30 assistant turns echo the
mishearing back**, so the robot has spent eleven days apologising for a
mistake it did not make.

The old app did this upstream, inside the STT service
(`RRRobot/cortex/app/substitutions.py:41-111`, list
`RRRobot/cortex/config/stt_substitutions.json`), so the brain and the console
never saw "Richie" at all. This brain has no STT substitution service, so the
rewrite happens at the brain's own voice ingest instead -- **once**, at the
submitter, before the gate stack, the model, the console and the ledger.

The rules are that file's, verbatim: `word_boundary: true` and
`case_insensitive: true` on every entry, which is `\\b` + `re.IGNORECASE`
here.

EIGHT RULES, OF TWO DIFFERENT KINDS
-----------------------------------

Seven of them correct a **mishearing of the robot's own name** and all seven
rewrite to `Reachy`. The eighth, `Sydney -> Sidney`, does not: it corrects the
**spelling of a person's name**, and the robot is not in it.

Ryan settled both halves on 2026-09-18, verbatim: *"All of the examples were
common transcription errors of the spoken 'Reachy', so acceptable that
'Reggie' is included. 'Sydney' to 'Sideny' was another preferred transcription
change, although not the robot's name."*

(He typed `Sideny`; the rule is `Sydney -> Sidney`, which is what
`RRRobot/cortex/config/stt_substitutions.json:33-34` actually carries and what
is written below. The typo is quoted, not propagated.)

**The eighth rule is not an odd one out and it is not a robot-name rule.** Two
things follow from that and a future reader must not undo either:

* it is carried, so do not delete it as a stray; and
* **it is NOT a wake name.** The table below is a MAPPING, and the wake set is
  derived from the entries whose replacement is `Reachy` -- so the exclusion
  is a fact of the data and not a second list to keep in sync. Adding "Sidney"
  to the wake set would have the robot answer to a guest's name, and the
  derivation makes that unreachable rather than merely discouraged.

EXACT STRINGS, NEVER FUZZY
--------------------------

Commit `cc0bd41` (2026-07-07) already priced the alternative and rejected it:
*"edit-distance scores 'reach'/'preachy' above the real mishearings, so it
would false-wake and miss"*. Every rule here is a literal alternative in one
word-boundary alternation. `preachy`, `reach`, `enriched Richies` and
`Ricciardo` must not match, and `test_fixups.py` proves each of them beside a
case that does.
"""

from __future__ import annotations

import dataclasses
import re

from mind.robot_name import CANONICAL_NAME, FORMER_NAME, MISHEARD_AS_FORMER

#: BRIEF 971 (decision 416): the robot is Runa (`CANONICAL_NAME`) and was
#: Reachy (`FORMER_NAME`). Both are written once, in `mind.robot_name` (the
#: mind imports nothing from the brain), and re-exported here. The seven
#: mishearings are of the spoken FORMER name, so they keep rewriting to it;
#: the wake set below carries both names and every mishearing.

#: **THE WHOLE LIST, AND THE ONLY COPY OF IT.** All eight rows of
#: `RRRobot/cortex/config/stt_substitutions.json:1-51`, in that file's order,
#: `from -> to`, verbatim. ONE PER LINE, so removing any single rule is a
#: one-line deletion.
#:
#: **It is a mapping and not a list, and that is load-bearing.** The wake set
#: is derived below from the entries whose replacement IS the robot's name, so
#: `Sydney -> Sidney` is excluded from it *by what it does* rather than by a
#: second list somebody has to remember to keep in sync -- which would be the
#: same shape as the three copies this task collapsed, one level up. A ninth
#: rule added here cannot accidentally teach the robot a new name: if the
#: replacement is not `Reachy`, it is not a wake name, automatically.
#:
#: `Richie` and `Reggie` are ordinary given names and `Ricci` is a real
#: surname, so a blanket rewrite could in principle make a guest called Richie
#: unnameable in the transcript. **That question was put to Ryan and he closed
#: it**: *"All of the examples were common transcription errors of the spoken
#: 'Reachy', so acceptable that 'Reggie' is included."* All seven stay, and
#: there is deliberately NO flag or switch guarding them -- scaffolding for a
#: decision already made is just a second thing to read.
#: `brain/src/brain/tools/reserved_names.py:196-206` is where the same trade
#: is priced for enrolment, and it takes the other side on purpose: there a
#: real Richie "pays one extra sentence" and is then believed.
#:
#: BRIEF 971: the seven heard words are `mind.robot_name.MISHEARD_AS_FORMER`
#: (one per line there, in the file's order); the mind's address words read
#: them too, so they are written once, there. Sydney follows them here.
FIXUPS: dict[str, str] = {
    **{heard: FORMER_NAME for heard in MISHEARD_AS_FORMER},
    # THE ODD ONE OUT, AND IT IS MEANT TO BE HERE. This one does not correct a
    # mishearing of the robot -- it corrects the spelling of a PERSON's name,
    # and the robot is not in it. Ryan, 2026-09-18: *"'Sydney' to 'Sideny' was
    # another preferred transcription change, although not the robot's name."*
    # (He typed `Sideny`; the rule is `Sydney -> Sidney`, which is what the old
    # file at `:33-34` carries. The typo is quoted, not propagated.) Do not
    # tidy it away as a stray, and do not read it as a robot-name rule: the
    # derivation below is what keeps the difference true.
    "Sydney": "Sidney",
}

#: The entries whose replacement is the robot's own name -- DERIVED, never
#: maintained. This is what `gates.SEEDED_WAKE_ALIASES` and
#: `enrolment_wake.ROBOT_NAMES` read, and it is why nothing that rewrites to a
#: person can reach `GateConfig.all_names` and have the robot answer to a
#: guest's name.
MISHEARD_AS_REACHY: tuple[str, ...] = tuple(
    heard for heard, written in FIXUPS.items() if written == FORMER_NAME
)

#: The wake vocabulary this table implies: the robot's name, its former name
#: (971: it still answers to it) and every mishearing of that, and nothing
#: else. `gates.py` keeps its own split between canonical names and aliases;
#: this is the set that split must add up to.
WAKE_NAMES: tuple[str, ...] = (CANONICAL_NAME, FORMER_NAME, *MISHEARD_AS_REACHY)

#: One word-boundary, case-insensitive alternation over all eight rules, built
#: once. `re.escape` because the rule strings are data, not pattern source.
#: `heard.lower() -> written`. `case_insensitive: true` was on every row of
#: the old file, so the match is folded and the table has to be too.
_WRITTEN_FOR: dict[str, str] = {h.lower(): w for h, w in FIXUPS.items()}

_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(heard) for heard in FIXUPS) + r")\b",
    re.IGNORECASE,
)


def _match_case(heard: str, canonical: str) -> str:
    """`canonical` wearing the case pattern of the text that was matched.

    The old rules were `case_insensitive: true` with a single fixed `to`
    string, so this is the one place the port is not byte-for-byte: a shouted
    "RICHIE!" becoming a demure "Reachy" reads as a second transcription error
    to whoever is looking at the console. Three patterns are preserved --
    lower, UPPER (two letters or more, so a one-letter token is not "shouted")
    and Title -- and anything else (`RiChIe`) takes the canonical spelling,
    because there is no case pattern there to keep.
    """
    if heard.islower():
        return canonical.lower()
    if heard.isupper() and len(heard) > 1:
        return canonical.upper()
    if heard[:1].isupper() and heard[1:].islower():
        return canonical[:1].upper() + canonical[1:].lower()
    return canonical


def _written_for_match(match: re.Match[str]) -> str:
    heard = match.group(0)
    return _match_case(heard, _WRITTEN_FOR[heard.lower()])


# ---------------------------------------------------------------------------
# TASK 116: THE CONSOLE'S RULES, beside the eight above and never instead of
# them. `PUT /api/stt/substitutions` has stored a table in
# `state.stt_substitutions` since task 13 and nothing read it (the route's own
# note said "this brain has no STT substitution service", written before this
# module existed). They are applied HERE, in the same one call at ingest,
# AFTER the built-ins, with the built-ins' semantics exactly: a literal whole
# word or phrase, any case, the replacement wearing the case it was heard in.
#
# Three things a console rule cannot do, each refused at compile time:
#   * be a pattern -- the heard side is words (letters, digits, apostrophes,
#     hyphens and single spaces), never regex source, because `cc0bd41`
#     priced fuzzy matching and rejected it;
#   * shadow a built-in (`Richie` is Ryan's ruled table's; editing it is a
#     code change with his words beside it, not a console row);
#   * break idempotence -- no replacement may contain any rule's heard word,
#     so applying the whole set twice changes nothing, as `fix_turn` promises.
#
# And one thing it does not do: a console rule is NOT a wake name. `WAKE_NAMES`
# is derived from `FIXUPS` alone. A console rule whose replacement is "Reachy"
# puts the wake word into the text, which the gates then read like any other
# "Reachy" -- that is the rule working, and it is said on the console page.
# ---------------------------------------------------------------------------

#: At most this many console rules, and this long a side. A house's
#: mishearings are a handful; a thousand-rule table is a mistake being made.
CONSOLE_RULES_MAX = 64
CONSOLE_SIDE_MAX = 40

_WORDS_RE = re.compile(r"[^\W_][\w'\-]*(?: [^\W_][\w'\-]*)*")


@dataclasses.dataclass(frozen=True)
class _Compiled:
    rules: tuple[tuple[str, str], ...] = ()
    written_for: tuple[tuple[str, str], ...] = ()
    pattern: re.Pattern[str] | None = None


_console = _Compiled()


def compile_console_rules(rules: object) -> _Compiled:
    """Validate `[[heard, written], ...]` and build its one alternation.

    Raises `ValueError` with the reason, which the console route returns as a
    422 before anything is stored.
    """
    if not isinstance(rules, (list, tuple)):
        raise ValueError("the rules are a list of [heard, written] pairs")
    if len(rules) > CONSOLE_RULES_MAX:
        raise ValueError(f"at most {CONSOLE_RULES_MAX} rules")
    builtin = {h.lower() for h in FIXUPS}
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for i, rule in enumerate(rules):
        if not (isinstance(rule, (list, tuple)) and len(rule) == 2
                and all(isinstance(x, str) for x in rule)):
            raise ValueError(f"rule {i} is not a [heard, written] pair of strings")
        heard_s = " ".join(rule[0].split())
        written = " ".join(rule[1].split())
        for side, value in (("heard", heard_s), ("written", written)):
            if not value or len(value) > CONSOLE_SIDE_MAX or not _WORDS_RE.fullmatch(value):
                raise ValueError(
                    f"rule {i}: {side} {value!r} must be 1 to {CONSOLE_SIDE_MAX} "
                    "characters of words (letters, digits, apostrophes, hyphens, "
                    "single spaces), never a pattern")
        key = heard_s.lower()
        if key in builtin:
            raise ValueError(f"rule {i}: {heard_s!r} is one of the built-in rules")
        if key in seen:
            raise ValueError(f"rule {i}: {heard_s!r} appears twice")
        seen.add(key)
        pairs.append((heard_s, written))
    every_heard = [h for h, _w in pairs] + list(FIXUPS)
    if pairs:
        probe = re.compile(
            r"\b(?:" + "|".join(re.escape(h) for h in every_heard) + r")\b", re.IGNORECASE)
        for i, (_h, written) in enumerate(pairs):
            if probe.search(written):
                raise ValueError(
                    f"rule {i}: the replacement {written!r} contains a heard word, so "
                    "applying the rules twice would change the text again")
    if not pairs:
        return _Compiled()
    # Longest first, so "Rich Ard" wins over "Rich" when both are rules.
    ordered = sorted(pairs, key=lambda p: -len(p[0]))
    return _Compiled(
        rules=tuple(pairs),
        written_for=tuple((h.lower(), w) for h, w in pairs),
        pattern=re.compile(
            r"\b(?:" + "|".join(re.escape(h) for h, _w in ordered) + r")\b", re.IGNORECASE),
    )


def set_console_rules(rules: object) -> tuple[tuple[str, str], ...]:
    """Validate and install the console's rules for this process. Returns them.

    A process-wide value, so a test that installs rules restores `[]` in its
    own fixture (CLAUDE.md: a singleton a test file touches is swapped and
    restored by that file). Raises `ValueError` and installs NOTHING on a bad
    table: the previous rules stay live.
    """
    global _console
    compiled = compile_console_rules(rules)
    _console = compiled
    return compiled.rules


def console_rules() -> tuple[tuple[str, str], ...]:
    """The console rules this process is applying now."""
    return _console.rules


def apply(text: str) -> str:
    """Every rule applied to `text`: the eight built-ins, then the console's.

    Whole words only, any case, and a no-op (the same object) when nothing
    matches -- which is 98.3% of turns (`docs/results/45-name-fixups.md`,
    "58 of 3,324 turns").
    """
    if not text:
        return text
    out = _PATTERN.sub(_written_for_match, text)
    extra = _console
    if extra.pattern is not None:
        table = dict(extra.written_for)
        out = extra.pattern.sub(
            lambda m: _match_case(m.group(0), table[m.group(0).lower()]), out)
    return out


def apply_only_at(text: str, spans: tuple[tuple[int, int], ...]) -> str:
    """`apply`, except a robot-name rule rewrites only inside `spans`.

    BRIEF 671 (2): with nobody in view, a near-name ("Richie") is the robot's
    name only where it CALLS the robot; elsewhere it stays as heard. `spans`
    are offsets into `text` (the microphone's words). Every other rule --
    `Sydney -> Sidney` and the console's -- applies as `apply` does.
    """
    if not text:
        return text

    def one(match: re.Match[str]) -> str:
        written = _WRITTEN_FOR[match.group(0).lower()]
        if written == FORMER_NAME and not any(
                s <= match.start() and match.end() <= e for s, e in spans):
            return match.group(0)
        return _match_case(match.group(0), written)

    out = _PATTERN.sub(one, text)
    extra = _console
    if extra.pattern is not None:
        table = dict(extra.written_for)
        out = extra.pattern.sub(
            lambda m: _match_case(m.group(0), table[m.group(0).lower()]), out)
    return out


@dataclasses.dataclass(frozen=True)
class Fixup:
    """What one ingest did: the text as heard, and the text as read."""

    text: str
    text_raw: str | None = None

    @property
    def changed(self) -> bool:
        return self.text_raw is not None


def heard(text: str) -> Fixup:
    """`text` as everything downstream should read it, plus the original.

    `text_raw` is None when nothing was rewritten, so a caller stores the
    original only on the turns that have one.
    """
    fixed = apply(text)
    return Fixup(text=fixed, text_raw=None if fixed == text else text)


def fix_turn(turn: object) -> bool:
    """Rewrite a `Turn` in place at ingest. True when it changed.

    **Called ONCE per turn, by the submitter, before `engine.submit`.** The
    three voice submitters are `body/server.py` (`chat.send`, the DEPLOYED
    path -- the Pi submits over `/robot` and the mic socket is `drive=0` --
    and `chat.overheard`) and `gateway_voice/session.py`'s driving socket.
    Not in the engine: a turn typed into the console is not a transcript, and
    a person who types "Richie" meant it.

    Idempotent, because no rule's `to` is any rule's `from`: applying it twice
    changes nothing. It is still applied once, so `text_raw` is the microphone's
    words and not an intermediate.

    Typed `object` and written defensively for the same reason `Turn.gate_outcome`
    is typed `Any`: this module is imported by `turn/gates.py` and must not
    import back out of it. Never raises -- a fixup that fails must cost the
    turn nothing.
    """
    try:
        result = heard(getattr(turn, "text", "") or "")
    except Exception:  # pragma: no cover - defensive; see docstring
        return False
    if result.text_raw is None:
        return False
    turn.text_raw = result.text_raw  # type: ignore[attr-defined]
    turn.text = result.text  # type: ignore[attr-defined]
    return True


__all__ = [
    "CANONICAL_NAME",
    "CONSOLE_RULES_MAX",
    "CONSOLE_SIDE_MAX",
    "compile_console_rules",
    "console_rules",
    "set_console_rules",
    "FIXUPS",
    "FORMER_NAME",
    "MISHEARD_AS_REACHY",
    "WAKE_NAMES",
    "Fixup",
    "apply",
    "apply_only_at",
    "fix_turn",
    "heard",
]
