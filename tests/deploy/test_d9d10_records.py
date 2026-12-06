"""`check_live.py`'s two `immutable-live-*.json` files, as RECORDS.

WHY THIS FILE EXISTS. The harness used to write both files on every run,
unconditionally (`check_live.py:585` and `:586` before 2026-10-03), while
`OPERATIONAL.md` cited one of them as the evidence for its generation claim.
Evidence that rewrites itself when it is read is output. The default run is now
read-only and COMPARES; `--regenerate` is the only writer. These tests are what
stops that drifting back, and they are the reason the comparison can be trusted
at all: `record_gate.differences()` has to name the keys that moved WITHOUT
printing an environment value, and an untested redactor is the fault family
this repo keeps paying for (a `len(v) <= 34` filter that let three characters
of Ryan's speech through, 2026-10-02).

WHAT IT DOES NOT DO. It does not assert `git status`. A test that demanded a
clean tree would be red for every developer with uncommitted work -- a gate
that fails for the one reason that is not a finding teaches the reader to
ignore it. The property actually wanted is that a default run does not touch
the records, and `test_the_default_run_leaves_both_records_byte_identical`
asserts exactly that, by sha256 before and after, which holds in a dirty tree.

THE POPULATION THIS FILE COMPARES OVER, stated because it was not. The tests
below that run the harness compare its rebuilt records against the ones
committed under `bench/model-performance-d9d10/<hostname>/` -- **only where
THIS box has a committed record under ITS OWN hostname.** A box with no record
is skipped (`harness_runnable`); a box whose record was produced by a different
revision of the harness is skipped NAMING BOTH CASE COUNTS AND THE REMEDY
(`at_this_harness_revision`); a box whose record is at this revision and still
disagrees is RED, which is what the comparison is for.

That population is not an implementation detail, it is the finding this file
cost. On 2026-10-03 these tests were GREEN on gx10-1 and RED on gx10-2 -- two
failures -- because gx10-1's committed record was current and gx10-2's was an
older 36-case one against a harness that now produces 43: 39 differing keys,
and a red union receipt for the box that had not changed anything. The hole was
never the missing record, which already skipped; it was the committed-but-STALE
record, which failed as though the box had broken something. A harness change
is not landed until EACH box has regenerated its own record, because the
hostname rule means neither box can regenerate the other's, and the skip below
is what makes a lagging box VISIBLE rather than blocked. The skip is never
bare: a skip indistinguishable from "did not run" is the fault this repository
has paid for repeatedly, so it carries the two counts and the command.

NOTHING HERE TOUCHES THE BOX, and nothing here writes inside the repository:
every writing test writes under `tmp_path`. The one test that runs the harness
runs it in its DEFAULT mode, which writes nothing, and asserts the two records'
digests across it.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import socket
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "deploy" / "model-performance-d9d10"
HARNESS = PKG / "check_live.py"

#: Where the harness reads and writes this box's records. Same expression as
#: `check_live.py`'s `REPORT_DIR`, and deliberately the same shape: a box reads
#: and writes only under its own hostname, never a sibling's (commit 7da5aaf3).
REPORT_DIR = REPO / "bench" / "model-performance-d9d10" / socket.gethostname()
RECORDS = ("immutable-live-checks.json", "immutable-live-fixture-plan.json")

sys.path.insert(0, str(PKG))
import record_gate as rg  # noqa: E402 -- resolves only via the sys.path.insert above


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------- the walk


def test_an_identical_document_has_no_differences():
    doc = {"a": 1, "b": [1, 2, {"c": "d"}], "e": None, "f": True}
    assert rg.differences(doc, json.loads(json.dumps(doc))) == []


def test_a_changed_scalar_is_named_with_its_path_and_both_sides():
    diffs = rg.differences({"gmu": {"current": "0.700"}}, {"gmu": {"current": "0.650"}})
    assert len(diffs) == 1
    assert diffs[0].where == "/gmu/current"
    assert diffs[0].kind == "VALUE"
    assert "'0.700'" in str(diffs[0]) and "'0.650'" in str(diffs[0])


def test_a_list_is_walked_element_by_element_so_one_token_prints_as_one_key():
    """A 39-token `Cmd` with one token changed is one line, not two dumps."""
    record = {"Cmd": ["serve", "--gpu-memory-utilization", "0.700", "--max-num-seqs", "4"]}
    computed = {"Cmd": ["serve", "--gpu-memory-utilization", "0.700", "--max-num-seqs", "8"]}
    diffs = rg.differences(record, computed)
    assert [d.where for d in diffs] == ["/Cmd[4]"]
    assert "'4'" in str(diffs[0]) and "'8'" in str(diffs[0])


def test_a_length_mismatch_is_reported_once_for_the_list():
    diffs = rg.differences({"cases": [1, 2, 3]}, {"cases": [1, 2, 3, 4]})
    assert [(d.where, d.kind) for d in diffs] == [("/cases", "LENGTH")]
    assert "record has 3" in diffs[0].detail and "would write 4" in diffs[0].detail


def test_a_length_mismatch_does_not_hide_a_change_in_the_common_prefix():
    diffs = rg.differences({"cases": [1, 9]}, {"cases": [1, 2, 3]})
    assert [(d.where, d.kind) for d in diffs] == [("/cases", "LENGTH"), ("/cases[1]", "VALUE")]


def test_a_key_on_one_side_only_is_named_in_the_direction_it_is_missing():
    diffs = rg.differences({"gone": 1, "same": 2}, {"same": 2, "new": 3})
    by_where = {d.where: d.kind for d in diffs}
    assert by_where == {"/gone": "NOT PRODUCED", "/new": "ABSENT FROM RECORD"}


def test_the_absences_come_before_the_shared_keys():
    """The ORDER this module's docstring claims. A renamed field prints as one
    absence and one addition; reading those first explains the rest."""
    diffs = rg.differences({"a": 1, "dropped": 2}, {"a": 9})
    assert [d.where for d in diffs] == ["/dropped", "/a"]


def test_a_type_change_is_a_type_finding_not_a_value_one():
    diffs = rg.differences({"n": 4}, {"n": "4"})
    assert [(d.where, d.kind) for d in diffs] == [("/n", "TYPE")]


def test_an_int_and_a_float_are_compared_by_value_because_json_loses_the_distinction():
    assert rg.differences({"n": 4}, {"n": 4.0}) == []
    assert [d.kind for d in rg.differences({"n": 4}, {"n": 4.5})] == ["VALUE"]


def test_a_bool_against_a_number_is_a_type_finding():
    """`True == 1` in Python, and a record that said `true` where the run says
    `1` has changed. The numeric widening above must not swallow this."""
    assert [d.kind for d in rg.differences({"x": True}, {"x": 1})] == ["TYPE"]


def test_a_long_value_is_truncated_and_says_how_long_it_was():
    diffs = rg.differences({"reason": "a" * 500}, {"reason": "b" * 500})
    assert len(str(diffs[0])) < 2 * rg.VALUE_WIDTH + 200
    assert "chars)" in str(diffs[0])


# ------------------------------------------------------- what is never printed


SENTINEL = "zzz-this-value-must-never-be-printed-zzz"


@pytest.mark.parametrize(
    "record, computed",
    [
        ({"Env": [f"API_KEY={SENTINEL}"]}, {"Env": []}),
        ({"Env": []}, {"Env": [f"API_KEY={SENTINEL}"]}),
        (
            {"payload": {"Env": [f"HF_HOME={SENTINEL}"]}},
            {"payload": {"Env": ["HF_HOME=/other"]}},
        ),
        (
            {"deep": {"environment": {"k": SENTINEL}}},
            {"deep": {"environment": {"k": "other"}}},
        ),
        ({"payload": {"Env": [f"A={SENTINEL}"]}}, {"payload": {}}),
        ({"payload": {}}, {"payload": {"Env": [f"A={SENTINEL}"]}}),
    ],
)
def test_no_environment_value_reaches_the_report_at_any_depth(record, computed):
    """The one assertion this module exists for. Every shape that could put an
    environment value into the output -- added, removed, changed, nested, and
    the whole key appearing or vanishing -- is driven, and the rendered
    difference is searched for the value."""
    diffs = rg.differences(record, computed)
    assert diffs, "the fixtures must actually differ or this proves nothing"
    rendered = "\n".join(str(d) for d in diffs)
    assert SENTINEL not in rendered
    assert f"={SENTINEL}" not in rendered


def test_an_environment_difference_still_names_its_variables_and_counts():
    diffs = rg.differences(
        {"payload": {"Env": [f"HF_HOME={SENTINEL}", f"VLLM_HOST_IP={SENTINEL}"]}},
        {"payload": {"Env": [f"HF_HOME={SENTINEL}"]}},
    )
    assert [(d.where, d.kind) for d in diffs] == [("/payload/Env", "DIFFERS")]
    detail = diffs[0].detail
    assert "VLLM_HOST_IP" in detail and "HF_HOME" in detail
    assert "2 entries" in detail and "1 entries" in detail
    assert SENTINEL not in detail


def test_the_walk_does_not_descend_into_an_environment_block():
    """Not merely redacted at the leaf: the walk STOPS at the node, so there is
    no code path on which an entry is reached as `/payload/Env[3]` and rendered
    as an ordinary string."""
    diffs = rg.differences(
        {"payload": {"Env": ["A=1", "B=2", "C=3", f"D={SENTINEL}"]}},
        {"payload": {"Env": ["A=1", "B=2", "C=3", "D=4"]}},
    )
    assert [d.where for d in diffs] == ["/payload/Env"]


@pytest.mark.parametrize("name", ["Env", "env", "ENV", "environment", "Environment"])
def test_secret_path_matches_every_spelling_of_the_environment_keys(name):
    assert rg.secret_path(("payload", name))
    assert rg.secret_path(("payload", name, 3))


@pytest.mark.parametrize("name", ["Envoy", "envelope", "Cmd", "Binds"])
def test_secret_path_does_not_match_a_key_that_merely_starts_the_same(name):
    """`Binds` and `Cmd` are exactly the keys a disagreement must print, and a
    prefix match on `env` would silence `envelope`-shaped names for nothing."""
    assert not rg.secret_path(("payload", name))


def test_an_argv_value_is_printed_because_that_is_what_makes_a_finding_usable():
    diffs = rg.differences(
        {"payload": {"Cmd": ["--max-num-seqs", "8"]}},
        {"payload": {"Cmd": ["--max-num-seqs", "4"]}},
    )
    assert "'8'" in str(diffs[0]) and "'4'" in str(diffs[0])


# ----------------------------------------------------------- the provenance


STAMP = {
    "note": "REGENERATED RECORD.",
    "by": "deploy/model-performance-d9d10/check_live.py --regenerate",
    "run": "testbox-20260101T000000Z-pid1",
    "at": "2026-01-01T00:00:00Z",
    "box": "testbox",
    "replaced": "nothing",
    "superseded_sha256": None,
}


def test_strip_provenance_removes_exactly_the_one_key():
    doc = {"a": 1, rg.PROVENANCE_KEY: STAMP}
    body, stamp = rg.strip_provenance(doc)
    assert body == {"a": 1}
    assert stamp == STAMP


def test_strip_provenance_on_a_document_without_one_returns_it_unchanged():
    assert rg.strip_provenance({"a": 1}) == ({"a": 1}, None)


def test_a_regenerated_record_still_agrees_on_the_next_default_run(tmp_path):
    """THE REASON THE PROVENANCE IS EXCLUDED. It carries a timestamp and a run
    id, so comparing it would make every run after a regeneration disagree for
    the one reason that is not a finding."""
    path = tmp_path / "immutable-live-checks.json"
    payload = {"cases": [{"case": "x", "result": "pass"}], "box": "testbox"}
    rg.write_record(path, payload, STAMP)
    outcome = rg.compare(path, payload)
    assert outcome.state == "AGREES"
    assert outcome.ok
    assert outcome.stamp == STAMP
    assert any("REGENERATED" in line for line in outcome.lines())


def test_the_provenance_block_is_written_last():
    """So a regeneration that changed nothing else is a diff of the final
    lines and nothing more."""
    text = rg.serialise({"a": 1, "b": 2, rg.PROVENANCE_KEY: STAMP})
    assert list(json.loads(text)) == ["a", "b", rg.PROVENANCE_KEY]
    assert text.index(rg.PROVENANCE_KEY) > text.index('"b"')


def test_provenance_records_the_run_and_the_time_it_was_handed():
    stamp = rg.provenance(run="r1", at="2026-01-01T00:00:00Z", box="b",
                          moved=[], was_absent=False, superseded="ab" * 32)
    assert stamp["run"] == "r1"
    assert stamp["at"] == "2026-01-01T00:00:00Z"
    assert stamp["box"] == "b"
    assert "--regenerate" in stamp["by"]
    assert "REGENERATED RECORD" in stamp["note"]


def test_provenance_says_which_keys_it_replaced_and_nothing_of_their_values():
    stamp = rg.provenance(run="r1", at="t", box="b",
                          moved=["/payload/Env", "/payload/Cmd[4]"], was_absent=False,
                          superseded="cd" * 32)
    assert "/payload/Env" in stamp["replaced"]
    assert "2 differing key" in stamp["replaced"]


def test_provenance_distinguishes_a_brand_new_record_from_a_replacement():
    fresh = rg.provenance(run="r", at="t", box="b", moved=[], was_absent=True,
                          superseded=None)
    assert "NEW FILE" in fresh["replaced"]
    agreed = rg.provenance(run="r", at="t", box="b", moved=[], was_absent=False,
                           superseded="ef" * 32)
    assert "nothing" in agreed["replaced"]


# --------------------------------------- the superseded file, named in the file


def test_provenance_carries_the_superseded_digest_ALONGSIDE_the_key_list():
    """WHY THIS EXISTS. gx10-2's 2026-10-03 regeneration superseded a 36-case
    blob whose only identifier was the commit sha in the message that replaced
    it (`3a9ad747`). The keys that moved were in the file; the file that moved
    was not. A record that needs an external document to be read is not
    self-contained, so the digest goes in BESIDE the key list -- the keys say
    what moved, the digest says which file moved -- and neither replaces the
    other."""
    stamp = rg.provenance(run="r", at="t", box="b", moved=["/cases", "/box"],
                          was_absent=False, superseded="7f" * 32)
    assert stamp["superseded_sha256"] == "7f" * 32
    assert "/cases" in stamp["replaced"] and "/box" in stamp["replaced"]
    assert "2 differing key" in stamp["replaced"]


def test_the_superseded_digest_has_no_default_so_a_caller_cannot_forget_it():
    """SEEN TO FAIL, and the reason the keyword is required. A default of None
    would let a caller that never computed the digest write `null`, which is
    the form a brand-new record takes -- an instrument reporting "nothing was
    replaced" when what happened is "nobody looked"."""
    with pytest.raises(TypeError):
        rg.provenance(run="r", at="t", box="b", moved=[], was_absent=False)


