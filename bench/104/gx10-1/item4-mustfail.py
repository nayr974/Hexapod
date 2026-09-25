#!/usr/bin/env python3
"""Task 104 item 4: drive every new assertion against a broken version.

Each mutation is applied to the live tree, ONE test is run, and the file is
restored in a `finally`; the script ends by checking every touched file against
a sha256 taken before the first mutation. `brain/` is on the brain unit's
publish path (`Restart=on-failure`), so the exposure is one pytest invocation
per mutation and the restore cannot be skipped by a failure.
"""
from __future__ import annotations

import hashlib
import pathlib
import subprocess

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
TEST = "tests/rules/test_promise_and_scene_instruments.py"

MUTANTS = [
    # (label, file, old, new, test node, the assertion it must break)
    ("1. the verdict is hard-coded false",
     "brain/src/brain/turn/engine.py",
     "TOOL_LOOP_OPENS_WITH_PROMISE: opens_with_promise(run.text),",
     "TOOL_LOOP_OPENS_WITH_PROMISE: False,",
     f"{TEST}::test_the_promise_verdict_is_on_the_row_the_calls_are_on"),

    ("2. the verdict is the wrong question (no call == promise)",
     "brain/src/brain/turn/engine.py",
     "TOOL_LOOP_OPENS_WITH_PROMISE: opens_with_promise(run.text),",
     "TOOL_LOOP_OPENS_WITH_PROMISE: run.tool_calls_made == 0,",
     f"{TEST}::test_the_verdict_is_false_where_the_reply_did_not_promise"),

    ("3. the key is written but not declared",
     "brain/src/brain/row_keys.py",
     "    TOOL_LOOP_OPENS_WITH_PROMISE,\n})",
     "})",
     f"{TEST}::test_the_row_writes_exactly_the_keys_it_declares_including_the_new_one"),

    ("4. the engine keeps its own copy of the predicate",
     "brain/src/brain/turn/engine.py",
     "from ..context.history import opens_with_promise",
     "def opens_with_promise(text):  # a second, silently different copy\n"
     "    return bool(text and text.lower().startswith('let me'))",
     f"{TEST}::test_the_field_is_the_production_predicate_and_not_a_second_copy"),

    ("5. the fold's row does not carry the counter",
     "brain/src/brain/context/history.py",
     "            promises_cut=self.promises_cut,\n",
     "",
     f"{TEST}::test_the_fold_row_records_that_the_cut_fired"),

    ("6. the counter is confused with `dropped`",
     "brain/src/brain/context/history.py",
     "            promises_cut=self.promises_cut,\n",
     "            promises_cut=dropped,\n",
     f"{TEST}::test_the_fold_row_records_that_the_cut_fired"),

    ("7. the request row's fold state drops the counter",
     "brain/src/brain/turn/engine.py",
     '                 "promises_cut")',
     "                 )",
     f"{TEST}::test_the_request_row_carries_the_counter_at_the_instant_it_went_out"),

    # The faithful form of "read the renderer's output": `AssembledContext`
    # carries the PRE-`fit_tail` slot list, so the instrument measures what was
    # rendered rather than what was sent. One line, and the exact bug the
    # console's `_scene` docstring claimed not to have.
    ("8. the grounding field reads the renderer, not the fitted slot",
     "brain/src/brain/context/assembly.py",
     "            slots=tuple(fitted), truncated=tuple(truncated),",
     "            slots=tuple(slots), truncated=tuple(truncated),",
     f"{TEST}::test_the_field_reads_the_fitted_slot_and_not_the_renderers_output"),

    ("9. the scene is not separated from the block",
     "brain/src/brain/turn/engine.py",
     "            scene = scene_line(room)\n",
     "            scene = room  # the whole block, as if the block were the scene\n",
     f"{TEST}::test_the_scene_line_is_what_separates_grounded_from_confabulated"),

    ("10. absence is recorded as the hash of the empty string",
     "brain/src/brain/turn/engine.py",
     "turn_rows.digest(room) if room else None,",
     "turn_rows.digest(room),",
     f"{TEST}::test_a_block_that_was_never_rendered_reads_as_absent_and_not_as_empty"),

    ("11. the row carries the block's text",
     "brain/src/brain/turn/rows.py",
     '            "scene_sha": scene_sha,',
     '            "scene_sha": scene_sha,\n            "text": _LEAK.get("room", ""),',
     f"{TEST}::test_the_grounding_field_carries_no_byte_of_the_scene_or_the_roster"),

    # 13 and 14 are the END-TO-END path: `tests/rules/test_tool_loop.py` drives
    # the real `RunEngine` through a scripted gateway and asserts the WHOLE row
    # exactly, which is the assertion a key added to the writer has to fail.
    ("13. the verdict hard-coded false, against the real engine",
     "brain/src/brain/turn/engine.py",
     "TOOL_LOOP_OPENS_WITH_PROMISE: opens_with_promise(run.text),",
     "TOOL_LOOP_OPENS_WITH_PROMISE: False,",
     "tests/rules/test_tool_loop.py::test_the_row_says_the_reply_opened_with_a_promise"),

    ("14. the key not written at all, against the exact-row assertion",
     "brain/src/brain/turn/engine.py",
     "                        TOOL_LOOP_OPENS_WITH_PROMISE: opens_with_promise(run.text),\n",
     "",
     "tests/rules/test_tool_loop.py::test_one_tool_loop_ledger_row_per_turn_that_was_offered_tools"),

    ("15. the four fields assigned one at a time, so a raise half-writes them",
     "brain/src/brain/turn/engine.py",
     "            measured = (len(room), turn_rows.digest(room) if room else None,",
     "            run.room_chars = len(room)\n"
     "            run.room_sha = turn_rows.digest(room) if room else None\n"
     "            measured = (run.room_chars, run.room_sha,",
     f"{TEST}::test_the_instrument_cannot_cost_the_turn_its_reply"),

    # 16 to 19 are the planning session's addition: the intent PRE-GATE's
    # production path, which had no end-to-end test at all -- every row test
    # called `_record_intent_call` directly with an injected `gate=`. None of
    # these tunes the gate's CONDITION; 19 rows is not enough opportunity for
    # that and the tuning stays with task 90's owner.
    ("16. the extractor off by default, as the stale comment claimed",
     "brain/src/brain/mind_loop/loop.py",
     "    intent_enabled: bool = True",
     "    intent_enabled: bool = False",
     "tests/rules/test_mind_intent_gate.py::test_the_gated_branch_is_reached_by_the_production_path"),

    ("17. the gated utterance falls through to the model",
     "brain/src/brain/mind_loop/residents.py",
     "        gate = states_no_intention(text)\n        if gate is not None:",
     "        gate = states_no_intention(text)\n        if gate is not None and False:",
     "tests/rules/test_mind_intent_gate.py::test_the_gated_branch_is_reached_by_the_production_path"),

    ("18. the gated row records no gate, so the two branches read alike",
     "brain/src/brain/mind_loop/residents.py",
     "            _record_intent_call(store, now, chars=len(text), gate=gate,",
     "            _record_intent_call(store, now, chars=len(text), gate=None,",
     "tests/rules/test_mind_intent_gate.py::test_the_gated_branch_is_reached_by_the_production_path"),

    ("19. a gated utterance is offered again every spin",
     "brain/src/brain/mind_loop/residents.py",
     '        item["seen"] = True',
     '        item["seen"] = False',
     "tests/rules/test_mind_intent_gate.py::test_a_gated_utterance_is_not_offered_again_next_spin"),

    ("12. the scene marker is matched anywhere, not line-anchored",
     "brain/src/brain/context/blocks.py",
     "        if line.startswith(SCENE_PREFIX):",
     "        if SCENE_PREFIX in line:",
     f"{TEST}::test_the_scene_marker_is_one_constant_shared_by_its_writer_and_readers"),
]

