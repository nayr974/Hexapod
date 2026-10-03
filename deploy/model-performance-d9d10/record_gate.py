"""The `immutable-live-*.json` files are RECORDS, and this is what makes that true.

WHY THIS MODULE EXISTS. `check_live.py` used to end with two unconditional
`write_text(...)` calls -- `:585` and `:586` -- so **every** run of it rewrote
both `immutable-live-checks.json` and `immutable-live-fixture-plan.json`. That
made it a generator wearing a record's name: `OPERATIONAL.md` cites those files
as evidence, and evidence that rewrites itself on every run is output, not
evidence. It was never theoretical. On 2026-10-03 a single run on gx10-2
rewrote `immutable-live-fixture-plan.json` to the post-cutover engine's values
(`--gpu-memory-utilization` 0.753 -> 0.700, `--max-num-seqs` 8 -> 4,
`--max-num-batched-tokens` 8192 -> 2048) as a side effect of checking an
unrelated figure, and it had to be reverted byte-for-byte with `git checkout
--`. The harness had no authority to move qualification evidence on its way
past, and the prose and the file had already diverged inside single commits as
the case count grew (30, 36, 42).

SO THE DEFAULT RUN READS AND COMPARES, and regeneration is an explicit flag.
`compare()` takes what the run WOULD have written and the record on disk and
names the keys that differ; `write_record()` is the only writer, reached only
from `--regenerate`, and it stamps the file with the fact that it was
regenerated, by which run and when -- so a regenerated record is still a
record and says so on its face.

WHAT IS NEVER PRINTED. A difference under an `Env` key is reported by VARIABLE
NAME and count only, never by value, at any depth: `secret_path()` stops the
walk at such a node instead of descending into it, so there is no path by
which a value reaches stdout. Values are rendered for everything else --
engine argv, container and image ids, binds, case names -- which is what makes
a disagreement actionable. Lengths, types and names are reported for the
withheld nodes, which is enough to see that one moved.

WHAT THE PROVENANCE BLOCK NAMES, AND WHY IT NAMES A DIGEST. A regenerated
record carries the keys that moved AND the sha256 of the bytes it replaced.
The key list alone made the record depend on its commit message: gx10-2's
regeneration on 2026-10-03 superseded a 36-case blob whose only identifier was
the commit (`3a9ad747`) named in the message, so a reader holding the file and
no git history could not say what it had replaced. A record that needs an
external document to be read is not self-contained. The digest is of the whole
previous file, bytes on disk, taken by `compare()` from the very bytes it read
for the comparison and carried to the writer -- not re-read afterwards, which
is the window in which a second process could have moved them.

WHY THE PROVENANCE BLOCK IS EXCLUDED FROM THE COMPARISON. It holds a timestamp
and a run id, so including it would make every default run after a
regeneration disagree with the record it just wrote -- a check that goes red
for the one reason that is not a finding teaches the reader to ignore it.
`strip_provenance()` removes exactly the one top-level key and the comparison
is of the substance.

NOTHING HERE TOUCHES THE BOX: it reads and writes JSON under a path it is
handed, and it is pure apart from that. The clock is a PARAMETER of
`provenance()` and not read here, so the tests pin a stamp instead of racing
the calendar.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, NamedTuple

#: The one top-level key a regenerated record carries and the comparison
#: ignores. See the docstring: it is provenance, not substance.
PROVENANCE_KEY = "regenerated"

#: Key names whose contents are never rendered. `live_plan.py` refuses to copy
#: or serialize `Config.Env` at all and that refusal is correct; this is the
#: same line drawn in the reporting. Matched case-insensitively against every
#: component of a difference's path, so `/payload/Env`, `/Env` and a future
#: `/candidate/environment` are all covered.
SECRET_KEYS = frozenset({"env", "environment"})

#: How much of a rendered value is printed before it is cut. A `Cmd` token or
#: a container id fits; a 400-character not-run reason does not, and a diff
#: nobody can read is a diff nobody reads.
VALUE_WIDTH = 160


class Difference(NamedTuple):
    """One named disagreement between a record on disk and a fresh run.

    `path` is the components from the document root, so a difference prints as
    `/cases[7]/result` and a reader can go straight to it. `record` and
    `computed` are the two sides, already withheld where the path is secret.
    """

    path: tuple[str | int, ...]
    kind: str
    detail: str

    @property
    def where(self) -> str:
        out = ""
        for part in self.path:
            out += f"[{part}]" if isinstance(part, int) else f"/{part}"
        return out or "/"

    def __str__(self) -> str:
        return f"{self.where}: {self.kind} -- {self.detail}"


def secret_path(path: tuple[str | int, ...]) -> bool:
    """True when ANY component names an environment block.

    Checked on the whole path rather than the leaf, and checked BEFORE the walk
    descends, so an `Env` entry can never be reached as `/payload/Env[3]` and
    rendered as an ordinary string.
    """
    return any(isinstance(p, str) and p.lower() in SECRET_KEYS for p in path)


def _render(value: Any) -> str:
    text = repr(value)
    if len(text) <= VALUE_WIDTH:
        return text
    return text[:VALUE_WIDTH] + f"... ({len(text)} chars)"


def _names(value: Any) -> str:
    """A withheld node described by its shape and its variable names only."""
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        names = sorted(x.split("=", 1)[0] for x in value)
        return f"{len(value)} entries, names {names}"
    if isinstance(value, dict):
        return f"mapping of {len(value)}, keys {sorted(map(str, value))}"
    return f"{type(value).__name__} (shape withheld)"


def differences(
    record: Any, computed: Any, path: tuple[str | int, ...] = ()
) -> list[Difference]:
    """Every named disagreement between `record` (on disk) and `computed`.

    ORDER: within a mapping, the keys that are MISSING FROM ONE SIDE come
    first, then the shared keys depth-first. A key that vanished or appeared is
    the finding that explains the others (a renamed field prints as one
    absence and one addition, not as a cascade of value changes), so it is read
    before them rather than buried among them.

    Lists are walked element by element -- a one-token change in a 39-token
    `Cmd` prints as `/payload/Cmd[12]` rather than as two 39-element dumps --
    with a length mismatch reported once, for the list, before its common
    prefix is compared.
    """
    if secret_path(path):
        if record != computed:
            return [
                Difference(
                    path,
                    "DIFFERS",
                    "values withheld; record "
                    + _names(record)
                    + "; run would write "
                    + _names(computed),
                )
            ]
        return []

    if type(record) is not type(computed) and not (
        isinstance(record, (int, float))
        and isinstance(computed, (int, float))
        and not isinstance(record, bool)
        and not isinstance(computed, bool)
    ):
        return [
            Difference(
                path,
                "TYPE",
                f"record {type(record).__name__}, run would write {type(computed).__name__}",
            )
        ]

    if isinstance(record, dict):
        out: list[Difference] = []
        for key in record:
            if key not in computed:
                out.append(
                    Difference(
                        (*path, key),
                        "NOT PRODUCED",
                        "in the record, absent from what this run would write"
                        if secret_path((*path, key))
                        else f"in the record as {_render(record[key])}, absent from this run",
                    )
                )
        for key in computed:
            if key not in record:
                out.append(
                    Difference(
                        (*path, key),
                        "ABSENT FROM RECORD",
                        "this run would write it; the record does not have the key"
                        if secret_path((*path, key))
                        else f"this run would write {_render(computed[key])}",
                    )
                )
        for key in record:
            if key in computed:
                out.extend(differences(record[key], computed[key], (*path, key)))
        return out

    if isinstance(record, list):
        out = []
        if len(record) != len(computed):
            out.append(
                Difference(
                    path,
                    "LENGTH",
                    f"record has {len(record)}, run would write {len(computed)}",
                )
            )
        for index in range(min(len(record), len(computed))):
            out.extend(differences(record[index], computed[index], (*path, index)))
        return out

    if record != computed:
        return [
            Difference(
                path,
                "VALUE",
                f"record {_render(record)}, run would write {_render(computed)}",
            )
        ]
    return []


def serialise(payload: Any) -> str:
    """The one serialisation this package writes. Both writers use it, and the
    FORMAT check below compares a record's bytes against it, so a hand-edit
    that reflows the file is a finding and not an invisible change."""
    return json.dumps(payload, indent=2) + "\n"


def provenance(
    *, run: str, at: str, box: str, moved: list[str], was_absent: bool,
    superseded: str | None,
) -> dict[str, Any]:
    """The block a regenerated record carries so it is still a record.

    `at` and `run` are passed in rather than read from the clock here: the
    caller owns the one reading, every record written by a run carries the same
    stamp, and the tests pin it instead of racing the calendar. `moved` is the
    PATHS that changed, never their values -- it is derived from
    `Difference.where`, which is already withheld where the path is secret.

    `superseded` is the sha256 of the bytes being replaced, and it goes in
    ALONGSIDE the key list, not instead of it: the keys say what moved, the
    digest says which file moved. It is None only for a brand-new record, and
    it is a REQUIRED keyword for that reason -- a default would let a caller
    that never computed it write `null` and read as a new file.
    """
    return {
        "note": "REGENERATED RECORD. Written by an explicit "
                "`check_live.py --regenerate`, which is the only path in this "
                "package that writes these files. The default run is read-only "
                "and compares; see record_gate.py. A record that says how it "
                "was made is still a record. `superseded_sha256` is the sha256 "
                "of the whole file this one replaced, bytes as they were on "
                "disk, so a reader holding a candidate predecessor can "
                "`sha256sum` it and match without consulting git; it is null "
                "only when there was no previous file.",
        "by": "deploy/model-performance-d9d10/check_live.py --regenerate",
        "run": run,
        "at": at,
        "box": box,
        "replaced": "NEW FILE, no previous record on this box" if was_absent
                    else (f"{len(moved)} differing key(s): " + ", ".join(moved)
                          if moved else "nothing: it agreed with the record it replaced"),
        "superseded_sha256": superseded,
    }


def strip_provenance(document: Any) -> tuple[Any, dict[str, Any] | None]:
    """`(substance, provenance or None)` -- exactly one top-level key removed."""
    if isinstance(document, dict) and PROVENANCE_KEY in document:
        stamp = document[PROVENANCE_KEY]
        return ({k: v for k, v in document.items() if k != PROVENANCE_KEY}, stamp)
    return (document, None)


class Outcome(NamedTuple):
    """One record's verdict. `state` is AGREES, DISAGREES, ABSENT or UNREADABLE.

    `sha256` is the digest of THE BYTES THIS COMPARISON READ -- the whole file,
    provenance block included -- or None when there was no file. It is a field
    rather than something the writer re-derives so that the digest recorded as
    superseded is of the bytes that were actually compared and replaced, with
    no second read between the two. It has no default: a caller that forgets it
    is a TypeError, not a record with a silent null.
    """

    name: str
    state: str
    diffs: list[Difference]
    stamp: dict[str, Any] | None
    sha256: str | None

    @property
    def ok(self) -> bool:
        return self.state == "AGREES"

    def lines(self) -> list[str]:
        """The report for this record: the verdict, then one line per key."""
        head = f"  {self.name}: {self.state}"
        if self.state == "DISAGREES":
            head += f", {len(self.diffs)} differing key" + ("s" if len(self.diffs) != 1 else "")
        out = [head]
        if self.stamp is not None:
            out.append(
                "    this record was REGENERATED: run "
                + str(self.stamp.get("run", "?"))
                + " at "
                + str(self.stamp.get("at", "?"))
            )
        out.extend("    " + str(d) for d in self.diffs)
        return out


def compare(path: Path, computed: Any) -> Outcome:
    """Read the record at `path` and name every way it differs from `computed`.

    An ABSENT file is a finding and is reported as one: this function never
    creates it. So is a file that parses but is not in this package's own
    serialisation, which is the only way a hand-edit to the bytes shows up at
    all once the object compares equal.

    THE SHA256 OF THE BYTES IS TAKEN HERE, from the single `read_bytes()` that
    feeds the comparison, and returned on the `Outcome`. A regeneration records
    it as the superseded digest, so what the record names as its predecessor is
    the bytes that were compared rather than whatever a later re-read found.
    """
    if not path.is_file():
        return Outcome(
            path.name,
            "ABSENT",
            [Difference((), "ABSENT", f"no record at {path}; `--regenerate` writes one")],
            None,
            None,
        )
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return Outcome(
            path.name,
            "UNREADABLE",
            [Difference((), "UNREADABLE", f"{type(error).__name__} parsing {path}")],
            None,
            digest,
        )
    substance, stamp = strip_provenance(document)
    diffs = differences(substance, computed)
    if serialise(document).encode("utf-8") != raw:
        diffs.append(
            Difference(
                (),
                "FORMAT",
                "the bytes on disk are not this package's serialisation "
                "(json.dumps indent=2 plus a trailing newline); the file has "
                "been reflowed or hand-edited",
            )
        )
    return Outcome(
        path.name, "AGREES" if not diffs else "DISAGREES", diffs, stamp, digest
    )


def write_record(path: Path, computed: Any, stamp: dict[str, Any]) -> None:
    """THE ONLY WRITER IN THIS PACKAGE. Reached only from `--regenerate`.

    The provenance block goes LAST, so a regeneration that changed nothing else
    is a diff of the final lines and nothing more.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialise({**computed, PROVENANCE_KEY: stamp}))


