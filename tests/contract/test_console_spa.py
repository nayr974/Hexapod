"""Contract tests for the console SPA: `console/index.html` (task 13 Part B).

Part A's `tests/contract/test_console_api.py` owns the API. This file owns the
bundle: that it is served by the brain at `/console/`, that it stays small,
that it reaches nothing outside this box, and that it never puts the token
anywhere a token must not be.

The last of those is the reason this file exists at all. The brief's rule is
"the SPA never writes the token to the DOM or URL", and a screenshot cannot
prove a negative -- the token's value is not something a test may hold. So the
proof is over the source: the token has exactly three sinks in the bundle
(`sessionStorage`, the `Authorization: Bearer` header, and the `?token=`
carrier on `GET /api/events` that the contract defines because `EventSource`
cannot set a header), and every other sink -- `localStorage`, `document.cookie`,
`location`, `history`, an element's `value`/`textContent`/`innerHTML` -- is
asserted absent.

Nothing here starts a brain, forks `systemctl` or touches the live store.
"""

from __future__ import annotations

import gzip
import re
from pathlib import Path
from typing import Any

import pytest
from brain.console import mount_console
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

from . import test_console_api as _console_api

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded

REPO_ROOT = Path(__file__).resolve().parents[2]
BUNDLE = REPO_ROOT / "console" / "index.html"
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"
TOKEN = "console-token-for-the-tests"

#: The bound. This is a WEIGHT BUDGET, and only that: a ceiling on what the
#: head link ships to a browser on the LAN. It used to be asked to do a second
#: job -- "tight enough that a build step or a vendored library cannot arrive
#: unnoticed" -- and it was bad at that job, because size cannot tell 60 KB of
#: this file's prose-heavy code from 60 KB of someone else's minified code.
#: `test_no_line_is_minified_or_vendored` below is the direct detector now, and
#: it is the one that fires on a change of toolchain. Raised for task 112 Part
#: C, which turns one debugging wall into three modes: the bundle measured
#: 50,165 B / 14,862 B gzipped when it was written and 92,935 B / 27,390 B at
#: the end of Part B, which left 5,378 B of gzip -- about 330 lines of JS at
#: this file's own density -- against a Part C surface several times that.
#:
#: RAISED FOR 649 ON RYAN'S RULING (decision 250: "The page size limit can be
#: raised"). BOTH caps are TWICE what they were, the planning session's figure:
#: 384 KiB raw becomes 768 KiB, and the gzip cap below, which had been raised
#: to each landing's measured size with no slack, becomes twice its last
#: value. The slack is the point: decision 248 puts every robot function on
#: the Organism at three levels, and a cap with none made each card a ruling.
#: What the bundle weighs after a landing is that landing's DONE's to say.
#: Brief 649's draft measured 375,400 B raw and 116,091 B gzipped (LF, as the
#: repository holds it), against 327,511 B and 101,221 B before it.
#:
#: RAISED AGAIN ON RYAN'S RULING (decision 339, 2026-12-02: "sure do both",
#: to clearing the page's dead comments and raising the limit by half again).
#: BOTH caps are ONE AND A HALF TIMES what decision 250 set: 786,432 B raw
#: becomes 1,179,648 B, and 202,450 B gzipped becomes 303,675 B.
MAX_BYTES = 1_179_648
#: RAISED FOR 543 on planning's ruling ("raised in 543 by what the review
#: page needs"): the topic pages' card view (every level with each line's
#: path to its rows, the versions, the nightly run) measured 99,036 B
#: gzipped (320,327 B raw) against the 98,304 B cap, which main sat at
#: 98,278 B under. The cap is that measured size, no slack. RAISED FOR 544
#: by the same ruling: the list's index part (the prefix section as it would
#: be sealed, its tokens against its ceiling, the pages handed to a turn)
#: measured 99,184 B gzipped (320,836 B raw). Again no slack. RAISED FOR 545
#: by the same ruling: a page's armed questions (each gap's question, its
#: route, nights armed) measured 99,281 B gzipped (321,188 B raw). No slack.
#: RAISED FOR 546 by the same ruling: the list's want and bar columns
#: measured 99,320 B gzipped (321,292 B raw). No slack. RAISED FOR 547 by
#: the same ruling: a page's digests (each span, its lines and their rows,
#: stale, distilled or retired) measured 99,469 B gzipped (321,816 B raw).
#: No slack. RAISED FOR 548 by the same ruling: a page's links (each kept
#: link with its reason, source, strength now and rows; the proposals, the
#: refusals, the pages held apart) measured 99,666 B gzipped (322,481 B
#: raw). No slack. RAISED FOR 553 by the same ruling: the list's last
#: card attempt column (outcome, when, and each failed call's reason, reply
#: length and finish reason) measured 99,791 B gzipped (322,821 B raw). No
#: slack.
#: RAISED FOR 550 by the same ruling: a page's other names, each with the
#: rows it rests on, measured 99,847 B gzipped (323,038 B raw). No slack.
#: RAISED FOR 561 by the same ruling: the list's links column and total
#: (proposed, kept and refused, a page's and every page's) measured 99,970 B
#: gzipped (323,390 B raw). No slack.
#: RAISED FOR 593 by the same ruling: the noticed chip drawn live as well as at
#: a load (`onNoticed`, the `noticed` listener) measured 100,117 B gzipped
#: (323,841 B raw). No slack.
#: RAISED FOR 622 by the same ruling: every noticed kind drawn (`nothing`'s
#: quiet line, `said` beside its turn, the turn's `data-turn`) and the log's
#: budget counted in turns measured 100,434 B gzipped (324,832 B raw). No
#: slack.
#: RAISED FOR 634 by the same ruling: a run of the same entry folded into
#: one counted line that opens to its members (`foldNode`, `onNoticed`'s run)
#: measured 101,115 B gzipped (327,170 B raw). No slack.
#: RAISED FOR 629 by the same ruling: the Affect view's mood now (slow, fast
#: and felt, the trend, the live causes) and the slow and fast valence series
#: measured 101,225 B gzipped (327,544 B raw). No slack.
#: RAISED FOR 649 by decision 250, to twice that, and by decision 339
#: (2026-12-02) to one and a half times decision 250's figure: see `MAX_BYTES`.
MAX_GZIP_BYTES = 303_675

#: The toolchain tripwire the size cap was standing in for. Minified and
#: vendored JavaScript is long-lined: a library pasted inline arrives as one
#: line of tens of thousands of characters, and no amount of it is invisible
#: under a per-line ceiling the way it was invisible under a total. Hand-written
#: code does not come near this. Measured over the bundle at the end of Part B:
#: 1,652 lines, median 58 chars, longest 522, second-longest 246.
MAX_LINE_CHARS = 600

#: `docs/contracts/console-api.md`'s route list, with every path parameter
#: normalised to `{}`. Transcribed, for the reason `test_console_api.py` gives:
#: a test that reads the value it checks asserts nothing.
CONTRACT_PATHS = {
    "/api/state/{}",
    "/api/state/{}/{}",
    # Task 112 Part B: the Organism View's own routes. Transcribed from the
    # contract's table like the rest, for the reason above.
    "/api/overview",
    "/api/mind/domains",
    "/api/mind/domain/{}",
    # Task 112 C.6: the curiosity prefix census.
    "/api/mind/curiosities",
    # 262: and the curiosities themselves, which the census cannot carry.
    "/api/mind/curiosities/items",
    "/api/mind/rhythm",
    # BRIEF 780: the vision yardstick.
    "/api/yardstick",
    "/api/yardstick/freeze",
    "/api/yardstick/frame",
    "/api/yardstick/label",
    # BRIEF 802 Part A: the guided gesture session.
    "/api/yardstick/gestures",
    "/api/yardstick/gestures/start",
    "/api/yardstick/gestures/mark",
    "/api/yardstick/gestures/stop",
    # BRIEF 833: the blind pairs.
    "/api/yardstick/pairs",
    "/api/yardstick/pairs/answer",
    # Task 23's four history views. They are in the contract's table and were
    # NEVER transcribed here, and nobody noticed because every one of them is
    # called with a query string and the extraction above used to skip those.
    "/api/mind/affect",
    "/api/mind/route",
    "/api/mind/night",
    "/api/mind/speech",
    # Topic pages (topics-design-draft 3.8): the read-only review page.
    "/api/mind/pages",
    "/api/mind/pages/{}",
    # Task 191: the inner life's passes, collapsed, for the chat.
    "/api/mind/inner_life",
    "/api/perception/objects",
    # The object page's own route (task 112's entity pages).
    # `/api/perception/person` is already in this list below -- the person page
    # reads a route the console already had.
    "/api/perception/object_bearing",
    "/api/series",
    "/api/series/{}",
    "/api/runs",
    "/api/turns",
    "/api/jobs",
    "/api/ledger",
    # Brief 649 slice 4: the agenda, speaking up, addressing, the questions.
    "/api/mind/agenda",
    "/api/social/speaking_up",
    "/api/social/addressing",
    "/api/mind/questions",
    # Brief 649 slice 5: rest and the mute; the scene, faces, comings and
    # goings, music, and what its tools were used for.
    "/api/body/rest",
    "/api/body/mute",
    "/api/perception/scene",
    "/api/perception/identities",
    "/api/perception/comings",
    # BRIEF 702b: the detector's three tiers of names.
    "/api/perception/vocabulary",
    "/api/mind/music",
    "/api/tools/usage",
    "/api/health",
    "/api/knobs",
    "/api/knobs/{}",
    # Task 257: SOUL.md, read as the running brain loaded it and written to
    # an override OUTSIDE the worktree.
    "/api/soul",
    # Brief 686: the soul's three depths, his reading of a held change, the
    # freeze and a restore.
    "/api/soul/self",
    "/api/soul/proposals/{}/approve",
    "/api/soul/proposals/{}/decline",
    "/api/soul/freeze",
    "/api/soul/restore",
    "/api/robot/{}",
    "/api/voice/clone",
    "/api/voice/settings",
    "/api/turn/sampling",
    "/api/turn/word_bias",
    "/api/turn/word_bias/preview",
    "/api/turn/word_bias/helper",
    "/api/stt/substitutions",
    "/api/speakers/{}/relabel",
    "/api/session/reset",
    "/api/perception/mint-crop",          # task 35 Part D
    "/api/perception/frame",
    "/api/perception/room",
    "/api/perception/gallery",
    "/api/perception/enroll",
    "/api/perception/faces.json",
    "/api/perception/person",
    "/api/perception/faults",
    "/api/events",
    # Task 98: the Prompt view's three routes.
    "/api/prompt",
    "/api/prompt/latest",
    "/api/prompt/{}",
    # Task 114 Part D: the chat panel's one write.
    "/api/message",
    # Task 116: the danger ops' wipe (plan, confirm, verdict).
    "/api/danger/wipe",
}

#: Every view, in the order the file pushes them (task 117 grouped the file by
#: mode: Home, then Live, then Settings). Task 23's four history views are
#: `REWRITE-PLAN.md` 6.5's; section 7 made them half of the Phase 3 gate ("mood
#: and route behaviour is judged by Ryan from the console's history views").
#: The Phase 7 "Not yet" placeholder was retired by task 117.
VIEW_IDS = (
    # Task 112 Part C.1: Home is the organism and the landing page, so the map
    # is the first view in the list as well as the first mode.
    "home",
    # Task 117: the pages that are a domain's own (`nav: false`), in the Home
    # section of the file: the mind's four history views (task 23) and the two
    # perception views (task 33 Part C). The room and the fault line are pages;
    # a person is the World person page, not a view of its own.
    "affect", "route", "nights", "speech",
    # Topic pages (topics-design-draft 3.8): the read-only review page, under
    # the Remember group's own section.
    "pages",
    "room", "faults",
    # Task 257: the SOUL.md page, reached from the Think group's own section
    # (`nav: false`, like the mind's history pages). Ryan asked to see and
    # edit the file through the console; the group's glance shows which copy
    # is running and whether an edit is pending, and his words are on the
    # page he opened on purpose. Last of the `nav: false` pages, before the
    # live group begins.
    "soul",
    # The debugging wall. Task 98's Prompt view sits beside Live, where a
    # person looking at what the robot just did looks for what it was told.
    "overview", "live", "prompt", "ledgers",
    # Settings. Task 112 C.2 moved Jobs and Robot here so the controls and the
    # schedules are in ONE place; task 116 added the four pages "Not yet" named.
    "robot",
    "people", "speakers", "voice", "hearing", "danger",
    "jobs",
    "knobs", "health",
    # BRIEF 780: the yardstick page, last of Settings.
    "yardstick",
)


def _matches_a_contract_route(path: str) -> bool:
    """Is `path` one of the contract's routes, with its parameters filled in?

    `/api/robot/unmute` is `POST /api/robot/{action}`; `/api/state/knobs/x` is
    `GET /api/state/{table}/{key}`. So a concrete path matches a contract path
    when they have the same number of segments and every segment either is
    equal or the contract's is a parameter.
    """
    want = re.sub(r"\{[^}]*\}", "{}", path).split("?")[0].split("/")
    for route in CONTRACT_PATHS:
        have = route.split("/")
        if len(have) != len(want):
            continue
        if all(h == w or h == "{}" for h, w in zip(have, want, strict=True)):
            return True
    return False


@pytest.fixture(scope="module")
def source() -> str:
    return BUNDLE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def script(source: str) -> str:
    """The one inline script block. There is exactly one, by design."""
    blocks = re.findall(r"<script>(.*?)</script>", source, re.S)
    assert len(blocks) == 1, f"expected one inline script block, found {len(blocks)}"
    return blocks[0]


@pytest.fixture
def client(tmp_path: Path) -> Any:
    """The brain's app with the console mounted over the real `console/` dir."""
    app = FastAPI()
    with Store.open(tmp_path / "hexapod.db") as store:
        store.day_boundary(writer="test", session_id="reachy")
        mount_console(
            app,
            store=store,
            token=TOKEN,
            session_id="reachy",
            static_dir=REPO_ROOT / "console",
        )
        with TestClient(app) as opened:
            yield opened


# ------------------------------------------------------------- it is served


