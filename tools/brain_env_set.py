#!/usr/bin/env python3
"""SET ONE KEY IN `brain.env`, AND BE UNABLE TO DO ANYTHING ELSE TO THE FILE.

**WHY THIS FILE EXISTS.** `~/.config/hexapod/brain.env` is gx10-1's secret
store: `CONSOLE_TOKEN`, the Roon token, service keys, beside every `BRAIN_*`
knob. Every knob flip in it has cost a round trip through Ryan, because the only
permission rule anyone could write named either `python` -- which is every
script on the box -- or the FILE, which is every byte in it. This tool exists so
a `permissions.allow` rule can name THE TOOL, and the blast radius becomes the
contract below instead of the file.

**WHY THERE IS NO ALLOWLIST, NO NAMESPACE AND NO DENYLIST OF KEYS.** Ryan,
2026-10-30, direct and superseding two earlier shapes of this tool: *"I do not
want to hand edit the .env file at any point, you need to own it."* A tool that
REFUSES a class of keys does not make that class safe -- it hands that class
back to a human editing a file full of secrets in a text editor, which is
strictly worse than a tool that can write it. (The two shapes this replaced: a
frozenset of nine knobs, which made an ordinary knob change a commit; and a
`BRAIN_*` namespace plus a credential-suffix denylist, which still refused
`CONSOLE_TOKEN` and so still required the hand edit.) So ANY syntactically valid
key is settable here.

**WHAT REPLACES IT IS A FLAG, NOT A REFUSAL.** A key whose last segment is
credential-shaped -- `_TOKEN`, `_KEY`, `_SECRET`, `_PASSWORD`, `_URL`, matched
case-insensitively -- is settable only with an explicit `--secret`. The flag
exists so a credential cannot be written by a slip in a one-word command, not to
make writing it impossible. Under `--secret` the tool stops echoing the value
ALTOGETHER (since brief 493 the value pattern is one for both), printing
`sha256:<first 12 hex>` instead -- so a rotation can be verified as matching
without the secret ever entering a transcript, a log or a scrollback.

The rest of the contract is what the permission rule is actually trusting, and
every clause of it is armed in `tests/test_brain_env_set.py`:

  * **ANY VALUE THE FILE CAN HOLD, NEVER A NEWLINE (brief 493).** Any
    characters but a line break or another control character (a tab is held),
    up to 4096, with `--secret` or without. A value is written bare when it is
    plain (`PLAIN_RE`: letters, digits and `._:+/,-`), else in single quotes,
    else -- it holds a `'` -- in double quotes; a value holding a `'` AND one
    of `"`, `\\`, `$` or a backtick is refused, because no quoting reads the
    same through both of the file's readers (`systemd`'s `EnvironmentFile=`
    and `brain.app.load_env_file`, which strips one pair of outer quotes and
    unescapes nothing). Anchored `\\A`/`\\Z`, which is the load-bearing part --
    a value carrying a newline would write a SECOND assignment into the store
    through the one tool that promises a single line moves.
  * **AMBIGUITY IS A REFUSAL, NEVER A GUESS.** If the key already appears more
    than once, `systemd`'s `EnvironmentFile=` parser decides which wins by
    position, and that precedence is what bit this box on the first clause
    floor. This tool names the LINE NUMBERS and changes nothing.
  * **ONE LINE MOVES.** The matching line is replaced in place; the key is
    APPENDED only when it is absent. Every other byte of the file, and the
    file's mode, survive unchanged, and a symlink path is refused.
  * **THE WRITE IS ATOMIC.** A temp file in the SAME directory, `fsync`, then
    `os.replace`, so no crash can leave a half-written secret store and no
    reader can see a truncated one. The temp is removed on every refusal and on
    every exception.
  * **IT PRINTS COUNTS, NEVER CONTENT.** The key, replaced/appended counts, the
    line count before and after, present-exactly-once, and whether the key NOW
    READS the requested value -- a yes/no, not the value read back. No line or
    value FROM THE FILE is printed, logged or returned on any path, including
    every refusal. Without `--secret` the tool may echo the value it was handed
    on argv, which is the caller's own string; with `--secret` it echoes nothing
    but the digest prefix.

Usage:
    tools/brain_env_set.py KEY VALUE [--secret] [--path FILE] [--dry-run]
    tools/brain_env_set.py --dedupe KEY [--path FILE] [--dry-run]

**`--dedupe KEY` (task 358)** is the way out of the one refusal above that sent
the caller back to a hand edit: a key assigned more than once. It keeps the
LAST assignment -- the one `systemd`'s `EnvironmentFile=` parser honours, so the
running behaviour does not change -- removes the earlier ones, and first writes
a timestamped backup of the whole file beside it (`<name>.<UTC stamp>.bak`, the
file's own mode, never overwriting one). It prints LINE NUMBERS AND THE KEY'S
NAME ONLY, never a value, secret-shaped or not. A key assigned once or not at
all is not a duplicate: exit 2, nothing written.

Exit codes, each its own event because a caller that cannot tell them apart
retries with the same argv:

    0  WROTE (or, under --dry-run, would have written) and the key now reads the
       requested value.
    2  usage: argparse's own code for a malformed command line.
    3  REFUSED, and NOTHING WAS WRITTEN: the key is not a valid env name, the
       key is credential-shaped and `--secret` was not given, the value does not
       match its pattern, the path is a symlink or not a regular file, the file
       is not UTF-8, or the key appears more than once.
    4  the write itself failed, or the file did not read back as asked. The
       original file is intact: `os.replace` is the only step that can change
       it, and it is the last one.

    Under `--dedupe`: 0 deduped (or would be, under --dry-run); 2 the key is
    assigned once or not at all, nothing written; 3 refused as above; 4 the
    backup or the write failed, the file intact.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import pathlib
import re
import sys
import tempfile
import time

#: **THE DEFAULT PATH, THE ONE PLACE IT IS SPELLED, AND DERIVED FROM `~`.**
#: `os.path.expanduser` rather than an absolute literal: the box's own home is
#: the subject, this repo has two boxes, and
#: `tests/test_no_worktree_root_is_spelled.py` is the standing arm against a
#: tool that can only be right in one tree. The tests never use this default --
#: they pass `--path` into `tmp_path` -- which is the second reason it is a
#: named constant and not an inline string.
DEFAULT_PATH = os.path.join(os.path.expanduser("~"), ".config", "hexapod", "brain.env")

#: A valid environment variable name, and the ONLY shape test a key gets. 64
#: characters is the ceiling because `systemd` has no shorter one and a name
#: longer than that is a typo.
KEY_RE = re.compile(r"\A[A-Za-z_][A-Za-z0-9_]{0,63}\Z")

#: **THE SHAPE OF A CREDENTIAL'S NAME**, matched against the key's LAST SEGMENT
#: (everything after the final `_`), case-insensitively. These are not refused:
#: they need `--secret`. `CONSOLE_TOKEN` -> `TOKEN`; `BRAIN_PI_SSH_KEY` ->
#: `KEY`; `ROON_CORE_URL` -> `URL`. A name is matched rather than a value
#: because the SHAPE OF A NAME IS STABLE and a value's is not -- `1` is a legal
#: knob setting and a legal password.
CREDENTIAL_SEGMENTS = frozenset({"TOKEN", "KEY", "SECRET", "PASSWORD", "URL"})

#: **THE VALUE PATTERN, ONE FOR BOTH (brief 493).** Before 493 a knob value
#: was `[A-Za-z0-9._:+/-]{1,64}` and so a comma was refused --
#: `BRAIN_NIGHTLY_ONCE_ONLY=interests,goals,correspond` needed a hand edit --
#: and a secret was any printable non-whitespace, written bare even when it
#: held a quote `systemd` would have parsed. Now the bound is the file's own:
#: anything but a line break or a control character (a tab is held, quoted),
#: up to 4096. Anchored `\A`/`\Z` so a newline cannot ride in behind a `$`,
#: which matches BEFORE a trailing `\n`. How the value is written is
#: `quoted`'s, below.
VALUE_RE = re.compile(r"\A[^\x00-\x08\x0a-\x1f\x7f]{0,4096}\Z")
#: The same pattern under `--secret`: the flag gates a credential-shaped NAME
#: and hides the value; it no longer widens anything.
SECRET_VALUE_RE = VALUE_RE

#: A value written BARE: what no reader of the file can take for a quote, an
#: escape, a comment or a separator. Everything else is quoted (`quoted`).
PLAIN_RE = re.compile(r"\A[A-Za-z0-9._:+/,-]*\Z")

#: What `systemd` unescapes inside double quotes; `load_env_file` unescapes
#: nothing, so a double-quoted value must hold none of these.
_DQ_SPECIAL = frozenset('"\\$`')


def quoted(value: str) -> str | None:
    """BRIEF 493: `value` as the file must hold it, or None when it cannot.

    Bare when plain; else single-quoted (both readers take a single-quoted
    value literally); else, holding a `'`, double-quoted when it holds none
    of `systemd`'s double-quote escapes. None for a value holding a `'` and
    one of those: `systemd` and `brain.app.load_env_file` would read it
    differently, whatever the quoting.
    """
    if PLAIN_RE.match(value):
        return value
    if "'" not in value:
        return f"'{value}'"
    if not (_DQ_SPECIAL & set(value)):
        return f'"{value}"'
    return None


def unquoted(raw: str) -> str:
    """The value an assignment's right-hand side reads as -- the inverse of
    `quoted`, and `brain.app.load_env_file`'s reading: blanks stripped, one
    pair of matching outer quotes removed."""
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    return raw


#: How `systemd`'s `EnvironmentFile=` sees an assignment, and the same anchor
#: `deploy/speech-arm.sh:171` has used since task 19: optional leading blanks,
#: the key, `=`. A commented `#KEY=` does not match, because `#` is not a blank.
def _assign_re(key: str) -> re.Pattern[str]:
    return re.compile(r"^[ \t]*" + re.escape(key) + r"=")


