"""Task 114: each new SPA test is seen to fail on a mutant built to break it.

    uv run --no-sync python bench/114/cloud/mutate.py

The unmutated bundle is run first and the audit stops if it is red (a red
baseline scores every mutant as caught with nothing tested, CLAUDE.md). Every
mutant is applied to console/index.html, the one named test is run, and the
file is restored and its sha256 compared with the original before the next
mutant, so a restore that un-writes anything stops the audit. pytest verdicts
are read from the anchored `^FAILED ` / `^PASSED ` lines of `-rA`.
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
BUNDLE = REPO / "console" / "index.html"
TESTS = "tests/contract/test_console_spa.py"

MUTANTS = [
    ("test_the_section_table_is_read_the_way_the_bundle_reads_it",
     '      ["Runs", Object.assign(listRows(', '      ["Run list", Object.assign(listRows('),
    ("test_every_section_has_a_summary_and_its_own_address",
     "        glance: r => {\n          const ds = (r && r.decisions) || [];",
     "        glancx: r => {\n          const ds = (r && r.decisions) || [];"),
    ("test_every_section_has_a_summary_and_its_own_address",
     '        slug: "reverie-arms",\n', ""),
    ("test_a_summary_never_prints_his_words",
     '["newest", ds.length ? agoOf(ds[0].at) : null',
     '["newest", ds.length ? ds[0].why : null'),
    ("test_the_map_is_on_every_page_of_the_organism",
     'if (path[0] === "obj") return underMap("world", root, r => objectPage(path.slice(1).join("/"), r));',
     'if (path[0] === "obj") return objectPage(path.slice(1).join("/"), root);'),
    ("test_pulses_travel_only_on_messages_the_stream_carries",
     'if (d.type === "wake") return "~think";', 'if (d.type === "wakes") return "~think";'),
    ("test_pulses_travel_only_on_messages_the_stream_carries",
     'says:    { hops: ["act", "world"]', 'says:    { hops: ["act", "feel"]'),
    ("test_the_cascade_climbs_and_descends",
     "const climb = (domain, wire) => wires.travel(wire, true,",
     "const climb = (domain, wire) => wires.travel(wire, false,"),
    ("test_the_cascade_climbs_and_descends",
     "const changed = b.sig !== undefined && b.sig !== sig;",
     "const changed = b.sig !== sig;"),
    ("test_the_stranded_views_are_child_pages_of_their_domains",
     'withOver(Object.assign(stateRow("mind.becoming"), { view: "nights" })',
     'withOver(Object.assign(stateRow("mind.becoming"), {})'),
    ("test_the_domain_pages_load_their_sections_one_at_a_time",
     "      try { data = await sec.load(); err = null; break; }",
     "      try { data = sec.load(); err = null; break; }"),
]


def run(test: str | None) -> dict[str, str]:
    target = TESTS if test is None else f"{TESTS}::{test}"
    out = subprocess.run(
        ["uv", "run", "--no-sync", "pytest", "-p", "no:warnings", "-rA", target],
        cwd=REPO, capture_output=True, text=True, timeout=600).stdout
    verdicts = {}
    for line in out.splitlines():
        m = re.match(r"^(PASSED|FAILED|ERROR) \S+::(\S+)", line)
        if m:
            verdicts[m.group(2)] = m.group(1)
    return verdicts


def main() -> int:
    original = BUNDLE.read_bytes()
    sha = hashlib.sha256(original).hexdigest()
    base = run(None)
    red = {t: v for t, v in base.items() if v != "PASSED"}
    print(f"baseline: {len(base)} tests, {len(red)} not passing")
    if not base or red:
        print("STOP: the baseline is not green", red)
        return 2
    rows = []
    try:
        for test, old, new in MUTANTS:
            text = original.decode("utf-8")
            if text.count(old) != 1:
                rows.append((test, old[:60], "BROKEN: the mutant's anchor is not unique"))
                continue
            BUNDLE.write_bytes(text.replace(old, new).encode("utf-8"))
            verdict = run(test).get(test, "NOT RUN")
            BUNDLE.write_bytes(original)
            if hashlib.sha256(BUNDLE.read_bytes()).hexdigest() != sha:
                print("STOP: the restore did not give back the original bytes")
                return 3
            rows.append((test, old[:60].replace("\n", "\\n"),
                         "caught" if verdict == "FAILED" else f"HOLE ({verdict})"))
    finally:
        BUNDLE.write_bytes(original)
    for test, old, verdict in rows:
        print(f"{verdict:10}  {test}  <- {old!r}")
    holes = [r for r in rows if r[2] != "caught"]
    print(f"{len(rows)} mutants, {len(rows) - len(holes)} caught, {len(holes)} not")
    return 1 if holes else 0


if __name__ == "__main__":
    sys.exit(main())
