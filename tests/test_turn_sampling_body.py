"""Task 94 Part A: the voice turn's sampling knobs, and today's body.

Two assertions carry this file, and the FIRST one is the reason it exists.

1. **With every `BRAIN_TURN_*` knob unset, the serialised request body is
   byte-for-byte what the brain sent before task 94 existed.** Task 94 Part B
   benches five prompt arms against today's replies as its control, so a
   default that moved one byte would have invalidated the control before the
   first request was sent. `GOLDEN` below is not a reading of the code: it was
   produced by running HEAD `85de190c`'s own `_body` over HEAD's own
   `RunEngine` out of a pristine `git archive` tree, and pasted here.
2. **With a knob set, its field is on the wire**, on the first request and on
   every burst alike, with its own value and nothing else's.

Both are driven over the whole sequence -- env mapping -> `Config.from_env` ->
`RunEngine` -> `TurnRequest` -> `_body` -> `json.dumps` -- and not over any one
predicate of it, because a test per predicate cannot see a fault in their
composition (CLAUDE.md, "Test the sequence, not the predicates").

To re-derive `GOLDEN` after a DELIBERATE change to the request body::

    git archive <sha> | tar -x -C /tmp/head && \
      ./.venv/bin/python -c "..."   # `_bodies()` below, against /tmp/head

and say in the commit why today's body moved, because Part B's control moves
with it.
"""

from __future__ import annotations

import json

import pytest
from brain.app import Config
from brain.gateway.gateway import _body
from brain.gateway.types import TierConfig, TurnRequest
from brain.turn.engine import RunEngine
from brain.turn.sampling import KNOBS, TurnSampling
from brain.turn.turns import Run, Turn

#: THE TEST OWNS ITS OWN ADDRESS, since `GatewayConfig.default()` was removed:
#: there is no code default for a service URL (147 B.2). This does not move
#: `GOLDEN` one byte -- `_body` reads `served_model_name` and never the address
#: -- and `served_model_name` is therefore kept at production's "tier-a".
TIER_A = TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-a")

#: Every field `_body` may write from the sampler, in the order it writes them.
SAMPLING_KEYS = ("temperature", "top_p", "top_k", "min_p", "presence_penalty", "seed")

#: HEAD `85de190c`, both constructions, both thinking states. `False` is the
#: LIVE one: the brain on this box runs `BRAIN_THINKING=0` (read from pid
#: 62488's own environ, 2026-09-24), and a fixture that only exercised the
#: dataclass default would be testing a path the robot does not take.
GOLDEN = """\
{
    "thinking=False": {
        "first": {
            "model": "tier-a",
            "messages": [
                {
                    "role": "user",
                    "content": "Is the kettle on?"
                }
            ],
            "priority": 0,
            "chat_template_kwargs": {
                "enable_thinking": false
            },
            "max_tokens": 512,
            "stream": true,
            "stream_options": {
                "include_usage": true,
                "continuous_usage_stats": true
            }
        },
        "burst": {
            "model": "tier-a",
            "messages": [
                {
                    "role": "user",
                    "content": "Is the kettle on?"
                },
                {
                    "role": "assistant",
                    "content": "Yes, it is"
                }
            ],
            "priority": 0,
            "chat_template_kwargs": {
                "enable_thinking": false
            },
            "max_tokens": 40,
            "continue_final_message": true,
            "add_generation_prompt": false,
            "stream": true,
            "stream_options": {
                "include_usage": true,
                "continuous_usage_stats": true
            }
        }
    },
    "thinking=True": {
        "first": {
            "model": "tier-a",
            "messages": [
                {
                    "role": "user",
                    "content": "Is the kettle on?"
                }
            ],
            "priority": 0,
            "chat_template_kwargs": {
                "enable_thinking": true
            },
            "max_tokens": 512,
            "thinking_token_budget": 21,
            "stream": true,
            "stream_options": {
                "include_usage": true,
                "continuous_usage_stats": true
            }
        },
        "burst": {
            "model": "tier-a",
            "messages": [
                {
                    "role": "user",
                    "content": "Is the kettle on?"
                },
                {
                    "role": "assistant",
                    "content": "Yes, it is"
                }
            ],
            "priority": 0,
            "chat_template_kwargs": {
                "enable_thinking": true
            },
            "max_tokens": 40,
            "thinking_token_budget": 21,
            "continue_final_message": true,
            "add_generation_prompt": false,
            "stream": true,
            "stream_options": {
                "include_usage": true,
                "continuous_usage_stats": true
            }
        }
    }
}"""


