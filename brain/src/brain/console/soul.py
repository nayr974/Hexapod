"""TASK 257: `SOUL.md` read and written by Ryan's hand, through the console.

His ask, verbatim: *"I'd like to see and be able to edit the soul.md file
through the console"*.

**THE WRITE GOES OUTSIDE THE WORKTREE AND THAT IS THE WHOLE DESIGN.** The
live tree on gx10-1 takes commits by `git pull` ALONE (CLAUDE.md), so a
console write into `prompts/SOUL.md` would leave the tree dirty and break
every publish after it. The override lives under the state directory the
brain already owns, beside the wipe backups and the gaze file.

**THE MODEL STILL HAS NO PATH TO EITHER COPY.** Task 184 counted 26
filesystem-write primitives across the four src trees and 0 reaching
`prompts/`; `test_this_port_has_no_path_from_a_model_to_soul_md` pins that
the mind's weekly reflect has none. This module adds exactly one writer, and
it is behind the console's bearer token -- which is a hand, not a model.
Section 7.1's rule is that the identity files are Ryan's and a hand's, never
rewritten at runtime, and a console PUT is a hand.

**AND IT IS INERT UNTIL A RESTART, WHICH IS NOT A LIMITATION TO HIDE.**
`load_bootstrap` has one call site and runs once at boot, so an edit through
either door changes nothing until a gated restart. 257 does not change that;
what it adds is that the console can SEE the difference -- the GET compares
what the running brain loaded against what is on disk and says
`restart_required` -- so an unpublished edit is visible rather than inferred.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import os
import pathlib
from typing import Any

from ..context import bootstrap as _bootstrap

#: The file this route serves. ONE NAME, not a parameter: every other
#: identity file is reachable by the same mechanism (`load_bootstrap` takes
#: the override per file) and none of them is what Ryan asked for. A route
#: that took a filename would be a write primitive aimed at an arbitrary
#: path under the state directory, which is a larger thing than the ask.
NAME = "SOUL"

#: **THE SIZE BOUND, AND THE PREFIX IS WHAT PAYS.** The bootstrap files are
#: rendered into the system prefix on every turn, so a long SOUL.md is a cost
#: per turn and not per edit. 32 KiB is about four times the tracked
#: snapshot's 3,511 bytes -- room to write, far below the 150,000-character
#: `MAX_TOTAL_CHARS` that would silently TRUNCATE the file instead of
#: refusing it, which is the behaviour this bound exists to keep him out of.
MAX_BYTES = 32 * 1024

EVENT = "console.soul_write"


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def tree_path(prompts_root: str | pathlib.Path) -> pathlib.Path:
    return pathlib.Path(prompts_root) / f"{NAME}.md"


def override_path(state_dir: str | pathlib.Path | None = None) -> pathlib.Path:
    return _bootstrap.override_root(state_dir) / f"{NAME}.md"


def _read(path: pathlib.Path) -> tuple[str | None, str, int]:
    """`(text, sha, bytes)`, or `(None, "", 0)` when there is no readable file.

    None is ABSENT and distinct from an empty file, which reads as `("", the
    sha of nothing, 0)`. A caller deciding whether an override exists must
    not have to tell those apart by a byte count.
    """
    try:
        raw = path.read_bytes()
    except OSError:
        return None, "", 0
    return raw.decode("utf-8", "replace"), _sha(raw), len(raw)


def describe(loaded: Any, prompts_root: str | pathlib.Path,
             state_dir: str | pathlib.Path | None = None) -> dict[str, Any]:
    """What `GET /api/soul` answers.

    **THREE DIFFERENT THINGS, AND THE POINT IS THAT THEY CAN DISAGREE:**

    * what the RUNNING BRAIN loaded (`text`, `source`, `sha256`), taken from
      the `BootstrapFile` the assembler actually built its prefix from --
      never re-read from disk here, because re-reading would answer a
      question about the filesystem while claiming to answer one about the
      robot;
    * what is on disk in the OVERRIDE now (`override`);
    * what is in the TREE now (`tree`), the snapshot of record.

    `restart_required` is true when the effective text and the override on
    disk differ -- which is exactly the state an edit leaves until a gated
    restart, and the state Ryan would otherwise have to infer.
    """
    eff_text, eff_sha, eff_bytes, eff_source = "", "", 0, "tree"
    for f in loaded or ():
        if getattr(f, "name", "") == NAME:
            eff_text = f.text
            eff_sha = getattr(f, "sha256", "") or _sha(f.text.encode("utf-8"))
            eff_bytes = getattr(f, "bytes", 0) or len(f.text.encode("utf-8"))
            eff_source = getattr(f, "source", "tree")
            break

    o_text, o_sha, o_bytes = _read(override_path(state_dir))
    t_text, t_sha, t_bytes = _read(tree_path(prompts_root))

    return {
        "name": NAME,
        "text": eff_text,
        "source": eff_source,
        "sha256": eff_sha,
        "bytes": eff_bytes,
        "override": {"exists": o_text is not None, "sha256": o_sha,
                     "bytes": o_bytes},
        "tree": {"exists": t_text is not None, "sha256": t_sha,
                 "bytes": t_bytes},
        #: **COMPARED AGAINST WHAT IS LOADED, NOT AGAINST THE TREE.** An
        #: override identical to the running text needs no restart even
        #: though it differs from the tree; an override that differs from
        #: the running text does, whatever the tree says.
        "restart_required": bool(o_text is not None and o_sha != eff_sha),
        "max_bytes": MAX_BYTES,
    }


def tree_text(prompts_root: str | pathlib.Path) -> str:
    """`GET /api/soul?source=tree`: the way back. The route never DELETES an
    override -- the undo is a PUT of this text, which leaves the same audit
    trail as any other edit rather than a silent reversion."""
    text, _, _ = _read(tree_path(prompts_root))
    return text or ""


class SoulWriteError(ValueError):
    """Refused before anything was written. Carries the status to answer."""

    def __init__(self, status: int, message: str, detail: dict[str, Any] | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.detail = detail or {}


def write_override(text: str, state_dir: str | pathlib.Path | None = None,
                   *, now: _dt.datetime | None = None) -> dict[str, Any]:
    """Write `<state>/prompts/SOUL.md` ATOMICALLY, keeping the previous copy.

    **ATOMIC MEANS A TEMP FILE IN THE SAME DIRECTORY AND `os.replace`.** Not
    for tidiness: a partial write here is a partial IDENTITY, and the brain
    reads this file at boot without a second opinion. `os.replace` is atomic
    within a filesystem, which is why the temp file cannot go to `/tmp`.

    **THE PREVIOUS OVERRIDE IS KEPT AND NOTHING IN THIS MODULE DELETES ONE.**
    `SOUL.<utc stamp>.md` beside it. The route has no delete and the way back
    is a PUT of the tree copy, so every state this file has ever been in is
    recoverable by a hand and none of it by a model.
    """
    raw = text.encode("utf-8")
    if not text.strip():
        raise SoulWriteError(422, "SOUL.md may not be empty")
    if len(raw) > MAX_BYTES:
        raise SoulWriteError(
            413,
            f"SOUL.md is {len(raw)} bytes and the bound is {MAX_BYTES}: the "
            "bootstrap is rendered into the prefix on every turn, so this is "
            "a cost per turn and not per edit",
            {"bytes": len(raw), "max_bytes": MAX_BYTES})

    path = override_path(state_dir)
    sha = _sha(raw)
    previous, prev_sha, _ = _read(path)

    #: A BYTE-IDENTICAL BODY IS A NO-OP AND SAYS SO. Not an error: a console
    #: that re-saves an untouched editor has not asked for anything, and
    #: writing would spend a kept copy and a ledger row on nothing.
    if previous is not None and prev_sha == sha:
        return {"written": False, "sha256": sha, "bytes": len(raw),
                "kept": None, "note": "identical to the override on disk"}

    path.parent.mkdir(parents=True, exist_ok=True)
    kept: str | None = None
    if previous is not None:
        stamp = (now or _dt.datetime.now(_dt.UTC)).strftime("%Y%m%dT%H%M%SZ")
        keep = path.with_name(f"{NAME}.{stamp}.md")
        keep.write_bytes(previous.encode("utf-8"))
        kept = keep.name

    tmp = path.with_name(f".{NAME}.md.tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, path)
    return {"written": True, "sha256": sha, "bytes": len(raw), "kept": kept,
            #: BRIEF 686: the 04:00 rebuild re-reads the identity files.
            "note": "stored; takes effect at 04:00, or at a restart"}


# ================================================== BRIEF 686: a living soul

def reseal(store: Any, state_dir: str | pathlib.Path | None = None,
           *, now: float | None = None) -> dict[str, Any]:
    """The 04:00 rebuild's soul step: every APPROVED change the robot's soul
    faculty proposed (`mind.selfhood.apply_approved`), written by THIS
    module's one writer, so the copy before is kept beside it exactly as his
    own edits are. A write refused for its size leaves the old soul standing.
    """
    import time

    from mind import selfhood

    try:
        return selfhood.apply_approved(
            store, lambda text: write_override(text, state_dir),
            now=time.time() if now is None else now)
    except SoulWriteError as exc:
        return {"applied": 0, "why": exc.message}


def note_put(store: Any, text: str, *, now: float | None = None) -> dict[str, Any]:
    """His PUT, told to the self-ledger: the sentences he wrote are HIS and
    the robot never changes or drops them (brief 686 (6))."""
    import time

    from mind import selfhood

    return selfhood.note_hand_edit(store, text, now=time.time() if now is None else now)


def restore(store: Any, n: int, state_dir: str | pathlib.Path | None = None,
            *, now: float | None = None) -> dict[str, Any]:
    """Any kept version back, by his hand (brief 686 (6))."""
    import time

    from mind import selfhood

    return selfhood.restore(store, n, lambda text: write_override(text, state_dir),
                            now=time.time() if now is None else now)
