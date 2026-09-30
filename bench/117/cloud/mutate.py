"""Task 117: each new or changed console test is seen to fail on a mutant.

    uv run --no-sync python bench/117/cloud/mutate.py

Task 116's harness (bench/116/cloud/mutate.py) with this task's mutants. The
test files are run unmutated first and the audit stops if any is red; every
write drops the module's `.pyc`, pushes its mtime forward, and the child runs
with PYTHONDONTWRITEBYTECODE=1 (the same-second `.pyc` rule); every restore is
checked by sha256 before the next mutant.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
SRC = REPO / "brain" / "src" / "brain"
API = SRC / "console" / "api.py"
DANGER = SRC / "console" / "danger.py"
FIXUPS = SRC / "turn" / "fixups.py"
ENROL = SRC / "tools" / "enrolment.py"
BUNDLE = REPO / "console" / "index.html"
PEOPLE_T = "tests/contract/test_console_people.py"
DANGER_T = "tests/contract/test_console_danger.py"
API_T = "tests/contract/test_console_api.py"
SPA_T = "tests/contract/test_console_spa.py"

MUTANTS = [
    (BUNDLE, SPA_T, "test_every_poll_honours_pause_and_a_hidden_tab",
     "if (!hub.paused && !document.hidden) fn();", "if (!hub.paused) fn();"),
    (BUNDLE, SPA_T, "test_every_poll_honours_pause_and_a_hidden_tab",
     "  const stopLoad = every(10000, load);", "  const stopLoad = (t => () => clearInterval(t))(setInterval(load, 10000));"),
    (BUNDLE, SPA_T, "test_the_chat_panel_sends_web_turns_and_draws_from_rows",
     "        if (rows.has(row.id)) return;\n", ""),
    (BUNDLE, SPA_T, "test_one_transcript_draws_both_the_panel_and_live",
     '      if (opts.chips) offs.push(stream.on("frame"', '      offs.push(stream.on("frame"'),
    (BUNDLE, SPA_T, "test_one_transcript_draws_both_the_panel_and_live",
     "  const tx = transcript(turnsBox, { detail: true }).attach();",
     "  const tx = transcript(turnsBox, { detail: true });"),
    (BUNDLE, SPA_T, "test_a_person_has_one_page_and_it_is_the_organisms",
     '          el("a", { href: "#/world/person/" + encodeURIComponent(x.key) }, x.display));',
     '          el("a", { href: "#" }, x.display));'),
    (BUNDLE, SPA_T, "test_a_person_has_one_page_and_it_is_the_organisms",
     "    if (p.pid && !p.name) {\n      mint.appendChild(",
     "    if (p.pid) {\n      mint.appendChild("),
    (BUNDLE, SPA_T, "test_the_people_page_asks_for_a_picture_only_of_someone_unnamed",
     '    img.addEventListener("load", () => URL.revokeObjectURL(url));\n    img.addEventListener("error", () => URL.revokeObjectURL(url));',
     "    void 0;"),
    (BUNDLE, SPA_T, "test_the_controls_and_the_schedules_live_in_settings_and_nowhere_else",
     "    fill(units, unitsTable(h.units));", "    fill(units, unitsTable(h.units, { actions: true }));"),
    (BUNDLE, SPA_T, "test_the_controls_and_the_schedules_live_in_settings_and_nowhere_else",
     '    el("p", { class: "note" }, "The mic switch and the volume are in the top bar, on every page. ",',
     '    el("button", { onclick: () => api("/api/robot/mute", { method: "POST" }) }, "mute"),\n    el("p", { class: "note" }, "The mic switch and the volume are in the top bar, on every page. ",'),
    (BUNDLE, SPA_T, "test_a_domains_page_is_reached_from_the_organism_and_old_links_still_land",
     "  const mine = VIEWS.filter(v => v.mode === mode && v.nav !== false);",
     "  const mine = VIEWS.filter(v => v.mode === mode);"),
    (BUNDLE, SPA_T, "test_a_domains_page_is_reached_from_the_organism_and_old_links_still_land",
     "  if (home && home.view) { v = home.view; path = home.path.concat(path); }",
     "  if (false) { v = home.view; path = home.path.concat(path); }"),
    (BUNDLE, SPA_T, "test_a_domains_page_is_reached_from_the_organism_and_old_links_still_land",
     'VIEWS.push({ id: "faults", mode: "home", nav: false, label: "Faults"',
     'VIEWS.push({ id: "faults", mode: "live", label: "Faults"'),
    (BUNDLE, SPA_T, "test_the_not_yet_view_is_retired_and_its_items_are_named_in_settings",
     '      dt("speaker relabel"),', '      dt("speaker"),'),
    (BUNDLE, SPA_T, "test_the_volume_box_shows_the_knobs_own_default_before_it_reads_one",
     "    const r = await api(\"/api/robot/volume\", { method: \"POST\",",
     "    const r = await api(\"/api/robot/volume\" + \"\", { method: \"POST\",\n    void \"/api/robot/volume\";"),
]


def write(path: pathlib.Path, data: bytes) -> None:
    path.write_bytes(data)
    for pyc in (path.parent / "__pycache__").glob(path.stem + ".*.pyc"):
        pyc.unlink()
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + 2))


def run(tests: str, test: str | None) -> dict[str, str]:
    target = tests if test is None else f"{tests}::{test}"
    out = subprocess.run(
        ["uv", "run", "--no-sync", "pytest", "-p", "no:warnings", "-rA", target],
        cwd=REPO, capture_output=True, text=True, timeout=600,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).stdout
    verdicts: dict[str, str] = {}
    for line in out.splitlines():
        m = re.match(r"^(PASSED|FAILED|ERROR) \S+::([^\s\[]+)", line)
        if m and verdicts.get(m.group(2)) not in ("FAILED", "ERROR"):
            verdicts[m.group(2)] = m.group(1)
    return verdicts


def main() -> int:
    files = {m[0] for m in MUTANTS}
    originals = {f: f.read_bytes() for f in files}
    shas = {f: hashlib.sha256(b).hexdigest() for f, b in originals.items()}
    for tests in sorted({m[1] for m in MUTANTS}):
        base = run(tests, None)
        red = {t: v for t, v in base.items() if v != "PASSED"}
        print(f"baseline {tests}: {len(base)} tests, {len(red)} not passing")
        if not base or red:
            print("STOP: the baseline is not green", red)
            return 2
    rows = []
    try:
        for path, tests, test, old, new in MUTANTS:
            text = originals[path].decode("utf-8")
            if text.count(old) != 1:
                rows.append((test, path.name + ": " + old[:50], f"BROKEN ({text.count(old)} anchors)"))
                continue
            write(path, text.replace(old, new).encode("utf-8"))
            verdict = run(tests, test).get(test, "NOT RUN")
            write(path, originals[path])
            if hashlib.sha256(path.read_bytes()).hexdigest() != shas[path]:
                print("STOP: the restore did not give back the original bytes", path)
                return 3
            rows.append((test, path.name + ": " + old[:50].replace("\n", "\\n"),
                         "caught" if verdict == "FAILED" else f"HOLE ({verdict})"))
    finally:
        for f, b in originals.items():
            if f.read_bytes() != b:
                write(f, b)
    for test, old, verdict in rows:
        print(f"{verdict:10}  {test}  <- {old!r}")
    holes = [r for r in rows if r[2] != "caught"]
    print(f"{len(rows)} mutants, {len(rows) - len(holes)} caught, {len(holes)} not")
    return 1 if holes else 0


if __name__ == "__main__":
    sys.exit(main())
