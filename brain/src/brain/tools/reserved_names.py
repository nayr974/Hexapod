"""Names `enrol_face` will not take from one hearing, and why each one is listed.

Task 33 E.1.3, closing the hole `bb7cf7c` pinned. At 20:23:52Z on 2026-09-12 the
model read the room block, saw the person keyed `anon:450ed9`, and called::

    enrol_face({"name": "anon"})
    enrol_face({"name": "anon", "confirmed": true})

**Nothing refused it.** Not `NAME_RE` -- `anon` is four letters starting with a
letter, exactly as name-shaped as `Ryan`. Not `enrolment_wake.is_robot_name`,
whose set is the robot's own names. Not the tool's own filter, which had none.
The only thing that stopped a permanent `label: "anon"` was `_confirm`'s
same-run rule, and that held by luck: the model happened to make both calls on
one turn. On two turns -- the ordinary path, the one route 2 now drives by
itself -- the label is written, `arrival:anon` fullmatches `presence.NAME_RE`,
and the robot greets a person by the name of not knowing them.

TWO LISTS, AND THEY DO NOT BEHAVE THE SAME
------------------------------------------

**`PLACEHOLDERS` is refused always.** No path accepts `anon`, no matter how many
times it is said. Nobody is called "anon"; insisting on it is not evidence, it
is the same mistake twice.

**`ROBOT_NAMES` is refused on the FIRST statement only.** `Reachy`, `Richie`,
`Reggie`, `Vg`, `Vee gee`, `Rich` -- the robot's own name and the ways this
house's speech-to-text mangles it. The refusal says *that sounds like my own
name; if it is yours, tell me again*, and **if the same person says the same
name again in the same session, the tool takes it** and the ordinary
confirmation follows from there. The ledger row says it was accepted on
insistence.

That shape exists because **`Rich` and `Reggie` are real human given names.** A
flat list would mean a man called Rich could never be enrolled by voice. This
costs him one extra sentence, and costs a mis-hearing everything -- **nobody
insists on a mishearing.** The speech-to-text that wrote "Rich" for "Reachy" on
2026-09-11 will not write it twice on purpose; a person whose name it is will.

The two reasons are two strings (`REASON_FINAL`, `REASON_INSISTABLE`) and must
stay two: the placeholder refusal must not invite a restatement, because no
restatement of `anon` will ever be taken.

WHERE THIS IS CONSULTED, AND WHERE IT IS NOT
--------------------------------------------

`brain.tools.enrolment`, and nowhere else. `_name` applies the always-refused
list, before the feed is read and before any row is touched; `_propose` applies
the insistable list, where the **pid** is known, because "the same person said
it again" is a fact about a pid and not about a session.

That is deliberate: the offending call came from the MODEL straight to the tool
and never went near `enrolment_wake.clean_name`, so a filter living in route 2
would not have bitten it. Route 2's own calls go through `engine.py`'s registry
dispatch into the same executor (`_call_enrol_face` -> `tools.call("enrol_face",
...)`), so they are covered by this one gate without route 2 knowing it exists.

HOW TO ADD A WORD
-----------------

One line in `PLACEHOLDERS`, the reason beside it::

    Refusal("nameless", "it is a word for having no name, not a name"),

That is the whole change -- no regex to edit, no second place to update. The
reason is not decoration: it is interpolated into what the model is told to say
out loud, so it has to be a clause that finishes "I cannot register that
because ...". Add a `cost=` when refusing the word takes something real from
somebody (see `Rich`), and the cost is then in the file where the next person to
read the list will see it. A word that belongs on the insistable list goes in
`ROBOT_NAMES` instead, which is the same one-line shape.
"""

from __future__ import annotations

import dataclasses
import re

from mind.robot_name import CANONICAL_NAME, FORMER_NAME

#: Everything that is not a letter or a digit, removed before comparing. So
#: "Vee gee", "Vee-gee" and "veegee" are one entry and not three, "Anon." is
#: `anon`, "A." is a single letter -- and "Rich" then "rich." is the SAME name
#: said twice, which is what the insistence rule turns on. Casefolded after,
#: hence case-insensitive: the 20:23:52Z call said "anon" and a capitalised
#: "Anon" is the same word.
_STRIP_RE = re.compile(r"[^0-9A-Za-z]+")


def squeeze(name: str) -> str:
    """`"Vee gee"` -> `"veegee"`. Punctuation stripped, casefolded.

    **This is the identity the insistence memory is keyed on**, so that saying
    "Rich" and then "rich." counts as insisting and saying "Rich" and then
    "Reggie" does not.
    """
    return _STRIP_RE.sub("", name or "").casefold()


