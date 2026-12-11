"""320: a tool never called has an unverified contract.

**Serves `docs/architecture/personality.md` section 9 (tools).** Brief
`docs/tasks/320-a-tool-never-called-has-an-unverified-contract.md`, after 317
and 318.

WHY THIS FILE EXISTS. Reading a tool's schema and reading its executor are two
readings of two different objects, and until something drives the executor
with a payload built from the schema, nothing has ever compared them. Two
tools were found disagreeing with their own contracts in one week, and both
were found by somebody *needing* the tool rather than by a test:

* `roon_volume`'s schema said "Set a zone's volume, 0 to <cap> percent" and
  the comment over `VOLUME_CAP_KEY` said ABSOLUTE, while `RoonAdapter.volume`
  called `roonapi`'s `change_volume_percent`, whose own docstring reads
  "Change the volume of an output by a RELATIVE amount". Fixed in 318
  (`219de973d`), measured never-called on the live store first.
* `episodic.recall`, ported in s6 and given its first caller by 317, searched
  an archived day's `summary` alone where the L1 leg above it searched the
  summary AND the beats. 317 recorded it and left it; 320 decides it (see
  `tests/rules/test_317_recall_by_day_and_week.py` and this file's last
  section).

**THE SHAPE OF THE SWEEP.** `REGISTERED` builds every family this brain can
register -- the five core families, `rest`, `mute` (882), `quiet` (886), and all
three integrations' -- against stand-ins, and `PROMISES` is one row per tool
stating, in the words of
that tool's own description, what the seam beneath it must see. A name in the
registry with no row in `PROMISES` fails by name, so a new tool cannot
register unverified; a row in `PROMISES` naming no registered tool fails too,
so a withdrawn tool cannot leave a row behind to be read as cover.

**WHAT A ROW PROMISES.** `writes` is EXACTLY the world-changing calls the tool
may make, in order -- for a setter, including the value it set, which is where
an absolute and a relative disagree. `reads` is the seams it must have
touched, because a reader that touched nothing answers out of nowhere and is
as broken as one that wrote. A `state` row left behind by a tool whose row says
`writes=()` fails: a `ledger` row does not, because a service record of a call
is not a change to the world.

**WHERE THE STAND-INS SIT.** Under Roon the sweep drives the REAL
`RoonAdapter` over a double GENERATED from the installed `RoonApi` -- one level
below `tests/rules/test_roon_transport.py`'s hand-written `FakeAdapter`, which
is where `roon_volume`'s defect lived and is the reason that file's two
`roon_volume` arms were green through it. `_ABSOLUTE_VOLUME_IS_THE_LIBRARYS_OWN_WORD`
replays the pre-318 shape and asserts this sweep refuses it.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import re
import time
from collections.abc import Mapping
from typing import Any

import httpx
import pytest
from brain.gateway import Completion, TextDelta, Usage, UsageDelta
from brain.integrations import briefing as briefing_module
from brain.integrations import home_assistant as ha
from brain.integrations import roon as roon_module
from brain.integrations.base import IntegrationStatus
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry
from brain.tools import camera as camera_tool
from brain.tools import deep_think as deep_think_tool
from brain.tools import enrolment as enrolment_tool
from brain.tools import memory as memory_tool
from brain.tools import mute as mute_tool
from brain.tools import not_for_me as not_for_me_tool
from brain.tools import quiet as quiet_tool
from brain.tools import rest as rest_tool
from brain.tools import web as web_tool
from brain.tools.config import ToolsConfig
from brain.tools.registry import _error_class
from roonapi import RoonApi

from brain import row_keys as rk

#: **EVERY ARM IS `async`, INCLUDING THE ONES THAT ONLY READ A SCHEMA.** The
#: module mark is `asyncio` because most arms drive an executor, and a
#: synchronous test under it warns on every run -- so the few readers are
#: `async def` with no await rather than carrying their own mark, which is one
#: fewer thing for a new arm here to get right.
pytestmark = pytest.mark.asyncio

#: The session the memory family's allow-list carries by default
#: (`ToolsConfig.memory_sessions`); a call from anything else is refused, which
#: is a different arm's subject.
SESSION = "reachy"

#: The public surface of the INSTALLED `RoonApi`, read at import. The double
#: below refuses any other name exactly as the real object would, so a library
#: method that does not exist cannot be called green here -- the discipline
#: `tests/rules/test_roon_adapter_against_the_library.py` established and the
#: reason that file could catch `search_media` when nothing else could.
ROONAPI_SURFACE = {n for n, _ in inspect.getmembers(RoonApi) if not n.startswith("_")}

#: The `RoonApi` methods that CHANGE THE WORLD, by the library's own
#: docstrings. Declared here rather than inferred, because "did this reader
#: write" is the question half of `PROMISES` turns on and a predicate that
#: guessed would be the second speller.
ROONAPI_WRITES = frozenset({
    "change_volume_percent", "change_volume_raw", "convenience_switch",
    "group_outputs", "mute", "pause_all", "play_id", "play_media",
    "playback_control", "register_volume_control", "repeat", "seek",
    "set_volume_percent", "shuffle", "standby", "stop", "transfer_zone",
    "ungroup_outputs", "unregister_volume_control", "update_volume_control",
})


# ==========================================================================
# the recorder every stand-in writes to
# ==========================================================================


class Seams:
    """One call log under every stand-in, split into reads and writes."""

    def __init__(self) -> None:
        self.log: list[tuple] = []
        self.writes: list[tuple] = []

    def read(self, *call: Any) -> None:
        self.log.append(tuple(call))

    def wrote(self, *call: Any) -> None:
        self.log.append(tuple(call))
        self.writes.append(tuple(call))

    def names(self) -> frozenset[str]:
        return frozenset(c[0] for c in self.log)

    def reset(self) -> None:
        self.log.clear()
        self.writes.clear()


# ==========================================================================
# the stand-ins
# ==========================================================================


class StubGateway:
    """Tier A and Tier B, recorded. A model call changes nothing in the world."""

    def __init__(self, seams: Seams) -> None:
        self._seams = seams

    async def complete(self, req):
        self._seams.read("gateway.complete", str(getattr(req, "tier", "")))
        return Completion(
            text="A desk, a lamp, and one person.",
            usage=Usage(prompt_tokens=10, cached_tokens=0, completion_tokens=5),
            finish_reason="stop",
        )

    def stream_turn(self, req):
        self._seams.read("gateway.stream_turn", str(getattr(req, "tier", "")))
        return self._stream()

    async def _stream(self):
        yield TextDelta(text="Steel, just.")
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)


def jpeg_bytes() -> bytes:
    from PIL import Image

    buffer = __import__("io").BytesIO()
    Image.new("RGB", (320, 240), color=(40, 90, 140)).save(buffer, format="JPEG")
    return buffer.getvalue()


def camera_transport(seams: Seams) -> httpx.MockTransport:
    frame = jpeg_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        seams.read("camera.http", request.method)
        return httpx.Response(200, content=frame)

    return httpx.MockTransport(handler)


def web_transport(seams: Seams) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seams.read("web.http", request.method)
        return httpx.Response(
            200, headers={"content-type": "text/html"},
            content=b"<html><head><title>T</title></head><body>a page</body></html>")

    return httpx.MockTransport(handler)


def web_searcher(seams: Seams):
    def search(query, *, max_results, timeout_s, route=None):
        seams.read("web.search", query, max_results)
        return [{"title": "T", "href": "https://example.invalid/", "body": "b"}]

    return search


HA_STATES = [
    {"entity_id": "light.kitchen", "state": "on",
     "attributes": {"friendly_name": "Kitchen", "brightness": 120}},
]
HA_AREAS = [{"area_id": "kitchen", "name": "Kitchen", "entities": 4}]


def ha_transport(seams: Seams) -> httpx.MockTransport:
    """A Home Assistant answering the shapes its REST API documents.

    A `POST /api/services/...` is a WRITE: it is the one call of the four that
    changes the house, which is also the one `ha_call_service` is declared
    `read_only=False` for.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith("/api/services/"):
            seams.wrote("ha.service", path.removeprefix("/api/services/"),
                        json.loads(request.content or b"{}").get("entity_id"))
            return httpx.Response(200, json=[HA_STATES[0]])
        seams.read("ha.http", request.method, path)
        if path == "/api/":
            return httpx.Response(200, json={"message": "API running."})
        if path == "/api/states":
            return httpx.Response(200, json=HA_STATES)
        if path.startswith("/api/states/"):
            wanted = path.rsplit("/", 1)[1]
            for row in HA_STATES:
                if row["entity_id"] == wanted:
                    return httpx.Response(200, json=row)
            return httpx.Response(404, json={"message": "Entity not found."})
        if path == "/api/template":
            return httpx.Response(200, text=json.dumps(HA_AREAS))
        return httpx.Response(404, json={"message": "Not found"})

    return httpx.MockTransport(handler)


