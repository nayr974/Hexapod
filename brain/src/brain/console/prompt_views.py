"""The Prompt tab: the whole context the robot is fed, one turn at a time.

Ryan, 2026-09-24: *"put the scene jist in the console UI somewhere where I can
review it, actually why not all the context that's fed to the robot each prompt
in its own tab"*. He has never been able to see what his robot is told.

THIS MODULE READS ONE IN-MEMORY RING AND WRITES NOTHING. The ring is
`ContextAssembler.prompts` (`brain/context/assembly.py`, `PromptRing`), filled
by `build()` on the turn path; it holds the last twenty assembled contexts per
session and the last few sessions, and it dies with the process. Nothing here
touches the store, the ledger, a file or a metric, and **nothing here logs the
prompt** -- the text goes into one HTTP response, to the console, behind
`CONSOLE_TOKEN`, and nowhere else.

WHY THE TEXT MAY GO TO THE CONSOLE AT ALL, when the same text may not go into
a log line: the privacy rule is that Ryan's words live in the brain's own store
and nothing else RECORDS them. A response is not a record -- it is read once by
the person whose words they are, on his own console, behind his own token --
and being unable to see what his robot is told is the thing this task exists to
fix. The line is drawn at persistence, and the ring is on the memory side of
it.

WHAT THE TAB CANNOT SHOW, said here rather than implied by absence:

* **the tool messages of a tool-using turn.** `RunEngine._messages_for` appends
  `run.tool_messages` AFTER `ContextAssembler.build` returns, so a context
  captured at the assembler has the system and user messages and not the
  assistant/tool pairs that ride on the end. The per-request `turn_request`
  ledger row already records every message's role, length and hash (never its
  text) if the shape is wanted; carrying the text to the ring is an engine-side
  change and the engine belongs to another task.
* **the engine's own cache answer.** `cached` on a block is "below the seal and
  byte-identical to the previous assembly of this session", which is what makes
  a block hittable; what the engine actually reused is `cached_tokens` on the
  `runs` row, and `GET /api/runs` carries it.
* **a run id.** Nothing hands one to the assembler, so an entry is identified
  by the ring's own id.
"""

from __future__ import annotations

import datetime as _dt
import logging
from typing import Any

log = logging.getLogger("brain.console.prompt")

#: How many entries `GET /api/prompt` lists by default. The ring's own bound
#: is per session and smaller; this caps a listing that spans sessions.
DEFAULT_LIST_LIMIT = 100


def _iso(epoch: float | None) -> str | None:
    if epoch is None:
        return None
    try:
        return _dt.datetime.fromtimestamp(float(epoch), _dt.UTC).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")
    except (OverflowError, OSError, ValueError):
        return None


def ring(api: Any) -> Any:
    """The assembler's prompt ring, or `None` on a brain that has no assembler.

    Read through `getattr` at call time and never cached: the console is
    mounted before the brain finishes building itself, and a test mounts it
    with no brain at all.
    """
    assembler = getattr(getattr(api, "brain", None), "assembler", None)
    return getattr(assembler, "prompts", None)


def tools_now(api: Any) -> dict[str, Any]:
    """The tool definitions the registry renders NOW, named as such.

    On this engine the tool specs are rendered at the HEAD of the system
    message by Qwen3's chat template (`row_keys.system_sha`'s note), so they
    are part of every prompt and are not in the assembled text. They are read
    live rather than captured, so they are labelled live: a family that
    arrived since the turn would show here and was not in that prompt.
    """
    registry = getattr(getattr(api, "brain", None), "tools", None)
    try:
        names = list(registry.names()) if registry is not None else []
    except Exception:  # noqa: BLE001 - a broken registry is not a broken page
        names = []
    return {
        "names": names,
        "count": len(names),
        #: 269 STEP 4: the whole in-memory set, so page == population.
        "returned": len(names),
        "total": len(names),
        "as_of": "now",
        "note": ("the registry as it stands at this request, not a capture of "
                 "the turn: this engine's chat template renders the tool "
                 "definitions at the head of the system message, so they are "
                 "in every prompt above the text shown here"),
    }


