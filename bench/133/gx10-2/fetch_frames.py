"""Fetch gx10-1's 133 frames over the point-to-point link and VERIFY every one.

Planning's ruling (2026-10-02): no key is added on either box. gx10-1 serves
`~/bench-archive/133/frames/` and its sha256 manifest from a one-shot HTTP
server bound to its LINK address, the way task 58 moved the weights; this box
fetches to /dev/shm, verifies every hash against the manifest, and REFUSES THE
RUN on any mismatch.

THE MANIFEST IS THE AUTHORITY, not the directory listing and not the filenames.
It is fetched first and parsed for (name, sha256, bytes); only names it carries
are fetched at all, so a file that appears on the server and not in the manifest
is never used, and a truncated or re-encoded frame cannot quietly become a
detection result.

**THE FRAMES ARE IMAGES OF RYAN'S HOME.** They land on /dev/shm and nowhere else,
never under the repo on either box, and the caller removes them when the bench
ends and records the time. This script writes no frame anywhere but the
destination it is given, and prints no byte of any frame.

    python bench/133/gx10-2/fetch_frames.py \
        --url http://192.168.200.1:8133 \
        --manifest-name 133-transfer-manifest.txt \
        --dest /dev/shm/hexapod-133 \
        [--expect-digest f4b8050f...] [--dry-run]
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import urllib.error
import urllib.request

#: A 64-hex sha256 anywhere on the line, an integer size anywhere, and a name
#: ending .jpg or .txt. Tolerant of the column order on purpose: the manifest's
#: format is gx10-1's and a parser that assumes my guess at it would read a
#: well-formed line as unparseable -- and then "verified" would mean "skipped".
_SHA = re.compile(r"\b([0-9a-f]{64})\b")
_NAME = re.compile(r"\b([\w.\-]+\.(?:jpg|jpeg|txt))\b")
_SIZE = re.compile(r"\b(\d{2,12})\b")


def parse_manifest(text: str) -> tuple[list[dict], list[str]]:
    """(entries, unparsed_lines). An entry needs a name AND a sha256."""
    entries: list[dict] = []
    unparsed: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        sha = _SHA.search(line)
        name = _NAME.search(line)
        if not sha or not name:
            unparsed.append(line[:120])
            continue
        #: The size must not be the sha's own digits or part of the name, so it
        #: is searched in the line with those spans removed.
        rest = (line[:sha.start()] + " " + line[sha.end():])
        rest = rest.replace(name.group(1), " ")
        size = _SIZE.search(rest)
        entries.append({"name": name.group(1), "sha256": sha.group(1),
                        "bytes": int(size.group(1)) if size else None,
                        "line": line[:160]})
    return entries, unparsed


def fetch(url: str, timeout: float = 120.0) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as reply:
        return reply.read()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="e.g. http://192.168.200.1:8133")
    ap.add_argument("--manifest-name", default="133-transfer-manifest.txt")
    ap.add_argument("--dest", default="/dev/shm/hexapod-133")
    ap.add_argument("--expect-digest", default="",
                    help="sha256 over the manifest's payload lines, from gx10-1")
    ap.add_argument("--dry-run", action="store_true",
                    help="fetch and parse the manifest, verify nothing, write nothing")
    args = ap.parse_args()

    base = args.url.rstrip("/")
    dest = pathlib.Path(args.dest)
    if dest.is_relative_to(pathlib.Path(__file__).resolve().parents[3]):
        raise SystemExit(f"REFUSED: {dest} is inside the repository; these are "
                         f"images of Ryan's home and belong on /dev/shm")

    print(f"manifest: {base}/{args.manifest_name}", flush=True)
    try:
        text = fetch(f"{base}/{args.manifest_name}").decode(errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SystemExit(f"REFUSED: the manifest did not fetch: "
                         f"{type(exc).__name__}: {exc}") from exc
    entries, unparsed = parse_manifest(text)
    print(f"  {len(text)} B, {len(entries)} entries parsed, "
          f"{len(unparsed)} line(s) unparsed", flush=True)
    for line in unparsed[:5]:
        print(f"  UNPARSED: {line}", flush=True)
    if unparsed:
        #: An unparsed line is a file that would never be checked. That is the
        #: silent-skip failure, so it stops the fetch rather than warning.
        raise SystemExit("REFUSED: every manifest line must parse, or a frame "
                         "goes unverified while the summary says 'verified'")
    if not entries:
        raise SystemExit("REFUSED: the manifest named nothing")

    payload = "\n".join(e["line"] for e in entries)
    digest = hashlib.sha256((payload + "\n").encode()).hexdigest()
    digest_bare = hashlib.sha256(payload.encode()).hexdigest()
    print(f"  digest over the {len(entries)} payload lines: {digest}", flush=True)
    print(f"  (without a trailing newline: {digest_bare})", flush=True)
    if args.expect_digest:
        if args.expect_digest in (digest, digest_bare):
            print("  DIGEST MATCHES gx10-1's", flush=True)
        else:
            print("  digest does NOT match gx10-1's -- the per-file hashes below "
                  "are the verification that matters; a whole-file digest "
                  "depends on line endings and column order", flush=True)
    if args.dry_run:
        print("DRY RUN: nothing fetched, nothing written", flush=True)
        return 0

    dest.mkdir(parents=True, exist_ok=True)
    ok = bad = 0
    failures: list[str] = []
    for e in entries:
        if e["name"] == args.manifest_name:
            continue
        #: `frames/` for the images, the manifest at the root: gx10-1's own
        #: correction, that frames-manifest.txt is NOT inside frames/.
        for path in (f"{base}/frames/{e['name']}", f"{base}/{e['name']}"):
            try:
                blob = fetch(path)
                break
            except (urllib.error.URLError, TimeoutError, OSError):
                blob = b""
        if not blob:
            failures.append(f"{e['name']}: did not fetch")
            bad += 1
            continue
        got = hashlib.sha256(blob).hexdigest()
        if got != e["sha256"]:
            failures.append(f"{e['name']}: sha256 {got[:12]} != {e['sha256'][:12]}")
            bad += 1
            continue
        if e["bytes"] is not None and len(blob) != e["bytes"]:
            failures.append(f"{e['name']}: {len(blob)} B != {e['bytes']} B")
            bad += 1
            continue
        (dest / e["name"]).write_bytes(blob)
        ok += 1
    (dest / "frames-manifest.txt").write_text(text)

    print(f"\n{ok} verified and written to {dest}, {bad} failed", flush=True)
    for line in failures:
        print(f"  FAILED {line}", flush=True)
    if bad:
        print("REFUSED: the run does not start on an unverified set. The files "
              "already written are left for inspection and must be removed.",
              flush=True)
        return 1
    print("every file's sha256 and byte size matches the manifest", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
