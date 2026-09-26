"""What a socket client may write: one (table, key-prefix) rule table per kind.

Task 31 Part B.6, the first half. The finding it closes is
`docs/results/31-head-perception-slice-1.md` Part B.3.9, in full:

    `StoreServer._dispatch` forwards any of the four methods straight to
    `Store.set`, which has **no writer ACL and no key-namespace check** -- the
    `writer` string is whatever the caller says. Writing
    `state.mind.proposal.ritual` therefore reaches `residents.idle_push_due`,
    whose **first** branch is `if "ritual" in rows: return True, "ritual pushes
    at once"` (`residents.py:528-529`) -- ahead of the cooldown and the storm
    guard -- which arms `mind_deliver` (`loop.py:346`), and `ritual`'s
    `dedup_lookback_s` is `0.0`, so the robot speaks the supplied text on the
    main session within about 10 s via `engine.submit` (`loop.py:591`).

**Where the check sits, and why not in `Store.set`.** The brain is the only
process with the database file open; every other writer comes over the unix
socket (`docs/contracts/store.md`, Scope). So the socket *is* the trust
boundary, and the brain's own in-process callers -- the gateway writing `turns`,
the mind writing `state.mind.*`, the console writing `knobs` -- are unchanged by
this module and must stay that way (the brief: "Do not change what the brain
itself may write"). A check inside `Store.set` would have to distinguish those
callers by the `writer` string they pass, which is exactly the string the
finding says cannot be trusted. A check at the socket needs no such guess: the
server knows what kind of client it is serving because it decided that when it
bound the socket.

**The rule table is a ceiling, not a licence.** `PERCEPTION` says what a
perception client is *permitted* to write; what it *should* write is
`docs/contracts/store.md`. Reads (`get`, `query`) are not restricted -- the room
model reads `entities` and its own rows back, and nothing in the store is a
secret from a process on the same box that can already see the camera.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from .errors import WriteRefused

#: The two methods this module does not police. A socket client reads freely.
READ_METHODS = ("get", "query")


@dataclass(frozen=True)
class KeyRule:
    """Which keys of one keyed table a client may `set`.

    `exact` names whole keys; `prefixes` names dotted namespaces (a prefix is
    matched literally, so `perception.` does not admit `perceptionX`);
    `any_key` is for a table whose keys are minted by the client itself
    (`entities`, whose key is a face id), and there the gate is `kinds`.
    """

    exact: frozenset[str] = frozenset()
    prefixes: tuple[str, ...] = ()
    any_key: bool = False
    #: When set, the row's `kind` column must be named in the write and must be
    #: one of these. `Store.set` writes only the columns it is given, so a
    #: partial update that omits `kind` would slip a kind check that read the
    #: stored row -- requiring the column on every write is what makes the rule
    #: checkable at the boundary.
    kinds: frozenset[str] | None = None
    #: When set, the write may name only these columns, whatever the row's kind.
    #: `None` -- the shape every rule had before task 32 -- is "any column the
    #: table has", and `Store._payload` is then the only check.
    #:
    #: An allow-list and not a deny-list, for the reason the `check` below
    #: refuses an unknown method: a column added by a later migration is closed
    #: until someone writes its rule. The cost is that a migration that widens
    #: what perception legitimately writes must widen this set too, and a test
    #: below holds the two together.
    columns: frozenset[str] | None = None
    #: Columns permitted only on a row of a particular `kind`, added to
    #: `columns` for that kind alone. Task 32: perception may set
    #: `entities.face_person_id` on a person and on nothing else -- a pid on a
    #: `kind: object` row is either a bug or an attempt to give a chair a face.
    #: Meaningless without `columns` (with no allow-list nothing is restricted).
    kind_columns: Mapping[str, frozenset[str]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def allowed_columns(self, row_kind: str | None) -> frozenset[str] | None:
        """The columns a write of this row kind may name, or None for any."""
        if self.columns is None:
            return None
        return self.columns | self.kind_columns.get(row_kind or "", frozenset())

    def allows_key(self, key: str) -> bool:
        if self.any_key or key in self.exact:
            return True
        return any(key.startswith(prefix) for prefix in self.prefixes)

    def describe_keys(self) -> str:
        if self.any_key:
            return "any key"
        parts = [repr(k) for k in sorted(self.exact)]
        parts += [f"{p}*" for p in self.prefixes]
        return ", ".join(parts) or "nothing"


@dataclass(frozen=True)
class ClientAcl:
    """One client kind's ceiling: what it may `set`, what it may `append` to."""

    kind: str
    set_rules: Mapping[str, KeyRule]
    append_tables: frozenset[str]

    def check(self, method: str, args: Mapping[str, Any]) -> None:
        """Raise `WriteRefused` if this client may not make this call.

        Anything that is not a read and not a write this table knows about is
        refused rather than passed through, so a fifth method added to the
        server later is closed until someone writes its rule.
        """
        if method in READ_METHODS:
            return
        table = str(args.get("table", ""))
        if method == "append":
            if table not in self.append_tables:
                raise WriteRefused(
                    f"{self.kind} may not append to {table!r}; "
                    f"append is allowed on "
                    f"{', '.join(sorted(self.append_tables)) or 'nothing'}"
                )
            return
        if method == "set":
            rule = self.set_rules.get(table)
            if rule is None:
                raise WriteRefused(
                    f"{self.kind} may not set rows of {table!r}; "
                    f"set is allowed on {', '.join(sorted(self.set_rules))}"
                )
            key = str(args.get("key", ""))
            if not rule.allows_key(key):
                raise WriteRefused(
                    f"{self.kind} may not set {table}.{key!r}; "
                    f"allowed here: {rule.describe_keys()}"
                )
            value = args.get("value")
            row_kind = (value or {}).get("kind") if isinstance(value, Mapping) else None
            if rule.kinds is not None and row_kind not in rule.kinds:
                raise WriteRefused(
                    f"{self.kind} may not set {table}.{key!r} of kind {row_kind!r}; "
                    f"allowed kinds: {', '.join(sorted(rule.kinds))}"
                )
            allowed = rule.allowed_columns(row_kind)
            if allowed is not None:
                named = set(value) if isinstance(value, Mapping) else set()
                refused = sorted(named - allowed)
                if refused:
                    # The kind is only named when the rule gates on it; a table
                    # with no `kind` column would otherwise be refused "on a row
                    # of kind None", which reads like a missing value.
                    where = f" on a row of kind {row_kind!r}" if rule.kinds else ""
                    raise WriteRefused(
                        f"{self.kind} may not set {table}.{', '.join(refused)}{where}; "
                        f"allowed here: {', '.join(sorted(allowed))}"
                    )
            return
        raise WriteRefused(f"{self.kind} may not call {method!r} over the socket")


