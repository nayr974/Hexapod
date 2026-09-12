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
from dataclasses import dataclass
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
                    f"append is allowed on {', '.join(sorted(self.append_tables))}"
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
            if rule.kinds is not None:
                value = args.get("value")
                row_kind = (value or {}).get("kind") if isinstance(value, Mapping) else None
                if row_kind not in rule.kinds:
                    raise WriteRefused(
                        f"{self.kind} may not set {table}.{key!r} of kind {row_kind!r}; "
                        f"allowed kinds: {', '.join(sorted(rule.kinds))}"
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
PERCEPTION = ClientAcl(
    kind="perception",
    set_rules={
        "state": KeyRule(exact=frozenset({"room_now"}), prefixes=("perception.",)),
        "entities": KeyRule(any_key=True, kinds=frozenset({"person", "object"})),
    },
    append_tables=frozenset({"ledger", "embeddings"}),
)

__all__ = ["PERCEPTION", "READ_METHODS", "ClientAcl", "KeyRule", "WriteRefused"]
