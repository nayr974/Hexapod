#!/usr/bin/env python3
"""Write a realistic room and self into a store, so the live blocks are full.

Task 11 Part F runs ten harness-fed turns "with the gates in shadow mode,
recall live, and the live blocks populated by a fixture". This is the fixture.
It writes the rows `brain/context/blocks.py` renders and nothing else: one
`state.room_now` snapshot, one `state.rest` scalar, the twelve `self.*` rows,
and four `entities`.

The point is to fill the tail the way a working robot would, so Part F's
"uncached tokens per turn" is measured against a full block set rather than
the empty ones task 08 measured. Every value here is plausible for the living
room the robot is actually in; none of it is measured, and none of it is
claimed to be.

    # against the running brain's store, over the unix socket:
    uv run python bench/11/partD/fixture_rows.py --socket /run/hexapod/store.sock

    # against a database file directly (the brain must not be running):
    uv run python bench/11/partD/fixture_rows.py --store ~/.local/share/hexapod/hexapod.db

    # see what the blocks look like without writing anything:
    uv run python bench/11/partD/fixture_rows.py --dry-run

`--clear` removes the rows again, which is how a Part F arm is re-run against
empty blocks for the comparison.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import socket
import sys
import time

WRITER = "bench.11.partD.fixture"


def iso(offset_s: float = 0.0) -> str:
    """UTC ISO 8601 with milliseconds, `offset_s` seconds ago."""
    when = _dt.datetime.now(_dt.UTC) - _dt.timedelta(seconds=offset_s)
    return when.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def state_rows() -> dict[str, object]:
    """Every `state` row the two live blocks read.

    `state.room_now` and `state.rest` are the shapes task 11 Part B froze in
    `docs/contracts/store.md`; the `self.*` rows are the Self block's, in the
    order `docs/rules/brain-core.md` section 8 gives ("mood line, Stance,
    Needs, Body, Rest, Overheard, taste line, concept line, Lately, Realign,
    goal / question, Holding an intent, With you").
    """
    return {
        # -- the room, 12 s old, camera up, two people, one of them unnamed
        "room_now": {
            "ts": iso(12),
            "camera_ok": True,
            "people": 1,
            "unknowns": 1,
            "last_present_ts": iso(12),
            "names": ["Ryan"],
            "gaze": {"Ryan": iso(3)},
        },
        # -- the rest scalar; awake, mid-afternoon
        "rest": {"w": 0.82, "resting": False, "ts": iso(30), "depth": 0.0},
        # -- the Self block, in the rules' line order
        "self.mood": "Settled and a little curious; the afternoon has been quiet.",
        "self.stance": "listening, not filling the silence",
        "self.needs": "nothing urgent; the left front knee servo is running warm",
        "self.soma": {"ts": iso(240), "text": "nominal; knee servo 47 C, battery 78 %"},
        "self.overheard": [
            "something about the kitchen light again",
            "a delivery at the door around two",
        ],
        "self.taste": "Still turning over the Reich record from last night.",
        "self.concept": "Thinking about how a room sounds different when it is empty.",
        "self.lately": "three days of short conversations, mostly about the house",
        "self.realign": {
            "ts": iso(2 * 86_400),
            "text": "answer shorter; the long replies are landing as lectures",
        },
        "self.goal": "whether the kitchen light thing was ever actually resolved",
        "self.intent": "ask about the delivery when there is a gap",
        "self.with_you": "Ryan, about 20 minutes",
    }


def entity_rows() -> list[tuple[str, dict[str, object]]]:
    """`entities` rows: the roster the `Room model` block lists.

    Poses are map-frame metres, as `docs/contracts/store.md` says. The block
    renders them as distance and bearing, so the numbers here only have to be
    a room's worth of geometry, not a survey.
    """
    return [
        ("person:ryan", {
            "kind": "person", "label": "Ryan",
            "x": 1.4, "y": 0.2, "z": 1.1, "yaw": 3.05, "frame": "map",
            "last_seen": iso(3), "confidence": 0.94, "source": "fused",
        }),
        ("person:unknown-2", {
            "kind": "person", "label": "someone",
            "x": 2.6, "y": -1.5, "z": 1.0, "yaw": 1.2, "frame": "map",
            "last_seen": iso(41), "confidence": 0.51, "source": "head",
        }),
        ("object:couch", {
            "kind": "object", "label": "the couch",
            "x": 2.2, "y": 1.8, "z": 0.4, "yaw": 0.0, "frame": "map",
            "last_seen": iso(95), "confidence": 0.88, "source": "head",
        }),
        ("place:kitchen-door", {
            "kind": "place", "label": "the kitchen doorway",
            "x": -0.6, "y": 3.1, "z": 1.0, "yaw": 1.57, "frame": "map",
            "last_seen": iso(300), "confidence": 0.97, "source": "fused",
        }),
    ]


# ------------------------------------------------------------------ writers
class SocketStore:
    """The store's socket form: the four calls as JSON lines.

    `brain/src/brain/store/server.py`: one request per line,
    ``{"id": n, "method": ..., "args": {...}}``, one reply per line,
    ``{"id": n, "ok": true, "result": ...}`` or ``{"id": n, "ok": false,
    "error": {"type": ..., "message": ...}}``. This is a bare client on
    purpose -- the fixture must run against a deployed brain without importing
    the brain package.
    """

    def __init__(self, path: str) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        self.file = self.sock.makefile("rwb")
        self.next_id = 0

    def call(self, method: str, **args: object) -> object:
        self.next_id += 1
        request = {"id": self.next_id, "method": method, "args": args}
        self.file.write((json.dumps(request) + "\n").encode())
        self.file.flush()
        line = self.file.readline()
        if not line:
            raise RuntimeError("the store socket closed mid-call")
        reply = json.loads(line)
        if not reply.get("ok"):
            error = reply.get("error") or {}
            raise RuntimeError(f"{method}: {error.get('type')}: {error.get('message')}")
        return reply.get("result")

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        self.call("set", table=table, key=key, value=value, writer=writer)

    def close(self) -> None:
        self.file.close()
        self.sock.close()


def open_store(args: argparse.Namespace):
    if args.socket:
        return SocketStore(args.socket), None
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]
                           / "brain" / "src"))
    from brain.store import Store

    store = Store.open(pathlib.Path(args.store).expanduser())
    return store, store


def write_rows(store, *, clear: bool) -> int:
    written = 0
    for key, value in state_rows().items():
        # `state.json` is NOT NULL, so a cleared row is an empty object. Every
        # renderer reads that as "nothing to say": the room goes blind (no
        # `camera_ok`) and each Self line is absent rather than blank.
        store.set("state", key, {"json": {} if clear else value}, writer=WRITER)
        written += 1
    for key, value in entity_rows():
        payload = dict(value)
        if clear:
            # No delete in the four-call API; a cleared entity is one that was
            # last seen at the epoch, which every freshness rule reads as gone.
            payload["last_seen"] = "1970-01-01T00:00:00.000Z"
            payload["confidence"] = 0.0
        store.set("entities", key, payload, writer=WRITER)
        written += 1
    return written


def preview() -> str:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]
                           / "brain" / "src"))
    from brain.context.blocks import approx_tokens, render_room, render_self

    now = time.time()
    state = state_rows()
    entities = [dict(value, key=key) for key, value in entity_rows()]
    room = render_room(state["room_now"], entities, now=now)
    self_block = render_self(state, now=now)
    return (
        f"{room}\n\n{self_block}\n\n"
        f"-- room {approx_tokens(room)} tokens, self {approx_tokens(self_block)} tokens, "
        f"{approx_tokens(room) + approx_tokens(self_block)} together "
        f"(the tail budget is 500)\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--store", default="~/.local/share/hexapod/hexapod.db",
                        help="database file; the brain must not be running")
    parser.add_argument("--socket", default=None,
                        help="write through the running brain's store socket instead")
    parser.add_argument("--clear", action="store_true",
                        help="blank the rows again (for the empty-blocks arm)")
    parser.add_argument("--dry-run", action="store_true",
                        help="render the two blocks and write nothing")
    args = parser.parse_args(argv)

    if args.dry_run:
        sys.stdout.write(preview())
        return 0
    store, closeable = open_store(args)
    try:
        n = write_rows(store, clear=args.clear)
    finally:
        if closeable is not None:
            closeable.close()
        elif isinstance(store, SocketStore):
            store.close()
    verb = "cleared" if args.clear else "wrote"
    print(f"{verb} {n} row(s) as writer {WRITER!r}")
    if not args.clear:
        sys.stdout.write("\n" + preview())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