#: The one kind that exists. `docs/contracts/store.md`, Scope: "Perception is
#: the only planned client."
#:
#: | table | may set | may append |
#: |---|---|---|
#: | `state` | `room_now`, `perception.*` | -- |
#: | `entities` | any key, `kind` in {person, object} | -- |
#: | `ledger` | -- | yes |
#: | `embeddings` | -- | yes |
#: | everything else | no | no |
#:
#: `state.mind.*` is not in it, which is the finding. Neither is `knobs`
#: (contract rule 3: the console is its only client outside the brain), nor
#: `turns`/`runs`/`tool_calls`, which are the brain's account of its own turns
#: and whose append would be turn injection by another name -- the same fault
#: B.3.9 rejected `chat.send` for.
#:
#: `embeddings` is allowed because a face embedding is perception's own row and
#: the contract's socket conformance test writes one; contract rule 6 ("written
#: only by the brain's recall module") still stands as the rule about who
#: *should*, and this is only the ceiling.
#: The columns `perception/room.py` actually writes on an `entities` row
#: (`entity_rows`, `_departed_rows`), plus `kind`, which the `kinds` gate
#: requires on every write. `x`/`y`/`z` are never written today (the identity
#: frame has no pose) and are in the ceiling anyway, because a pose is
#: perception's to write the day the map frame carries one.
#: Migration 0017 (task 111 D.1) adds four more, and they belong here for the
#: same reason `yaw` and `frame` do: they are perception's numbers, taken by
#: perception's own pose reader at perception's own tick, at the one moment the
#: bearing and the head pose are both in hand. The brain cannot compute them
#: afterwards -- `state.body_pose` is one replaced row with no history -- which
#: is why the compensation is write-side and why this ceiling has to allow it.
_ENTITY_COLUMNS = frozenset(
    {"kind", "label", "x", "y", "z", "yaw", "frame", "last_seen", "confidence", "source",
     "body_yaw_deg", "yaw_frame", "head_yaw_deg", "pose_age_s"}
)

#: Migration 0011's columns on `face_prototypes`. `key`, `ts`, `updated_at`,
#: `writer` and `id` are the store's to write and `Store._payload` already
#: refuses them from a caller.
_FACE_PROTOTYPE_COLUMNS = frozenset(
    {"person_key", "prototype_index", "embedding", "bucket", "quality",
     "first_seen", "last_seen"}
)

