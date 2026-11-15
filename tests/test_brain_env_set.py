"""`tools/brain_env_set.py` IS SEEN TO FAIL BEFORE A PERMISSION RULE TRUSTS IT.

The tool's purpose is to be the SUBJECT of a `permissions.allow` rule, so that
setting a key in gx10-1's secret store costs no round trip through Ryan while
the blast radius stays the tool's own contract. That makes the CONTRACT -- not
the happy path -- the thing under test: a rule naming this tool is trusting that
it cannot print a token, cannot clobber a line it was not asked about, cannot
write a credential by a slip in a one-word command, and cannot leave a
half-written secret store behind. Every arm below names the MUTATION of the tool
it reds on, and each was driven to that red before this file was believed.

**THE KEY RULE IS A FLAG, NOT A LIST**, on Ryan's instruction of 2026-10-30 ("I
do not want to hand edit the .env file at any point, you need to own it"): any
valid env name is settable, and a credential-shaped NAME needs `--secret`. The
arms that pinned the two earlier shapes -- a nine-knob frozenset, then a
`BRAIN_*` namespace plus a suffix denylist -- are gone with them.

**NOTHING HERE TOUCHES THE REAL `brain.env`.** Every arm builds its own file
under `tmp_path` and passes `--path`; the default is asserted only by its SHAPE
and never exercised. The fixture carries a FAKE secret
(`CONSOLE_TOKEN=not-a-real-token-335`) precisely so that
`test_the_output_carries_NO_LINE_FROM_THE_FILE` has something to look for.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "brain_env_set.py"

sys.path.insert(0, str(REPO / "tools"))
import brain_env_set as bes  # noqa: E402

#: **THE TREE UNDER TEST IS THIS TREE, ASSERTED AND NOT ASSUMED.** A bare
#: `pytest` from a worktree without `PYTHONPATH` silently exercises the LIVE
#: tree, which this repo has paid for on both boxes. The root is DERIVED from
#: this file, never spelled -- a spelled worktree root can only ever be true in
#: the tree that wrote it (`tests/test_no_worktree_root_is_spelled.py`).
assert pathlib.Path(bes.__file__).resolve() == TOOL.resolve(), (
    f"brain_env_set resolved to {bes.__file__}, not {TOOL}")

#: The fake secret already in the fixture. Not a real token, and the string the
#: printing arm hunts for.
FAKE_TOKEN = "not-a-real-token-335"

#: The fake secret a `--secret` write SETS. Distinct from the one in the file,
#: because "nothing from the file is printed" and "the new value is not echoed
#: either" are two readings and one string could not tell them apart.
NEW_TOKEN = "rotated-token-9f3c-NOT-ECHOED"

#: The fixture, byte-exact and the subject of every `byte-identical` assertion.
#: Note the two deliberate shapes: a LEADING-BLANK assignment (which `systemd`'s
#: `EnvironmentFile=` and `deploy/speech-arm.sh` both accept) and a
#: COMMENTED-OUT `BRAIN_MIND_ACTIVITIES` (which is NOT an assignment, so the
#: append arm must append rather than uncomment).
FIXTURE = (
    "# gx10-1 brain env (fixture, not the real store)\n"
    f"CONSOLE_TOKEN={FAKE_TOKEN}\n"
    "ROON_TOKEN=also-not-a-real-token-xyz\n"
    "BRAIN_PORT=18792\n"
    "BRAIN_MIND_GOALS=1\n"
    "  BRAIN_FIRST_CLAUSE_MIN_S=2.0\n"
    "# BRAIN_MIND_ACTIVITIES=1   commented out on purpose\n"
)

#: Every non-blank line of the fixture, as the printing arm's needle set. A line
#: of the secret store reaching this tool's output -- on ANY path, including a
#: refusal -- is the one failure that would make the permission rule a lie.
FIXTURE_LINES = tuple(line.strip() for line in FIXTURE.splitlines() if line.strip())


def _env_file(tmp_path: pathlib.Path, text: str = FIXTURE,
              mode: int = 0o600, name: str = "brain.env") -> pathlib.Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    """Drive the tool THROUGH ITS REAL ENTRY POINT, argv and exit code included.

    An in-process `main()` call would skip `argparse`, the `__main__` guard and
    the exit code, which are three of the things a permission rule rests on.
    """
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, check=False)


def _dir_entries(path: pathlib.Path) -> set[str]:
    return {p.name for p in path.iterdir()}


# ================================================== the key rule: shape + flag

def test_the_DEFAULT_PATH_FOLLOWS_THE_HOME_IT_RUNS_UNDER(tmp_path):
    """The one place the default is spelled, and it is DERIVED, not a literal.

    **DRIVEN UNDER A CHANGED `HOME`, which is the only reading no spelling can
    fool.** The first version of this arm asserted `startswith(expanduser("~"))`
    and scanned the source for `"/home/"`, and the mutation sweep walked through
    it: `os.path.join("/home", "ryan", ...)` contains neither substring and this
    box's `~` is that very path, so an absolute literal passed both halves. A
    tool that can only be right on one box is exactly what
    `tests/test_no_worktree_root_is_spelled.py` exists for, so the arm now
    CHANGES the subject's `HOME` and reads the constant back out of a fresh
    interpreter.

    MUTATION IT REDS ON: any absolute literal for `DEFAULT_PATH`, however it is
    spelled -- one string, an `os.path.join` of its parts, or a `Path("/")`
    chain -- because none of them moves when `HOME` does.
    """
    out = subprocess.run(
        [sys.executable, "-c", "import brain_env_set as b; print(b.DEFAULT_PATH)"],
        capture_output=True, text=True, check=True,
        env={**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(REPO / "tools")})
    assert out.stdout.strip() == str(tmp_path / ".config" / "hexapod" / "brain.env")
    #: And in THIS process, where `HOME` is the box's own, the shape is the one
    #: `deploy/brain.service` and `deploy/speech-arm.sh` both name.
    assert bes.DEFAULT_PATH.endswith(os.path.join(".config", "hexapod", "brain.env"))
    assert bes.DEFAULT_PATH.startswith(os.path.expanduser("~") + os.sep)
    assert "expanduser" in TOOL.read_text(encoding="utf-8")


@pytest.mark.parametrize("key", [
    "BRAIN_MIND_NEVER_SEEN_BEFORE",   # a knob nobody has committed
    "BRAIN_GATE_SOMETHING_NEW",       # another namespace, same answer
    "MIND_WITHOUT_THE_BRAIN_PREFIX",  # outside BRAIN_* entirely
    "lowercase_is_a_legal_env_name",
    "_LEADING_UNDERSCORE",
    "X",
])
def test_ANY_valid_env_name_is_accepted_and_appended(tmp_path, key):
    """No allowlist and no namespace: a key never seen before works first try.

    MUTATION IT REDS ON: reintroduce either superseded shape -- a frozenset of
    settable knobs, or `KEY_RE = ^BRAIN_[A-Z0-9_]{1,60}$` -- and four of these
    six are refused. That is the whole of Ryan's instruction: a key this tool
    refuses is a key he has to hand-edit into a file full of secrets.
    """
    path = _env_file(tmp_path)
    before = path.read_text(encoding="utf-8")
    out = _run(key, "7", "--path", str(path))
    assert out.returncode == 0, (key, out.stderr)
    assert path.read_text(encoding="utf-8") == before + f"{key}=7\n"
    assert "replaced=0 appended=1" in out.stdout


@pytest.mark.parametrize("key", [
    "HAS-A-DASH",
    "9_LEADS_WITH_A_DIGIT",
    "HAS A SPACE",
    "HAS=EQUALS",
    "",
    "A" * 65,
])
def test_a_key_that_is_not_a_valid_ENV_NAME_is_refused(tmp_path, key):
    """A name that `systemd` could not read is a typo, not a knob.

    MUTATION IT REDS ON: drop `KEY_RE`'s anchors to `^`/`$` ("HAS A SPACE" and
    "HAS=EQUALS" still red, but a trailing-newline key would pass), or remove
    the `KEY_RE.match` guard entirely -- then `HAS=EQUALS` writes
    `HAS=EQUALS=7` and `A`*65 appends a line nothing will ever read.
    """
    path = _env_file(tmp_path)
    before = path.read_bytes()
    out = _run(key, "7", "--path", str(path))
    assert out.returncode == 3, (key, out.returncode, out.stdout, out.stderr)
    assert path.read_bytes() == before, key
    assert "not a valid environment variable name" in out.stderr, key


@pytest.mark.parametrize("key", [
    "CONSOLE_TOKEN",        # outside BRAIN_*, and the one the fixture holds
    "ROON_TOKEN",
    "BRAIN_PI_SSH_KEY",     # the brief names this one: last segment KEY
    "BRAIN_TIER_A_URL",
    "SERVICE_SECRET",
    "ADMIN_PASSWORD",
    "some_api_token",       # case-insensitive on the last segment
    "Mixed_Case_Key",
])
def test_a_CREDENTIAL_SHAPED_name_is_refused_WITHOUT_secret(tmp_path, key):
    """The flag exists so a credential cannot be written by a one-word slip.

    MUTATION IT REDS ON: delete the `is_credential_shaped(key) and not secret`
    guard, and `CONSOLE_TOKEN` is overwritten by a bare two-argument command.
    Lower-casing the comparison away (`key.rsplit("_", 1)[-1] in
    CREDENTIAL_SEGMENTS`, no `.upper()`) reds the last two. Matching the WHOLE
    key instead of the last segment reds `BRAIN_PI_SSH_KEY`, which is the exact
    name the amendment asked to be checked.
    """
    path = _env_file(tmp_path)
    before = path.read_bytes()
    out = _run(key, "7", "--path", str(path))
    assert out.returncode == 3, (key, out.returncode, out.stdout, out.stderr)
    assert path.read_bytes() == before, key
    assert "credential-shaped" in out.stderr, key
    #: THE REFUSAL NAMES THE WAY FORWARD. A refusal that does not is the hand
    #: edit by another route.
    assert "--secret" in out.stderr, key


@pytest.mark.parametrize("key", [
    "BRAIN_MIND_GOALS",
    "BRAIN_FIRST_CLAUSE_MIN_S",       # last segment "S"
    "BRAIN_MIND_ACTIVITIES_MUSIC",
    "BRAIN_DECIDE_WORTH_MIN_P",
    "KEYBOARD_LAYOUT",                # contains KEY, is not KEY-suffixed
    "TOKENS_PER_SECOND",
])
def test_an_ORDINARY_knob_name_does_not_need_secret(tmp_path, key):
    """The complement of the arm above, and the half that is usually unwritten.

    MUTATION IT REDS ON: widen the credential test from the last SEGMENT to a
    substring (`any(s in key for s in CREDENTIAL_SEGMENTS)`) and
    `KEYBOARD_LAYOUT`, `TOKENS_PER_SECOND` and every real knob suddenly demand
    `--secret`, which is the narrowing-without-its-complement fault: the guard
    is added, the other arm never is, and both the diff and the tests look fine.
    """
    path = _env_file(tmp_path)
    out = _run(key, "7", "--path", str(path))
    assert out.returncode == 0, (key, out.stderr)
    assert not bes.is_credential_shaped(key), key


def test_a_CREDENTIAL_SHAPED_name_IS_accepted_with_secret(tmp_path):
    """With the flag it writes, in place, and the rest of the file is unmoved.

    MUTATION IT REDS ON: make the credential guard unconditional (refuse
    regardless of `--secret`) -- the shape the first amendment asked for and
    Ryan's second instruction struck, because a refused key is a hand edit.
    """
    path = _env_file(tmp_path)
    before = path.read_text(encoding="utf-8").splitlines()

    out = _run("CONSOLE_TOKEN", NEW_TOKEN, "--secret", "--path", str(path))
    assert out.returncode == 0, out.stderr

    after = path.read_text(encoding="utf-8").splitlines()
    assert after[1] == f"CONSOLE_TOKEN={NEW_TOKEN}"
    for i, (a, b) in enumerate(zip(after, before, strict=True)):
        if i == 1:
            continue
        assert a == b, f"line {i + 1} changed"
    assert "replaced=1 appended=0" in out.stdout
    assert "secret=yes" in out.stdout
    assert "reads requested value=yes (read back from disk)" in out.stdout


# ================================================== the value patterns

def test_a_400_CHARACTER_token_is_accepted_under_secret_and_refused_without(tmp_path):
    """A 400-character token is written under `--secret` and refused without
    it -- by its credential-shaped NAME, not its length.

    BRIEF 493: the knob pattern is no longer narrow (any value the file can
    hold, to 4096), so the second half now pins that a long knob is written.
    """
    long_token = "A1b2-c3_d4." * 36 + "tail"   # 400 chars, printable, no space
    assert len(long_token) == 400

    path = _env_file(tmp_path)
    before = path.read_bytes()
    bare = _run("SERVICE_TOKEN", long_token, "--path", str(path))
    assert bare.returncode == 3, bare.stdout
    assert path.read_bytes() == before

    ok = _run("SERVICE_TOKEN", long_token, "--secret", "--path", str(path))
    assert ok.returncode == 0, ok.stderr
    assert path.read_text(encoding="utf-8") == before.decode() + f"SERVICE_TOKEN={long_token}\n"

    #: BRIEF 493: AND A LONG KNOB IS WRITTEN WITHOUT THE FLAG.
    wide = _run("BRAIN_MIND_GOALS", "x" * 65, "--path", str(path))
    assert wide.returncode == 0, wide.stdout


def test_a_PATH_is_a_knob_value_and_needs_no_secret(tmp_path):
    """BRIEF 428's amendment: `BRAIN_VOICE_CLIP_DIR=/home/ryan/voice-clips`.

    A path is not a secret, so it must not go through `--secret` (which hides
    the value and widens the class). `/` joins the knob pattern; the value is
    echoed, as every knob's is.

    MUTATION IT REDS ON: drop `/` from `VALUE_RE` and the write exits 3.
    """
    path = _env_file(tmp_path)
    before = path.read_text(encoding="utf-8")
    out = _run("BRAIN_VOICE_CLIP_DIR", "/home/ryan/voice-clips", "--path", str(path))
    assert out.returncode == 0, (out.stdout, out.stderr)
    assert path.read_text(encoding="utf-8") == (
        before + "BRAIN_VOICE_CLIP_DIR=/home/ryan/voice-clips\n")
    assert "secret=no" in out.stdout or "secret=yes" not in out.stdout
    assert "reads requested value=yes" in out.stdout


#: BRIEF 493: VALUES THE FILE CAN HOLD, ONCE REFUSED, NOW WRITTEN -- each
#: quoted as the file needs it and read back the same by the repo's reader
#: of the file (`brain.app.load_env_file`).
HOLDABLE = [
    ("/home/ryan/voice clips", "a path with a space"),
    ("'/home/ryan/x'", "a single-quoted path"),
    ('"/home/ryan/x"', "a double-quoted path"),
    ("/home/$USER/x", "a dollar"),
    ("/home/`id`/x", "a backtick"),
    ("/x;rm", "a semicolon"),
    ("/x&y", "an ampersand"),
    ("/x|y", "a pipe"),
    ("/x>y", "a redirect"),
    ("/x<y", "a redirect in"),
    ("/x*", "a glob star"),
    ("/x?", "a glob question mark"),
    ("~/x", "a tilde"),
    ("/x(y)", "parentheses"),
    ("/x\\y", "a backslash"),
    ("/x#y", "a hash"),
    ("/" + "x" * 64, "65 characters"),
    ("two words", "a space"),
    ("1 # really 0", "a comment"),
    ("has\ttab", "a tab"),
    ("", "empty"),
    ("semi;colon", "a shell separator"),
    ('quote"d', "a quote"),
    ("a,b,c", "a comma"),
]


@pytest.mark.parametrize("value, what", HOLDABLE)
def test_a_VALUE_THE_FILE_CAN_HOLD_is_written_quoted_and_reads_back_the_same(
        tmp_path, value, what):
    """BRIEF 493: these were refusals; each now lands, and the file reads it
    back as given. MUTATION IT REDS ON: write the value bare (drop `quoted`)
    and every space, quote and hash case reads back as something else."""
    import importlib

    sys.path.insert(0, str(REPO / "brain" / "src"))
    load_env_file = importlib.import_module("brain.app").load_env_file
    path = _env_file(tmp_path)
    out = _run("BRAIN_VOICE_CLIP_DIR", value, "--path", str(path))
    assert out.returncode == 0, (what, out.returncode, out.stderr)
    assert "reads requested value=yes" in out.stdout, what
    assert load_env_file(path)["BRAIN_VOICE_CLIP_DIR"] == value, what


@pytest.mark.parametrize("value, what", [
    ("/home/ryan/voice-clips\n", "a path with a TRAILING newline"),
    ("/a\nBRAIN_X=1", "a path carrying a second assignment"),
    ("one\ntwo", "a newline"),
    ("0\n", "a TRAILING newline"),
    ("a\rb", "a carriage return"),
    ("x" * 4097, "4097 characters"),
])
def test_a_KNOB_value_outside_the_pattern_is_refused_and_the_file_is_byte_identical(
        tmp_path, value, what):
    """The newline is the load-bearing refusal (brief 493 kept it alone with
    the other control characters and the file's length).

    MUTATION IT REDS ON: change `VALUE_RE`'s anchors from `\\A`/`\\Z` to `^`/`$`
    and `"0\\n"` passes -- `$` matches at the end of the string OR just before a
    trailing newline, so a value ending in one slips through and writes a blank
    line into the store through the tool that promises a single line moves.
    """
    path = _env_file(tmp_path)
    before = path.read_bytes()
    out = _run("BRAIN_MIND_GOALS", value, "--path", str(path))
    assert out.returncode == 3, (what, out.returncode, out.stdout, out.stderr)
    assert path.read_bytes() == before, what
    assert "does not match" in out.stderr, what


def test_a_value_NO_QUOTING_READS_THE_SAME_is_refused(tmp_path):
    """BRIEF 493: a `'` with one of `"`, `\\`, `$`, a backtick reads one way
    through systemd's double quotes and another through `load_env_file`."""
    path = _env_file(tmp_path)
    before = path.read_bytes()
    out = _run("BRAIN_MIND_GOALS", "it's $x", "--path", str(path))
    assert out.returncode == 3, (out.returncode, out.stderr)
    assert path.read_bytes() == before
    assert "read it differently" in out.stderr


@pytest.mark.parametrize("value, what", [
    ("one\ntwo", "a newline"),
    ("tok\n", "a TRAILING newline"),
    ("x" * 4097, "4097 characters"),
])
def test_a_SECRET_value_with_a_newline_or_over_4096_is_still_refused(
        tmp_path, value, what):
    """`--secret` does not retire the one-line promise.

    MUTATION IT REDS ON: `re.compile(r"\\A.{0,4096}\\Z", re.S)` -- `.` with
    DOTALL takes the newline, and a token carrying one writes a second
    assignment into the secret store.
    """
    path = _env_file(tmp_path)
    before = path.read_bytes()
    out = _run("SERVICE_TOKEN", value, "--secret", "--path", str(path))
    assert out.returncode == 3, (what, out.returncode, out.stdout, out.stderr)
    assert path.read_bytes() == before, what
    assert "does not match" in out.stderr, what


# ================================================== the write

def test_REPLACES_an_existing_key_in_place_and_every_other_line_is_byte_identical(tmp_path):
    """One line moves; the fake secret and the leading-blank line do not.

    MUTATION IT REDS ON: in the replace branch, rebuild the file from the matched
    line only (drop the `else: out.append(line)`), or append instead of replacing
    when `hits` is non-empty. Either way `CONSOLE_TOKEN` or `present exactly
    once` goes wrong and this names it.
    """
    path = _env_file(tmp_path)
    before = path.read_text(encoding="utf-8").splitlines()

    out = _run("BRAIN_MIND_GOALS", "0", "--path", str(path))
    assert out.returncode == 0, out.stderr

    after = path.read_text(encoding="utf-8").splitlines()
    assert len(after) == len(before) == 7
    assert after[4] == "BRAIN_MIND_GOALS=0"
    for i, (a, b) in enumerate(zip(after, before, strict=True)):
        if i == 4:
            continue
        assert a == b, f"line {i + 1} changed"
    assert f"CONSOLE_TOKEN={FAKE_TOKEN}" in after
    assert "  BRAIN_FIRST_CLAUSE_MIN_S=2.0" in after

    assert "replaced=1 appended=0" in out.stdout
    assert "lines before=7 after=7" in out.stdout
    assert "present exactly once=yes" in out.stdout
    assert "reads requested value=yes (read back from disk)" in out.stdout


def test_APPENDS_when_the_key_is_absent_and_the_rest_is_byte_identical(tmp_path):
    """A commented-out key is NOT an assignment, so the key is absent.

    MUTATION IT REDS ON: drop the `[ \\t]*` anchor from `_assign_re` and make it
    a bare `search` for `KEY=`, and the commented line matches: the tool then
    REPLACES the comment in place, `lines after` stays 7, and the comment is
    gone. Also reds if the append branch overwrites the file instead of
    extending it.
    """
    path = _env_file(tmp_path)
    before = path.read_text(encoding="utf-8")

    out = _run("BRAIN_MIND_ACTIVITIES", "0", "--path", str(path))
    assert out.returncode == 0, out.stderr

    after = path.read_text(encoding="utf-8")
    assert after == before + "BRAIN_MIND_ACTIVITIES=0\n", "the append moved another byte"
    assert "# BRAIN_MIND_ACTIVITIES=1   commented out on purpose" in after.splitlines()
    assert "replaced=0 appended=1" in out.stdout
    assert "lines before=7 after=8" in out.stdout
    assert "present exactly once=yes" in out.stdout


def test_an_APPEND_to_a_file_with_no_final_newline_adds_bytes_and_changes_none(tmp_path):
    """The one case where appending must touch the last line's end.

    MUTATION IT REDS ON: delete the `sep` computation and append
    `f"{key}={value}\\n"` unconditionally -- the new assignment then fuses onto
    the end of `BRAIN_PORT=18792`, giving `BRAIN_PORT=18792BRAIN_MIND_GOALS=0`,
    one line where there should be two.
    """
    path = _env_file(tmp_path, f"CONSOLE_TOKEN={FAKE_TOKEN}\nBRAIN_PORT=18792")
    out = _run("BRAIN_MIND_GOALS", "0", "--path", str(path))
    assert out.returncode == 0, out.stderr
    assert path.read_text(encoding="utf-8") == (
        f"CONSOLE_TOKEN={FAKE_TOKEN}\nBRAIN_PORT=18792\nBRAIN_MIND_GOALS=0\n")


def test_the_files_MODE_is_preserved(tmp_path):
    """0640 in, 0640 out -- and 0640 is chosen because `mkstemp` gives 0600.

    MUTATION IT REDS ON: delete the `os.chmod(tmp_name, mode & 0o7777)` line.
    `tempfile.mkstemp` creates its file 0600, so the store would come out of
    this tool with its group read bit dropped -- and a fixture at 0600 could not
    tell the two apart, which is why this arm does not use 0600.
    """
    path = _env_file(tmp_path, mode=0o640)
    out = _run("BRAIN_MIND_GOALS", "0", "--path", str(path))
    assert out.returncode == 0, out.stderr
    assert oct(path.stat().st_mode & 0o7777) == oct(0o640)


# ================================================== the refusals about the file

def test_a_key_present_TWICE_is_refused_with_both_line_numbers(tmp_path):
    """Two assignments mean the parser's precedence decides, and that is a stop.

    MUTATION IT REDS ON: change the ambiguity guard to `if len(hits) > 2`, or to
    "take the last one" (`hits[-1]`), and the tool silently resolves an
    ambiguity the file never resolved -- which is what bit this box on the first
    clause floor. Also reds if the refusal prints one line number, not both.
    """
    path = _env_file(tmp_path, FIXTURE + "BRAIN_MIND_GOALS=0\n")
    before = path.read_bytes()
    out = _run("BRAIN_MIND_GOALS", "1", "--path", str(path))
    assert out.returncode == 3, (out.returncode, out.stdout, out.stderr)
    assert path.read_bytes() == before
    assert "assigned 2 times" in out.stderr
    #: BOTH NUMBERS. Line 5 is the fixture's, line 8 the duplicate.
    assert "lines 5, 8" in out.stderr


def test_a_SYMLINK_path_is_refused(tmp_path):
    """Following a link would write a file the caller never named.

    MUTATION IT REDS ON: delete the `path.is_symlink()` guard. `is_file()`
    FOLLOWS symlinks and returns True, so without this guard the tool writes
    through the link -- and `os.replace` then REPLACES THE LINK with a regular
    file, leaving the real store stale and the link gone.
    """
    real = _env_file(tmp_path)
    before = real.read_bytes()
    link = tmp_path / "link.env"
    link.symlink_to(real)

    out = _run("BRAIN_MIND_GOALS", "0", "--path", str(link))
    assert out.returncode == 3, (out.returncode, out.stdout, out.stderr)
    assert "is a symlink" in out.stderr
    assert real.read_bytes() == before
    assert link.is_symlink(), "the link itself was replaced"


def test_a_MISSING_file_is_refused_rather_than_created(tmp_path):
    """This tool edits a secret store; it does not invent one.

    MUTATION IT REDS ON: delete the `path.is_file()` guard. The append branch
    handles `text == ""` perfectly well, so without it a typo in `--path`
    creates a brand-new one-line "secret store" at the typo and exits 0, and the
    operator's knob reads as set while nothing reads the file.
    """
    missing = tmp_path / "nope.env"
    out = _run("BRAIN_MIND_GOALS", "0", "--path", str(missing))
    assert out.returncode == 3, (out.returncode, out.stdout, out.stderr)
    assert not missing.exists()
    assert "is not a regular file" in out.stderr


def test_DRY_RUN_writes_nothing_on_either_branch_or_under_secret(tmp_path):
    """It reports and changes nothing -- replace, append, and a secret write.

    MUTATION IT REDS ON: delete the `if args.dry_run:` branch so the write runs
    regardless. All three cases are driven because the flag guards one shared
    write, and a mutation that moved the check inside only one of them would
    otherwise have no arm.
    """
    path = _env_file(tmp_path)
    before = path.read_bytes()
    entries = _dir_entries(tmp_path)

    replace = _run("BRAIN_MIND_GOALS", "0", "--path", str(path), "--dry-run")
    assert replace.returncode == 0, replace.stderr
    assert "dry-run=yes" in replace.stdout
    assert "replaced=1 appended=0" in replace.stdout
    assert "reads requested value=yes (predicted)" in replace.stdout

    append = _run("BRAIN_MIND_ACTIVITIES", "0", "--path", str(path), "--dry-run")
    assert append.returncode == 0, append.stderr
    assert "replaced=0 appended=1" in append.stdout
    assert "lines before=7 after=8" in append.stdout

    secret = _run("CONSOLE_TOKEN", NEW_TOKEN, "--secret", "--path", str(path),
                  "--dry-run")
    assert secret.returncode == 0, secret.stderr
    assert "replaced=1 appended=0" in secret.stdout
    assert NEW_TOKEN not in secret.stdout + secret.stderr

    assert path.read_bytes() == before, "--dry-run wrote"
    assert _dir_entries(tmp_path) == entries, "--dry-run left a file behind"


# ================================================== the printing contract

def test_the_output_carries_NO_LINE_FROM_THE_FILE(tmp_path):
    """**THE ARM THE PERMISSION RULE RESTS ON.** No fixture line reaches stdout
    or stderr, on the success path or on any refusal.

    MUTATION IT REDS ON: have the tool print the old value it is replacing --
    one `print(f"was {line}")` in the replace branch, the natural thing to add
    when debugging -- and `CONSOLE_TOKEN=...` is not even needed for it to red,
    since `BRAIN_MIND_GOALS=1` is a fixture line too. Equally reds if the
    duplicate-key refusal prints the offending LINES instead of their numbers,
    or if `_reads_requested` is changed to return and print the value it read.

    The fake token is asserted absent by name as well, because that is the
    sentence a reader of this test wants to see.
    """
    path = _env_file(tmp_path)
    dupe = _env_file(tmp_path, FIXTURE + "BRAIN_MIND_GOALS=9\n", name="dupe.env")
    link = tmp_path / "ln"
    link.symlink_to(path)
    runs = {
        "replace": _run("BRAIN_MIND_GOALS", "0", "--path", str(path)),
        "append": _run("BRAIN_MIND_ACTIVITIES", "0", "--path", str(path)),
        "credential-no-flag": _run("CONSOLE_TOKEN", "x", "--path", str(path)),
        "credential-with-flag": _run("CONSOLE_TOKEN", NEW_TOKEN, "--secret",
                                     "--path", str(path)),
        "bad-key": _run("HAS-A-DASH", "1", "--path", str(path)),
        "bad-value": _run("BRAIN_MIND_GOALS", "two words", "--path", str(path)),
        "dry-run": _run("BRAIN_MIND_GOALS", "1", "--path", str(path), "--dry-run"),
        "duplicate": _run("BRAIN_MIND_GOALS", "1", "--path", str(dupe)),
        "symlink": _run("BRAIN_MIND_GOALS", "1", "--path", str(link)),
        "help": _run("--help"),
    }

    #: THE DENOMINATOR IS IN THE VERDICT: a scan over nothing reads exactly like
    #: a clean scan, so the needle set and the output volume are asserted first.
    assert len(FIXTURE_LINES) == 7, FIXTURE_LINES
    assert len(runs) == 10
    combined = "".join(r.stdout + r.stderr for r in runs.values())
    assert len(combined) > 1000, f"only {len(combined)} bytes of output scanned"

    for name, run in runs.items():
        blob = run.stdout + run.stderr
        assert blob.strip(), f"{name} printed nothing, so it scanned nothing"
        assert FAKE_TOKEN not in blob, f"{name} printed the fake secret's VALUE"
        assert "also-not-a-real-token-xyz" not in blob, f"{name} printed the Roon line"
        for line in FIXTURE_LINES:
            assert line not in blob, f"{name} printed a line from the file: {line!r}"


def test_a_SECRET_write_prints_a_DIGEST_and_never_the_new_value(tmp_path):
    """The other half: the value it was HANDED is not echoed either.

    Without `--secret` the knob value is the caller's own string and may be
    echoed; with it, a transcript, a log and a scrollback must all be safe to
    keep, so the only thing printed about the value is `sha256:<12 hex>` -- which
    is enough to verify a rotation matched and nothing else.

    MUTATION IT REDS ON: delete the `if secret:` arm of the value print so both
    paths run `value(from argv)={value}`, and the new token lands in stdout.
    Also reds if `digest()` is reduced to printing the value, or if the digest is
    taken over the KEY instead of the value (the prefix then does not match).
    """
    path = _env_file(tmp_path)
    out = _run("CONSOLE_TOKEN", NEW_TOKEN, "--secret", "--path", str(path))
    assert out.returncode == 0, out.stderr

    blob = out.stdout + out.stderr
    assert NEW_TOKEN not in blob, "the secret it was handed was echoed"
    #: No prefix of the token either: a truncated secret is still a secret.
    assert NEW_TOKEN[:12] not in blob
    expected = "sha256:" + hashlib.sha256(NEW_TOKEN.encode()).hexdigest()[:12]
    assert expected in blob, blob
    assert f"length={len(NEW_TOKEN)}" in blob
    assert "(NOT echoed)" in blob
    #: And the write really happened, which is what makes the digest a reading.
    assert f"CONSOLE_TOKEN={NEW_TOKEN}" in path.read_text(encoding="utf-8").splitlines()


# ================================================== the atomic write

def test_NO_TEMP_FILE_is_left_behind_on_success_or_on_any_refusal(tmp_path):
    """The directory holds exactly `brain.env` before and after, every time.

    MUTATION IT REDS ON: delete the `finally:` unlink block, or `delete=False`
    a `NamedTemporaryFile` and never rename it. A directory census is the only
    reading that catches a temp whose name the tool never printed.
    """
    path = _env_file(tmp_path)
    assert _dir_entries(tmp_path) == {"brain.env"}

    for args in (("BRAIN_MIND_GOALS", "0"),
                 ("BRAIN_MIND_ACTIVITIES", "0"),
                 ("CONSOLE_TOKEN", NEW_TOKEN, "--secret"),
                 ("CONSOLE_TOKEN", "x"),
                 ("HAS-A-DASH", "1"),
                 ("BRAIN_MIND_GOALS", "two words"),
                 ("BRAIN_MIND_GOALS", "1", "--dry-run")):
        _run(*args, "--path", str(path))
        assert _dir_entries(tmp_path) == {"brain.env"}, args
    assert path.is_file(), "the store was renamed away"


def test_a_WRITE_THAT_FAILS_AT_REPLACE_leaves_no_temp_and_the_file_unchanged(
        tmp_path, monkeypatch):
    """The one failure that happens AFTER the temp exists, so the `finally` arms.

    Fault-injected rather than contrived: `os.replace` is the only step that can
    change the file and it is the last one, so a failure there is the exact
    crash this tool's temp-file discipline exists for.

    MUTATION IT REDS ON: delete the `finally:` unlink block and the temp
    survives the failure -- a half-written copy of the secret store sitting in
    the store's own directory, which is the leak the atomic write was for. Also
    reds if the `except OSError` returns 0 instead of 4, and reds if the
    `finally` is made conditional on the rename not having happened
    (`tmp_name = None` after `os.replace`), which is the hole the sibling arm
    below found.
    """
    path = _env_file(tmp_path)
    before = path.read_bytes()

    def boom(src, dst):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", boom)
    assert bes.main(["BRAIN_MIND_GOALS", "0", "--path", str(path)]) == 4
    assert path.read_bytes() == before
    assert _dir_entries(tmp_path) == {"brain.env"}, "a temp file survived the failure"


def test_a_REPLACE_THAT_SILENTLY_DOES_NOTHING_is_reported_as_not_set(
        tmp_path, monkeypatch, capsys):
    """`reads requested value` is read BACK FROM DISK, not from the buffer.

    MUTATION IT REDS ON: compute `verified` from `new_text` instead of
    re-reading the file (`verified = _reads_requested(new_text, ...)` on the
    write path) and this prints `yes` and exits 0 over a file that never
    changed -- a tool reporting the attempt instead of the result. Also reds if
    the final `return 0 if (now_once and verified) else 4` is reduced to
    `return 0`.
    """
    path = _env_file(tmp_path)
    before = path.read_bytes()

    monkeypatch.setattr(os, "replace", lambda src, dst: None)
    rc = bes.main(["BRAIN_MIND_GOALS", "0", "--path", str(path)])
    out = capsys.readouterr().out
    assert rc == 4, out
    assert "reads requested value=no (read back from disk)" in out
    assert path.read_bytes() == before
    #: And the orphaned temp -- `os.replace` never consumed it -- is still gone.
    assert _dir_entries(tmp_path) == {"brain.env"}