def test_compare_returns_the_digest_of_the_bytes_it_read(tmp_path):
    path = tmp_path / "r.json"
    rg.write_record(path, {"a": 1}, STAMP)
    assert rg.compare(path, {"a": 1}).sha256 == sha256_of(path)


def test_compare_reports_no_digest_for_a_record_that_is_not_there(tmp_path):
    assert rg.compare(tmp_path / "gone.json", {"a": 1}).sha256 is None


def test_compare_still_digests_a_record_it_could_not_parse(tmp_path):
    """An unreadable predecessor is still the file that was replaced, and a
    regeneration over it must name it. The digest is of bytes, so it does not
    need the parse to succeed."""
    path = tmp_path / "broken.json"
    path.write_bytes(b"{not json")
    outcome = rg.compare(path, {"a": 1})
    assert outcome.state == "UNREADABLE"
    assert outcome.sha256 == sha256_of(path)


def test_a_regeneration_names_the_sha256_of_the_file_it_overwrote(tmp_path):
    """THE PROPERTY, end to end and measured: the digest in the new file is the
    digest the old file had, taken before the write. Checked against a digest
    this test took itself, from the bytes, before calling the gate."""
    path = tmp_path / "immutable-live-checks.json"
    rg.write_record(path, {"cases": [1, 2, 3], "box": "b"}, STAMP)
    predecessor = sha256_of(path)
    code, _, _ = rg.gate(
        [(path, {"cases": [1, 2, 3, 4], "box": "b"})],
        regenerate=True, run="run-9", at="t", box="b",
    )
    assert code == 0
    stamp = json.loads(path.read_text())[rg.PROVENANCE_KEY]
    assert stamp["superseded_sha256"] == predecessor
    assert sha256_of(path) != predecessor, "the file did not change at all"
    assert "/cases" in stamp["replaced"]