class GeneratedRoonApi:
    """Only what the INSTALLED `RoonApi` has, recorded, reads from writes.

    `__getattr__` runs only for names not found normally, so a name the
    installed class does not carry raises `AttributeError` exactly as the real
    object would and a name it does carry but this double does not script
    raises rather than passing on a mock's default.
    """

    def __init__(self, seams: Seams) -> None:
        self._seams = seams
        self._zones = {
            "z1": {"display_name": "Kitchen", "state": "playing",
                   "outputs": [{"output_id": "o1"}],
                   "now_playing": {"three_line": {"line1": "Harvest",
                                                  "line2": "Neil Young"}}},
        }

    #: **`zones` IS AN ATTRIBUTE ON THE REAL CLASS AND A PROPERTY HERE**, so
    #: that reading it lands in the log. `RoonAdapter.zones`, `zone_names`,
    #: `_zone_id` and `_output_id` all read `api.zones` and call nothing, so a
    #: recorder that only wrapped methods would report the two listing tools
    #: as having touched no seam at all -- a reader indistinguishable from one
    #: that answered out of nowhere.
    @property
    def zones(self):
        self._seams.read("roonapi.zones")
        return self._zones

    def __getattr__(self, name: str):
        if name not in ROONAPI_SURFACE:
            raise AttributeError(
                f"{name!r} is not on the installed RoonApi "
                f"({len(ROONAPI_SURFACE)} public members)")
        raise AssertionError(
            f"{name!r} exists on RoonApi but this double scripts no answer "
            f"for it; script one rather than letting an arm pass on a default")

    # -- the one-call methods the four one-call tools reach --------------

    def playback_control(self, zone_or_output_id, control="play"):
        self._seams.wrote("roonapi.playback_control", zone_or_output_id, control)
        return True

    def set_volume_percent(self, output_id, absolute_value):
        self._seams.wrote("roonapi.set_volume_percent", output_id, absolute_value)
        return True

    def change_volume_percent(self, output_id, relative_value):
        self._seams.wrote("roonapi.change_volume_percent", output_id, relative_value)
        return True

    def get_volume_percent(self, output_id):
        self._seams.read("roonapi.get_volume_percent", output_id)
        return 35

    # -- the browse pair, answering an EMPTY library ---------------------
    #
    # The walk itself is `test_roon_adapter_against_the_library.py`'s subject
    # over eight hundred lines of script; what this file needs from it is the
    # contract above it, so these answer the way a core with nothing matching
    # answers. Every roon row whose promise is a refusal says so in its note.

    def browse_browse(self, opts):
        self._seams.read("roonapi.browse_browse", opts.get("hierarchy"))
        return {"list": {"count": 0, "level": 0}}

    def browse_load(self, opts):
        self._seams.read("roonapi.browse_load", opts.get("hierarchy"))
        return {"items": []}

    def play_media(self, zone_or_output_id, path, action=None, report_error=True):
        self._seams.wrote("roonapi.play_media", zone_or_output_id, list(path), action)
        return True


class StubRest:
    """The `RestScalar` seam `rest` arms. `request_doze` is the write."""

    def __init__(self, seams: Seams) -> None:
        self._seams = seams
        self.enabled = True

    def request_doze(self, action: str) -> str:
        self._seams.wrote("rest.request_doze", action)
        return action


class StubGate:
    """The `GateStack` seam `mute_microphone` holds its request on (882)."""

    def __init__(self, seams: Seams) -> None:
        self._seams = seams

    def note_mute_tool(self, run_id, **cause):
        self._seams.wrote("gate.note_mute_tool", run_id)
        return "owed"

    def note_quiet_tool(self, run_id, **cause):
        self._seams.wrote("gate.note_quiet_tool", run_id)
        return "closed"

    def note_not_for_me(self, run_id, **cause):
        self._seams.wrote("gate.note_not_for_me", run_id)
        return "closed"


# ==========================================================================
# the world: every family this brain can register
# ==========================================================================


@dataclasses.dataclass
class World:
    registry: ToolRegistry
    #: The unpaired-core alternative: `roon_status` alone. See the fixture.
    unpaired: ToolRegistry
    seams: Seams
    store: Any
    ctx: ToolContext

    def tool(self, name: str):
        return self.registry.get(name) or self.unpaired.get(name)

    def registry_for(self, name: str) -> ToolRegistry:
        return self.registry if name in self.registry else self.unpaired


FACES = {
    "ts": 0.0, "camera": "new", "frame": {"w": 1920, "h": 1080},
    "faces": [{"track_id": 1, "status": "identifying", "label": None,
               "pid": "abc123", "attentive": True,
               "bbox": [10.0, 20.0, 100.0, 120.0], "landmarks": None}],
}


@pytest.fixture
def world(tmp_path):
    """Every family registered at once, each over its own stand-in."""
    seams = Seams()
    faces = tmp_path / "faces.json"
    faces.write_text(json.dumps({**FACES, "ts": round(time.time(), 3)}))
    cfg = dataclasses.replace(
        ToolsConfig.from_env({}), enrolment_faces_path=str(faces))

    registry = ToolRegistry()
    registry.register_family("camera", camera_tool.build(
        cfg, transport=camera_transport(seams)))
    registry.register_family("deep_think", deep_think_tool.build(cfg))
    registry.register_family("enrolment", enrolment_tool.build(cfg))
    registry.register_family("memory", memory_tool.build(cfg))
    registry.register_family("web", web_tool.build(
        cfg, transport=web_transport(seams), search=web_searcher(seams)))
    registry.register_family("rest", rest_tool.build(StubRest(seams)))
    registry.register_family("mute", mute_tool.build(StubGate(seams)))
    registry.register_family("quiet", quiet_tool.build(StubGate(seams)))
    registry.register_family("not_for_me", not_for_me_tool.build(StubGate(seams)))

    client = ha.HomeAssistantClient(
        "https://ha.invalid", "llat_stub", transport=ha_transport(seams))
    registry.register_family("home_assistant", ha.build_family(client))

    status = IntegrationStatus(name="roon")
    adapter = roon_module.RoonAdapter("h", 9330, "t", api=GeneratedRoonApi(seams))
    registry.register_family("roon", roon_module.build_transport(
        status, "h:9330", adapter, volume_cap=roon_module.VOLUME_CAP_DEFAULT))
    #: **`roon_status` NEEDS A REGISTRY OF ITS OWN, AND THAT IS THE REGISTRY
    #: SAYING SO.** It declares family `roon`, the same family the eight
    #: transport tools declare, and `register_family` refuses a name under a
    #: family it does not declare -- so the paired and the unpaired surfaces
    #: are alternatives in the code as well as in the house, and a sweep that
    #: put them in one registry would be sweeping a brain that cannot exist.
    #: Both are swept; `ALL_TOOLS` is the union.
    unpaired = ToolRegistry()
    unpaired.register_family("roon", roon_module.build_family(status, "h:9330"))

    with Store.open(tmp_path / "contracts.db") as store:
        _seed_briefing(store)
        registry.register_family("briefing", briefing_module.build_tools(store))
        seams.reset()
        yield World(
            registry=registry, unpaired=unpaired, seams=seams, store=store,
            ctx=ToolContext(store=store, gateway=StubGateway(seams),
                            session_id=SESSION, run_id="run-320"),
        )