def gate(
    records: list[tuple[Path, Any]],
    *,
    regenerate: bool,
    run: str,
    at: str,
    box: str,
) -> tuple[int, list[str], str]:
    """Compare every record; write only if `regenerate`. `(exit, lines, clause)`.

    REGENERATION COMPARES FIRST AND SAYS WHAT IT MOVED. A regeneration that
    silently restates a record is the fault this module exists to close, so the
    differences are printed before the write and recorded inside the file, and
    `--regenerate` is a zero exit whatever it found: the operator asked for the
    write, and the differences are the answer, not the failure.

    AND IT SAYS WHICH FILE IT MOVED. The superseded digest handed to
    `provenance()` is `compare()`'s -- the bytes the comparison read, before
    `write_record()` overwrites them -- so the two are the same bytes by
    construction and not by timing.
    """
    outcomes = [compare(path, computed) for path, computed in records]
    lines = [
        f"RECORDS: {len(outcomes)} "
        + ("to regenerate" if regenerate else "compared, read-only")
    ]
    for outcome in outcomes:
        lines.extend(outcome.lines())

    if regenerate:
        for (path, computed), outcome in zip(records, outcomes, strict=True):
            write_record(
                path,
                computed,
                provenance(
                    run=run,
                    at=at,
                    box=box,
                    moved=[d.where for d in outcome.diffs],
                    was_absent=outcome.state == "ABSENT",
                    superseded=outcome.sha256,
                ),
            )
            lines.append(f"  {outcome.name}: REGENERATED by run {run}")
        return (0, lines, f"records REGENERATED ({len(outcomes)} written, run {run})")

    tally = {state: sum(1 for o in outcomes if o.state == state) for state in
             ("AGREES", "DISAGREES", "ABSENT", "UNREADABLE")}
    if all(o.ok for o in outcomes):
        return (0, lines, f"records AGREE ({tally['AGREES']} of {len(outcomes)})")
    said = {"DISAGREES": "disagree", "ABSENT": "absent", "UNREADABLE": "unreadable"}
    clause = (
        "records "
        + ", ".join(f"{tally[s]} {said[s]}" for s in said if tally[s])
        + f" (of {len(outcomes)})"
    )
    return (1, lines, clause)