def test_a_brand_new_record_says_null_rather_than_a_digest_of_nothing(tmp_path):
    path = tmp_path / "fresh" / "immutable-live-checks.json"
    rg.gate([(path, {"a": 1})], regenerate=True, run="r", at="t", box="b")
    stamp = json.loads(path.read_text())[rg.PROVENANCE_KEY]
    assert stamp["superseded_sha256"] is None
    assert "NEW FILE" in stamp["replaced"]


def test_the_digest_is_of_the_whole_previous_file_including_its_own_stamp(tmp_path):
    """Two regenerations in a row: the second's `superseded_sha256` is the
    digest of the file the FIRST wrote, stamp included. That is what a reader
    with a candidate predecessor in hand can `sha256sum` and match -- the
    substance alone would not reproduce it."""
    path = tmp_path / "immutable-live-checks.json"
    rg.gate([(path, {"a": 1})], regenerate=True, run="r1", at="t1", box="b")
    first = sha256_of(path)
    assert rg.PROVENANCE_KEY in json.loads(path.read_text())
    rg.gate([(path, {"a": 2})], regenerate=True, run="r2", at="t2", box="b")
    assert json.loads(path.read_text())[rg.PROVENANCE_KEY]["superseded_sha256"] == first


def test_the_note_tells_a_reader_what_the_superseded_digest_is_of():
    """The record is read by someone with the file and nothing else, so the
    block explains its own new key rather than relying on this repository."""
    stamp = rg.provenance(run="r", at="t", box="b", moved=[], was_absent=False,
                          superseded="22" * 32)
    assert "superseded_sha256" in stamp["note"]
    assert "sha256sum" in stamp["note"]