@dataclasses.dataclass(frozen=True)
class Refusal:
    """One reason a name is refused, in the words the model will speak.

    `because` finishes the sentence "I cannot register that because ...".

    `insistable` is the whole difference between the two lists: False means no
    restatement will ever be taken, True means a second statement of the same
    name by the same person in the same session is accepted.

    `cost` is what listing this word takes away from somebody, empty when it
    takes nothing -- nobody is called "anon", somebody is called "Rich".
    """

    word: str
    because: str
    cost: str = ""
    rule: str = "placeholder"
    insistable: bool = False

    def message(self, name: str) -> str:
        template = REASON_INSISTABLE if self.insistable else REASON_FINAL
        return template.format(name=name, because=self.because)


#: The always-refused reason. **It must not invite a restatement**, because no
#: restatement of a placeholder is ever taken: a model told to try again would
#: try again, be refused again, and spend the conversation on it.
REASON_FINAL = (
    '"{name}" is not a name I can register: {because}. Say that out loud -- that '
    'you cannot write "{name}" down, and why -- and ask them for the name they '
    'actually want kept. Do not call this again with "{name}": it will not be '
    "taken, however many times it is said."
)

#: The first-statement reason for the robot's own names. **This string is what
#: makes the list safe to keep.** It does not merely refuse: it names the word,
#: gives the reason, and asks the person to say it again -- which is what turns
#: a wrong refusal ("Rich", from a man called Rich) into one extra sentence
#: instead of a name that quietly never got written down. Keep the "tell me
#: again" clause if this is ever reworded; the acceptance path depends on the
#: person having been asked.
REASON_INSISTABLE = (
    '"{name}" sounds like my own name -- {because} -- so I will not write it down '
    "from one hearing. Say so out loud: that it sounds like my own name and you "
    'cannot be sure, and ask them to tell you again if "{name}" really is theirs. '
    'If they say it a second time, call this again with "{name}" and I will take it.'
)

#: Words that are about not knowing who somebody is: the gallery's own
#: vocabulary, and the words a model reaches for when it has a face and no name.
#: **Refused always.** Add a word here with its reason; that is the whole change.
PLACEHOLDERS: tuple[Refusal, ...] = (
    Refusal("anon", "it is perception's own word for a face it has not identified"),
    Refusal("anonymous", "it means nobody in particular, which is the opposite of a name"),
    Refusal("unknown", "it is what I say when I do not know who someone is"),
    Refusal("stranger", "it describes how well I know them, not what they are called"),
    Refusal("person", "it is what they are, not who they are"),
    Refusal("someone", "it is a word for not having been told"),
    Refusal("somebody", "it is a word for not having been told"),
    Refusal("nobody", "it is a word for there being no one there"),
    Refusal("user", "it is a role in a machine and nobody is called it"),
    # COST: "Guest" is a real nickname, and a hotel would refuse it wrongly
    # every day. Refused anyway, and refused ALWAYS: here it is the word a model
    # reaches for when it has a visitor and no name, which is the failure
    # itself. If this ever bites a real Guest, the word moves to ROBOT_NAMES'
    # insistable shape rather than coming off the list.
    Refusal("guest", "it describes why they are here, not what they are called",
            cost="'Guest' is somebody's nickname; listing it refuses them, with no "
                 "way to insist."),
    Refusal("human", "it is a species and not a name"),
    Refusal("visitor", "it describes why they are here, not what they are called"),
    # COST: "Friend" is a real nickname and a real form of address. Refused
    # because the model uses it as a placeholder for a person it likes and
    # cannot name, and a permanent label "friend" is a face learned under a
    # feeling. Same escape hatch as "guest" if it ever bites.
    Refusal("friend", "it is how I feel about them, not what they are called",
            cost="'Friend' is somebody's nickname; listing it refuses them, with no "
                 "way to insist."),
)