def _bodies(env: dict[str, str], *, thinking: bool) -> dict[str, dict]:
    """The sequence, end to end: a knob mapping in, two serialisable bodies out.

    `store=None` and `assembler=None` are real constructions
    (`tests/test_prefix_warm.py:1033` builds the same engine); with no
    assembler `_messages_for` takes the assembler-less path, so the messages
    are the turn's own text and nothing here depends on the prompt tree.
    """
    cfg = Config.from_env(env)
    engine = RunEngine(
        store=None, gateway=object(), assembler=None,
        thinking=thinking, sampling=cfg.turn_sampling,
    )
    turn = Turn(text="Is the kettle on?", session_id="s-94a")
    run = Run(run_id="r-94a", session_id="s-94a", turn=turn, generation=0,
              started_at=0.0)
    run.tool_specs = None
    first = engine._request_for(run)
    burst = engine._burst_request(run, list(first.messages), "Yes, it is", 40)
    tier = TIER_A
    return {"first": _body(tier, first, stream=True),
            "burst": _body(tier, burst, stream=True)}


def _serialised(env: dict[str, str]) -> str:
    return json.dumps(
        {f"thinking={t}": _bodies(env, thinking=t) for t in (False, True)},
        indent=4, sort_keys=False,
    )


# ---------------------------------------------------------------- 1. today


def test_the_unset_knobs_serialise_todays_body_byte_for_byte() -> None:
    """THE LOAD-BEARING ONE. Compared as bytes, against HEAD's own output."""
    got = _serialised({})
    assert got == GOLDEN, (
        "the default moved the request body; task 94 Part B's control arm is "
        "today's body and this is the check that says it is still today's"
    )


def test_an_engine_given_no_sampling_at_all_sends_todays_body() -> None:
    """The OTHER unset path, and a separate one. `Config.from_env` fills every
    field explicitly, so it never reads the dataclass's own defaults; the
    engine's `sampling or TurnSampling()` does, and that is what a `RunEngine`
    built anywhere but `app.py` gets. A default set here to something helpful
    would change the robot's decode without a knob and without a start-up
    line, so both doors are checked.
    """
    assert TurnSampling().as_request_kwargs() == {}

    def serialised_without_config() -> str:
        out = {}
        for thinking in (False, True):
            engine = RunEngine(store=None, gateway=object(), assembler=None,
                               thinking=thinking, sampling=None)
            turn = Turn(text="Is the kettle on?", session_id="s-94a")
            run = Run(run_id="r-94a", session_id="s-94a", turn=turn,
                      generation=0, started_at=0.0)
            run.tool_specs = None
            first = engine._request_for(run)
            burst = engine._burst_request(run, list(first.messages), "Yes, it is", 40)
            tier = TIER_A
            out[f"thinking={thinking}"] = {
                "first": _body(tier, first, stream=True),
                "burst": _body(tier, burst, stream=True)}
        return json.dumps(out, indent=4, sort_keys=False)

    assert serialised_without_config() == GOLDEN


def test_an_unset_engine_writes_no_sampling_key_at_all() -> None:
    """The same fact read the other way: absence, key by key."""
    for label, body in _bodies({}, thinking=False).items():
        for key in SAMPLING_KEYS:
            assert key not in body, f"{label} carries {key} with no knob set"


