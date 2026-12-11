"""BRIEF 942 (rider, planning): a structured call's `max_tokens` is
`position.cap_of` its schema, reckoned on the indented reply (930b), and is
never typed by hand: a hand cap under the reply its schema allows is a
reply cut off ("BadJson ... Unterminated string").

THE WALK: every structured call in `brain/src` and `mind/src` (a
`JsonRequest`, `complete_json`, `stream_json`, `call_json`, `ask`,
`_asked`, `card_call` or `StepPass` with a `max_tokens=`) is read by AST,
and its cap resolved to where it was set: an int literal, or a module-level
name (here or in a module it imports) bound to one, is HAND-TYPED; a name
bound to `cap_of(...)` is reckoned; anything else (a config, a parameter, a
call) is passed through from elsewhere and not judged here.

THE HAND-TYPED CAPS STILL STANDING are pinned BY NAME in `UNBOUNDED`: each
one's schema has a field with no bound (`cap_of` raises on it), so there is
no cap to reckon until its schema is bounded, a decision per call. The
pin only shrinks: a new hand cap, or one of these left hand-typed after its
schema is bounded, fails here.

Pure: no model call, no store.
"""

from __future__ import annotations

import ast
import json
import math
from pathlib import Path
from typing import Any

import pytest
from mind.position import REPLY_CHARS_PER_TOKEN

from mind import position as P

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ("brain/src", "mind/src")
CALLS = frozenset({"JsonRequest", "complete_json", "stream_json", "call_json", "ask",
                   "_asked", "card_call", "StepPass"})

#: (file, the cap's name): each a hand-typed cap on a schema with an
#: unbounded field, so `cap_of` cannot price it yet. 942 took
#: `position.FORM_MAX_TOKENS` (900) and `position.TAG_MAX_TOKENS` (600) off.
UNBOUNDED: frozenset[tuple[str, str]] = frozenset({
    ("brain/src/brain/mind_loop/ask_worth.py", "MAX_TOKENS"),
    ("brain/src/brain/mind_loop/exchange_appraisal.py", "MAX_TOKENS"),
    ("brain/src/brain/mind_loop/reflective.py", "RESOLVED_CHECK_MAX_TOKENS"),
    ("brain/src/brain/mind_loop/residents.py", "ASKED_SUBJECT_MAX_TOKENS"),
    ("brain/src/brain/mind_loop/residents.py", "INTENT_MAX_TOKENS"),
    ("brain/src/brain/mind_loop/taste_verdict.py", "MAX_TOKENS"),
    ("brain/src/brain/social/l4.py", "INTERPRET_MAX_TOKENS"),
    ("brain/src/brain/social/thread_note.py", "MAX_TOKENS"),
    ("brain/src/brain/turn/afterthought.py", "MAX_TOKENS"),
    ("brain/src/brain/turn/enrolment_wake.py", "MAX_TOKENS"),
    ("brain/src/brain/turn/late_context.py", "MAX_TOKENS"),
    ("brain/src/brain/turn/late_context.py", "SLIM_MAX_TOKENS"),
    ("mind/src/mind/becoming.py", "INTEGRATE_MAX_TOKENS"),
    ("mind/src/mind/episodic.py", "MODEL_MAX_TOKENS"),
    ("mind/src/mind/goals.py", "STEP_MAX_TOKENS"),
    ("mind/src/mind/intentions.py", "MODEL_MAX_TOKENS"),
    ("mind/src/mind/page_same.py", "MAX_TOKENS"),
    ("mind/src/mind/people.py", "MODEL_MAX_TOKENS"),
    ("mind/src/mind/people.py", "NAMED_MAX_TOKENS"),
    ("mind/src/mind/projects.py", "JUDGE_MAX_TOKENS"),
    ("mind/src/mind/rituals.py", "MODEL_MAX_TOKENS"),
    ("mind/src/mind/selfhood.py", "MAX_TOKENS"),
})


def _module_ints(tree: ast.Module) -> dict[str, str]:
    """Module-level names -> 'hand' (an int literal or arithmetic of them)
    or 'reckoned' (a `cap_of(...)` call)."""
    out: dict[str, str] = {}
    for node in tree.body:
        target = value = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        if not isinstance(target, ast.Name) or value is None:
            continue
        if _literal_int(value):
            out[target.id] = "hand"
        elif isinstance(value, ast.Call) and getattr(value.func, "id", getattr(
                value.func, "attr", "")) == "cap_of":
            out[target.id] = "reckoned"
    return out