# --------------------------------------------------------------- the compare


def test_an_absent_record_is_a_finding_and_is_not_created(tmp_path):
    path = tmp_path / "nothing-here.json"
    outcome = rg.compare(path, {"a": 1})
    assert outcome.state == "ABSENT"
    assert not outcome.ok
    assert not path.exists(), "compare() created the record it was asked to read"
    assert "--regenerate" in str(outcome.diffs[0])


def test_an_unparseable_record_is_a_finding_rather_than_an_exception(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json")
    outcome = rg.compare(path, {"a": 1})
    assert outcome.state == "UNREADABLE"
    assert not outcome.ok


def test_bytes_that_parse_equal_but_are_reflowed_are_a_format_finding(tmp_path):
    """The only way a hand-edit to the bytes shows up once the object compares
    equal. A record is bytes, not just an object."""
    path = tmp_path / "r.json"
    payload = {"a": 1, "b": [1, 2]}
    path.write_text(json.dumps(payload, indent=4) + "\n")
    outcome = rg.compare(path, payload)
    assert outcome.state == "DISAGREES"
    assert [d.kind for d in outcome.diffs] == ["FORMAT"]


def test_a_missing_trailing_newline_is_a_format_finding(tmp_path):
    path = tmp_path / "r.json"
    payload = {"a": 1}
    path.write_text(json.dumps(payload, indent=2))
    assert [d.kind for d in rg.compare(path, payload).diffs] == ["FORMAT"]


def test_a_record_written_by_write_record_agrees_byte_for_byte(tmp_path):
    path = tmp_path / "sub" / "dir" / "r.json"
    payload = {"a": 1, "b": {"c": [1, 2, 3]}}
    rg.write_record(path, payload, STAMP)
    assert path.read_bytes().endswith(b"\n")
    assert rg.compare(path, payload).state == "AGREES"


# ------------------------------------------------------------------ the gate


def test_the_default_gate_writes_nothing_at_all(tmp_path):
    """Not even the directory: a default run that created an empty tree would
    still be a run that wrote."""
    missing = tmp_path / "never-created" / "r.json"
    code, lines, clause = rg.gate(
        [(missing, {"a": 1})], regenerate=False, run="r", at="t", box="b"
    )
    assert code == 1
    assert not missing.parent.exists()
    assert "absent" in clause
    assert any("read-only" in line for line in lines)


def test_the_default_gate_exits_zero_and_says_so_when_both_records_agree(tmp_path):
    payloads = []
    for name in RECORDS:
        path = tmp_path / name
        payload = {"name": name}
        rg.write_record(path, payload, STAMP)
        payloads.append((path, payload))
    code, lines, clause = rg.gate(payloads, regenerate=False, run="r", at="t", box="b")
    assert code == 0
    assert clause == "records AGREE (2 of 2)"
    digests = [sha256_of(p) for p, _ in payloads]
    rg.gate(payloads, regenerate=False, run="r2", at="t2", box="b")
    assert [sha256_of(p) for p, _ in payloads] == digests


def test_the_default_gate_exits_non_zero_and_names_the_keys_on_a_disagreement(tmp_path):
    path = tmp_path / "r.json"
    rg.write_record(path, {"gmu": "0.700", "seqs": 4}, STAMP)
    code, lines, clause = rg.gate(
        [(path, {"gmu": "0.650", "seqs": 4})],
        regenerate=False, run="r", at="t", box="b",
    )
    assert code == 1
    assert "disagree" in clause
    assert any("/gmu" in line and "'0.650'" in line for line in lines)


def test_the_clause_counts_each_outcome_when_they_are_mixed(tmp_path):
    good = tmp_path / "good.json"
    rg.write_record(good, {"a": 1}, STAMP)
    code, _, clause = rg.gate(
        [(good, {"a": 1}), (tmp_path / "gone.json", {"a": 1})],
        regenerate=False, run="r", at="t", box="b",
    )
    assert code == 1
    assert "1 absent" in clause and "of 2" in clause


def test_regenerate_is_the_only_path_that_writes(tmp_path):
    path = tmp_path / "fresh" / "r.json"
    payload = {"a": 1}
    code, lines, clause = rg.gate(
        [(path, payload)], regenerate=True, run="run-1", at="t", box="b"
    )
    assert code == 0
    assert path.is_file()
    assert "REGENERATED" in clause and "run-1" in clause
    assert any("REGENERATED by run run-1" in line for line in lines)
    written = json.loads(path.read_text())
    assert written[rg.PROVENANCE_KEY]["run"] == "run-1"
    assert "NEW FILE" in written[rg.PROVENANCE_KEY]["replaced"]


def test_regenerate_says_in_the_file_which_keys_it_moved():
    """A regenerated record states on its face what it replaced, so a
    regeneration cannot silently restate a record."""
    stamp = rg.provenance(run="r", at="t", box="b", moved=["/gmu"], was_absent=False,
                          superseded="01" * 32)
    assert "/gmu" in stamp["replaced"]


def test_regenerate_never_writes_an_environment_value_into_the_stamp(tmp_path):
    """The stamp carries the PATHS that moved, which are already withheld
    where the path is secret. A value must not arrive through this door."""
    path = tmp_path / "r.json"
    rg.write_record(path, {"payload": {"Env": [f"A={SENTINEL}"]}}, STAMP)
    rg.gate(
        [(path, {"payload": {"Env": ["A=other"]}})],
        regenerate=True, run="r", at="t", box="b",
    )
    written = json.loads(path.read_text())
    assert written[rg.PROVENANCE_KEY]["replaced"].count("/payload/Env") == 1
    assert SENTINEL not in json.dumps(written[rg.PROVENANCE_KEY])


# ------------------------------------------------ the harness's own structure


def test_the_harness_itself_contains_no_writer():
    """Every repository write in this package goes through
    `record_gate.write_record`, which `--regenerate` is the only caller of. If
    a `write_text` ever comes back into the harness, this is what says so.

    READ WITH `ast`, NOT A GREP, and the difference is not pedantry: the
    harness's own docstring and comments QUOTE `write_text(...)` while
    explaining why it is gone, so a substring instrument reads the explanation
    as the defect. The first draft of this test did exactly that.
    """
    tree = ast.parse(HARNESS.read_text(), filename=str(HARNESS))
    called = sorted({
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"write_text", "write_bytes", "write"}
    })
    assert called == [], called