def _seed_briefing(store: Any) -> None:
    """One fresh summary row, under the module's OWN key, shape and writer.

    Written through `briefing_module.SUMMARY_KEY` rather than a literal: the
    tool's reader and this fixture's writer share the key as one constant, or
    the fixture is a second speller and `briefing_read` answers "no briefing
    yet" for ever while the arm reads green.
    """
    store.set(
        "state", briefing_module.SUMMARY_KEY,
        {"json": {"for_date": "2026-10-30", "at": _iso_now(), "no_news": False,
                  "stories": ["A thing happened, and he follows it."],
                  "text": "A thing happened."}},
        writer="brain.integrations",
    )


def _iso_now() -> str:
    import datetime

    return datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")


# ==========================================================================
# THE PAYLOAD, BUILT FROM THE SCHEMA
# ==========================================================================

#: **VALUES THE SCHEMA CANNOT EXEMPLIFY, AND NOTHING ELSE.** A required field
#: whose spec carries an `enum` exemplifies itself and is taken from the enum;
#: a field whose spec is `{"type": "string"}` and nothing more does not, and a
#: generic `"x"` is refused by five of the tools below for five different good
#: reasons (a one-letter name is an initial, `'x'` is no zone, `x` is not an
#: `entity_id`, not an http(s) url, ...). So the example comes from here --
#: and `test_EVERY_TABLE_VALUE_SATISFIES_EVERY_SCHEMA_THAT_NAMES_IT` asserts
#: each one against the type, enum, pattern and bounds of every schema that
#: names that field, so this table cannot drift into a value the schema
#: forbids and certify a tool against a payload the model could never send.
VALUES: dict[str, Any] = {
    "zone": "Kitchen",
    "query": "Harvest",
    "entity_id": "light.kitchen",
    "domain": "light",
    "service": "turn_on",
    "name": "Ryan",
    "url": "https://example.invalid/a",
    "who": "Ryan",
    "fact": "he drinks his coffee black",
    "moment": "the first song he asked for",
    "question": "why is steel stronger than iron",
    "do": "ask him what the mic is for",
}

#: A typed example for a required field the schema describes only by type.
#: Reached only when `VALUES` has no entry, and an arm asserts which fields
#: reach it.
BY_TYPE: dict[str, Any] = {
    "string": "x", "integer": 1, "number": 1.0, "boolean": True,
    "array": ["x"], "object": {},
}


def example(field: str, spec: Mapping[str, Any]) -> Any:
    """One required field at its typed example value, from its own spec."""
    if "enum" in spec:
        wanted = VALUES.get(field)
        return wanted if wanted in spec["enum"] else spec["enum"][0]
    if field in VALUES:
        return VALUES[field]
    if spec.get("type") == "integer":
        return int(spec.get("minimum", 1))
    return BY_TYPE[str(spec.get("type"))]


def payload_from_schema(tool, *, drop: str | None = None,
                        extra: Mapping[str, Any] = ()) -> dict[str, Any]:
    """Every required field of `tool`'s own schema at its example value."""
    props = tool.parameters["properties"]
    out = {f: example(f, props[f])
           for f in (tool.parameters.get("required") or ()) if f != drop}
    out.update(dict(extra or {}))
    return out


# ==========================================================================
# THE PROMISES: one row per tool, read beside its schema
# ==========================================================================


@dataclasses.dataclass(frozen=True)
class Promise:
    """What this tool's own description promises the seam beneath it.

    `clause` is the sentence of the tool's `description` (or of the comment
    that sits over its schema) that the row pins, quoted so a reviewer can
    read the row against the schema without opening the executor.

    `writes` is EXACTLY the world-changing seam calls the good payload may
    make, in order and with their arguments -- for a setter, the value it set,
    which is the one place an absolute and a relative disagree. `reads` is the
    seam names it MUST have touched: a reader that touched nothing answered
    out of nowhere and is as broken as one that wrote. `state` is the `state`
    rows the call leaves behind; a `ledger` row of its own is `own_ledger`,
    and the registry's own one-row-per-call (221) is never counted here.
    """

    clause: str
    reads: frozenset[str] = frozenset()
    writes: tuple[tuple, ...] = ()
    state: tuple[str, ...] = ()
    own_ledger: bool = False
    #: Does the schema-built payload SUCCEED, or refuse? A refusal carrying
    #: the tool's own words is a kept contract too, and four rows below are
    #: refusals on purpose -- see each one's `clause`.
    ok: bool = True
    refusal: str = ""
    #: Declared, OPTIONAL fields the tool needs to do its job although its
    #: `required` list does not name them. A non-empty value here is itself a
    #: finding: the schema's `required` is not sufficient for the call.
    extra: Mapping[str, Any] = dataclasses.field(default_factory=dict)
    #: For a tool declared `read_only=False` that changes NOTHING in the
    #: world: the reason, from the code's own words. The registry tells the
    #: model `read_only` means "anything that changes the world waits for a
    #: turn somebody asked for" (`NOT_ON_OWN_TURN`), so a tool held back for
    #: any other reason is a sentence the model reads and cannot act on, and
    #: it is named here rather than left to be discovered twice.
    not_read_only_because: str = ""


