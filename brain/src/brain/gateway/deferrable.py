"""BRIEF 598 (decision 215): deferrable Tier B work, and its abort.

A reply that becomes certain (`RunEngine._reply_coming`) aborts the deferrable
Tier B calls already in flight, so the GPU the TTS shares is free for the
reply's first clause. "Deferrable" is 596's list and no more: the inner life's
mull (its goal step, goal proposal and eyes) and an inner-life pass's own
camera look. Those run inside a `deferrable()` scope; a Tier B call the
gateway makes inside one is registered on it (`ModelGateway._register_ambient`)
and `ModelGateway.abort_deferrable` cancels it, which closes the HTTP
connection, and vLLM drops a request whose client went away. BRIEF 608: a web
read made inside one (`brain.tools.web.deferrable_read`: a pass's
`web_search` or `web_fetch`) is tracked on it the same way and cancelled by
the same abort.

The scope records what it lost. Its owner (the mull, the pass's tool call)
reads `lost` when its work returns: a scope that lost a call is due again, is
not spent, waits on the hold by the same wait and runs again; its loss is one
INFO line. A reply run's own drive runs `outside()` any scope, so a voice
turn's calls are never registered here and never aborted by this.

A ContextVar, so a task created inside the scope (an inner-life pass's drive,
spawned by the mull's submit) carries it, and a task created elsewhere does
not. Nothing here starts a task or keeps a timer.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from contextvars import ContextVar
from typing import Any

__all__ = ["DeferrableScope", "abort", "current", "deferrable", "in_reply", "outside"]


class DeferrableScope:
    """One piece of deferrable work: the calls it has out, and what it lost."""

    __slots__ = ("calls", "lost", "name")

    def __init__(self, name: str = "") -> None:
        self.name = name
        #: In-flight calls, each with `abort(reason) -> bool` and `consumer`.
        self.calls: list[Any] = []
        #: Consumers of the calls an abort took from this scope.
        self.lost: list[str] = []

    def track(self, call: Any) -> None:
        self.calls.append(call)

    def untrack(self, call: Any) -> None:
        with contextlib.suppress(ValueError):
            self.calls.remove(call)

    def abort(self, reason: str, *, keep: Any = None) -> list[str]:
        """Abort every call this scope has out (but those `keep(call)` names:
        BRIEF 749). Never raises."""
        stopped: list[str] = []
        for call in list(self.calls):
            try:
                if keep is not None and keep(call):
                    continue
                if call.abort(reason):
                    consumer = str(getattr(call, "consumer", "") or "tier b")
                    stopped.append(consumer)
                    self.lost.append(consumer)
            except Exception:  # noqa: BLE001 - an abort never breaks a reply
                continue
        return stopped


_SCOPE: ContextVar[DeferrableScope | None] = ContextVar("brain_deferrable", default=None)
#: BRIEF 599: set by `outside()`, so work called from a reply run's own drive
#: (a tool of his turn) never waits on the hold its own reply raised.
_REPLY: ContextVar[bool] = ContextVar("brain_deferrable_reply", default=False)
#: The scopes open now, so `abort` can reach the ones not on the caller's task.
_OPEN: list[DeferrableScope] = []


def current() -> DeferrableScope | None:
    return _SCOPE.get()


def in_reply() -> bool:
    """BRIEF 599: is this a reply run's own work (`outside()`)?"""
    return _REPLY.get()


@contextlib.contextmanager
def deferrable(name: str = "", *, nested: bool = False) -> Iterator[DeferrableScope]:
    """Run the body as deferrable work. Re-entered, the outer scope is kept,
    unless `nested`: then the body's calls (and losses) are its own scope's,
    which is how a pass's look that is asked again does not also rerun the
    mull that submitted the pass."""
    outer = _SCOPE.get()
    if outer is not None and not nested:
        yield outer
        return
    scope = DeferrableScope(name)
    token = _SCOPE.set(scope)
    _OPEN.append(scope)
    try:
        yield scope
    finally:
        _SCOPE.reset(token)
        with contextlib.suppress(ValueError):
            _OPEN.remove(scope)


@contextlib.contextmanager
def outside() -> Iterator[None]:
    """The body is not deferrable work (a reply run's own drive)."""
    token = _SCOPE.set(None)
    reply = _REPLY.set(True)
    try:
        yield
    finally:
        _REPLY.reset(reply)
        _SCOPE.reset(token)


def abort(reason: str, *, keep: Any = None) -> list[str]:
    """Abort every open scope's in-flight calls (but those `keep(call)`
    names). Returns their consumers."""
    stopped: list[str] = []
    for scope in list(_OPEN):
        stopped.extend(scope.abort(reason, keep=keep))
    return stopped