def test_that_writer_check_is_seen_to_fail():
    """The must-fail receipt for the check above: a check that cannot fail is
    worse than none, and an `ast` walk pointed at the wrong node type would
    pass over a file full of writes."""
    tree = ast.parse("from pathlib import Path\nPath('x').write_text('y')\n")
    called = [
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"write_text", "write_bytes", "write"}
    ]
    assert called == ["write_text"]


def test_the_harness_declares_the_regenerate_flag():
    assert '"--regenerate"' in HARNESS.read_text() or "'--regenerate'" in HARNESS.read_text()


def test_the_records_are_read_from_this_worktree():
    """The worktree receipt every `tools/`-adjacent test here carries: a run in
    a worktree must have measured THAT worktree's files."""
    assert PKG.parents[1] == REPO
    assert (REPO / "Makefile").is_file()
    assert Path(rg.__file__).resolve().parent == PKG


# -------------------------------------------------------------- the real run


def _run_harness(*args: str, env_extra: dict[str, str] | None = None,
                 ) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HARNESS), *args],
        capture_output=True, text=True, timeout=120, cwd=str(REPO),
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", **(env_extra or {})},
    )


@pytest.fixture
def harness_runnable():
    """Skip, naming what is missing, on a box this harness cannot run on.

    The recipe check reuses the harness's OWN diagnostic rather than
    duplicating its path list here, so the two cannot drift. A box with no
    committed record under its hostname is skipped rather than failed: the
    records are per-box by design (commit 7da5aaf3) and a third box has none
    until it regenerates one.
    """
    if not REPORT_DIR.is_dir():
        pytest.skip(f"no committed record directory for this box at {REPORT_DIR}")
    for name in RECORDS:
        if not (REPORT_DIR / name).is_file():
            pytest.skip(f"{REPORT_DIR / name} is not committed on this box")
    probe = _run_harness("--help")
    if probe.returncode != 0 and "generator recipe not found" in probe.stderr:
        pytest.skip("the generator recipe checkout is absent: " + probe.stderr.strip())
    assert probe.returncode == 0, probe.stderr
    return True


#: The record that carries the case roster. The fixture plan beside it has no
#: roster of its own, and the two are written by one run of one harness, so the
#: revision below is read off this one.
ROSTER_RECORD = "immutable-live-checks.json"

#: The verdict line's two counts. `check_live.py` prints `N recorded checks`
#: and, when any case could not be run here, `, M NOT RUN (see report)`; the
#: roster is N + M. `RECORD-MISMATCH` replaces only the leading PASS word and
#: leaves both counts exactly where they were, which is why this reads on a
#: disagreeing run as well as an agreeing one.
RECORDED_RE = re.compile(r"(\d+) recorded checks")
NOT_RUN_RE = re.compile(r"(\d+) NOT RUN")


class HarnessRun(NamedTuple):
    """One DEFAULT run of the harness, with the records' digests either side."""

    done: subprocess.CompletedProcess[str]
    before: dict[str, str]
    after: dict[str, str]
    verdict: str


def _record_roster_size() -> int:
    """How many cases THIS BOX's committed record holds.

    A list length, nothing else: no case's `result` or `reason` and no other
    field feeds it, which is what makes the comparison below unable to mask a
    change in any of them.
    """
    substance, _ = rg.strip_provenance(
        json.loads((REPORT_DIR / ROSTER_RECORD).read_text())
    )
    return len(substance["cases"])


def _harness_roster_size(verdict: str) -> int:
    """How many cases the RUNNING harness produces, off its own verdict line.

    Read from the instrument's own output rather than recomputed here: the
    roster is built in `check_live.py`'s module body and there is no read-only
    way to obtain the rebuilt list itself, so the two numbers the harness
    already prints are the honest source. Both are required to parse -- a
    verdict line that stopped printing them is a failure here, not a zero.
    """
    recorded = RECORDED_RE.search(verdict)
    assert recorded, f"the verdict line no longer prints its count: {verdict!r}"
    not_run = NOT_RUN_RE.search(verdict)
    return int(recorded.group(1)) + (int(not_run.group(1)) if not_run else 0)


@pytest.fixture
def default_run(harness_runnable) -> HarnessRun:
    """One default run, with both records' digests taken either side of it.

    The digests are taken HERE, around the run, rather than in the test, so
    that every test downstream of this fixture is downstream of a run whose
    write-nothing property was measured -- including the ones that go on to
    skip. A stale record must not buy a run the freedom to write.
    """
    before = {name: sha256_of(REPORT_DIR / name) for name in RECORDS}
    done = _run_harness()
    after = {name: sha256_of(REPORT_DIR / name) for name in RECORDS}
    lines = done.stdout.strip().splitlines()
    assert lines, done.stdout + done.stderr
    return HarnessRun(done, before, after, lines[-1])


def revision_skip_reason(mine: int, theirs: int) -> str | None:
    """None when the rosters are the same size; else WHY THIS BOX IS SKIPPED.

    A FUNCTION RATHER THAN A BRANCH INSIDE THE FIXTURE so that the message can
    be driven by a test instead of described by one -- see
    `test_a_record_a_revision_behind_skips_naming_both_counts_and_the_remedy`.
    The message carries BOTH counts and the command, and a bare skip is
    refused: a skip indistinguishable from "did not run" is the instrument
    fault this repository has paid for most often.
    """
    if mine == theirs:
        return None
    return (
        f"THIS BOX'S RECORD IS A HARNESS REVISION BEHIND: its {ROSTER_RECORD} "
        f"has {mine} cases, the harness running here produces {theirs}. The "
        f"comparison is skipped rather than failed because it would be "
        f"comparing answers to different questions, and this box has broken "
        f"nothing. REMEDY, on THIS box ({socket.gethostname()}) and no other, "
        f"because a box reads and writes only under its own hostname: "
        f"`python3 deploy/model-performance-d9d10/check_live.py --regenerate`, "
        f"then commit the two files under {REPORT_DIR}."
    )