PROMISES: dict[str, Promise] = {
    # ---------------------------------------------------------- the core five
    "camera": Promise(
        clause="'one frame on demand ... described by Tier B' -- a look, and "
               "looking is not acting (section 9: 'eyes on demand').",
        reads=frozenset({"camera.http", "gateway.complete"}),
    ),
    "deep_think": Promise(
        clause="'one Tier A call with thinking on' -- it streams through "
               "`stream_turn` and changes nothing in the world; the row of "
               "its own is the thinking's accounting.",
        reads=frozenset({"gateway.stream_turn"}),
        own_ledger=True,
        not_read_only_because=(
            "'It writes nothing, but the inner-voice proposer escalating "
            "every stray thought to a priority-0 thinking call on the voice "
            "tier is exactly what RRRobot's family split prevented' "
            "(`deep_think.py`'s own header). So `read_only=False` here is a "
            "BUDGET, not a world change, and the registry's own refusal "
            "sentence does not describe this one tool."),
    ),
    "enrol_face": Promise(
        clause="NOTHING IS NAMED YET: exactly one attentive unknown becomes a "
               "PROVISIONAL row, never an entity. `state.enrolment.provisional` "
               "is the whole of it.",
        state=("enrolment.provisional",),
        own_ledger=True,
    ),
    "recall_memory": Promise(
        clause="'`query` IS OPTIONAL FOR `day` AND `week` AND REQUIRED FOR "
               "EVERYTHING ELSE, which no `required` list can say' -- so the "
               "schema's empty `required` is deliberate and the executor is "
               "the only reader that can refuse. It READS: no `state` row, "
               "and the one row of its own is 254's search record.",
        own_ledger=True,
        extra={"query": "coffee"},
    ),
    #: 641 (3): its one argument is optional, so the empty payload reads
    #: everything; it writes no `state` row and no ledger row of its own.
    "on_my_mind": Promise(
        clause="'Reads what is on your own mind, in full: the open questions "
               "you are holding, your goals with their last step, and what "
               "you looked into and found ... Read-only.'",
    ),
    #: 447: its schema requires nothing, because it takes a key OR who and
    #: fact; the empty payload is refused in its own words, and nothing moves.
    "forget_fact": Promise(
        clause="'Name it by its key as recall showed it, or by who and the "
               "fact's words.' -- neither given is refused.",
        ok=False,
        refusal="key is required, or who and fact together",
    ),
    "remember_fact": Promise(
        clause="'one keyed `state` row per fact key' under "
               "`fact.<who>.<kind>.<slug>`, the kind defaulting to `state`.",
        #: BRIEF 669: a fact about him is filed to his page as it is written
        #: (`pages.file_fact`), which mints his interest entry and page row.
        #: BRIEF 941: and the page's index row beside it (`pages.write_index`).
        state=("fact.ryan.state.he-drinks-his-coffee-black", "mind.interests",
               "mind.page.ryan", "mind.page_index.ryan"),
        own_ledger=True,
    ),
    #: BRIEF 957: the schema's first `rests_on` is `happened`, which needs a
    #: row; the promise's payload says a guess (kept, marked as one).
    "mark_moment": Promise(
        clause="A moment is a LEDGER row and not a `state` key -- it is an "
               "event in a life, not a fact about one.",
        own_ledger=True,
        extra={"rests_on": "guess"},
    ),
    "note_curiosity": Promise(
        clause="'`curiosity.<slug>`' -- one keyed `state` row, status open.",
        state=("curiosity.why-is-steel-stronger-than-iron",),
        own_ledger=True,
        extra={"rests_on": "guess"},
    ),
    #: 859: his ask to think something over, one item on one row.
    "think_over": Promise(
        clause="'Keep something he asked you to think over' -- one item on "
               "`state.mind.asked`, with its own `asked.opened` ledger row.",
        #: BRIEF 943 (d): and its standing row beside it, by the one writer.
        state=("mind.asked", "mind.standing.asked"),
        own_ledger=True,
    ),
    #: 915: he hands it a project -- 'Only when he hands it to you on this
    #: turn': the sweep's context is no reply to his turn (`his_text` empty),
    #: so the schema's own payload is refused and nothing is minted.
    "start_project": Promise(
        clause="BRIEF 915: 'Only when he hands it to you on this turn' -- the "
               "sweep's context is no reply to his turn (`his_text` empty), so "
               "the schema's own payload is refused and nothing is started.",
        ok=False, refusal="his own turn",
    ),
    "intend": Promise(
        clause="'when one of the listed things happens, do one act' -- one "
               "row in `state.mind.intentions`, written by `intentions.add`, "
               "with its own `add` ledger row. 'Openings only, never a clock "
               "time.'",
        state=("mind.intentions",),
        own_ledger=True,
    ),
    #: 513: one tool, four actions; the schema-built payload is `schedule`.
    "task": Promise(
        clause="'Schedule, change, remove or list a task with a time' -- one "
               "row in `state.mind.intentions` with a `schedule`, written by "
               "`intentions.add`, with its own `add` and `schedule` ledger rows.",
        state=("mind.intentions",),
        own_ledger=True,
        #: BRIEF 678: not the briefing, which is a ritual's switch now.
        extra={"do": "tell him the weather", "repeat": "daily",
               "time": "morning"},
    ),
    "web_fetch": Promise(
        clause="One HTTP GET of the page, read-only. The schema says only "
               "`{'type': 'string'}` and the executor refuses anything that "
               "is not http(s) -- see that arm below.",
        reads=frozenset({"web.http"}),
    ),
    "web_search": Promise(
        clause="'ddgs, no key', read-only: the searcher is called once with "
               "the query and the default `max_results`.",
        reads=frozenset({"web.search"}),
    ),
    # ----------------------------------------------------------------- rest
    "rest": Promise(
        clause="'it ARMS a one-shot doze intent ... the tool does NOT touch W "
               "directly'. `action` defaults to `doze`, so the no-argument "
               "call the schema permits arms a doze.",
        reads=frozenset({"rest.request_doze"}),
        writes=(("rest.request_doze", "doze"),),
    ),
    # ----------------------------------------------------------------- mute
    "mute_microphone": Promise(
        clause="BRIEF 882: 'Only when he asks it of you on this turn' -- the "
               "sweep's context is no reply to his turn (`his_text` empty), so "
               "the schema's own payload is refused and nothing is held.",
        ok=False, refusal="his own turn",
    ),
    # ---------------------------------------------------------------- quiet
    "go_quiet": Promise(
        clause="BRIEF 886: 'Only when he tells you so on this turn' -- the "
               "sweep's context is no reply to his turn (`his_text` empty), so "
               "the schema's own payload is refused and nothing is closed.",
        ok=False, refusal="his own turn",
    ),
    # ----------------------------------------------------------- not_for_me
    "not_for_me": Promise(
        clause="BRIEF 904: 'offered on a reply to a voice turn only' -- the "
               "sweep's context is no reply to his turn (`his_text` empty), so "
               "the schema's own payload is refused and nothing is closed.",
        ok=False, refusal="microphone",
    ),
    # --------------------------------------------------------- home assistant
    "ha_list_areas": Promise(
        clause="'Takes no arguments.' One POST of THIS MODULE's own template; "
               "the model supplies nothing and nothing in the house changes.",
        reads=frozenset({"ha.http"}),
    ),
    "ha_list_entities": Promise(
        clause="'List the devices and sensors ... with their current state' -- "
               "one GET of /api/states, filtered here, nothing written.",
        reads=frozenset({"ha.http"}),
    ),
    "ha_get_state": Promise(
        clause="'Read one entity's current state ... by exact entity_id' -- "
               "one GET of that entity and no other call.",
        reads=frozenset({"ha.http"}),
    ),
    "ha_call_service": Promise(
        clause="'Act on one named device ... The domain, the service and the "
               "entity are all fixed lists' -- exactly one POST of "
               "<domain>/<service> against the named entity.",
        reads=frozenset({"ha.service"}),
        writes=(("ha.service", "light/turn_on", "light.kitchen"),),
    ),
    # ----------------------------------------------------------------- roon
    "roon_zones": Promise(
        clause="'List the music zones and what each is playing.' A listing: "
               "it reads the client's zone subscription and writes nothing.",
        reads=frozenset({"roonapi.zones"}),
    ),
    "roon_now_playing": Promise(
        clause="'What is playing in one zone' -- and since 318 the LEVEL "
               "rides along, read through `get_volume_percent`. Still a read: "
               "no `set_volume_percent`, no `playback_control`.",
        reads=frozenset({"roonapi.zones", "roonapi.get_volume_percent"}),
    ),
    "roon_search": Promise(
        clause="'Search the music library and return what is there WITHOUT "
               "playing it' -- the library here is empty, so the kept "
               "contract is the core's own 'no Tracks heading' refusal with "
               "NO `play_media` behind it.",
        reads=frozenset({"roonapi.zones", "roonapi.browse_browse"}),
        ok=False, refusal="heading",
    ),
    "roon_browse": Promise(
        clause="'it cannot play, queue or change anything' -- the walk "
               "refuses to enter anything whose hint would play, and the "
               "empty top level is an answer and not a fault.",
        reads=frozenset({"roonapi.zones", "roonapi.browse_browse"}),
    ),
    "roon_play": Promise(
        clause="'A path given here PLAYS, it does not list.' The schema "
               "requires only `zone` and the executor requires exactly one of "
               "`key` or `path` -- a cross-field rule the schema does not "
               "carry -- so the schema-built payload is refused before any "
               "call reaches the library. NOTHING IS PLAYED.",
        ok=False, refusal="exactly one of key",
    ),
    "roon_play_music": Promise(
        clause="'it searches, finds the first match and starts it, all in one "
               "go' -- over an empty library that is the heading refusal, and "
               "a refused search PLAYS NOTHING.",
        reads=frozenset({"roonapi.zones", "roonapi.browse_browse"}),
        ok=False, refusal="heading",
    ),
    "roon_transport": Promise(
        clause="'Pause, resume, stop or skip in a zone.' One "
               "`playback_control` against the resolved ZONE id, carrying the "
               "action the schema's enum named.",
        reads=frozenset({"roonapi.zones", "roonapi.playback_control"}),
        writes=(("roonapi.playback_control", "z1", "pause"),),
    ),
    "roon_volume": Promise(
        clause="'Set a zone's volume, 0 to <cap> percent' -- ABSOLUTE. So the "
               "library call is `set_volume_percent(output, percent)`, whose "
               "own docstring is 'Set the volume of an output to a 0-100 "
               "value', and NEVER `change_volume_percent`, 'Change the volume "
               "of an output by a RELATIVE amount'. 318's defect, and the "
               "reason this file drives the adapter over the library.",
        reads=frozenset({"roonapi.zones", "roonapi.set_volume_percent"}),
        writes=(("roonapi.set_volume_percent", "o1", 0),),
    ),
    "roon_status": Promise(
        clause="'It cannot play, pause or change anything yet.' The unpaired "
               "core's one honest affordance: it reads the status object it "
               "was built with and opens no socket at all.",
    ),
    # -------------------------------------------------------------- briefing
    "briefing_read": Promise(
        clause="'Takes no arguments ... the summary's own age is in the "
               "answer'. One `state` row read, nothing fetched: 'the network "
               "is the fetch job's, which is the whole point of the cache'.",
    ),
}