def _literal_int(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, int) and not isinstance(node.value, bool)
    if isinstance(node, ast.BinOp):
        return _literal_int(node.left) and _literal_int(node.right)
    return False


def _module_file(root: Path, dotted: str) -> Path | None:
    for src in SOURCES:
        base = root / src / Path(*dotted.split("."))
        for cand in (base.with_suffix(".py"), base / "__init__.py"):
            if cand.is_file():
                return cand
    return None


def hand_caps(root: Path = ROOT) -> set[tuple[str, str]]:
    """Every structured call's cap that is hand-typed, as (file, name)."""
    found: set[tuple[str, str]] = set()
    trees: dict[Path, ast.Module] = {}

    def tree_of(path: Path) -> ast.Module:
        if path not in trees:
            trees[path] = ast.parse(path.read_text(encoding="utf-8"))
        return trees[path]

    for src in SOURCES:
        for path in sorted((root / src).rglob("*.py")):
            tree = tree_of(path)
            ints = _module_ints(tree)
            aliases: dict[str, str] = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    for a in node.names:
                        aliases[a.asname or a.name] = f"{node.module}.{a.name}"
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        aliases[a.asname or a.name] = a.name
            rel = path.relative_to(root).as_posix()
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if name not in CALLS:
                    continue
                for kw in node.keywords:
                    if kw.arg != "max_tokens":
                        continue
                    v = kw.value
                    if _literal_int(v):
                        found.add((rel, ast.unparse(v)))
                    elif isinstance(v, ast.Name) and ints.get(v.id) == "hand":
                        found.add((rel, v.id))
                    elif isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) \
                            and v.value.id in aliases:
                        other = _module_file(root, aliases[v.value.id])
                        if other is not None and _module_ints(
                                tree_of(other)).get(v.attr) == "hand":
                            found.add((rel, v.attr))
    return found


def test_no_structured_call_takes_a_hand_typed_cap_beyond_the_pinned_ones() -> None:
    got = hand_caps()
    new = sorted(got - UNBOUNDED)
    assert not new, f"hand-typed caps on structured calls (use cap_of): {new}"
    gone = sorted(UNBOUNDED - got)
    assert not gone, f"no longer hand-typed: take them off UNBOUNDED: {gone}"


def test_the_form_and_tag_caps_are_reckoned_from_their_schemas() -> None:
    assert P.FORM_MAX_TOKENS == P.cap_of(P.FORM_SCHEMA)
    assert P.TAG_MAX_TOKENS == P.cap_of(P.TAG_SCHEMA)
    #: Above the hand caps they replace (900, 600): those were short.
    assert P.FORM_MAX_TOKENS > 900 and P.TAG_MAX_TOKENS > 600


def at_every_bound(schema: dict[str, Any]) -> Any:
    if "enum" in schema:
        return max(schema["enum"], key=lambda e: len(str(e)))
    kind = schema["type"]
    if kind == "string":
        return ("because it said so " * 60)[: schema["maxLength"]]
    if kind == "integer":
        return schema["maximum"]
    if kind == "boolean":
        return False
    if kind == "array":
        return [at_every_bound(schema["items"]) for _ in range(schema["maxItems"])]
    return {k: at_every_bound(v) for k, v in schema["properties"].items()}


@pytest.mark.parametrize("name", ["form", "tag"])
def test_a_reply_at_every_bound_indented_fits_under_the_cap(name: str) -> None:
    schema, cap = {"form": (P.FORM_SCHEMA, P.FORM_MAX_TOKENS),
                   "tag": (P.TAG_SCHEMA, P.TAG_MAX_TOKENS)}[name]
    reply = at_every_bound(dict(schema))
    text = json.dumps(reply, indent=2)
    room = math.floor(cap * REPLY_CHARS_PER_TOKEN)
    assert len(text) <= room
    assert json.loads(text[:room]) == reply
    assert P.over_bound(reply, schema) == ""


def test_the_form_and_tag_schemas_bound_what_the_code_keeps() -> None:
    props = P.FORM_SCHEMA["properties"]
    assert props["claim"]["maxLength"] == P.LINE_CHARS
    assert props["brief"]["maxLength"] == P.BRIEF_CHARS
    assert props["reasons"]["maxItems"] == P.REASONS_MAX
    assert props["reasons"]["items"]["properties"]["text"]["maxLength"] <= P.WHOLE_CHARS
    tag = P.TAG_SCHEMA["properties"]["tags"]
    assert tag["items"]["properties"]["quote"]["maxLength"] == P.LINE_CHARS