@pytest.fixture
def at_this_harness_revision(default_run: HarnessRun) -> HarnessRun:
    """Skip, NAMING BOTH COUNTS AND THE REMEDY, where this box's record was
    produced by a different revision of the harness.

    WHAT "THE SAME REVISION" MEANS HERE: the size of the case roster, read off
    the two files themselves -- `len(cases)` in this box's committed record,
    against `recorded checks + NOT RUN` on the running harness's own verdict
    line. Chosen over anything richer because of what it CANNOT do: the skip
    below is reached only when the two numbers DIFFER, so a record at an equal
    roster size that disagrees in its contents -- a `result` that flipped, a
    `reason` that moved, `/box`, `/recipe`, a replayed gmu baseline, a
    generator hash, even a reflowed byte -- never reaches it and is reported as
    the RED it is. Neither number is derived from any leaf value: one is a list
    length, the other the sum of two counts the harness prints from that same
    list's length and its pass/not-run partition, and
    `test_the_verdict_lines_two_counts_partition_the_records_own_roster` below
    pins that arithmetic against the record's own contents rather than taking
    the labels' word for it.

    AND THE COUNT CANNOT MOVE FOR A REASON THAT IS NOT A REVISION, which is
    the other direction this could have gone wrong in -- a content-driven count
    change would be skipped instead of failed. The roster is appended
    unconditionally from the harness source's own fixture lists, and the one
    branch in it that depends on what this box has, the generation-evidence
    section at `check_live.py:138-171`, appends EXACTLY ONE case in both arms:
    `passed(...)` when the nine pristine originals are present, and a
    `records.append({... 'result': 'not run'})` naming the missing inputs when
    they are not. gx10-1 takes the second arm and gx10-2 the first, and both
    boxes' records hold 43 cases.

    A ROSTER REORDERED OR RENAMED AT AN EQUAL COUNT is a revision change this
    does not catch, and it is deliberately left to fail rather than skip: the
    harness exits non-zero, the report names every `/cases[N]/case` that moved,
    and a reader sees the cause. Erring toward RED is the safe direction for a
    check whose other outcome is silence.
    """
    reason = revision_skip_reason(
        _record_roster_size(), _harness_roster_size(default_run.verdict)
    )
    if reason is not None:
        pytest.skip(reason)
    return default_run


# ------------------------------------- the revision rule, driven not described


def test_a_record_a_revision_behind_skips_naming_both_counts_and_the_remedy():
    """SEEN TO FAIL, DRIVEN: the gx10-2 case, 36 against 43, put through the
    decision and its message read. Every clause is checked because the whole
    point of this skip is that it is not bare -- a reader of a skipped run must
    be able to tell a lagging box from a check that never ran, and to fix it
    without finding this file."""
    reason = revision_skip_reason(36, 43)
    assert reason is not None
    assert "36" in reason and "43" in reason, reason
    assert "--regenerate" in reason, reason
    assert "check_live.py" in reason, reason
    assert socket.gethostname() in reason, reason
    assert str(REPORT_DIR) in reason, reason
    assert "hostname" in reason, reason
    assert len(reason) > 160, "a one-line skip is the bare skip this refuses"


def test_a_record_at_this_revision_does_not_skip_whatever_else_is_wrong_with_it():
    """THE OTHER HALF, and the one that matters: at an equal roster size the
    decision returns None and the comparison proceeds to its RED. There is no
    second argument to this function -- no content, no digest, no key list --
    so nothing about what the record SAYS can reach the skip."""
    assert revision_skip_reason(43, 43) is None
    assert revision_skip_reason(0, 0) is None


def test_a_box_AHEAD_of_the_harness_is_skipped_in_the_same_words():
    """A worktree checked out behind a record that was regenerated on main is
    the same disagreement from the other side, and it is not a finding about
    the box either."""
    reason = revision_skip_reason(43, 36)
    assert reason is not None
    assert "43" in reason and "36" in reason


def test_the_roster_size_is_read_from_the_list_and_not_from_any_answer(tmp_path):
    """What makes the claim above true rather than asserted: `_record_roster_size`
    is given two records identical in length and opposite in every answer, and
    returns the same number for both."""
    agreeing = {"cases": [{"case": "a", "result": "pass"},
                          {"case": "b", "result": "pass"}], "box": "b"}
    disagreeing = {"cases": [{"case": "a", "result": "not run", "reason": "x"},
                             {"case": "zz", "result": "not run", "reason": "y"}],
                   "box": "OTHER"}
    sizes = []
    for document in (agreeing, disagreeing):
        path = tmp_path / ROSTER_RECORD
        path.write_text(rg.serialise(document))
        sizes.append(len(rg.strip_provenance(json.loads(path.read_text()))[0]["cases"]))
    assert sizes == [2, 2]


def test_the_roster_size_ignores_the_provenance_block(tmp_path):
    """A regenerated record carries one extra top-level key. It is not a case,
    and a revision check that counted it would read every regenerated record as
    a revision ahead of itself."""
    path = tmp_path / ROSTER_RECORD
    rg.write_record(path, {"cases": [{"case": "a", "result": "pass"}]}, STAMP)
    substance, stamp = rg.strip_provenance(json.loads(path.read_text()))
    assert stamp is not None
    assert len(substance["cases"]) == 1


def test_the_harness_roster_size_reads_both_counts_off_one_verdict_line():
    """Including the `RECORD-MISMATCH` form, which is the only form this is ever
    read in when it matters: the verdict word changes and the two counts do
    not. Driven with lines of each shape rather than with the live run, which
    can only be one of them at a time."""
    passing = ("PASS 43 recorded checks; fixtures only; real Docker/service "
               "calls = 0; report under /x; records AGREE (2 of 2)")
    assert _harness_roster_size(passing) == 43
    not_run = ("PASS-WITH-1-NOT-RUN 42 recorded checks, 1 NOT RUN (see report); "
               "fixtures only; real Docker/service calls = 0; report under /x; "
               "records AGREE (2 of 2)")
    assert _harness_roster_size(not_run) == 43
    mismatch = ("RECORD-MISMATCH 42 recorded checks, 1 NOT RUN (see report); "
                "fixtures only; real Docker/service calls = 0; report under "
                "/x; records 1 disagree (of 2)")
    assert _harness_roster_size(mismatch) == 43


