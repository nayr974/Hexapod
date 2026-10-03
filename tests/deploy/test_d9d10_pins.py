"""`deploy/model-performance-d9d10/`'s two pin manifests, verified against each
other and against the files on disk.

WHY THIS FILE EXISTS. The pins had NO GENERATOR AND NO VERIFIER anywhere in the
repo -- no Makefile target, no test, no `sha256sum -c` -- so three of the five
were stale from 2026-09-24's lint commits and nothing said so (CLAUDE.md,
2026-10-03). A PIN WITH NO VERIFIER PINS NOTHING. The directory is also
collected by nothing on its own account: `check_live.py` and `live_plan.py` are
not `test_*.py` and `testpaths = ["tests"]`, which is the same reason a brief
once asked an agent to "fix check_live.py:375" without anything being able to
notice if it had.

IT CHECKS CONSISTENCY, NOT PARTICULAR HASHES, and that is deliberate. No digest
is written down here. The manifests are required to agree with each other, to
agree with the bytes on disk, and to pin the same SET of files in the same
ORDER; a correct re-freeze of any of these files is therefore green without
touching this test, and a HALF-DONE re-freeze -- `SHA256SUMS` moved and
`final-hashes.json` left behind, or either manifest moved and the file not
rebuilt -- is red. A test that pinned the digests themselves would have to be
edited by the same hand, in the same commit, as the thing it is checking, which
is how an allowlist nobody re-derives hides a regression.

THE ONE THING THAT IS WRITTEN DOWN is the pinned SET itself, in `PINNED`. It has
to be: everything else is derived FROM the manifests, so dropping a file from
BOTH of them would otherwise be invisible -- the manifests would still agree
with each other and with disk, and the pin would simply have stopped covering a
file. Which files are pinned is a decision, not a detail, and it is the five
below. Neither README.md nor OPERATIONAL.md states the set, so there is no
in-tree source to derive it from; if one is added, this constant should be read
from it instead. (README.md's 2026-10-03 note NAMES the sixth file and says it
is pinned, but it does not state the set as a list a test could parse, so the
constant stays the written-down thing.)

NOTHING HERE TOUCHES THE BOX. It reads five repo files and two manifests.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

PINS = Path(__file__).resolve().parents[2] / "deploy" / "model-performance-d9d10"
SUMS = PINS / "SHA256SUMS"
FINAL = PINS / "final-hashes.json"

#: The pinned set, in the manifests' own order. See the docstring for why this
#: one list is written down while every digest is derived.
#:
#: SIX SINCE 2026-10-03, and the sixth is the reason this list is written down.
#: `record_gate.py` is what `check_live.py` imports to compare its two
#: `immutable-live-*.json` records -- and to WITHHOLD environment values while
#: naming the keys that moved. A pin that covered the importer and not the
#: imported would cover the shell and not the substance, and the substance here
#: is the REDACTOR: the one component in this package whose failure prints
#: Ryan's words. A transferred package verifiable except for its redactor is not
#: verified where it matters. Ruled by the tooling's owner, who owns that
#: decision; the agent that added the file declared the gap and did not take it.
#: It sits after `check_live.py` because that is what imports it: code first,
#: then the two documents.
PINNED = ("live_plan.py", "boot_actor.py", "check_live.py", "record_gate.py",
          "OPERATIONAL.md", "README.md")

#: `sha256sum`'s own output format: digest, TWO spaces, name. A single space is
#: what `sha256sum -c` rejects, and a `*` before the name is its binary-mode
#: marker, which these were not written with.
SUMS_LINE = re.compile(r"^(?P<digest>[0-9a-f]{64})  (?P<name>[^ *].*)$")


def read_sums() -> list[tuple[str, str]]:
    """`SHA256SUMS` as (name, digest) pairs IN FILE ORDER, format asserted."""
    raw = SUMS.read_bytes()
    assert raw, "SHA256SUMS is empty"
    assert raw.endswith(b"\n"), "SHA256SUMS must end with a newline"
    assert not raw.endswith(b"\n\n"), "a trailing blank line is not sha256sum output"
    text = raw.decode("utf-8")
    pairs: list[tuple[str, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        match = SUMS_LINE.match(line)
        assert match, f"SHA256SUMS:{lineno} is not `sha256sum` output: {line!r}"
        name = match.group("name")
        assert "/" not in name, f"SHA256SUMS:{lineno}: bare basenames only, got {name!r}"
        assert name == name.strip(), f"SHA256SUMS:{lineno}: {name!r} is padded"
        pairs.append((name, match.group("digest")))
    return pairs


def read_final() -> dict[str, dict]:
    raw = FINAL.read_bytes()
    assert raw.endswith(b"\n"), "final-hashes.json must end with a newline"
    return json.loads(raw.decode("utf-8"))


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------- the shapes


def test_both_manifests_exist():
    """The first thing a missing verifier cannot tell you."""
    assert SUMS.is_file(), SUMS
    assert FINAL.is_file(), FINAL


def test_sha256sums_is_plain_sha256sum_output():
    """Format, not content: two spaces, bare basenames, one line per file. The
    whole point of this format is that `sha256sum -c SHA256SUMS` works in that
    directory, and a single space or a `./` prefix breaks it silently."""
    pairs = read_sums()
    assert [name for name, _ in pairs] == list(PINNED), [name for name, _ in pairs]
    assert len({name for name, _ in pairs}) == len(pairs), "a name is pinned twice"


def test_final_hashes_json_has_exactly_frozen_and_pending():
    final = read_final()
    assert set(final) == {"frozen", "pending"}, sorted(final)
    assert final["pending"] == [], \
        "a non-empty `pending` means the freeze is not finished; this test is " \
        "not the place to decide that, but it is the place it stops being silent"
    assert isinstance(final["frozen"], dict)


def test_final_hashes_json_is_two_space_indented_with_a_trailing_newline():
    """The file is hand-edited during a re-freeze, so its serialisation is part
    of what gets checked: re-dumping the parsed object must reproduce the bytes.
    That catches a tab, a four-space indent, a reordering and a lost newline in
    one assertion, and it is why `json.dumps` is given the same `indent`."""
    raw = FINAL.read_bytes().decode("utf-8")
    assert json.dumps(read_final(), indent=2) + "\n" == raw


def test_the_frozen_block_names_the_pinned_set_in_order():
    """Order, not just membership: both manifests list the same five in the same
    sequence, so a diff of a re-freeze is a one-line diff per changed file and
    not a reshuffle nobody can read."""
    assert list(read_final()["frozen"]) == list(PINNED)


# ------------------------------------------------------------- the agreements


def test_the_two_manifests_agree_on_every_digest():
    """THE ONE-SIDED EDIT, which is the failure this file was asked for: a
    re-freeze that moved `SHA256SUMS` and left `final-hashes.json` behind."""
    assert dict(read_sums()) == read_final()["frozen"]


@pytest.mark.parametrize("name", PINNED)
def test_each_pinned_file_is_on_disk_and_matches_its_pin(name):
    """`sha256sum -c`, as a test. Parametrised so a red run names the file
    rather than the manifest: three of these were stale at once and a single
    assertion would have reported one."""
    path = PINS / name
    assert path.is_file(), f"{name} is pinned but not on disk"
    actual = sha256_of(path)
    assert dict(read_sums())[name] == actual, (
        f"{name} does not match SHA256SUMS; the file changed and the pin did not"
    )
    assert read_final()["frozen"][name] == actual, (
        f"{name} does not match final-hashes.json"
    )


def test_a_file_dropped_from_the_pin_would_be_caught():
    """The seen-to-fail receipt for the one hardcoded thing here. Everything
    else is derived from the manifests, so this is the assertion that notices a
    file leaving the pinned set entirely -- which is invisible to every check
    above, because the manifests would still agree with each other and with
    disk."""
    assert len(PINNED) == 6
    assert set(read_final()["frozen"]) == set(PINNED)
    assert {name for name, _ in read_sums()} == set(PINNED)


def test_the_manifests_are_not_pinning_themselves():
    """A manifest cannot contain its own digest, and a verifier that let one try
    would be unfalsifiable."""
    names = {name for name, _ in read_sums()} | set(read_final()["frozen"])
    assert SUMS.name not in names
    assert FINAL.name not in names


def test_the_pins_are_read_from_this_worktree():
    """The worktree receipt every `tools/`-adjacent test here carries: a run in a
    worktree must have measured THAT worktree's files."""
    assert PINS.parents[1] == Path(__file__).resolve().parents[2]
    assert (PINS.parents[1] / "Makefile").is_file()
