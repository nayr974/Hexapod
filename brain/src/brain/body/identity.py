"""Who this brain is, on the wire: contract 2.0's `brain_id` and `instance_id`.

Task 38 Part B.1.

WHY THIS EXISTS, AND IT IS NOT A HYPOTHETICAL

  `docs/results/09-voice-gateway-and-robot-deploy.md`, "Findings", item 15:
  on 2026-09-06 at 07:26Z a rollback restored one line of the robot's `.env`,
  `REACHYD_URL=ws://10.0.0.6:18792/robot`, and 10.0.0.6 was up and serving
  `/robot`. The Pi opened the body socket to it 7 s after launch, so for
  ~90 s the robot's body belonged to a *different* brain on this LAN --
  accepted **with no credential asked for on either end**.

  Task 10 Part B answered half of that: `/robot` now requires a token. A
  token answers "may this body connect". It says nothing about **which brain
  answered**, and the incident is exactly the case where the address changed
  and the credential did not have to.

WHY `brain_id` IS NOT A HOSTNAME AND NOT AN ADDRESS

  Contract 2.0, in its own words: "deliberately **not** a hostname or an
  address, because the address is the one thing the incident changed". A
  hostname is no better: `gethostname()` on the wrong box answers the wrong
  box's name confidently, and on this box a hostname is a DHCP-era artefact
  that says nothing about which *store* the brain is serving. The identity
  that matters is "the brain that owns this robot's memory", which is the
  brain that owns this store.

  So `brain_id` is **minted once, at random, into the brain's own store**, at
  `state.brain_id`, and read back on every start thereafter. It survives a
  restart, a reinstall of the package, a change of IP and a change of
  hostname; it does not survive a new store, which is correct -- a new store
  is a different brain by the only definition that matters here. `BRAIN_ID`
  in the environment overrides it, so an operator can pin one deliberately.

  gx10-2 has its own store and therefore its own id without anyone choosing
  one, which is the property the 2026-09-06 incident needed.

WHAT HAPPENS ON FIRST RUN

  The store has no `state.brain_id` row. One is minted -- `hexapod-` plus 12
  hex from `secrets.token_hex(6)` -- written, and logged at INFO **once**,
  with the line an operator needs: put this value in the robot's `.env` as
  `REACHYD_BRAIN_ID` and the body will start refusing every other brain.
  Until that key is set on the robot the body logs the identity it was
  offered and carries on (`body/shell/config.py:Config.brain_id`, which is
  `None` = "no value is named, so nothing is enforced"), so minting one here
  changes nothing on the robot until Ryan chooses to pin it.

WHAT HAPPENS WHEN THE STORE CANNOT ANSWER

  The value on the wire says so: `unstable-<hex>`, a per-process id, and an
  ERROR line. It is deliberately NOT a quiet fallback to some plausible
  default. A body that has pinned a `brain_id` will refuse an `unstable-`
  one, close the socket and back off -- which is contract 2.0's rule ("it
  does not degrade and it does not carry on") applied to the one case where
  this brain genuinely cannot prove who it is. A brain whose store will
  neither read nor write is not a brain that should be trusted with a robot.

`instance_id`

  12 hex, minted per process, never stored. Contract 2.0: "It is how the body
  learns that its per-run state -- cumulative delta buffers, a pending ack, a
  held gaze -- belongs to a process that is gone, without inferring it from a
  socket close." `body/frames.py:apply` drops that state when the id changes.
"""

from __future__ import annotations

import logging
import secrets
from typing import Any

log = logging.getLogger(__name__)

#: `state` key the minted identity lives under.
BRAIN_ID_STATE_KEY = "brain_id"

#: The `writer` column on that row.
WRITER = "brain.body.identity"

#: Minted ids look like this. The prefix is cosmetic and the hex is the
#: identity; neither half is derived from anything about the network.
BRAIN_ID_PREFIX = "hexapod-"

#: What a brain that cannot reach its own store calls itself, so the value on
#: the wire admits the failure instead of guessing a plausible name.
UNSTABLE_PREFIX = "unstable-"


def _mint(prefix: str = BRAIN_ID_PREFIX) -> str:
    return f"{prefix}{secrets.token_hex(6)}"


class BrainIdentity:
    """The two fields of contract 2.0's `hello`, resolved once per process.

    `brain_id` is resolved lazily on the first `hello` and then cached for
    the life of the process: the socket handler must not do a store read per
    connection, and an identity that could change between two connections of
    the same process is not an identity.
    """

    def __init__(
        self,
        store: Any,
        *,
        configured: str | None = None,
        state_key: str = BRAIN_ID_STATE_KEY,
    ) -> None:
        self.store = store
        self.configured = (configured or "").strip() or None
        self.state_key = state_key
        self.instance_id = secrets.token_hex(6)
        self._brain_id: str | None = None
        #: How the answer was arrived at, for `/health`, the log line and the
        #: results file: `config`, `store`, `minted` or `unstable`.
        self.source: str | None = None

    @property
    def brain_id(self) -> str:
        if self._brain_id is None:
            self._brain_id, self.source = self._resolve()
            log.info(
                "body identity: brain_id=%s (%s), instance_id=%s",
                self._brain_id,
                self.source,
                self.instance_id,
            )
            if self.source == "minted":
                log.info(
                    "body identity: this brain minted its id on this start. To "
                    "make the robot refuse every other brain, set "
                    "REACHYD_BRAIN_ID=%s in the robot's .env (contract 2.0; "
                    "results 09 finding 15). Until it is set the body logs the "
                    "identity it is offered and carries on.",
                    self._brain_id,
                )
        return self._brain_id

    def as_dict(self) -> dict[str, Any]:
        """For `/health` and for a test that wants the decision, not the log."""
        return {
            "brain_id": self.brain_id,
            "instance_id": self.instance_id,
            "source": self.source,
        }

    # -- resolution ---------------------------------------------------------

    def _resolve(self) -> tuple[str, str]:
        if self.configured:
            return self.configured, "config"
        try:
            row = self.store.get("state", self.state_key)
        except Exception:  # noqa: BLE001 - see the module docstring
            log.exception(
                "body identity: state.%s could not be read; this brain cannot "
                "prove which brain it is and will say so on the wire",
                self.state_key,
            )
            return _mint(UNSTABLE_PREFIX), "unstable"
        stored = None if row is None else row.get("json")
        if isinstance(stored, dict):
            stored = stored.get("brain_id")
        if isinstance(stored, str) and stored.strip():
            return stored.strip(), "store"
        minted = _mint()
        try:
            self.store.set(
                "state",
                self.state_key,
                {"json": {"brain_id": minted}},
                writer=WRITER,
            )
        except Exception:  # noqa: BLE001
            log.exception(
                "body identity: state.%s could not be written; the minted id "
                "is per-process and will change on the next start",
                self.state_key,
            )
            return _mint(UNSTABLE_PREFIX), "unstable"
        return minted, "minted"


__all__ = [
    "BRAIN_ID_PREFIX",
    "BRAIN_ID_STATE_KEY",
    "UNSTABLE_PREFIX",
    "WRITER",
    "BrainIdentity",
]
