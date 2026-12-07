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
import os
import pathlib
import re
from collections.abc import Mapping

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
#: The production spelling, kept when a test repoints `STATE_DIR`: what the
#: under-test refusal compares against.
STATE_DIR_LIVE = STATE_DIR


#: Where `override_root` points under a test run instead of the live state
#: dir: a path that never exists, so `load_bootstrap` reads the tree copy and
#: a console write there fails rather than editing the box's own prompts.
UNDER_TEST_ROOT = pathlib.Path("/nonexistent-hexapod-under-test") / OVERRIDE_DIRNAME


def _live_state_dirs() -> list[pathlib.Path]:
    """The live state dir as `HOME` spells it now, and as the passwd entry
    does, so a test that moves `HOME` cannot slip past the refusal."""
    out = [pathlib.Path(STATE_DIR_LIVE).expanduser()]
    try:
        import pwd

        home = pwd.getpwuid(os.getuid()).pw_dir
        out.append(pathlib.Path(home) / STATE_DIR_LIVE.removeprefix("~/"))
    except (ImportError, KeyError):  # pragma: no cover - no passwd entry
        pass
    return [p.resolve() for p in out]


def override_root(state_dir: str | pathlib.Path | None = None) -> pathlib.Path:
    """`<state>/prompts`, expanded. One spelling, because three will read it.

    **UNDER A TEST RUN IT IS NEVER THE LIVE ONE** (land 664, 662d's way:
    `camera_heal.under_test`, unliftable). gx10-1 carries Ryan's live SOUL
    override there, and a test that assembled a prompt on its own fixture
    soul read it instead. Under test a root inside the live state dir is
    answered with `UNDER_TEST_ROOT`, which does not exist, so the tree copy is
    used. **Off test nothing changes**: the same path as before is returned.
    """
    base = pathlib.Path(state_dir).expanduser() if state_dir is not None \
        else pathlib.Path(STATE_DIR).expanduser()
    root = base / OVERRIDE_DIRNAME
    from ..body import camera_heal

    if camera_heal.under_test():
        resolved = root.resolve()
        if any(resolved.is_relative_to(live) for live in _live_state_dirs()):
            return UNDER_TEST_ROOT
    return root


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


#: BRIEF 436: THE STABLE PREFIX'S ONE ELASTIC SPAN, MARKED BY ITS AUTHOR.
#: A prompt file wraps one sentence or list in ``<!-- elastic -->`` ...
#: ``<!-- /elastic -->`` and brackets the words that may go in ``{~ ~}``
#: (a list's trailing examples, say). Rendered whole, the markers and the
#: brackets vanish and the text is what it was; when a seal would skip a
#: block, `PrefixAligner.align` asks for the span with its last `k` parts
#: left out (`render_elastic(text, k)`), so the words cut are the author's
#: choice and never the code's.
ELASTIC_OPEN = "<!-- elastic -->"
ELASTIC_CLOSE = "<!-- /elastic -->"
_ELASTIC = re.compile(re.escape(ELASTIC_OPEN) + r"(.*?)" + re.escape(ELASTIC_CLOSE), re.S)
_OPTIONAL = re.compile(r"\{~(.*?)~\}", re.S)


def count_elastic_spans(text: str) -> int:
    """How many marked spans `text` carries; the assembler uses one or none."""
    return len(_ELASTIC.findall(text))


def elastic_parts(text: str) -> int:
    """The droppable parts in `text`'s first span (0 without one)."""
    found = _ELASTIC.search(text)
    return len(_OPTIONAL.findall(found.group(1))) if found else 0


def render_elastic(text: str, drop: int = 0) -> str:
    """`text` with its markers gone and the first span's last `drop` parts
    left out; every other part keeps its words. Text without a marker is
    returned unchanged."""
    if ELASTIC_OPEN not in text and "{~" not in text:
        return text
    first = [True]

    def span(m: re.Match[str]) -> str:
        body = m.group(1)
        if not first[0]:
            return _OPTIONAL.sub(lambda o: o.group(1), body)
        first[0] = False
        keep = len(_OPTIONAL.findall(body)) - max(0, drop)
        seen = [0]

        def part(o: re.Match[str]) -> str:
            seen[0] += 1
            return o.group(1) if seen[0] <= keep else ""
        return _OPTIONAL.sub(part, body)
    return _ELASTIC.sub(span, text)


def render_bootstrap(files: list[BootstrapFile],
                     variables: Mapping[str, str] | None = None,
                     elastic_drop: int = 0) -> str:
    """The bootstrap files as one system-message body.

    **BRIEF 430: `{{name}}` IS A VALUE RENDERED ONCE, AT THE SEAL.** A file may
    name a variable (`prompts/TOOLS.md` names `{{camera_look}}`, the camera's
    measured duration); the caller reads every value once at boot and this
    fills them. The rendered body is what the prefix is aligned on, so a value
    never moves mid-boot. The `BootstrapFile.text` and its digest stay the
    file's own bytes, which is what `/health` and the console compare.
    """
    return "\n\n".join(render_section(f, variables, elastic_drop) for f in files)


#: BRIEF 865: the identity file a position call opens with (the soul).
SOUL = "SOUL"


def soul_section(files: list[BootstrapFile] | tuple[BootstrapFile, ...],
                 variables: Mapping[str, str] | None = None) -> str:
    """BRIEF 865: the soul's `## SOUL.md` section exactly as the prompt head
    the mull carries renders it (`render_section` over the files the
    assembler loaded, its override and night re-seal included), or "" when
    none is loaded. Pure."""
    f = next((f for f in files or () if f.name == SOUL), None)
    return render_section(f, variables) if f is not None else ""


def render_section(f: BootstrapFile, variables: Mapping[str, str] | None = None,
                   elastic_drop: int = 0) -> str:
    """One file's `## NAME.md` section, its `{{name}}` values filled.

    The one spelling of a section: the console's Prompt tab counts the
    sections one at a time and must count the bytes the seal carries.
    """
    body = f"## {f.name}.md\n{render_elastic(f.text.strip(), elastic_drop)}"
    for name, value in (variables or {}).items():
        body = body.replace("{{" + name + "}}", value)
    return body