def _block(entry: Any, block: Any, *, text: bool) -> dict[str, Any]:
    out = {
        "name": block.name,
        "kind": block.kind,
        "role": block.role,
        "tokens": block.tokens,
        "chars": block.chars,
        "sealed": block.sealed,
        "cached": block.cached,
        "why": block.why,
        "note": block.note,
    }
    if text:
        out["text"] = entry.text_of(block)
    return out


def _said(entry: Any) -> str:
    """The `user` tail slot's own text: the words that turn carried."""
    for block in entry.blocks:
        if block.role == "user" and block.name == "user":
            return entry.text_of(block).strip()
    return ""


def summary(entry: Any, *, now: float | None = None) -> dict[str, Any]:
    """One row of the picker: what turn it was, how big, and when. No text."""
    at = entry.at
    return {
        "id": entry.id,
        "session_id": entry.session_id,
        "at": at,
        "at_iso": _iso(at),
        "age_s": None if now is None else max(0.0, now - at),
        "first_at_iso": _iso(entry.first_at),
        "assemblies": entry.assemblies,
        "prefix_tokens": entry.prefix_tokens,
        "tail_tokens": entry.tail_tokens,
        "total_tokens": entry.total_tokens,
        "history_turns": entry.history_turns,
        "blocks": len(entry.blocks),
        "truncated": list(entry.truncated),
        "scene_in_prompt": bool((entry.scene or {}).get("in_prompt")),
        # The picker needs a label a person can recognise the turn by, and the
        # turn's own words are the only honest one. It is his console and his
        # sentence; the cap is so the picker stays a picker. It is the USER
        # SLOT and not the rendered tail, which begins with the clock block --
        # a picker whose every row started "## Now Saturday, September 5" would
        # name no turn at all.
        "said": _said(entry)[:120],
    }


def payload(entry: Any, *, api: Any = None, now: float | None = None) -> dict[str, Any]:
    """One assembled context, whole: every message, every block, the seal.

    `messages` is the list as the gateway sent it, each message carrying the
    blocks that are spans of it, in order. The blocks partition their message
    apart from whitespace, so a reader can check the parts against the whole.
    """
    blocks = [_block(entry, b, text=True) for b in entry.blocks]
    messages = []
    sent = list(entry.messages)
    for index, (role, content) in enumerate(sent):
        #: BRIEF 577: the conversation's tail sits between the system message
        #: and his; its messages are no assembler block's span.
        own = role if index in (0, len(sent) - 1) else None
        messages.append({
            "role": role,
            "chars": len(content),
            "text": content,
            "blocks": [b for b in blocks if b["role"] == own],
        })
    body = {
        "view": "prompt",
        **summary(entry, now=now),
        "messages": messages,
        "blocks": blocks,
        "seal": dict(entry.seal),
        "scene": dict(entry.scene) if entry.scene else None,
        "tokens": {
            "prefix": entry.prefix_tokens,
            "tail": entry.tail_tokens,
            "total": entry.total_tokens,
            "tail_budget": entry.seal.get("tail_budget_tokens"),
        },
        "history": {
            "turns": entry.history_turns,
            "tokens": entry.history_tokens,
            "blocks": entry.history_blocks,
        },
    }
    if api is not None:
        body["tools"] = tools_now(api)
    return body


def listing(prompts: Any, *, session: str | None = None,
            limit: int = DEFAULT_LIST_LIMIT, now: float | None = None) -> dict[str, Any]:
    """The picker: the ring's entries newest first, with its bounds and counts."""
    entries = prompts.entries(session or None)[:max(1, int(limit))]
    return {
        "view": "prompts",
        "session": session or None,
        "count": len(entries),
        #: 269 STEP 4: the whole ring, so page == population.
        "returned": len(entries),
        "total": len(entries),
        "prompts": [summary(e, now=now) for e in entries],
        "sessions": [
            {**row, "latest_at_iso": _iso(row.get("latest_at"))}
            for row in prompts.sessions()
        ],
        "ring": prompts.health(),
    }


__all__ = ["DEFAULT_LIST_LIMIT", "listing", "payload", "ring", "summary", "tools_now"]
