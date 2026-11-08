"""Task 110 B.1's header, made the only one by brief 383, its token length held.

Results 109 B: what loses is the robot's own last LINE, and the cheapest
suspect was the filler header, whose last instruction was **"ignore it"**, a
few tokens before the user's new line. 110 B.1 built the header that says
the conversation continues after the padding, behind
`BRAIN_ALIGN_HEAD_CONTINUES`; the switch was absent live, and on 2026-11-07
gx10-2's read of the 04:19Z exchange found the newest unsealed turns sitting
AFTER a filler that said "ignore it" on every turn. Brief 383 retires the
switch: the forward-pointing header is the only one.

**Its token length must not move**, and that is not a style point: the header
sits inside every filler run, so its length is what the filler makes up for.
Brief 384 (planning's addition) replaced the sentence with planning's own,
verbatim, in the unchanged frame: 33 tokens, the nearest to 34 that fits.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from brain.context import align

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import declared_tokenizers as dt  # noqa: E402

#: **TASK 160 PART B: THE DECLARED SET, with the glob kept as DISCOVERY.**
#:
#: This was `sorted(glob.glob(".../models--*Qwen*/snapshots/*/tokenizer.json"))`
#: parametrized directly, so the gate's case count was a function of which Qwen
#: repos happened to be cached: 4 here against 1 on gx10-1 at the same commit
#: on 2026-10-13, the whole of a 3-test difference between the boxes' collected
#: totals that cost two sessions nine dead hypotheses, and it MOVED under the
#: decision-57 cache sweep with nothing recording that the coverage had changed.
#:
#: Now the parametrize is over `dt.DECLARED` -- the repos the assertion is
#: ABOUT, each with its reason in `tools/declared_tokenizers.py` -- and a
#: declared repo with no snapshot here SKIPS BY NAME from inside the test. So
#: the collected count is `len(DECLARED)` on every box and the difference lands
#: in skip lines rather than in the total.
TOKENIZERS = tuple(dt.DECLARED)


def _count(path: str, text: str) -> int:
    from tokenizers import Tokenizer

    return len(Tokenizer.from_file(path).encode(text, add_special_tokens=False).ids)


#: The header retired by brief 383, kept HERE ONLY as the yardstick for the
#: token-length argument: 34 under every declared tokenizer.
RETIRED_HEAD = ("\n\n## Block alignment filler\n\n(Padding only, so the stable prefix above "
                "ends on a whole attention block. It carries no instruction and no content; "
                "ignore it.)\n")
RETIRED_TOKENS = 34
#: BRIEF 384: planning's sentence, verbatim, in the unchanged frame. 34 does
#: not fit it; 33 is the nearest, one filler word more and never a boundary.
HEAD_TOKENS = 33
#: 395 stage (ii): a tokenizer that is not Qwen's counts its own numbers.
#: Gemma 4 (nvidia/Gemma-4-26B-A4B-NVFP4 @ a19cfe00, tokenizer.json
#: cc8d3a0c, identical to Google's): 34 and 34, counted on gx10-2
#: 2026-11-08. Its block is 32, so the header costs more than a block and
#: the skip it forces is structural (`align.PrefixAligner.align`).
TOKENS_BY_REPO = {"nvidia/Gemma-4-26B-A4B-NVFP4": (34, 34)}
PLANNING_SENTENCE = ("The lines above are the conversation so far, both sides, in "
                     "order; the sealed part ends here and the newest lines follow.")


@pytest.mark.parametrize("repo", TOKENIZERS, ids=lambda r: r.split("/")[-1])
def test_the_header_holds_its_token_length(repo):
    """THE COST ARGUMENT, MEASURED. A header one token longer is one filler
    word fewer, which is free; a header that pushes the run across a block
    boundary is not. Counted under the real tokenizer rather than eyeballed.

    The skip is INSIDE the test and names the repo, so `-rs` reads
    "declared <repo>: no snapshot on this box" rather than a count a reader of
    the other box's receipt cannot reconcile.
    """
    resolved = dt.resolve(repo)
    if resolved is None:
        pytest.skip(f"declared {repo}: no snapshot on this box")
    path = str(resolved)
    old = _count(path, RETIRED_HEAD)
    new = _count(path, align.ALIGN_HEAD)
    want_old, want_new = TOKENS_BY_REPO.get(repo, (RETIRED_TOKENS, HEAD_TOKENS))
    assert old == want_old
    assert new == want_new, (
        f"the header is {new} tokens, not {want_new}; it sits inside every "
        f"filler run and its length is what the filler makes up for")


def test_the_header_is_planning_s_sentence_in_its_frame():
    """BRIEF 384: the header says what is above (both sides, in order), that
    the sealed part ends there, and that the newest lines follow."""
    assert align.ALIGN_HEAD == (
        f"\n\n## Block alignment filler\n\n({PLANNING_SENTENCE})\n")
    text = align.ALIGN_HEAD.lower()
    assert "both sides" in text and "newest lines follow" in text


def test_it_does_not_end_by_telling_the_model_to_ignore_something():
    """The suspicion itself: the retired header's LAST instruction was
    `ignore it`, a few tokens before the user's new line."""
    assert "ignore" not in align.ALIGN_HEAD.lower()
    assert "ignore" not in align.align_filler(5).lower()
    #: and the last clause points FORWARD
    tail = align.ALIGN_HEAD.strip().rstrip(".)").split(";")[-1].lower()
    assert tail.endswith("follow")


def test_the_switch_is_retired_not_defaulted(monkeypatch):
    """No arm is left to select: the env name the switch read changes
    nothing, whatever it is set to, and the module no longer declares it."""
    assert not hasattr(align, "ALIGN_HEAD_ENV")
    assert not hasattr(align, "ALIGN_HEAD_CONTINUES")
    for value in ("0", "1", ""):
        monkeypatch.setenv("BRAIN_ALIGN_HEAD_CONTINUES", value)
        assert align.align_head() == align.ALIGN_HEAD
        assert align.align_filler(4).startswith(align.ALIGN_HEAD)


