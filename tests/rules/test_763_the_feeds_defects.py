"""BRIEF 763 (2)-(7): defects planning's review found in 730's feed code.

(2) an embedder that failed is not "no vectors": the run is not stamped and
    goes again at the next tick;
(3) the titles are embedded in chunks, each kept as it lands;
(4) a first read of the feed rows is the NEWEST `SCAN` of the shelf, oldest
    first;
(5) the title cache is pruned to the shelf and the told;
(6) a fetch's rows do not overwrite a story told while they were written;
(7) an article link to a loopback or private host is never fetched.
"""

from __future__ import annotations

import time

import pytest
from brain.mind_loop import feed as feed_prep
from brain.store import Store

from mind import feed

from .test_730_what_it_has_reaches_the_agenda import (
    TITLES,
    _Embedder,
    _prep,
    _summary,
    _vector,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch):
    monkeypatch.setattr(feed_prep, "_STORIES", {})


async def _no_page(url):
    return {"ok": False, "error": "no"}


def _fetch(store, titles, *, now: float):
    feed.record_fetch(store, [{"title": t, "source": "https://news.example", "topic": "news",
                               "link": f"https://news.example/{k}"}
                              for k, t in titles.items()], now=now)


class _Failing(_Embedder):
    """The embedder failing (as `embed_texts` sees it: an exception, None)
    for the first `fails` calls, then bge-small's stand-in."""

    def __init__(self, fails: int = 1) -> None:
        super().__init__()
        self.fails = fails

    async def embed(self, texts, **kw):
        if self.fails:
            self.fails -= 1
            raise RuntimeError("embedder down")
        return await super().embed(texts, **kw)


# ---------------------------------------------------------------------- (2)


@pytest.mark.asyncio
async def test_a_failed_embed_leaves_the_run_untaken_and_the_next_tick_takes_it(store):
    now = time.time()
    _fetch(store, TITLES, now=now - 900.0)
    _summary(store, ["rover"], at=now - 600.0, sha="s1")
    await feed_prep.prep(store, _Failing(fails=1), now=now, read=_no_page)
    assert feed.load(store).get("summary") != "s1", "a failed embed stamped the run"
    await feed_prep.prep(store, _Embedder(), now=now + 60.0, read=_no_page)
    (entry,) = feed.load(store)["entries"]
    assert entry["link"] == "https://news.example/rover", entry
    assert entry["title"] == TITLES["rover"]


# ---------------------------------------------------------------------- (3)


@pytest.mark.asyncio
async def test_the_titles_are_embedded_in_chunks_and_each_chunk_is_kept(store):
    now = time.time()
    titles = {f"t{i}": f"Garden story number {i} of the day" for i in range(100)}
    _fetch(store, titles, now=now - 900.0)
    _summary(store, ["rover"], at=now - 600.0, sha="s1")

    class _Counting(_Embedder):
        def __init__(self) -> None:
            super().__init__()
            self.batches: list[int] = []

        async def embed(self, texts, **kw):
            self.batches.append(len(texts))
            if len(self.batches) == 3:
                raise RuntimeError("cancelled under way")
            return await super().embed(texts, **kw)

    emb = _Counting()
    await feed_prep.prep(store, emb, now=now, read=_no_page)
    chunk = getattr(feed_prep, "TITLE_CHUNK", 32)
    assert len(emb.batches) >= 3 and max(emb.batches[1:]) <= chunk, emb.batches
    assert len(feed_prep._STORIES) == chunk, \
        "the chunk embedded before the failure is kept"


# ---------------------------------------------------------------------- (4)


def test_a_first_read_is_the_newest_of_the_shelf_oldest_first(store, monkeypatch):
    monkeypatch.setattr(feed, "SCAN", 5)
    now = time.time()
    _fetch(store, {f"k{i}": f"Headline {i}" for i in range(8)}, now=now - 600.0)
    got = [r["title"] for r in feed.new_rows(store, None, now=now)]
    assert got == [f"Headline {i}" for i in range(3, 8)], got


