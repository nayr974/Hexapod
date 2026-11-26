"""web: `web_fetch` and `web_search`, with the caps re-derived.

Task 12 Part C.4 and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 7 and T8. The port
note is "carry, both" with three re-derivations, and each has a test here: the search
timeout that RRRobot does not have, the caps (12,000 -> 4,000 characters,
3 MB -> 2 MB), and the stale `web_search` description. The content-type
refusal is new rather than re-derived and is tested as such.

Offline: HTTP is an `httpx.MockTransport` and ddgs is a callable double. The
live pair is `bench/12/partC/web_live.py` and
`bench/12/partC/03-web-live.txt`.
"""

from __future__ import annotations

import dataclasses

import httpx
import pytest
from brain.tools import ToolContext, ToolRegistry
from brain.tools import web as web_tool
from brain.tools.config import ToolsConfig

pytestmark = pytest.mark.asyncio


def config(**overrides) -> ToolsConfig:
    return dataclasses.replace(ToolsConfig.from_env({}), **overrides)


def built(handler=None, search=None, **overrides) -> dict:
    transport = httpx.MockTransport(handler) if handler is not None else None
    tools = web_tool.build(config(**overrides), transport=transport, search=search)
    return {tool.name: tool for tool in tools}


def ok(body: bytes, content_type: str = "text/html; charset=utf-8", status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, content=body, headers={"content-type": content_type})

    return handler


async def fetch(handler, url="https://example.com/", **overrides):
    return await built(handler, **overrides)["web_fetch"].executor({"url": url}, ToolContext())


async def search(arguments, searcher, **overrides):
    return await built(None, search=searcher, **overrides)["web_search"].executor(
        arguments, ToolContext()
    )


# --------------------------------------------------------------------------
# shape
# --------------------------------------------------------------------------


async def test_both_tools_are_read_only_and_in_the_web_family():
    tools = built(ok(b"<p>hi</p>"))
    assert sorted(tools) == ["web_fetch", "web_search"]
    for tool in tools.values():
        assert tool.family == "web"
        assert tool.read_only is True
        assert tool.parameters["additionalProperties"] is False


async def test_the_stale_web_search_description_is_gone():
    """`docs/rules/archive/tools-rrrobot-2026-09-06.md` T8: it said "unavailable ... until a
    provider is configured" long after ddgs was wired. A stale description is a lie."""
    description = built(ok(b""))["web_search"].description
    assert "unavailable" not in description.lower()
    assert "until a provider is configured" not in description


async def test_both_web_tools_are_announced_before_they_run():
    """Task 12, closing addition 3: "any tool whose expected time exceeds one
    second (camera, deep_think, web) gets the spoken placeholder from the
    rules before it runs".

    `prompts/TOOLS.md` names `web_search` and `web_fetch` in exactly that
    list, and the two lines are its own two examples -- one each, so the robot
    does not say the same words for a search and for a fetch.
    """
    from brain.tools import SLOW_TOOL_S

    tools = built(ok(b""))
    for tool in tools.values():
        assert tool.expected_s > SLOW_TOOL_S, tool.name
        assert tool.announced is True, tool.name
    assert tools["web_fetch"].spoken_placeholder == "Give me a sec."
    assert tools["web_search"].spoken_placeholder == "One moment, checking."
    assert (tools["web_fetch"].spoken_placeholder
            != tools["web_search"].spoken_placeholder)


async def test_both_tools_show_up_on_the_read_only_surface():
    registry = ToolRegistry()
    registry.register_family("web", list(built(ok(b"")).values()))
    names = [s["function"]["name"] for s in registry.specs(read_only=True)]
    assert names == ["web_fetch", "web_search"]


async def test_ddgs_imports_and_needs_no_key():
    """Part A's answer to Part C.4's question, asserted rather than quoted.

    The package's only environment variable is `DDGS_PROXY`; nothing here
    reads a credential, and `uv sync` installed it with none.
    """
    import inspect

    import ddgs.ddgs
    from ddgs import DDGS

    assert DDGS is not None
    source = inspect.getsource(ddgs.ddgs)
    assert "api_key" not in source
    assert "api_secret" not in source
    assert "DDGS_PROXY" in source  # the one variable it reads


# --------------------------------------------------------------------------
# web_fetch
# --------------------------------------------------------------------------


async def test_html_becomes_readable_text():
    body = (
        b"<html><head><title>T</title><style>p{color:red}</style>"
        b"<script>var x = 1 < 2;</script></head>"
        b"<body><!-- hidden --><h1>Heading</h1><p>First &amp; second.</p>"
        b"<ul><li>one</li><li>two</li></ul></body></html>"
    )
    result = await fetch(ok(body))
    assert result["ok"] is True
    assert result["status"] == 200
    assert "Heading" in result["text"]
    assert "First & second." in result["text"]
    assert "color:red" not in result["text"]
    assert "var x" not in result["text"]
    assert "hidden" not in result["text"]
    # A block end is a newline, so a list is not one run-on line.
    assert "one" in result["text"].split("\n") or "one\ntwo" in result["text"]