def is_credential_shaped(key: str) -> bool:
    """Is this key's last segment credential-shaped? A BOOLEAN about the NAME."""
    return key.rsplit("_", 1)[-1].upper() in CREDENTIAL_SEGMENTS


def _matches(text: str, key: str) -> list[int]:
    """The 1-based line numbers that assign `key`. Line numbers, never lines."""
    pattern = _assign_re(key)
    return [n for n, line in enumerate(text.splitlines(), start=1)
            if pattern.search(line)]


def _reads_requested(text: str, key: str, value: str) -> bool:
    """Does `key` resolve to `value` in `text`? A BOOLEAN, and nothing else.

    The last assignment wins, which is `systemd`'s precedence -- and is only
    ever consulted after the single-assignment check has passed, so the "last"
    is also the only one. Nothing about the value read is returned: a function
    that handed its caller the old value would be a hole in the printing
    contract one `print()` wide.
    """
    hits = [line for line in text.splitlines() if _assign_re(key).search(line)]
    if not hits:
        return False
    return unquoted(hits[-1].split("=", 1)[1]) == value


def digest(value: str) -> str:
    """`sha256:<first 12 hex>` -- how a secret write is verified without the secret.

    Twelve hex characters is 48 bits: enough that two rotations of the same knob
    do not collide by accident, and far too few to be a cracking target for a
    value with any entropy at all.
    """
    return "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def _write_atomic(path: pathlib.Path, new_text: str, mode: int) -> str | None:
    """The same atomic write `main` performs: a temp in the SAME directory,
    `fsync`, the file's mode, `os.replace`; the temp unlinked on every path.
    Returns None on success, else the `strerror` (never any content)."""
    tmp_name: str | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=f".{path.name}.brain_env_set.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(new_text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, mode & 0o7777)
        os.replace(tmp_name, path)
    except OSError as exc:
        return exc.strerror or type(exc).__name__
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    return None