@pytest.mark.parametrize("junk", ["warm", "", "   ", "0.8f"])
def test_a_junk_knob_value_leaves_todays_body(junk: str) -> None:
    """A typo in the env file must leave the brain decoding as it did
    yesterday, not decoding differently and not refusing to start
    (`app._int_or_none`'s doctrine)."""
    assert _serialised({KNOBS["top_p"]: junk, KNOBS["top_k"]: junk}) == GOLDEN


# ------------------------------------------------------------- 2. the knobs


@pytest.mark.parametrize(
    "field,raw,expected",
    [
        ("temperature", "0.7", 0.7),
        ("top_p", "0.8", 0.8),
        ("top_k", "20", 20),
        ("min_p", "0.0", 0.0),
        ("presence_penalty", "1.5", 1.5),
        ("seed", "94", 94),
    ],
)
def test_each_knob_puts_its_own_field_on_the_wire_and_no_other(
    field: str, raw: str, expected: float
) -> None:
    for label, body in _bodies({KNOBS[field]: raw}, thinking=False).items():
        assert field in body, f"{KNOBS[field]}={raw} did not reach {label}"
        assert body[field] == expected
        assert type(body[field]) is type(expected), (
            f"{label}: {field} went on the wire as {type(body[field]).__name__}"
        )
        for other in SAMPLING_KEYS:
            if other != field:
                assert other not in body, f"{label} also carries {other}"


def test_a_zero_valued_knob_is_sent_and_not_dropped() -> None:
    """`0.0` is a value, not an absence. `_body` tests `is not None` for each
    field for this reason; a truthiness test would silently drop `min_p=0`
    and `presence_penalty=0`, which are both real settings the card names."""
    body = _bodies({KNOBS["min_p"]: "0", KNOBS["presence_penalty"]: "0"},
                   thinking=False)["first"]
    assert body["min_p"] == 0.0 and body["presence_penalty"] == 0.0


def test_the_cards_non_thinking_setting_rides_both_constructions() -> None:
    """The four knobs of task 94 A.1 together, on the first request AND on the
    burst: a continuation decoded differently from the opening it continues is
    not the same decode, which is why `thinking` is pinned across bursts too
    (`engine.py`, `self.thinking`)."""
    env = {KNOBS["temperature"]: "0.7", KNOBS["top_p"]: "0.8",
           KNOBS["top_k"]: "20", KNOBS["presence_penalty"]: "1.5"}
    want = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.5}
    for label, body in _bodies(env, thinking=False).items():
        assert {k: body.get(k) for k in want} == want, label
        assert "min_p" not in body and "seed" not in body, label


def test_the_fields_ride_every_request_the_table_fills() -> None:
    """BRIEF 721: `top_p`, `top_k` and `presence_penalty` are on every request
    type, so the sampling table's row is what each caller sends (JUDGING sends
    no presence penalty: the table's choice, not the type's). `min_p` and
    `seed` stay the turn's alone."""
    from brain.gateway.types import CompletionRequest, JsonRequest

    for kind in (CompletionRequest, JsonRequest):
        assert {"temperature", "top_p", "top_k", "presence_penalty"} <= set(
            kind.__dataclass_fields__)
        assert not {"min_p", "seed"} & set(kind.__dataclass_fields__)
    assert set(SAMPLING_KEYS) <= set(TurnRequest.__dataclass_fields__)


# ------------------------------------------------- 3. the record of the body


def test_todays_body_sha_is_unchanged_by_the_new_field() -> None:
    """`body_sha` is a claim that a rebuild IS the request, and task 94 gave
    `_body` five more fields to read -- so the digest had to learn them or
    stop being that claim. It learns them only when they are SET, so every
    digest already on the ledger still means what it meant.
    """
    from brain.turn.rows import body_sha

    common = dict(
        tier="a", messages=[{"role": "user", "content": "Is the kettle on?"}],
        tools=None, max_tokens=512, temperature=None, stop=None, priority=0,
        thinking=False, thinking_budget=21, continue_final_message=False,
    )
    before = body_sha(**common)
    for empty in (None, {}, {"top_p": None, "seed": None}):
        assert body_sha(**common, sampling=empty) == before, empty
    assert body_sha(**common, sampling={"top_p": 0.8}) != before


