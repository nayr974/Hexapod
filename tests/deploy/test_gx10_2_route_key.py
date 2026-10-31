"""`deploy/gx10-2/id_ed25519_gx10_2.pub`: the one key the route is built on.

Brief 347, decision 134 ("let's set that up"). gx10-2 became the one developer
session and operates gx10-1 over `ssh`. The authorized line on gx10-1 is
installed **FROM THIS FILE IN THE REPO AND NEVER FROM A PEER MESSAGE** -- gx10-1
refused the message route explicitly -- so this file is load-bearing in a way a
committed public key normally is not: it is the artefact one box reads to decide
what the other box may do.

Three things are pinned here, and the third is the one that would do damage:

  * THE FILE IS ONE LINE OF ED25519 AND NOTHING ELSE. `authorized_keys` is
    line-oriented and gx10-1 installs by appending; a stray second line would
    append a second grant, and a wrapped line would append a broken one. The
    blob is decoded and its EMBEDDED algorithm name is checked against the
    prefix, because the two can disagree -- the text before the base64 is a
    label and the bytes inside it are what `sshd` believes.
  * THE FINGERPRINT IS PINNED. gx10-1 checks this file against the text gx10-2
    sent as "two readings of one key"; this is the third, and the only one that
    runs unattended. A silent swap of the blob -- the one change to this file
    that grants a different box everything the route grants -- passes every
    shape check above and fails only here.
  * NO PRIVATE KEY MATERIAL IS COMMITTED. The private half lives at
    `~/.ssh/id_ed25519_gx10_2` (mode 600) and never enters the repo, a message,
    a command line or a log. The detector below is run over the real `deploy/`
    tree AND, in the same test, over a synthetic tree that does contain a
    private-key marker -- because a scanner that silently matches nothing would
    pass this file forever while reporting that it had checked.

Offline, no network, no `ssh-keygen`, no `$HOME`: the key is parsed and
fingerprinted with the standard library, so the test says the same thing on a
box that has no OpenSSH installed.
"""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

#: The committed public half of the route key (brief 347).
KEY_PATH = REPO_ROOT / "deploy" / "gx10-2" / "id_ed25519_gx10_2.pub"

#: The key type the route uses. Nothing else is accepted: an RSA line here would
#: still work for `sshd` and would silently widen the key's own surface.
EXPECTED_TYPE = "ssh-ed25519"

#: `ssh-keygen -lf` of the key gx10-2 generated for the route, as a third
#: independent reading of the blob. Not a secret: a fingerprint of a public key.
EXPECTED_FINGERPRINT = "SHA256:EuQOO6EXkz14DvFdsKphLVx7c0FrmHRPDbnkT6ZSGQ8"

#: Markers that mean a PRIVATE key is sitting in the tree. OpenSSH's own format
#: first, then the PEM spellings an older `ssh-keygen -m PEM` emits.
_PRIVATE_MARKERS = (
    "BEGIN OPENSSH PRIVATE KEY",
    "BEGIN RSA PRIVATE KEY",
    "BEGIN EC PRIVATE KEY",
    "BEGIN DSA PRIVATE KEY",
    "BEGIN PRIVATE KEY",
    "BEGIN ENCRYPTED PRIVATE KEY",
)


def _ssh_strings(blob: bytes) -> list[bytes]:
    """Split an SSH wire-format blob into its length-prefixed strings."""
    out: list[bytes] = []
    i = 0
    while i < len(blob):
        if i + 4 > len(blob):
            raise ValueError(f"truncated length prefix at byte {i}")
        n = int.from_bytes(blob[i : i + 4], "big")
        i += 4
        if i + n > len(blob):
            raise ValueError(f"string of {n} bytes overruns the blob at byte {i}")
        out.append(blob[i : i + n])
        i += n
    return out


def _scan_for_private_material(root: Path) -> list[str]:
    """Every path under `root` whose bytes carry a private-key marker."""
    hits: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        try:
            text = path.read_bytes().decode("utf-8", "replace")
        except OSError:  # pragma: no cover - unreadable file is not a hit
            continue
        if any(marker in text for marker in _PRIVATE_MARKERS):
            hits.append(str(path.relative_to(root)))
    return hits


def test_the_route_key_is_one_line_of_ed25519() -> None:
    """One line, three fields, and the bytes agree with the label."""
    assert KEY_PATH.is_file(), (
        f"{KEY_PATH} is missing. gx10-1 installs the authorized line FROM THIS "
        "FILE and has refused the message route, so the route cannot be opened "
        "without it."
    )

    raw = KEY_PATH.read_bytes()
    text = raw.decode("ascii")

    assert raw.endswith(b"\n"), "no trailing newline: appending would join two lines"
    assert text.count("\n") == 1, (
        f"{text.count('n')} newlines; authorized_keys is line-oriented and this "
        "file is appended verbatim, so exactly one grant may be spelled here"
    )
    assert "\r" not in text, "CRLF: sshd would read the CR as part of the comment"

    fields = text.strip().split(" ")
    assert len(fields) >= 2, f"expected '<type> <blob> [comment]', got {fields!r}"
    assert fields[0] == EXPECTED_TYPE, f"key type is {fields[0]!r}, not {EXPECTED_TYPE!r}"

    blob = base64.b64decode(fields[1], validate=True)
    strings = _ssh_strings(blob)
    assert len(strings) == 2, f"an ed25519 public blob is 2 strings, got {len(strings)}"
    assert strings[0].decode("ascii") == EXPECTED_TYPE, (
        f"the blob's own algorithm name is {strings[0]!r} while the line is "
        f"labelled {EXPECTED_TYPE!r}; sshd believes the bytes, not the label"
    )
    assert len(strings[1]) == 32, f"ed25519 public point is 32 bytes, got {len(strings[1])}"


def test_the_route_key_fingerprint_is_the_one_gx10_1_installs() -> None:
    """The third reading of the key, and the only one that runs unattended."""
    fields = KEY_PATH.read_text("ascii").strip().split(" ")
    blob = base64.b64decode(fields[1], validate=True)
    digest = base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii").rstrip("=")
    assert f"SHA256:{digest}" == EXPECTED_FINGERPRINT, (
        "the committed blob is not the key gx10-2 generated for the route. A swap "
        "here passes every shape check and grants the route to another holder."
    )


def test_no_private_key_material_is_committed_under_deploy(tmp_path: Path) -> None:
    """The private half never enters the repo -- and the scanner is proven to fire."""
    planted = tmp_path / "gx10-2"
    planted.mkdir()
    (planted / "id_ed25519_gx10_2").write_text(
        "-----BEGIN OPENSSH PRIVATE KEY-----\nnot-a-real-key\n"
        "-----END OPENSSH PRIVATE KEY-----\n"
    )
    (planted / "id_ed25519_gx10_2.pub").write_text(KEY_PATH.read_text("ascii"))

    assert _scan_for_private_material(tmp_path) == ["gx10-2/id_ed25519_gx10_2"], (
        "the detector did not fire on a planted private key, so its silence over "
        "the real tree would mean nothing"
    )

    hits = _scan_for_private_material(REPO_ROOT / "deploy")
    assert hits == [], f"private key material committed under deploy/: {hits}"


@pytest.mark.parametrize("marker", _PRIVATE_MARKERS)
def test_every_private_key_marker_is_one_the_detector_matches(marker: str, tmp_path: Path) -> None:
    """Each spelling in the list is load-bearing, not decoration."""
    (tmp_path / "planted.txt").write_text(f"-----{marker}-----\n")
    assert _scan_for_private_material(tmp_path) == ["planted.txt"]