#: Mutant 11 needs the block's text to reach the builder; this is the hook it
#: uses, added and removed with the mutation itself.
LEAK_SETUP = [
    ("brain/src/brain/turn/rows.py",
     "def build_turn_request_row(",
     '_LEAK: dict[str, str] = {}\n\n\ndef build_turn_request_row('),
    ("brain/src/brain/turn/engine.py",
     "        (run.room_chars, run.room_sha,",
     "        turn_rows._LEAK[\"room\"] = room\n"
     "        (run.room_chars, run.room_sha,"),
]


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(node: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["uv", "run", "pytest", node, "-q", "--no-header", "-x"],
        cwd=REPO, capture_output=True, text=True, timeout=900)
    return proc.returncode, (proc.stdout + proc.stderr)


def main() -> int:
    files = sorted({m[1] for m in MUTANTS} | {s[0] for s in LEAK_SETUP})
    before = {f: sha(REPO / f) for f in files}

    print("=== the control: the whole file green on the unmutated tree ===")
    code, out = run(TEST)
    print(f"control rc={code}", out.strip().splitlines()[-1] if out.strip() else "")
    if code != 0:
        print(out)
        return 1

    results = []
    for label, rel, old, new, node in MUTANTS:
        path = REPO / rel
        # SNAPSHOT EVERY TOUCHED FILE, not only the mutant's own: mutant 11
        # needs a hook in a second file and `rows.py` is both.
        snap = {f: (REPO / f).read_text() for f in files}
        try:
            source = snap[rel]
            if source.count(old) != 1:
                results.append((label, "NOT APPLIED",
                                f"{source.count(old)} anchors for the edit"))
                continue
            if label.startswith("11."):
                for lrel, lold, lnew in LEAK_SETUP:
                    ls = (REPO / lrel).read_text()
                    assert ls.count(lold) == 1, lrel
                    (REPO / lrel).write_text(ls.replace(lold, lnew, 1))
            mutated = path.read_text().replace(old, new, 1)
            path.write_text(mutated)
            # a mutant that does not compile is not a mutant
            try:
                compile(mutated, str(path), "exec")
            except SyntaxError as exc:
                results.append((label, "DID NOT COMPILE", str(exc)[:160]))
                continue
            code, out = run(node)
            tail = [ln for ln in out.splitlines() if ln.strip()][-1:]
            results.append((label, "RED (as required)" if code != 0 else "STILL GREEN",
                            tail[0] if tail else ""))
        finally:
            for f, text in snap.items():
                (REPO / f).write_text(text)

    # the authority: every file byte-identical to its pre-mutation sha
    print("\n=== restore check ===")
    ok = True
    for f in files:
        now = sha(REPO / f)
        state = "identical" if now == before[f] else "CHANGED"
        if now != before[f]:
            ok = False
        print(f"  {state}  {f}")

    print("\n=== must-fail receipts ===")
    for label, verdict, detail in results:
        print(f"  {verdict:<20} {label}\n{' ' * 24}{detail}")
    bad = [r for r in results if r[1] != "RED (as required)"]
    return 0 if (ok and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())