def test_a_verdict_line_that_stopped_printing_its_count_is_a_failure_not_a_zero():
    """SEEN TO FAIL. A regex that silently returned 0 would make every box look
    a revision behind and skip the whole comparison -- the instrument reporting
    its own breakage as the population being empty."""
    with pytest.raises(AssertionError):
        _harness_roster_size("PASS; fixtures only; records AGREE (2 of 2)")


def test_the_help_text_names_the_flag_and_says_the_default_is_read_only(harness_runnable):
    out = _run_harness("--help").stdout
    assert "--regenerate" in out
    assert "READ-ONLY" in out or "read-only" in out.lower()


def test_an_unknown_flag_is_refused_rather_than_ignored(harness_runnable):
    done = _run_harness("--regenrate")
    assert done.returncode == 2, done.stdout + done.stderr


def test_the_default_run_leaves_both_records_byte_identical(default_run: HarnessRun):
    """THE RULING, as a measurement. The property is the digests, not
    `git status`: this holds in a tree somebody is working in.

    IT DEPENDS ON `default_run`, NOT ON AGREEMENT, deliberately. The exit code
    is only checked to be one of the gate's two read-only values -- 0 when both
    records agree, 1 when one of them does not -- because whether they agree is
    another test's finding, and a box whose record is a revision behind is
    exactly the box where you still want to know the harness wrote nothing. The
    old assertion here was `returncode == 0`, which made this test one of the
    two that went red on gx10-2 for a stale record it had not caused.
    """
    assert default_run.done.returncode in (0, 1), (
        default_run.done.stdout + default_run.done.stderr
    )
    assert default_run.after == default_run.before


def test_the_default_runs_verdict_line_keeps_its_counts_and_adds_the_records(
    at_this_harness_revision: HarnessRun,
):
    """The existing verdict line still reads as it did -- `PASS` or
    `PASS-WITH-N-NOT-RUN`, the recorded-check count, the fixtures-only clause
    and the report directory -- with the records' verdict appended to the SAME
    line, so a `grep PASS` cannot read green off a run whose records moved.

    THIS IS THE RED for a record at this revision that still disagrees. It is
    not skippable: the fixture above has already established that the two
    rosters are the same size, so a non-zero exit here is the records moving
    under a harness that did not."""
    done = at_this_harness_revision.done
    assert done.returncode == 0, done.stdout + done.stderr
    verdict = at_this_harness_revision.verdict
    assert verdict.startswith(("PASS ", "PASS-WITH-"))
    assert "recorded checks" in verdict
    assert "fixtures only; real Docker/service calls = 0" in verdict
    assert "report under " + str(REPORT_DIR) in verdict
    assert "records AGREE (2 of 2)" in verdict


def test_the_verdict_lines_two_counts_partition_the_records_own_roster(
    at_this_harness_revision: HarnessRun,
):
    """THE LABEL AGAINST THE ARITHMETIC. The revision check above adds the
    verdict line's two counts and calls the sum a roster size, so this is where
    that is checked to be what the words say rather than taken on trust: the
    `recorded checks` count is the record's `pass` cases, the `NOT RUN` count
    is the rest, and nothing falls between them. A verdict line that began
    counting something else -- assertions, fixtures, files -- would still print
    two plausible numbers, and the revision check would silently compare the
    wrong quantity."""
    substance, _ = rg.strip_provenance(
        json.loads((REPORT_DIR / ROSTER_RECORD).read_text())
    )
    cases = substance["cases"]
    verdict = at_this_harness_revision.verdict
    recorded = RECORDED_RE.search(verdict)
    not_run = NOT_RUN_RE.search(verdict)
    assert recorded, verdict
    assert int(recorded.group(1)) == sum(1 for c in cases if c["result"] == "pass")
    counted_not_run = int(not_run.group(1)) if not_run else 0
    assert counted_not_run == sum(1 for c in cases if c["result"] != "pass")
    assert _harness_roster_size(verdict) == len(cases)


def test_the_not_run_case_stays_recorded_as_not_run(at_this_harness_revision: HarnessRun):
    """On gx10-1 the generation evidence cannot be reproduced: the checkout
    holds the five generator scripts and none of the nine pristine originals.
    It is recorded `not run` with its missing paths named, never manufactured
    into a pass. Asserted only where that is the box's actual state, so a box
    with the complete checkout is not told its clean run is wrong."""
    record = json.loads((REPORT_DIR / "immutable-live-checks.json").read_text())
    not_run = [c for c in record["cases"] if c["result"] != "pass"]
    if not not_run:
        pytest.skip("this box reproduces the generation evidence; nothing is not-run")
    assert record["generator_hashes_4_2048"] is None
    assert record["generator_hashes_8_8192"] is None
    assert "NOT RUN on this box" in record["generator_evidence_not_run"]
    for case in not_run:
        assert case["result"] == "not run"
        assert "generator inputs absent" in case["reason"]
    verdict = at_this_harness_revision.verdict
    assert verdict.startswith(f"PASS-WITH-{len(not_run)}-NOT-RUN ")
    assert f"{len(not_run)} NOT RUN (see report)" in verdict


# ------------------------- 421: the plan record is the plan's text, on EVERY box
#
# WHY THIS SECTION EXISTS. 371 (159ed6e6) made `live_plan.py` write the
# engine's LogConfig (`LOG_CONFIG`, line 137; `payload['HostConfig']['LogConfig']
# = copy.deepcopy(LOG_CONFIG)`, line 429) and regenerated gx10-2's plan record in
# the same commit. gx10-1's was never regenerated, because the tests above read
# only `bench/.../<hostname>/` and gx10-2 cannot see gx10-1's. So every FULL
# receipt on gx10-1 went red on two tests above --
# `test_the_default_runs_verdict_line_keeps_its_counts_and_adds_the_records`
# and `test_the_not_run_case_stays_recorded_as_not_run`, both downstream of a
# RECORD-MISMATCH on `/payload/HostConfig/LogConfig/Config/max-size` and
# `max-file` -- and every one on gx10-2 was green (414's receipt, 2026-11-09).
#
# THE PLAN RECORD READS NOTHING OF THE BOX (the two committed records differed in
# those two keys and the provenance stamp and nothing else), so EVERY box's plan
# record is held here against the plan the harness builds, on WHICHEVER box runs
# the suite: a plan change without a record change is red on gx10-2 before any
# window opens on gx10-1.