async def test_plain_text_and_json_pass_through_unsqueezed():
    result = await fetch(ok(b'{"a": "<b>"}', "application/json"))
    assert result["ok"] is True
    assert result["text"] == '{"a": "<b>"}'


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("ftp://example.com/x", "url must be http(s)"),
        ("file:///etc/passwd", "url must be http(s)"),
        ("javascript:alert(1)", "url must be http(s)"),
        ("http://", "url has no host"),
    ],
)
async def test_a_url_that_is_not_http_is_refused_before_any_request(url, expected):
    called = []

    def handler(request):
        called.append(request)
        return httpx.Response(200, content=b"")

    result = await fetch(handler, url=url)
    assert result["ok"] is False
    assert result["error"] == expected
    assert called == []


async def test_an_empty_url_is_a_result():
    result = await built(ok(b""))["web_fetch"].executor({}, ToolContext())
    assert result == {"ok": False, "error": "url is required"}


@pytest.mark.parametrize("status", [404, 410, 500, 503])
async def test_an_http_error_is_a_result_naming_the_code(status):
    result = await fetch(ok(b"nope", status=status))
    assert result["ok"] is False
    assert result["status"] == status
    assert f"HTTP {status}" in result["error"]


@pytest.mark.parametrize(
    "content_type",
    ["image/jpeg", "application/pdf", "video/mp4", "application/octet-stream"],
)
async def test_a_non_text_content_type_is_refused(content_type):
    """New here: RRRobot runs its two regexes over a PDF and hands the model
    mojibake to reason about."""
    result = await fetch(ok(b"\x00\x01\x02", content_type))
    assert result["ok"] is False
    assert "not text" in result["error"]
    assert content_type in result["error"]


async def test_a_missing_content_type_is_treated_as_text():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"plain words", headers={})

    result = await fetch(handler)
    assert result["ok"] is True
    assert "plain words" in result["text"]


async def test_the_text_cap_truncates_and_says_so():
    result = await fetch(ok(b"<p>" + b"word " * 5000 + b"</p>"), web_max_text=200)
    assert result["ok"] is True
    assert len(result["text"]) == 200
    assert result["truncated"] is True


async def test_the_byte_cap_stops_the_stream():
    """`web.py:45`: "stream + cap so a large/redirecting URL can't OOM"."""
    result = await fetch(ok(b"a" * 100_000, "text/plain"), web_max_bytes=1000)
    assert result["ok"] is True
    assert result["truncated"] is True
    assert len(result["text"]) <= 1000


async def test_the_caps_are_smaller_than_rrrobots():
    """The re-derivation `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 7 asks for."""
    cfg = config()
    assert cfg.web_max_text < 12_000
    assert cfg.web_max_bytes < 3_000_000


async def test_a_transport_failure_is_a_result():
    def handler(request):
        raise httpx.ConnectError("no route to host")

    result = await fetch(handler)
    assert result["ok"] is False
    assert "fetch failed" in result["error"]
    assert "no route to host" in result["error"]


async def test_redirects_are_followed_to_the_cap():
    hops = []

    def handler(request: httpx.Request) -> httpx.Response:
        hops.append(str(request.url))
        if len(hops) < 3:
            return httpx.Response(302, headers={"location": f"https://example.com/{len(hops)}"})
        return httpx.Response(
            200, content=b"arrived", headers={"content-type": "text/plain"}
        )

    result = await fetch(handler)
    assert result["ok"] is True
    assert result["text"] == "arrived"
    assert len(hops) == 3


# --------------------------------------------------------------------------
# web_search
# --------------------------------------------------------------------------


def hits(n: int = 3):
    return [
        {"title": f"Title {i}", "body": f"Body {i}", "href": f"https://e/{i}"} for i in range(n)
    ]


async def test_a_search_returns_the_carried_line_format():
    """`web.py:80-83`: `- title: body [href]`, under BRIEF 645's guard: the
    lines are the carried format, after one line saying what they are."""
    seen = {}

    def searcher(query, *, max_results, timeout_s, route=None):
        seen.update(query=query, max_results=max_results, timeout_s=timeout_s)
        return hits(2)

    result = await search({"query": "  reachy mini  "}, searcher)
    assert result["ok"] is True
    assert result["count"] == 2
    assert result["text"] == (
        web_tool.search_head("reachy mini")
        + "\n- Title 0: Body 0 [https://e/0]\n- Title 1: Body 1 [https://e/1]"
    )
    assert seen["query"] == "reachy mini"
    assert seen["max_results"] == 5
    #: BRIEF 608: the first route is handed what is left of the one budget.
    assert seen["timeout_s"] == pytest.approx(config().web_search_timeout_s, abs=0.5)