#: The robot's own names and the ways this house's speech-to-text mishears them.
#: `Reachy` is the wake word; `Richie` is 2026-09-11's mishearing, the night the
#: robot heard its own name as "Rich"; `Vg`/`Vee gee` is what the inner voice's
#: run wrote against pid 450ed9 on 2026-09-12 before the cross-session rule
#: existed. A superset of `brain.turn.enrolment_wake.ROBOT_NAMES`, duplicated
#: rather than imported for the reason `enrolment.NAME_RE` is duplicated -- the
#: tools package does not pull in the turn machinery -- and pinned to it by a
#: test.
#:
#: **REFUSED ONCE, THEN TAKEN.** `Rich` and `Reggie` are ordinary human given
#: names, and a flat refusal would mean a man called Rich could never be
#: enrolled by voice at all. So the first statement is refused with
#: `REASON_INSISTABLE`, the refusal is remembered against that pid for this
#: session, and the same name from the same person again is accepted. The cost
#: to a real Rich is one sentence. The cost to a mishearing is total, because a
#: mishearing does not insist.
#:
#: BRIEF 971 (decision 416): the robot is Runa, renamed from Reachy; both are
#: refused once (`mind.robot_name`, the one place either is written).
ROBOT_NAMES: tuple[Refusal, ...] = (
    Refusal(CANONICAL_NAME, "that is my own name", rule="robot-name", insistable=True,
            cost=f"'{CANONICAL_NAME}' is a real given name: a real {CANONICAL_NAME} pays one "
                 "extra sentence before I will write it down."),
    Refusal(FORMER_NAME, "that was my own name until I was renamed", rule="robot-name",
            insistable=True),
    Refusal("Richie", "that is how my own name comes out when it is misheard",
            rule="robot-name", insistable=True,
            cost="'Richie' is a real given name: a real Richie pays one extra "
                 "sentence before I will write it down."),
    Refusal("Reggie", "that is one of my own names", rule="robot-name", insistable=True,
            cost="'Reggie' is a real given name: a real Reggie pays one extra "
                 "sentence before I will write it down."),
    Refusal("Rich", "that is how my own name came out on the night it was misheard",
            rule="robot-name", insistable=True,
            cost="'Rich' is a real given name. THE COST OF THIS LIST, in one word: "
                 "a man called Rich is refused the first time he says it, and told "
                 "why, and taken the second time. One sentence, spoken, not silent."),
    Refusal("Vg", "that is my own name as the speech-to-text writes it",
            rule="robot-name", insistable=True),
    Refusal("Vee gee", "that is my own name as the speech-to-text writes it",
            rule="robot-name", insistable=True),
)

#: Anything starting with `anon` -- `anon`, `anon2`, `anon450ed9`, the gallery
#: key itself. A prefix and not a word, because `anon:<pid>` is the row this
#: label lands on and every spelling of it means the same thing. Never
#: insistable.
ANON_PREFIX = Refusal(
    "anon*", "it is the key I file a face under before I know whose it is",
    rule="anon-prefix",
)

#: One letter is an initial, a spelling attempt cut short, or the model filling
#: a required field. It is not enough of a name to greet somebody by, and saying
#: it twice does not make it one.
SINGLE_LETTER = Refusal(
    "<a single letter>",
    "one letter is an initial, not a name I can call someone by",
    rule="single-letter",
)

_BY_WORD: dict[str, Refusal] = {
    squeeze(entry.word): entry for entry in (*PLACEHOLDERS, *ROBOT_NAMES)
}


def refusal_for(name: str) -> Refusal | None:
    """The reason this name is refused, or None when it may be registered.

    Case-insensitive, punctuation-insensitive. Checked in the order the
    decision was written: the word lists, then the `anon` prefix, then the
    single-letter rule. The caller reads `.insistable` to know whether a second
    statement can get past it -- this function does not know about sessions,
    pids or how many times anything has been said.
    """
    squeezed = squeeze(name)
    if not squeezed:
        return None                      # `_name`'s own emptiness check owns this
    entry = _BY_WORD.get(squeezed)
    if entry is not None:
        return entry
    if squeezed.startswith("anon"):
        return ANON_PREFIX
    if len(squeezed) == 1:
        return SINGLE_LETTER
    return None


def final_refusal_for(name: str) -> Refusal | None:
    """The reason this name can never be registered, however often it is said.

    `refusal_for` minus the insistable words. This is the one `_name` applies,
    because it runs before the feed is read and knows no pid.
    """
    entry = refusal_for(name)
    return None if entry is None or entry.insistable else entry


def is_refused(name: str) -> bool:
    """True when `enrol_face` will not take this name from one hearing."""
    return refusal_for(name) is not None


def costs() -> tuple[tuple[str, str], ...]:
    """Every listed word that costs a real person something real.

    Here so the cost is queryable and not only a comment: a test asserts it is
    non-empty and that `Rich` is in it, so the day somebody removes `Rich` they
    remove the record of what it cost at the same time, on purpose.
    """
    return tuple((entry.word, entry.cost)
                 for entry in (*PLACEHOLDERS, *ROBOT_NAMES) if entry.cost)


__all__ = [
    "ANON_PREFIX",
    "PLACEHOLDERS",
    "REASON_FINAL",
    "REASON_INSISTABLE",
    "ROBOT_NAMES",
    "Refusal",
    "SINGLE_LETTER",
    "costs",
    "final_refusal_for",
    "is_refused",
    "refusal_for",
    "squeeze",
]
