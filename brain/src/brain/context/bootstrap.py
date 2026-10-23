"""The static bootstrap files: the head of the stable prefix.

`docs/rules/brain-core.md` section 8, "Static bootstrap order": ``AGENTS,
SOUL, TOOLS, IDENTITY, USER, HEARTBEAT, BOOTSTRAP, MEMORY``, port note
"verbatim order; drop the OpenClaw wrapper text". The order is carried whole
and the loader takes the files that exist, so `prompts/` holding only the
first five (task 08) needs no second list.

Two rule port-notes are honoured here rather than the RRRobot values:

* the ``# Project Context`` wrapper is dropped (rule: "drop"); the per-file
  ``## NAME.md`` header is kept, so a file's own text is still attributable
  inside the prompt;
* the 150,000-char total cap is kept only as a runaway guard. The real
  budget is tokens, and it is spent by `align.PrefixAligner`
  (REWRITE-PLAN 6.1: "the stable prefix must end on a block boundary").
"""

from __future__ import annotations

import dataclasses
import hashlib
import pathlib

ORDER = ("AGENTS", "SOUL", "TOOLS", "IDENTITY", "USER", "HEARTBEAT", "BOOTSTRAP", "MEMORY")

# Per-session-type filter, rules section 8. Only `main` is used this slice;
# the other two arrive with the inner voice and the scheduler.
FILTERS = {
    "main": set(ORDER),
    "cron": {"AGENTS", "TOOLS", "SOUL", "IDENTITY", "USER"},
    "subagent": {"AGENTS", "TOOLS"},
}

MAX_TOTAL_CHARS = 150_000


@dataclasses.dataclass(frozen=True)
class BootstrapFile:
    """One loaded bootstrap file, in prompt order."""

    name: str
    path: pathlib.Path
    text: str
    #: TASK 257: WHICH COPY THIS IS, and the digest of what was loaded.
    #:
    #: `tree` is `prompts/<NAME>.md`, the snapshot of record that git
    #: carries; `override` is `<state>/prompts/<NAME>.md`, written by Ryan's
    #: hand through the console and living OUTSIDE the worktree -- because
    #: the live tree takes commits by `git pull` alone, so a console write
    #: into it would dirty the tree and every publish after.
    #:
    #: **THE SOURCE IS RECORDED RATHER THAN DERIVED FROM THE PATH.** A reader
    #: asking "is the robot running Ryan's edit or the snapshot" must not
    #: have to parse a filename to find out, and `/health` publishes this
    #: field; a path comparison at the reader would be a second place for
    #: the rule to live.
    source: str = "tree"
    sha256: str = ""
    bytes: int = 0


#: TASK 257: where Ryan's edits live, OUTSIDE the worktree.
#:
#: The live tree on gx10-1 receives commits by `git pull` ALONE (CLAUDE.md),
#: so a console write into `prompts/SOUL.md` would leave the tree dirty and
#: break every publish after it. The override directory is under the state
#: directory the brain already owns, which is also where the wipe backups and
#: the gaze and onset files go.
OVERRIDE_DIRNAME = "prompts"
STATE_DIR = "~/.local/state/hexapod"


def override_root(state_dir: str | pathlib.Path | None = None) -> pathlib.Path:
    """`<state>/prompts`, expanded. One spelling, because three will read it."""
    base = pathlib.Path(state_dir).expanduser() if state_dir is not None \
        else pathlib.Path(STATE_DIR).expanduser()
    return base / OVERRIDE_DIRNAME


def _digest(text: str) -> tuple[str, int]:
    """The sha256 and byte count of what was LOADED, not of the file.

    They are the same today and would stop being so the moment `max_total`
    truncates: the digest must describe the text that reaches the prompt,
    because that is what a reader comparing a running brain against a file
    on disk is actually asking about.
    """
    raw = text.encode("utf-8")
    return hashlib.sha256(raw).hexdigest(), len(raw)


def load_bootstrap(root: str | pathlib.Path, session_type: str = "main",
                   *, max_total: int = MAX_TOTAL_CHARS,
                   state_dir: str | pathlib.Path | None = None
                   ) -> list[BootstrapFile]:
    """The bootstrap files, in ORDER, skipping the absent ones.

    **TASK 257: AN OVERRIDE UNDER `<state>/prompts/` WINS OVER THE TREE**,
    per file and only when it exists. The tree copy stays the snapshot of
    record and is never written at runtime -- 184's pin that no src-tree
    write primitive reaches `prompts/` is unchanged, and the console's write
    goes to the override directory, which no model-reachable path names
    either.

    Read ONCE at boot, by one call site (`context/assembly.py`), so an edit
    through either door is inert until a gated restart. That is the existing
    rule and 257 does not change it; what 257 adds is that the console can
    SEE the difference (`restart_required`) rather than leaving Ryan to
    infer it.
    """
    ws = pathlib.Path(root)
    over = override_root(state_dir)
    allow = FILTERS.get(session_type, FILTERS["main"])
    out: list[BootstrapFile] = []
    total = 0
    for name in ORDER:
        if name not in allow:
            continue
        #: THE OVERRIDE FIRST, AND ONLY IF IT READS. A file that exists and
        #: cannot be read falls through to the tree rather than dropping the
        #: file: the identity files are what the robot is, and an unreadable
        #: edit must not be able to delete one.
        path = ws / f"{name}.md"
        source = "tree"
        text: str | None = None
        candidate = over / f"{name}.md"
        try:
            text = candidate.read_text(encoding="utf-8")
            path, source = candidate, "override"
        except OSError:
            text = None
        if text is None:
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
        if not text.strip():
            continue
        remaining = max_total - total
        if remaining <= 0:
            break
        text = text[:remaining]
        total += len(text)
        sha, size = _digest(text)
        out.append(BootstrapFile(name=name, path=path, text=text,
                                 source=source, sha256=sha, bytes=size))
    return out


def render_bootstrap(files: list[BootstrapFile]) -> str:
    """The bootstrap files as one system-message body."""
    return "\n\n".join(f"## {f.name}.md\n{f.text.strip()}" for f in files)