async def test_the_search_timeout_is_a_knob_and_reaches_ddgs():
    """`docs/rules/archive/tools-rrrobot-2026-09-06.md` T3: RRRobot's `web_search` has no
    timeout."""
    seen = {}

    def searcher(query, *, max_results, timeout_s, route=None):
        seen["timeout_s"] = timeout_s
        return hits(1)

    await search({"query": "x"}, searcher, web_search_timeout_s=3.0)
    assert seen["timeout_s"] == pytest.approx(3.0, abs=0.5)
    #: BRIEF 620: the outer bound also carries one host slot's wait.
    assert built(None, search=searcher, web_search_timeout_s=3.0)["web_search"].timeout_s \
        == 7.0 + web_tool.PACE_ALLOWANCE_S


@pytest.mark.parametrize("requested,expected", [(1, 1), (12, 12), (99, 20), (0, 1)])
async def test_max_results_is_clamped_into_the_schemas_range(requested, expected):
    seen = {}

    def searcher(query, *, max_results, timeout_s, route=None):
        seen["max_results"] = max_results
        return hits(1)

    await search({"query": "x", "max_results": requested}, searcher)
    assert seen["max_results"] == expected


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({}, "empty query"),
        ({"query": "   "}, "empty query"),
        ({"query": 5}, "empty query"),
        ({"query": "x", "max_results": "five"}, "max_results must be a whole number"),
        ({"query": "x", "max_results": True}, "max_results must be a whole number"),
    ],
)
async def test_a_bad_search_argument_is_a_result_and_calls_nothing(arguments, expected):
    called = []

    def searcher(query, *, max_results, timeout_s, route=None):
        called.append(query)
        return hits(1)

    result = await search(arguments, searcher)
    assert result["ok"] is False
    assert expected in result["error"]
    assert called == []


async def test_an_empty_result_list_is_ok_and_says_it_found_nothing():
    """`web.py:84`, carried: an empty search is a fact, not an error."""
    result = await search({"query": "x"}, lambda query, **kw: [])
    #: BRIEF 611: the empty result names its query and says to use fewer words.
    assert result == web_tool.empty_search("x")
    assert result["ok"] is True and result["count"] == 0 and "found nothing" in result["text"]


async def test_ddgs_9s_no_results_exception_is_also_found_nothing():
    """ddgs 9.x raises `DDGSException("No results found.")` where 8.x returned
    an empty list. The carried behaviour has to survive that change."""
    from ddgs.exceptions import DDGSException

    def searcher(query, **kw):
        raise DDGSException("No results found.")

    result = await search({"query": "x"}, searcher)
    assert result == web_tool.empty_search("x")


async def test_any_other_search_failure_is_a_result():
    """`web.py:78`: "ddgs raises on rate-limit/network/import"."""

    def searcher(query, **kw):
        raise RuntimeError("ratelimit 429")

    result = await search({"query": "x"}, searcher)
    assert result["ok"] is False
    assert "search unavailable" in result["error"]
    assert "ratelimit 429" in result["error"]


async def test_through_the_registry_a_search_failure_is_still_a_result():
    def searcher(query, **kw):
        raise RuntimeError("offline")

    registry = ToolRegistry()
    registry.register_family("web", list(built(None, search=searcher).values()))
    result = await registry.execute("web_search", '{"query": "x"}', ToolContext())
    assert result.ok is True
    assert result.result["ok"] is False
    assert "offline" in result.result["error"]


# --------------------------------------------------------------------------
# the extractor on its own
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "content_type", "expected"),
    [
        ("<p>a</p><p>b</p>", "text/html", "a\nb"),
        ("<b>bold</b> text", "text/html", "bold text"),
        ("&lt;tag&gt; &amp; more", "text/html", "<tag> & more"),
        ("  spaced   out  ", "text/plain", "spaced   out"),
        ("<x>y</x>", "application/json", "<x>y</x>"),
    ],
)
async def test_extract_text_cases(body, content_type, expected):
    assert web_tool.extract_text(body, content_type) == expected


@pytest.mark.parametrize(
    ("content_type", "expected"),
    [
        ("text/html", True),
        ("text/plain; charset=utf-8", True),
        ("application/json", True),
        ("application/rss+xml", True),
        ("", True),
        ("image/png", False),
        ("application/pdf", False),
    ],
)
async def test_is_text_cases(content_type, expected):
    assert web_tool.is_text(content_type) is expected