# ==========================================================================
# the driving
# ==========================================================================


@dataclasses.dataclass
class Outcome:
    result: Any
    error: str | None
    log: tuple[tuple, ...]
    writes: tuple[tuple, ...]
    state: tuple[str, ...]
    ledger: int


async def drive(world: World, name: str, payload: Mapping[str, Any]) -> Outcome:
    """One call through the registry, with the seam and the store read around it."""
    world.seams.reset()
    before = {r["key"] for r in world.store.query("state")}
    rows = len(world.store.query("ledger"))
    result = await world.registry_for(name).execute(name, json.dumps(dict(payload)),
                                                    world.ctx)
    after = {r["key"] for r in world.store.query("state")}
    return Outcome(
        result=result.result, error=result.error,
        log=tuple(world.seams.log), writes=tuple(world.seams.writes),
        state=tuple(sorted(after - before)),
        #: The registry writes one `ledger` row per call that named a real
        #: tool (221), so this is the tool's OWN rows and the baseline is 1.
        ledger=len(world.store.query("ledger")) - rows - 1,
    )


def refused_in_its_own_words(out: Outcome, name: str) -> str:
    """The tool's own refusal text, asserting it is not an exception's.

    **THE DISCRIMINATION THE BRIEF TURNS ON.** `ToolRegistry.execute` never
    raises, so an executor that blew up and an executor that refused both come
    back as a result -- and `_error_class` is the registry's own reader for
    telling them apart: a `"ClassName: message"` body is an exception that
    reached the model wearing a refusal's clothes. A row of this sweep that
    accepted one would be certifying the `_refusal`-shaped fault 221 wrote
    `_body_refusal` for.
    """
    body = out.result
    assert out.error is None or _error_class(out.error) == "", (
        f"{name} answered with an EXCEPTION, not a refusal: {out.error!r}")
    assert isinstance(body, Mapping), f"{name} answered {body!r}, not an object"
    text = str(body.get("error") or "")
    assert text or body.get("reason"), f"{name} refused with no words: {body!r}"
    #: **A DECLARED SLUG IS THE TOOL'S OWN WORD, AND `reason` IS WHERE IT
    #: LIVES.** The Roon family deliberately carries the exception's CLASS in
    #: `error` and its own machine-readable refusal in `reason`
    #: (`roon._refusal`, and `test_roon_adapter_against_the_library.py`'s
    #: `..._CARRIES_A_DECLARED_SLUG`), so `"HeadingMissingError: ..."` is a
    #: kept contract and not a leak. A body with NEITHER a slug nor a
    #: non-exception message is the leak, and that is what this refuses.
    slug = str(body.get("reason") or "")
    if slug:
        assert re.match(rk.TOOL_CALL_REASON_RE, slug), (
            f"{name}'s refusal reason {slug!r} is prose, not a declared slug")
        return text or slug
    assert _error_class(text) == "", (
        f"{name} let an exception reach the model as its refusal, with no "
        f"declared reason beside it: {text!r}")
    return text


NAMES = sorted(PROMISES)


# ==========================================================================
# arm 1: the registry IS the list
# ==========================================================================


async def test_THE_REGISTRY_IS_THE_LIST_AND_NO_TOOL_IS_SWEPT_BY_OMISSION(world, capsys):
    """Every registered tool, and the count, printed.

    **A TOOL WITH NO ROW IN `PROMISES` FAILS BY NAME**, so a family registered
    tomorrow cannot arrive unverified; a row naming no registered tool fails
    too, so a withdrawn tool cannot leave its row behind to be read as cover.
    """
    registered = sorted(set(world.registry.names()) | set(world.unpaired.names()))
    assert registered, "the registry is empty: this whole file would be a decoration"
    with capsys.disabled():
        print(f"\n320: {len(registered)} registered tools swept: "
              f"{', '.join(registered)}")
    assert registered == NAMES, (
        f"unverified (registered, no PROMISES row): "
        f"{sorted(set(registered) - set(NAMES))}; "
        f"stale (a row for nothing registered): "
        f"{sorted(set(NAMES) - set(registered))}")


async def test_EVERY_SCHEMA_IS_CLOSED_AND_EVERY_PROPERTY_IS_TYPED(world):
    """The precondition of the whole sweep, and of the registry's own gate.

    A schema that does not close cannot be enforced, and a property with no
    `type` cannot be exemplified -- so the payload built below would be built
    from a guess.
    """
    for name in NAMES:
        schema = world.tool(name).parameters
        assert schema.get("type") == "object", name
        assert schema.get("additionalProperties") is False, (
            f"{name}'s schema is OPEN: nothing can refuse an argument it "
            f"never declared")
        for prop, spec in (schema.get("properties") or {}).items():
            assert "type" in spec, f"{name}.{prop} has no type"


