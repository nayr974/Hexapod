#!/usr/bin/env python3
"""302: enumerate, by AST, every gate a voice FINAL crosses, and every label site.

A grep is not an enumeration. This walks the source and prints four short
lists, each one the denominator of a claim in
`docs/results/302-the-phantom-turn-and-the-stolen-label-at-the-source.md`:

  1. BARGE_GATES      -- the gateway's partial-leg table, in decision order.
  2. FINALIZE         -- every call site that ends a turn in `turn_end.py`,
                         with whether `complete()` (the min-turn/VAD guard)
                         is on that path.
  3. SUPPRESSORS      -- every `Ruling(True, ...)` in `brain/turn/gates.py`:
                         the complete set of ways a voice turn is dropped.
  4. SPEAKER WRITERS  -- every `store.set("turns"/...)`-ish writer naming a
                         `speaker` key, plus the console's label chooser.
  6. SECOND PASS      -- every branch condition on the three functions of the
                         second-pass path, which is the denominator of "no
                         gate there tests for speech being present" (301).
  7. mark_onset       -- every call site under the four src dirs and tools/,
                         deduped on position. 297's trim is inert wherever
                         this list does not reach.

Run: python bench/302/enumerate_gates.py [repo_root]
Prints counts first, then the members. No store, no socket, no model.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else
            Path(__file__).resolve().parents[2]).resolve()
GW = ROOT / "brain/src/brain/gateway_voice"
TURN = ROOT / "brain/src/brain/turn"


def tree(p: Path) -> ast.Module:
    return ast.parse(p.read_text(), filename=str(p))


def barge_gates() -> list[str]:
    t = tree(GW / "gates.py")
    out: list[str] = []
    for node in t.body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "BARGE_GATES":
            for elt in (node.value.elts if isinstance(node.value, ast.Tuple) else []):
                if isinstance(elt, ast.Call) and elt.args:
                    out.append(ast.literal_eval(elt.args[0]))
    return out


def finalizers() -> list[tuple[str, str, bool]]:
    """(enclosing function, callee, does `complete()` run on this path)."""
    t = tree(GW / "turn_end.py")
    out: list[tuple[str, str, bool]] = []
    for fn in ast.walk(t):
        if not isinstance(fn, ast.FunctionDef):
            continue
        calls = {n.func.attr for n in ast.walk(fn)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        bare = {n.func.id for n in ast.walk(fn)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        for name in ("_finalize", "_emit", "_on_pause"):
            if name in calls:
                out.append((fn.name, name, "complete" in bare))
    return sorted(out)


def suppressors() -> list[tuple[int, str]]:
    """Every `Ruling(True, ...)` -- a drop -- in `brain/turn/gates.py`."""
    t = tree(TURN / "gates.py")
    out: list[tuple[int, str]] = []
    for node in ast.walk(t):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "Ruling" and node.args):
            first = node.args[0]
            if isinstance(first, ast.Constant) and first.value is True:
                verdict = node.args[1] if len(node.args) > 1 else None
                out.append((node.lineno, ast.unparse(verdict) if verdict else "?"))
    return out


def speaker_writers() -> list[str]:
    """Every call anywhere under brain/src that writes a `speaker` field."""
    out: list[str] = []
    for p in sorted((ROOT / "brain/src").rglob("*.py")):
        try:
            t = tree(p)
        except SyntaxError:
            continue
        for node in ast.walk(t):
            if not isinstance(node, ast.Call):
                continue
            kw = {k.arg for k in node.keywords if k.arg}
            if "speaker" not in kw:
                continue
            fname = (node.func.attr if isinstance(node.func, ast.Attribute)
                     else getattr(node.func, "id", "?"))
            out.append(f"{p.relative_to(ROOT)}:{node.lineno} {fname}(speaker=...)")
    return out


def console_labels() -> list[str]:
    html = (ROOT / "console/index.html").read_text()
    #: COMMENTS FIRST. The default is DISCUSSED in a comment two lines above
    #: the one line that applies it, so a bare regex counts two sites and the
    #: claim "one chooser" would be wrong by the same amount.
    code = "\n".join(re.sub(r"//.*$", "", line) for line in html.splitlines())
    return [m.group(0) for m in re.finditer(r'row\.speaker\s*\|\|\s*"[^"]*"', code)]


def second_pass_conditions() -> list[tuple[str, str]]:
    """Every branch condition on the second-pass path. 301's denominator."""
    out: list[tuple[str, str]] = []
    targets = [
        (GW / "session.py", "_maybe_second_pass"),
        (GW / "second_pass.py", "transcribe"),
        (GW / "second_pass.py", "_post"),
    ]
    for path, name in targets:
        fns = [n for n in ast.walk(tree(path))
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and n.name == name]
        assert len(fns) == 1, f"{name} is not unique in {path.name}"
        for node in ast.walk(fns[0]):
            if isinstance(node, (ast.If, ast.IfExp, ast.While)):
                out.append((name, ast.unparse(node.test)))
            elif isinstance(node, ast.Assert):
                out.append((name, f"assert {ast.unparse(node.test)}"))
    return out


def onset_call_sites() -> list[str]:
    """`mark_onset`, walked and DEDUPED ON POSITION.

    `self.buf.mark_onset()` is both a `Call` and an `Attribute` in one walk,
    so an undeduped count reads two sites for one line.
    """
    sites: set[str] = set()
    for d in ("brain/src", "perception/src", "mind/src", "body/src", "tools"):
        base = ROOT / d
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            try:
                t = tree(path)
            except SyntaxError:
                continue
            for node in ast.walk(t):
                named = (
                    (isinstance(node, ast.Attribute)
                     and isinstance(node.ctx, ast.Load)
                     and node.attr == "mark_onset")
                    or (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "mark_onset")
                )
                if named:
                    sites.add(f"{path.relative_to(ROOT)}:{node.lineno}")
    return sorted(sites)


def main() -> None:
    gates = barge_gates()
    fin = finalizers()
    sup = suppressors()
    spk = speaker_writers()
    lab = console_labels()
    spc = second_pass_conditions()
    ons = onset_call_sites()
    print(f"root={ROOT}")
    print(f"counts: barge_gates={len(gates)} finalizers={len(fin)} "
          f"suppressors={len(sup)} speaker_writers={len(spk)} "
          f"console_label_sites={len(lab)} second_pass_conditions={len(spc)} "
          f"mark_onset_sites={len(ons)}")
    print("\n1. BARGE_GATES (decision order):")
    for i, g in enumerate(gates, 1):
        print(f"   {i}. {g}")
    print("\n2. FINALIZE paths in turn_end.py (complete() = the min-turn/VAD guard):")
    for fn, callee, guarded in fin:
        print(f"   {fn:>18s} -> {callee:<12s} complete_on_path={guarded}")
    print("\n3. Ruling(True, ...) -- every drop in brain/turn/gates.py:")
    for line, verdict in sup:
        print(f"   gates.py:{line} {verdict}")
    print("\n4. speaker=... writers under brain/src:")
    for s in spk:
        print(f"   {s}")
    print("\n5. console user-label chooser sites:")
    for s in lab:
        print(f"   {s}")
    print("\n6. branch conditions on the second-pass path (301's denominator):")
    for fname, cond in spc:
        print(f"   {fname:>20s}: {cond}")
    print("\n7. mark_onset call sites (297's left bound; deduped on position):")
    for s in ons:
        print(f"   {s}")


if __name__ == "__main__":
    main()
