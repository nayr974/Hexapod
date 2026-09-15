"""Every error the store raises. One base class, so callers can catch broadly.

The socket form (`brain.store.server`) sends the class name on the wire and the
client re-raises the same class, so these names are part of the contract's API
surface as much as the four methods are.
"""

from __future__ import annotations


class StoreError(Exception):
    """Base for every store error."""


class UnknownTableError(StoreError):
    """A table name that is not in the schema."""


class TableKindError(StoreError):
    """`get`/`set` on an append table, or `append` on a keyed table.

    `docs/contracts/store.md`: "`get`, `set` are for keyed tables ...
    `append` is for append-only tables".
    """


class ColumnError(StoreError):
    """A `value`, `where` or `order` naming something that is not a column."""


class KnobBoundsError(StoreError):
    """A knob `set` outside `min`/`max` or `choices`.

    Contract rule 3: "A `set` outside `min`/`max` or `choices` is rejected with
    the bounds in the error." The bounds are in `str(exc)`.
    """


class SchemaVersionError(StoreError):
    """The database is at a schema version this build does not know.

    Contract: "the brain refuses to start on a version it does not know".
    """


class StoreRemoteError(StoreError):
    """The socket server raised something the client has no local class for."""


class LineTooLong(StoreError):
    """A request line longer than `server.MAX_LINE`.

    Task 39 Part F.1, and it is a reply rather than a dropped connection for
    exactly the reason `WriteRefused` below is: **a write that vanishes
    silently is how a misconfigured perception spends a week wondering why the
    room is empty.** On 2026-09-14/15 it cost a day and a half -- the asyncio
    stream's default 64 KiB `readline()` limit raised `ValueError` out of
    `_serve`, which killed the connection and said nothing on the wire, so
    304,957 refusals on the server and 153,876 dropped `state[room_now]`
    writes on the client both reported healthy while the robot told its owner
    it was blind. The client re-raises this class, so a caller finds out on the
    call, and the connection survives.
    """


class WriteRefused(StoreError):
    """A socket client wrote outside what its kind is allowed to write.

    Task 31 Part B.6. `brain/store/acl.py` holds the rule table and the reason
    this class exists: the socket is the one write path into the store that the
    brain does not own, and before this it carried no check at all -- any client
    on `/run/hexapod/store.sock` could `set` `state.mind.proposal.ritual` and be
    speaking through the robot within about ten seconds
    (`docs/results/31-head-perception-slice-1.md`, Part B.3.9).

    The refusal is a reply, never a silent drop: the server logs it at WARNING
    and the client re-raises this class.
    """