PLAN_RECORD = "immutable-live-fixture-plan.json"
ALL_BOXES = REPO / "bench" / "model-performance-d9d10"
LIVE_LOGCONFIG = Path(__file__).resolve().parent / "fixtures" / \
    "gx10-1_qwen38-flash_logconfig_20261110.json"


def _plan_records() -> list[Path]:
    return sorted(ALL_BOXES.glob(f"*/{PLAN_RECORD}"))


def test_421_there_is_a_plan_record_for_each_box_this_reads():
    """The denominator, so a glob that stopped matching cannot pass the
    per-box arms below by giving them nothing to check."""
    boxes = [p.parent.name for p in _plan_records()]
    assert {"gx10-1", "gx10-2"} <= set(boxes), boxes


@pytest.fixture(scope="module")
def plan_from_the_plan_text() -> dict:
    """The fixture plan as `check_live.py` builds it from `live_plan.py`,
    printed by `--print-fixture-plan` (which writes nothing). The plan needs no
    generator input and no recipe checkout, so there is nothing to skip on."""
    done = _run_harness("--print-fixture-plan")
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads(done.stdout)


def test_421_print_fixture_plan_writes_nothing(tmp_path):
    before = {p: sha256_of(p) for p in ALL_BOXES.glob("*/immutable-live-*.json")}
    done = _run_harness("--print-fixture-plan")
    assert done.returncode == 0, done.stderr
    assert done.stdout.endswith("\n") and json.loads(done.stdout)["fixture_only"] is True
    assert {p: sha256_of(p) for p in before} == before


@pytest.mark.parametrize("recipe", ["empty", "absent"])
def test_421_print_fixture_plan_is_only_json_when_generator_inputs_are_absent(
    tmp_path: Path, recipe: str, plan_from_the_plan_text: dict,
):
    """SEEN TO FAIL on 8160423d: gx10-1's precheck (2026-11-10) found
    `SKIPPED, not passed -- NOT RUN on this box: 9 of 14 generator inputs
    absent ...` at the head of this mode's stdout, so `json.loads` failed there
    and passed on gx10-2, whose checkout holds every input. D9D10_RECIPE plants
    gx10-1's case on any box: a checkout whose `files/` is EMPTY (all 14 inputs
    absent), and no checkout at all. stdout is the JSON alone, the notice is on
    stderr, and the plan is the one the box's own inputs give -- the generator
    evidence never reaches it."""
    root = tmp_path / "recipe"
    if recipe == "empty":
        (root / "files").mkdir(parents=True)
    done = _run_harness("--print-fixture-plan", env_extra={"D9D10_RECIPE": str(root)})
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout) == plan_from_the_plan_text
    assert "SKIPPED, not passed" not in done.stdout
    assert "SKIPPED, not passed -- NOT RUN on this box: 14 of 14" in done.stderr, done.stderr


@pytest.mark.parametrize("record", _plan_records(), ids=lambda p: p.parent.name)
def test_421_every_boxs_plan_record_is_derivable_from_the_plan(
    record: Path, plan_from_the_plan_text: dict,
):
    """SEEN TO FAIL on origin/main 9f78818b for `gx10-1`: the two LogConfig keys
    ABSENT FROM RECORD, the same two the box's own receipt named."""
    outcome = rg.compare(record, plan_from_the_plan_text)
    assert outcome.ok, "\n".join(outcome.lines())


def _live_logconfig() -> dict:
    return json.loads(LIVE_LOGCONFIG.read_text())["LogConfig"]


def test_421_the_live_containers_log_options_are_the_plans():
    """gx10-1's live `docker inspect` (read once, read-only, 2026-11-10T00:04:50Z)
    against `live_plan.LOG_CONFIG`: the options came from the plan (371), not
    from a hand recreate, so the plan is the right source to regenerate from."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("live_plan_421", PKG / "live_plan.py")
    lp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lp)
    assert lp.LOG_CONFIG == _live_logconfig()


@pytest.mark.parametrize("record", _plan_records(), ids=lambda p: p.parent.name)
def test_421_every_plan_record_carries_the_live_containers_log_options(record: Path):
    """The record against the CONTAINER, not only against the plan: if the plan
    and every record moved together away from what is live, the arm above would
    stay green and this one would not. SEEN TO FAIL on 9f78818b for `gx10-1`
    (`Config: {}`)."""
    substance, _ = rg.strip_provenance(json.loads(record.read_text()))
    assert substance["payload"]["HostConfig"]["LogConfig"] == _live_logconfig()


# ------------------------------------- 844: each run owns its own work directory
#
# THE GATE THAT FOUND IT. 844's land put this file in the span, so its tests ran
# in the five clock arms AT ONCE (`tools/clock_arms.py`), and each arm's
# `default_run` started `check_live.py`. Every run copied the generator inputs
# into, and ran the five generators inside, ONE fixed directory,
# `/dev/shm/model-performance-d9d10/generator-{4,8}/files`. Two runs at once edit
# each other's files, and +30 went red on
# `test_the_not_run_case_stays_recorded_as_not_run` while the same file was green
# alone at +30 three times out of three. It was a race, not a date. Each run now
# makes its own directory under /dev/shm, names it on stderr, and removes it
# when it ends.

WORK_RE = re.compile(r"^check_live: work dir (\S+)$", re.MULTILINE)


def test_844_each_harness_run_owns_its_work_dir_and_removes_it(harness_runnable):
    first, second = _run_harness(), _run_harness()
    dirs = []
    for done in (first, second):
        assert done.returncode == 0, done.stdout + done.stderr
        found = WORK_RE.search(done.stderr)
        assert found, "the run does not name its work dir:\n" + done.stderr[-2000:]
        dirs.append(Path(found.group(1)))
    assert dirs[0] != dirs[1], dirs
    for d in dirs:
        assert d != Path("/dev/shm/model-performance-d9d10"), d
        assert d.parent == Path("/dev/shm"), d
        assert not d.exists(), f"{d} outlived its run"
