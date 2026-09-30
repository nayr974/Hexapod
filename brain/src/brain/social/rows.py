"""The `social` ledger rows' names, one constant per name, shared by writer and reader.

CLAUDE.md: "a reader and a writer share the key as one constant, never as two
strings." Every row here is written under `source = SOURCE` (migration 0018)
and carries kinds, rungs, times and target keys, never words
(`docs/architecture/social-autonomy-design.md`, 3.9).
"""

from __future__ import annotations

#: The ledger source (migration 0018). Kept out of recall's `LEDGER_SOURCES`.
SOURCE = "social"

#: A1: the gaze policy changed. Keys: `event`, `policy`, `from`, and `who`,
#: `dwell_s`, `ttl_s` when the policy carries them (`gaze_policy.describe`).
GAZE_POLICY = "social.gaze_policy"

#: The keys a `GAZE_POLICY` row may carry, for the round-trip test.
GAZE_POLICY_KEYS = frozenset({"event", "policy", "from", "who", "dwell_s", "ttl_s"})

__all__ = ["GAZE_POLICY", "GAZE_POLICY_KEYS", "SOURCE"]