def _write_backup(path: pathlib.Path, raw: bytes, mode: int) -> pathlib.Path:
    """A byte-for-byte copy beside the file, at the file's mode, created
    exclusively (`O_EXCL`): a backup never overwrites anything, an older backup
    least of all. Raises `OSError` on any failure."""
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    backup = path.parent / f"{path.name}.{stamp}.bak"
    fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode & 0o7777)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    return backup


def dedupe(key: str, path: pathlib.Path, *, dry_run: bool) -> int:
    """`--dedupe KEY`: keep the LAST assignment, remove the earlier ones.

    PRINTS LINE NUMBERS AND THE KEY'S NAME, NEVER A LINE AND NEVER A VALUE,
    on every path including the refusals.
    """
    def refuse(reason: str) -> int:
        print(f"brain_env_set: REFUSED: {reason}", file=sys.stderr)
        print("brain_env_set: nothing was written", file=sys.stderr)
        return 3

    if not KEY_RE.match(key):
        return refuse(f"{key!r} is not a valid environment variable name "
                      f"({KEY_RE.pattern})")
    if path.is_symlink():
        return refuse(f"{path} is a symlink")
    if not path.is_file():
        return refuse(f"{path} is not a regular file")
    try:
        raw = path.read_bytes()
        mode = os.stat(path).st_mode
    except OSError as exc:
        return refuse(f"cannot read {path}: {exc.strerror}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return refuse(f"{path} is not UTF-8")

    pattern = _assign_re(key)
    lines = text.split("\n")
    hits = [n for n, line in enumerate(lines, start=1) if pattern.search(line)]
    print(f"brain_env_set: path={path}")
    print(f"brain_env_set: dedupe key={key}")
    print(f"brain_env_set: assigned {len(hits)} time(s)"
          + (f", at lines {', '.join(str(n) for n in hits)}" if hits else ""))
    if len(hits) < 2:
        print(f"brain_env_set: {key} is not duplicated; nothing to dedupe, "
              "nothing written", file=sys.stderr)
        return 2

    keep, drop = hits[-1], set(hits[:-1])
    new_text = "\n".join(line for n, line in enumerate(lines, start=1)
                         if n not in drop)
    kept_line = lines[keep - 1]
    print(f"brain_env_set: keeping line {keep} (the last, the one the parser "
          f"honours); removing line(s) {', '.join(str(n) for n in hits[:-1])}")
    print(f"brain_env_set: dry-run={'yes' if dry_run else 'no'}")
    if dry_run:
        return 0

    try:
        backup = _write_backup(path, raw, mode)
    except OSError as exc:
        print(f"brain_env_set: BACKUP FAILED: {exc.strerror}", file=sys.stderr)
        print(f"brain_env_set: {path} is unchanged", file=sys.stderr)
        return 4
    print(f"brain_env_set: backup={backup}")
    err = _write_atomic(path, new_text, mode)
    if err is not None:
        print(f"brain_env_set: WRITE FAILED: {err}", file=sys.stderr)
        print(f"brain_env_set: {path} is unchanged", file=sys.stderr)
        return 4
    try:
        after = path.read_bytes().decode("utf-8").split("\n")
    except (OSError, UnicodeDecodeError):
        after = []
    left = [line for line in after if pattern.search(line)]
    once = len(left) == 1
    kept = once and left[0] == kept_line
    print(f"brain_env_set: present exactly once={'yes' if once else 'no'}")
    print(f"brain_env_set: the kept assignment is the former last={'yes' if kept else 'no'}"
          " (read back from disk)")
    return 0 if kept else 4


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="brain_env_set.py",
        description="Set ONE key in brain.env. Prints counts, never the file's content.")
    ap.add_argument("key", nargs="?", help="the env variable name")
    ap.add_argument("value", nargs="?", help="the new value")
    ap.add_argument("--dedupe", metavar="KEY",
                    help="keep the LAST assignment of KEY and remove the earlier "
                         "ones, after a timestamped backup; prints line numbers "
                         "and the key name only")
    ap.add_argument("--secret", action="store_true",
                    help="required for a credential-shaped name; prints a digest "
                         "instead of the value")
    ap.add_argument("--path", default=DEFAULT_PATH,
                    help=f"the env file (default: {DEFAULT_PATH})")
    ap.add_argument("--dry-run", action="store_true",
                    help="report what would happen and write nothing")
    args = ap.parse_args(argv)

    if args.dedupe is not None:
        if args.key is not None or args.value is not None or args.secret:
            ap.error("--dedupe KEY takes no KEY VALUE and no --secret")
        return dedupe(args.dedupe, pathlib.Path(args.path), dry_run=args.dry_run)
    if args.key is None or args.value is None:
        ap.error("KEY and VALUE are required (or --dedupe KEY)")

    key: str = args.key
    value: str = args.value
    secret: bool = args.secret
    path = pathlib.Path(args.path)

    def refuse(reason: str) -> int:
        print(f"brain_env_set: REFUSED: {reason}", file=sys.stderr)
        print("brain_env_set: nothing was written", file=sys.stderr)
        return 3

    #: **EVERY KEY AND VALUE CHECK HAPPENS BEFORE THE FILE IS OPENED AT ALL.** A
    #: refusal must not cost a read of the secret store.
    if not KEY_RE.match(key):
        return refuse(f"{key!r} is not a valid environment variable name "
                      f"({KEY_RE.pattern})")

    #: THE FLAG, NOT A REFUSAL. The message names the flag, because a refusal
    #: that does not say the way forward is the hand edit by another route.
    if is_credential_shaped(key) and not secret:
        return refuse(
            f"{key} is credential-shaped (last segment "
            f"{key.rsplit('_', 1)[-1].upper()!r}) and needs --secret. "
            "Re-run with --secret; under it the value is never echoed, only its "
            "sha256 prefix")

    pattern = SECRET_VALUE_RE if secret else VALUE_RE
    if not pattern.match(value):
        return refuse(
            f"the value for {key} does not match {pattern.pattern} "
            f"(length {len(value)}); the value itself is not echoed here")
    #: BRIEF 493: written as the file needs it, or refused when no quoting
    #: reads the same through both of the file's readers.
    written = quoted(value)
    if written is None:
        return refuse(
            f"the value for {key} holds a single quote and one of \" \\ $ ` -- "
            "systemd's EnvironmentFile= and brain.app.load_env_file would read "
            "it differently; the value itself is not echoed here")

    #: A symlink is SEEN rather than followed: following one would write through
    #: to a file the caller never named, `os.replace` would REPLACE THE LINK
    #: with a regular file, and the mode this tool preserves would be the link's.
    if path.is_symlink():
        return refuse(f"{path} is a symlink")
    if not path.is_file():
        return refuse(f"{path} is not a regular file")

    try:
        raw = path.read_bytes()
        mode = os.stat(path).st_mode
    except OSError as exc:
        return refuse(f"cannot read {path}: {exc.strerror}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return refuse(f"{path} is not UTF-8")

    hits = _matches(text, key)
    if len(hits) > 1:
        return refuse(
            f"{key} is assigned {len(hits)} times in {path}, at lines "
            f"{', '.join(str(n) for n in hits)}. Two assignments mean the "
            "parser's precedence decides; resolve it by hand")

    lines_before = len(text.splitlines())

    #: ONE new text, built in memory, and `--dry-run` is the one branch that
    #: does not write it -- never a second code path that can drift from the
    #: real one (`deploy/speech-arm.sh`'s `run ()`, task 19 Part A.4).
    assignment = f"{key}={written}"
    if hits:
        replaced, appended = 1, 0
        out: list[str] = []
        for n, line in enumerate(text.split("\n"), start=1):
            if n == hits[0]:
                #: A trailing `\r` is carried over rather than dropped: this
                #: tool preserves the file, it does not reformat it.
                out.append(assignment + ("\r" if line.endswith("\r") else ""))
            else:
                out.append(line)
        new_text = "\n".join(out)
    else:
        replaced, appended = 0, 1
        #: The APPEND adds bytes and changes none: a file with no final newline
        #: gets one before the new line, which is the only way to append at all.
        sep = "" if (text == "" or text.endswith("\n")) else "\n"
        new_text = f"{text}{sep}{assignment}\n"

    lines_after = len(new_text.splitlines())
    now_once = len(_matches(new_text, key)) == 1

    if args.dry_run:
        verified = _reads_requested(new_text, key, value)
    else:
        tmp_name: str | None = None
        try:
            fd, tmp_name = tempfile.mkstemp(
                #: THE SAME DIRECTORY, because `os.replace` is only atomic
                #: within one filesystem, and a temp in `/tmp` would also put a
                #: copy of the secret store on another mount.
                dir=str(path.parent), prefix=f".{path.name}.brain_env_set.", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(new_text)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp_name, mode & 0o7777)
            os.replace(tmp_name, path)
        except OSError as exc:
            print(f"brain_env_set: WRITE FAILED: {exc.strerror}", file=sys.stderr)
            print(f"brain_env_set: {path} is unchanged", file=sys.stderr)
            return 4
        finally:
            #: THE TEMP IS CLEANED UP ON EVERY PATH, UNCONDITIONALLY, and the
            #: unconditional form is the fix and not a simplification. The first
            #: version cleared `tmp_name` after a successful `os.replace` so the
            #: `finally` would not unlink the file it had just renamed into
            #: place -- and `test_a_REPLACE_THAT_SILENTLY_DOES_NOTHING` then
            #: found the hole: a `replace` that returns WITHOUT consuming the
            #: temp leaves a half-written copy of the secret store in the
            #: store's own directory, which is the exact leak the atomic write
            #: exists to prevent. Unlinking the temp PATH after a real rename
            #: cannot touch the store, because that path no longer exists -- the
            #: `FileNotFoundError` is swallowed below -- so the guard was
            #: deleted rather than armed around.
            if tmp_name is not None:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        #: VERIFIED FROM DISK, not from the buffer that was just written: the
        #: question "does the key now read the requested value" is about the
        #: file, and only a re-read answers it.
        try:
            verified = _reads_requested(path.read_bytes().decode("utf-8"), key, value)
        except (OSError, UnicodeDecodeError):
            verified = False

    #: **COUNTS ONLY.** Under `--secret` not even the argv string is echoed --
    #: the digest is what a rotation is verified against. Without it, `value` is
    #: the caller's own knob string and never something read from the file.
    print(f"brain_env_set: path={path}")
    print(f"brain_env_set: key={key}")
    print(f"brain_env_set: secret={'yes' if secret else 'no'}")
    if secret:
        print(f"brain_env_set: value={digest(value)} length={len(value)} (NOT echoed)")
    else:
        print(f"brain_env_set: value(from argv)={value}")
    print(f"brain_env_set: dry-run={'yes' if args.dry_run else 'no'}")
    print(f"brain_env_set: replaced={replaced} appended={appended}")
    print(f"brain_env_set: lines before={lines_before} after={lines_after}")
    print(f"brain_env_set: present exactly once={'yes' if now_once else 'no'}")
    print(f"brain_env_set: reads requested value={'yes' if verified else 'no'}"
          f" ({'predicted' if args.dry_run else 'read back from disk'})")

    return 0 if (now_once and verified) else 4


if __name__ == "__main__":
    sys.exit(main())