def test_the_filler_is_still_deterministic_and_prefix_stable():
    """`align_filler(w)` must stay a prefix of `align_filler(w + 1)` -- the
    aligner's own invariant, which a header swap must not break."""
    assert align.align_filler(7).rstrip("\n") in align.align_filler(8)
    assert align.align_filler(0) == ""
    assert align.align_filler(5) == align.align_filler(5)


# ---------------------------------------- TASK 160 B: the population, declared


def test_AN_UNDECLARED_QWEN_TOKENIZER_IS_REPORTED_AND_DOES_NOT_RED_THE_GATE():
    """A HINT, never a failure, and that asymmetry is the point.

    A new checkpoint arriving on one box must not red the other -- that is the
    fault this part exists to remove, in the opposite direction. So the glob's
    extra finds are named in the population line and this test passes; adding
    them to the parametrize automatically would put the coverage straight back
    under the filesystem's control.
    """
    extra = dt.undeclared()
    assert isinstance(extra, list)
    #: The report reaches the receipt through the population line, which is
    #: asserted to carry it rather than trusted to.
    if extra:
        assert "undeclared present" in dt.population(), dt.population()


def test_THE_POPULATION_LINE_NAMES_DECLARED_RESOLVED_AND_SKIPPED():
    """The line a reader of the OTHER box's receipt reconciles from.

    `len(DECLARED)` is the collected count on every box; this line says how
    many of them resolved here and names the ones that did not. Nine dead
    hypotheses went into a 3-test difference that this one line states.
    """
    line = dt.population()
    assert f"{len(dt.DECLARED)} declared" in line, line
    resolved = sum(1 for r in dt.DECLARED if dt.resolve(r) is not None)
    assert f"{resolved} resolved" in line, line
    assert f"{len(dt.DECLARED) - resolved} skipped by name" in line, line


def test_A_DECLARED_REPO_WITH_NO_SNAPSHOT_SKIPS_BY_NAME(tmp_path):
    """Driven on a tmp_path hub, both ways, because the real hub has all four.

    The hub root is a PARAMETER with the real path as its default (the
    pipeline-default rule): a resolver only ever pointed at a complete hub has
    never had its miss read, and the miss is the case the two boxes differ on.
    """
    hub = tmp_path / "hub"
    repo = next(iter(dt.DECLARED))
    snap = hub / dt.hub_dir(repo) / "snapshots" / "deadbeef"
    snap.mkdir(parents=True)
    #: Present, then absent, on the SAME declared repo.
    (snap / "tokenizer.json").write_text("{}")
    assert dt.resolve(repo, hub) == snap / "tokenizer.json"
    (snap / "tokenizer.json").unlink()
    assert dt.resolve(repo, hub) is None
    line = dt.population(hub)
    assert f"{len(dt.DECLARED)} declared" in line, line
    assert "0 resolved" in line, line
    assert repo in line, line


def test_AN_UNDECLARED_REPO_ON_A_TMP_HUB_IS_FOUND_AND_NAMED(tmp_path):
    """The reporter's positive arm, built rather than waited for.

    Nothing undeclared is present on this box today (the two Qwen TTS repos
    ship no `tokenizer.json` at all), so the branch would otherwise be an
    untested one -- and an instrument never seen to fire is not an instrument.

    **CORRECTION, 2026-10-15: IT HAS NOW FIRED IN PRODUCTION, ON THE OTHER
    BOX.** 194 stage 1 downloaded `nvidia/Qwen3.8-Flash-Next-FP4-Local`
    (revision b9ce18a6) to gx10-1 at 22:52Z, and from that moment the glob
    found a Qwen repo shipping a `tokenizer.json` that `DECLARED` did not
    name, so `population()`'s `if extra:` branch executed on a real hub for
    the first time and printed it. The repo is declared as of 193 step 0, so
    the branch is quiet again there.

    That is the whole argument for this arm, now with a subject: between
    `undeclared()` returning `[]` because nothing is undeclared and returning
    `[]` because the reporter is broken, no production reading could ever have
    told the difference -- and the day the difference mattered was a day
    nobody was watching this line. A pinned-set test that never sees an extra
    is indistinguishable from one that cannot see one.

    The arm stays SYNTHETIC rather than being re-pointed at the real hub: a
    checkpoint arriving is exactly the event that must not change what this
    test covers, which is the fault the declared set exists to end.
    """
    hub = tmp_path / "hub"
    snap = hub / "models--someone--Qwen9-Imaginary" / "snapshots" / "cafe"
    snap.mkdir(parents=True)
    (snap / "tokenizer.json").write_text("{}")
    assert dt.undeclared(hub) == ["models--someone--Qwen9-Imaginary"]
    assert "1 undeclared present" in dt.population(hub), dt.population(hub)


def test_THE_DECLARED_SET_IS_NOT_THE_GLOBS_ANSWER_AND_THAT_IS_DELIBERATE():
    """The pin against a well-meant "modernisation" back to the glob.

    Every declared repo carries a reason, and the set is NOT required to equal
    what is on the box -- that equality is exactly what made the coverage
    unversioned. What IS required: each entry names a repo in the hub's own
    spelling, so a typo cannot read as "not on this box" for ever.
    """
    for repo, reason in dt.DECLARED.items():
        assert "/" in repo, f"{repo} is not an org/name repo id"
        assert dt.hub_dir(repo).startswith("models--"), repo
        assert len(reason) > 40, f"{repo}'s reason is too thin to maintain"
