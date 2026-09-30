"""Task 116: each new test is seen to fail on a mutant built to break it.

    uv run --no-sync python bench/116/cloud/mutate.py

Task 114's harness (bench/114/cloud/mutate.py) with this task's mutants. The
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
    # People
    (API, PEOPLE_T, "test_the_gallery_keeps_pictures_only_of_people_it_cannot_name",
     "            if row.get(\"name\"):\n                named.append(row)",
     "            if row.get(\"name\"):\n                row[\"crop\"] = True\n                named.append(row)"),
    (API, PEOPLE_T, "test_the_gallery_keeps_pictures_only_of_people_it_cannot_name",
     "            elif row.get(\"pid\") and not row.get(\"retired_reason\"):",
     "            elif row.get(\"pid\"):"),
    (API, PEOPLE_T, "test_a_robot_name_is_taken_only_when_insisted_on",
     "        if refusal is not None and not insist:", "        if False:"),
    (API, PEOPLE_T, "test_a_named_person_cannot_be_named_again_and_the_token_is_required",
     "        if str(row.get(\"label\") or \"\").strip() or str(row.get(\"merged_into\") or \"\").strip():",
     "        if False:"),
    (API, PEOPLE_T, "test_the_console_names_a_stranger_through_the_tools_own_writer",
     "enrolled_by=\"console\", writer=WRITER)", "writer=WRITER)"),
    (ENROL, PEOPLE_T, "test_the_console_names_a_stranger_through_the_tools_own_writer",
     "    tomb = {\"kind\": \"person\", \"label\": None, \"merged_into\": key}",
     "    return key\n    tomb = {\"kind\": \"person\", \"label\": None, \"merged_into\": key}"),
    # Hearing
    (FIXUPS, API_T, "test_a_refused_stt_table_stores_and_installs_nothing",
     "        if key in builtin:", "        if False:"),
    (FIXUPS, API_T, "test_a_refused_stt_table_stores_and_installs_nothing",
     "            if probe.search(written):", "            if False:"),
    (FIXUPS, API_T, "test_stt_substitutions_replace_the_table_and_go_live",
     "    if extra.pattern is not None:", "    if False:"),
    (API, API_T, "test_a_refused_stt_table_stores_and_installs_nothing",
     "            fixups.compile_console_rules(rules)\n", "            pass\n"),
    (SRC / "console" / "__init__.py", API_T, "test_a_stored_stt_table_is_live_from_the_next_boot",
     "                live = fixups.set_console_rules(stored)",
     "                live = ()"),
    # Danger
    (DANGER, DANGER_T, "test_a_wipe_whose_count_moved_erases_nothing_and_writes_no_backup",
     "    if live[\"total\"] != int(expected_total):", "    if False:"),
    (DANGER, DANGER_T, "test_the_wipe_erases_the_scope_and_keeps_every_setting",
     "    \"perception.persons\", \"room_now\",", "    \"perception.persons\", \"room_now\", \"mute\","),
    (DANGER, DANGER_T, "test_the_wipe_erases_the_scope_and_keeps_every_setting",
     "        conn.execute(\"DELETE FROM entities WHERE kind = ?\", (WIPE_ENTITY_KIND,))",
     "        conn.execute(\"DELETE FROM entities\")"),
    (DANGER, DANGER_T, "test_the_detached_body_stops_both_and_always_starts_both",
     "    finally:\n        for unit in (PERCEPTION_UNIT, BRAIN_UNIT):",
     "    if ok:\n        for unit in (PERCEPTION_UNIT, BRAIN_UNIT):"),
    (DANGER, DANGER_T, "test_the_verdict_is_read_from_the_last_runs_anchored_lines",
     "        lines = lines[starts[-1]:]", "        pass"),
    (DANGER, DANGER_T, "test_an_app_held_in_error_is_stopped_a_second_time",
     "        if state == \"error\" and not stopped_twice:", "        if False:"),
    (DANGER, DANGER_T, "test_a_wedged_stop_names_the_sudo_repair_and_never_starts",
     "        elif waited >= stop_budget_s:\n            return {",
     "        elif waited >= stop_budget_s:\n            break\n            return {"),
    (API, DANGER_T, "test_the_app_restart_waits_for_a_run_in_flight_unless_forced",
     "\"(SELECT MAX(id) FROM runs WHERE run_id = r.run_id)\"", "\"id\""),
    (API, DANGER_T, "test_the_route_launches_only_on_the_plans_own_phrase",
     "        if phrase.strip() != current[\"confirm_phrase\"]:", "        if False:"),
    # SPA
    (BUNDLE, SPA_T, "test_the_people_page_asks_for_a_picture_only_of_someone_unnamed",
     "  if (p.crop) {\n    apiBlob(", "  if (true) {\n    apiBlob("),
    (BUNDLE, SPA_T, "test_the_danger_page_confirms_every_op_and_types_the_wipe",
     "{ confirm: phrase.value.trim() }", "{ confirm: plan.textContent }"),
    (BUNDLE, SPA_T, "test_the_voice_page_sends_only_what_changed_and_names_the_clone_gap",
     "        if (String(v) !== String(k.value)) body[FIELD[k.key]] = v;",
     "        body[FIELD[k.key]] = v;"),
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
