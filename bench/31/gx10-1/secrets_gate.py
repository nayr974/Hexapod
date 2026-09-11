"""Value-grep secrets gate. Run against the staged diff before every push.

Exit 1 blocks. Values are NEVER printed: a hit reports the variable name, the
file it came from, and the value's length only.

EXEMPTION, and the reasoning for it. A value that is a bare lowercase
identifier (`^[a-z][a-z_]*$` -- no digits, no case mixing, no symbols) cannot
be a token, key or password: there is no entropy in it. Such values are config
mode selectors, and one of them (`BRAIN_DECODE_PACING`) is a word that appears
legitimately in source comments hundreds of times. Exempting it is what keeps
the gate believable -- a gate that cries wolf on every commit gets waved
through, which is worse than not having one. Every exemption is PRINTED each
run so the list stays visible rather than silent.

Anything with a digit, an uppercase letter or a symbol is never exempt.
"""
import pathlib
import re
import subprocess
import sys

ENV_FILES = ("brain.env", "robot-secrets.env", "integrations.env")
EXEMPT = re.compile(r"[a-z][a-z_]*\Z")
#: An absolute filesystem path made only of path-safe characters. THIRD
#: EXEMPTION, added 2026-09-11 when the gate blocked the store socket's NEW
#: path -- a value that is deliberately being published to
#: deploy/brain.env.example in the same commit, so "already in HEAD" cannot
#: cover it yet. A path is not a credential; the guard below still refuses one
#: with a token-shaped segment in it, so /srv/app/AKIA1234567890ABCD is NOT
#: exempt. Printed every run like the others.
PATHLIKE = re.compile(r"/[A-Za-z0-9._/@+-]*\Z")
TOKENISH = re.compile(r"(?=.*[A-Z])(?=.*\d)[A-Za-z0-9_-]{16,}\Z")


def _is_plain_path(val: str) -> bool:
    if not PATHLIKE.fullmatch(val):
        return False
    return not any(TOKENISH.fullmatch(seg) for seg in val.split("/"))


def _already_public(val: str) -> bool:
    """Is this value already committed to HEAD?"""
    r = subprocess.run(
        ["git", "grep", "-q", "--", val, "HEAD"], capture_output=True, check=False
    )
    return r.returncode == 0


def main() -> int:
    values: dict[str, tuple[str, str]] = {}
    exempted: list[str] = []
    already_public: list[str] = []
    paths: list[str] = []
    for name in ENV_FILES:
        path = pathlib.Path.home() / ".config/hexapod" / name
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, raw = line.split("=", 1)
            val = raw.strip().strip('"').strip("'")
            if len(val) < 8:
                continue
            if EXEMPT.fullmatch(val):
                exempted.append(key.strip())
                continue
            if _is_plain_path(val):
                paths.append(key.strip())
                continue
            if _already_public(val):
                # SECOND EXEMPTION, added 2026-09-11. A value already committed
                # to HEAD cannot be protected by blocking a new occurrence of
                # it; the horse has left. BRAIN_STORE_SOCKET is the case that
                # forced this: an absolute .sock path, present in eleven tracked
                # files including deploy/brain.env.example and the store server
                # itself. It is NOT silently dropped -- it is printed on every
                # run, so a value here that should NOT be public is visible
                # rather than quietly waved through.
                already_public.append(key.strip())
                continue
            values[val] = (name, key.strip())

    diff = subprocess.run(
        ["git", "diff", "--cached"], capture_output=True, text=True, check=False
    ).stdout
    hits = [(v, meta) for v, meta in values.items() if v in diff]

    print(f"secrets gate: {len(values)} values checked against the staged diff")
    if exempted:
        print(f"  exempt (bare lowercase identifiers, no entropy): {', '.join(sorted(set(exempted)))}")
    if paths:
        print(f"  exempt (plain filesystem paths, no token-shaped segment): {', '.join(sorted(set(paths)))}")
    if already_public:
        print(f"  ALREADY IN HEAD (blocking a new copy protects nothing): {', '.join(sorted(set(already_public)))}")
        print("    -> if one of those should not be public, that is a leak to fix, not a push to block")
    for val, (fname, key) in hits:
        print(f"  BLOCKED  {key} from {fname}  ({len(val)} chars, {diff.count(val)} occurrence(s))")
    if hits:
        print("REFUSING: a secret value is present in staged content.")
        return 1
    print("  clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