def test_the_bundle_is_served_by_the_brain_at_console(client: Any) -> None:
    """"one static bundle served by the brain at `/console/`" (the brief)."""
    response = client.get("/console/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Hexapod console</title>" in response.text
    assert "console: not built yet" not in response.text  # Part A's placeholder


def test_the_page_is_revalidated_and_an_unchanged_page_is_a_304(client: Any) -> None:
    """BRIEF 702d. With no Cache-Control the browser cached the page by
    heuristic (a fraction of its age since Last-Modified) and Ryan read a
    landed page as missing. `no-cache` makes it ask every load; the ETag the
    static mount already sends keeps an unchanged page a 304, which carries
    the header too."""
    for path in ("/console/", "/console/index.html"):
        first = client.get(path)
        assert first.status_code == 200
        assert first.headers.get("cache-control") == "no-cache"
        etag = first.headers["etag"]
        again = client.get(path, headers={"If-None-Match": etag})
        assert again.status_code == 304
        assert again.headers.get("cache-control") == "no-cache"
    #: The page route only: the mount's other files keep the mount's default.
    assert "cache-control" not in client.get("/console/README.md").headers


def test_the_bundle_is_served_unauthenticated_and_the_api_under_it_is_not(
    client: Any,
) -> None:
    """Contract rule 6: the bundle carries no data; every `/api/*` call does."""
    assert client.get("/console/").status_code == 200  # no Authorization header
    assert client.get("/api/health").status_code == 401


def test_the_bundle_is_one_file_with_no_build_step() -> None:
    """The toolchain decision: no bundler, no node, no lockfile, one file."""
    served = sorted(p.name for p in (REPO_ROOT / "console").iterdir() if p.is_file())
    assert served == ["README.md", "index.html"]
    for absent in ("package.json", "package-lock.json", "node_modules", "dist", "src"):
        assert not (REPO_ROOT / "console" / absent).exists()


# ------------------------------------------------------------------- the size


def test_the_bundle_stays_small(source: str) -> None:
    raw = BUNDLE.read_bytes()
    packed = gzip.compress(raw, 9)
    assert len(raw) <= MAX_BYTES, f"{len(raw)} B is over the {MAX_BYTES} B cap"
    assert len(packed) <= MAX_GZIP_BYTES, f"{len(packed)} B gzipped is over the cap"


def test_the_caps_are_one_and_a_half_times_what_decision_250_set() -> None:
    """Decision 250 and decision 339 (2026-12-02), as numbers. 250 set both
    caps to twice what they were before brief 649 (786,432 B and 202,450 B
    gzipped); 339 ("sure do both") raised each by half again. A later edit
    that tightens either cap again, or raises one past the ruling, is a change
    to a ruling and not a tidy-up."""
    assert MAX_BYTES == 1_179_648 == 786_432 * 3 // 2
    assert MAX_GZIP_BYTES == 303_675 == 202_450 * 3 // 2


def test_no_line_is_minified_or_vendored(source: str) -> None:
    """The toolchain decision, checked directly rather than through the size.

    A bundler, a minifier or a library pasted inline all show up the same way:
    one enormously long line. This is the assertion `test_the_bundle_stays_small`
    used to be making by proxy, and it keeps making it after the cap is raised.
    """
    long_lines = [
        (n, len(line))
        for n, line in enumerate(source.splitlines(), start=1)
        if len(line) > MAX_LINE_CHARS
    ]
    assert not long_lines, (
        "minified or vendored code in the bundle: "
        + ", ".join(f"line {n} is {width} chars" for n, width in long_lines)
        + f" (the ceiling is {MAX_LINE_CHARS}); hand-written code does not"
        " reach this, so a line this long is a build step or a library"
    )


# ------------------------------------------- the width it has (brief 682)


def _css(source: str) -> str:
    """The one inline style block."""
    blocks = re.findall(r"<style>(.*?)</style>", source, re.S)
    assert len(blocks) == 1, f"expected one inline style block, found {len(blocks)}"
    return blocks[0]


def _rule(css: str, selector: str) -> str:
    """The declarations of the one rule that starts a line with `selector`."""
    head = "\n" + selector + "{"
    assert css.count(head) == 1, f"{css.count(head)} rules for {selector}"
    return css.split(head, 1)[1].split("}", 1)[0]


def test_the_page_container_has_no_fixed_pixel_width(source: str) -> None:
    """BRIEF 682 (1). Ryan: "The page looks like it has a fixed width, let's
    have it be more responsive." `main` was `max-width:1600px` with no margin,
    so a wider window got a 1,600 px page against its left edge. The page
    fills the window up to a stated maximum, in rem, and is centred past it."""
    main = _rule(_css(source), "main")
    assert "px" not in main, f"a pixel width on the page container: {main}"
    widest = re.search(r"max-width:([\d.]+)rem", main)
    assert widest and float(widest.group(1)) >= 120, "no generous stated maximum"
    assert "width:" not in main.replace("max-width:", ""), "a fixed width on the page"
    assert "margin-inline:auto" in main, "past its maximum the page is not centred"


def test_each_stage_lays_what_it_holds_in_the_columns_it_is_given(
    source: str, script: str,
) -> None:
    """BRIEF 682 (2). Ryan: "domains with more widgets could get multiple
    columns while the shorter ones stay at 1." Each stage's container declares
    the rule (it spans `--sub` tracks and lays its children in `--sub`
    columns, none split), and ONE function hands the numbers out from what
    each stage holds at that moment. No stage is named and no number is typed
    for one: the only digits in the rule are 0 and 1."""
    css = _css(source)
    assert "grid-template-columns:repeat(var(--tracks,6),minmax(0,1fr))" in _rule(css, ".org")
    assert "grid-column:span var(--sub,1)" in _rule(css, ".lane")
    assert "columns:var(--sub,1)" in _rule(css, ".lane > .ocol")
    assert "break-inside:avoid" in _rule(css, ".lane > .ocol > *"), "a card can be split"
    assert ".lane:nth" not in css and ".lane:has" not in css, "a stage is styled by its place"
    lay = _fn(script, "function layStages(host) {")
    #: What a stage holds is its column's children as they are, whatever they are.
    assert 'lane.querySelectorAll(":scope > .ocol > :not(.ot)").length' in lay
    assert 'put(host, "--tracks", tracks);' in lay
    assert 'put(s.lane, "--sub", s.sub);' in lay
    assert script.count('"--sub"') == 1 and script.count('"--tracks"') == 1, (
        "the rule is written more than once")
    assert set(re.findall(r"\b\d+(?:\.\d+)?\b", lay)) <= {"0", "1"}, "a number typed into the rule"
    for stage in ("world", "perceive", "feel", "think", "act", "remember"):
        assert not re.search(rf"""["'`]{stage}["'`]""", lay), f"the rule names {stage}"
    #: The wires are redrawn from the new layout: it is settled inside their
    #: own redraw, ahead of the first measurement.
    org = _fn(script, "function organism(root, opts) {")
    assert "const lay = opts.lanes ? () => layStages(host) : null;" in org
    assert "const wires = wireLayer(host, lay);" in org
    wires = _fn(script, "function wireLayer(host, lay) {")
    assert wires.index("if (lay) lay();") < wires.index("host.getBoundingClientRect()")


def test_the_breakpoints_look_at_the_page_container_not_the_window(
    source: str, script: str,
) -> None:
    """BRIEF 682 (3). A pinned chat takes 24rem of the window, and the rules
    that asked the window's width went on drawing six lanes in what was left.
    The page is a size container and every width rule asks IT. One rule still
    asks the window, and it is about the window: where the chat dock, which is
    fixed to it, sits on a phone."""
    css = _css(source)
    main = _rule(css, "main")
    assert "container-type:inline-size" in main and "container-name:page" in main
    asked = re.findall(r"@media\s*\(\s*(?:max|min)-width[^{]*\{", css)
    assert len(asked) == 1, f"width rules that ask the window: {asked}"
    dock = css.split(asked[0], 1)[1].split("\n}\n", 1)[0]
    for selector in re.findall(r"^\s*([^{}\n]+)\{", dock, re.M):
        assert selector.startswith(("#chatdock", "body.chatpinned")), selector
    assert len(re.findall(r"@container page \(max-width:", css)) >= 3
    #: The pinned chat narrows the container itself, so the rules above see it.
    assert _rule(css, "body.chatpinned") == "padding-right:24rem"
    assert "chatpinned main" not in css
    #: And the script's half measures the grid it lays, never the window.
    lay = _fn(script, "function layStages(host) {")
    assert "host.clientWidth" in lay
    for window in ("innerWidth", "matchMedia", "screen.", "documentElement.clientWidth"):
        assert window not in lay, f"the layout asks the window: {window}"
    #: Nothing is wider than a phone: the Prompt page's picker was 28rem at least.
    assert '"min-width:28rem"' not in script


# ------------------------------------------------- nothing outside this box


def test_the_bundle_references_nothing_outside_this_box(source: str) -> None:
    """No CDN, no font host, no analytics: the LAN has no internet guarantee.

    The only absolute URLs in the file are inside comments and prose (the
    documentation of what a `/health` probe URL looks like); the assertion is
    over the places a browser would actually fetch from.
    """
    for attr in re.findall(r'(?:src|href)\s*=\s*"([^"]*)"', source):
        assert not attr.startswith(("http:", "https:", "//")), f"external reference: {attr}"
    assert "@import" not in source
    for url in re.findall(r"url\(([^)]*)\)", source):
        assert url.strip().strip("\"'").startswith("data:"), f"external css url: {url}"
    # No <script src>, no <link rel=stylesheet>: everything is inline.
    assert not re.search(r"<script[^>]+src=", source)
    assert not re.search(r'<link[^>]+rel="?stylesheet', source)


def test_the_content_security_policy_is_self_only(source: str) -> None:
    match = re.search(
        r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', source
    )
    assert match, "the bundle declares no CSP"
    policy = {
        part.split()[0]: part.split()[1:]
        for part in (p.strip() for p in match.group(1).split(";"))
        if part
    }
    assert policy["default-src"] == ["'self'"]
    assert policy["connect-src"] == ["'self'"]
    assert policy["base-uri"] == ["'none'"]
    assert policy["frame-ancestors"] == ["'none'"]
    # The inline style and script blocks are the app; nothing else is allowed.
    assert set(policy["script-src"]) == {"'self'", "'unsafe-inline'"}
    assert set(policy["style-src"]) == {"'self'", "'unsafe-inline'"}
    for sources in policy.values():
        for src in sources:
            assert not src.startswith(("http:", "https:", "*")), f"CSP host source: {src}"


# ------------------------------------------------------------ the token rules


#: TASK 191: the one `localStorage` use in the bundle, ENUMERATED. It is the
#: set of inner-life passes this viewer has expanded (RYAN-DECISIONS 75's
#: "minimized by default that could be expanded"), which the brief makes a
#: per-viewer convenience and never shared state.
#:
#: The count is CLOSED and the key is named, so a second use of `localStorage`
#: fails this file whatever it is for. `document.cookie` and `indexedDB` stay
#: absolutely absent: a cookie is sent by the browser on its own and IndexedDB
#: has no business here, so neither has a legitimate use to carve out.
IV_OPEN_KEY = "hexapod.console.ivopen"
#: BRIEF 691: and the second, ENUMERATED as the first: whether the chat log's
#: quiet lines are shown (a flag, per viewer, on by default).
ASIDES_KEY = "hexapod.console.asides"
LOCALSTORAGE_LINES = 4


def test_the_token_is_held_in_sessionstorage_and_nowhere_else(script: str) -> None:
    """This tab only: not `localStorage`, not a cookie, not the URL, not disk.

    THE RULE THIS TEST ENFORCES IS ABOUT THE TOKEN, and 191 is where the
    difference started to matter: the bundle now has one `localStorage` use
    (which passes a viewer has expanded) and the token must still not be able
    to reach it. So `localStorage` is ENUMERATED rather than banned -- a
    closed count, a named key, and the assertion that no line touching it
    touches the token or any of its three helpers.
    """
    assert "sessionStorage" in script
    for name in ("document.cookie", "indexedDB"):
        for line in script.splitlines():
            if name in line:
                assert line.strip().startswith("//"), f"{name} is used: {line.strip()}"
    used = [line.strip() for line in script.splitlines()
            if "localStorage" in line and not line.strip().startswith("//")]
    assert len(used) == LOCALSTORAGE_LINES, used
    for line in used:
        assert "IV_OPEN_KEY" in line or "ASIDES_KEY" in line, line
        for token_name in ("tok()", "setTok", "dropTok", "TOKEN_KEY"):
            assert token_name not in line, f"the token reaches localStorage: {line}"
    # And the key itself is declared once, beside the token's, so whoever
    # changes either reads both.
    assert f'const IV_OPEN_KEY = "{IV_OPEN_KEY}"' in script
    assert f'const ASIDES_KEY = "{ASIDES_KEY}"' in script


def test_the_token_is_never_written_to_the_dom(script: str) -> None:
    """No sink in the bundle renders `tok()` into an element or an attribute.

    `tok()` is the one reader of the stored token. Every use of it is either
    the `Authorization` header or the `?token=` carrier on the SSE URL; there
    is no `textContent =`, `innerHTML =`, `.value =` or `el(...)` child that
    takes it. Asserted by looking at every line that mentions the token and
    checking what it does with it.
    """
    sinks = re.compile(
        r"(innerHTML|outerHTML|textContent|innerText|insertAdjacentHTML|"
        r"document\.write|\.value\s*=|\.title\s*=|\.setAttribute)"
    )
    for line in script.splitlines():
        if "tok()" not in line:
            continue
        assert not sinks.search(line), f"the token reaches a DOM sink: {line.strip()}"
        assert "alert(" not in line and "console.log" not in line


def test_the_token_never_reaches_the_address_bar(script: str) -> None:
    """No `location`, `history` or `href` assignment carries the token.

    The document's own URL is `/console/#/<view>` and nothing else: the hash is
    the router's, the query string is never written, and the one `location`
    write in the file is `location.replace("#/home")`.
    """
    for line in script.splitlines():
        stripped = line.strip()
        if re.search(r"(location|history\.(push|replace)State|\.href\s*=)", stripped):
            assert "tok()" not in stripped, f"the token reaches the URL: {stripped}"
    writes = re.findall(r"location\.(?:replace|assign|href\s*=)[^\n]*", script)
    assert writes == ['location.replace("#/home");'], writes


def test_the_only_url_carrier_is_the_sse_stream_the_contract_defines(
    script: str, source: str
) -> None:
    """`EventSource` cannot set a header, so the contract gives it `?token=`.

    `docs/contracts/console-api.md`: "The SSE connection accepts the token as
    `?token=` as well as `Authorization: Bearer`, because `EventSource` cannot
    set a request header." That is a subresource request, never the document's
    address, and `brain.app.install_token_masking` scrubs it from every log
    line. It is the single place in the bundle where the token is in a URL, and
    the bundle says so in a comment.
    """
    carriers = [
        line.strip() for line in script.splitlines() if re.search(r"token:\s*tok\(\)", line)
    ]
    assert len(carriers) == 1, carriers
    assert '"/api/events"' in carriers[0]
    assert "install_token_masking" in source  # the comment that explains it
    contract = CONTRACT.read_text(encoding="utf-8")
    assert "`?token=`" in contract and "EventSource" in contract


def test_the_token_input_is_cleared_and_is_a_password_field(source: str, script: str) -> None:
    assert 'id="gate-token" type="password"' in source
    assert 'autocomplete="off"' in source
    assert 'i.value = "";' in script  # cleared the moment it is read


def test_a_401_clears_the_token_and_shows_the_gate_again(script: str) -> None:
    """The brief: "401 clears it"."""
    assert re.search(r"r\.status\s*===\s*401.*dropTok\(\).*showGate\(", script, re.S)
    assert "removeItem(TOKEN_KEY)" in script


# --------------------------------------------------------------- the views


def test_the_views_are_the_ones_the_plan_lists_in_its_order(script: str) -> None:
    """Part C's Home, then `REWRITE-PLAN.md` 6.5's order, then task 23's four
    history views, then the Phase 7 "not yet" view."""
    ids = re.findall(r'VIEWS\.push\(\{\s*id:\s*"([a-z]+)"', script)
    assert tuple(ids) == VIEW_IDS


# ------------------------------------------------- Part C.1: the three modes


#: A.1, decided by Ryan on 2026-09-25 ("One page"): Home is the organism, Live
#: is the debugging wall this file was, Settings is the switchboard.
MODES = ("home", "live", "settings")

#: Task 112 C.2: the six domain pages, pushed from the `DOMAINS` table in a loop
#: rather than written out as fourteen more `VIEWS.push` lines. They are
#: asserted from that table, because a regex over the pushes cannot see a view
#: whose id is a variable -- and a view the list test cannot see is a view
#: nothing checks.
DOMAIN_IDS = ("world", "perceive", "feel", "think", "act", "remember")


def test_every_view_belongs_to_exactly_one_of_the_three_modes(script: str) -> None:
    """One page, three modes, and no view outside them.

    The mode lives on the view and nowhere else: the router derives which mode
    is current from the view the hash names, so a view with no mode is a page
    that cannot be reached and a fourth mode is a page list with no button.
    """
    pushes = re.findall(r'VIEWS\.push\(\{\s*id:\s*"([a-z]+)",\s*mode:\s*"([a-z]+)"', script)
    assert len(pushes) == len(VIEW_IDS), (
        f"{len(pushes)} views declare a mode, {len(VIEW_IDS)} views exist")
    assert tuple(vid for vid, _ in pushes) == VIEW_IDS
    # And the generated six, which the regex above cannot see.
    assert re.search(r'VIEWS\.push\(\{ id: spec\.id, mode: "home"', script), (
        "the domain pages are not pushed into the home mode")
    for vid, mode in pushes:
        assert mode in MODES, f"{vid} is in mode {mode!r}, which is not one of {MODES}"
    declared = re.findall(r'\{ id: "([a-z]+)", label: "[A-Za-z]+" \}', script)
    assert tuple(declared) == MODES, declared
    # Every mode has at least one page, or its button goes nowhere.
    for mode in MODES:
        assert any(m == mode for _, m in pushes), f"mode {mode} has no view"


def test_the_map_is_the_six_domains_in_the_order_ryan_gave(script: str) -> None:
    """A.2, decided by Ryan on 2026-09-25: "it is intended to represent the
    progression of inputs to outputs". That order is the spec, so it is asserted
    and not left to whoever next edits the array."""
    ids = re.findall(r'\{ id: "([a-z]+)", label: "[A-Za-z]+", rows: \[', script)
    assert tuple(ids) == DOMAIN_IDS


def test_the_map_and_the_domain_pages_are_the_same_six_in_the_same_order(
    script: str,
) -> None:
    """The map's nodes link to the pages, and the pages wear the map's badges.
    Two lists in one file that must agree, so they are asserted to."""
    pages = re.findall(r'\{ id: "([a-z]+)", label: "[A-Za-z]+",\n\s+what:', script)
    assert tuple(pages) == DOMAIN_IDS, pages


def test_every_domain_page_section_names_the_route_it_reads(script: str) -> None:
    """A number whose source is not on the screen is a number a reader has to
    take on trust. Every section carries a `route:` and it is an `/api/` path,
    which `test_every_api_path_the_spa_calls_is_a_route_in_the_contract` then
    checks against the contract like any other."""
    block = script.split("const DOMAINS = [", 1)[1].split("\n];", 1)[0]
    routes = re.findall(r'route:\s*"([^"]+)"', block)
    helpers = re.findall(r'route:\s*route', block) + re.findall(
        r'route:\s*"/api/state/state/" \+ key', script)
    assert routes or helpers, "no section names a route"
    for route in routes:
        assert route.startswith("/api/"), route


def test_an_unwritten_state_key_reads_as_absent_and_not_as_a_fault(
    script: str,
) -> None:
    """`GET /api/state/{table}/{key}` answers 404 for a key with no row. Shown
    as a red error box that would say "broken" about a row that is merely
    unwritten -- the same mistake as a badge reading 0 because nobody writes the
    number, one level up. Only 404 is absorbed; every other status still lands
    in the error box."""
    body = script.split("const stateRow = (key, body) =>", 1)[1].split("\n});", 1)[0]
    assert "e.status === 404" in body, "a 404 is not distinguished"
    assert "throw e" in body, "every error is swallowed, not just the 404"
    assert "Nothing has written" in body


#: BRIEF 649, DECISION 250. The views a section under Home may ALSO draw
#: (`view:`, `also:`): Home's own pages (`nav: false`), the two Live pages the
#: Organism has always shared (Prompt and the Transcript), and since decision
#: 250 the four Settings pages that each tune one faculty, with the read-only
#: schedule. NOT `robot` (the units' start, stop and restart), NOT `danger`,
#: and not the whole Knobs or Health pages.
HOME_MAY_DRAW = {
    "room", "faults", "affect", "route", "nights", "speech", "pages", "soul",
    "prompt", "live",
    "people", "speakers", "voice", "hearing", "jobs",
}


def _views_drawn(source: str) -> list[str]:
    """The views one section draws under its own card: `view:` and `also:`."""
    out = re.findall(r'\bview:\s*"([a-z]+)"', source)
    for group in re.findall(r"\balso:\s*\[([^\]]*)\]", source):
        out += re.findall(r'"([a-z]+)"', group)
    return out


def _knob_names(source: str) -> list[str]:
    """The settings one section draws beside its faculty: `knobs: [...]`."""
    found = re.search(r"\bknobs:\s*\[([^\]]*)\]", source)
    return re.findall(r'"([a-z0-9_.]+)"', found.group(1)) if found else []


def test_a_setting_is_edited_beside_its_faculty_through_the_one_control(
    script: str,
) -> None:
    """Decision 250 (Ryan): "A setting can be edited beside the function it
    tunes." This REPLACES `test_the_controls_and_the_schedules_live_in_
    settings_and_nowhere_else`, which held every control to one place. The rule
    it asserts now is the ruling's own: ONE control implementation, posting to
    the same route Settings uses, drawn in both places and kept in step.

    THE MUTANTS THIS CATCHES: a second editor written for a faculty's page (a
    second write site), a faculty's page that links to Settings instead of
    drawing the control, a setting drawn beside a faculty that the brain does
    not declare, and a page that redraws its inputs on every event (which
    wipes a value being typed, the Speakers page's reason for having no poll).
    """
    from brain.console import knobs as knobmod

    # ONE implementation and ONE write site, the route Settings has always used.
    assert script.count("function knobTable(") == 1
    table_ = _fn(script, "function knobTable(")
    assert '"/api/knobs/" + encodeURIComponent(k.key)' in table_
    assert 'method: "PUT"' in table_ and "readEditor(k, st.input)" in table_
    assert script.count('"/api/knobs/"') == 1, "a second knob write site"
    # Settings > Knobs is that function over every knob, and nothing of its own.
    knobs_view = _view(script, "knobs").split("\nfunction ", 1)[0]
    assert "return knobTable(c);" in knobs_view
    for own in ("editorFor(", "fetch(", '"PUT"', "/api/knobs"):
        assert own not in knobs_view, f"Settings > Knobs still has its own {own}"
    # A faculty's page is the SAME function over that faculty's names.
    leaf = script.split("function sectionPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "keep(knobTable(c, { names: sec.knobs }));" in leaf
    assert "names.includes(k.key)" in table_, "the names do not narrow the table"
    # KEPT IN STEP: a `knob` event redraws the value cells in both, and only
    # those -- never the inputs.
    assert 'const off = stream.on("knob", sync);' in table_
    assert "return { stop() { off(); } };" in table_
    sync = table_.split("const sync = ", 1)[1].split("const off = ", 1)[0]
    assert "valueCell(k)" in sync and "replaceWith(" in sync
    assert "editorFor(" not in sync and "draw(" not in sync

    # Every setting drawn beside a faculty is a knob the brain declares, and
    # it is beside ONE faculty: two homes for one setting is the hunt for a
    # control this rule exists to end.
    homes: dict[str, tuple[str, str]] = {}
    for domain, rows in _domain_sections(script).items():
        for title, src in rows:
            for name in _knob_names(src):
                assert name in knobmod.CATALOGUE_BY_NAME, (
                    f"{domain} / {title} draws {name}, which is not a declared knob")
                assert name not in homes, f"{name} is beside {homes[name]} and {title}"
                homes[name] = (domain, title)
    assert homes, "no setting is drawn beside any faculty"
    assert homes["gate.addressing"] == ("perceive", "Was that for me?")
    # Every declared knob has a home: beside a faculty, or a page a faculty
    # draws (the voice form), or the top bar (the mic and the volume).
    elsewhere = {"tts.voice", "tts.speed", "tts.volume", "tts.instruct",
                 "robot.volume", "robot.mute"}
    assert set(knobmod.CATALOGUE_BY_NAME) == set(homes) | elsewhere, (
        set(knobmod.CATALOGUE_BY_NAME) ^ (set(homes) | elsewhere))
    # And a setting written flashes the stage whose card draws it.
    stage = _fn(script, "function stageOfKnob(")
    assert "(s[1].knobs || []).includes(name)" in stage


def test_the_settings_pages_a_faculty_draws_are_the_settings_pages_themselves(
    script: str,
) -> None:
    """Decision 250's other half. People, Speakers, Voice, Hearing and the
    schedule are shown under their stages too, and they are not second copies:
    the section names the Settings VIEW and the child page calls that view's
    own `render`, as Prompt and the Transcript have been drawn in two homes
    since task 114. So both places post to the same routes by construction.

    AND WHAT STAYS IN SETTINGS ALONE: Danger, the units' start, stop and
    restart, and the token. No section draws those views, and nothing between
    the Home header and the Live header calls their routes.
    """
    sections = _domain_sections(script)
    drawn: dict[str, list[tuple[str, str]]] = {}
    for domain, rows in sections.items():
        for title, src in rows:
            for vid in _views_drawn(src):
                drawn.setdefault(vid, []).append((domain, title))
    for vid, home in (("people", "world"), ("hearing", "perceive"),
                      ("speakers", "perceive"), ("voice", "act"), ("jobs", "remember")):
        assert [d for d, _ in drawn.get(vid, [])] == [home], (vid, drawn.get(vid))
        # Still a Settings page with a tab of its own (no `nav: false`).
        pushed = r'VIEWS\.push\(\{ id: "' + vid + r'", mode: "settings", label:'
        assert re.search(pushed, script), vid
    assert set(drawn) <= HOME_MAY_DRAW, set(drawn) - HOME_MAY_DRAW
    leaf = script.split("function sectionPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "for (const id of [].concat(sec.view || [], sec.also || [])) {" in leaf
    assert "keep(v.render(holder, []));" in leaf

    home = script.split("// HOME MODE: THE ORGANISM", 1)[1].split(
        "// LIVE MODE: THE DEBUGGING WALL", 1)[0]
    for settings_only in ("unitBtn(", "actions: true", '"/api/robot/', "/api/danger",
                          "/api/session/reset", "app_restart", "setTok(", "TOKEN_KEY",
                          "CONSOLE_TOKEN", "gate-token"):
        assert settings_only not in home, f"Home reaches {settings_only}"


def test_the_wall_reads_and_the_units_buttons_are_the_robot_pages_alone(
    script: str,
) -> None:
    """Task 112 C.2, the half decision 250 left standing. `start`, `stop` and
    `restart` are in Settings' Robot page ALONE, and the job schedules are the
    Jobs view (drawn under Remember > Last night as well, by that same view).
    Overview keeps the unit table as a READING. Mute and volume are the top
    bar's, on Ryan's word (task 114 Part D, 2026-09-29), which
    `test_the_top_bar_mute_and_volume_use_the_robot_pages_routes` holds."""
    def view(vid: str, mode: str) -> str:
        """One view's own code: up to the next view OR the next top-level
        function, whichever comes first. `unitBtn` and `robotPanel` are DEFINED
        between two views, so stopping only at the next `VIEWS.push` swept their
        definitions into the view above them and the assertion below could never
        pass."""
        after = script.split(f'id: "{vid}", mode: "{mode}"', 1)[1]
        return after.split("VIEWS.push(", 1)[0].split("\nfunction ", 1)[0]

    wall = view("overview", "live")
    assert "unitBtn(" not in wall, "the wall still has unit controls"
    assert "robotPanel(" not in wall, "the wall still has the robot panel"
    assert '"/api/robot/' not in wall
    assert "/api/health" in wall, "the wall lost the unit reading with the controls"
    # Task 117: ONE units table; the buttons are an option only Robot passes.
    assert "unitsTable(h.units)" in wall and "actions: true" not in wall

    ledgers = view("ledgers", "live")
    assert "/api/jobs" not in ledgers, "the jobs table is still in Ledgers"

    robot = view("robot", "settings")
    assert "unitsTable(h.units, { actions: true })" in robot and "robotPanel(" in robot
    assert script.count("actions: true") == 1, "a second page passes the units' buttons"
    table_ = script.split("function unitsTable(", 1)[1].split("\n}\n", 1)[0]
    assert 'unitBtn("stop", u)' in table_ and "opts.actions" in table_
    # Task 117: mute and volume are the top bar's alone (Ryan, task 114 Part D).
    panel = script.split("function robotPanel(", 1)[1].split("\n}\n", 1)[0]
    assert '"/api/robot/' not in panel and "input" not in panel
    assert script.count("function unitsTable(") == 1 and script.count("function brainTiles(") == 1
    jobs = view("jobs", "settings")
    assert "/api/jobs" in jobs
    assert script.count('"/api/jobs"') == 1, "a second reader of the schedule"


def test_the_engines_are_readings_beside_the_units_never_buttons(script: str) -> None:
    """Task 118: `/api/health` splits this box's units from the engines the
    brain talks to (Tier B, TTS and STT on gx10-2; Tier A a container). The
    overview and Health both read `h.engines`, and no engine is offered a
    systemctl button: the console's user manager has none of them."""
    engines = script.split("function enginesTable(", 1)[1].split("\n}\n", 1)[0]
    assert "unitBtn(" not in engines and "/api/robot/" not in engines
    assert "e.host" in engines and "e.health.ok" in engines
    assert script.count("function enginesTable(") == 1
    wall = script.split('id: "overview", mode: "live"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "enginesTable(h.engines)" in wall
    health = script.split('id: "health", mode: "settings"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "h.engines" in health and "unitBtn(" not in health


def test_every_list_panel_reads_the_array_key_its_route_actually_returns(
    script: str, client: Any,
) -> None:
    """The defect this test exists for, shipped in C.2 and found in C.3.

    `/api/runs` returns its rows under `runs`, `/api/ledger` under `ledger`,
    `/api/state/{table}` under `rows` and `/api/perception/objects` under
    `objects`. Three of the SPA's four list panels read `rows` from all of
    them, so the Act page's run table and both Perceive panels rendered "no
    rows" against a store that had them -- **silently, because an empty table
    is a legitimate rendering**. Nothing was broken; there was simply never
    anything in it.

    So the picker is checked against the ROUTE rather than against a list
    somebody typed: every `listRows("<path>", ..., r => r.<key>` in the bundle
    is fetched here and `<key>` has to be a list in what comes back.
    """
    panels = re.findall(
        r'listRows\(\s*"(/api/[^"]+)"\s*,\s*(?:\{[^}]*\}|null)\s*,\s*r\s*=>\s*'
        r'\(?\s*r\.([A-Za-z_][A-Za-z0-9_]*)',
        script,
    )
    assert panels, "no list panels found -- the extraction is wrong"
    for path, key in panels:
        body = client.get(path, headers={"Authorization": f"Bearer {TOKEN}"}).json()
        assert isinstance(body, dict), (path, body)
        assert isinstance(body.get(key), list), (
            f"the panel for {path} reads r.{key}, but that route returns its "
            f"rows under {sorted(k for k, v in body.items() if isinstance(v, list))}")


def test_702d_the_objects_leaf_is_the_room_now_and_says_how_much_it_shows(
    script: str,
) -> None:
    """BRIEF 702d. The leaf drew the route's first 50 of 5,000 as if they
    were the room. It now draws its own body: "N of TOTAL" in words, the
    route's in-view mark per row, and rows unseen for over a day behind a
    fold, so what is current is what is open."""
    sec = script.split('["Objects", ', 1)[1].split('["People", ', 1)[0]
    assert "body: objectsBody" in sec
    body = script.split("function objectsBody(", 1)[1].split("\n}\n", 1)[0]
    assert "r.returned" in body and "r.total" in body
    assert "in_view" in body
    assert 'el("details"' in body and "OLD_OBJECT_S" in body
    assert "const OLD_OBJECT_S = 86400" in script


def test_the_domain_pages_load_their_sections_one_at_a_time(script: str) -> None:
    """`/api/overview` and `/api/series` share one `Semaphore(1)` and SHED with
    503 rather than queueing, so a page that fired its sections in parallel made
    its OWN second series panel fail. It awaits them in turn.

    Task 114 moved the loop out of the domain page into `loadInTurn`, which the
    summaries of Home and of every domain page and the child pages all read
    through, so it is asserted along the chain: each page reaches `loadInTurn`,
    and `loadInTurn` is a loop with an `await` in it (not a `.then` per section)
    with the reason written beside it and a shed read waiting what it is told.
    """
    loop = script.split("async function loadInTurn(", 1)[1].split("\n}\n", 1)[0]
    assert "await sec.load()" in loop, "sections are not awaited in turn"
    assert "for (let i = 0" in loop, "the reads are not one loop"
    helper_doc = script.split("async function loadInTurn(", 1)[0].rsplit("\n\n", 1)[1]
    assert "Semaphore(1)" in helper_doc, "the reason is not recorded where it applies"
    assert "retry_after_s" in loop, "a shed read does not wait what the route asks"
    glances = script.split("function glances(", 1)[1].split("\n}\n", 1)[0]
    assert "loadInTurn(" in glances
    for fn in ("function domainPage(", "function bodyCard("):
        body = script.split(fn, 1)[1].split("\nfunction ", 1)[0]
        assert "glances(" in body or "loadInTurn(" in body, f"{fn} reads around the loop"
    # BRIEF 649: a child page's own read is `bodyCard`'s, so the chain is one
    # link longer, and a page of several charts (Act > Speed) reads its cards
    # in turn too, each held until the one before it has answered.
    leaf = script.split("function sectionPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "bodyCard(" in leaf and "sec.load()" not in leaf
    #: SLICE 6: one function reads every page of charts that way (the Speed
    #: page was the only one, and held the loop itself).
    charts = script.split("function chartCards(", 1)[1].split("\n}\n", 1)[0]
    assert ", true));" in charts and "await b.load();" in charts
    assert 'const speedPage = root => chartCards(root, "Act", SPEED);' in script
    assert "function speedPage(" not in script
    card_ = script.split("function bodyCard(", 1)[1].split("\n}\n", 1)[0]
    assert "if (!hold) load();" in card_
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "glances(" in home, "Home reads its summaries around the loop"


def test_the_chart_primitives_are_hand_rolled(script: str, source: str) -> None:
    """C.3: four shapes, no library. A chart library would arrive as a vendored
    bundle, which is what the line-length tripwire watches for -- this says the
    same thing from the other end, over the drawing itself."""
    for name in ("sparkline", "microbars", "heatRow", "ribbon"):
        assert f"function {name}(" in script, name
    # Scoped to the primitives' OWN element helper. `createElementNS` appears
    # twice more in the file (the bearing tick, the seal), so a file-wide `in`
    # was satisfied by code this test is not about and a mutation of the helper
    # went uncaught.
    helper = script.split("const svg = (tag, attrs, ...kids) => {", 1)[1].split("\n};", 1)[0]
    assert "createElementNS(SVG_NS, tag)" in helper, "the SVG is not built as SVG"
    assert "<canvas" not in source and "getContext(" not in script
    # A NAME CHECK IS WEAK ON ITS OWN and is named as weak: a library can be
    # renamed, and this catches a careless paste rather than a determined one.
    # The guarantee that actually holds is
    # `test_no_line_is_minified_or_vendored` -- a real library arrives as one
    # line of tens of thousands of characters -- beside
    # `test_the_bundle_references_nothing_outside_this_box`.
    for lib in ("chart.js", "new Chart", "d3.select", "plotly", "echarts", "highcharts"):
        assert lib.lower() not in script.lower(), lib


def test_an_empty_series_is_not_drawn_as_a_flat_line(script: str) -> None:
    """A chart with no data that looks like a chart with zero data is the badge
    reading 0 because nobody writes the number, drawn. And a series stopped by
    a cap says so, or its left edge reads as the beginning of the record."""
    spark = script.split("function sparkline(", 1)[1].split("\nconst fmtNum", 1)[0]
    assert "if (!pts.length) return emptyNote(" in spark
    # the guard comes before any geometry is computed
    assert spark.index("!pts.length") < spark.index("Math.min")
    note = script.split("function seriesNote(", 1)[1].split("\n}", 1)[0]
    assert "r.truncated" in note and "not the beginning" in note


# ---- the child pages' pictures (Ryan, 2026-12-02: "Could any of the
# information be better presented with visualizations or a visual format")


def _view_block(script: str, vid: str) -> str:
    return script.split(f'VIEWS.push({{ id: "{vid}"', 1)[1].split("VIEWS.push(", 1)[0]


def test_the_stacked_bar_is_one_helper_with_its_numbers_in_words(
        script: str, source: str) -> None:
    """ONE bar for every split quantity a child page draws. Its numbers are its
    title, its aria-label and the legend under it, so no reading rests on a
    colour; nothing to draw is nothing, never an empty track; and it is the
    ribbon's own element, so it wears the page's tokens in light and dark."""
    assert script.count("function segBar(") == 1
    bar = _fn(script, "function segBar(")
    assert "if (!named.length) return null;" in bar
    # the guard comes before any geometry is computed
    assert bar.index("!named.length") < bar.index("Math.max")
    assert 's && isNum(s.value) && s.value > 0' in bar
    assert 'class: "ribbon sbar", role: "img", "aria-label": text, title: text' in bar
    assert 'badge(k + " " + fmtNum(by[k].v) + u, by[k].cls)' in bar
    assert ('isNum(opts.mark) && opts.mark >= 0 ? el("b", { style: "left:" + pct(opts.mark) })'
            in bar)
    assert ".sbar b{position:absolute;" in source and "background:var(--fg)}" in source
    #: A row of bars carries each bar's name and its number as text.
    rows = script.split("const barRows = rows =>", 1)[1].split(";\n", 1)[0]
    assert 'el("div", { class: "hk", title: r[0] }, r[0])' in rows
    assert 'el("div", { class: "hnow" }, r[2])' in rows


def test_the_child_pages_draw_through_the_one_bar(script: str) -> None:
    """Each picture sits over the table it summarises and is built from the
    reading the page already holds: the agenda's price and its cooling, the
    night's steps, a day's speech, the runs, the prompt's blocks, the day's
    lines, what moved the mood, recall against its limit, a page's links."""
    for fn in ("function priceBar(", "function runBars(", "function recallBars(",
               "function heardFunnel(", "function signedBars(", "function gantt("):
        assert "segBar(" in _fn(script, fn), fn
    agenda = _fn(script, "function agendaBody(")
    assert "priceBar(it, hi)" in agenda and "segBar([{ label: \"rest\"," in agenda
    assert "total: r.until_in_s + (r.raised_age_s || 0)" in agenda
    #: The price: the want times the worth and the yield the row carries, and
    #: the floor a raise's pressure sets, in the want's own units.
    price = _fn(script, "function priceBar(")
    assert "price = it.want * f" in price and "it.value - it.want" in price
    assert "it.raise_pressure * it.want / it.want_ratio" in price
    assert "gantt((n.faculties || []).map(" in _fn(script, "function nightBody(")
    assert "gantt((r.faculties || []).map(" in _view_block(script, "nights")
    speech = _view_block(script, "speech")
    assert speech.count("outcomes(") == 2 and "const outcomes = s => segBar(" in speech
    for outcome in ("spoken", "cut", "cancelled", "silent", "no_run"):
        assert f'["{outcome}", ' in speech, outcome
    #: The runs, on the Speed page and over the Runs page's own table.
    assert "runBars(rows)," in _fn(script, "function whereBody(r) {")
    assert 'const LIST_PICTURE = { "/api/runs": runBars };' in script
    lists = script.split("const listRows = (", 1)[1].split("\n});", 1)[0]
    assert "LIST_PICTURE[route] ? LIST_PICTURE[route](rows) : null," in lists
    assert lists.index("LIST_PICTURE[route]") < lists.index("table(cols, rows, cell)")
    assert "Math.min(x.ttft_ms, x.total_ms)" in _fn(script, "function runBars(")
    #: The prompt: the sealed blocks first, the seal ticked where they end.
    prompt = _view_block(script, "prompt")
    assert "segBar(kept.map(" in prompt and "mark: sealAt" in prompt
    assert "const kept = sys.blocks.filter(b => b.sealed)" in prompt
    #: The funnel is the poll's own counts, on both pages that tell of a line.
    funnel = _fn(script, "function heardFunnel(")
    for field in ("p.heard_today", "p.taken_today", "a.replies_attempted", "a.replies_heard"):
        assert field in funnel, field
    assert "heardFunnel()," in _fn(script, "function linesBody(")
    assert "heardFunnel()," in _fn(script, "function addressingBody(")
    assert "t.left_by_verdict[k]" in _fn(script, "function addressingBody(")
    #: The mood: the plane and the signed causes, over the tables they picture.
    affect = _view_block(script, "affect")
    assert "moodPlane(m, r.recent)" in affect and "signedBars((m.causes || [])" in affect
    assert affect.index("moodPlane(") < affect.index('table(["layer", "valence", "arousal"]')
    moved = _fn(script, "function movedBody(")
    assert moved.index("signedBars(") < moved.index('table(["cause", "trace", "words"]')
    recall = _fn(script, "function recallBody(")
    assert recall.index("recallBars(all),") < recall.index("table(")
    assert "mark: lim(j)" in _fn(script, "function recallBars(")
    assert "linkBar(p.links, hi)" in _fn(script, "function linksBody(")
    #: BRIEF 958: the page's graph, the people behind a toggle.
    assert "linkGraph(who, K, drawPeople.checked)" in script


def test_a_day_table_draws_a_strip_over_its_digits(script: str) -> None:
    """Every table of counts by day has a heat row an event over it, the days
    left to right and oldest first; a day nothing counted is the heat row's
    hatched cell and never a pale zero. The table stays: the strip is its
    shape and the digits are still the reading."""
    table = _fn(script, "function dayTable(")
    assert "dayHeat(days, cols.map(c => [c[1], evs[c[0]]]))," in table
    assert table.index("dayHeat(") < table.index("table([head]")
    assert script.count("dayTable(") >= 11, "the day tables are no longer one helper"
    strip = _fn(script, "function dayHeat(")
    assert "heatRow(cells)" in strip and "const span = days.slice().sort();" in strip
    assert "if (span.length < 2) return null;" in strip
    assert "v: isNum(by[day]) ? by[day] : null" in strip
    assert 'role: "img", "aria-label": name + " by day: "' in strip
    assert "dayHeat(days, NOT_TAKEN.map(e => [words[e], countOf(r, e)]))," in _fn(
        script, "function linesBody(")


def test_the_new_drawings_are_svg_or_divs_and_say_themselves(
        script: str, source: str) -> None:
    """No canvas, no second timer, and each drawing that is a picture names
    what it shows: an `img` role with its numbers as the label, and the same
    sentence printed under it."""
    assert "<canvas" not in source and "getContext(" not in script
    assert script.count("setInterval(") == 1
    for fn in ("function moodPlane(", "function linkGraph("):
        body = _fn(script, fn)
        assert 'role: "img", "aria-label": ' in body, fn
        assert 'el("p", { class: "note dim2" }, says' in body, fn
        assert "return null;" in body, f"{fn} draws something for nothing"
    for fn in ("function gantt(", "function signedBars(", "function runBars(",
               "function recallBars("):
        assert "barRows(" in _fn(script, fn), fn


def test_both_entity_pages_wear_the_one_uniform_shape(script: str) -> None:
    """The spec's L3 shape is a promise about WHERE a reader finds a thing, so
    the object page and the person page are drawn through the same helpers.
    Two independent renderers would be two places for that promise to drift."""
    for fn in ("function objectPage(", "function personPage("):
        body = script.split(fn, 1)[1].split("\nfunction ", 1)[0]
        assert "entityHead(" in body, fn
        assert "kpis(" in body, fn
        assert "rawBlock(" in body, fn
        # And it does not build those parts ITSELF beside the shared ones,
        # which is how "uniform" rots: a page keeps calling the helper and
        # quietly grows its own header or its own raw block next to it.
        # Checking only that the helper is named passed a mutant that had
        # added an `h2` of its own and left the call in a dead branch.
        assert 'el("h2"' not in body, f"{fn} builds its own header"
        assert 'el("pre"' not in body, f"{fn} builds its own raw block"
        # EVERY "Raw" card is given a raw block. Counting is what closes the
        # gap: a page with two of them can drop one -- the main path's, say --
        # and still satisfy "the helper is named somewhere in this function",
        # which is all the assertions above ask for.
        assert body.count('card("Raw"') <= body.count("rawBlock("), (
            f"{fn} has a Raw card with nothing in it")


def test_every_key_in_a_collection_links_to_its_own_page(script: str) -> None:
    """"every rendered name cross-links to its L3 page" -- the spec's rule. A
    page nobody can reach from the page above it is a page nobody reaches."""
    for kind in ("obj", "person"):
        assert f'"#/world/{kind}/" + encodeURIComponent(' in script, kind


def test_a_key_with_no_row_is_a_page_and_not_an_error(script: str) -> None:
    """A reader following a stale link gets told the row is gone, not a red
    box. The 404 from `/api/state/{table}/{key}` is absorbed here for the same
    reason the domain sections absorb it: an absence is not a fault."""
    body = script.split("function objectPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "e.status === 404" in body and "throw e" in body
    assert "no row under this key" in body


def test_a_dash_on_an_entity_page_always_carries_a_reason(script: str) -> None:
    """The entity page is where a reader goes when a BADGE did not answer their
    question, so it must not answer with a bare dash either. Where the route
    gives no reason, the page says the plain truth rather than nothing."""
    body = script.split("function kpis(", 1)[1].split("\n}", 1)[0]
    assert "not set on this row" in body, "a dash can have an empty tooltip"


def test_an_optional_block_is_never_appended_raw(script: str) -> None:
    """`missingList` returns null when nothing is missing. `el()` filters nulls
    out of its children; a bare `appendChild(null)` THROWS, and it did -- the
    object page rendered one card and died. Every optional block is guarded."""
    assert "appendChild(missingList(" not in script, (
        "an optional block is appended without a guard")


def test_settings_names_what_it_does_not_have(script: str) -> None:
    """Task 112 C.5. The spec's Settings names backend and danger ops. Backend
    is still not built and is LISTED as absent with the reason; danger ops were
    built by task 116 on Ryan's word (RYAN-DECISIONS 23) on a page of their own,
    and the Robot page's card now points there instead of wiring them itself."""
    robot = script.split('id: "robot", mode: "settings"', 1)[1].split("VIEWS.push(", 1)[0]
    # The card is APPENDED, as a statement, not merely mentioned: a substring
    # test passes on a card left in a dead branch, which is how the first
    # version of this test scored a hole that was real.
    assert re.search(r'^\s*root\.appendChild\(card\("Not built here"', robot, re.M), (
        "the card is not appended unconditionally")
    assert "backend" in robot and "nothing serves or accepts them" in robot
    assert 'href: "#/danger"' in robot and "RYAN-DECISIONS 23" in robot
    # and the Robot page did not quietly grow the ops itself
    for op in ("/api/session/reset", "/api/robot/deploy", "/api/danger/wipe",
               "/api/robot/app_restart"):
        assert f'api("{op}' not in robot and f'postJson("{op}' not in robot, (
            f"{op} is wired into the Robot page")
    # Task 117: the "Not yet" view's last three items lived on this card;
    # task 120 built the relabel view, so its line left the card.
    for item in ("voice clone upload", "deploy"):
        assert f'dt("{item}")' in robot, item
    assert 'dt("speaker relabel")' not in robot, "a built page is still listed as not built"


def test_the_rhythm_panel_draws_the_grid_the_writer_keeps(script: str) -> None:
    """C.5's draw-or-delete, decided at the writer: `rhythm.cell_key` makes
    `wkdy|wknd:<hour>`, so the grid is 2 x 24 and the heat row is drawn per
    class. A `null` is an hour never folded and `heatRow` draws it as absent,
    which is the difference `n` alone cannot carry."""
    think = script.split('"/api/mind/rhythm"', 1)[1].split("}],", 1)[0]
    assert "heatRow(" in think, "the rhythm panel does not draw the heat row"
    assert "c.presence_p" in think
    assert "days folded" in think
    # the primitive is used, so it is not dead code kept for its own sake
    assert script.count("heatRow(") >= 2, "heatRow is defined and never called"


def test_the_bundle_carries_no_dead_branches(script: str) -> None:
    """`if (0)` and `if (false)` are how code stays in a file after it stops
    running, and they are how a test that reads the source is fooled: the thing
    it looks for is still there and no longer happens. Neither belongs in a
    file this small."""
    for dead in ("if (0)", "if(0)", "if (false)", "if(false)"):
        assert dead not in script, f"dead branch: {dead}"


def test_both_entity_pages_show_the_same_four_pose_fields(script: str) -> None:
    """Task 113 B.2. A person row and an object row carry the same geometry
    now, so both pages show it in the same words -- a reader should not have to
    learn the frame rule twice -- and both say, when the frame is the camera's,
    that the angle is one the robot's own head can move."""
    for fn in ("function objectPage(", "function personPage("):
        body = script.split(fn, 1)[1].split("\nfunction ", 1)[0]
        for field in ("body_yaw_deg", "yaw_frame", "head_yaw_deg", "pose_age_s"):
            assert field in body, f"{fn} does not show {field}"
        assert "head_camera" in body, f"{fn} does not check the frame"
        assert "No pose was recorded" in body, f"{fn} does not say why"


def test_the_person_page_says_why_the_pid_exists(script: str) -> None:
    """Task 113 C.2. The one question a reader of a stranger's page has.

    The panel shows the cosine the match was refused at beside the bar it was
    refused against -- a score with no bar is not a reading -- and says plainly
    when no pid was live to compare against, which is a first arrival and not a
    near miss.
    """
    body = script.split("function personPage(", 1)[1].split("\nfunction ", 1)[0]
    assert '"Why this pid"' in body
    for field in ("best_cos", "theta", "best_pid", "best_was_live",
                  "live_pids", "reason", "status", "motion_validated"):
        assert field in body, f"the mint panel does not show {field}"
    assert "none_live" in body, "a first arrival is not told from a near miss"
    # a pid minted before the instrument gets the route's own reason, not a blank
    assert "person.minted" in body


def test_the_person_page_flags_the_shape_a_picture_has(script: str) -> None:
    """A pid minted from a track that never moved and never left `identifying`
    is the shape Ryan named -- "a picture on the wall". The page says so where
    a reader is already asking why the pid exists."""
    body = script.split("function personPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "never moved" in body and "picture on a wall" in body
    assert 'm.status === "identifying"' in body
    assert "m.motion_validated === false" in body


def test_the_mind_pages_say_they_carry_no_words(script: str) -> None:
    """The rule `/api/mind/domain/{name}` exists to keep, printed where a reader
    of the page can see it: a preoccupation, a curiosity, an opinion is his and
    the robot's, and the console is served counts, ages and labels."""
    page = script.split("function mindDomainPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "does not serve the words" in page


def test_the_map_polls_the_composite_route_from_exactly_one_place(script: str) -> None:
    """`/api/overview` sheds at a concurrency of ONE (the contract), so two
    pollers in one page would 503 each other rather than go twice as fast. The
    shared store is the only caller, and every view subscribes to it."""
    callers = re.findall(r'api\(\s*"/api/overview"', script)
    assert len(callers) == 1, f"{len(callers)} callers of /api/overview"
    assert "hub.sub(" in script, "nothing subscribes to the shared store"
    # And it backs off when the route sheds instead of retrying at once.
    assert "retry_after_s" in script


def test_the_status_strip_reads_mute_and_never_writes_it(script: str) -> None:
    """The strip is a READER. It shows the mic state and never writes it.

    Task 112 C.1 made the whole strip read-only. Ryan put a mute button and a
    volume slider in the top bar on 2026-09-29 (task 114 Part D), and they are
    their own functions (`setMute`, the slider's `change` handler), so the
    renderer that runs on every overview poll still cannot write: a write
    inside a poll would be a switch flipped by a timer. Asserted over the
    strip's own function rather than over the file.
    """
    body = script.split("function strip(", 1)[1].split("\n}", 1)[0]
    for forbidden in ("api(", "fetch(", "POST", "/api/robot", "confirm("):
        assert forbidden not in body, f"the status strip can write: {forbidden}"
    assert '"act.muted"' in body or "act.muted" in body


def test_a_null_badge_shows_the_reason_and_never_a_number(script: str) -> None:
    """The contract's rule, on the rendering side: "A field with no writer is
    null, never a stand-in". So the map's cell renderer takes the null path
    FIRST and never hands a null to a formatter that could turn it into 0,
    "false" or "".
    """
    body = script.split("function field(", 1)[1].split("\n}", 1)[0]
    # Both must be present, and named, or the ordering assertion below would
    # pass by raising on a renderer that no longer checks at all.
    assert "=== null" in body, "the cell renderer does not test for null"
    assert "spec[1](" in body, "the cell renderer calls no formatter"
    null_check = body.index("=== null")
    formatter = body.index("spec[1](")
    assert null_check < formatter, "a null can reach the formatter"
    assert "o.absent" in body, "the reason the API gives is not read"
    # The reason has a fallback, so a null with no entry in `absent` still says
    # something rather than rendering an empty title.
    assert "no reason given" in body


def test_every_api_path_the_spa_calls_is_a_route_in_the_contract(script: str) -> None:
    """The SPA invents no route: every literal it fetches is in the contract."""
    # No closing quote is required: a literal like `"/api/mind/affect?days=30"`
    # or `"/api/mind/night?date=" + encodeURIComponent(...)` carries a query
    # string or is concatenated, and demanding the quote skipped it ENTIRELY --
    # so four of task 23's routes were never checked here at all. The path is
    # what this test is about; everything from `?` on is the caller's.
    literals = set(re.findall(r'["\'](/api/[A-Za-z0-9_./\-]*)', script))
    assert literals, "no /api/ literals found -- the extraction is wrong"
    # Task 120: a parameter in the MIDDLE of a path, `"/api/speakers/" +
    # encodeURIComponent(key) + "/relabel"`, is read with its suffix, so the
    # suffix is checked too rather than the prefix passing as `/api/speakers/{}`.
    pairs = re.findall(
        r'["\'](/api/[A-Za-z0-9_./\-]*/)["\']\s*\+\s*[^"\'+;]+\+\s*["\'](/[A-Za-z0-9_./\-]+)',
        script)
    for prefix, suffix in pairs:
        path = prefix + "{}" + suffix
        assert _matches_a_contract_route(path), f"{path} is not a contract route"
    for literal in literals:
        # Skipped only when EVERY use of the prefix carries a suffix, so a bare
        # second use of the same prefix is still checked as `prefix{}`.
        uses = len(re.findall(r'["\']' + re.escape(literal) + r'["\']', script))
        if literal.endswith("/") and uses and uses == sum(p == literal for p, _ in pairs):
            continue
        path = literal + "{}" if literal.endswith("/") else literal
        assert _matches_a_contract_route(path), f"{literal} is not a contract route"


def test_the_not_yet_view_is_retired_and_its_items_are_named_in_settings(script: str) -> None:
    """Task 117. After task 116 built four of its five items, the Phase 7 "Not
    yet" view held three lines. They are on Settings › Robot's "Not built here"
    card, each still naming its route, and the view is gone."""
    assert 'id: "notyet"' not in script
    robot = script.split('id: "robot", mode: "settings"', 1)[1].split("VIEWS.push(", 1)[0]
    for route_ in ("POST /api/voice/clone", "POST /api/robot/deploy"):
        assert route_ in robot, route_
        assert _matches_a_contract_route(route_.split(" ", 1)[1])
    assert "gx10-2" in robot, "the clone gap does not name the box split"
    for item in ("voice clone upload", "deploy"):
        assert f'dt("{item}")' in robot, f"the card has no line for {item}"


def test_a_domains_page_is_reached_from_the_organism_and_old_links_still_land(
    script: str,
) -> None:
    """Task 117, "prioritise the Organism view where duplication exists". Room,
    Faults, Affect, Route, Speech and Nights were Live tabs AND the pages of a
    domain section. They are `nav: false` now: no tab of their own, drawn as
    their domain's page, and `#/room` resolves to `#/world/room` without the
    address being rewritten."""
    pages = ("room", "faults", "affect", "route", "nights", "speech")
    sections = _domain_sections(script)
    for vid in pages:
        pushed = r'VIEWS\.push\(\{ id: "' + vid + r'", mode: "home", nav: false,'
        assert re.search(pushed, script), vid
        assert any(f'view: "{vid}"' in src for rows in sections.values() for _, src in rows), vid
    nav = script.split("function navFor(mode) {", 1)[1].split("\n}", 1)[0]
    assert "v.nav !== false" in nav
    home = script.split("function homeOf(v) {", 1)[1].split("\n}", 1)[0]
    assert "x.sec.view === v.id" in home
    route_ = script.split("function route() {", 1)[1].split("\n}", 1)[0]
    assert "const home = homeOf(v);" in route_
    assert "if (home && home.view) { v = home.view; path = home.path.concat(path); }" in route_
    # The debugging wall keeps what is only a debugging wall's.
    live = re.findall(r'VIEWS\.push\(\{ id: "([a-z]+)", mode: "live"', script)
    assert live == ["overview", "live", "prompt", "ledgers"], live
    assert 'label: "Organism"' in script
    assert 'id: "live", mode: "live", label: "Transcript"' in script


def test_a_live_robot_action_is_confirmed_before_it_is_sent(script: str) -> None:
    """start/stop/restart of a unit is a real systemd action: it asks first."""
    unit_button = script.split("function unitBtn", 1)[1].split("\nfunction ", 1)[0]
    assert "confirm(" in unit_button
    assert "/api/robot/" in unit_button


def test_the_bundle_documents_the_two_part_a_differences_it_shows(script: str) -> None:
    """The notes, so a person is not looking at a bug that is not one.

    The volume note changed on 2026-09-15 (task 39 Part D.9): the frame exists
    now, so the note says what the slider DOES rather than why it does nothing,
    and keeps the history in one clause so a reader of the old results file is
    not left wondering whether it was ever fixed.
    """
    assert "software gain in its output" in script
    assert "declared no volume frame" in script
    # Task 13's third difference, "no STT substitution service", was retired
    # by task 116: the brain has applied its built-in fixes since task 45, and
    # the console's own table is live now. The page says what IS true.
    assert "no STT substitution service" not in script
    assert "Edited in code only (brain/turn/fixups.py" in script


def test_the_volume_box_shows_the_knobs_own_default_before_it_reads_one(
    script: str, source: str,
) -> None:
    """A number nobody ever chose is worse than the one the store would use.

    The Robot page's box used to open at 50, which is neither `robot.volume`'s
    catalogue default (70) nor anything the store would return. Since task 117
    the top bar's slider is the only volume control, and it opens at the
    catalogue's default until the knob is read.
    """
    from brain.console import knobs as knobmod

    spec = next(s for s in knobmod.CATALOGUE if s.name == "robot.volume")
    assert f'id="vol" type="range" min="0" max="100" step="1" value="{spec.value}"' in source
    assert '/api/state/knobs/robot.volume' in script
    assert script.count('"/api/robot/volume"') == 1, "a second volume control"


def test_the_curiosities_card_takes_the_no_writer_path_before_the_count(
        script: str) -> None:
    """Task 112 C.6, the same rule as the map's null badge, one card along.

    `/api/mind/curiosities` sends `n: null` with a `reason` for a prefix nothing
    in the mind writes (`curiosity.belief-`, `curiosity.replay-`), and 0 for one
    that has a writer and no rows yet. The card must take the null path FIRST:
    `String(null)` is "null" and `num(null)` is "-", and either drawn in the `n`
    column would be a reading of a number nobody writes.
    """
    card = script.split('["Curiosities", {', 1)[1].split('["Reverie", {', 1)[0]
    assert "b.n === null" in card, "the card does not test for a null count"
    assert "String(b.n)" in card, "the card formats no count"
    assert card.index("b.n === null") < card.index("String(b.n)"), \
        "a null count can reach the formatter"
    assert "no writer" in card, "the null cell says nothing about why"
    assert "b.reason" in card, "the API's own reason is not read"
    #: The surprise case: source says nobody writes the prefix and a row is
    #: there anyway. The card says the reason has become wrong rather than
    #: quietly drawing the count it was told not to trust.
    assert "unexpected_rows" in card
    #: And a capped scan is not passed off as a population.
    assert "scan.capped" in card and "not the population's" in card


def test_262_THE_TWO_C6_CARDS_LIST_THE_ITEMS_AND_KEEP_THEIR_COUNTS(
        script: str) -> None:
    """**262 REVERSED WHAT THIS ARM ASSERTED.** It was
    `test_the_two_c6_cards_carry_no_key_and_say_so`, and it pinned the two
    cards to printing "can never list one" where a reader sees it.

    Ryan, 2026-10-23, asked directly: *"the console may list my curiosities
    and the other items. This is a personal hobby project for myself and only
    I have access to the console"*. So both cards now draw the list, and this
    arm pins the reversal in both directions -- the list is there AND the old
    sentence is gone, because a card that lists while still telling him it
    cannot is worse than either.

    The counts STAY. They answer what a list of 170 rows does not (how many
    of each kind, how stale), and they are what a results file quotes.
    """
    cards = script.split('["Curiosities", {', 1)[1].split('["Preoccupation"', 1)[0]
    #: Asserted as fragments that sit inside ONE string literal: the notes are
    #: built by `+` concatenation, so a phrase spanning a boundary is absent
    #: from the source and present on the page, which would fail for the wrong
    #: reason.
    assert "can never " not in cards, "the card still says it cannot list"
    assert "list one" not in cards
    assert "is the robot's and his" not in cards, "reverie's version of it"

    #: **269 STEP 2 SUPERSEDED HALF OF THIS.** It read: "BOTH cards read the
    #: items route, and Reverie filters it to its bucket", asserting
    #: `count(...) == 2` and the presence of `it.bucket === "reverie"`. The
    #: filter was the defect: `/items` pages the whole `curiosity.` family
    #: newest-first, so Reverie drew whichever of its arms fell in the first
    #: 50 rows of 170 and printed the family's count as its denominator.
    #: Curiosities still reads the items route -- that card IS the family --
    #: and Reverie reads its own domain route. The 262 reversal this arm
    #: exists for (both cards LIST) is unchanged and still pinned below.
    assert cards.count('itemsList("/api/mind/curiosities/items"') == 1
    assert "it.bucket" not in cards, "the client-side bucket filter is back"
    assert 'itemsList("/api/mind/domain/reverie"' in cards

    #: AND THE CENSUS SURVIVES: the tiles and the bucket table are what the
    #: list cannot answer.
    assert 'table(["prefix", "what", "n", "newest", "oldest", "today"]' in cards
    assert "no writer" in cards and "is not zero" in cards
    #: **284 REPLACED THE AGE THIS CARD DRAWS.** It read the row's last
    #: write, and said so in a note -- which was honest about a column that
    #: `mind.curiosity`'s 300 s decay pass rewrites on every open row, so the
    #: number was the decay's age and not the arm's. The card now asks the
    #: route for `arm_age_s` under the heading "armed", and the note says
    #: which stamp that is. Pinned as the pair, because a heading that says
    #: "armed" over `row_age_s` would be worse than the sentence it replaced.
    assert 'ageField: "arm_age_s"' in cards and 'ageName: "armed"' in cards
    assert "not the row's last write" in cards
    #: AND THE KIND IS ON EVERY ROW (284 step 3): six kinds live under one
    #: prefix and he could not tell a glance from a question he had asked.
    assert "kind: true" in cards
    assert 'if (c === "kind")' in script, "itemsList draws no kind column"


def test_the_reverie_card_names_the_writer_it_was_told_did_not_exist(
        script: str) -> None:
    """`MIND_DOMAINS` carried a comment saying `mind.reverie` had no state row at
    all -- a no-writer claim made from a census. `reverie.py:87` hands `REVERIE`
    to `loom.nightly_for`, whose `write_state` at `loom.py:287` writes it. The
    card carries the writer and the site from the API so the claim on the page
    is checkable, and it distinguishes "the nightly has not run yet" from "there
    is no such row"."""
    card = script.split('["Reverie", {', 1)[1].split('["Preoccupation"', 1)[0]
    assert "row.writer" in card and "row.writes" in card
    assert "row.present" in card, "the card cannot tell absent from empty"
    assert "not run yet" in card
    assert "curiosity.reverie-<id>" in card, "the card does not say where the arms live"
    #: 262: and the field names stay on the card for the reason it now gives
    #: -- they are the nightly's schema, which a list of arms does not carry.
    assert "what schema the nightly" in card


# ------------------------------------ Task 114: the Organism View as RRRobot built it
#
# `docs/tasks/114-console-organism-port.md` is the reading of RRRobot's web2 code
# these tests hold the port to: the map on every organism page, a column of
# summaries under every node, a child page behind every summary, and pulses
# that travel the wires between the layers.


def _domain_sections(script: str) -> dict[str, list[tuple[str, str]]]:
    """`{domain: [(title, the section's source), ...]}` out of `DOMAINS`.

    A section is a line opening `["<Title>", ` at the table's own indent; its
    source runs to the next section or the end of its domain.
    """
    block = script.split("const DOMAINS = [", 1)[1].split("\n];", 1)[0]
    out: dict[str, list[tuple[str, str]]] = {}
    for dom in re.split(r'\n  \{ id: "', block)[1:]:
        name = dom.split('"', 1)[0]
        parts = re.split(r'\n      \["([^"]+)", ', dom)
        out[name] = [(parts[i], parts[i + 1]) for i in range(1, len(parts) - 1, 2)]
    return out


def _slug(title: str, source: str) -> str:
    """The address a section answers at: its own `slug:` or `named(...)`, else
    `slugOf(title)` as the bundle computes it."""
    named = re.match(r'\s*named\("([^"]+)"', source)
    own = re.match(r'\s*\{\s*slug:\s*"([^"]+)"', source)
    if named or own:
        return (named or own).group(1)
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", title.lower()))


def _was(source: str) -> list[str]:
    """The old addresses a section still answers at: `was: [...]` (brief 649)."""
    found = re.search(r"\bwas:\s*\[([^\]]*)\]", source)
    return re.findall(r'"([a-z0-9-]+)"', found.group(1)) if found else []


def test_the_section_table_is_read_the_way_the_bundle_reads_it(script: str) -> None:
    """The helpers above are the instrument for the next four tests, so they are
    shown a table they must find rows in before their answers are believed: six
    domains, every one with sections, and titles the other tests already pin."""
    sections = _domain_sections(script)
    assert tuple(sections) == DOMAIN_IDS
    assert all(sections[d] for d in DOMAIN_IDS), sections
    titles = {t for rows in sections.values() for t, _ in rows}
    assert {"Curiosities", "Reverie", "Mood", "Runs", "Was that for me?"} <= titles
    # BRIEF 649: the end marker two tests above cut their card at.
    think = [t for t, _ in sections["think"]]
    assert think[think.index("Reverie") + 1] == "Preoccupation", think


def test_every_section_has_a_summary_and_its_own_address(script: str) -> None:
    """RRRobot M6: every child page is summarised in a column and opened from
    it. So every section can draw a glance -- its own, the overview's, or one of
    the helpers', each of which brings one -- and answers at a slug that is
    unique in its domain and shadows nothing already addressed there: an
    entity page under World (`obj/`, `person/`), a mind domain page under
    Think (`#/think/<domain>`)."""
    from brain.console.domain_views import DOMAIN_NAMES

    helpers = ("stateRow(", "listRows(", "seriesPanel(", "mindSection(")
    for domain, rows in _domain_sections(script).items():
        slugs = []
        for title, source in rows:
            assert (any(h in source for h in helpers) or "glance:" in source
                    or "over:" in source or "withOver(" in source), (
                f"{domain} / {title} has no summary to put in its column")
            slugs.append(_slug(title, source))
        assert len(slugs) == len(set(slugs)), f"{domain} has two sections at one address: {slugs}"
        # BRIEF 649: the address of a card that was taken in (`was`) is an
        # address too, and may belong to one section only.
        olds = [old for _, source in rows for old in _was(source)]
        assert len(olds) == len(set(olds)) and not set(olds) & set(slugs), (domain, olds)
        if domain == "world":
            assert not {"obj", "person"} & set(slugs), slugs
        if domain == "think":
            # A section may take a mind domain's address only when its child
            # page IS that domain's page (`mindSection("<name>"`): then
            # `#/think/<name>` is the same page with the map around it.
            for (title, source), slug in zip(rows, slugs, strict=True):
                if slug in DOMAIN_NAMES:
                    assert f'mindSection("{slug}"' in source, (
                        f"Think / {title} hides the mind domain page #/think/{slug}")
    for fn in ("stateRow", "listRows", "seriesPanel", "mindSection"):
        body = script.split(f"const {fn} = (", 1)[1].split("\n});", 1)[0]
        assert "glance:" in body, f"{fn} brings no glance"


def test_a_summary_never_prints_his_words(script: str) -> None:
    """Hexapod's summaries are counts, labels, ages and shapes (task 114 section
    3): RRRobot's columns printed heard utterances, questions, the inner voice.
    No section in the table reads a field that carries prose, and a state row's
    summary shows only what passes the contract's label test -- 24 characters
    or fewer and no space."""
    block = script.split("const DOMAINS = [", 1)[1].split("\n];", 1)[0]
    # Whole names: `.intents` (a count of them) is not `.intent` (the words).
    for prose in ("said", "text", "why", "impulse", "intent", "question",
                  "concern", "partial", "statement"):
        assert not re.search(r"\." + prose + r"\b", block), f"a section reads .{prose}"
    label = script.split("const isLabel = v =>", 1)[1].split(";\n", 1)[0]
    assert "v.length <= 24" in label and r"!/\s/.test(v)" in label
    glance = script.split("const stateRow = (key, body) =>", 1)[1].split("\n});", 1)[0]
    glance = glance.split("glance:", 1)[1]
    assert "isLabel(" in glance, "a state row's summary is not filtered to labels"


def test_the_map_is_on_every_page_of_the_organism(script: str) -> None:
    """RRRobot `main.js`: "The Organism map renders on EVERY page (Ryan, M6.1: it
    IS the navigation)". Home hangs a column off every node; a domain page fans
    its columns off its own active node; a child page, an entity page and a mind
    domain page each wear the map above them."""
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "organism(" in home and "lanes" in home, "Home has no columns under its nodes"
    assert "sectionsOf(n.id)" in home and "glanceBlock(" in home
    domain = script.split("function domainPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "organism(" in domain and "active: spec.id" in domain and "fan:" in domain
    leaf = script.split("function sectionPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "underMap(" in leaf
    under = script.split("function underMap(", 1)[1].split("\nfunction ", 1)[0]
    assert "organism(" in under and "active: domain" in under
    routes = script.split("for (const spec of DOMAINS) {", 1)[1].split("\n}\n", 1)[0]
    for page in ("objectPage(", "personPage(", "mindDomainPage("):
        lines = [ln for ln in routes.splitlines() if page in ln]
        assert lines, f"{page} is not routed"
        for ln in lines:
            assert "underMap(" in ln, f"{page} is drawn without the map: {ln.strip()}"
    block = script.split("function glanceBlock(", 1)[1].split("\n}\n", 1)[0]
    assert 'el("a", { class: "oblk", href: leafHref(' in block, "a summary does not open its page"


# ------------------------------------------- S8: Home's widgets, one a group
#
# Ryan, 2026-12-02: "Does every child page get summurized on a parent widget
# (does not need 1 widget per page) and there are clickable links to it." Home
# was one card a page (62 of them, Think 21 tall) and the card WAS the link.
# Now a stage's pages stand in groups, a widget a group, a row a page; the row
# holds the page's own link, its figure on the map and its summary in a line.

#: Every stage's groups and the pages in each, in the order Home draws them
#: (a group stands where its first page does; a page keeps its place in the
#: stage's list). Transcribed, so a page moved to another group, a group
#: renamed or a page with no group fails here and is a decision.
GROUPS = {
    "world": {
        "The room": ["Room", "Objects"],
        "Who is here": ["Comings and goings", "People"],
        "What is going on": ["Music", "Seen activities"],
    },
    "perceive": {
        "Seeing": ["Camera", "Faces", "Scene"],
        "Hearing": ["Hearing", "Was that for me?"],
        "Body and faults": ["Body senses", "Faults"],
    },
    "feel": {
        "Mood": ["Mood", "What moved it"],
        "Needs": ["Drives", "Rest and sleep", "Body feel"],
        "Likes and views": ["Opinions", "Tastes", "Interests"],
    },
    "think": {
        "What it wants to say": ["Agenda", "Speaking up", "What he answers"],
        "Thinking now": ["Decisions", "Its own thinking", "Noticed", "Preoccupation"],
        "Questions and research": ["Questions for him", "Curiosities", "Reverie", "Realizations"],
        #: BRIEF 859 (4): his asks, beside its goals.
        "Goals and beliefs": ["Goals", "Projects", "Asked of it", "Beliefs", "Intentions",
                              "Tasks"],
        "Habits and expectation": ["Rituals", "Its own activities", "Rhythm", "Expectation"],
        "What it works from": ["What it was told", "Kinds of thought"],
    },
    "act": {
        "Conversation": ["Conversation", "Speech today"],
        "Runs and tools": ["Runs", "Speed", "Tools"],
        "Voice": ["Voice and sounds", "Mute"],
        "Body": ["Head and gaze", "Movement limits", "Expression"],
    },
    "remember": {
        "The night": ["Last night", "Notes"],
        "Who it is": ["Soul", "Becoming"],
        "What it keeps": ["Episodes", "People it knows", "Topic pages", "Links"],
        "Recall and store": ["Recall", "Store"],
    },
}

#: The pages no stage holds, each a row on Home too: `(view, mode, widget)`.
WALL = (("overview", "live", "Live"), ("ledgers", "live", "Live"),
        ("robot", "settings", "Settings"), ("knobs", "settings", "Settings"),
        ("health", "settings", "Settings"), ("danger", "settings", "Settings"),
        # BRIEF 780: the vision yardstick, linked from Home's Settings widget.
        ("yardstick", "settings", "Settings"))


def _groups(script: str) -> dict[str, dict[str, list[str]]]:
    """`{stage: {group: [page titles]}}` as Home builds them: each section's
    one `group:`, the groups in the order they first appear."""
    out: dict[str, dict[str, list[str]]] = {}
    for domain, rows in _domain_sections(script).items():
        for title, src in rows:
            named = re.findall(r'\bgroup: "([^"]+)"', src)
            assert len(named) == 1, f"{domain} / {title} names {len(named)} groups: {named}"
            out.setdefault(domain, {}).setdefault(named[0], []).append(title)
    return out


def test_every_section_names_its_group_and_every_group_its_sections(script: str) -> None:
    """Every page under Home is in exactly one group of its stage, and the
    groups are the ones written above, page for page and in order. A stage is
    three to six widgets, where Think was twenty-one cards."""
    groups = _groups(script)
    assert tuple(groups) == DOMAIN_IDS
    for domain in DOMAIN_IDS:
        assert list(groups[domain]) == list(GROUPS[domain]), (domain, list(groups[domain]))
        for name, titles in GROUPS[domain].items():
            assert groups[domain][name] == titles, (domain, name, groups[domain][name])
        assert 3 <= len(groups[domain]) <= 6, (domain, len(groups[domain]))
    # No page is left out and none was invented: the groups hold the table.
    sections = _domain_sections(script)
    for domain, rows in sections.items():
        grouped = [t for titles in groups[domain].values() for t in titles]
        assert sorted(grouped) == sorted(t for t, _ in rows), domain
    #: BRIEF 859 (4): "Asked of it" is the sixty-third; BRIEF 973: "Projects"
    #: the sixty-fourth.
    assert sum(len(rows) for rows in sections.values()) == 64


def test_a_group_widget_holds_a_link_for_each_of_its_pages(script: str, source: str) -> None:
    """ONE WIDGET A GROUP, A ROW A PAGE, A LINK A ROW. Home makes a row for
    every section of every stage and puts it in the widget its `group` names,
    so a widget holds as many links as its group has pages. The widget is a
    section and not an anchor (an anchor could hold one link, which is why
    Home was a card a page); the row's link is the page's own address, and
    the button beside it (not inside it) shows the whole summary in place,
    with which rows are open kept in memory and nowhere else."""
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "widgets(n.id, sectionsOf(n.id))" in home, "a stage's sections are not all drawn"
    make = home.split("const widgets = (id, secs) => {", 1)[1].split("\n  };", 1)[0]
    assert "for (const s of secs) {" in make
    assert "const b = glanceBlock(id, s, true), g = s.sec.group;" in make
    assert 'made.set(g, el("section", { class: "ogrp" }, el("h4", null, g)));' in make
    assert "made.get(g).appendChild(b.row);" in make and "blocks.push(b);" in make
    assert 'el("a", { class: "ogrp"' not in script, "the widget is an anchor again"
    # The widgets are the stage container's own children, under its title.
    assert ('el("h3", { class: "ot" }, el("a", { href: "#/" + n.id }, n.label)), '
            "widgets(n.id, sectionsOf(n.id)));") in home

    block = _fn(script, "function glanceBlock(")
    assert 'el("a", { class: "oblk", href: leafHref(domain, s.slug)' in block
    assert 'b.row = el("div", { class: "orow" }, b.a, more);' in block
    assert 'const more = el("button", { class: "ox",' in block
    assert '"aria-expanded"' in block and '"aria-label": "more of " + s.title' in block
    # The row's three parts: the name (the link's own text), the figure the
    # section names on the map, and the summary in one line.
    assert 'el("div", { class: "k" }, s.title), b.f, b.g, b.w, v, b.x);' in block
    assert "const OPEN = new Set();" in script
    assert "Storage" not in block, "which rows are open is kept past the page"
    fig = _fn(script, "function setFig(")
    assert "field(NODES.find(n => n.id === b.domain), fig, o)[1]" in fig, (
        "the row's figure is not the one the map reads")
    assert "(b.from || b).fv" in fig
    line = _fn(script, "function setLine(")
    assert "[b.w, b.v, b.x].forEach(walk);" in line, "the line is not made from the summary"
    assert 'b.a.querySelector(".v .spark svg,.v .bars,.v .heat,.v .ribbon")' in line
    assert "pic.cloneNode(true)" in line
    for setter in ("function setGlance(", "function setUnder(", "function setExtra("):
        assert "setLine(b);" in _fn(script, setter), f"{setter} leaves the row's line stale"
    glances = _fn(script, "function glances(")
    assert "setFig(b, o);" in glances and "setFig(b);" in glances

    # A STAGE'S PAGE IS STILL A COLUMN A PAGE, each with the whole summary.
    domain = script.split("function domainPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "glanceBlock(spec.id, s);" in domain

    # The widget's styles are one block, from its comment to the rule for the
    # two widgets under the map; it sets no width of its own (the stage's
    # container lays it out) and does not break across that container's columns.
    css = source.split("<style>", 1)[1].split("</style>", 1)[0]
    mine = css.split("/* S8: Home's widgets", 1)[1].split(".oside{", 1)[0]
    assert ".oside{display:grid;" in css
    assert ".ogrp{break-inside:avoid;min-width:0;" in mine
    assert not re.search(r"[{;]\s*(?:min-|max-)?width:\s*\d+px", mine), "a fixed width"
    assert "text-overflow:ellipsis" in mine.split(".orow > a.oblk > .k{", 1)[1].split("}", 1)[0]
    assert ".orow > a.oblk{flex:1 1 0;display:flex;flex-wrap:wrap;" in mine
    assert (".orow > a.oblk:not(.open) > .v,.orow > a.oblk:not(.open) .livebit > div + div,"
            ".orow > a.oblk.open > .g{display:none}") in mine
    for theirs in ("main{", ".org{", ".ocol{", "@media", "@container"):
        assert theirs not in mine, f"the widget's block sets {theirs}"


def test_what_waits_on_a_page_is_said_on_its_row(script: str) -> None:
    """THE SOUL'S CHANGES WAITING FOR HIS APPROVAL ARE A COUNT ON HOME, on the
    row that links to the Soul page; and the faces and the voices waiting for
    a name are counts on People's and Hearing's. Each is the page's second
    read, which its card never made: a section's `extra: [read, say]`, read
    in the same turn as the summaries (one request at a time, on the one
    refresh timer) and put FIRST in the row's line. At most one such read a
    widget."""
    sections = _domain_sections(script)
    soul = dict(sections["remember"])["Soul"]
    assert 'extra: [() => api("/api/soul/self"), r => waiting(((r && r.proposals) || [])' in soul
    assert '.filter(p => p.status === "pending").length, "waiting for your approval"' in soul
    assert 'view: "soul"' in soul
    # The page's own test for "waiting": the same word.
    page = script.split("function soulSelf(", 1)[1].split("\n}\n", 1)[0]
    assert 'p.status === "pending"' in page
    people = dict(sections["world"])["People"]
    assert ('extra: [() => api("/api/perception/gallery"), '
            'g => waiting(g.unnamed_total, "seen and not named")]') in people
    hearing = dict(sections["perceive"])["Hearing"]
    assert 't.role === "user" && t.speaker && t.speaker_epoch && !t.speaker_label' in hearing
    assert '"heard and not named")]' in hearing
    assert ('const waiting = (n, what) => el("div", { class: n ? "warn" : "dim" }, '
            '(isNum(n) ? n : "—") + " " + what);') in script

    # From the card's own read, where it already carried it: no request.
    for domain, title, reads in (
            ("think", "Decisions", '["things it made", ((r && r.made) || []).length]'),
            ("act", "Speed", "adopted_share_recent"),
            ("act", "Voice and sounds", '"words turned down"'),
            ("act", "Voice and sounds", '"sampling set here"'),
            ("remember", "Last night", '"jobs registered"')):
        src = dict(sections[domain])[title]
        assert reads in src, f"{domain} / {title} does not say {reads}"
        if title != "Decisions":
            assert "extra: [null, " in src, f"{title} reads again for it"

    glances = _fn(script, "function glances(")
    assert "const more = blocks.filter(b => (b.s.sec.extra || [])[0]);" in glances
    assert ".concat(more.map(b => ({ load: b.s.sec.extra[0] })))" in glances
    assert "const refresh = () => loadInTurn(turn(), () => live, (i, data, err) => {" in glances
    assert ("if (i >= slow.length) { setExtra(more[i - slow.length], data, err); return; }"
            in glances)
    assert "if (sec.extra && !sec.extra[0]) setExtra(b, data, err);" in glances
    block = _fn(script, "function glanceBlock(")
    assert block.index("b.w, v, b.x") > 0, "what waits is not above the summary"
    # AT MOST ONE EXTRA READ A WIDGET, and each a route of the contract.
    reads: dict[tuple[str, str], list[str]] = {}
    for domain, groups in _groups(script).items():
        by_title = dict(sections[domain])
        for group, titles in groups.items():
            for title in titles:
                for path in re.findall(r'extra: \[\(\) => api\("(/api/[^"]+)"', by_title[title]):
                    reads.setdefault((domain, group), []).append(path)
    assert reads == {("world", "Who is here"): ["/api/perception/gallery"],
                     ("perceive", "Hearing"): ["/api/turns"],
                     ("remember", "Who it is"): ["/api/soul/self"]}, reads
    block = script.split("const DOMAINS = [", 1)[1].split("\n];", 1)[0]
    assert block.count("extra: [") == 6, "an extra line the list above does not name"
    #: Still one interval on the page.
    assert script.count("setInterval(") == 1


def test_the_live_and_settings_pages_are_linked_from_home(script: str) -> None:
    """Live's Overview and Ledgers and Settings' Robot, Knobs, Health and
    Danger had no link from Home. Each is a row under the map now, in a Live
    widget and a Settings widget: a link to the view at its own address with
    a reading beside it, drawn from the health reading the top bar keeps, the
    poll and the knobs. LINKS AND READINGS ONLY: the units' buttons, the
    danger routes and the token stay where they were
    (`test_the_settings_pages_a_faculty_draws_are_the_settings_pages_
    themselves` holds the whole of Home to that, this table included)."""
    wall = script.split("const WALL = [", 1)[1].split("\n];", 1)[0]
    rows = re.findall(r'\n  \["([A-Za-z]+)", \{ slug: "([a-z]+)", group: "([A-Za-z]+)"', wall)
    assert tuple((slug, group) for _, slug, group in rows) == tuple(
        (slug, group) for slug, _, group in WALL), rows
    for (title, slug, _group), (_, mode, _) in zip(rows, WALL, strict=True):
        pushed = f'VIEWS.push({{ id: "{slug}", mode: "{mode}", label: "{title}"'
        assert pushed in script, f"{slug} is not the {mode} page {title}"
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert 'widgets("", WALL.map(([title, sec]) => ({ title, sec, slug: sec.slug })))' in home
    block = _fn(script, "function glanceBlock(")
    assert 'if (!domain) b.a.setAttribute("href", "#/" + s.slug);' in block
    # Inside Home's part of the file, so the forbidden strings are held of it.
    home_part = script.split("// HOME MODE: THE ORGANISM", 1)[1].split(
        "// LIVE MODE: THE DEBUGGING WALL", 1)[0]
    assert "const WALL = [" in home_part
    for reads in ("fetch(", "api(", "postJson(", "onclick", "button"):
        assert reads not in wall, f"a row of the wall has its own {reads}"
    assert "load: knobsNow" in wall, "the knobs row reads around the shared read"
    # A row with no stage sends no dot up a wire that is not there.
    assert "if (b.wire) org.climb(b.domain, b.wire);" in home


def test_pulses_travel_only_on_messages_the_stream_carries(script: str) -> None:
    """A dot on a wire is a claim that a message passed between two layers, so
    each one is drawn from an event name the brain's bus publishes and a frame
    type the brain builds -- never from a name with no producer counted on as
    one -- and every hop of every flow rides a wire that is drawn."""
    from brain.console.events import CONTRACT_EVENTS, EXTRA_EVENTS

    body = script.split("function flowFor(", 1)[1].split("\n}\n", 1)[0]
    names = set(re.findall(r'ev\.name === "([a-z_]+)"', body))
    assert names, "the extraction found no event names"
    assert names <= set(CONTRACT_EVENTS) | set(EXTRA_EVENTS), names - set(CONTRACT_EVENTS)
    frames_src = (REPO_ROOT / "brain" / "src" / "brain" / "body" / "frames.py").read_text()
    built = set(re.findall(r'"type": "([a-z_]+)"', frames_src))
    types = set(re.findall(r'd\.type === "([a-z_]+)"', body))
    assert types and types <= built, types - built
    wires = set(re.findall(r'\{ from: "([a-z]+)", to: "([a-z]+)"', script))
    #: Eight since 649 slice 3: Remember back to Think, the plan's new wire.
    assert len(wires) == 8, wires
    assert ("remember", "think") in wires
    flow_block = script.split("const FLOWS = {", 1)[1].split("\n};", 1)[0]
    flows = re.findall(r'hops: \[([^\]]+)\]', flow_block)
    assert flows, "the extraction found no flows"
    for hops in flows:
        ids = re.findall(r'"([a-z]+)"', hops)
        for a, b in zip(ids, ids[1:], strict=False):
            assert (a, b) in wires, f"a flow hops {a} to {b}, and no wire joins them"
    # A name with no producer is said so on the page, not silently counted on
    # to move World and Feel. SLICE 7: both have one, so the sentence is said
    # only of a brain whose `hello` names no such event, and names the ones
    # it lacks.
    assert "the stream carries no perception or mood event today" not in script
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert '"This brain\'s stream carries no "' in home
    assert '+ missing.join(", ") + " event"' in home
    polls = re.findall(r'\["(@?[a-z]+)", \(a, b\) =>', script)
    assert polls, "the extraction found no poll flows"
    flow_names = set(re.findall(r'\n  ([a-z]+): +\{ hops:', script))
    for name in polls:
        assert name in flow_names or name.lstrip("@") in DOMAIN_IDS, name


def test_the_cascade_climbs_and_descends(script: str) -> None:
    """RRRobot M6.4/M6.5: a summary whose content changed flashes and sends a dot
    UP its connector to the node; a message landing on a node sends a dot DOWN to
    what hangs off it. Drift is not change: relative ages and decimals are
    taken out of the signature before two renders are compared."""
    org = script.split("function organism(", 1)[1].split("\n}\n", 1)[0]
    climb = org.split("const climb = ", 1)[1].split(";\n", 1)[0]
    assert "travel(wire, true" in climb, "the upward leg does not run the wire backwards"
    descend = org.split("const descend = ", 1)[1].split("\n  };", 1)[0]
    assert 'travel(id + "|", false' in descend and '"fan:" + i, false' in descend
    for page in ('id: "home", mode: "home"', "function domainPage("):
        body = script.split(page, 1)[1].split("VIEWS.push(", 1)[0].split("\nfunction ", 1)[0]
        assert "org.climb(" in body, f"{page}: a changed summary does not climb"
    sig = script.split("const glanceSig = node =>", 1)[1].split(";\n", 1)[0]
    assert "ago" in sig and r"\d+\.\d+" in sig
    setg = script.split("function setGlance(", 1)[1].split("\n}\n", 1)[0]
    assert "b.sig !== undefined" in setg, "a first render would count as a change"


def test_the_stranded_views_are_child_pages_of_their_domains(script: str) -> None:
    """Task 112 left the real detail -- the room, the fault line, the affect
    history, the route, the prompt, the transcript, the day's speech, the
    nights -- as tabs under Live that no domain reached. Each is now the child
    page of the section that summarises it. Task 117 took the six that are not
    the debugging wall's out of Live's tabs (Prompt and Live stay there too)."""
    homes = {"room": "world", "faults": "perceive", "affect": "feel", "route": "think",
             "prompt": "think", "live": "act", "speech": "act", "nights": "remember"}
    sections = _domain_sections(script)
    for view, domain in homes.items():
        assert any(f'view: "{view}"' in src for _, src in sections[domain]), (
            f"the {view} view is not a child page of {domain}")
        assert view in VIEW_IDS, view


# -------------------------------- Task 114 Part D: RRRobot's live parts, rebuilt
#
# Ryan, 2026-09-29: "Let's build the live camera strip, the radar, the same
# "chat" side panel, and the volume/mute buttons in the top bar".


def _fn(script: str, head: str) -> str:
    """One top-level function's body, from its head to the next top-level
    function or the end of its closing brace."""
    return script.split(head, 1)[1].split("\n}\n", 1)[0]


def test_the_top_bar_mute_and_volume_use_the_robot_pages_routes(
    script: str, source: str,
) -> None:
    """ONE mute and one volume path: the top bar posts to the same routes the
    Robot page does (`MuteSwitch`, which the head tap shares; the state row and
    the frame), never a route of its own. The slider sends on `change` (the
    release) and not on `input`, which fires for every pixel of a drag and would
    be a frame to the robot each time."""
    assert 'id="c-mute"' in source and 'id="vol"' in source
    mute = _fn(script, "async function setMute(")
    assert '"/api/robot/" + (want ? "mute" : "unmute")' in mute
    assert 'method: "POST"' in mute
    head = script.split("const volIn = ", 1)[1].split("function readVolume(", 1)[0]
    on_input = head.split('addEventListener("input"', 1)[1].split("\n", 1)[0]
    assert "api(" not in on_input, "the slider writes while it is dragged"
    on_change = head.split('addEventListener("change"', 1)[1]
    assert '"/api/robot/volume"' in on_change and "level" in on_change
    # A click before the strip has read the state does nothing rather than guess.
    assert "if (mutedNow !== null) setMute(!mutedNow)" in script
    from brain.console import knobs as knobmod

    spec = next(s for s in knobmod.CATALOGUE if s.name == "robot.volume")
    assert f'id="vol" type="range" min="0" max="100" step="1" value="{spec.value}"' in source, (
        "the slider does not open at robot.volume's default")


def test_the_chat_panel_sends_web_turns_and_draws_from_rows(script: str) -> None:
    """The panel SENDS (Ryan's "the same chat side panel": RRRobot's sent). Its
    one write is `POST /api/message` with a `client_msg_id`; what it draws is
    the engine's own `turn` rows, deduplicated by id, with a streamed reply
    replaced by its row -- the Live view's rules, which stopped every line being
    drawn twice (task 51 item 3), and since task 117 the same code."""
    dock = script.split("const dock = {", 1)[1].split("\n};", 1)[0]
    assert '"/api/message"' in dock and "client_msg_id" in dock
    assert "transcript(log, { chips: true }).attach()" in dock
    tx = script.split("function transcript(log, opts) {", 1)[1].split("\n}\n", 1)[0]
    #: BRIEF 687: a row already drawn is not drawn again; a re-send of it (the
    #: tap's keyed re-publish of a line he talked past) only strikes it.
    assert 'stream.on("turn"' in tx and (
        "if (rows.has(row.id)) { strike(drawn.get(row.id), row); return; }" in tx)
    assert "live.has(row.run_id)" in tx, "a streamed reply is not replaced by its row"
    # A dropped message (no run) says so and leaves nothing waiting for a row.
    assert "if (!r.run_id)" in dock and "not taken" in dock and "this.t.unpend(node)" in dock
    # The only persistence is this tab's.
    for name in ("localStorage", "indexedDB", "document.cookie"):
        assert name not in dock and name not in tx


def test_one_transcript_draws_both_the_panel_and_live(script: str) -> None:
    """Task 117. The Live view's Transcript pane and the chat panel each had a
    copy of the task 51 rules; one copy is one place for them to be wrong.
    Both now construct `transcript()`, and neither draws a turn itself."""
    live = script.split('id: "live", mode: "live"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "transcript(turnsBox, { detail: true }).attach()" in live
    assert "tx.history(" in live and "tx.detach()" in live
    for own in ("addTurn", 'handlers.turn', "turn: e =>", "assistant_delta: e =>"):
        assert own not in live, f"the Live view still draws turns itself: {own}"
    assert script.count("function transcript(") == 1
    # A frame is never a line: the transcript does not subscribe to `frame`
    # unless it only draws chips from it.
    tx = script.split("function transcript(log, opts) {", 1)[1].split("\n}\n", 1)[0]
    assert 'if (opts.chips) offs.push(stream.on("frame"' in tx


def test_every_poll_honours_pause_and_a_hidden_tab(script: str) -> None:
    """Task 117. Only the shared store honoured the Pause button; six views ran
    bare `setInterval`s behind a page that said it was paused. Now one helper
    owns every interval, and it skips while paused or hidden."""
    helper = script.split("function every(ms, fn) {", 1)[1].split("\n}", 1)[0]
    assert "!hub.paused && !document.hidden" in helper
    assert script.count("setInterval(") == 1, "an interval outside every()"
    assert "setInterval(" in helper


def test_the_chat_panel_opens_folded_and_the_gate_hides_it(script: str) -> None:
    """An open floating panel sat over the bottom right of every page (the Act
    column; on a phone half the screen) in the first headless look, so it opens
    folded unless this tab opened or pinned it. And it is hidden behind the
    token gate, where it could only fail."""
    dock = script.split("const dock = {", 1)[1].split("\n};", 1)[0]
    assert 'el("aside", { id: "chatdock" }' in dock, "the panel is built open"
    assert 'getItem("hexapod.console.chatopen") === "1"' in dock
    for fn in ("function showGate(", "function hideGate("):
        assert "#chatdock" in _fn(script, fn), fn


def test_the_camera_reads_are_never_counted_as_the_robots_pulls(script: str) -> None:
    """`health.pulls` counts `faces.json` fetches as the ROBOT's (task 36): the
    console polling it once a second would have made the instrument read a
    healthy robot whatever the robot did. Every console read of it carries
    `?from=console`, which the route leaves out of the count."""
    reads = re.findall(r'"/api/perception/faces\.json[^"]*"', script)
    assert reads, "the extraction found no faces.json read"
    for r in reads:
        assert "from=console" in r, r


def test_the_radar_places_only_body_frame_bearings(script: str) -> None:
    """A camera-relative bearing is an angle the head itself can move; adding
    today's head yaw to one taken during another pan places it wrong (task 111
    D.6). The radar draws only `yaw_frame === "body"` and COUNTS the rest, so a
    reader sees that something was left out rather than a room with a hole."""
    body = _fn(script, "function radar(")
    assert 'item.yaw_frame !== "body"' in body
    assert "unplaced += 1; return;" in body
    assert "camera-only bearing, not placed" in body
    # The cone is drawn from the route's head, and not at all when it is absent.
    assert "!head.absent" in body
    assert "head_yaw_deg" not in body, "a stored head yaw is being re-applied"


def test_the_frame_blob_is_allowed_and_nothing_wider(source: str) -> None:
    """The frame is fetched with the token and shown as a `blob:` URL (an
    <img> cannot carry a header). `'self'` does not cover `blob:`, and the Room
    thumbnail had never displayed for that reason (measured, results 114 Part
    D). `img-src` gains `blob:` and `data:` alone; no other directive widens."""
    match = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', source)
    assert match
    parts = (x.strip() for x in match.group(1).split(";"))
    policy = {p.split()[0]: p.split()[1:] for p in parts if p}
    assert set(policy["img-src"]) <= {"'self'", "data:", "blob:"}
    assert "blob:" in policy["img-src"]
    for directive, srcs in policy.items():
        if directive != "img-src":
            assert "blob:" not in srcs, directive


# ------------------------------------------ Task 116: the pages "Not yet" named


def _view(script: str, vid: str) -> str:
    return script.split(f'id: "{vid}", mode: "settings"', 1)[1].split("VIEWS.push(", 1)[0]


def test_the_people_page_asks_for_a_picture_only_of_someone_unnamed(script: str) -> None:
    """The picture rule: a crop exists only for an anonymous pid (task 35 Part
    D). The page asks for one only through the unnamed half's card, only when
    the gallery says a crop is on disk, and never for a named person."""
    people = _view(script, "people")
    assert '"/api/perception/gallery"' in people
    named = people.split('fill(named,', 1)[1].split('const grid', 1)[0]
    assert "mint-crop" not in named and "apiBlob" not in named
    card = script.split("function strangerCard(", 1)[1].split("\n}\n", 1)[0]
    assert "p.crop ? mintPicture(p.pid" in card
    helper = script.split("function mintPicture(", 1)[1].split("\n}\n", 1)[0]
    assert '"/api/perception/mint-crop"' in helper
    # The blob URL is released once the picture has decoded (task 117).
    assert "URL.revokeObjectURL(url)" in helper
    assert '"/api/perception/enroll"' in card
    # A robot-name refusal is overridden only after Ryan says so.
    assert "e.detail.insistable" in card and "confirm(" in card and "send(true)" in card


def test_the_hearing_page_writes_the_console_table_and_never_the_builtins(script: str) -> None:
    hearing = _view(script, "hearing")
    assert '"/api/stt/substitutions"' in hearing and '"PUT"' in hearing
    builtin = hearing.split("fill(builtin,", 1)[1].split("const rows", 1)[0]
    assert "input" not in builtin, "the built-in table is editable on the page"
    assert "r.console" in hearing


def test_the_voice_page_sends_only_what_changed_and_clones_only_through_a_forwarder(
    script: str,
) -> None:
    """Task 119 Part E. The clone form exists, and is drawn ONLY when the brain's
    health carries `voice_clone.forwards_to`: a brain before Part D would write
    the clip on gx10-1, where nothing reads it."""
    voice = _view(script, "voice")
    assert '"/api/voice/settings"' in voice and '"PUT"' in voice
    assert "String(v) !== String(k.value)" in voice
    assert "cloneCard(clone)" in voice
    card_ = script.split("async function cloneCard(", 1)[1].split("\n}\n", 1)[0]
    gate = card_.index("if (!vc || !vc.forwards_to)")
    assert gate < card_.index('"/api/voice/clone"'), "the form is drawn before the gate"
    assert card_.index("return fill(host", gate) < card_.index("new FormData()")
    for field in ('"audio"', '"ref_text"', '"name"'):
        assert f"fd.append({field}" in card_, field
    assert "gx10-2" in card_


def test_the_danger_page_confirms_every_op_and_types_the_wipe(script: str) -> None:
    danger = _view(script, "danger")
    # Each op asks first.
    assert danger.count("confirm(") >= 3
    # The wipe: a dry run first, then only the typed phrase is sent.
    assert '{ dry_run: true }' in danger
    assert '{ confirm: phrase.value.trim() }' in danger
    assert "p.confirm_phrase" in danger
    # The app restart: a reply in flight is put to Ryan, and forced only on yes.
    assert "e.detail.runs" in danger and "restart(true)" in danger
    assert '"/api/robot/app_restart"' in danger and '"/api/session/reset"' in danger
    # The daemon wedge's repair line is shown, never run.
    assert "e.detail.repair" in danger


def test_a_person_has_one_page_and_it_is_the_organisms(script: str) -> None:
    """Task 117, "prioritise the Organism view where duplication exists". The
    Room view drew its own person page (tiles, bank, wakes, the mint crop)
    beside World's uniform one. Room now links to `#/world/person/<key>`, and
    what only Room showed -- the pictures, the wakes, the unconfirmed name --
    moved to the World page."""
    room = script.split('id: "room", mode:', 1)[1].split("VIEWS.push(", 1)[0]
    assert '"#/world/person/" + encodeURIComponent(x.key)' in room
    for gone in ("showPerson", "cropCard", "/api/perception/person", "/api/perception/frame",
                 "apiBlob("):
        assert gone not in room, f"the Room view still has its own {gone}"
    assert "cameraStrip(" in room, "the Room view draws the frame itself"
    person = script.split("function personPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "if (p.pid && !p.name)" in person and 'mintPicture(p.pid, "face")' in person
    assert 'card("Wakes")' in person and "p.provisional" in person
    assert script.count('apiBlob("/api/perception/mint-crop"') == 1, "a second crop fetch"


def test_the_top_bar_dot_is_the_worst_of_every_health_reading(script: str) -> None:
    """Task 120. The top bar's brain chip was set by Overview alone, so on every
    other page it said whatever Overview last read. It is now the worst of every
    reading `/api/health` carries (the brain, the store, this box's units, the
    engines), polled on every page through `every()`, with a popover that lists
    each reading so a colour is never all a person gets."""
    parts = script.split("function healthParts(", 1)[1].split("\n}\n", 1)[0]
    for field in ("h.status", "h.store", "h.units", "h.engines"):
        assert field in parts, f"the dot does not read {field}"
    assert '"failed"' in parts and '"active"' in parts and "e.health.ok" in parts
    worst = script.split("function worstOf(", 1)[1].split("\n}\n", 1)[0]
    assert "LEVEL_RANK" in worst
    assert "const LEVEL_RANK = { ok: 0, warn: 1, bad: 2 };" in script
    dot_ = script.split("function healthDot(", 1)[1].split("\n}\n", 1)[0]
    assert 'dot("#d-brain", worst)' in dot_ and '"console api"' in dot_, (
        "an /api/health that did not answer must read bad and say so")
    start = script.split("function startHealthDot(", 1)[1].split("\n}\n", 1)[0]
    assert "every(10000, pollHealth)" in start and "stopHealthDot()" in start
    boot = script.split("function boot(", 1)[1].split("\n}\n", 1)[0]
    # A live line, not a mention: a commented-out call still contains the text.
    assert re.search(r"^\s*startHealthDot\(\);", boot, re.M), "boot never starts the dot"
    wall = script.split('id: "overview", mode: "live"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "healthDot(h)" in wall and '"brain " + h.status' not in wall
    pop = script.split("function drawHealthPop(", 1)[1].split("\n}\n", 1)[0]
    assert 'href: "#/health"' in pop and "r.parts" in pop


def test_the_speakers_page_names_a_voice_one_turn_at_a_time(script: str) -> None:
    """Task 120. `POST /api/speakers/{id}/relabel` keys a binding by the TURN,
    because the diarizer's tags renumber and a key short of the turn is a
    standing map the next lone speaker inherits. So every form on the page sends
    the WHOLE key, built in the binder's order, never the bare tag."""
    from brain.turn import binder

    key_fn = script.split("function speakerKey(", 1)[1].split("\n}\n", 1)[0]
    assert 't.speaker_epoch + ":" + t.turn_seq + ":" + t.speaker' in key_fn
    # The JS order is the writer's order: the binder builds the same string.
    built = binder.binding_key("speaker_1", "f3484d44", 7)
    assert built == "f3484d44:7:speaker_1" and binder.SPEAKER_KEY_RE.match(built)
    form = script.split("function relabelForm(", 1)[1].split("\n}\n", 1)[0]
    assert '"/api/speakers/" + encodeURIComponent(key) + "/relabel"' in form
    # Task 124: the name is the store's; v2 section 8 has no robot consumer for
    # the frame, so the page never claims the robot was told.
    assert "session" in form and "robot was told" not in form
    page = script.split('id: "speakers", mode: "settings"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "relabelForm(key, x.session_id, load)" in page and "speakerKey(x)" in page
    assert 'x.role === "user"' in page and "x.speaker_epoch" in page
    assert "/api/state/speaker_bindings" in page and "/api/turns" in page
    assert "every(" not in page, "a poll would wipe a name being typed"


# ---------------- task 188: every session-scoped fetch names its session ----

#: The routes that read a session-scoped table or ring. `/api/turns` and
#: `/api/runs` are the store's only two tables with a `session_id` column;
#: `/api/prompt*` rows carry `said`, the first 120 characters of a turn's own
#: words; `/api/mind/speech` carries the turns' text grouped by session.
SESSION_SCOPED_ROUTES = ("/api/turns", "/api/runs", "/api/prompt",
                         "/api/mind/speech",
                         #: TASK 191: it carries the inner life's own two
                         #: turns per pass, so it is as session-scoped as
                         #: `/api/turns` and belongs under the same rule.
                         "/api/mind/inner_life")

#: How many `api("…")` calls in the bundle reach one of those routes. A CLOSED
#: COUNT and not a floor: a fourteenth call site is not necessarily wrong, but
#: it is a thing to look at, and a test that only asserted "the ones I know of
#: name a session" could not see it. Raise it here with the site's reason.
#: 13 at 188, + 1 at 191 (`transcript().passFetch`, the one site that
#: fetches the inner life's passes).
#: STILL 14 AT 649, with two sites MOVED and none added: the inner life's
#: fetch is `innerLife` now (one site for the chat, Live and the two Think
#: cards), and the runs read of "Where the time went" went to `SPEED` with its
#: card.
#: 15 AT S8: Home's Hearing row counts the voices nobody has named, from the
#: conversation's newest turns (`extra`, session `conversation`).
SESSION_SCOPED_CALL_SITES = 15


def _session_scoped_calls() -> list[tuple[int, str]]:
    """`(line number, line)` for every bundle fetch of a session-scoped route.

    `api(` AND the route, rather than the two spelled together: the Prompt
    view's fetch is `api(id ? ("/api/prompt/" + id) : ("/api/prompt/latest" +
    …))`, and a matcher keyed on `api("/api/prompt` passed by missing it --
    twelve of the thirteen sites, with the thirteenth the only one in a
    ternary. The panel definitions' `route: "/api/turns"` labels carry the
    route without `api(` and are correctly not fetches.
    """
    out = []
    for lineno, line in enumerate(BUNDLE.read_text(encoding="utf-8").splitlines(), 1):
        if "api(" in line and any(f'"{route}' in line for route in SESSION_SCOPED_ROUTES):
            out.append((lineno, line.strip()))
    return out


def test_every_session_scoped_fetch_in_the_bundle_names_its_session_task_188() -> None:
    """Ryan saw the inner life's lines in his conversation view, and the
    reason was that no call site here said which session it meant: the brain
    applied a `WHERE` only when one was named, so every one of them rendered
    all 36 sessions in the store.

    Each site now names the session it means -- `conversation` for the ones
    that are his conversation, `all` for the gate lookup that is already
    narrowed by `run_id`, and an operator's own input on the two filter
    forms. The ASSERTION IS THE ENUMERATION: a site that names none fails,
    and so does a site this count has not seen.
    """
    calls = _session_scoped_calls()
    assert len(calls) == SESSION_SCOPED_CALL_SITES, [c[0] for c in calls]
    missing = [(n, line) for n, line in calls if "session" not in line]
    assert not missing, (
        "these fetch a session-scoped route without naming a session, so the "
        f"brain decides for them: {missing}")


def test_no_fetch_in_the_bundle_spells_a_session_name_task_188() -> None:
    """The session's NAME is the brain's `BRAIN_SESSION_ID`, so no fetch here
    may carry a copy of it: `conversation` is the word the page sends, and the
    answer's own `session` field is what it displays. A copy would be a second
    place to change, and the kind that goes wrong quietly -- the hidden
    session's name is three characters away from the conversation's.

    The assertion is over the VALUES the fetches pass, not over the file: the
    word `reachy` is also the robot's display name in a transcript line
    (`"reachy" + ...`), and the first draft of this test failed on that, which
    is the difference between the name of a session and the name of a robot.
    """
    values = set()
    for _lineno, line in _session_scoped_calls():
        for match in re.finditer(r"session:\s*([^,}]+)", line):
            values.add(match.group(1).strip())
    assert values, "the matcher found no session values, so it is not a matcher"
    allowed = {'"conversation"', '"all"', '"inner_life"', "want",
               "sess.value.trim()", "f.session.value.trim()"}
    assert values <= allowed, values - allowed
    # And the hidden session is named nowhere in the page at all: there is no
    # inner-life surface, and one may not appear by a literal.
    assert "reachy-iv" not in BUNDLE.read_text(encoding="utf-8")


def test_the_transcripts_live_events_are_filtered_by_session_task_188() -> None:
    """The HISTORY read was only half of it.

    `/api/turns` is what an opening page reads; these four SSE events are how
    a turn reaches a page that is already open, and `transcript()` drew every
    one of them whatever session it belonged to -- so with the history read
    fixed the inner life's reply would still have arrived live in the
    conversation view. One stream serves every client by contract
    (`docs/contracts/console-api.md`, Event stream), so the filter has to be
    at the consumer, and `events.py` puts a `session` on every frame it
    publishes and the `turn` event IS the `turns` row.

    The assertion is that all four subscriptions go through the one wrapper,
    not that three of them do.
    """
    text = BUNDLE.read_text(encoding="utf-8")
    start = text.index("    attach() {")
    block = text[start:text.index("detach()", start)]
    subs = re.findall(r'stream\.on\("(\w+)",\s*(\w+)\(', block)
    #: BRIEF 593 adds `noticed`, through the same wrapper.
    #: BRIEF 691: and the chat log's three quiet lines, through the same wrapper.
    assert {name for name, _ in subs} == {"turn", "assistant_delta", "run_state", "noticed",
                                          "liveliness", "afterthought", "remark",
                                          "frame"}, subs
    assert {wrapper for _, wrapper in subs} == {"keep"}, subs
    # And the wrapper decides on the scope rather than on the event's name.
    assert "if (t.keeps(d)) fn(d)" in block


# ------------- task 191: the inner life in the chat, collapsed by default ---
#
# RYAN-DECISIONS 75: "the inner voice should be visible elsewhere in the
# console for review, or maybe in the chat but a minimized by default that
# could be expanded." The server's half of these claims is tested by calling
# the function (`test_console_mind_views.py`); this is the page's half, and it
# is asserted over the SOURCE because there is no JavaScript engine on this box
# -- recorded as a limit of the method, not as a property of the code.


def _transcript_block() -> str:
    return BUNDLE.read_text(encoding="utf-8").split(
        "function transcript(log, opts) {", 1)[1].split("\n}\n", 1)[0]


def test_a_pass_is_collapsed_by_default_in_the_bundle_task_191() -> None:
    """THE MUTANT THIS CATCHES is an entry that renders expanded.

    There are exactly two ways to write one: a literal `open` state, or a
    starting set that is not empty. Both are asserted against. The open state
    is read from `ivOpen.has(...)` and from nothing else, the set comes from
    `ivOpenLoad()` whose every failure path returns `new Set()`, and the
    disclosure's `aria-expanded` is derived from the same variable rather than
    being a second decision that could disagree with the class.
    """
    tx = _transcript_block()
    assert "const open = ivOpen.has(key);" in tx
    # The ONLY reader of the open state in the renderer.
    reads = re.findall(r"ivOpen\.has\(", tx)
    assert len(reads) == 1, reads
    # Nothing opens an entry by a literal.
    for literal in ('class: "msg iv open"', "open: true", 'open: "open"',
                    '"aria-expanded": "true"', "ivOpen.add(key);\n"):
        assert literal not in tx, f"an entry is opened by a literal: {literal}"
    # The class, the marker and the ARIA state are all the one variable.
    assert 'el("div", { class: "msg iv" + (open ? " open" : "") }' in tx
    assert '"aria-expanded": open ? "true" : "false"' in tx
    # And every failure path of the loader is the EMPTY set, so a viewer with
    # no storage sees exactly the default.
    script = BUNDLE.read_text(encoding="utf-8")
    loader = script.split("const ivOpenLoad = () => {", 1)[1].split("\n};", 1)[0]
    assert "catch (e) { return new Set(); }" in loader
    assert "try {" in loader


def test_the_expanded_set_is_a_wrapped_per_viewer_convenience_task_191() -> None:
    """The brief: a `localStorage` convenience, wrapped, NEVER shared state.

    Both accessors are inside a `try`, the stored value is validated as an
    array of strings before it is used (a hand-edited or half-written entry is
    not allowed to throw inside the renderer), and it is bounded so it cannot
    grow without limit in a browser that never clears it.
    """
    script = BUNDLE.read_text(encoding="utf-8")
    loader = script.split("const ivOpenLoad = () => {", 1)[1].split("\n};", 1)[0]
    saver = script.split("const ivOpenSave = set => {", 1)[1].split("\n};", 1)[0]
    for name, block in (("load", loader), ("save", saver)):
        assert "try {" in block and "catch (e)" in block, name
        assert "localStorage" in block, name
    assert "Array.isArray(list)" in loader and 'typeof x === "string"' in loader
    assert "slice(-IV_OPEN_MAX)" in loader and "slice(-IV_OPEN_MAX)" in saver
    assert "const IV_OPEN_MAX = 200;" in script
    #: It holds `run_id`s and nothing a pass THOUGHT. The guard is over what is
    #: put in, which is the only thing the page controls: the set is keyed by
    #: the entry's key and no text ever reaches it.
    tx = _transcript_block()
    for add in re.findall(r"ivOpen\.(?:add|delete)\(([^)]*)\)", tx):
        assert add.strip() == "key", add


def test_the_chat_merges_his_turns_and_the_passes_by_ts_task_191() -> None:
    """"The two streams are merged by `ts`" (brief step 1).

    Drawing one read and then the other would put every pass below every one
    of his lines whatever the clock said. Both reads go into one list, which
    is sorted by `ts` before anything is drawn, and the inner-life read is
    allowed to fail without taking his conversation with it.
    """
    tx = _transcript_block()
    history = tx.split("history(limit, session) {", 1)[1].split("\n    },", 1)[0]
    assert "Promise.all([" in history and "t.passFetch(limit)" in history
    assert ".catch(() => null)" in history, \
        "a failed inner-life read must not take the conversation with it"
    assert "items.sort(" in history and "localeCompare" in history
    # Drawn only after the sort: no `onRow`/`onPass` call above it.
    before, after = history.split("items.sort(", 1)
    assert "item[2]()" in after and "item[2]()" not in before
    assert "t.onRow(row)" in before and "t.onPass(entry)" in before, \
        "both streams are QUEUED above the sort, which is the point"


def test_the_passes_fetch_names_the_word_and_never_the_session_task_191() -> None:
    """188's rule, applied to the second session: the page sends `inner_life`
    and displays the name the answer carries. One fetch site."""
    script = BUNDLE.read_text(encoding="utf-8")
    sites = [line.strip() for line in script.splitlines()
             if "api(" in line and '"/api/mind/inner_life' in line]
    assert len(sites) == 1, sites
    assert 'session: "inner_life"' in sites[0]
    assert "t.ivScope = r.session" in script, \
        "the page learns the session's NAME from the answer, never from a literal"


def test_the_event_stream_asks_for_the_two_sessions_by_their_words_task_191() -> None:
    """TASK 191 STEP 0's CLIENT HALF. The stream used to ask for nothing, so
    the brain sent every session's events and the page dropped them after they
    had crossed the wire. It now names its scope -- the two WORDS, never a
    name, and never `all`."""
    script = BUNDLE.read_text(encoding="utf-8")
    url = next(line for line in script.splitlines() if '"/api/events"' in line and "qs(" in line)
    assert 'session: "conversation,inner_life"' in script
    assert "session" in url or 'session: "conversation,inner_life"' in script
    starter = script.split("  start() {", 1)[1].split("\n  },", 1)[0]
    assert 'session: "conversation,inner_life"' in starter, starter
    assert '"all"' not in starter


def test_nothing_of_a_pass_streams_into_the_chat_task_191() -> None:
    """A pass arrives COLLAPSED, and only as a collapsed entry.

    `turn` is the one event with a second destination; `assistant_delta` and
    `run_state` are given none, so the robot's private thinking can never type
    itself into a live bubble in his chat. The assertion is over which
    subscriptions pass an `inner` handler, which is a closed set of one.
    """
    tx = _transcript_block()
    block = tx[tx.index("    attach() {"):tx.index("detach()", tx.index("    attach() {"))]
    #: Balanced-paren scan, because a handler is an arrow function with its own
    #: parentheses and `[^,)]+` cannot see past them -- the first draft of this
    #: matched nothing and read it as "no event has a second destination",
    #: which is a passing assertion about a broken matcher.
    withinner, named = [], []
    for match in re.finditer(r'stream\.on\("(\w+)",\s*keep\(', block):
        named.append(match.group(1))
        depth, commas, i = 1, 0, match.end()
        while depth:
            char = block[i]
            depth += (char == "(") - (char == ")")
            if depth == 1 and char == ",":
                commas += 1
            i += 1
        if commas:
            withinner.append(match.group(1))
    #: BRIEF 691: the three quiet lines have no inner-life handler.
    assert named == ["turn", "assistant_delta", "run_state", "noticed",
                     "liveliness", "afterthought", "remark", "frame"], named
    assert withinner == ["turn"], withinner
    assert "d => t.onPassTurn(d)" in block
    # And the held-events replay makes the SAME two-destination decision, so a
    # pass during the opening round trip is not silently dropped.
    assert "else if (pair[2] && t.isInner(pair[1])) pair[2](pair[1]);" in tx


def test_the_collapsed_line_comes_from_the_server_task_191() -> None:
    """The line is the `mind.inner_life` row's, built in `mind_views` from its
    counts. The page RENDERS `entry.line` and never composes one: a second
    place that turned counts into words would be a second vocabulary, and the
    words are Ryan's ("a feeling", "a note", "a question")."""
    tx = _transcript_block()
    assert 'entry.line || "inner life"' in tx
    for word in ("1 note", "feeling", "question", "reflection"):
        assert word not in tx, f"the page composes the line itself: {word}"


# ------------- brief 649: the console draws what is already served ----------
#
# Decisions 248 and 250. Ryan: "All robot functions should live on the Organism
# view. As much as possible should live on all three levels, in different
# levels of detail. Ideally something shouldn't be orphaned on the lowest level
# without some summary information bubbling up at all levels." The plan is
# `docs/tasks/drafts/console-organism-refinement.md`; these arms hold its four
# faults fixed and its three-level rule in force. They read the SOURCE, as the
# 191 arms above do, for the reason those give: no JavaScript engine on the
# box that runs this suite.

STORE_SCHEMA = REPO_ROOT / "brain" / "src" / "brain" / "store" / "schema.sql"


def _run_states() -> set[str]:
    """The states a `runs` row can hold, read off the store's own CHECK."""
    schema = STORE_SCHEMA.read_text(encoding="utf-8")
    lists = re.findall(r"state\s+TEXT NOT NULL CHECK \(state IN \(([^)]*)\)\)", schema)
    mine = [found for found in lists if "'STREAMING'" in found]
    assert len(mine) == 1, lists
    return set(re.findall(r"'([A-Z]+)'", mine[0]))


def test_the_act_stage_turns_red_on_a_run_that_ended_in_error(script: str) -> None:
    """THE FAULT: the Act stage tested the last run's state against "failed",
    a word no `runs` row can hold, so its dot could never turn red. The word
    is the store's own now, and this arm reads the store's CHECK to hold it
    there: a state renamed in the schema fails here, not on the robot.

    SEEN TO FAIL on the pre-649 bundle (`last_run_state === "failed"`).
    """
    states = _run_states()
    assert states == {"PENDING", "STREAMING", "FINAL", "SILENT", "ABORTED", "ERROR"}, states
    word = re.search(r'\nconst RUN_ERROR = "([A-Z]+)";', script)
    assert word and word.group(1) in states, "the page's error word is not a run state"
    fault = script.split("const FAULT = {", 1)[1].split("\n};", 1)[0]
    assert "act: d => d.last_run_state === RUN_ERROR" in fault
    # No comparison of the last run's state to a word the engine never writes,
    # anywhere in the bundle.
    compared = set(re.findall(r'last_run_state === "([^"]*)"', script))
    assert compared <= states, compared - states
    # The node's class is that predicate's answer, and red wins over green.
    draw = _fn(script, "function drawNode(")
    assert "const fault = FAULT[n.id] ? FAULT[n.id](dom) : false;" in draw
    assert 'c.dot.className = "dot " + (fault ? "bad" :' in draw
    # The live half reads the same word: an errored run flashes Act red.
    flow = _fn(script, "function flowFor(")
    assert 'if (ev.name === "run_state") return d.state === RUN_ERROR ? "!act" : "@act";' in flow


def test_a_pass_on_the_robots_own_session_draws_no_kept_dot(script: str) -> None:
    """THE FAULT: a turn written by a thinking pass drew "Act to Remember", as
    if a reply had been kept. `turn` now asks whose session the row is on
    first, and a pass rings Think instead; nothing else of a pass (its deltas,
    its run states) travels a wire at all, where its deltas used to draw the
    robot speaking.

    The session's names are LEARNED from the brain's answers (188's rule), so
    the arm also holds the two places they are learned and that neither is a
    literal. SEEN TO FAIL on the pre-649 bundle (`return "kept"` for every
    `turn`).
    """
    flow = _fn(script, "function flowFor(")
    assert 'if (ev.name === "turn") return own ? "~think" : "kept";' in flow
    assert flow.count('"kept"') == 1, "a second path draws the kept dot"
    assert flow.index("const own = ownPass(d);") < flow.index('ev.name === "turn"')
    # Everything else of a pass is refused BEFORE the frame and delta branches.
    refused = flow.index("if (own) return null;")
    assert refused < flow.index('ev.name === "frame"') < flow.index('ev.name === "assistant_delta"')
    assert refused < flow.index('ev.name === "run_state"')
    own = script.split("const ownPass = d =>", 1)[1].split("\n};", 1)[0]
    assert "if (s && SESSIONS.inner) return s === SESSIONS.inner;" in own
    assert "if (s && SESSIONS.conversation) return s !== SESSIONS.conversation;" in own
    assert "const SESSIONS = { conversation: null, inner: null };" in script
    # Learned, never spelt: one writer each, both reading the brain's answer.
    assert script.count("SESSIONS.inner = ") == 1 and "SESSIONS.inner = r.session;" in script
    assert script.count("SESSIONS.conversation = ") == 1
    #: The conversation's name is the one `/api/turns` answers for the scope
    #: word, and NOT the store's session the chip shows: on the live brain
    #: (`/health`, 2026-11-26) that was `2026-11-26` while every turn of the
    #: conversation was on `reachy`, so a chip-learned name called each of
    #: his replies a pass until the inner session was learned.
    chip = _fn(script, "function sessionChip(")
    assert "(h.brain || {}).session_id" in chip and "SESSIONS" not in chip
    assert ('if (want === "conversation" && r && typeof r.session === "string") '
            "SESSIONS.conversation = r.session;") in script
    # A ring is drawn as a ring: `~` is the organism's own prefix for one.
    org = script.split("function organism(", 1)[1].split("\n}\n", 1)[0]
    assert 'if (name[0] === "~") { nodeFlash(name.slice(1), "ring"); return; }' in org


def test_the_four_stream_events_that_moved_nothing_move_the_map(script: str) -> None:
    """THE FAULT: `noticed`, `job`, `knob` and `integration` all arrived on the
    stream and the map ignored them. Each now moves the stage it belongs to:
    something noticed rings Think, a job's row (the night's steps among them)
    flashes Remember, a setting flashes the stage whose card draws it, and an
    outside service flashes Act, red when it has gone."""
    from brain.console.events import CONTRACT_EVENTS, EXTRA_EVENTS

    flow = _fn(script, "function flowFor(")
    listened = script.split('for (const name of ["hello"', 1)[1].split("]) {", 1)[0]
    for name, moves in (("noticed", 'return "~think";'), ("job", "return jobFlow(d);"),
                        ("knob", 'return st ? "@" + st : null;'),
                        ("integration", '"!act" : "@act";')):
        assert name in CONTRACT_EVENTS + EXTRA_EVENTS, name
        assert f'"{name}"' in listened, f"the stream does not listen for {name}"
        lines = [ln for ln in flow.splitlines() if f'ev.name === "{name}"' in ln]
        assert len(lines) == 1 and moves in lines[0], (name, lines)
    assert "const st = stageOfKnob(d.name);" in flow
    assert "d.reachable === false" in flow


#: BRIEF 684: the body `jobFlow` must have, so the Python reading of it below
#: is a reading of the page and not of a second copy of the rule.
JOB_FLOW_BODY = (
    '  if (JOB_FAULTS.has(d.last_status)) return "!remember";\n'
    '  return NIGHT_JOB.test(String(d.key || "")) ? "@remember" : null;'
)


def _job_flow(script: str):
    """`jobFlow` as the page has it: its regex and fault words read out of
    the bundle, its body held to `JOB_FLOW_BODY`."""
    assert _fn(script, "function jobFlow(d) {").strip("\n") == JOB_FLOW_BODY
    night = re.search(r"\nconst NIGHT_JOB = /(.+)/;\n", script)
    assert night, "the page names no NIGHT_JOB"
    faults_src = script.split("\nconst JOB_FAULTS = new Set([", 1)[1].split("]);", 1)[0]
    faults = set(re.findall(r'"([a-z_]+)"', faults_src))
    pattern = re.compile(night.group(1))

    def flow(row: dict[str, Any]) -> str | None:
        if row.get("last_status") in faults:
            return "!remember"
        return "@remember" if pattern.search(str(row.get("key") or "")) else None

    return flow, faults


def test_a_clean_interval_jobs_start_and_end_pulse_nothing(script: str) -> None:
    """BRIEF 684, THE FAULT: every write of a `jobs` row is a `job` event and
    the page flashed Remember for each, so fifteen interval jobs at 1-2 s
    drew about eight flashes a second of nothing being remembered. A clean
    interval run's start (`running`) and end (`success`), and its held or
    skipped fires, now map to no pulse. SEEN TO FAIL on ec62e0e5, where the
    `job` line is `return "@remember";` and `jobFlow` does not exist."""
    from brain.mind_loop import timers
    from brain.scheduler import ledger as L

    flow = _fn(script, "function flowFor(")
    lines = [ln.strip() for ln in flow.splitlines() if 'ev.name === "job"' in ln]
    assert lines == ['if (ev.name === "job") return jobFlow(d);'], lines
    job_flow, _ = _job_flow(script)
    for status in (L.RUNNING, L.SUCCESS, L.HELD, L.SKIPPED):
        for key in (timers.JOB, "mind_subconscious", "briefing_fetch"):
            assert job_flow({"key": key, "schedule": "every 1s", "last_status": status}) is None, (
                key, status)


def test_a_failed_job_pulses_remember_as_a_fault(script: str) -> None:
    """BRIEF 684: a job that ended `error` (it raised, timed out, or was
    reconciled as killed mid-run) or `unavailable` (decision 250: its
    dependency was not there) flashes Remember RED, interval or not. The
    fault words are the ledger's own, and no other status is one."""
    from brain.scheduler import ledger as L

    job_flow, faults = _job_flow(script)
    assert faults == {L.ERROR, L.UNAVAILABLE}, faults
    for key in ("mind_timers", "nightly:episodic@2026-11-27", "briefing_summarize"):
        assert job_flow({"key": key, "last_status": L.ERROR}) == "!remember", key
        assert job_flow({"key": key, "last_status": L.UNAVAILABLE}) == "!remember", key
    for status in (L.RUNNING, L.SUCCESS, L.SKIPPED, L.HELD, L.MISFIRE):
        assert status not in faults, status
    # `!` is the organism's own prefix for a red flash.
    org = script.split("function organism(", 1)[1].split("\n}\n", 1)[0]
    assert 'if (name[0] === "!") { nodeFlash(name.slice(1), "bad-flash"); return; }' in org


def test_the_nights_jobs_pulse_remember(script: str) -> None:
    """BRIEF 684: the night's jobs keep their pulse, start and end: each
    step's stamp row (`mind.nightly.stamp_name`, nightly and weekly) and the
    scheduler's own night jobs (the window, its resume, the once-run)."""
    import datetime as dt

    from brain.scheduler import ledger as L
    from brain.scheduler import nightly as N
    from mind.nightly import stamp_name

    job_flow, _ = _job_flow(script)
    day = dt.date(2026, 11, 27)
    keys = (stamp_name("episodic", day), stamp_name("reflect", day, cadence="weekly"),
            N.WINDOW_JOB, N.RESUME_JOB, N.ONCE_JOB)
    for key in keys:
        for status in (L.RUNNING, L.SUCCESS, L.SKIPPED):
            assert job_flow({"key": key, "last_status": status}) == "@remember", (key, status)
    # A day-time job whose name merely CONTAINS the word is not the night's.
    assert job_flow({"key": "mind_nightly_echo", "last_status": L.SUCCESS}) is None


def test_the_session_chip_is_filled_on_every_page(script: str) -> None:
    """THE FAULT: Live > Overview alone set the session chip, so every other
    page read "session -" until Overview had been opened. The chip is filled
    by the health dot's own read, which `boot` starts and `every()` repeats on
    every page (task 120), and Overview sets nothing of its own."""
    dot_ = _fn(script, "function healthDot(")
    assert "sessionChip(h);" in dot_
    assert dot_.index("if (h && !err) {") < dot_.index("sessionChip(h);")
    chip = _fn(script, "function sessionChip(")
    assert 'const c = $("#c-session");' in chip
    assert script.count("#c-session") == 1, "a second writer of the session chip"
    wall = script.split('id: "overview", mode: "live"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "c-session" not in wall and "healthDot(h)" in wall
    start = _fn(script, "function startHealthDot(")
    assert "pollHealth();" in start and "every(10000, pollHealth)" in start


# ------------------------------------------------ 649: the three-level rule

#: The cards with a page and no figure on the map, BY NAME, each with the
#: reason the bundle gives (`nofig:`). The plan's own two: SOUL.md is a file
#: read once at boot, and "Kinds of thought" is an index of the other cards.
#: A third is a ruling, not an edit.
#: BRIEF 686 moved the Soul card under Remember, the brief's place for it.
NO_FIGURE = {("remember", "Soul"), ("think", "Kinds of thought")}

#: The two mind-domain pages (`#/think/<domain>`) whose card is not the
#: domain's own `mindSection`: both are prefix scans with a card of their own.
MIND_PAGE_CARDS = {"curiosity": "Curiosities", "reverie": "Reverie"}


def _node_rows(script: str) -> dict[str, tuple[list[str], list[str]]]:
    """`{stage: (rows the poll feeds, rows a card feeds)}` out of `NODES`."""
    block = script.split("const NODES = [", 1)[1].split("\n];", 1)[0]
    out: dict[str, tuple[list[str], list[str]]] = {}
    for found in re.finditer(
            r'\{ id: "([a-z]+)", label: "[A-Za-z]+", rows: \[([^\]]*)\],\s*fed: \[([^\]]*)\] \}',
            block):
        out[found.group(1)] = (re.findall(r'"([^"]+)"', found.group(2)),
                               re.findall(r'"([^"]+)"', found.group(3)))
    return out


def test_every_page_under_home_has_a_card_and_a_map_figure(script: str) -> None:
    """THE THREE-LEVEL RULE (decision 248), so a future orphan fails the suite.

    Every page under Home is a section of `DOMAINS` (a page) with a summary
    (a card: `test_every_section_has_a_summary_and_its_own_address`) and it
    NAMES THE FIGURE ON THE MAP that carries it: `fig: "<row>"` for a row the
    overview poll feeds, or `fig: ["<row>", from]` for a row the card feeds
    from its own read. A section with neither fails here unless it is one of
    the two the plan exempts by name and it says why.

    And the other direction: every figure a card is meant to feed has exactly
    one feeder, every page that is a view of its own (`nav: false`) hangs
    under a section, and every mind-domain page has a card.
    """
    from brain.console.domain_views import DOMAIN_NAMES

    nodes = _node_rows(script)
    assert tuple(nodes) == DOMAIN_IDS, "the extraction does not see the six nodes"
    sections = _domain_sections(script)
    cells = script.split("const CELL = {", 1)[1].split("\n};", 1)[0]
    exempt = set()
    for domain, rows in sections.items():
        poll, fed = nodes[domain]
        assert not set(poll) & set(fed), f"{domain}: one label, two sources"
        cell = cells.split(f"\n  {domain}: {{", 1)[1].split("\n  },", 1)[0].split("\n  }", 1)[0]
        for label in poll:
            assert f'"{label}": [' in cell, f"{domain}'s map row {label!r} has no reader"
        feeders: dict[str, list[str]] = {}
        for title, src in rows:
            named = re.search(r'\bfig: "([^"]+)"', src)
            feeds = re.search(r'\bfig: \["([^"]+)", ', src)
            if (domain, title) in NO_FIGURE:
                assert re.search(r'\bnofig: "[^"]{30,}"', src), f"{title} does not say why"
                assert not named and not feeds, f"{title} is exempt and names a figure"
                exempt.add((domain, title))
                continue
            assert "nofig:" not in src, f"{domain} / {title} exempts itself"
            assert named or feeds, (
                f"{domain} / {title} is a page with a card and NO figure on the map: "
                "name the row that carries it (`fig:`), or it is an orphan")
            assert not (named and feeds), f"{domain} / {title} names two figures"
            if named:
                assert named.group(1) in poll + fed, (
                    f"{domain} / {title} names {named.group(1)!r}, "
                    f"which {domain}'s node does not draw")
            else:
                assert feeds.group(1) in fed, (
                    f"{domain} / {title} feeds {feeds.group(1)!r}, "
                    f"which {domain}'s node does not draw")
                feeders.setdefault(feeds.group(1), []).append(title)
        for label in fed:
            assert len(feeders.get(label, [])) == 1, (
                f"{domain}'s map row {label!r} is fed by {feeders.get(label, [])}")
    assert exempt == NO_FIGURE, NO_FIGURE - exempt

    # A fed figure is read where its card is read, handed to the node, and
    # says so before the read lands rather than showing a dash that reads as
    # "no such thing".
    glances = script.split("function glances(", 1)[1].split("\n}\n", 1)[0]
    assert "if (fed && Array.isArray(sec.fig)) fed(b.domain, sec.fig[0]," in glances
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "(domain, label, text) => org.feed(domain, label, text)" in home
    draw = _fn(script, "function drawNode(")
    assert "for (const label of n.fed) {" in draw and "not read yet" in draw

    # Level three to level two: a page that is a view of its own hangs under
    # a section, so it has that section's card and figure.
    hung = {vid for rows in sections.values() for _, src in rows for vid in _views_drawn(src)}
    own_pages = re.findall(r'VIEWS\.push\(\{ id: "([a-z]+)", mode: "home", nav: false', script)
    assert own_pages, "the extraction found no domain pages"
    for vid in own_pages:
        assert vid in hung, f"the {vid} page hangs under no card"
    # And every kind of thought the route serves has a card.
    block = script.split("const DOMAINS = [", 1)[1].split("\n];", 1)[0]
    titles = {t for rows in sections.values() for t, _ in rows}
    for name in DOMAIN_NAMES:
        assert (f'mindSection("{name}"' in block
                or MIND_PAGE_CARDS.get(name) in titles), f"#/think/{name} has no card"


#: The addresses of the cards 649 folded into another, and the card that
#: answers at each now. Transcribed, so a `was` dropped later fails here.
FOLDED = {
    "perceive": {"describes": "Scene"},
    "feel": {"mood-now": "Mood", "valence": "Mood", "arousal": "Mood", "rest": "Rest and sleep"},
    "think": {"rhythm-row": "Rhythm", "preoccupation-row": "Preoccupation",
              "domains": "Kinds of thought"},
    "act": {"first-sound": "Speed", "time-to-first-token": "Speed",
            "total-run-time": "Speed", "where-the-time-went": "Speed",
            "body-pose": "Head and gaze"},
    #: SLICE 6: the row page of `mind.people` became the People it knows card.
    "remember": {"chapters": "Episodes", "people": "People it knows"},
}

#: The cards 649 added, by stage: each is "served and not drawn" in the plan.
ADDED = {
    "world": {"Comings and goings", "Music", "Seen activities"},
    "perceive": {"Was that for me?", "Body senses", "Faces", "Scene"},
    "feel": {"What moved it", "Rest and sleep", "Body feel", "Tastes", "Interests"},
    "think": {"Its own thinking", "Noticed", "Goals", "Beliefs",
              "Agenda", "Speaking up", "Questions for him",
              "What he answers", "Realizations", "Rituals", "Its own activities",
              "Expectation"},
    "act": {"Speed", "Voice and sounds", "Head and gaze", "Movement limits", "Tools",
            "Expression"},
    "remember": {"Last night", "Links", "Store", "Recall", "People it knows", "Notes"},
}


def test_a_card_that_took_another_in_answers_at_its_old_address(script: str) -> None:
    """The chart-only cards merged into Mood and Speed; the Rhythm row,
    Chapters and Body pose folded into the card beside them; the loose Quiet
    card went. No address is left pointing nowhere: the card that took one in
    answers at it (`was`), and the router tries a section's own address first."""
    sections = _domain_sections(script)
    for domain, olds in FOLDED.items():
        by_title = dict(sections[domain])
        slugs = {_slug(title, src) for title, src in sections[domain]}
        for old, title in olds.items():
            assert title in by_title, f"{domain} has no {title} card"
            assert old in _was(by_title[title]), f"#/{domain}/{old} no longer lands on {title}"
            assert old not in slugs, f"{old} is still a card of its own"
    for domain, titles in ADDED.items():
        assert titles <= {t for t, _ in sections[domain]}, (domain, titles)
    routes = script.split("for (const spec of DOMAINS) {", 1)[1].split("\n}\n", 1)[0]
    assert "all.find(x => (x.sec.was || []).includes(path[0]))" in routes
    assert routes.index("x.slug === path[0]") < routes.index("x.sec.was")
    # The Quiet card is gone from Home, and what it read is drawn by a card.
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert '"Quiet"' not in home and '"engagement"' not in script
    glance = _fn(script, "function addressingGlance(")
    for field in ("addressing", "addressed_by", "overheard_since_open"):
        assert f'ovRow(o, "quiet", "{field}"' in glance, field


def test_a_faculty_that_is_switched_off_says_so_from_the_brains_own_report(
    script: str,
) -> None:
    """A card for a faculty whose switch is off says "switched off", and the
    switch's state is read from what the running brain reports, never assumed
    and never a default. Each card below reads one named field of the health
    reading or of the knobs, and draws the one `offLine`."""
    from brain.mind_loop import inner_life

    off = script.split("const offLine = why =>", 1)[1].split(";\n", 1)[0]
    assert '"switched off"' in off
    # The inner life registers its job only when its switch is on, and the
    # brain lists what it registered by name: the page holds the WRITER's name.
    assert f'const INNER_LIFE_JOB = "{inner_life.JOB}";' in script
    job = _fn(script, "function jobOn(")
    assert "if (mind.enabled === false) return false;" in job
    assert "(mind.jobs || {}).registered" in job
    assert "reg.includes(job) : null;" in job, "an unknown reads as on or as off"
    for fn, reading in (
            ("function addressingGlance(", "((healthNow || {}).gates || {}).addressing"),
            ("function thinkingGlance(", "jobOn(d.health, INNER_LIFE_JOB)"),
            ("function noticedGlance(", "sub.enabled === false"),
            ("function headGlance(", "gazeOff()"),
            ("function nightGlance(", "n.enabled === false"),
            ("function voiceGlance(", 'knobVal(d, "robot.beeps")')):
        body = _fn(script, fn)
        assert reading in body, f"{fn} does not read {reading}"
        assert "offLine(" in body, f"{fn} cannot say it is switched off"
    gaze = script.split("const gazeOff = () =>", 1)[1].split("\n};", 1)[0]
    assert "b.orient === null" in gaze
    # The health reading the cards consult has ONE writer, the top bar's dot.
    assert script.count("healthNow = ") == 2, "a second writer of the health reading"
    dot_ = _fn(script, "function healthDot(")
    assert "healthNow = h;" in dot_


def test_the_inner_life_is_fetched_through_one_function_brief_649(script: str) -> None:
    """191's rule kept through 649: the chat, Live's transcript and the two
    Think cards all read the passes through `innerLife`, so there is still one
    site that names the scope word and one that learns the session's name."""
    assert script.count("innerLife(") == 2, "a caller beside the transcript and the cards"
    assert ("return innerLife(limit).then(r => "
            "{ t.ivScope = r.session || t.ivScope; return r; });") in script
    assert 'const innerNow = () => cached("inner", 10000, () => innerLife(40));' in script
    for card_ in ("Its own thinking", "Noticed"):
        src = dict(_domain_sections(script)["think"])[card_]
        assert "load: mindLoad" in src and 'route: "/api/mind/inner_life"' in src


# ------------------------------- 649 slice 2: the one poll serves the map
#
# Slice 1 drew 22 of the map's figures from the cards' own reads, every two
# minutes and on Home only, because `/api/overview` served none of them. The
# plan's 7.1 widened the poll; these arms hold the page to it: a figure the
# poll serves is read from the poll, and a card feeds one only where the
# reading is in no store row the poll can reach, by name and with its reason.

#: The figures a card still feeds from its own read, BY NAME, each with why
#: the overview poll cannot serve it. Transcribed: another is a ruling (or a
#: server gap worth closing), not an edit.
#:
#: SLICE 3 ADDED THREE, on the brief's own provision ("extend `/api/overview`
#: additively only if the figure can be had inside its one-query-per-table
#: rule; otherwise the card feeds it"). Each is the newest of some `gateway`
#: ledger rows, and the poll's one `ledger` read is perception's newest rows:
#: a second source is a second query on the table. Hearing's counts of the
#: day did fit (the poll's one `turns` read) and are poll fields.
SLICE_3_FED = {
    "senses": "the body's sound bearings and touches are `gateway` ledger rows, and "
              "the poll's one ledger read is perception's",
    "expressed": "the emotions and tones sent to the body are `gateway` ledger rows",
    "recalled": "a recall is a `gateway` ledger row",
}
#: SLICE 4 ADDED TWO, on the same provision. "questions" was a poll ROW that
#: was a dash for ever (`think.questions_n` is `null` with its reason): the
#: count is a second query on `state`, so its route's card feeds it.
SLICE_4_FED = {
    "questions": "the curiosities it keeps to ask him are `state` rows, one each, read "
                 "by their status: a second query on `state`, where the poll reads it "
                 "once by exact key",
    "spoke up": "its newest act of its own is a `social` ledger row, and the poll's "
                "one ledger read is perception's",
}
#: SLICE 5 ADDED TWO, on the same provision. Its other five cards name
#: figures the poll has served since slice 2 (rest, arrived, music, last
#: describe, tools).
SLICE_5_FED = {
    "release": "the countdown to the mute coming off is the brain's own derivation "
               "from his last departure (`presence.due_leave`), walked by event on "
               "every tick and stored nowhere: queries the poll does not make",
    "new ids": "the face ids created today are one event's rows counted by the day; "
               "the poll's one ledger read is the newest rows of everything "
               "perception wrote, which is minutes of them and not a day",
}
#: SLICE 6 ADDED ONE, on the same provision. Ten of its eleven cards name a
#: figure the poll serves (eight new ones, from `state` rows the one read
#: takes by exact key, and `people` and `agenda`, which it served already).
SLICE_6_FED = {
    "realizations": "the loom's open realizations are `state` rows, one each under a "
                    "key prefix, as the curiosities are: a scan, where the poll reads "
                    "`state` once by exact key",
}
#: The seven readers slice 5's cards ask their routes through.
SLICE_5_READS = ("restLoad", "muteLoad", "comingsLoad", "musicLoad", "sceneLoad", "facesLoad",
                 "usageLoad")
CARD_FED = {
    "world": {},
    "perceive": {"senses": SLICE_3_FED["senses"], "new ids": SLICE_5_FED["new ids"]},
    "feel": {},
    "think": {
        **SLICE_4_FED,
        **SLICE_6_FED,
        "decided": "the newest decision is a `route` or `intent` ledger row, and "
                   "the poll's one ledger read is perception's",
        "told": "the last prompt is held in memory by the assembler, in no store row",
        "curiosities": "one `state` row each under a key prefix: a scan, where the "
                       "poll reads `state` once by exact key",
    },
    "act": {
        "first sound": "a series drawn from the gateway's ledger rows",
        "voice": "a setting's truth is the running process's value, which "
                 "`/api/knobs` overlays on the stored row",
        "expressed": SLICE_3_FED["expressed"],
        "release": SLICE_5_FED["release"],
    },
    "remember": {
        "topic pages": "one `state` row per page under a key prefix",
        "links": "the same rows as the topic pages",
        "store": "the size of the database file, which `/api/health` reads",
        "recalled": SLICE_3_FED["recalled"],
    },
}

#: The fourteen figures slice 1 fed from a card that the poll serves now:
#: the map row, its stage, and the overview field the row reads. Two took the
#: plan's own name on the way: Hearing's figure was "second pass" (a latency,
#: which stays on its card) and is "last heard"; Conversation's was "last
#: turn" and is "last spoke".
MOVED_TO_THE_POLL = {
    "last heard": ("perceive", "heard_age_s"),
    "trend": ("feel", "trend"),
    "opinions": ("feel", "opinions_n"),
    "own thought": ("think", "last_pass_age_s"),
    "noticed": ("think", "noticed_n"),
    "goals": ("think", "goals_n"),
    "beliefs": ("think", "beliefs_n"),
    "intentions": ("think", "intentions_n"),
    "last spoke": ("act", "spoke_age_s"),
    "heard": ("act", "replies_heard"),
    "looking at": ("act", "gaze_who"),
    "held back": ("act", "head_clamped_ticks"),
    "tools": ("act", "tool_calls_today"),
    "last night": ("remember", "night_steps"),
}

OVERVIEW_KEYS = (*DOMAIN_IDS, "quiet")


def _cell_specs(script: str) -> dict[str, dict[str, tuple[str, str, str]]]:
    """`{stage: {map row: (the overview field it reads, the overview key that
    field is under, the row's whole source)}}` out of `CELL`."""
    cells = script.split("const CELL = {", 1)[1].split("\n};", 1)[0]
    out: dict[str, dict[str, tuple[str, str, str]]] = {}
    for stage in DOMAIN_IDS:
        block = cells.split(f"\n  {stage}: {{", 1)[1].split("\n  }", 1)[0]
        heads = list(re.finditer(r'\n    "([^"]+)": \["([a-z_]+)"', block))
        rows: dict[str, tuple[str, str, str]] = {}
        for index, head in enumerate(heads):
            end = heads[index + 1].start() if index + 1 < len(heads) else len(block)
            text = block[head.start():end]
            other = re.search(r', "(' + "|".join(OVERVIEW_KEYS) + r')"\],?\s*$', text)
            rows[head.group(1)] = (head.group(2), other.group(1) if other else stage, text)
        out[stage] = rows
    return out


def test_the_cell_table_is_read_the_way_the_bundle_reads_it(script: str) -> None:
    """The instrument for the three arms below, shown rows it must find before
    its answers are believed: a row every stage has had since task 112, and
    the one row that reads another stage's key."""
    cells = _cell_specs(script)
    assert tuple(cells) == DOMAIN_IDS
    assert cells["world"]["camera"][:2] == ("camera_ok", "world")
    assert cells["act"]["mic"][:2] == ("muted", "act")
    assert cells["perceive"]["conversation"][:2] == ("addressing", "quiet")
    for stage, (poll, _fed) in _node_rows(script).items():
        assert set(poll) == set(cells[stage]), (stage, set(poll) ^ set(cells[stage]))


def test_no_map_figure_is_fed_by_a_card_but_the_ones_named(script: str) -> None:
    """NO FIGURE IS FED BY A CARD'S OWN TIMER EXCEPT THE NAMED EXCEPTIONS.

    The fed rows are exactly `CARD_FED`, the page says why for each beside the
    table, each is still fed by one card from that card's own route, and the
    fourteen the poll now serves are poll rows reading the field named here,
    with no card feeding them and the functions that fed them gone.

    Sixteen: slice 2's eight, slice 3's three (`SLICE_3_FED`), slice 4's two
    (`SLICE_4_FED`), slice 5's two (`SLICE_5_FED`) and slice 6's one
    (`SLICE_6_FED`). The name of this arm said "the eight" until slice 3.
    """
    nodes = _node_rows(script)
    cells = _cell_specs(script)
    sections = _domain_sections(script)
    fed_n = sum(len(named) for named in CARD_FED.values())
    later = {**SLICE_3_FED, **SLICE_4_FED, **SLICE_5_FED, **SLICE_6_FED}
    assert fed_n == 8 + len(later) == 16
    assert not set(later) & set(MOVED_TO_THE_POLL)
    said = script.split("const NODES = [", 1)[0].rsplit("\n\n", 1)[-1]
    assert said.lstrip().startswith("//: BRIEF 649"), "the comment over NODES moved"
    for stage in DOMAIN_IDS:
        _poll, fed = nodes[stage]
        assert set(fed) == set(CARD_FED[stage]), (
            f"{stage}: the cards feed {sorted(fed)}, the named exceptions are "
            f"{sorted(CARD_FED[stage])}")
        for label in fed:
            assert label in said, f"the page does not say why {label!r} stays with its card"
            feeders = [(title, src) for title, src in sections[stage]
                       if re.search(r'\bfig: \["' + re.escape(label) + '", ', src)]
            assert len(feeders) == 1, (label, [t for t, _ in feeders])
            assert "/api/overview" not in feeders[0][1], f"{label}'s card reads the poll"
    assert len(MOVED_TO_THE_POLL) + fed_n - len(later) == 22, "slice 1 fed 22"
    for label, (stage, field) in MOVED_TO_THE_POLL.items():
        poll, fed = nodes[stage]
        assert label in poll and label not in fed, f"{label} is not a poll row of {stage}"
        assert cells[stage][label][0] == field, (label, cells[stage][label][0])
        assert not re.search(r'\bfig: \["' + re.escape(label) + '", ', script), (
            f"a card still feeds {label!r} from its own read")
        named = [title for title, src in sections[stage]
                 if re.search(r'\bfig: "' + re.escape(label) + '"', src)]
        assert named, f"no card names {label!r} as its figure"
    #: What fed four of them from a card's read is gone with the feeding.
    for gone in ('fig: ["second pass"', 'fig: ["last turn"', "nightFig", "totalOf"):
        assert gone not in script, f"{gone} is still in the bundle"
    #: The cards still read on their own timer: their summaries need it.
    assert "const GLANCE_EVERY_MS = 120000;" in script


def test_every_map_figure_reads_a_field_the_overview_serves(script: str, seeded: Any) -> None:
    """EACH MAP FIGURE READS A POLL FIELD THAT EXISTS, asserted against the
    route's own answer and not against a list of names: the row's field, every
    sibling its formatter reads (`d.<name>`), every field a poll flash
    compares, and every field a card's live rows read (`ovRow`). A name typed
    wrong here is a figure that is a dash for ever with a reason that is
    false, which is what `/api/overview`'s own B.5 was about."""
    from brain.console import overview_views

    body = overview_views.overview(seeded, conversation="reachy", inner="reachy-iv")
    nodes = _node_rows(script)
    cells = _cell_specs(script)
    checked = 0
    for stage in DOMAIN_IDS:
        for label in nodes[stage][0]:
            field, key, text = cells[stage][label]
            assert field in body[key], f"{stage} / {label} reads {key}.{field}, which is not served"
            for sibling in set(re.findall(r"\bd\.([a-z_]+)\b", text)):
                assert sibling in body[key], (
                    f"{stage} / {label}'s formatter reads {key}.{sibling}, which is not served")
                checked += 1
    assert checked >= 25, f"the extraction found only {checked} formatter reads"
    flashes = script.split("const POLL_FLOWS = [", 1)[1].split("\n];", 1)[0]
    compared = set(re.findall(r"\b[ab]\.(" + "|".join(OVERVIEW_KEYS) + r")\.([a-z_]+)", flashes))
    assert len(compared) > 15, compared
    for key, field in compared:
        assert field in body[key], f"a poll flash compares {key}.{field}, which is not served"
    rows = set(re.findall(r'ovRow\(o, "([a-z]+)", "([a-z_]+)"', script))
    assert len(rows) > 15, rows
    for key, field in rows:
        assert field in body[key], f"a card's live row reads {key}.{field}, which is not served"


def test_a_figure_an_older_brain_does_not_serve_is_a_dash_that_says_so(script: str) -> None:
    """THE PAGE AND THE BRAIN LAND APART (a landing is published at the brain's
    next restart), so the page must draw against an overview that carries none
    of slice 2's fields. A key the response does not carry is `undefined`: the
    row is a dash that says the brain does not serve it, never a zero and
    never the API's "no reason given"; and a formatter that reads a sibling
    tests it before it prints it."""
    body = script.split("function field(", 1)[1].split("\n}", 1)[0]
    assert ('(v === undefined ? "this brain\'s overview does not serve this figure" '
            ': "no reason given")') in body
    assert body.index("v === undefined ?") < body.index("spec[1](")
    cells = _cell_specs(script)
    #: The three rows that existed before slice 2 and read new siblings now.
    for stage, label, guards in (
            ("world", "people", ("isNum(d.named_n)", "isNum(d.unnamed_n)")),
            ("feel", "rest", ("d.rest_deep === true", "d.rest_deep === false",
                              "isNum(d.rest_need)", "isNum(d.rest_depth)")),
            ("act", "last spoke", ("d.speaking === true",))):
        text = cells[stage][label][2]
        for guard in guards:
            assert guard in text, f"{stage} / {label} prints a sibling it did not test: {guard}"
    assert "const isNum = v => typeof v === \"number\";" in script
    #: A flash compares two reads of one field, so two brains that do not
    #: serve it compare `undefined` with `undefined` and nothing fires.
    flashes = script.split("const POLL_FLOWS = [", 1)[1].split("\n];", 1)[0]
    assert "||" in flashes and "!==" in flashes and " === undefined" not in flashes


def test_a_pass_that_failed_is_thinks_figure_and_never_acts_dot(script: str) -> None:
    """The server half is `test_console_overview`'s: `act.last_run_state` is
    the conversation's run and the newest pass is `think.last_pass_state`.
    The page half: Act's dot still reads only the conversation's run, and the
    pass's state is printed on Think's own row."""
    fault = script.split("const FAULT = {", 1)[1].split("\n};", 1)[0]
    assert "act: d => d.last_run_state === RUN_ERROR" in fault
    assert "last_pass_state" not in fault
    text = _cell_specs(script)["think"]["own thought"][2]
    assert "d.last_pass_state" in text


def test_a_night_step_that_was_given_up_on_is_red(script: str) -> None:
    """BRIEF 649, read against the live `/health` (2026-11-26): a nightly
    step's `state` is one of `mind/nightly.py`'s run states, and the page's
    classifier knew `fail`, `error`, `timeout` and `abort` but not
    `abandoned`, which the map's night badge (`overview_views._night_badge`)
    counts as failed. The two views of one night must not disagree, so every
    run state is classified here by the page's own two patterns."""
    from mind import nightly

    line = script.split("const nightCls = s => ", 1)[1].split("\n", 1)[0]
    bad, ok = (re.compile(p, re.I) for p in re.findall(r"/([^/]+)/i\.test\(s\)", line))
    words = {name: getattr(nightly, name) for name in (
        "PENDING", "RUNNING", "DONE", "FAILED", "TIMEOUT", "SKIPPED", "DEFERRED", "ABANDONED")}

    def cls(word: str) -> str:
        return "bad" if bad.search(word) else "ok" if ok.search(word) else ""

    got = {name: cls(word) for name, word in words.items()}
    assert got == {"PENDING": "", "RUNNING": "", "DONE": "ok", "FAILED": "bad",
                   "TIMEOUT": "bad", "SKIPPED": "", "DEFERRED": "", "ABANDONED": "bad"}


# ------------------- 649 slice 3: the cards over ledger rows asked by event
#
# The plan's 7.2. `/api/ledger` filtered by source and time only, so a card
# took the newest rows of a source and picked through them, and Live's gate
# trace could come back nearly empty. `tests/contract/test_console_ledger.py`
# owns the route; these arms hold the page to it: the gate trace asks by
# kind, each new card asks for events that have a writer, an older brain's
# unfiltered answer is never drawn as the event's rows, what has no source
# says so, and what is switched off says so from the brain's own report.

#: The cards slice 3 added, by stage, each with the map figure its own read
#: feeds and why the poll cannot (`CARD_FED`).
SLICE_3_CARDS = {
    "perceive": {"Body senses": "senses"},
    "act": {"Expression": "expressed"},
    "remember": {"Recall": "recalled"},
}

#: The two cards slice 3 extended, and the read each gained.
SLICE_3_EXTENDED = {
    ("perceive", "Hearing"): "gload: hearingLoad, under: hearingUnder",
    ("feel", "What moved it"): "load: movedLoad",
}

#: What a card of slice 3 says has NO SOURCE, as `(the glance, the words it
#: prints, the constant that carries the reason)`.
NO_SOURCE = (
    ("function sensesGlance(", "bumps", "NO_BUMP"),
    ("function expressionGlance(", "gesture, eyes", "NO_BODY_ECHO"),
    ("function recallGlance(", "what kind each was", "NO_HIT_KINDS"),
)


def _by_event_reads(script: str) -> list[tuple[str, tuple[str, ...], dict[str, int]]]:
    """Every `byEvent(source, events, {opts})` in the bundle, with a named
    constant resolved to the string it holds."""
    out = []
    for source, literal, name, opts in re.findall(
            r'byEvent\("([a-z_]+)", (?:"([^"]+)"|([A-Z_]+)), \{([^}]*)\}\)', script):
        events = literal
        if name:
            held = re.search(r"\nconst " + name + r' = "([^"]+)";', script)
            assert held, f"{name} is not a string constant of the bundle"
            events = held.group(1)
        numbers = {k: int(v) for k, v in re.findall(r"(limit|days): (\d+)", opts)}
        out.append((source, tuple(events.split(",")), numbers))
    return out


def test_the_gate_trace_asks_for_gate_rows_by_kind(script: str) -> None:
    """THE FAULT: the trace read the newest rows of the whole `gateway` source
    and kept the gate rows among them, and the body's telemetry shares that
    source. It asks for `kind: "gate"` now. The filter over the answer stays,
    so a brain older than `kind` (which ignores it) still draws what it drew.
    SLICE 4: the trace is Live's alone. Perceive's page drew the same raw
    rows until its decisions became sentences from the addressing route,
    which reads the gate's rows by kind on the server."""
    reader = script.split("const gateRows = (limit, n) =>", 1)[1].split(";\n", 1)[0]
    assert 'qs({ source: "gateway", kind: "gate", limit })' in reader
    assert '.filter(x => (x.json || {}).kind === "gate")' in reader
    assert ".slice(0, n)" in reader
    assert script.count("gateRows(") == 1, "a second reader of the gate trace"
    assert "await gateRows(40, 12)" in script
    #: Nothing else in the bundle reads the gateway's rows unfiltered.
    for read in re.findall(r'qs\(\{ source: "gateway"[^}]*\}', script):
        assert "kind:" in read or "event:" in read, read
    assert "function gateTraceCard(" not in script and "can leave few here" not in script


def test_every_card_over_ledger_rows_asks_for_events_that_have_a_writer(script: str) -> None:
    """BOTH DIRECTIONS against `test_console_ledger.CARD_EVENTS`, the list
    held to the writers' own spellings: every event the page asks for is on
    it under that source, and every event on it is asked for. So a card over
    an event nothing writes, and a writer's event no card draws, both fail.
    Each request stays inside the route's own bounds."""
    from brain.console import ledger_views

    from .test_console_ledger import CARD_EVENTS

    reads = _by_event_reads(script)
    #: SLICE 6: two more, the pages under Its own activities and Seen
    #: activities.
    assert len(reads) == script.count("byEvent(") == 10, (
        "a by-event read the extraction does not see")
    known = {(source, event) for source, event, _rel, _spelled in CARD_EVENTS}
    asked = set()
    for source, events, numbers in reads:
        assert source in ledger_views.SOURCES, source
        assert 1 <= len(events) <= ledger_views.EVENTS_MAX, events
        assert 1 <= numbers["limit"] <= 1000, numbers
        assert numbers.get("days", 1) <= ledger_views.DAYS_MAX, numbers
        for event in events:
            assert (source, event) in known, f"{source}/{event} is read and has no writer listed"
            assert (source, event) not in asked, f"{source}/{event} is read twice"
            asked.add((source, event))
    assert asked == known, known - asked
    #: The Describes card asks for its event too, and still filters for a
    #: brain that ignores the parameter.
    #: (SLICE 5: the table is the Scene page's second card, where it was a
    #: card of its own.)
    describes = script.split("const DESCRIBES = listRows(", 1)[1].split("\n  });", 1)[0]
    assert '"/api/ledger", { source: "perception", event: "sev_call", limit: 120 }' in describes
    assert '.filter(x => ((x.json || {}).event) === "sev_call")' in describes
    assert "DESCRIBES, isLive" in dict(_domain_sections(script)["perceive"])["Scene"]


def test_an_older_brains_unfiltered_answer_is_never_drawn_as_the_events_rows(
    script: str,
) -> None:
    """THE PAGE AND THE BRAIN LAND APART. A brain older than the filter
    ignores `event` and answers the newest rows of the whole source, which
    are mostly some OTHER event's. The route echoes the `filter` it applied;
    an answer without one is read as no rows at all, and the card says the
    brain does not serve them. A shed count (503) is thrown so the card is
    read again, and every other failure leaves the card its other reads."""
    reader = script.split("const byEvent = (source, event, opts) =>", 1)[1].split(";\n", 1)[0]
    assert '"/api/ledger" + qs(Object.assign({ source, event }, opts || {}))' in reader
    assert "r && r.filter ? r : { old: true, ledger: [], counts: null }" in reader
    assert 'const whyNot = (r, none) => !r ? "the rows could not be read" ' \
           ": r.old ? NOT_BY_EVENT : none;" in script
    served = script.split("const notServed = r =>", 1)[1].split(";\n", 1)[0]
    assert "r.old" in served and "NOT_BY_EVENT" in served
    assert "does not serve ledger rows by event" in script
    soft = script.split("const soft = p =>", 1)[1].split(";\n", 1)[0]
    assert "e instanceof Unauthorized || e.status === 503" in soft and "throw e" in soft
    assert "return null" in soft
    #: Every count and every row a summary prints comes through the readers
    #: that know an old answer from an empty one.
    for fn in ("function sensesGlance(", "function expressionGlance(",
               "function recallGlance(", "function hearingUnder(", "function movedGlance("):
        body = _fn(script, fn)
        assert "whyNot(" in body, f"{fn} cannot say the brain is older than the filter"
        assert ".ledger" not in body and ".counts" not in body, (
            f"{fn} reads the answer around rowsOf/countOf")
    #: Live's own Ledgers page says when its event box was ignored.
    ledgers = script.split('id: "ledgers", mode: "live"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "event: lf.event.value.trim()" in ledgers
    assert "lf.event.value.trim() && !r.filter" in ledgers


def test_each_new_card_names_its_page_its_figure_and_its_read(script: str) -> None:
    """THE THREE LEVELS for slice 3's cards, by name. Each is a section (a
    page, at its own address), with a summary and a body, reading the ledger
    route, and feeding the one map figure named here from that read;
    `test_every_page_under_home_has_a_card_and_a_map_figure` holds the rest
    (the figure is a row its stage draws, and has one feeder)."""
    sections = _domain_sections(script)
    nodes = _node_rows(script)
    for domain, cards in SLICE_3_CARDS.items():
        by_title = dict(sections[domain])
        for title, figure in cards.items():
            assert title in by_title, f"{domain} has no {title} card"
            src = by_title[title]
            assert 'route: "/api/ledger"' in src, title
            for part in ("load:", "glance:", "body:"):
                assert part in src, f"{title} has no {part}"
            assert f'fig: ["{figure}", ' in src, f"{title} does not feed {figure!r}"
            assert figure in nodes[domain][1], f"{domain}'s node does not draw {figure!r}"
            assert figure in CARD_FED[domain], figure
            assert "over:" not in src and "withOver(" not in src, (
                f"{title} is drawn from the poll, which does not read its rows")
    for (domain, title), read in SLICE_3_EXTENDED.items():
        assert read in dict(sections[domain])[title], f"{title} lost its slice 3 read"
    hearing = dict(sections["perceive"])["Hearing"]
    assert 'withOver(seriesPanel("second_pass.ms"), hearingOver)' in hearing
    assert 'fig: "last heard"' in hearing and "LINES, isLive" in hearing
    #: The recall time limit moved to the card it tunes; a setting has one home.
    assert 'knobs: ["turn.recall_deadline_s"]' in dict(sections["remember"])["Recall"]
    assert "knobs:" not in dict(sections["remember"])["Store"]
    #: And the notes that said "recorded and not served yet (the plan's 7.2)"
    #: are gone (read with the string concatenations joined).
    joined = re.sub(r'"\s*\+\s*"', "", script)
    assert "not served yet (the plan's 7.2" not in joined
    assert "plan's 7.2 and 7.4" not in joined
    for link in ('"#/act/expression"', '"#/remember/recall"', '"#/perceive/hearing"'):
        assert link in script, f"nothing links to {link}"


def test_what_has_no_source_says_so_and_names_why(script: str) -> None:
    """A CARD NEVER INVENTS A READING. Three things the plan names have no
    source, each checked against the code that would have written it, and
    each card says "no source" with the reason behind it."""
    helper = script.split("const noSource = (what, why) =>", 1)[1].split(";\n", 1)[0]
    assert 'what + ": no source"' in helper and "title: why" in helper
    for fn, words, reason in NO_SOURCE:
        body = _fn(script, fn)
        assert f'noSource("{words}", {reason})' in body, f"{fn} does not say {words!r}"
        assert re.search(r"\nconst " + reason + r' = "[^"]{40,}', script), reason
    #: A BUMP: the body can build the frame and nothing in it sends one.
    body_src = REPO_ROOT / "body" / "src" / "body"
    callers = [path.name for path in sorted(body_src.rglob("*.py"))
               if re.search(r"(?<!def )\bimu_event\(", path.read_text(encoding="utf-8"))]
    assert callers == [], (
        f"{callers} sends an imu_event now: bumps have a source and the card must draw them")
    assert "def imu_event(" in (body_src / "frames.py").read_text(encoding="utf-8")
    #: THE GESTURE AND THE EYES: the brain's `body.emotion` row is what it
    #: SENT; the row has no field for what the body played.
    emotion = (REPO_ROOT / "brain" / "src" / "brain" / "body" / "emotion.py").read_text(
        encoding="utf-8")
    row = emotion.split("    def _write_row(", 1)[1].split(
        "self.ledger({", 1)[1].split("})", 1)[0]
    assert set(re.findall(r'^ {16}"([a-z_]+)":', row, re.M)) == {
        "run_id", "session_id", "sent", "tags", "mapped", "dropped", "capped",
        "anchored", "immediate", "alpha"}
    #: WHAT KIND EACH RECALLED THING WAS: the recall row counts its hits.
    engine = (REPO_ROOT / "brain" / "src" / "brain" / "turn" / "engine.py").read_text(
        encoding="utf-8")
    recall = engine.split("    def _record_recall(", 1)[1].split("\n    def ", 1)[0]
    assert '"hits": len(getattr(result, "hits", ()) or ()),' in recall
    assert '"legs": list(getattr(result, "legs", ()) or ()),' in recall
    #: The recall card counts by OUTCOME, the kinds the writer does record.
    outcome = script.split("const outcomeOf = j =>", 1)[1].split(";\n", 1)[0]
    assert 'j.hits > 0 ? "found"' in outcome and "isLabel(j.reason)" in outcome


def test_head_touch_is_called_switched_off_only_on_the_bodys_own_report(script: str) -> None:
    """THE PLAN ASKS FOR "switched off" WHEN HEAD TOUCH IS OFF. The switch is
    the body's own (`BODY_TOUCH`, off unless set), and since body 0.8.30
    (brief 655) its status frame carries it as `touch_detail.enabled`, which
    the brain keeps on `state.body_status.touch`. So the card says "switched
    off" from that report and from nothing else; with no report it still says
    the switch is not reported. (This arm was "never called switched off" and
    said it would fail when the body started reporting the switch; it did.)"""
    from brain.body import telemetry

    from body import frames

    body_src = REPO_ROOT / "body" / "src" / "body"
    config = (body_src / "shell" / "config.py").read_text(encoding="utf-8")
    assert "touch_enabled: bool = False" in config and 'pick("BODY_TOUCH")' in config
    assert "touch_detail" in frames.STATUS_DETAIL_OBJECTS
    assert ("touch", "touch_detail", None) in telemetry.BODY_STATUS_READINGS

    switch_of = script.split("const touchSwitch = d =>", 1)[1].split("\n};", 1)[0]
    assert 'statusPart((d || {}).status, "touch")' in switch_of
    assert 'typeof t.enabled === "boolean" ? t.enabled : null' in switch_of
    glance = _fn(script, "function sensesGlance(")
    for line in glance.splitlines():
        if "offLine(" in line and "touch" in line.lower():
            assert line.strip().startswith("touchSwitch(d) === false ?"), line.strip()
    assert ('touchSwitch(d) === null && neverTouched(d) ? el("div", { class: "dim2", '
            'title: TOUCH_SWITCH }') in glance
    assert '"head touch: on or off is not reported"' in glance
    never = script.split("const neverTouched = d =>", 1)[1].split(";\n", 1)[0]
    assert "!d.touch.old" in never, "an older brain's silence is read as never touched"
    assert '"body.touch"' in never and '"body.gesture"' in never and "newest_ts" in never
    switch = script.split("const TOUCH_SWITCH =", 1)[1].split(";\n", 1)[0]
    assert "BODY_TOUCH" in switch and "does not report" in switch


def test_a_slice_3_faculty_that_is_switched_off_says_so_from_the_brains_report(
    script: str,
) -> None:
    """What CAN be read: each `offLine` a slice 3 card draws reads one named
    field of `/api/health`, and that field is one the brain really serves as
    `null` or `false` when the faculty is not built."""
    app = (REPO_ROOT / "brain" / "src" / "brain" / "app.py").read_text(encoding="utf-8")
    for served in ('"sfx": self.sfx.snapshot() if self.sfx else None,',
                   '"emotion": self.emotion.snapshot() if self.emotion else None,',
                   'return {"enabled": False,\n'
                   '                    "reason": "BRAIN_SOCIAL_MOMENT=0 or unavailable",',
                   '"orient": (self.orient.snapshot() if self.orient else None),'):
        assert served in app, f"the brain no longer reports: {served[:50]}"
    assert re.search(r'"telemetry": \(self\.body_telemetry\.snapshot\(\)\s+'
                     r"if self\.body_telemetry else None\),", app)
    for fn, readings in (
            ("function sensesGlance(", ("b && b.telemetry === null", "gazeOff()")),
            ("function sensesBody(", ("b && b.telemetry === null", "gazeOff()")),
            ("function expressionGlance(", ("b && b.emotion === null", "b && b.sfx === null",
                                            "momentOff(d)")),
            ("function expressionBody(", ("b && b.emotion === null", "b && b.sfx === null",
                                          "momentOff(d)"))):
        body = _fn(script, fn)
        assert "const b = bodyOf(d)" in body, fn
        for reading in readings:
            assert reading + " ? offLine(" in body, f"{fn} does not say {reading} is off"
    assert ("const bodyOf = d => ((d.health || {}).brain || {}).body;") in script
    moment = script.split("const momentOff = d =>", 1)[1].split(";\n", 1)[0]
    assert ".social || {}).enabled === false" in moment
    #: An absent block is not an off switch: `b &&` and `=== null`, so a brain
    #: that reports no body block at all says nothing rather than "off".
    assert "b.telemetry == null" not in script and "!b.emotion" not in script


def test_a_slice_3_summary_prints_labels_counts_and_ages(script: str) -> None:
    """The summaries of slice 3 read rows that sit beside his words (a cause,
    a corrected line), so each is held to counts, ages and the code's own
    closed words: no prose field is read in a summary, and every word printed
    from a row has passed `isLabel`."""
    for fn in ("function sensesGlance(", "function expressionGlance(",
               "function recallGlance(", "function hearingUnder(", "function movedGlance("):
        body = _fn(script, fn)
        for prose in ("cause", "text", "text_raw", "error", "words", "why", "said"):
            assert not re.search(r"\." + prose + r"\b", body), f"{fn} reads .{prose}"
    for helper, guard in (("const lastTag = x =>", "isLabel(t)"),
                          ("const bankOf = j =>", "isLabel(j.bank)"),
                          ("const sensorOf = b =>", "isLabel(b.sensor)"),
                          ("const reasonOf = j =>", "isLabel(j.reason)"),
                          ("const landedOf = x =>", "isLabel(x.landed)"),
                          ("const outcomeOf = j =>", "isLabel(j.reason)")):
        body = re.split(r"\n(?:const|function) ", script.split(helper, 1)[1], maxsplit=1)[0]
        assert guard in body, helper
    #: The page may show the cause (pages always have); the summary may not.
    assert "b.cause || b.error" in _fn(script, "function movedBody(")


def test_the_days_lines_ride_the_poll_and_the_dropped_ones_the_ledger(script: str) -> None:
    """Hearing's counts, each from where it is recorded. Taken and overheard
    are `turns` rows and came inside the poll's one `turns` read, so they are
    live rows of the card and ride the "last heard" figure; a dropped line
    has no `turns` row and is counted from the gateway's own. An older brain
    serves neither, and each prints a dash that says so."""
    over = script.split("const hearingOver = o =>", 1)[1].split(";\n", 1)[0]
    for field in ("heard_age_s", "taken_today", "overheard_today"):
        assert f'ovRow(o, "perceive", "{field}"' in over, field
    row = _cell_specs(script)["perceive"]["last heard"][2]
    for guard in ("isNum(d.heard_today)", "d.heard_capped === true",
                  "isNum(d.taken_today)", "isNum(d.overheard_today)"):
        assert guard in row, f"last heard prints a sibling it did not test: {guard}"
    ov = script.split("const ovRow = (o, dom, f, label, fmt) =>", 1)[1].split("\n};", 1)[0]
    assert ('(v === undefined ? "this brain\'s overview does not serve this figure" '
            ': "no reason given")') in ov
    under = _fn(script, "function hearingUnder(")
    assert 'todayOf(L, "turn_dropped")' in under and 'todayOf(L, "turn_merged")' in under
    assert 'evOf(x) === "turn_dropped"' in under and "reasonOf(" in under
    load = script.split("const hearingLoad = () =>", 1)[1].split(";\n", 1)[0]
    assert "soft(SECOND_PASS.load())" in load and "soft(linesNow())" in load
    assert load.index("SECOND_PASS.load()") < load.index("linesNow()"), (
        "the two reads are not one after the other")
    #: A line heard and left is a dot that stops at Perceive: from the poll on
    #: a brain that sends no `gate` event (slice 7 names it as the third
    #: element), from the event on one that does.
    flashes = script.split("const POLL_FLOWS = [", 1)[1].split("\n];", 1)[0]
    assert ('["overheard", (a, b) => isNum(a.perceive.overheard_today)\n'
            "                          && b.perceive.overheard_today > "
            'a.perceive.overheard_today, "gate"]') in flashes


def test_a_cards_own_dot_is_drawn_only_when_its_read_holds_a_newer_row(script: str) -> None:
    """THREE DOTS NO STREAM EVENT CARRIED (the plan's 7.11) until slice 7.
    `overheard` was the poll's. `expressed` and `recalled` were their cards':
    a section's `flow: [name, key]`, drawn when the key (the newest row's
    stamp) differs from the one the card read last, and never on the first
    read. SLICE 7: each has its event, and the late way is kept for a brain
    that sends none (`flow`'s third element names the event; the card draws
    nothing where `stream.makes` it). The new wire is the plan's Remember to
    Think."""
    #: S8's redesign routes the arcs on rows (`lvl`), so the wire carries one more field.
    assert '{ from: "remember", to: "think", arc: 36, lvl: 1 }' in script
    flows = script.split("const FLOWS = {", 1)[1].split("\n};", 1)[0]
    for name, hops in (("overheard", '["world", "perceive"]'), ("expressed", '["act", "world"]'),
                       ("recalled", '["remember", "think"]')):
        assert re.search(r"\n  " + name + r": +\{ hops: " + re.escape(hops), flows), name
    glances = script.split("function glances(", 1)[1].split("\n}\n", 1)[0]
    assert "function glances(blocks, changed, fed, flowed) {" in script
    assert "if (flowed && sec.flow && !err) {" in glances
    assert ("if (key && b.fkey !== undefined && b.fkey !== key && !stream.makes(sec.flow[2])) "
            "flowed(sec.flow[0]);") in glances
    assert glances.index("b.fkey !== key") < glances.index("b.fkey = key;")
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "name => org.run(name));" in home
    domain = script.split("function domainPage(", 1)[1].split("\nfunction ", 1)[0]
    assert "null, name => org.run(name));" in domain
    named = re.findall(r'\bflow: \["([a-z]+)", ', script.split("const DOMAINS = [", 1)[1])
    assert sorted(named) == ["expressed", "recalled"], named
    sections = _domain_sections(script)
    assert ('flow: ["expressed", d => newestOf(d.emotion, d.tones), "expression"]'
            in dict(sections["act"])["Expression"])
    assert 'flow: ["recalled", d => newestOf(d.recall), "recall"]' in dict(
        sections["remember"])["Recall"]
    #: Said on the page, of the brain it is true of: these two can be late.
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "are dots from their cards' reads, which can be two " in home
    assert '"minutes late."' in home


def test_a_summary_takes_an_age_out_wherever_it_stands(script: str) -> None:
    """A FAULT MET WHILE PROVING SLICE 3. A summary's change is measured on its
    text with the relative ages taken out, and the pattern began at a word
    boundary. A summary's text is a label and its value run together
    ("last turn" + "12s ago"), where there is no boundary, so the age stayed
    in and every card that prints one flashed on every read. The pattern is
    the bundle's own, run here (it is the same in both regex dialects)."""
    sig = script.split("const glanceSig = node =>", 1)[1].split(";\n", 1)[0]
    found = re.search(r'\.replace\(/(.+?)/g, "\$1"\)\s*\.replace\(/(.+?)/g, ""\)', sig, re.S)
    assert found, "the signature is not the two replacements this arm runs"
    ages, decimals = found.groups()

    def signature(text: str) -> str:
        return re.sub(decimals, "", re.sub(ages, r"\1", text))

    #: The fault: a label run into an age.
    assert signature("last turn12s ago") == signature("last turn3m ago")
    assert signature("placed47s agosounds today1") == signature("placed2h agosounds today1")
    assert signature("12s ago") == signature("9d ago") == ""
    #: A count is not an age, with whatever stands after it.
    assert signature("sounds today1last touch") != signature("sounds today2last touch")
    assert signature("tones today1held back today1") != signature("tones today1held back today2")
    assert signature("dropped today1merged today1") == "dropped today1merged today1"
    assert signature("second pass950 ms") == "second pass950 ms"
    assert signature("recalls today2") != signature("recalls today3")
    #: Decimals still drift without flashing.
    assert signature("valence+0.21") == signature("valence+0.22")


def test_a_sound_bearing_is_read_as_the_body_sends_it(script: str) -> None:
    """SLICE 3, Body senses. The contract says `doa_deg` is "positive left";
    the body sends the array's angle in degrees with no sign change
    (`body/shell/audio.py:maybe_send_sensors`), 0 to 180 with 90 straight
    ahead, and the live rows have never been negative (`gaze_policy.py`).
    BRIEF 652b: the rows settle 90 as ahead; BRIEF 652c proved below 90 is
    the robot's left, so the page prints the side ("N° left of ahead")."""
    import inspect

    from body.shell import audio

    sender = inspect.getsource(audio.AudioService.maybe_send_sensors)
    assert "angle_rad * 180.0 / 3.141592653589793" in sender and "-angle_rad" not in sender
    body = _fn(script, "function sensesBody(")
    assert "90\\u00b0 straight ahead" in body
    assert "to its left" not in body and "to its right" not in body
    assert "soundFrom(j.doa_deg)" in body
    assert "below 90\\u00b0 is the robot's left" in body and "not yet proven" not in body


# ----------- 649 slice 4: the agenda, speaking up, addressing, the questions
#
# The plan's 7.3, 7.4 and 7.10. `tests/contract/test_console_social.py` owns
# the four routes and holds every state key and event they read to its writer;
# these arms hold the page to them: each card is a page with a summary and a
# figure on the map, reads its one route inside the route's bounds, says so
# when the brain is older than the route, when its faculty is switched off and
# when a thing has no source, prints no word of his in a summary, and edits no
# setting the brain does not declare.

#: The cards slice 4 added under Think, each with the route it reads, the
#: reader that asks it and the map figure that carries it (`None`: a figure
#: the poll serves; a name: one the card feeds, in `CARD_FED`).
SLICE_4_CARDS = {
    "Agenda": ("/api/mind/agenda", "agendaLoad", "agenda", None),
    "Speaking up": ("/api/social/speaking_up", "speakingLoad", None, "spoke up"),
    "Questions for him": ("/api/mind/questions", "questionsLoad", None, "questions"),
}

SLICE_4_GLANCES = ("function agendaGlance(", "function speakingGlance(",
                   "function addressingUnder(", "function questionsGlance(")


def _social_reads(script: str) -> dict[str, tuple[str, dict[str, int]]]:
    """`{reader: (route, {limit, days})}` for every `socialRead(...)`."""
    out = {}
    for name, route, opts in re.findall(
            r'\nconst ([a-z]+Load) = socialRead\("[a-z]+", "(/api/[a-z_/]+)" '
            r"\+ qs\(\{([^}]*)\}\)\);", script):
        out[name] = (route, {k: int(v) for k, v in re.findall(r"(limit|days): (\d+)", opts)})
    return out


def test_each_slice_4_card_names_its_page_its_figure_and_its_route(script: str) -> None:
    """THE THREE LEVELS for slice 4's cards, by name: a section (a page at
    its own address) with a summary and a body, reading its one route with a
    `limit` and `days` the route takes, and naming the figure that carries it.
    `test_every_page_under_home_has_a_card_and_a_map_figure` holds the rest."""
    from brain.console import social_views

    sections = _domain_sections(script)
    nodes = _node_rows(script)
    reads = _social_reads(script)
    #: SLICE 5: its seven cards read their routes through the same reader.
    mine = {"agendaLoad", "speakingLoad", "addressingLoad", "questionsLoad"}
    assert set(reads) == mine | set(SLICE_5_READS)
    #: SLICE 6: and one caller more, `facultyRead`, which reads a domain of
    #: the mind through the same reader (its own arm holds what it asks for).
    assert script.count("socialRead(") == len(reads) + 1, "a social read the extraction misses"
    assert script.count('socialRead("dom." + name, ') == 1
    for name, (_route, numbers) in reads.items():
        assert 1 <= numbers["limit"] <= social_views.ROWS_MAX, (name, numbers)
        assert 1 <= numbers["days"] <= social_views.DAYS_MAX, (name, numbers)
    think = dict(sections["think"])
    for title, (route, reader, polled, fed) in SLICE_4_CARDS.items():
        src = think[title]
        assert f'route: "{route}"' in src and f"load: {reader}" in src, title
        assert reads[reader][0] == route, (title, reads[reader])
        assert "glance:" in src and "body:" in src, title
        assert "over:" not in src, title
        #: BRIEF 898: the decider's one setting is drawn beside it.
        if title == "Speaking up":
            assert 'knobs: ["social.overheard_half_life_s"]' in src, title
        else:
            assert "knobs:" not in src, title
        if polled:
            assert f'fig: "{polled}"' in src and polled in nodes["think"][0], title
        else:
            assert f'fig: ["{fed}", ' in src and fed in nodes["think"][1], title
            assert fed in CARD_FED["think"], fed
    #: The questions' figure was a poll row that was a dash for ever.
    assert "questions" not in nodes["think"][0] and '"questions_n"' not in script
    titles = [title for title, _ in sections["think"]]
    assert titles[:2] == ["Agenda", "Speaking up"], titles[:4]
    #: "Was that for me?" keeps its live rows and its four settings; its page
    #: and the day's counts under the rows are the addressing route's.
    heard = dict(sections["perceive"])["Was that for me?"]
    assert reads["addressingLoad"][0] == "/api/social/addressing"
    for part in ('route: "/api/social/addressing"', "load: addressingLoad",
                 "over: addressingGlance", "gload: addressingLoad", "under: addressingUnder",
                 "body: addressingBody", 'fig: "conversation"'):
        assert part in heard, part
    assert "gateTraceCard" not in script and "healthOnce, fig:" not in heard
    #: The curiosities' split by how each will be settled, on their own page.
    assert "more: settledMore," in think["Curiosities"]
    assert 'const SETTLED = { route: "/api/mind/questions", load: questionsLoad' in script
    #: And the first version's note that this was recorded and not served.
    joined = re.sub(r'"\s*\+\s*"', "", script)
    assert "not served yet (the plan's 7.4)" not in joined and "First version:" not in joined
    for link in ('"#/think/questions-for-him"', '"#/perceive/hearing"'):
        assert link in script, f"nothing links to {link}"


def test_a_brain_older_than_slice_4s_routes_is_said_to_be_older(script: str) -> None:
    """THE PAGE AND THE BRAIN LAND APART. A brain without these routes answers
    404, which on a state row means "nothing written yet" and is drawn so. On
    these it is read as `old`: every reading is a dash that says the brain
    does not serve it, the card says so in words, and no page reads through
    an answer that is not there. A shed read (503) is thrown and read again;
    the health reading failing leaves the card its route."""
    served = script.split("const served = p =>", 1)[1].split(";\n", 1)[0]
    assert "e.status === 404" in served and "{ old: true }" in served and "throw e" in served
    read = script.split("const socialRead = (key, path) =>", 1)[1].split("\n});", 1)[0]
    assert "await soft(served(api(path)))" in read
    assert "healthOnce().catch(() => null)" in read
    assert read.index("served(api(path))") < read.index("healthOnce()")
    assert "const viewOf = d => (d && d.view && !d.view.old ? d.view : null);" in script
    why = script.split("const whyNo = (d, none) =>", 1)[1].split(";\n", 1)[0]
    assert "d.view.old ? NOT_SERVED : none" in why
    assert "does not serve this yet" in script.split("const NOT_SERVED =", 1)[1].split(";\n", 1)[0]
    for fn in SLICE_4_GLANCES:
        body = _fn(script, fn)
        assert "const v = viewOf(d)" in body and "whyNo(d, " in body, fn
        assert "oldLine(d)," in body, f"{fn} does not say the brain is older in words"
        assert "d.view." not in body, f"{fn} reads the answer around viewOf"
    for fn in ("function agendaBody(", "function speakingBody(", "function questionsBody(",
               "function settledBody("):
        body = _fn(script, fn)
        assert "const v = viewOf(d);\n  if (!v) return el(" in body and "unserved(d)" in body, fn
    #: The addressing page still draws the gates' modes from the health
    #: reading for an older brain, and guards every part that is the route's.
    page = _fn(script, "function addressingBody(")
    assert "unserved(d)," in page and "const h = d && d.health, v = viewOf(d);" in page
    assert page.count("v ? ") + page.count("v && ") >= 8


def test_a_slice_4_faculty_that_is_switched_off_says_so_from_the_brains_report(
    script: str,
) -> None:
    """The agenda is collected by one job, which the mind registers only
    where the robot may speak up, and the brain lists the jobs it registered:
    the page holds the WRITER's name for it. The decider of its own acts is
    the switch slice 3 already reads. Each card and page draws the one
    `offLine`; an unknown (no mind block, no job list) is not "off"."""
    from brain.mind_loop import loop

    assert f'const AGENDA_JOB = "{loop.AGENDA_JOB}";' in script
    source = (REPO_ROOT / "brain" / "src" / "brain" / "mind_loop" / "loop.py").read_text(
        encoding="utf-8")
    knob_jobs = source.split("    def knob_jobs(self)", 1)[1].split("\n    def ", 1)[0]
    assert ("        if self.config.social_speech:\n"
            "            out.append(JobSpec(name=AGENDA_JOB,") in knob_jobs
    assert 'social_speech=flag("BRAIN_SOCIAL_SPEECH", False),' in source
    off = script.split("const agendaOff = d =>", 1)[1].split(";\n", 1)[0]
    assert "jobOn((d || {}).health, AGENDA_JOB) === false" in off
    assert "BRAIN_SOCIAL_SPEECH" in script.split("const AGENDA_SWITCH =", 1)[1].split(";\n", 1)[0]
    assert "BRAIN_SOCIAL_MOMENT" in script.split("const MOMENT_SWITCH =", 1)[1].split(";\n", 1)[0]
    for fn, reading in (("function agendaGlance(", "agendaOff(d) ? offLine(AGENDA_SWITCH)"),
                        ("function agendaBody(", "agendaOff(d) ? offLine(AGENDA_SWITCH"),
                        ("function speakingGlance(", "momentOff(d) ? offLine(MOMENT_SWITCH)"),
                        ("function speakingBody(", "momentOff(d) ? offLine(MOMENT_SWITCH"),
                        ("function questionsGlance(", "agendaOff(d) ? offLine("),
                        ("function questionsBody(", "agendaOff(d) ? offLine(")):
        assert reading in _fn(script, fn), f"{fn} cannot say it is switched off"
    #: A page whose faculty is off still lists what the store holds.
    assert "What is listed is what the store still holds" in _fn(script, "function agendaBody(")


def test_what_slice_4_says_has_no_source_and_no_setting(script: str) -> None:
    """One thing the plan names has no source, and its page says so with the
    reason (`test_console_social.py` checks the tree for a writer): the
    question holding the floor. And no setting is invented: the agenda and
    the decider have no knob the brain declares, their pages say so, and the
    four gate settings stay beside the gates' own page."""
    from brain.console import knobs as knobmod

    for fn, words, reason in (
            ("function addressingBody(", "the question holding the floor", "NO_FLOOR_ROW"),):
        assert f'noSource("{words}", {reason})' in _fn(script, fn), fn
        assert re.search(r"\nconst " + reason + r' = "[^"]{40,}', script), reason
    #: An answered question has a source (its resolved row, and the judgement
    #: rows beside it): no card says otherwise.
    assert "answers as events" not in script
    assert "x.sentence" in _fn(script, "function questionsBody(")
    names = set(knobmod.CATALOGUE_BY_NAME)
    #: BRIEF 898: the decider's one setting (`social.overheard_half_life_s`)
    #: is drawn beside it, on Speaking up; the agenda still has none.
    assert [n for n in names if n.split(".")[0] in ("agenda", "social", "mind", "moment")] == [
        "social.overheard_half_life_s"], "a knob for the agenda or the decider: draw it beside it"
    assert "No setting in Settings › Knobs tunes this." in script
    assert "NO_KNOB + " in _fn(script, "function agendaBody("), "agendaBody"
    assert "NO_KNOB + " not in _fn(script, "function speakingBody("), "speakingBody"
    assert "One setting tunes it" in _fn(script, "function speakingBody(")
    heard = dict(_domain_sections(script)["perceive"])["Was that for me?"]
    #: 843c: the doubt level (`hearing.doubt_lines`) is this faculty's too;
    #: 971: and the names it answers to (`robot.wake_names`).
    assert set(_knob_names(heard)) == (
        {n for n in names if n.startswith("gate.")} | {"hearing.doubt_lines",
                                                        "robot.wake_names"})


def test_a_slice_4_summary_prints_counts_labels_and_ages(script: str) -> None:
    """These routes carry words for the pages (an item's subject, a want, a
    question, what it said), so each SUMMARY is held to counts, ages and the
    code's closed words: it reads no field that carries prose, and every word
    it prints from a row has passed the label test. The pages print the
    server's sentence and the words, as pages have since 262."""
    for fn in SLICE_4_GLANCES:
        body = _fn(script, fn)
        for prose in ("subject", "text", "why", "want", "said", "words", "sentence",
                      "question", "answer", "thought", "key", "family", "target"):
            assert not re.search(r"\." + prose + r"\b", body), f"{fn} reads .{prose}"
    for fn, guards in (
            ("function agendaGlance(", ("labelOf(it.origin)", "labelOf(s.strongest_origin)")),
            ("function speakingGlance(", ("labelOf(s.last_standing)", "labelOf(m.openness)",
                                          "filter(k => isLabel(k))")),
            ("function addressingUnder(", ("isLabel(word(k))",))):
        for guard in guards:
            assert guard in _fn(script, fn), (fn, guard)
    assert 'const labelOf = v => (typeof v === "string" && v && isLabel(v) ? v : null);' in script
    #: The pages: the sentence is the server's, never rebuilt from the row.
    #: One for each list a page draws (decisions and snap judgements; gate
    #: decisions, dismissals and transitions; the judgements of his words).
    for fn, lists in (("function speakingBody(", 2), ("function addressingBody(", 3),
                      ("function questionsBody(", 1)):
        assert _fn(script, fn).count("x.sentence") == lists, fn
    page = _fn(script, "function addressingBody(")
    assert 'x.nobody_in_view ? badge("nobody in view", "warn")' in page
    #: The seconds left in the reply window are the running brain's, and the
    #: window's length is the route's.
    assert "live = soc.addressing || {}" in page and "isNum(live.window_left_s)" in page
    assert "isNum(v.reply_window_s)" in page and "st.since_ts ? ago(st.since_ts)" in page
    #: His answer is not on the route; the page prints its length.
    assert 'num(x.answer_chars) + " chars"' in _fn(script, "function questionsBody(")


# ---- 649 slice 5: rest and the mute; the scene, faces, comings, music, tools
#
# The plan's 7.5, 7.6 and 7.8. `tests/contract/test_console_rest.py` and
# `test_console_world.py` own the seven routes and hold every state key and
# event they read to its writer; these arms hold the page to them: each card
# is a page with a summary and a figure on the map, reads its one route inside
# the route's bounds, says so when the brain is older than the route, when its
# faculty is switched off and when a thing has no source, and prints no word
# of his in a summary. The day ribbon and the countdown are drawn from the
# server's own stretches and figure, never re-derived.

#: The cards slice 5 added or rebuilt, as `(stage, title): (route, reader,
#: the poll's figure it names, the figure it feeds, has live rows from the
#: poll)`. Exactly one of the two figures is named.
SLICE_5_CARDS = {
    ("feel", "Rest and sleep"): ("/api/body/rest", "restLoad", "rest", None, True),
    ("act", "Mute"): ("/api/body/mute", "muteLoad", None, "release", True),
    ("world", "Comings and goings"): (
        "/api/perception/comings", "comingsLoad", "arrived", None, True),
    ("world", "Music"): ("/api/mind/music", "musicLoad", "music", None, True),
    ("perceive", "Scene"): ("/api/perception/scene", "sceneLoad", "last describe", None, True),
    ("perceive", "Faces"): ("/api/perception/identities", "facesLoad", None, "new ids", False),
    ("act", "Tools"): ("/api/tools/usage", "usageLoad", "tools", None, False),
}

#: The summaries that read a slice 5 route: under the poll's rows, or alone.
SLICE_5_GLANCES = ("function restUnder(", "function muteUnder(", "function comingsUnder(",
                   "function musicUnder(", "function sceneUnder(", "function facesGlance(",
                   "function usageGlance(")
SLICE_5_BODIES = ("function restBody(", "function muteBody(", "function comingsBody(",
                  "function musicBody(", "function sceneBody(", "function facesBody(",
                  "function usageBody(")


def test_each_slice_5_card_names_its_page_its_figure_and_its_route(script: str) -> None:
    """THE THREE LEVELS for slice 5's cards, by name: a section (a page at
    its own address) with a summary and a body, reading its one route with a
    `limit` and `days` the route takes, and naming the figure that carries it.
    `test_every_page_under_home_has_a_card_and_a_map_figure` holds the rest."""
    from brain.console import social_views

    sections = _domain_sections(script)
    nodes = _node_rows(script)
    reads = _social_reads(script)
    assert set(SLICE_5_READS) <= set(reads)
    for (domain, title), (route, reader, polled, fed, live) in SLICE_5_CARDS.items():
        src = dict(sections[domain])[title]
        assert reads[reader][0] == route, (title, reads[reader])
        numbers = reads[reader][1]
        assert 1 <= numbers["limit"] <= social_views.ROWS_MAX, (title, numbers)
        assert 1 <= numbers["days"] <= social_views.DAYS_MAX, (title, numbers)
        assert f'route: "{route}"' in src and "body:" in src, title
        if polled:
            assert f'fig: "{polled}"' in src and polled in nodes[domain][0], title
        else:
            assert f'fig: ["{fed}", ' in src and fed in nodes[domain][1], title
            assert fed in CARD_FED[domain] and fed in SLICE_5_FED, fed
        if live:
            #: The live rows are the poll's, and the route's part is under them.
            for part in ("over:", "gload:", "under:"):
                assert part in src, f"{title} has no {part}"
            assert "glance:" not in src, title
        else:
            assert "glance:" in src and "over:" not in src, title
        assert "knobs:" not in src, f"{title} draws a setting"
    #: The mute's read keeps the moment it was read, for the countdown.
    mute = dict(sections["act"])["Mute"]
    assert "load: muteNow" in mute and "gload: muteNow" in mute
    assert ("const muteNow = () => muteLoad().then(d => "
            "{ if (d && !d.at) d.at = Date.now(); return d; });") in script
    #: The cards slice 5 took in still answer at their old addresses.
    assert _was(dict(sections["feel"])["Rest and sleep"]) == ["rest"]
    assert _was(dict(sections["perceive"])["Scene"]) == ["describes"]
    titles = {t for rows in sections.values() for t, _ in rows}
    assert not {"Rest", "Describes"} & titles
    #: What the two took in is still drawn: the describes' timing table is
    #: the Scene page's second card, the newest calls are the Tools page's.
    assert 'bodyCard("Perceive › Describes", DESCRIBES, isLive)' in dict(
        sections["perceive"])["Scene"]
    assert 'bodyCard("Act › The newest calls", CALLS, isLive)' in dict(
        sections["act"])["Tools"]
    assert 'const CALLS = {\n  route: "/api/state/tool_calls",' in script
    #: The plain table's note that the counts were not served is gone, with
    #: the card that counted the newest hundred calls on the page.
    joined = re.sub(r'"\s*\+\s*"', "", script)
    assert "not served yet (the plan's 7.8)" not in joined
    for gone in ("toolsLoad", "toolsGlance(", "toolsBody(", "servicesOf("):
        assert gone not in script, f"{gone} is still in the bundle"
    #: The stored rows the old pages listed field by field are not read now.
    assert 'stateRow("mind.rest_beats")' not in script and 'stateRow("mute"' not in script
    for link in ('"#/perceive/was-that-for-me"', '"#/world/person/"'):
        assert link in script, f"nothing links to {link}"


def test_a_brain_older_than_slice_5s_routes_is_said_to_be_older(script: str) -> None:
    """THE PAGE AND THE BRAIN LAND APART. A brain without these routes answers
    404, which is read as `old`: every reading is a dash that says the brain
    does not serve it, the card says so in words, and no summary or page reads
    through an answer that is not there. The poll's rows above a card are
    drawn whatever the route answers."""
    for fn in SLICE_5_GLANCES:
        body = _fn(script, fn)
        assert "const v = viewOf(d)" in body and "whyNo(d, " in body, fn
        assert "oldLine(d)," in body, f"{fn} does not say the brain is older in words"
        assert "d.view." not in body, f"{fn} reads the answer around viewOf"
    for fn in SLICE_5_BODIES:
        body = _fn(script, fn)
        assert "const v = viewOf(d)" in body and "if (!v) return el(" in body, fn
        assert "unserved(d)" in body, fn
        assert "absentList(v)" in body, f"{fn} does not list what the route could not serve"
    for over in ("const restOver = o =>", "const muteOver = o =>", "const comingsOver = o =>",
                 "const musicOver = o =>", "const sceneOver = o =>"):
        rows = script.split(over, 1)[1].split(";\n", 1)[0]
        assert "ovRow(o, " in rows and "viewOf(" not in rows, over


def test_the_day_ribbon_is_the_servers_stretches_drawn_to_scale(
        script: str, source: str) -> None:
    """THE RIBBON IS A SHAPE OF THE SERVER'S ANSWER. A span a stretch, as wide
    as it was long, in the state the server gave it; a stretch nothing was
    read for is drawn as "no reading" and hatched, never as awake; the page
    decides no state and joins no row to a cause."""
    draw = _fn(script, "function dayRibbon(")
    assert "(rb.stretches || []).map(s => ({" in draw and "ms: s.s * 1000" in draw
    #: The span's STATE (its colour and its legend) and its hover, both.
    assert 'state: s.state === "unread" ? "no reading" : s.state, ms: s.s * 1000,' in draw
    assert draw.count('s.state === "unread" ? "no reading" : s.state') == 2
    assert "ribbon(spans, { cls: k => REST_CLS[k] || \"\", legend: !small })" in draw
    assert "labelOf(s.cause)" in draw, "a cause that is not a label reaches a hover"
    cls = script.split("const REST_CLS = {", 1)[1].split("};", 1)[0]
    for state, css in (("awake", "ok"), ("dozing", "warn"), ("asleep", "acc"),
                       ('"no reading"', "none")):
        assert f'{state}: "{css}"' in cls, state
    assert '"unread"' not in cls and "unread:" not in cls
    for rule in (".ribbon i.warn{", ".ribbon i.acc{", ".ribbon i.none{", ".ribbon i.gap{"):
        assert rule in source, rule
    #: The one ribbon primitive draws it: a span may bring its own hover.
    primitive = _fn(script, "function ribbon(")
    assert 'title: s.title || s.state + " " + Math.round(s.ms) + " ms"' in primitive
    assert "opts && opts.legend === false ? null" in primitive
    assert script.count("function ribbon(") == 1
    #: Nothing on the page works out a state or a since-when for itself.
    for fn in ("function restUnder(", "function restBody(", "function dayRibbon("):
        body = _fn(script, fn)
        for own in ("rest_beats", "resting_at", "rest_looked_at", ">= 0.4", "REST_DEEP",
                    ".resting"):
            assert own not in body, f"{fn} derives a state from {own}"
    under = _fn(script, "function restUnder(")
    assert 'n.since_at_least ? "over " : ""' in under and "agoS(n.since_age_s)" in under
    assert "dayRibbon(rb, true)" in under
    page = _fn(script, "function restBody(")
    assert "x.sentence" in page and "dayRibbon(rb)" in page
    assert 'sparkline((v.need || {}).points, { lo: 0, hi: 1, label: "sleep need" })' in page
    #: A person's strip is the same primitive: in view, and the gaps between.
    strip_ = _fn(script, "function personStrip(")
    assert 'ribbon(spans, { cls: k => (k === "in view" ? "ok" : "gap"), legend: false })' \
        in strip_
    assert "Date.parse(strip.from_ts)" in strip_ and "Date.parse(strip.to_ts)" in strip_


def test_the_top_bar_no_longer_says_since_about_the_jobs_last_look(script: str) -> None:
    """A FAULT MET WHILE BUILDING SLICE 5. The rest chip's hover read "since"
    and `quiet.resting_at`, which is `mind.rest_beats`' own stamp: that job
    rewrites its row on every ten-second run (held to the writer in
    `test_console_rest.py`), so the stamp is when it last looked."""
    strip_ = _fn(script, "function strip(")
    assert '"since " + o.quiet.resting_at' not in strip_
    assert "o.quiet.resting_at" not in strip_ and "o.quiet.rest_looked_at" in strip_
    assert '"as the mind last looked"' in strip_
    assert "since when is on Feel" in strip_


def test_the_countdown_is_the_brains_figure_counted_down_by_time_passed(script: str) -> None:
    """THE PAGE HOLDS NO RULE OF THE RELEASE. What it prints is the route's
    `left_s`, less the time passed since the answer was read; the length of
    the wait in its sentence is the route's `cooldown_s`; and the mute's
    switch stays the top bar's."""
    left = script.split("const leftOf = d =>", 1)[1].split("};\n", 1)[0]
    assert "(viewOf(d) || {}).release" in left and "isNum(r.left_s)" in left
    assert "r.left_s - (Date.now() - (d.at || Date.now())) / 1000" in left
    word = script.split("const releaseWord = d =>", 1)[1].split(";\n", 1)[0]
    assert 's <= 0 ? "due now" : "in " + spanS(s)' in word
    #: A countdown that ticks is not a change of the card: its figures are in
    #: the units the summary's change test takes out.
    span = script.split("const spanS = s =>", 1)[1].split(";\n", 1)[0]
    assert 'Math.round(s) + "s"' in span and 'Math.round(s / 60) + "m"' in span
    sig = script.split("const glanceSig = node =>", 1)[1].split(";\n", 1)[0]
    found = re.search(r'\.replace\(/(.+?)/g, "\$1"\)', sig, re.S)
    assert found
    assert re.sub(found.group(1), r"\1", "comes offin 6m") == \
        re.sub(found.group(1), r"\1", "comes offin 4m")
    for fn in ("function muteUnder(", "function muteBody("):
        body = _fn(script, fn)
        assert "releaseWord(d)" in body, fn
        for own in ("600", "10 min", "ten minutes", "Date.parse(r.leave_ts)", "cooldown_s *"):
            assert own not in body, f"{fn} spells the wait itself ({own})"
        for write in ("api(", "postJson(", "setMute(", "/api/robot"):
            assert write not in body, f"{fn} can switch the mute: {write}"
    page = _fn(script, "function muteBody(")
    assert "mins = spanS(v.cooldown_s)" in page and "hhmm(r.release_ts)" in page
    assert "x.sentence" in page
    assert "The switch is the mic button in the top bar" in page
    #: The figure the card feeds the map is that same word, or nothing.
    assert 'fig: ["release", releaseWord],' in dict(_domain_sections(script)["act"])["Mute"]
    #: The job whose tick takes it off, by the writer's own name.
    from brain.mind_loop import loop

    assert f'const RELEASE_JOB = "{loop.RESIDENTS_JOB}";' in script
    for fn in ("function muteUnder(", "function muteBody("):
        assert "jobOn(d.health, RELEASE_JOB) === false ? offLine(NO_RELEASER)" in _fn(script, fn)


def test_a_slice_5_faculty_that_is_switched_off_says_so_from_the_brains_report(
    script: str,
) -> None:
    """Each `offLine` a slice 5 card draws reads one named field of
    `/api/health` that the brain really serves, and an unknown is not "off".
    The rest gate off holds it awake; no rest watcher means no row of the day
    is written; the scrobbler has its own switch."""
    app = (REPO_ROOT / "brain" / "src" / "brain" / "app.py").read_text(encoding="utf-8")
    assert '"rest": self.gates.config.rest_mode if self.gates else None,' in app
    assert re.search(r'"rest_watch": \(self\.rest_watch\.snapshot\(\)\s+'
                     r"if self\.rest_watch else None\),", app)
    music = (REPO_ROOT / "brain/src/brain/mind_loop/briefing_music.py").read_text(
        encoding="utf-8")
    assert '"enabled": self.config.scrobble,' in music
    assert 'raw = get("BRAIN_MIND_SCROBBLE")' in music
    loop_src = (REPO_ROOT / "brain/src/brain/mind_loop/loop.py").read_text(encoding="utf-8")
    assert '"music": self._music_health(),' in loop_src
    off = script.split("const restGateOff = () =>", 1)[1].split(";\n", 1)[0]
    assert '((healthNow || {}).gates || {}).rest === "off"' in off
    scrobble = script.split("const scrobbleOff = d =>", 1)[1].split(";\n", 1)[0]
    assert ".mind || {}).music || {}).enabled === false" in scrobble
    assert "BRAIN_MIND_SCROBBLE" in script.split("const SCROBBLE_SWITCH =", 1)[1].split(
        ";\n", 1)[0]
    rest_over = script.split("const restOver = o =>", 1)[1].split(";\n", 1)[0]
    assert "restGateOff() ? offLine(REST_GATE_OFF)" in rest_over
    for fn, reading in (
            ("function restBody(", "restGateOff() ? offLine(REST_GATE_OFF)"),
            ("function restBody(", "b && b.rest_watch === null ? offLine(REST_WATCH_OFF)"),
            ("function musicUnder(", "scrobbleOff(d) ? offLine(SCROBBLE_SWITCH)"),
            ("function musicBody(", "scrobbleOff(d) ? offLine(SCROBBLE_SWITCH")):
        assert reading in _fn(script, fn), f"{fn} cannot say it is switched off"
    #: The rest gate's one setting stays beside the gates: a setting has one
    #: home, and the Rest page links to it and draws no second editor.
    from brain.console import knobs as knobmod

    #: Matched on a name's own segment: `price.base.interest` (752) holds the
    #: letters but is the interest producer's price, homed on Curiosities.
    assert [n for n in knobmod.CATALOGUE_BY_NAME
            if "rest" in n.split(".")] == ["gate.rest"]
    heard = dict(_domain_sections(script)["perceive"])["Was that for me?"]
    assert "gate.rest" in _knob_names(heard)
    assert 'el("a", { href: "#/perceive/was-that-for-me" }, "Was that for me?")' in _fn(
        script, "function restBody(")
    #: A service never probed is not called down.
    assert ('const upWord = x => (x.reachable === true ? "reachable" : x.reachable === false '
            '? "unreachable" : "not probed");') in script
    assert 'v === true ? "reachable" : v === false ? "unreachable" : null' in script


def test_what_slice_5_says_has_no_source(script: str) -> None:
    """One thing the plan names has no source (`test_console_world.py` checks
    the tree for a writer): two face ids becoming one. Both the card and the
    page say so with the reason, and nothing counts a merge."""
    for fn in ("function facesGlance(", "function facesBody("):
        assert 'noSource("merges", NO_MERGE_ROW)' in _fn(script, fn), fn
    assert re.search(r'\nconst NO_MERGE_ROW = "[^"]{40,}', script)
    assert "merged_into" in script.split("const NO_MERGE_ROW =", 1)[1].split(";\n", 1)[0]
    for word in ("merges_today", "merged_today"):
        assert word not in script


def test_a_slice_5_summary_prints_counts_labels_and_ages(script: str) -> None:
    """These routes carry words for the pages (the description, a scene
    event, a track's title, a person's name), so each SUMMARY is held to
    counts, ages, shapes and the code's closed words: it reads no field that
    carries prose, and every word it prints from a row has passed the label
    test or is one of the page's own words for a closed set. The pages print
    the server's sentence, never one rebuilt from a row."""
    for fn in (*SLICE_5_GLANCES, "function dayRibbon("):
        body = _fn(script, fn)
        for prose in ("text", "title", "artist", "album", "sentence", "who", "actor", "words",
                      "cause_words", "detail", "last_error", "name", "key", "tracks", "zone"):
            assert not re.search(r"\." + prose + r"\b", body), f"{fn} reads .{prose}"
    for fn, guards in (
            ("function restUnder(", ("labelOf(n.cause)",)),
            ("function muteUnder(", ("BY_WORDS[by.by] ? BY_WORDS[by.by] : null",)),
            ("function sceneUnder(", ("labelOf(s.activity)",)),
            ("function musicUnder(", ("checkWord(s.check_reason)", "reachWord(")),
            ("function usageGlance(", ("labelOf(toolName(x.tool))",))):
        for guard in guards:
            assert guard in _fn(script, fn), (fn, guard)
    assert "const checkWord = v => (labelOf(v) ? v.replace(/_/g, \" \") : null);" in script
    by = script.split("const BY_WORDS = {", 1)[1].split("};", 1)[0]
    from brain.body import mute

    assert set(re.findall(r"\b([a-z]+): \"", by)) == set(mute.MUTE_SOURCES)
    #: One sentence a list, the server's.
    for fn, lists in (("function restBody(", 1), ("function muteBody(", 1),
                      ("function facesBody(", 1), ("function comingsBody(", 2)):
        assert _fn(script, fn).count("x.sentence") == lists, fn
    #: The pages may show the words, as pages always have.
    scene = _fn(script, "function sceneBody(")
    assert "g.text" in scene and "x.text" in scene
    assert "x.title" in _fn(script, "function musicBody(")
    #: The tools' counts are the route's; no call's argument is on the card.
    for fn in ("function usageGlance(", "function usageBody("):
        body = _fn(script, fn)
        assert "arguments" not in body and ".result" not in body, fn
    usage = _fn(script, "function usageBody(")
    assert "scan.floor_day && day < scan.floor_day ? null" in usage, (
        "a day the count did not reach is drawn as zero")
    assert "scan.capped ? el(" in usage


# ------------------------------- 649 slice 6: more kinds of thought, the charts
#
# The plan's 7.9 and 7.7. `tests/contract/test_console_faculties.py` owns the
# eleven domains and holds every key and field to its writer, and
# `test_console_series.py` the seven series; these arms hold the page to
# them: each card is a domain's own page with a summary and a figure on the
# map, says so when the brain is older than the name, when its faculty is
# switched off and when a thing has no source, prints no word of his in a
# summary, and every series the brain serves has a chart on a card's page.

#: The cards slice 6 added or rebuilt, as `(stage, title): (domain, reader,
#: the poll's figure it names, the figure it feeds, has live rows from the
#: poll)`. Exactly one of the two figures is named.
SLICE_6_CARDS = {
    ("world", "Seen activities"): ("seen_activity", "seenLoad", "seen doing", None, False),
    ("feel", "Body feel"): ("soma", "somaLoad", "body feel", None, False),
    ("feel", "Tastes"): ("taste", "tasteLoad", "tastes", None, False),
    ("feel", "Interests"): ("interests", "interestsLoad", "interests", None, False),
    ("think", "What he answers"): ("motive_gains", "gainsLoad", "agenda", None, False),
    ("think", "Realizations"): ("loom", "loomLoad", None, "realizations", False),
    ("think", "Rituals"): ("rituals", "ritualsLoad", "rituals", None, False),
    ("think", "Its own activities"): ("activity", "activityLoad", "doing", None, True),
    ("think", "Expectation"): ("predict", "predictLoad", "expectation", None, False),
    ("remember", "People it knows"): ("people", "peopleLoad", "people", None, True),
    ("remember", "Notes"): ("correspond", "noteLoad", "note", None, False),
}

#: The summaries that read a slice 6 domain: under the poll's rows, or alone.
SLICE_6_GLANCES = ("function ritualsGlance(", "function activityUnder(", "function seenGlance(",
                   "function somaGlance(", "function tasteGlance(", "function interestsGlance(",
                   "function predictGlance(", "function loomGlance(", "function gainsGlance(",
                   "function noteGlance(", "function peopleUnder(")

#: The eight figures slice 6's cards name that the poll serves from this
#: slice: the map row, its stage, and the overview field the row reads.
SLICE_6_POLLED = {
    "seen doing": ("world", "seen_phrases_n"),
    "body feel": ("feel", "vitals_degraded_n"),
    "tastes": ("feel", "tastes_n"),
    "interests": ("feel", "interests_n"),
    "rituals": ("think", "rituals_n"),
    "doing": ("think", "activity"),
    "expectation": ("think", "forecasts_open_n"),
    "note": ("remember", "note_waiting"),
}


def _faculty_block(script: str) -> str:
    return script.split("const FACULTY = {", 1)[1].split("\n};", 1)[0]


def test_each_slice_6_card_is_a_domains_own_page_with_a_summary_and_a_figure(
        script: str) -> None:
    """THE THREE LEVELS for slice 6's cards, by name. Each is a section whose
    page IS a mind domain's page (`mindSection`), whose summary reads that
    domain through `facultyRead` inside the route's bound, and which names
    the figure on the map that carries it. Every domain the brain added has
    its card, its reader and its block on the page, and no other does."""
    from brain.console import domain_views, faculty_views

    sections = _domain_sections(script)
    nodes = _node_rows(script)
    cells = _cell_specs(script)
    reads = dict(re.findall(r'\nconst ([a-z]+Load) = facultyRead\("([a-z_]+)"\);', script))
    new = set(faculty_views.DOMAINS) | {"loom"}
    assert set(reads.values()) == new == {v[0] for v in SLICE_6_CARDS.values()}
    assert script.count("facultyRead(") == len(reads) == 11
    reader = script.split("const facultyRead = name =>", 1)[1].split(";\n", 1)[0]
    assert '"/api/mind/domain/" + name + qs({ limit: 40 })' in reader
    assert 1 <= 40 <= domain_views.ITEM_LIMIT
    for (domain, title), (name, load, polled, fed, live) in SLICE_6_CARDS.items():
        src = dict(sections[domain])[title]
        assert reads[load] == name, (title, reads[load])
        assert f'mindSection("{name}", "{domain}")' in src, (
            f"{title}'s page is not the {name} domain's own")
        if polled:
            assert f'fig: "{polled}"' in src and polled in nodes[domain][0], title
        else:
            assert f'fig: ["{fed}", ' in src and fed in nodes[domain][1], title
            assert fed in CARD_FED[domain] and fed in SLICE_6_FED, fed
        if live:
            #: The live rows are the poll's, and the domain's part is under them.
            assert f"gload: {load}" in src and "under:" in src, title
            assert "over:" in src or "withOver(" in src, title
        else:
            assert f"load: {load}, glance:" in src and "over:" not in src, title
        #: BRIEF 826: People it knows draws its one setting (held below);
        #: BRIEF 947b: Tastes its depth settings (held below).
        if title not in ("People it knows", "Tastes"):
            assert "knobs:" not in src, f"{title} draws a setting"
    for label, (stage, field) in SLICE_6_POLLED.items():
        assert label in nodes[stage][0] and cells[stage][label][0] == field, label
        assert not re.search(r'\bfig: \["' + re.escape(label) + '", ', script), label
    #: The page: a faculty's own block where it has one, the plain list where
    #: its members are the list every domain page draws, and nothing else.
    block = _faculty_block(script)
    #: BRIEF 973: and `projects`, whose page is the projects domain's.
    assert set(re.findall(r"\n  ([a-z_]+): \{", block)) == new | {"projects"}
    assert re.findall(r"\n  ([a-z_]+): \{[^\n]*list: true", block) == ["loom"]
    page = script.split("function mindDomainPage(", 1)[1].split(
        "\nfor (const spec of DOMAINS)", 1)[0]
    assert "const fac = FACULTY[name];" in page and "slot.appendChild(fac.body(d));" in page
    assert "if (!fac || fac.list) slot.appendChild(table(" in page
    assert 'const order = fac ? fac.order || "" : "newest ";' in page
    #: The People card took the stored row's page in, and answers at its address.
    assert _was(dict(sections["remember"])["People it knows"]) == ["people"]
    assert 'stateRow("mind.people")' not in script
    titles = {t for rows in sections.values() for t, _ in rows}
    assert "People" in {t for t, _ in sections["world"]} and "Reverie" in titles
    for link in ('"#/think/reverie-arms"', '"#/think/questions-for-him"', '"#/think/agenda"',
                 '"#/world/people"'):
        assert link in block, f"no faculty page links to {link}"
    #: What it began and ended, and what it saw that was new, are second cards.
    assert 'bodyCard("Think \u203a What it began and ended", DOINGS, isLive)' in dict(
        sections["think"])["Its own activities"]
    assert 'bodyCard("World \u203a New and returning", SIGHTINGS, isLive)' in dict(
        sections["world"])["Seen activities"]


def test_a_brain_older_than_slice_6s_domains_is_said_to_be_older(script: str) -> None:
    """THE PAGE AND THE BRAIN LAND APART. A brain whose whitelist does not
    hold the name answers 404, which is read as `old`: every reading is a
    dash that says the brain does not serve it, the card says so in words,
    and no summary reads through an answer that is not there. The page says
    the same instead of printing the 404 as a fault. The poll's rows above a
    card are drawn whatever the route answers."""
    for fn in SLICE_6_GLANCES:
        body = _fn(script, fn)
        assert "const v = viewOf(d)" in body and "whyNo(d, " in body, fn
        assert "oldLine(d)," in body, f"{fn} does not say the brain is older in words"
        assert "d.view." not in body, f"{fn} reads the answer around viewOf"
        assert "sumOf(v)" in body, f"{fn} reads a summary that may be null"
    assert "const sumOf = v => (v && v.summary) || {};" in script
    for over in ("const activityOver = o =>", "const peopleOver = o =>"):
        rows = script.split(over, 1)[1].split(";\n", 1)[0]
        assert "ovRow(o, " in rows and "viewOf(" not in rows, over
    page = script.split("function mindDomainPage(", 1)[1].split(
        "\nfor (const spec of DOMAINS)", 1)[0]
    assert "if (fac && e.status === 404) {" in page and "NOT_SERVED" in page
    #: A block that throws on an answer in a shape it did not expect costs
    #: the page that block, never the page.
    assert "try { slot.appendChild(fac.body(d)); }" in page


def test_a_slice_6_faculty_that_is_switched_off_says_so_from_the_brains_report(
    script: str,
) -> None:
    """Each `offLine` a slice 6 card draws reads one named field the running
    brain really reports, and an unknown is not "off": a job the mind
    registers only when its switch is on, the reflective faculties' own map
    (their jobs are registered either way), the activities' and the
    expectation's own flags, and the gains' own reader on the route."""
    from brain.console import knobs as knobmod
    from brain.mind_loop import activities, loop, reflective
    from mind.drives import DRIVES

    from mind import motive_gains

    root = REPO_ROOT / "brain" / "src" / "brain" / "mind_loop"
    loop_src = (root / "loop.py").read_text(encoding="utf-8")
    for const, job in (("SOMA_JOB", loop.SOMA_JOB), ("TASTE_JOB", loop.TASTE_JOB),
                       ("SEEN_JOB", loop.RHYTHM_JOB)):
        assert f'const {const} = "{job}";' in script, const
    #: The soma and rhythm jobs are among the mind's unconditional ones, so
    #: either missing from the brain's list is the mind itself not running.
    assert {loop.SOMA_JOB, loop.RHYTHM_JOB} <= {spec.name for spec in loop.JOB_SPECS}
    #: The verdict miner's job is registered only where its switch is on, and
    #: the seen-activity tick rides the rhythm job's own handler.
    assert re.search(r"if self\.config\.taste_verdicts:\s+out\.append\(JobSpec\(name=TASTE_JOB",
                     loop_src)
    assert 'taste_verdicts=flag("BRAIN_MIND_TASTE_VERDICTS", cls.taste_verdicts),' in loop_src
    rhythm = loop_src.split("async def tick_rhythm(self)", 1)[1].split("async def ", 1)[0]
    assert "seen_activity_engine.tick, self.store, self.now()" in rhythm
    assert '"expectation": {"enabled": self.config.expectation},' in loop_src
    assert 'expectation=flag("BRAIN_MIND_EXPECTATION", cls.expectation),' in loop_src
    assert 'activities=flag("BRAIN_MIND_ACTIVITIES", cls.activities),' in loop_src
    assert '"activities": (self.activities_task.health()' in loop_src
    assert '"reflective": self._reflective_health(),' in loop_src
    assert '"enabled": bool(getattr(self.config, "activities", False)),' in (
        root / "activities.py").read_text(encoding="utf-8")
    refl = (root / "reflective.py").read_text(encoding="utf-8")
    assert '"enabled": self.config.enabled,' in refl
    for name, env in (("loom", "BRAIN_MIND_LOOM"),):
        assert f'"{name}": self.{name},' in refl and f'"{name}": "{env}",' in refl
        assert name in reflective.PHASES
    #: A reflective job is registered whether or not its switch is on, so
    #: the job list cannot say; the page reads the faculties' own map.
    assert {reflective.LOOM_JOB} <= {spec.name for spec in reflective.JOB_SPECS}
    #: 739: predict is retired. No switch, no job; its page says retired.
    assert "flag(\"BRAIN_MIND_PREDICT" not in refl and "PREDICT_SWITCH" not in script
    assert "retiredLine(s)," in _fn(script, "function predictGlance(")
    off = script.split("const reflectiveOff = (h, name) =>", 1)[1].split(";\n", 1)[0]
    assert ".mind || {}).reflective || {}).enabled || {})[name] === false" in off
    for line in ('const loomOff = h => reflectiveOff(h, "loom");',
                 "const somaOff = h => jobOn(h, SOMA_JOB) === false;",
                 "const tasteOff = h => jobOn(h, TASTE_JOB) === false;",
                 "const seenOff = h => jobOn(h, SEEN_JOB) === false;",
                 "const activitiesOff = h => (((h || {}).mind || {}).activities || {})"
                 ".enabled === false;",
                 "const expectationOff = h => (((h || {}).mind || {}).expectation || {})"
                 ".enabled === false;"):
        assert line in script, line
    for const, env in (("ACTIVITIES_SWITCH", "BRAIN_MIND_ACTIVITIES"),
                       ("EXPECTATION_SWITCH", "BRAIN_MIND_EXPECTATION"),
                       ("LOOM_SWITCH", "BRAIN_MIND_LOOM"),
                       ("TASTE_SWITCH", "BRAIN_MIND_TASTE_VERDICTS"),
                       ("GAINS_SWITCH", motive_gains.ENABLED_ENV)):
        held = script.split(f"const {const} =", 1)[1].split(";\n", 1)[0]
        assert env in held, (const, env)
    for fn, reading in (
            ("function activityUnder(",
             "activitiesOff((d || {}).health) ? offLine(ACTIVITIES_SWITCH)"),
            ("function seenGlance(", "seenOff((d || {}).health) ? offLine(SEEN_SWITCH)"),
            ("function somaGlance(", "somaOff((d || {}).health) ? offLine(SOMA_SWITCH)"),
            ("function tasteGlance(", "tasteOff((d || {}).health) ? offLine(TASTE_SWITCH)"),
            ("function loomGlance(", "loomOff((d || {}).health) ? offLine(LOOM_SWITCH)"),
            #: The gains' switch is the route's own answer: the faculty's
            #: reader, asked in the running brain (`summary.enabled`).
            ("function gainsGlance(", "s.enabled === false ? offLine(GAINS_SWITCH)")):
        assert reading in _fn(script, fn), f"{fn} cannot say it is switched off"
    #: And the pages say it from the same predicates, through the one line.
    block = _faculty_block(script)
    for said in ("off: h => (activitiesOff(h) ? ACTIVITIES_SWITCH : null)",
                 "off: h => (seenOff(h) ? SEEN_SWITCH : null)",
                 "off: h => (somaOff(h) ? SOMA_SWITCH : null)",
                 "off: h => (tasteOff(h) ? TASTE_SWITCH : null)",
                 "off: h => (loomOff(h) ? LOOM_SWITCH : null)",
                 "off: (h, d) => (sumOf(d).enabled === false ? GAINS_SWITCH : null)",
                 "expectationOff(healthNow) ? offLine(EXPECTATION_SWITCH) : null"):
        assert said in block, said
    page = script.split("function mindDomainPage(", 1)[1].split(
        "\nfor (const spec of DOMAINS)", 1)[0]
    assert "const off = fac && fac.off ? fac.off(healthNow, d) : null;" in page
    assert "if (off) slot.appendChild(offLine(off));" in page
    #: No declared setting tunes any of these faculties, so no card draws one
    #: (`test_a_setting_is_edited_beside_its_faculty...` holds the cards). The
    #: agenda's prices are not a faculty's setting: an origin's BASE (752's
    #: `price.base.interest` among them) is drawn with the other prices on
    #: Curiosities, and nowhere beside the faculty its origin is named for.
    from mind import prices

    curiosities = next(src for rows in _domain_sections(script).values()
                       for title, src in rows if title == "Curiosities")
    assert set(prices.BASE.values()) <= set(_knob_names(curiosities))
    #: BRIEF 826: the one exception, the days after which a person nobody
    #: named is retired by the nightly leg, drawn beside People it knows.
    from mind import people_expiry

    people_card = next(src for rows in _domain_sections(script).values()
                       for title, src in rows if title == "People it knows")
    assert _knob_names(people_card) == [people_expiry.EXPIRE_DAYS_KNOB]
    #: BRIEF 947b (design 3.4): the second exception, a taste's depth
    #: settings, drawn beside Tastes.
    from mind import taste_depth

    depth = [s.name for s in taste_depth.SETTINGS]
    tastes_card = next(src for rows in _domain_sections(script).values()
                       for title, src in rows if title == "Tastes")
    assert _knob_names(tastes_card) == depth
    for word in ("ritual", "taste", "interest", "soma", "predict", "loom", "motive",
                 "activit", "correspond", "people", "eras"):
        assert not [n for n in knobmod.CATALOGUE_BY_NAME
                    if word in n and n not in prices.BASE.values()
                    and n != people_expiry.EXPIRE_DAYS_KNOB and n not in depth], word
    #: The page's closed sets are the writers' own.
    held = script.split("const ACTIVITY_REASONS = [", 1)[1].split("];", 1)[0]
    assert tuple(re.findall(r'"([^"]+)"', held)) == activities.REASONS
    needs = script.split("const NEED_CHARTS = [", 1)[1].split("]", 1)[0]
    assert tuple(re.findall(r'"([a-z]+)"', needs)) == tuple(DRIVES)


def test_what_slice_6_says_has_no_source(script: str) -> None:
    """Three things the plan names have no source: the day notes (files, in
    no store row), a chart of the head's gap (only the current value is
    kept: `test_console_series.py` holds that to the writer) and eras
    (`test_console_faculties.py` holds why nothing can write the row). Each
    says so with its reason, on the card and on the page, and nothing draws
    a reading for one."""
    for fn, said in (
            ("function noteGlance(", 'noSource("day notes", NO_DAY_NOTES)'),
            ("function headBody(", 'noSource("a chart of the gap", NO_GAP_HISTORY)'),
            ("function chaptersUnder(", 'noSource("eras", NO_ERAS)')):
        assert said in _fn(script, fn), fn
    assert _fn(script, "function chaptersUnder(").count('noSource("eras", NO_ERAS)') == 2
    assert 'noSource("day notes", NO_DAY_NOTES)' in _faculty_block(script)
    chapters = script.split("const CHAPTERS = stateRow(", 1)[1].split("\n  kv));", 1)[0]
    assert 'noSource("eras, the longer stretches its life falls into", NO_ERAS)' in chapters
    for const in ("NO_DAY_NOTES", "NO_GAP_HISTORY", "NO_ERAS"):
        assert re.search(r"\nconst " + const + r' = "[^"]{40,}', script), const
    joined = re.sub(r'"\s*\+\s*"', "", script)
    assert "a series the brain does not serve yet (the plan's 7.7)" not in joined
    for word in ('mindSection("eras"', "/api/mind/domain/eras", 'seriesPanel("head'):
        assert word not in script, word


def test_a_slice_6_summary_prints_counts_labels_and_ages(script: str) -> None:
    """These domains carry words for the pages (a ritual's title, a taste, an
    interest, a person's name, facts and relation, the note, a vital's line),
    so each SUMMARY is held to the route's `summary`, the items' labels and
    the code's closed words: it reads no field that carries prose, and every
    word it prints from a row has passed the label test or is one of a closed
    set the page holds equal to the writer's."""
    for fn in SLICE_6_GLANCES:
        body = _fn(script, fn)
        for prose in ("text", "sentence", "line", "name", "relation", "facts", "why", "title",
                      "phrase", "label", "question", "signature", "value"):
            assert not re.search(r"\." + prose + r"\b", body), f"{fn} reads .{prose}"
        #: A reason is read through the closed set, or not at all.
        assert body.count(".reason") == body.count("reasonWord(s.reason)"), fn
    for fn, guards in (
            ("function activityUnder(", ("reasonWord(s.reason)", "labelOf(s.was)")),
            ("function seenGlance(", ("labelOf(s.last_fold)",)),
            ("function somaGlance(", ("labelOf(x.item_key)", "labelOf(x.status)")),
            ("function interestsGlance(", ("labelOf(p.date)",)),
            ("function noteGlance(", ("labelOf(k)",)),
            ("function peopleUnder(", ("labelOf(s.newest_fact_on)",))):
        for guard in guards:
            assert guard in _fn(script, fn), (fn, guard)
    tally = script.split("const tally = by =>", 1)[1].split(";\n", 1)[0]
    assert ".filter(labelOf)" in tally
    over = script.split("const activityOver = o =>", 1)[1].split(";\n", 1)[0]
    assert 'ovRow(o, "think", "activity", "doing", v => v || "nothing of its own")' in over
    #: The pages may show the words, as pages always have, and print the
    #: server's sentence, never one rebuilt from a row.
    block = _faculty_block(script)
    for shown in ("x.text", "f.text", "x.line", "x.relation", "it.text"):
        assert shown in block, shown
    assert block.count("x.sentence") == 2
    for own in ("EVENT_WORDS", "which it had given", "the usual day's 0"):
        assert own not in script, f"the page rebuilds a forecast's sentence ({own})"


def test_every_series_the_brain_serves_has_a_chart_on_a_cards_page(script: str) -> None:
    """THE PLAN'S 7.7. Five series had no card and seven are new; each is a
    chart on the page of the card it belongs to, read through the one series
    panel and one at a time. The felt mood's two are the Affect page's, drawn
    from its own route, and are the only two with no panel."""
    from brain.console import series_views
    from mind.drives import DRIVES

    drawn = set(re.findall(r'seriesPanel\("([a-z_.]+)"', script))
    #: The three needs are one panel a name, the names the mind's own.
    assert 'seriesPanel("drive." + n, UNIT)' in script
    drawn = (drawn - {"drive."}) | {f"drive.{name}" for name in DRIVES}
    assert drawn == set(series_views.NAMES) - {"mood.valence", "mood.arousal"}, (
        drawn ^ set(series_views.NAMES))
    sections = _domain_sections(script)
    for domain, title, charts, stage in (
            ("feel", "Mood", "MOOD_LAYERS", "Feel"), ("feel", "Drives", "NEED_CHARTS", "Feel"),
            ("feel", "Rest and sleep", "REST_CHARTS", "Feel"),
            ("act", "Speech today", "REPLY_CHARTS", "Act")):
        src = dict(sections[domain])[title]
        assert f'more: root => chartCards(root, "{stage}", {charts})' in src, title
    for charts, names in (
            ("MOOD_LAYERS", ("mood.valence_slow", "mood.valence_fast", "mood.arousal_slow",
                             "mood.arousal_fast")),
            ("REST_CHARTS", ("rest.depth", "rest.need")),
            ("REPLY_CHARTS", ("replies.heard", "replies.attempted")),
            ("SPEED", ("first_sound.speech_end", "text_to_voice", "commit_to_submit",
                       "first_sound.attach", "run.ttft_ms", "run.total_ms"))):
        held = script.split(f"const {charts} = [", 1)[1].split("\n];", 1)[0]
        assert tuple(re.findall(r'seriesPanel\("([a-z_.]+)"', held)) == names, charts
    panel = script.split("const seriesPanel = (name, opts) =>", 1)[1].split("\n});", 1)[0]
    assert 'qs({ limit: 400 })' in panel and 400 <= series_views.MAX_LIMIT
    assert "since" not in panel, "a chart asks for a window the page would have to spell"


# ---------------------------------------------------------------- slice 7


def test_each_dot_is_drawn_from_the_event_of_the_row_it_stands_for(
        script: str, source: str) -> None:
    """BRIEF 649 SLICE 7 (the plan's 7.11). The stream had no `perception` and
    no `mood` producer, so World, Perceive and Feel moved from the difference
    between two polls, and an emotion and a recall drew a dot from a card's
    read up to two minutes late. Each of the seven events
    (`brain/console/dot_events.py`) is listened for and moves the map by the
    plan's own table: World to Perceive; a line left stops at Perceive, dim;
    Perceive to Feel for an exchange that moved the mood, and Feel to Think
    for the mood moving; a ring on Think for a pass ending; Think to Act for
    an act of its own; Act to World for an expression; Remember to Think for
    a recall."""
    from brain.console import dot_events
    from brain.console.events import CONTRACT_EVENTS, EXTRA_EVENTS

    flow = _fn(script, "function flowFor(")
    listened = script.split('for (const name of ["hello"', 1)[1].split("]) {", 1)[0]
    for name, moves in (
            ("pass", 'return "~think";'),
            ("perception", 'return "looked";'),
            ("mood", 'return d.kind === "exchange" ? "moved" : "felt";'),
            ("act", 'return d.did === false ? "@think" : "bid";'),
            ("recall", 'return "recalled";'),
            ("gate", 'return d.admit === false ? "overheard" : null;'),
            ("expression", 'return "expressed";')):
        assert name in dot_events.DOT_EVENTS and name in CONTRACT_EVENTS + EXTRA_EVENTS, name
        assert f'"{name}"' in listened, f"the stream does not listen for {name}"
        lines = [ln for ln in flow.splitlines() if f'ev.name === "{name}"' in ln]
        assert len(lines) == 1 and moves in lines[0], (name, lines)
    assert set(re.findall(r'ev\.name === "([a-z_]+)"', flow)) >= set(dot_events.DOT_EVENTS)
    #: A turn's events of a PASS are not a reply's: a gate decision and an
    #: expression come after the pass test; a recall into a pass is still
    #: memory feeding thought, and comes before it.
    own = flow.index("if (own) return null;")
    assert flow.index('ev.name === "recall"') < own < flow.index('ev.name === "gate"')
    assert own < flow.index('ev.name === "expression"')
    flows = script.split("const FLOWS = {", 1)[1].split("\n};", 1)[0]
    for name, hops, cls in (("looked", '["world", "perceive"]', "in"),
                            ("moved", '["perceive", "feel"]', "in"),
                            ("felt", '["feel", "think"]', ""),
                            ("bid", '["think", "act"]', ""),
                            ("overheard", '["world", "perceive"]', "in dim"),
                            ("expressed", '["act", "world"]', "out"),
                            ("recalled", '["remember", "think"]', "keep")):
        assert re.search(r"\n  " + name + r": +\{ hops: " + re.escape(hops)
                         + r', cls: "' + cls + '"', flows), name
    #: Dim is drawn dim, and the key under the map says what it is.
    assert ".wires circle.pd.dim{opacity:.5}" in source
    key = script.split("const flowKey = () =>", 1)[1].split(";\n", 1)[0]
    assert 'el("i", { class: "in dim" }), "a line heard and left stops at Perceive"' in key
    #: The payload's own keys, and no other, are what a rule reads.
    read = set(re.findall(r"\bd\.([a-z_]+)\b", flow.split("SLICE 7 (the plan's 7.11)", 1)[1]
                          .split('if (ev.name === "frame")', 1)[0]))
    assert read == {"kind", "did", "admit"}, read
    assert read <= set().union(*dot_events.DOT_KEYS.values())


def test_a_dot_the_brain_sends_is_never_inferred_as_well(script: str) -> None:
    """THE FALLBACK, AND ITS END. A brain that publishes the dots' events
    names them on `hello` (`dots`), and for it the poll's rule for the same
    dot is skipped and the card's late dot is not drawn: the event has drawn
    it already, at the write. A brain from before the slice names none, and
    the page goes on as it did. Asked when the dot would be drawn, so a brain
    restarted into the slice is believed from its next `hello`."""
    from brain.console import dot_events

    stream = script.split("const stream = {", 1)[1].split("\n};", 1)[0]
    assert ("makes(name) { const d = (this.hello || {}).dots; "
            "return Array.isArray(d) && d.includes(name); },") in stream
    assert 'if (name === "hello") { this.hello = data; this.setState("open"); }' in stream
    flashes = script.split("const POLL_FLOWS = [", 1)[1].split("\n];", 1)[0]
    rules = re.findall(r'\["(@?[a-z]+)", \(a, b\) => (?:[^\[\]]|\[[^\]]*\])*?(?:, "([a-z]+)")?\]',
                       flashes)
    replaced = sorted((name, sent) for name, sent in rules if sent)
    assert replaced == [("felt", "mood"), ("looked", "perception"), ("looked", "perception"),
                        ("overheard", "gate")], replaced
    #: Every rule for those three flows names its event: none is left to
    #: draw a second dot.
    for name, sent in rules:
        assert bool(sent) == (name in ("felt", "looked", "overheard")), (name, sent)
    org = script.split("function organism(", 1)[1].split("\n}\n", 1)[0]
    assert "for (const [name, test, sent] of POLL_FLOWS) {" in org
    assert "if (sent && stream.makes(sent)) continue;" in org
    named = re.findall(r'\bflow: \["([a-z]+)", [^\n]*, "([a-z]+)"\]',
                       script.split("const DOMAINS = [", 1)[1])
    assert sorted(named) == [("expressed", "expression"), ("recalled", "recall")], named
    for _flow, sent in replaced + named:
        assert sent in dot_events.DOT_EVENTS, sent
    #: The page says which it is looking at, in three states.
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "if (!stream.hello) {" in home and "} else if (!missing.length) {" in home
    assert 'const offHello = stream.on("hello", sayDots);' in home and "offHello();" in home
    assert sorted(re.findall(r'"([a-z]+)"', home.split("const missing = [", 1)[1]
                             .split("]", 1)[0])) == sorted(dot_events.DOT_EVENTS)
    #: One dot is still partial, and the page says so rather than drawing it.
    assert "a sight that moves the mood has no row of " in home


def _js_table(script: str, name: str) -> dict[str, str]:
    block = script.split(f"const {name} = {{", 1)[1].split("};", 1)[0]
    return dict(re.findall(r'"?([A-Za-z_-]+)"?: "([^"]+)"', block))


def test_the_just_now_strip_says_what_it_is_doing_and_what_just_happened(script: str) -> None:
    """Section 5's first addition, and his question: "what is it doing right
    now?". Above the map on Home: what it is doing this moment (the poll's
    mic, rest, conversation, gaze and activity, with speaking and a reply
    under way brought forward by the stream), then the last ten things that
    happened, each a line built from one stream event's closed words, with
    its age. Kept outside the view so lines gathered on another page are
    there; nothing is stored."""
    from brain.console import dot_events, social_views

    assert "const JUST_MAX = 10;" in script
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "const jn = justStrip();" in home and "jn.stop();" in home
    assert home.index("root.appendChild(jn.box);") < home.index("organism(box, { lanes })")
    #: It listens on every page, from boot, and reads the poll the same way.
    assert 'stream.on("*", ev => just.on(ev));' in script
    boot = _fn(script, "function boot() {")
    assert "hub.sub(justPoll);" in boot
    just_of = _fn(script, "function justOf(ev) {")
    #: A line for each of the seven events, and for the frames every brain
    #: sends; the labels are the ones the smoke run reads back.
    for name in dot_events.DOT_EVENTS:
        assert f'case "{name}":' in just_of, name
    for case in ("noticed", "turn", "frame", "run_state", "knob", "integration", "job"):
        assert f'case "{case}":' in just_of, case
    for label in ('"heard a line and took it"', '"heard a line and left it"', '" arrived"',
                  '" left"', '"saw something happen in the room"', '"its mood moved"',
                  '"an exchange landed: "', '"finished a pass of its own thinking"',
                  '"wanted to act and "', '"acted on its own: "', '"recalled "',
                  '"recall found nothing"', '"played a tone"', '"showed an emotion"',
                  '"called a tool"', '"heard him speak"'):
        assert label in just_of, label
    #: NO WORD OF HIS OR OF A PASS. A line reads an event's declared keys and
    #: a frame's type, trigger, name, kind and flags: never a text, and every
    #: string it prints goes through `word`, the summary cards' label test.
    read = set(re.findall(r"\bd\.([a-z_]+)\b", just_of))
    frame_fields = {"type", "trigger", "name", "muted", "state", "reachable", "key",
                    "last_status"}
    assert read <= set().union(*dot_events.DOT_KEYS.values()) | frame_fields, (
        read - set().union(*dot_events.DOT_KEYS.values()) - frame_fields)
    for wordy in ("text", "thought", "args", "gist", "want", "cause", "transcript"):
        assert wordy not in read, wordy
    assert ("const word = v => (typeof v === \"string\" && v && isLabel(v) "
            "? v.replace(/_/g, \" \") : null);") in script
    #: "WHY NOT?": the reason beside each line it left and each time it held
    #: back, in the brain's own words for the same closed reasons.
    assert _js_table(script, "WHY_WORDS") == social_views.ADDRESSING_WORDS
    assert _js_table(script, "GATE_WORDS") == social_views.GATE_NAMES
    assert _js_table(script, "ACT_WORDS") == social_views.ACT_WORDS
    assert "const why = WHY_WORDS[d.why] || word(d.why);" in just_of
    #: The same thing again raises a count, and the list is ten long.
    store = script.split("const just = {", 1)[1].split("\n};", 1)[0]
    assert "if (top && top.key === key) { top.n += 1; top.t = t; top.local = !!local; }" in store
    assert "if (this.rows.length > JUST_MAX) this.rows.length = JUST_MAX;" in store
    #: An age is against the stream's own clock difference, never a bare date.
    assert "if (this.skew === null || lag < this.skew) this.skew = lag;" in store
    #: What a brain that sends no event for is read from two polls, and said.
    for sent in ("gate", "perception", "mood"):
        assert f'if (!stream.makes("{sent}")' in store, sent
    drawn = _fn(script, "function justStrip() {")
    assert "This brain's stream sends no gate, perception or mood event" in drawn
    assert "never a word of his and nothing of a pass" in drawn
    #: What it is doing now: each chip from a field the poll serves.
    now = _fn(script, "function nowWords(o) {")
    for field in ("feel.resting", "feel.rest_deep", "act.muted", "act.speaking",
                  "quiet.addressing", "quiet.addressed_by", "act.gaze_who", "think.activity"):
        assert field in now, field
    for chip in ('"asleep"', '"dozing"', '"awake"', '"listening"', '"speaking"',
                 '"working on a reply"', '"thinking to itself"', '"looking at "'):
        assert chip in now, chip
    #: Nothing is kept past the tab: no storage of any kind in the strip.
    for block in (store, drawn, just_of, now):
        assert "Storage" not in block and "cookie" not in block


def test_the_strips_poll_fields_are_served(seeded: Any, script: str) -> None:
    """Every field the strip reads off the poll is one `/api/overview`
    serves, by the real view over a seeded store: a strip over a field
    nothing serves is a dash for ever."""
    from brain.console import overview_views

    body = overview_views.overview(seeded, conversation="reachy", inner="reachy-iv")
    store = script.split("const just = {", 1)[1].split("\n};", 1)[0]
    lasts = re.findall(r'\["[a-z ]+", "([a-z]+)", "([a-z_]+)"\]', store)
    assert len(lasts) == 6, lasts
    for key, field in lasts:
        assert field in body[key], f"the strip reads {key}.{field}, which is not served"
    now = _fn(script, "function nowWords(o) {")
    for key, field in set(re.findall(r"\b(act|feel|quiet|think)\.([a-z_]+)\b", now)):
        assert field in body[key], f"the strip reads {key}.{field}, which is not served"
    for key, field in set(re.findall(r"\b[ab]\.(world|perceive|feel|think|act)\.([a-z_]+)\b",
                                     store)):
        assert field in body[key], f"the strip compares {key}.{field}, which is not served"


def test_a_card_that_is_not_being_refreshed_is_dimmed(script: str, source: str) -> None:
    """Section 5, "is this number current?". A card drawn from the poll is
    stale when the poll is paused, failing or three periods late; a card with
    its own read, when that read failed or is `STALE_AFTER` old. A 404 is an
    absence and a reading; a card not read yet says so itself. The mark is a
    class and CSS's words, so the card's text, which is what a change is
    measured on, is as it was read."""
    assert "const STALE_AFTER = 2.5 * GLANCE_EVERY_MS;" in script
    glances = script.split("function glances(", 1)[1].split("\n}\n", 1)[0]
    assert "b.readAt = Date.now(); b.readErr = !!err && err.status !== 404;" in glances
    assert ("const pollOld = hub.paused || !!hub.err || (hub.at > 0 && now - hub.at > "
            "3 * hub.every);") in glances
    assert "b.readErr === true || (b.readAt > 0 && now - b.readAt > STALE_AFTER)" in glances
    assert 'b.a.classList.toggle("stale", !!old);' in glances
    assert "stopMark = every(15000, mark);" in glances and "stopMark();" in glances
    assert "a.oblk.stale{opacity:.55}" in source
    assert 'a.oblk.stale .k::after{content:" \\00b7  not refreshed"' in source
    #: A pause reaches the cards at once, on Home and on a stage's page.
    home = script.split('id: "home", mode: "home"', 1)[1].split("VIEWS.push(", 1)[0]
    assert "if (!o) { g.mark(); return; }" in home
    #: Still one interval on the page: the mark rides `every`.
    assert script.count("setInterval(") == 1


def test_the_mic_button_counts_down_to_the_mute_coming_off(script: str) -> None:
    """Section 5, "will it un-mute by itself?". The countdown is the brain's
    own (`/api/body/mute`, slice 5), read once a minute while the mic is
    muted and at no other time, counted down between reads by `leftOf`, and
    printed beside the word on every page. The button's click is unchanged:
    one mute path."""
    strip = _fn(script, "function strip(o) {")
    assert "const off = micRelease(muted);" in strip
    assert '"mic muted" + (off ? " \\u00b7 off " + off : "")' in strip
    held = _fn(script, "function micRelease(muted) {")
    assert "if (muted !== true) { micHeld.d = null; micHeld.asked = 0; return null; }" in held
    assert "Date.now() - micHeld.asked >= RELEASE_EVERY_MS" in held and "!hub.paused" in held
    assert "muteNow().then(" in held and "releaseWord(micHeld.d)" in held
    assert "const RELEASE_EVERY_MS = 60000;" in script
    assert ('$("#c-mute").addEventListener("click", () => { if (mutedNow !== null) '
            "setMute(!mutedNow); });") in script


def test_speaking_up_says_how_its_acts_landed(seeded: Any, script: str) -> None:
    """Section 5, "is it pestering or welcome?". Of its acts of the week, how
    many were judged and how many he took well: one row on the card, all
    three verdicts on the page, from the `score` the brain tallies
    (`social_views._score`). Every field the page reads is one the view
    serves; a brain that serves no score is a dash that says so."""
    from brain.console import social_views

    served = social_views.speaking_up(seeded)["score"]
    glance = _fn(script, "function speakingGlance(d) {")
    assert ('["taken well", takenWord(v), whyNo(d, absentOf(v, "score", '
            '"this brain serves no score"))]') in glance
    word = _fn(script, "function takenWord(v) {")
    assert "if (!sc || !isNum(sc.judged)) return null;" in word
    body = _fn(script, "function speakingBody(d) {")
    read = set(re.findall(r"\bsc\.([a-z_]+)\b", word)) | set(
        re.findall(r"\bv\.score\.([a-z_]+)\b", body))
    assert {"judged", "positive", "neutral", "negative", "acts", "days", "capped"} <= read
    assert read <= set(served), read - set(served)



# ------------------------------------- 655: the four cards read body_status


def test_the_body_status_row_is_read_once_under_its_writers_key(script: str) -> None:
    """BRIEF 655 wired into slice 7: `state.body_status` is read through one
    loader under the writer's own key, and every part a card names is one of
    the writer's `BODY_STATUS_READINGS` row keys, so a renamed part fails
    here and not as a card that says "not reported" for ever."""
    from brain.body import telemetry
    from brain.row_keys import BODY_STATUS_STATE_KEY

    assert f'const BODY_STATUS = "{BODY_STATUS_STATE_KEY}";' in script
    assert script.count('"/api/state/state/" + BODY_STATUS') == 1
    loader = script.split("const bodyStatusNow = () =>", 1)[1].split(";\n", 1)[0]
    assert "e.status === 404" in loader and "return null" in loader
    parts = set(re.findall(r'statusPart\([^,]+, "([a-z_]+)"\)', script))
    assert parts == {key for key, _top, _inner in telemetry.BODY_STATUS_READINGS}, parts


def test_head_and_gaze_reads_the_frozen_head_watch(script: str) -> None:
    """The frozen head was "flagged only on the Pi's own status page (the
    plan's 7.12)"; it is `body_status.head_follow` now, read beside the pose."""
    gaze = script.split('["Head and gaze", Object.assign(stateRow("body_pose", headBody), {', 1)[1]
    gaze = gaze.split('["Movement limits"', 1)[0]
    assert "bodyStatusNow()" in gaze and "headFollowPanel(r && r.status)" in gaze
    glance = _fn(script, "function headGlance(")
    assert 'statusPart(st, "head_follow")' in glance and '"frozen head", frozenOf(watch)' in glance
    panel = _fn(script, "function headFollowPanel(")
    for field in ("w.active", "w.episodes", "w.last_gap_deg", "w.worst_gap_deg", "w.available"):
        assert field in panel, field
    assert "only on the Pi's own status page" not in _fn(script, "function headBody(")


def test_movement_limits_reads_the_motors_the_limiter_and_body_follow(script: str) -> None:
    """Body-follow and the motors' flags had no source on the brain; the
    send limiter's episodes are new. All three come off `body_status`, and a
    motor whose flags were not read is "flags unread", never "none"."""
    card = script.split('["Movement limits", {', 1)[1].split("}],", 1)[0]
    assert "load: limitsLoad" in card
    assert "bodyStatusNow()" in script.split("const limitsLoad = ", 1)[1].split(";\n", 1)[0]
    for fn in ("function limitsGlance(", "function limitsBody("):
        body = _fn(script, fn)
        for part in ('"motors"', '"send_limiter"', '"body_follow"'):
            assert part in body, (fn, part)
    flags = script.split("const flagsOf = motors =>", 1)[1].split("\n};", 1)[0]
    assert 'if (motors.connected !== true) return "flags unread";' in flags
    assert "the body sends neither to the brain" not in _fn(script, "function limitsBody(")


def test_expression_reads_what_the_body_played_lit_and_picked(script: str) -> None:
    """The body "reports neither back to the brain (its eyes are on the Pi's
    own status page only)" was true until 0.8.30; the card now reads the
    emotion it played, its eyes and the clip it picked off `body_status`, and
    says "no source" only when the row is not there."""
    load = script.split("const expressionLoad = () =>", 1)[1].split("\n});", 1)[0]
    assert "status: await bodyStatusNow()" in load
    for name, part in (("playedOf", "emotion"), ("eyesOf", "eyes"), ("clipOf", "tone")):
        reader = script.split(f"const {name} = d =>", 1)[1].split(";\n", 1)[0]
        assert f'"{part}")' in reader, name
    glance = _fn(script, "function expressionGlance(")
    assert 'd.status ? glRows([["body played", playedOf(d)' in glance
    assert ': noSource("gesture, eyes", NO_BODY_ECHO));' in glance
    clip = script.split("const clipOf = d =>", 1)[1].split("\n};", 1)[0]
    assert "last.variant" in clip and "last.of" in clip and "last.bank" in clip


def test_body_senses_reads_the_touch_switch(script: str) -> None:
    load = script.split("const sensesLoad = () =>", 1)[1].split("\n});", 1)[0]
    assert "status: await bodyStatusNow()" in load
    body = _fn(script, "function sensesBody(")
    assert "touchSwitch(d) === false ? offLine(" in body
    assert 'statusPart(d.status, "touch").samples' in body


def test_where_the_time_went_says_what_became_of_each_speculative_start(
        script: str) -> None:
    """BRIEF 672's console mark, on slice 7. The Speed page's runs card reads
    `/api/runs`' per-run `speculation` (the `commit_to_submit` row's field):
    an adopted start with the ms it saved and its lead, an aborted one with
    its cause in words, once per run although the runs page has a row per
    transition."""
    body = _fn(script, "function whereBody(r) {")
    assert "specBody(rows)" in body
    spec = _fn(script, "function specBody(rows) {")
    assert "x.speculation" in spec and "seen.has(x.run_id)" in spec
    assert '"adopted"' in spec and "s.saved_ms" in spec and "s.lead_ms" in spec
    assert '"aborted"' in spec and "SPEC_CAUSES[s.cause] || word(s.cause)" in spec
    from brain.turn import speculation as _spec
    assert set(_js_table(script, "SPEC_CAUSES")) == set(_spec.CAUSES)


def test_the_yardstick_page_asks_one_clip_at_a_time_and_writes_one_route(script: str) -> None:
    """BRIEF 780. The page reads one route; before the freeze it shows what is
    held (an empty stratum marked) and the one button that freezes; after it,
    each frame is fetched behind the token (a blob, never a URL carrying it),
    a scene event's frames step or play at 2 Hz by a chain of timeouts (the
    page keeps its one interval), each answer posts to one route, and "the
    description" is asked of a scene-event item only."""
    page = _view(script, "yardstick")
    assert page.count('api("/api/yardstick")') == 1
    assert page.count('postJson("/api/yardstick/freeze", {})') == 1
    assert "freeze the sample and start" in page and "confirm(" in page
    assert 'badge("empty", "warn")' in page
    assert 'apiBlob("/api/yardstick/frame" + qs({ clip, n: shown }))' in page
    assert "URL.revokeObjectURL(url)" in page
    assert "setTimeout(tick, 500)" in page and "setInterval(" not in page
    assert page.count('postJson("/api/yardstick/label"') == 1
    for field in ('"people"', '"who"', '"doing"', '"interruptible"', '"description"'):
        assert field in page, field
    assert 'ALLQ.filter(x => x[0] !== "description" || sceneItem())' in page
    assert 'data.sample.clips[order[at]].kind === "clip"' in page
    assert "description: sceneItem() ? ans.description : null" in page
    assert "{ clip, skip: true }" in page
    assert 'document.addEventListener("keydown", onKey)' in page
    assert ('stop() { gone = true; stopPlay(); '
            'document.removeEventListener("keydown", onKey); }') in page
    assert "done()" in page and "p.done" in page, "the page shows how many are done"


def test_the_yardstick_page_judges_the_blind_pairs_without_an_arm_name(script: str) -> None:
    """BRIEF 833. The Blind pairs card: one pair at a time, the clip's frames
    fetched behind the token from the frozen sample's route, the two texts
    side by side as the brain placed them, four answers and an optional note
    posted to one route; the tally only as the brain answers it (all answered,
    or his "show the tally now"). The page holds no arm name: it reads none
    from a pair and posts none."""
    page = _view(script, "yardstick")
    assert 'pCard = card("Blind pairs")' in page and "root.appendChild(pCard)" in page
    assert page.count('api("/api/yardstick/pairs" + (tally ? qs({ tally: 1 }) : ""))') == 1
    assert page.count('postJson("/api/yardstick/pairs/answer", '
                      '{ pair: x.pair, answer, note: pNote.value.trim() || null })') == 1
    assert 'apiBlob("/api/yardstick/frame" + qs({ clip: x.clip, n: pShown }))' in page
    assert 'side("Left", x.left), side("Right", x.right)' in page
    for word in ('left: "left better"', 'right: "right better"', 'same: "same"',
                 'both_wrong: "both wrong"'):
        assert word in page, word
    assert '"show the tally now"' in page and "pd.tally ? pTally(pd.tally)" in page
    assert "_arm" not in page and "pairs_key" not in page
    assert 'maxlength: "280", placeholder: "a note (optional)"' in page


def test_the_yardstick_page_runs_the_guided_gesture_session(script: str) -> None:
    """BRIEF 802 Part A. The Yardstick page's Gestures card: his button starts a
    session (the bound shown with why it exists), one prompt at a time with a
    countdown, Next marks it on gx10-1's clock (the offset the GET answered),
    Redo marks the last prompt again naming its row, Stop ends it; at the end
    the frames, seconds and bytes, and the sessions listed. Its timers are
    timeout chains that stop with the page (`gone`); the page keeps its one
    interval."""
    page = _view(script, "yardstick")
    assert 'gCard = card("Gestures")' in page
    assert page.count('api("/api/yardstick/gestures")') == 1
    assert page.count('postJson("/api/yardstick/gestures/start", body)') == 1
    assert page.count('postJson("/api/yardstick/gestures/mark", body)') == 1
    assert page.count('postJson("/api/yardstick/gestures/stop", { session: sid })') == 1
    assert "skew = g.now * 1000 - Date.now()" in page
    assert "t_start: run.t0, t_end: srvNow()" in page
    assert "redo_of: run.redo ? run.redo.row : null" in page
    assert 'p.distance.toUpperCase() + " pass"' in page, "the page says which pass"
    assert "g.bound_why" in page, "the bound says why on the page"
    assert '"in " + run.n' in page and "setTimeout(gStep, 1000)" in page
    assert "if (gone || !run) return;" in page and "setInterval(" not in page
    for col in ('"frames"', '"seconds"', '"bytes"', '"dropped"'):
        assert col in page, col
    assert 'last.frames + " frames, " + last.seconds + " s, "' in page