async def test_EVERY_TABLE_VALUE_SATISFIES_EVERY_SCHEMA_THAT_NAMES_IT(world):
    """`VALUES` cannot drift into a payload the model could never send.

    Checked against the type, the enum, the pattern and the bounds of every
    schema that names the field. Without this the table would be free to
    certify a tool against an argument its own schema forbids, which is the
    sweep agreeing with itself.
    """
    seen: set[str] = set()
    for name in NAMES:
        for field, spec in (world.tool(name).parameters.get("properties") or {}).items():
            if field not in VALUES:
                continue
            seen.add(field)
            value = VALUES[field]
            kind = spec.get("type")
            assert kind != "integer" or isinstance(value, int), f"{name}.{field}"
            assert kind != "string" or isinstance(value, str), f"{name}.{field}"
            if "enum" in spec:
                assert value in spec["enum"], f"{name}.{field}={value!r}"
            if "pattern" in spec:
                assert re.match(spec["pattern"], str(value)), f"{name}.{field}"
            if "minimum" in spec:
                assert value >= spec["minimum"], f"{name}.{field}"
            if "maximum" in spec:
                assert value <= spec["maximum"], f"{name}.{field}"
    assert seen == set(VALUES), (
        f"VALUES names fields no schema has: {sorted(set(VALUES) - seen)}")


# ==========================================================================
# arm (a): the schema's own payload is accepted, and the seam sees what the
# description promised
# ==========================================================================


@pytest.mark.parametrize("name", NAMES)
async def test_THE_SCHEMAS_OWN_PAYLOAD_IS_ACCEPTED_AND_THE_SEAM_SEES_THE_PROMISE(
    world, name
):
    promise = PROMISES[name]
    out = await drive(world, name,
                      payload_from_schema(world.tool(name), extra=promise.extra))

    assert out.error is None, f"{name} raised into the registry: {out.error!r}"
    body = out.result
    assert isinstance(body, Mapping), f"{name} answered {body!r}, not an object"
    if promise.ok:
        assert body.get("ok") is True, f"{name} refused its own schema: {body!r}"
    else:
        text = refused_in_its_own_words(out, name)
        assert promise.refusal in text, (
            f"{name} refused, but not for the reason its row names: {text!r}")

    assert out.writes == promise.writes, (
        f"{name} wrote {out.writes}, its row promises {promise.writes}")
    assert promise.reads <= {c[0] for c in out.log}, (
        f"{name} touched {sorted({c[0] for c in out.log})}, its row requires "
        f"{sorted(promise.reads)}")
    assert out.state == promise.state, (
        f"{name} left {out.state} in `state`, its row promises {promise.state}")
    assert bool(out.ledger) == promise.own_ledger, (
        f"{name} wrote {out.ledger} ledger row(s) of its own, its row says "
        f"{promise.own_ledger}")


@pytest.mark.parametrize("name", NAMES)
async def test_A_READER_WRITES_NOTHING_AND_A_SETTER_IS_DECLARED_ONE(world, name):
    """`Tool.read_only` and the row's `writes` are one statement, twice.

    The registry's read-only wall is the only thing standing between a turn
    the robot started itself and a tool that changes the world (task 177), and
    it reads `Tool.read_only` -- a flag somebody set by hand. This is the
    reading that says the flag is true.
    """
    promise = PROMISES[name]
    tool = world.tool(name)
    wrote = bool(promise.writes or promise.state or promise.own_ledger)
    if tool.read_only:
        assert not (promise.writes or promise.state), (
            f"{name} is declared read_only and its row writes "
            f"{promise.writes or promise.state}")
    else:
        assert wrote or not promise.ok or promise.not_read_only_because, (
            f"{name} is declared NOT read_only but its row changes nothing "
            f"and succeeds, and names no other reason: either the flag is "
            f"wrong or the promise is")


# ==========================================================================
# arm (b): the two malformed payloads
# ==========================================================================


@pytest.mark.parametrize("name", NAMES)
async def test_A_KEY_THE_SCHEMA_FORBIDS_IS_REFUSED_AND_NOTHING_HAPPENS(world, name):
    """`additionalProperties: False` is a promise to REFUSE, not to ignore.

    **WHY REFUSE AND NOT IGNORE.** An ignored argument is a silently wrong
    answer: `roon_volume(zone, percent, mute=true)` reports success having
    muted nothing, and the model has no way to learn it. That is the
    `search_input` fault family -- a request a core IGNORES is worse than one
    it rejects -- and the memory family already drew this line in its own
    executors (`memory._unknown`). 320 moves it to `ToolRegistry.execute`,
    which is the one place that reads every schema and runs before every
    executor, so the closed schema means the same thing for all of them.
    """
    promise = PROMISES[name]
    payload = payload_from_schema(world.tool(name), extra=promise.extra)
    out = await drive(world, name, {**payload, "no_such_argument": 1})

    text = refused_in_its_own_words(out, name)
    assert "no_such_argument" in text, (
        f"{name} was refused, but its words do not name the key the model "
        f"must drop: {text!r}")
    assert out.writes == (), f"{name} acted on a malformed call: {out.writes}"
    assert out.state == (), f"{name} wrote {out.state} on a malformed call"


@pytest.mark.parametrize("name", NAMES)
async def test_A_MISSING_REQUIRED_KEY_IS_REFUSED_IN_THE_TOOLS_OWN_WORDS(world, name):
    """A payload one required field short, answered and never raised.

    **REQUIREDNESS STAYS WITH THE EXECUTOR AND THE UNKNOWN KEY DOES NOT**, and
    that asymmetry is a decision. Each executor's own refusal names what it
    wanted and often what was available -- "no zone given; the zones are
    Kitchen", "entity_id must look like 'light.kitchen'" -- which a generic
    "required key missing" would replace with less. An unknown key has no such
    answer to give: no executor can say anything better than the schema
    already says, and 19 of the 24 said nothing at all.

    A tool whose schema requires nothing is asserted to require nothing rather
    than skipped, so the N/A is a reading and not an omission.
    """
    promise = PROMISES[name]
    tool = world.tool(name)
    required = list(tool.parameters.get("required") or ())
    if not required:
        assert not tool.parameters.get("required"), name
        return
    short = payload_from_schema(tool, drop=required[0], extra=promise.extra)
    short.pop(required[0], None)
    out = await drive(world, name, short)

    refused_in_its_own_words(out, name)
    assert out.result.get("ok") is False, (
        f"{name} accepted a payload missing its required {required[0]!r}")
    assert out.writes == (), f"{name} acted without {required[0]!r}: {out.writes}"
    assert out.state == (), f"{name} wrote {out.state} without {required[0]!r}"


# ==========================================================================
# THE INSTRUMENT, SEEN TO FAIL: 318's defect replayed under this sweep
# ==========================================================================


class PreFixAdapter(roon_module.RoonAdapter):
    """`RoonAdapter.volume` EXACTLY as it stood before 318 (`219de973d`).

    One line, and it is the line: `change_volume_percent` where the schema,
    the comment over `VOLUME_CAP_KEY` and the tool's own description all said
    an absolute set. Kept as a subclass of the REAL adapter so everything
    above and below the defect is the shipping code.
    """

    def volume(self, zone: str, percent: int) -> bool:
        api = self.connect()
        output = self._output_id(api, zone)
        return bool(api.change_volume_percent(output, percent)) if output else False


async def test_THE_LIBRARYS_OWN_WORDS_ARE_WHERE_ABSOLUTE_AND_RELATIVE_COME_FROM():
    """Read off the INSTALLED `roonapi`, not off our belief about it.

    The whole 318 finding is a disagreement about which of two library methods
    a tool's description names, so the arm that pins it reads the library's own
    docstrings in the same call rather than quoting them from a brief. If a
    future `roonapi` renamed or re-scaled either of these, this fails here
    instead of silently re-opening the defect.
    """
    absolute = inspect.getdoc(RoonApi.set_volume_percent) or ""
    relative = inspect.getdoc(RoonApi.change_volume_percent) or ""
    assert "Set the volume of an output to a 0-100 value" in absolute
    assert "by a relative amount" in relative.lower()
    assert list(inspect.signature(RoonApi.set_volume_percent).parameters)[1:] == [
        "output_id", "absolute_value"]
    assert list(inspect.signature(RoonApi.change_volume_percent).parameters)[1:] == [
        "output_id", "relative_value"]