PERCEPTION = ClientAcl(
    kind="perception",
    set_rules={
        "state": KeyRule(exact=frozenset({"room_now"}), prefixes=("perception.",)),
        "entities": KeyRule(
            any_key=True,
            kinds=frozenset({"person", "object"}),
            columns=_ENTITY_COLUMNS,
            # Task 32 Part A.1: the pid, on a person and on nothing else.
            # `enrolled_by` is deliberately absent from both sets -- see
            # `ENROLMENT`.
            kind_columns=MappingProxyType({"person": frozenset({"face_person_id"})}),
        ),
        "face_prototypes": KeyRule(any_key=True, columns=_FACE_PROTOTYPE_COLUMNS),
    },
    append_tables=frozenset({"ledger", "embeddings"}),
)


#: The second kind (task 32 Part A.1): whoever puts a **name** on a person.
#:
#: | table | may set | may append |
#: |---|---|---|
#: | `entities` | any key, `kind` person, columns `kind`, `label`,
#:   `enrolled_by`, `merged_into`, and `face_person_id` on a person | -- |
#: | everything else | no | no |
#:
#: Why it is a separate kind and not three more columns on `PERCEPTION`: the
#: whole point of `enrolled_by` is that it records a *decision a person made*
#: -- the model asked a name and heard an answer (`conversation`), or someone
#: typed it into the console (`console`). A camera cannot make that decision, so
#: the process that holds the camera must not be able to write the column that
#: claims it did. Perception proposes the face; naming it is someone else's act.
#:
#: **What this does and does not enforce today.** The ACL is checked at the
#: socket and nowhere else (`server.py`, and the module header above): the
#: brain's own in-process writes are deliberately unpoliced, and task 32 Part
#: B's `enrol_face` tool runs in the brain. So this literal is the ceiling that
#: tool is held to, not a wall around it, and Part B holds itself to it by
#: calling `ENROLMENT.check("set", {...})` before its write -- the same call the
#: server makes, from the one place that knows the write is an enrolment. If the
#: tool ever moves out of the brain (a console daemon, Phase 7), `StoreServer`
#: takes `acl=ENROLMENT` on that socket and nothing else changes.
#:
#: It may not append to `ledger`: the enrolment row belongs to the brain's own
#: accounting, written in-process with `source: gateway`, and an append ceiling
#: here would be a licence nothing needs.
#: Task 34 Part C adds two columns to this ceiling and neither to
#: `PERCEPTION`'s, which is the whole of how the merge holds:
#:
#: * `face_person_id` -- already perception's on a person row, and now also
#:   the enroller's, because the surviving `id:<name>` row is created BY the
#:   enrolment and the pid has to go on it at that moment. Without it the
#:   named row has no way back to its prototype bank, which is 0011's `id:Ryan`
#:   with an empty bank all over again;
#: * `retired_reason` (migration 0015, task 35 Part C.2) -- why a row was
#:   retired when there is no survivor to point `merged_into` at: an anonymous
#:   bank whose pid never resolved to anybody. Same rule, same reason;
#:   **deliberately absent from `PERCEPTION`** for the sentence below.
#: * `merged_into` -- the retirement pointer, and **deliberately absent from
#:   `PERCEPTION`**. Perception goes on writing the retired `anon:<pid>` row
#:   every time that person is in frame before their face locks, and
#:   `Store.set` writes only the columns it is given, so a column perception
#:   cannot name is a column perception cannot clear. The tombstone survives
#:   every tick because of this line.
ENROLMENT = ClientAcl(
    kind="enrolment",
    set_rules={
        "entities": KeyRule(
            any_key=True,
            kinds=frozenset({"person"}),
            columns=frozenset({"kind", "label", "enrolled_by", "merged_into",
                               # Migration 0015, task 35 Part C.2: the retirement
                               # that has no survivor to point at. Held to the
                               # same rule as `merged_into` and for the same
                               # reason -- perception writes the retired
                               # `anon:<pid>` row on every tick that pid is in
                               # frame, and a column it cannot name is a column
                               # it cannot clear.
                               "retired_reason"}),
            kind_columns=MappingProxyType({"person": frozenset({"face_person_id"})}),
        ),
    },
    append_tables=frozenset(),
)

__all__ = [
    "ENROLMENT",
    "PERCEPTION",
    "READ_METHODS",
    "ClientAcl",
    "KeyRule",
    "WriteRefused",
]
