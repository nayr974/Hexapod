"""BRIEF 476: outside a conversation the large model does the looking.

Decision 186 (Ryan, 2026-11-13): "the VLM doesn't seem accurate enough for the
subconcious ... Can we use the large model for image analysis when not in
conversation? Is there a way we can cancel / immediately bail on work if a
real live turn comes in in that case?"

THE SWITCH (`why_not_tier_a`): the scene's conversation state idle
(`social.scene.in_conversation`, the one reader of the scene row), no onset
busy, and the warm guard below not tripped. Perception's minute gist reads the
same three things through `perception.row_keys` (it cannot import this), so
both looks take one switch.

THE LOOK (`look`): one frame to TIER A at the ambient priority 1 under the
consumer tag `subconscious_look`, a plain account asked for ("cannot tell"
where it cannot, never a guessed name, object or action). Priority 1 on tier a
is what puts it in `ModelGateway._ambient`, so the turn path's
`abort_ambient` closes it; and the look's own onset watch calls the same
`abort_ambient` (consumer-scoped) the instant an onset reads busy, so the
call is closed on the voice onset itself and not on the turn's submit. A
cancelled look is `cancelled: onset` with the ms it ran and the ms from the
onset read to the call closing; it is dropped, never retried.

THE WARM GUARD (part 4: the look costs the turn nothing). A look must not
evict the warm prefix: the warm's cached-token count after a look equals the
count before. `note_look` keeps the periodic warm read before the first look
since the last check; `check_warm` takes the first warm after the look's end:
the same prompt with fewer cached tokens is an eviction, and trips a latch
(`state.mind.subconscious.look_guard.tripped`) that sends every look, the
brain's and the gist's, back to Tier B until the brain restarts (`rearm`). A
changed prompt (a re-seal, a realign) is not an eviction: the count is then a
different prompt's.

Why it is expected to hold (gx10-1, read 2026-11-13 20:3xZ, read-only): the
engine caches by block (1,600 tokens, `interface.py:915`) in a pool of
631,873 tokens; a 640 px look is under one block of its own and shares no
block with the warm (its own system prompt; the image's hash is part of the
block hash), so it can only take the least recently freed blocks at the head
of the free queue, and the warm's are re-touched every 120 s. Over the 41 h
before the read, 1,089 periodic warms kept `cached` at their prompt's block
floor except on the first warm after a re-seal, while 8,538 SEV clip
describes (priority 1, multimodal) and 5 camera looks went to the same
engine. The guard is what keeps that a measurement rather than a belief.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from mind.common import read_state, write_state
from mind.robot_name import NAMES_LOWER

from ..gateway import AmbientAborted, AmbientHeld, CompletionRequest
from ..gateway.gateway import AMBIENT_PRIORITY
from ..row_keys import (
    CANCELLED_ONSET,
    LOOK_CANCELLED,
    LOOK_GUARD_KEPT,
    LOOK_GUARD_STATE,
    LOOK_GUARD_TRIPPED,
    LOOK_MS,
    LOOK_OBJECTS,
    LOOK_OBJECTS_REFUSED,
    LOOK_TIER,
)
from ..turn import sampling as _sampling

log = logging.getLogger("brain.mind_loop.look")

WRITER = "brain.mind_loop"
#: The ambient registry's consumer tag: what `abort_ambient(consumer=)` and
#: `/health.gateway.ambient` name.
CONSUMER = "subconscious_look"
TIER = "a"
#: Ambient, so `_register_ambient` tracks it and the speech hold holds it.
PRIORITY = AMBIENT_PRIORITY
#: Nobody waits on it; the bound only keeps a wedged call from holding a pass.
DEADLINE_S = 20.0
#: BRIEF 702b (2): 160 bought "a few short sentences"; the same call now
#: also lists up to `MAX_LOOK_OBJECTS` names of one to three words (about five
#: tokens each with the separator), so the bound grows by that list's worth.
MAX_TOKENS = 200
#: BRIEF 721: sampled as DESCRIBING (`turn/sampling.py`, `TABLE`); no temperature of its own.
ONSET_POLL_S = 0.05
#: After `abort_ambient`, how long the closed call is given to unwind before
#: its task is cancelled outright.
CLOSE_GRACE_S = 0.5

#: BRIEF 613: "Two to four short sentences" was a count nothing keeps (the
#: look is bounded by `MAX_TOKENS` alone), so it is said as advice.
#: BRIEF 702b (2): THE SAME CALL NAMES THE THINGS. After the account, one
#: last line lists the objects in view worth knowing as names an object
#: detector can be given (`OBJECTS_PREFIX`), at most `MAX_LOOK_OBJECTS`
#: (clipped there by `split_objects`; brief 613's registry holds the two
#: equal). The names go to perception's trial tier and are only ever
#: PROPOSALS: the detector confirms or never promotes them.
MAX_LOOK_OBJECTS = 8
OBJECTS_PREFIX = "Objects:"
LOOK_SYSTEM = (
    "You are the eyes of a small robot on a desk. Say plainly what is in the "
    "image: who is there and what each person is doing, then the things in view. "
    "A few short sentences, no preamble. Where you cannot tell, say "
    "\"cannot tell\". Never guess: do not name a person, an object or an action "
    "you do not see, and never give anyone a name. "
    f"Then end with one line that starts \"{OBJECTS_PREFIX}\" and lists, "
    f"separated by semicolons, at most {MAX_LOOK_OBJECTS} things in view worth knowing, "
    "each as a name an object detector could be given: a plain noun, with one "
    "distinguishing word only where two things in view would share it "
    "(\"desk lamp; floor lamp\"). Never a person, a body part, an activity or the robot."
)
LOOK_QUESTION = "What is in this frame?"

#: Why a look did not go to Tier A.
OFF_CONVERSATION = "conversation"
OFF_ONSET = "onset"
OFF_GUARD = "warm_evicted"

#: `check_warm`'s verdicts.
KEPT = "kept"
EVICTED = "evicted"


# ------------------------------------------------------------- the switch


def guard_tripped(store: Any) -> bool:
    try:
        return bool((read_state(store, LOOK_GUARD_STATE) or {}).get(LOOK_GUARD_TRIPPED))
    except Exception:  # noqa: BLE001 - an unreadable guard is not a trip
        return False


def why_not_tier_a(store: Any, *, onset_busy: bool) -> str | None:
    """None when the look goes to Tier A; else the reason it does not."""
    if onset_busy:
        return OFF_ONSET
    from ..social import scene

    if scene.in_conversation(store):
        return OFF_CONVERSATION
    if guard_tripped(store):
        return OFF_GUARD
    return None


# --------------------------------------------------------------- the look


@dataclass
class Look:
    text: str = ""
    ok: bool = False
    cancelled: str | None = None
    ms: int = 0
    #: From the onset read to the call closed; None when not cancelled.
    close_ms: int | None = None
    error: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    #: BRIEF 702b (2): the validated names, and how many the boundary refused.
    objects: list[str] = field(default_factory=list)
    objects_refused: int = 0

    def row(self) -> dict[str, Any]:
        return {LOOK_TIER: TIER, LOOK_CANCELLED: self.cancelled, LOOK_MS: self.ms,
                "close_ms": self.close_ms, "ok": self.ok, "error": self.error,
                "text": self.text, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                LOOK_OBJECTS: list(self.objects), LOOK_OBJECTS_REFUSED: self.objects_refused}


# ---------------------------------------------------- BRIEF 702b: the names

#: The boundary's word lists. A name is refused when it is, or is about, a
#: PERSON, a BODY PART on its own (or someone's: "his hand"; "lamp arm" is an
#: object), an ACTIVITY, or THE ROBOT itself.
PERSON_WORDS = frozenset((
    "person people man men woman women boy girl child children kid kids baby guy "
    "lady someone somebody human user ryan he she him her they them me you i "
    "self myself yourself owner operator stranger visitor face").split())
BODY_WORDS = frozenset((
    "hand hands arm arms finger fingers head face hair eye eyes ear ears nose "
    "mouth lip lips leg legs foot feet knee shoulder shoulders neck chest back "
    "skin beard thumb wrist elbow body torso").split())
OWNERS = frozenset("his her their my your our someone's person's man's woman's left right".split())
ACTIVITY_WORDS = frozenset((
    "reading typing sitting standing talking walking working eating drinking "
    "sleeping looking watching playing writing listening speaking smiling "
    "holding using gaming cooking cleaning resting thinking waving pointing "
    "activity action motion movement gesture").split())
ROBOT_WORDS = frozenset((*"robot robots hexapod itself".split(), *NAMES_LOWER))
#: The longest name taken: a noun and one distinguishing word, with room for
#: a compound noun ("game controller").
MAX_NAME_WORDS = 3
MAX_NAME_CHARS = 40
_NAME_RE = re.compile(r"^[a-z][a-z0-9'\-]*(?: [a-z0-9][a-z0-9'\-]*)*$")


def valid_object_name(raw: Any) -> str | None:
    """A detector name, or None. The look's boundary (brief 702b (2)).

    A short noun phrase of lowercase ASCII words; never a person, a body part,
    an activity or the robot. Articles and a trailing full stop are dropped.
    """
    if not isinstance(raw, str):
        return None
    words = raw.strip().strip(".").lower().replace("_", " ").split()
    while words and words[0] in ("a", "an", "the", "some", "two", "three", "several"):
        words = words[1:]
    name = " ".join(words)
    if (not name or len(name) > MAX_NAME_CHARS or len(words) > MAX_NAME_WORDS
            or not _NAME_RE.match(name)):
        return None
    if any(w in PERSON_WORDS or w in ROBOT_WORDS or w in ACTIVITY_WORDS for w in words):
        return None
    if words[-1] in BODY_WORDS and (len(words) == 1 or words[0] in OWNERS):
        return None
    return name


def split_objects(text: str) -> tuple[str, list[str], int]:
    """The account without its `Objects:` line, the valid names (at most
    `MAX_LOOK_OBJECTS`, first-named first, no repeats), and how many refused."""
    lines = text.rstrip().splitlines()
    idx = None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip().lower().startswith(OBJECTS_PREFIX.lower()):
            idx = i
            break
    if idx is None:
        return text.strip(), [], 0
    listed = lines[idx].strip()[len(OBJECTS_PREFIX):]
    account = "\n".join(lines[:idx] + lines[idx + 1:]).strip()
    names: list[str] = []
    refused = 0
    for part in re.split(r"[;,]", listed):
        if not part.strip():
            continue
        name = valid_object_name(part)
        if name is None:
            refused += 1
        elif name not in names:
            names.append(name)
    return account, names[:MAX_LOOK_OBJECTS], refused


def messages(frame_url: str) -> list[dict[str, Any]]:
    return [{"role": "system", "content": LOOK_SYSTEM},
            {"role": "user", "content": [
                {"type": "text", "text": LOOK_QUESTION},
                {"type": "image_url", "image_url": {"url": frame_url}}]}]


async def _watch(onset: Callable[[], tuple[bool, int | None]]) -> float:
    """Returns the monotonic instant an onset read busy."""
    while True:
        await asyncio.sleep(ONSET_POLL_S)
        try:
            busy, _seq = onset()
        except Exception:  # noqa: BLE001 - an unread onset is not busy
            continue
        if busy:
            return time.monotonic()


async def look(gateway: Any, frame_url: str, *,
               onset: Callable[[], tuple[bool, int | None]],
               deadline_s: float = DEADLINE_S) -> Look:
    """One Tier A look at `frame_url`. Never raises (a caller's cancel aside)."""
    out = Look()
    req = CompletionRequest(tier=TIER, priority=PRIORITY, deadline_s=deadline_s,
                            messages=messages(frame_url), max_tokens=MAX_TOKENS,
                            **_sampling.request_kwargs(_sampling.DESCRIBING),
                            tags={"consumer": CONSUMER})
    t0 = time.monotonic()
    try:
        call = asyncio.ensure_future(gateway.complete(req))
    except Exception as exc:  # noqa: BLE001 - a gateway with no `complete`
        out.error = f"{type(exc).__name__}: {exc}"
        return out
    watch = asyncio.ensure_future(_watch(onset))
    try:
        done, _ = await asyncio.wait({call, watch}, timeout=deadline_s + CLOSE_GRACE_S,
                                     return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        call.cancel()
        watch.cancel()
        raise
    if watch in done and not call.done():
        seen_at = watch.result()
        abort = getattr(gateway, "abort_ambient", None)
        if callable(abort):
            with contextlib.suppress(Exception):
                abort(tier=TIER, reason="speech onset", consumer=CONSUMER)
        await asyncio.wait({call}, timeout=CLOSE_GRACE_S)
        if not call.done():
            call.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await call
        closed = time.monotonic()
        out.cancelled = CANCELLED_ONSET
        out.ms = int((closed - t0) * 1000)
        out.close_ms = int((closed - seen_at) * 1000)
        return out
    watch.cancel()
    if not call.done():
        call.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await call
        out.error = "deadline"
        out.ms = int((time.monotonic() - t0) * 1000)
        return out
    out.ms = int((time.monotonic() - t0) * 1000)
    try:
        got = call.result()
    except AmbientAborted:
        #: The turn path's `abort_ambient` got there first: the same onset.
        out.cancelled = CANCELLED_ONSET
        return out
    except AmbientHeld as exc:
        out.error = f"held: {exc}"
        return out
    except Exception as exc:  # noqa: BLE001 - a failed look is the small model's eye
        out.error = f"{type(exc).__name__}: {exc}"
        return out
    out.text, out.objects, out.objects_refused = split_objects(
        str(getattr(got, "text", "") or ""))
    usage = getattr(got, "usage", None)
    out.prompt_tokens = getattr(usage, "prompt_tokens", None)
    out.completion_tokens = getattr(usage, "completion_tokens", None)
    out.ok = bool(out.text)
    if not out.ok:
        out.error = "empty"
    return out


# ---------------------------------------------------------- the warm guard


def warm_point(last: Any) -> dict[str, Any] | None:
    """`PeriodicWarm.last` reduced to what the guard compares, or None."""
    if not isinstance(last, Mapping) or last.get("ok") is False:
        return None
    try:
        return {"at": float(last["at"]), "prompt_tokens": int(last["prompt_tokens"]),
                "cached_tokens": int(last["cached_tokens"])}
    except (KeyError, TypeError, ValueError):
        return None


def _guard(store: Any) -> dict[str, Any]:
    try:
        return dict(read_state(store, LOOK_GUARD_STATE) or {})
    except Exception:  # noqa: BLE001
        return {}


def note_look(store: Any, warm_before: Any, *, ended_at: float) -> None:
    """A Tier A look ended at `ended_at` (wall); `warm_before` is the periodic
    warm as it stood when it began. Looks before the next check share the
    EARLIEST warm and the LATEST end."""
    state = _guard(store)
    pending = state.get("pending")
    if isinstance(pending, dict):
        pending["after_at"] = max(float(pending.get("after_at") or 0.0), float(ended_at))
        pending["looks"] = int(pending.get("looks") or 0) + 1
    else:
        pending = {"before": warm_point(warm_before), "after_at": float(ended_at),
                   "looks": 1}
    state["pending"] = pending
    write_state(store, LOOK_GUARD_STATE, state, writer=WRITER)


def check_warm(store: Any, warm_now: Any) -> str | None:
    """The first warm after a look: `KEPT`, `EVICTED` (and the latch tripped),
    or None (no look pending, or no warm since it ended)."""
    state = _guard(store)
    pending = state.get("pending")
    now = warm_point(warm_now)
    if not isinstance(pending, dict) or now is None:
        return None
    if now["at"] <= float(pending.get("after_at") or 0.0):
        return None
    before = pending.get("before")
    state["pending"] = None
    if not isinstance(before, dict):
        write_state(store, LOOK_GUARD_STATE, state, writer=WRITER)
        return None
    if (now["prompt_tokens"] == before.get("prompt_tokens")
            and now["cached_tokens"] < int(before.get("cached_tokens") or 0)):
        state[LOOK_GUARD_TRIPPED] = {"at": now["at"], "before": before, "after": now,
                                     "looks": pending.get("looks")}
        write_state(store, LOOK_GUARD_STATE, state, writer=WRITER)
        log.warning("look: the warm lost %d cached token(s) at an unchanged prompt "
                    "(%d) after %s Tier A look(s); every look goes to Tier B until "
                    "the brain restarts", before.get("cached_tokens", 0)
                    - now["cached_tokens"], now["prompt_tokens"], pending.get("looks"))
        return EVICTED
    state[LOOK_GUARD_KEPT] = int(state.get(LOOK_GUARD_KEPT) or 0) + 1
    write_state(store, LOOK_GUARD_STATE, state, writer=WRITER)
    return KEPT


def rearm(store: Any) -> None:
    """A brain start clears the latch and any pending check."""
    state = _guard(store)
    if state.get(LOOK_GUARD_TRIPPED) or state.get("pending"):
        state[LOOK_GUARD_TRIPPED] = None
        state["pending"] = None
        write_state(store, LOOK_GUARD_STATE, state, writer=WRITER)


__all__ = [
    "CONSUMER", "DEADLINE_S", "EVICTED", "KEPT", "LOOK_SYSTEM", "Look", "MAX_LOOK_OBJECTS",
    "OBJECTS_PREFIX", "OFF_CONVERSATION", "OFF_GUARD", "OFF_ONSET", "check_warm",
    "guard_tripped", "look", "messages", "note_look", "rearm", "split_objects",
    "valid_object_name", "warm_point", "why_not_tier_a",
]