async def test_THE_SWEEP_REFUSES_318s_DEFECT_REPLAYED_UNDER_IT(world):
    """**THE SWEEP WOULD HAVE CAUGHT IT, AND THIS IS THE PROOF.**

    `tests/rules/test_roon_transport.py` drives `roon_volume` twice and was
    green through the whole of the defect's life, because its `FakeAdapter`
    records `("volume", zone, percent)` and that tuple is identical either
    side of the fix: the defect lived one level BELOW that double. So the arm
    that proves this file is an instrument and not a decoration is this one --
    the pre-318 adapter under the same registry, the same schema-built
    payload, and `PROMISES["roon_volume"].writes` refusing the result.
    """
    seams = Seams()
    adapter = PreFixAdapter("h", 9330, "t", api=GeneratedRoonApi(seams))
    registry = ToolRegistry()
    registry.register_family("roon", roon_module.build_transport(
        IntegrationStatus(name="roon"), "h:9330", adapter,
        volume_cap=roon_module.VOLUME_CAP_DEFAULT))

    tool = registry.get("roon_volume")
    payload = payload_from_schema(tool)
    result = await registry.execute("roon_volume", json.dumps(payload), world.ctx)

    #: THE DEFECT IS INVISIBLE FROM ABOVE. The tool answers exactly what the
    #: fixed one answers -- which is why nothing above the adapter could ever
    #: have found it.
    assert result.error is None
    assert result.result == {"ok": True, "zone": "Kitchen",
                            "percent": payload["percent"]}

    #: AND VISIBLE AT THE LIBRARY SEAM, where this sweep looks.
    promised = PROMISES["roon_volume"].writes
    assert tuple(seams.writes) != promised, (
        "the replay recorded the promised absolute call: the instrument "
        "cannot fail, so its green tells nobody anything")
    assert tuple(seams.writes) == (
        ("roonapi.change_volume_percent", "o1", payload["percent"]),)


# ==========================================================================
# THE GENERALISATION: a tool is verified no deeper than its stub sits
# ==========================================================================

def _library_names_the_adapter_reaches() -> frozenset[str]:
    """Every `roonapi` member `RoonAdapter` touches, by an AST WALK.

    **A GREP WAS WRONG HERE AND SAID SO ON THE FIRST RUN.** `api.search_media`
    appears in this class's source -- in 221's comment recording that the name
    does not exist on the installed library -- so a regex over the text
    reported the adapter calling a method it deliberately no longer calls. The
    walk sees expressions and never prose, which is the difference between
    enumerating call sites and enumerating the places a name is spelled.

    THREE spellings of the reach are collected, and each was found by this
    arm being wrong about the one before it:

    * `api.playback_control(...)`, a call;
    * `api.zones`, an ATTRIBUTE -- a sweep that counted only calls would miss
      the zone listing entirely, which is the whole of two tools and every
      zone resolution in the family;
    * `getattr(api, "stop", None)`, which `close` uses on purpose (292: a
      client with no `stop()` is logged rather than raised) and which no walk
      over attribute nodes can see. A literal name inside `getattr` is a call
      site; it is just one the AST spells differently.
    """
    import ast

    tree = ast.parse(inspect.getsource(roon_module.RoonAdapter).lstrip())
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        base = node.value
        #: `api.<name>` and `self.connect().<name>`: the two spellings the
        #: class uses for its one client.
        if isinstance(base, ast.Name) and base.id == "api":
            found.add(node.attr)
        elif (isinstance(base, ast.Call) and isinstance(base.func, ast.Attribute)
              and base.func.attr == "connect"):
            found.add(node.attr)
    for node in ast.walk(tree):
        #: `getattr(x, "<literal>")`: a reach the attribute walk cannot see.
        #: Filtered to names the installed library HAS, so an unrelated
        #: `getattr(row, "get")` does not arrive as a library call.
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "getattr" and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and node.args[1].value in ROONAPI_SURFACE):
            found.add(str(node.args[1].value))
    return frozenset(found)


#: **EVERY `roonapi` NAME `RoonAdapter` REACHES.** Derived, not listed: a
#: library call added tomorrow appears here on its own and fails the arm below
#: by name, which is the only way this table can stay true of a module of
#: three thousand lines.
ADAPTER_LIBRARY_CALLS = _library_names_the_adapter_reaches()

#: Where each of those calls is driven against a double GENERATED from the
#: installed `RoonApi` -- `"here"` for this sweep, the file name for another.
#: **THIS IS THE SHAPE OF 318's DEFECT STATED AS A GAP RATHER THAN AS AN
#: INCIDENT**: `roon_volume` was driven (twice) at the tool level and never at
#: all at the library level, and the two readings were never compared.
LIBRARY_SEAM: dict[str, str] = {
    "zones": "here (roon_zones, roon_now_playing, and every zone resolution)",
    "playback_control": "here (roon_transport)",
    "set_volume_percent": "here (roon_volume -- 318's defect)",
    "get_volume_percent": "here (roon_now_playing's level, 318)",
    "browse_browse": "here (roon_browse, roon_search, roon_play_music) and "
                     "test_roon_adapter_against_the_library.py",
    "browse_load": "here and test_roon_adapter_against_the_library.py",
    "play_media": "test_roon_adapter_against_the_library.py "
                  "(play_path_IS_THE_ONLY_ROUTE_TO_play_media)",
    "stop": "NOT DRIVEN against the library. `RoonAdapter.close` calls it on "
            "the client it owns; 292's arms drive `close` over a hand-written "
            "stop, so what is unverified is one call on the teardown path and "
            "not a tool's contract. Named here so it is a declared gap.",
    "ready": "test_510_the_robot_knows_when_music_is_playing.py (the bounded "
             "registration wait, over the double whose names are checked "
             "against the installed RoonApi)",
    "register_state_callback": "test_510_the_robot_knows_when_music_is_playing.py "
                               "(a zone change is heard as it happens)",
}


async def test_EVERY_LIBRARY_CALL_THE_ADAPTER_MAKES_IS_DRIVEN_OR_DECLARED():
    """A tool is verified no deeper than the stub beneath it sits.

    318's defect was not an untested tool: `roon_volume` had two arms. It was
    an untested LEVEL -- the one call into `roonapi` that the tool's whole
    meaning rested on, under a hand-written double of our own class. So the
    reading that generalises it is per library call, not per tool, and a new
    `api.<something>` in the adapter fails here until somebody says where it
    is driven.
    """
    assert ADAPTER_LIBRARY_CALLS <= ROONAPI_SURFACE, (
        f"the adapter calls names the installed RoonApi does not have: "
        f"{sorted(ADAPTER_LIBRARY_CALLS - ROONAPI_SURFACE)}")
    assert ADAPTER_LIBRARY_CALLS == set(LIBRARY_SEAM), (
        f"undeclared (the adapter calls it, nobody says where it is driven): "
        f"{sorted(ADAPTER_LIBRARY_CALLS - set(LIBRARY_SEAM))}; "
        f"stale (declared, no longer called): "
        f"{sorted(set(LIBRARY_SEAM) - ADAPTER_LIBRARY_CALLS)}")