def test_a_sent_sampling_field_reaches_the_ledger_row_and_moves_the_sha() -> None:
    """The row is a record of what was SENT. A reader of `turn_request` asks
    the row which sampler produced a reply; today the answer is "none, so the
    checkpoint's generation_config", and it has to stay answerable when a knob
    is set (`brain/turn/sampling.py`)."""
    from brain.turn.rows import TURN_REQUEST_WRITES, build_turn_request_row

    common = dict(
        run_id="r", session_id="s", request_index=1, tier="a",
        messages=[{"role": "user", "content": "hi"}], tools=None,
        max_tokens=512, temperature=None, stop=None, priority=0,
        thinking=False, thinking_budget=21, continue_final_message=False,
        directive=None, directive_is_ours=False,
    )
    plain = build_turn_request_row(**common)
    set_ = build_turn_request_row(
        **common, sampling={"top_p": 0.8, "presence_penalty": 1.5, "seed": None})

    assert set(plain) == TURN_REQUEST_WRITES, set(plain) ^ TURN_REQUEST_WRITES
    assert set(set_) == TURN_REQUEST_WRITES
    assert plain["sampling"] == {}
    assert set_["sampling"] == {"top_p": 0.8, "presence_penalty": 1.5}
    assert set_["body_sha"] != plain["body_sha"]


class _CapturingStore:
    """`RunEngine._record_request`'s one dependency: somewhere to append."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, dict, str | None]] = []

    def append(self, table, row, writer=None):  # noqa: ANN001 - the store's shape
        self.rows.append((table, row, writer))


def _recorded(env: dict[str, str]) -> dict:
    """The `turn_request` row the ENGINE writes for a real construction.

    Written because the row's wiring survived a mutant that the row builder's
    own tests could not see: `build_turn_request_row` was covered and
    `_record_request`'s call to it was not, so an engine that recorded the
    wrong sampling -- or none -- would have passed everything above. The state
    is changed from OUTSIDE the recorder (a knob, through `Config.from_env`),
    not through the recorder's own tick (CLAUDE.md, the rest-watcher rule).
    """
    store = _CapturingStore()
    engine = RunEngine(store=store, gateway=object(), assembler=None,
                       thinking=False, sampling=Config.from_env(env).turn_sampling)
    turn = Turn(text="Is the kettle on?", session_id="s-94a")
    run = Run(run_id="r-94a", session_id="s-94a", turn=turn, generation=0,
              started_at=0.0)
    run.tool_specs = None
    engine._request_for(run)
    (table, row, _writer), = store.rows
    assert table == "ledger"
    return row["json"]


def test_the_engine_records_the_sampling_it_actually_sent() -> None:
    plain = _recorded({})
    assert plain["sampling"] == {} and plain["temperature"] is None, (
        "today's turn sends no sampler, and the row must say so rather than "
        "say nothing -- that is the difference between 'none' and 'unrecorded'"
    )

    env = {KNOBS["temperature"]: "0.7", KNOBS["top_p"]: "0.8",
           KNOBS["top_k"]: "20", KNOBS["presence_penalty"]: "1.5"}
    sent = _recorded(env)
    # `temperature` keeps its own column; the other three ride `sampling`.
    assert sent["temperature"] == 0.7
    assert sent["sampling"] == {"top_p": 0.8, "top_k": 20, "presence_penalty": 1.5}
    assert sent["body_sha"] != plain["body_sha"]


def test_the_knob_names_are_one_constant_not_two_strings() -> None:
    """A reader and a writer share the key as one constant (CLAUDE.md)."""
    assert set(KNOBS) == set(SAMPLING_KEYS)
    assert set(TurnSampling().__dataclass_fields__) == set(SAMPLING_KEYS)
    assert all(name.startswith("BRAIN_TURN_") for name in KNOBS.values())
