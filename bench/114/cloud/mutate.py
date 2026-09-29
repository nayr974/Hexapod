"""Task 114: each new test is seen to fail on a mutant built to break it.

    uv run --no-sync python bench/114/cloud/mutate.py

The unmutated bundle is run first and the audit stops if it is red (a red
baseline scores every mutant as caught with nothing tested, CLAUDE.md). Every
mutant is applied to console/index.html, the one named test is run, and the
file is restored and its sha256 compared with the original before the next
mutant, so a restore that un-writes anything stops the audit. pytest verdicts
are read from the anchored `^FAILED ` / `^PASSED ` lines of `-rA`.

Part D adds mutants of the two server files. A Python mutant of the same
length written in the same second as the last restore would run the PREVIOUS
compile (CPython checks a `.pyc` on whole-second mtime and size; CLAUDE.md,
task 112 C.6), so every write drops the module's cached bytecode, pushes the
source mtime forward, and the child runs with PYTHONDONTWRITEBYTECODE=1.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
BUNDLE = REPO / "console" / "index.html"
TESTS = "tests/contract/test_console_spa.py"
API = REPO / "brain" / "src" / "brain" / "console" / "api.py"
VIEWS = REPO / "brain" / "src" / "brain" / "console" / "perception_views.py"
API_TESTS = "tests/contract/test_console_api.py"
VIEW_TESTS = "tests/contract/test_console_perception_views.py"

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

#: Part D: (file, test file, test, old, new).
PART_D = [
    (BUNDLE, TESTS, "test_the_top_bar_mute_and_volume_use_the_robot_pages_routes",
     'volIn.addEventListener("input", () => { volOut.textContent = volIn.value; });',
     'volIn.addEventListener("input", () => { volOut.textContent = volIn.value; '
     'api("/api/robot/volume", { method: "POST" }); });'),
    (BUNDLE, TESTS, "test_the_top_bar_mute_and_volume_use_the_robot_pages_routes",
     'if (mutedNow !== null) setMute(!mutedNow)', "setMute(!mutedNow)"),
    (BUNDLE, TESTS, "test_the_chat_panel_sends_web_turns_and_draws_from_rows",
     "      if (this.rows.has(row.id)) return;\n", ""),
    (BUNDLE, TESTS, "test_the_chat_panel_sends_web_turns_and_draws_from_rows",
     "if (row.role === \"assistant\" && row.run_id && this.live.has(row.run_id)) {",
     "if (row.role === \"assistant\" && row.run_id && false) {"),
    (BUNDLE, TESTS, "test_the_chat_panel_opens_folded_and_the_gate_hides_it",
     'el("aside", { id: "chatdock" }', 'el("aside", { id: "chatdock", class: "open" }'),
    (BUNDLE, TESTS, "test_the_camera_reads_are_never_counted_as_the_robots_pulls",
     '"/api/perception/faces.json?from=console"', '"/api/perception/faces.json"'),
    (BUNDLE, TESTS, "test_the_radar_places_only_body_frame_bearings",
     'if (item.yaw_frame !== "body" || typeof item.body_yaw_deg !== "number")',
     'if (typeof item.body_yaw_deg !== "number")'),
    (BUNDLE, TESTS, "test_the_frame_blob_is_allowed_and_nothing_wider",
     "connect-src 'self';", "connect-src 'self' blob:;"),
    (API, API_TESTS, "test_rule_1_no_handler_touches_the_turn_engine",
     'trigger="web", via="web")', 'trigger="web", via="voice")'),
    (API, API_TESTS, "test_a_message_is_a_web_turn_submitted_like_the_robots_own",
     '{"chars": len(text), "run_id": run_id,', '{"chars": len(text), "text": text, "run_id": run_id,'),
    (API, API_TESTS, "test_a_malformed_message_is_refused_before_the_engine_sees_it",
     "if len(text) > MESSAGE_MAX_CHARS:", "if len(text) > MESSAGE_MAX_CHARS * 10:"),
    (API, API_TESTS, "test_the_longest_message_allowed_is_accepted",
     "if len(text) > MESSAGE_MAX_CHARS:", "if len(text) >= MESSAGE_MAX_CHARS:"),
    (API, API_TESTS, "test_a_message_to_a_brain_with_no_engine_is_503_and_needs_the_token",
     "        api.authorize(request)\n        body = await _json_body(request)\n        text = body.get(\"text\")",
     "        body = await _json_body(request)\n        text = body.get(\"text\")"),
    (API, API_TESTS, "test_the_consoles_own_faces_reads_are_not_counted_as_the_robots",
     'robot = request.query_params.get("from") != "console"', "robot = True"),
    (VIEWS, VIEW_TESTS, "test_the_radar_reads_each_bearing_whole_from_one_source",
     "        ROSTER_YAW_FRAME: src.get(ROSTER_YAW_FRAME) or IDENTITY_TF,",
     "        ROSTER_YAW_FRAME: (row or src).get(ROSTER_YAW_FRAME) or IDENTITY_TF,"),
    (VIEWS, VIEW_TESTS, "test_the_radar_reads_each_bearing_whole_from_one_source",
     "        return {\"body_yaw_deg\": None, ROSTER_YAW_FRAME: IDENTITY_TF,",
     "        return {\"body_yaw_deg\": None, ROSTER_YAW_FRAME: \"body\","),
    (VIEWS, VIEW_TESTS, "test_the_radar_cone_comes_from_a_fresh_pose_by_the_brains_clock",
     "received = _num_or_none(pose.get(POSE_RECEIVED_AT))",
     "received = _num_or_none(pose.get(POSE_RECEIVED_AT)) and at"),
    (VIEWS, VIEW_TESTS, "test_a_stale_or_missing_pose_draws_no_cone_and_says_why",
     "    elif out[\"age_s\"] > HEAD_POSE_FRESH_S:", "    elif out[\"age_s\"] > HEAD_POSE_FRESH_S * 100:"),
    (VIEWS, VIEW_TESTS, "test_a_stale_or_missing_pose_draws_no_cone_and_says_why",
     "pose = _state(store, BODY_POSE_STATE_KEY, [])", "pose = _state(store, BODY_POSE_STATE_KEY, missing)"),
]


def write(path: pathlib.Path, data: bytes) -> None:
    """Write, drop the module's cached bytecode, push the mtime forward."""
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
    verdicts = {}
    for line in out.splitlines():
        m = re.match(r"^(PASSED|FAILED|ERROR) \S+::([^\s\[]+)", line)
        if m:
            # A parametrised test is caught when ANY of its cases fails.
            if verdicts.get(m.group(2)) not in ("FAILED", "ERROR"):
                verdicts[m.group(2)] = m.group(1)
    return verdicts


def main() -> int:
    mutants = [(BUNDLE, TESTS, t, o, n) for t, o, n in MUTANTS] + PART_D
    files = {m[0] for m in mutants}
    originals = {f: f.read_bytes() for f in files}
    shas = {f: hashlib.sha256(b).hexdigest() for f, b in originals.items()}
    for tests in sorted({m[1] for m in mutants}):
        base = run(tests, None)
        red = {t: v for t, v in base.items() if v != "PASSED"}
        print(f"baseline {tests}: {len(base)} tests, {len(red)} not passing")
        if not base or red:
            print("STOP: the baseline is not green", red)
            return 2
    rows = []
    try:
        for path, tests, test, old, new in mutants:
            text = originals[path].decode("utf-8")
            if text.count(old) != 1:
                rows.append((test, old[:60], "BROKEN: the mutant's anchor is not unique"))
                continue
            write(path, text.replace(old, new).encode("utf-8"))
            verdict = run(tests, test).get(test, "NOT RUN")
            write(path, originals[path])
            if hashlib.sha256(path.read_bytes()).hexdigest() != shas[path]:
                print("STOP: the restore did not give back the original bytes", path)
                return 3
            rows.append((test, path.name + ": " + old[:60].replace("\n", "\\n"),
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
