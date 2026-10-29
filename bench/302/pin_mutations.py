#!/usr/bin/env python3
"""302: each source pin is seen to MOVE before it is trusted.

CLAUDE.md: "a check is seen to fail before it is trusted"; "a pin with no
verifier pins nothing". Three assertions in
`tests/rules/test_302_phantom_turn_and_stolen_label.py` are taken from source
rather than from behaviour, so each is applied here to a MUTATED COPY OF THE
TEXT -- nothing is written to the tree -- and the answer is printed beside the
unmutated one. A pin whose two answers match is dead and says so.

Run: python bench/302/pin_mutations.py [repo_root]
"""
from __future__ import annotations

import ast
import pathlib
import re
import sys

R = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                 pathlib.Path(__file__).resolve().parents[2]).resolve()


def guard_terms(src: str) -> set[str] | None:
    tree = ast.parse(src)
    cls = next(n for n in ast.walk(tree)
               if isinstance(n, ast.ClassDef) and n.name == "VoiceSession")
    fn = next(n for n in ast.walk(cls)
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
              and n.name == "_emit_final")
    guards = [n for n in ast.walk(fn)
              if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp)
              and isinstance(n.test.op, ast.Or)]
    return {ast.unparse(v) for v in guards[0].test.values} if guards else None


def chooser_reads_label(html: str) -> bool:
    code = "\n".join(re.sub(r"//.*$", "", line) for line in html.splitlines())
    chooser = code[code.index("ROBOT_SOURCES.includes"):][:400]
    return "label" in chooser


def bind_speaker_writes(src: str) -> set[str]:
    tree = ast.parse(src)
    cls = next(n for n in ast.walk(tree)
               if isinstance(n, ast.ClassDef) and n.name == "RunEngine")
    fn = next(n for n in ast.walk(cls)
              if isinstance(n, ast.FunctionDef) and n.name == "bind_speaker")
    return {ast.literal_eval(c.args[0]) for c in ast.walk(fn)
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
            and c.func.attr in ("set", "append") and c.args
            and isinstance(c.args[0], ast.Constant)
            and isinstance(c.args[0].value, str)}


def report(name: str, before, after) -> bool:
    moved = before != after
    print(f"{'MOVES ' if moved else 'DEAD  '} {name}")
    print(f"        now = {before}")
    print(f"        mut = {after}")
    return moved


def main() -> None:
    ok = True

    #: PIN 1: the admission clause is exactly three predicates. Mutation: the
    #: natural shape of the fix -- a word-count term.
    p = R / "brain/src/brain/gateway_voice/session.py"
    src = p.read_text()
    anchor = "if not self.drive or rejected or not has_speech(text):"
    assert src.count(anchor) == 1, "anchor count is not 1; the clause moved"
    ok &= report(
        "admission clause (session.VoiceSession._emit_final)",
        guard_terms(src),
        guard_terms(src.replace(
            anchor, anchor[:-1] + " or len(text.split()) < 3:")),
    )

    #: PIN 2: the console's chooser does not read a resolved label. Mutation:
    #: wire one in.
    p = R / "console/index.html"
    html = p.read_text()
    anchor = '(row.speaker || "you")'
    assert html.count(anchor) == 1, "anchor count is not 1; the chooser moved"
    ok &= report(
        "console chat label chooser reads `label`",
        chooser_reads_label(html),
        chooser_reads_label(html.replace(anchor, '(row.label || row.speaker || "you")')),
    )

    #: PIN 3: `bind_speaker` writes one collection and it is not `turns`.
    #: Mutation: inject a `turns` write as its first statement.
    p = R / "brain/src/brain/turn/engine.py"
    eng = p.read_text()
    tree = ast.parse(eng)
    cls = next(n for n in ast.walk(tree)
               if isinstance(n, ast.ClassDef) and n.name == "RunEngine")
    fn = next(n for n in ast.walk(cls)
              if isinstance(n, ast.FunctionDef) and n.name == "bind_speaker")
    lines = eng.splitlines(keepends=True)
    lines.insert(fn.body[1].lineno - 1, '        self.store.set("turns", "x", {})\n')
    ok &= report(
        "bind_speaker's written collections",
        bind_speaker_writes(eng),
        bind_speaker_writes("".join(lines)),
    )

    print("VERDICT:", "every pin moves" if ok else "A PIN IS DEAD")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
