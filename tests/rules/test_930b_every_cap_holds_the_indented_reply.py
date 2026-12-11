"""BRIEF 930b (rider): every cap set by `position.cap_of` holds a reply at
every bound of its schema in the form the engine writes it: INDENTED (the
930 dry run's cuts, "Unterminated string ... line ~33-37 column 10"). A cap
reckoned on the compact reply is short by the whitespace, and a short cap is
a reply cut off: the same fault, for the positions' test call (927), route
3's page match (932) and the taste origin (930).

Pure: no model call, no store.
"""

from __future__ import annotations

import json
import math
from typing import Any

import pytest
from brain.mind_loop import taste_verdict as tv
from mind.position import REPLY_CHARS_PER_TOKEN

from mind import pages, taste_origin
from mind import position as P


def at_every_bound(schema: dict[str, Any]) -> Any:
    """A reply at every bound: each string its maxLength of words, each
    array its maxItems, each integer its maximum, each enum its longest."""
    if "enum" in schema:
        return max(schema["enum"], key=lambda e: len(str(e)))
    kind = schema["type"]
    if kind == "string":
        return ("because it said so " * 40)[: schema["maxLength"]]
    if kind == "integer":
        return schema["maximum"]
    if kind == "boolean":
        return False
    if kind == "array":
        return [at_every_bound(schema["items"]) for _ in range(schema["maxItems"])]
    return {k: at_every_bound(v) for k, v in schema["properties"].items()}


CANDIDATES = [{"id": f"page-{n:07d}"} for n in range(pages.MATCH_PAGES_MAX + 2)]

CAPS = {
    "position test (927)": (P.TEST_SCHEMA, lambda: P.TEST_MAX_TOKENS),
    "page match (932)": (pages.match_schema(CANDIDATES),
                         lambda: P.cap_of(pages.match_schema(CANDIDATES))),
    "taste origin (930)": (taste_origin.SCHEMA,
                           lambda: tv.origin_request([]).max_tokens),
    "taste cull tool (930b)": (taste_origin.TOOL_SCHEMA,
                               lambda: tv.origin_request(
                                   [], schema=taste_origin.TOOL_SCHEMA).max_tokens),
}


@pytest.mark.parametrize("name", sorted(CAPS))
def test_a_reply_at_every_bound_indented_fits_under_its_cap(name: str) -> None:
    schema, cap = CAPS[name]
    reply = at_every_bound(dict(schema))
    text = json.dumps(reply, indent=2)
    room = math.floor(cap() * REPLY_CHARS_PER_TOKEN)
    assert len(text) <= room, f"{name}: {len(text)} chars indented, room for {room} " \
                              f"at max_tokens {cap()}"
    assert json.loads(text[:room]) == reply