# ---------------------------------------------------------------------- (5)


@pytest.mark.asyncio
async def test_the_title_cache_drops_what_left_the_shelf(store):
    now = time.time()
    feed_prep._STORIES["gone-long-ago"] = _vector("garden")
    await _prep(store, now=now, keys=["rover"])
    assert "gone-long-ago" not in feed_prep._STORIES
    assert feed.title_hash(TITLES["rover"]) in feed_prep._STORIES


# ---------------------------------------------------------------------- (6)


@pytest.mark.asyncio
async def test_a_story_told_while_a_fetch_writes_its_rows_stays_told(store):
    now = time.time()
    await _prep(store, now=now, keys=["council", "rover"])
    h = feed.load(store)["standing"]
    assert h

    class _Racing:
        """The store, with a telling landing between the fetch's appends."""

        def __init__(self, inner) -> None:
            self.inner, self.fired = inner, False

        def append(self, table, row, *, writer):
            got = self.inner.append(table, row, writer=writer)
            if not self.fired:
                self.fired = True
                assert feed.told(self.inner, f"feed.{h}", now=now + 30.0)
            return got

        def __getattr__(self, name):
            return getattr(self.inner, name)

    feed.record_fetch(_Racing(store), [
        {"title": "A brand new headline", "source": "https://news.example", "link": ""},
        {"title": "Another brand new headline", "source": "https://news.example",
         "link": ""}], now=now + 20.0)
    entry = next(e for e in feed.load(store)["entries"] if e["hash"] == h)
    assert entry["told_at"], "the telling was overwritten by the fetch's save"
    assert feed.title_hash("A brand new headline") in feed.load(store)["seen"]


# ---------------------------------------------------------------------- (7)


@pytest.mark.asyncio
@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8080/health",
    "http://localhost/admin",
    "http://192.168.88.3:9000/x",
    "http://10.0.0.5/",
    "http://169.254.169.254/latest/meta-data/",
    "http://[::1]/",
])
async def test_an_article_link_to_a_private_host_is_never_fetched(url, monkeypatch):
    from brain.tools import web

    fetched: list[str] = []

    async def fetch(u, cfg, **_kw):
        fetched.append(u)
        return {"ok": True, "text": "secret"}

    monkeypatch.setattr(web, "fetch", fetch)
    page = await feed_prep.read_article(object(), url)
    assert fetched == [] and page["ok"] is False, (url, page)



@pytest.mark.asyncio
@pytest.mark.parametrize("to", ["http://127.0.0.1:8080/health", "http://192.168.88.3/x"])
async def test_a_redirect_to_a_private_host_is_not_followed(to, monkeypatch):
    """Planning's follow-up to 763 (7): a public link that redirects to a
    loopback or private host is refused at the redirect, not read."""
    import httpx
    from brain.tools import web

    asked: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        if request.url.host == "93.184.216.34":
            return httpx.Response(302, headers={"location": to})
        return httpx.Response(200, text="the brain's own page", headers={
            "content-type": "text/plain"})

    mock = httpx.MockTransport(handle)
    real = web.fetch

    async def fetch(url, cfg, *, transport=None):
        #: The guard (when read_article hands one) in front of the network.
        if transport is not None and hasattr(transport, "inner"):
            transport.inner = mock
            return await real(url, cfg, transport=transport)
        return await real(url, cfg, transport=mock)

    monkeypatch.setattr(web, "fetch", fetch)
    page = await feed_prep.read_article(object(), "http://93.184.216.34/story")
    assert page["ok"] is False, page
    assert asked == ["http://93.184.216.34/story"], asked


@pytest.mark.asyncio
async def test_a_public_page_still_reads_through_the_guard():
    import httpx
    from brain.tools import web
    from brain.tools.config import ToolsConfig

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="the council approved it",
                              headers={"content-type": "text/plain"})

    page = await web.fetch("http://93.184.216.34/story", ToolsConfig(),
                           transport=feed_prep.guarded_transport(httpx.MockTransport(handle)))
    assert page["ok"] is True and "council" in page["text"], page