async def test_THE_SWEEP_REACHES_EVERY_LIBRARY_CALL_IT_CLAIMS_TO(world):
    """The `"here"` half of `LIBRARY_SEAM`, asserted by driving it.

    A table saying where a call is covered is a claim; this is the reading.
    Every roon tool is driven once over the generated double and the union of
    what the double saw must contain every name the table credits to this file.
    """
    claimed = {n for n, where in LIBRARY_SEAM.items() if where.startswith("here")}
    reached: set[str] = set()
    for name in NAMES:
        if not name.startswith("roon"):
            continue
        out = await drive(world, name,
                          payload_from_schema(world.tool(name),
                                              extra=PROMISES[name].extra))
        reached |= {c[0].removeprefix("roonapi.") for c in out.log}
    assert claimed <= reached, (
        f"the table credits this file with library calls it never made: "
        f"{sorted(claimed - reached)}")


# ==========================================================================
# the two other places a schema and its executor do not say the same thing
# ==========================================================================


async def test_THE_TWO_ENUMS_OF_ha_call_service_CROSS_INTO_COMBINATIONS_IT_REFUSES(
    world
):
    """A schema WIDER than its implementation, and deliberately so.

    `domain` and `service` are two independent enums, so the schema admits
    10 x 15 pairs where `ALLOWED_SERVICES` admits a fraction of them -- the
    cross-field rule lives only in the executor. The schema-derived payload
    (first enum value of each) is one of the forbidden pairs, which is how
    this sweep found it.

    **THE SCHEMA IS NOT THE DEFECT HERE AND IS NOT CHANGED.** JSON Schema
    could carry it as a `oneOf` per domain, at the cost of a function
    definition ten branches long at the HEAD of every chat template -- the
    prefix the robot's whole latency rests on (task 177). The executor's
    refusal names the services that domain does accept, which is everything
    the model needs to fix the call in one turn, and nothing in the house
    moved: this arm asserts BOTH.
    """
    out = await drive(world, "ha_call_service",
                      {"domain": "climate", "service": "close_cover",
                       "entity_id": "light.kitchen"})
    text = refused_in_its_own_words(out, "ha_call_service")
    assert "climate accepts" in text and "close_cover" in text
    assert out.writes == (), "a forbidden pair reached the house"


async def test_web_fetchs_SCHEMA_IS_SILENT_WHERE_ITS_EXECUTOR_IS_STRICT(world):
    """`{"type": "string"}` for a field that must be an http(s) URL.

    Found by building the payload from the schema: a bare `"x"` satisfies the
    schema and the executor refuses it. **THE SCHEMA IS THE THINNER OF THE TWO
    AND IT IS LEFT THIN ON PURPOSE**, because the model is not the reader that
    would be helped by a regex: a `pattern` in a function definition is a
    constraint the provider's own grammar enforces silently, and a call it
    silently could not make is a turn with no explanation in it, where the
    refusal below is one sentence the model can act on. The arm exists so the
    gap is a recorded decision and not an oversight waiting to be re-found.
    """
    out = await drive(world, "web_fetch", {"url": "x"})
    assert refused_in_its_own_words(out, "web_fetch") == "url must be http(s)"
    assert out.log == (), "a non-http url still opened a connection"


# ==========================================================================
# 317's DEFERRED QUESTION, DECIDED HERE: episodic.recall's corpus
# ==========================================================================
#
# 317 wired `episodic.recall` -- s6's "PRIMARY autobiographical recall path",
# ported and never called until then -- and found its `vivid` leg scoring an
# archived day's `summary` alone where the L1 leg above it scored the summary
# AND the beats. It recorded the disagreement in both docstrings, its commit
# and audit row 7.4, and deferred the decision to this brief because widening
# the scored corpus reranks every `day` answer.
#
# **DECIDED: THE IMPLEMENTATION WAS THE DEFECT.** The reasoning is in
# `mind.episodic.recall`'s own docstring and turns on one fact -- the 21-day
# prune MOVES a day, it does not summarise it (`apply_consolidation` ends
# `vivid.append(dict(episode))`) -- so the two legs were two spellings of one
# corpus, and the days the disagreement lost were exactly the memorable ones,
# because a day is archived BECAUSE it was vivid. `episode_text` is now the one
# speller. The arms below are the two halves: what the fix recovers, and what
# 317 was right to worry about, bounded.


def _seed_episodic(store, *, live, archived):
    from mind import episodic

    episodic.save(store, {"episodes": list(live), "threads": {}})
    episodic.save_archive(store, {"chapters": [], "vivid_days": list(archived)})


def _a_day(date: str, *, summary: str, beats: tuple[str, ...], salience: float):
    return {"date": date, "summary": summary, "beats": list(beats),
            "salience": salience, "threads": []}


async def test_A_VIVID_DAYS_BEATS_SURVIVE_THE_PRUNE_THAT_ARCHIVED_IT(world):
    """317's finding, as the behaviour it cost. **Red on the pre-320 code.**

    One day, held in L1 and in the archive, carrying a word that is in its
    BEATS and not in its summary. Before this landing the L1 copy answered and
    the archived copy did not -- and the archived copy is the one that
    survives, because L1 is pruned at 21 days and the archive is what is left.
    """
    from mind import episodic

    day = _a_day("2026-09-07", summary="a long walk by the water",
                 beats=("he taught me the word pelican",), salience=0.9)
    _seed_episodic(world.store, live=[day], archived=[dict(day)])

    hits = episodic.recall(world.store, "pelican")
    kinds = sorted(h["kind"] for h in hits)
    assert kinds == ["day", "vivid"], (
        f"the archived copy of a day whose BEATS carry the word is not "
        f"findable: {hits!r}")
    for hit in hits:
        assert "pelican" in hit["text"]


async def test_WIDENING_THE_CORPUS_CANNOT_LOSE_A_DAY_THAT_WAS_FINDABLE(world):
    """The bound on 317's worry, asserted rather than argued.

    `consider` keeps a hit `if overlap` and scores `len(words & terms)`, so
    adding text to a day's corpus is monotone: the overlap of every day
    findable before is at least what it was. This seeds a day whose only match
    is in its SUMMARY, beside one whose match is in its beats, and asserts the
    summary-only day is still returned -- the rerank moves order, never
    membership.
    """
    from mind import episodic

    summary_only = _a_day("2026-09-08", summary="the kingfisher on the post",
                          beats=("nothing to do with birds",), salience=0.1)
    beats_only = _a_day("2026-09-09", summary="an ordinary afternoon",
                        beats=("a kingfisher went past the window",), salience=0.9)
    _seed_episodic(world.store, live=[],
                   archived=[dict(summary_only), dict(beats_only)])

    hits = episodic.recall(world.store, "kingfisher")
    assert {h["key"] for h in hits} == {"2026-09-08", "2026-09-09"}
    #: And the order is the metric's: the salient day whose beats match now
    #: outranks the faint one whose summary does. That IS the rerank 317
    #: named, in the direction of the better match.
    assert [h["key"] for h in hits] == ["2026-09-09", "2026-09-08"]


async def test_THE_TWO_DAY_LEGS_HAVE_EXACTLY_ONE_SPELLER_OF_THEIR_CORPUS():
    """So they cannot drift apart again, which is how this one got in.

    Read off `recall`'s source: both `consider("day", ...)` and
    `consider("vivid", ...)` pass `episode_text(episode)` and nothing else. A
    future hand that inlines either one fails here.
    """
    from mind import episodic

    source = inspect.getsource(episodic.recall)
    for kind in ("day", "vivid"):
        assert f'consider("{kind}", str(episode.get("date")), episode_text(episode),' \
            in source, f"the {kind} leg no longer scores over episode_text"
    assert source.count("episode_text(episode)") == 2
    assert 'episode.get("summary")' not in source, (
        "`recall` spells a day's corpus itself again; `episode_text` is the "
        "one speller (320)")
